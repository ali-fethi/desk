"""Appels de modèle de la veille : cache par empreinte, réservation du coût maximal avant l'appel, coût réel après.

Les plafonds (mois, jour, veille) sont appliqués ici par le Desk, voir veille/budget.py : un appel est refusé si
le coût engagé + le coût maximal de cet appel dépasse l'un d'eux.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time

from veille import db
from veille.budget import ORIGIN, VEILLE_PURPOSES, BudgetExceeded, check  # noqa: F401  (BudgetExceeded réexporté)
from veille.config import PRICES

_lock = threading.Lock()
_client = None


def client():
    global _client
    if _client is None:
        import anthropic
        _client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"].strip(), timeout=180, max_retries=2,
                                      base_url=os.environ.get("DESK_ANTHROPIC_BASE_URL", "https://api.anthropic.com"))
    return _client


def month():
    return time.strftime("%Y-%m", time.gmtime())


def _price(model, input_tokens):
    if model == "claude-haiku-5-5" and input_tokens > 100_000:
        return PRICES["claude-haiku-5-5>100k"]
    return PRICES.get(model) or PRICES["claude-opus-5-5"]


def cost(model, usage: dict) -> float:
    inp = int(usage.get("input_tokens") or 0)
    cr = int(usage.get("cache_read_input_tokens") or 0)
    cw = int(usage.get("cache_creation_input_tokens") or 0)
    out = int(usage.get("output_tokens") or 0)
    pin, pout, pcr, pcw = _price(model, inp + cr + cw)
    searches = int(((usage.get("server_tool_use") or {}).get("web_search_requests")) or 0)   # recherche web : 10 $ / 1 000
    return (inp * pin + out * pout + cr * pcr + cw * pcw) / 1e6 + searches * 0.01


def spent(purposes=VEILLE_PURPOSES, m=None) -> dict:
    m = m or month()
    ph = ",".join("?" * len(purposes))
    r = db.q(f"SELECT COALESCE(SUM(CASE WHEN status='done' THEN cost_usd END),0) AS done, "
             f"COALESCE(SUM(CASE WHEN status='reserved' THEN reserved_usd END),0) AS reserved "
             f"FROM llm_calls WHERE month=? AND purpose IN ({ph})", (m, *purposes))[0]
    return {"done": r["done"], "reserved": r["reserved"], "total": r["done"] + r["reserved"]}


def reserve(model: str, n_in: int, max_tokens: int, purpose: str, ref: str = "") -> str:
    """Réserve le coût maximal d'un appel fait ailleurs (professeur, enquête). Lève BudgetExceeded. Renvoie l'id à régler."""
    pin, pout, _, pcw = _price(model, n_in)
    amount = (n_in * max(pin, pcw) + max_tokens * pout) / 1e6
    call_id = db.new_id("call")
    with _lock:
        check(amount, purpose)
        db.upsert("llm_calls", {"id": call_id, "at": db.now(), "month": month(), "model": model, "purpose": purpose, "ref": ref,
                                "status": "reserved", "reserved_usd": amount, "cost_usd": 0, "input_tokens": n_in, "origin": ORIGIN.get()})
    return call_id


def settle(call_id: str, model: str, usage: dict | None, error: str | None = None) -> float:
    """Règle une réservation : coût réel si l'appel a abouti, libération sinon."""
    if usage is None:
        db.x("UPDATE llm_calls SET status='failed', reserved_usd=0, error=? WHERE id=?", ((error or "")[:300], call_id))
        return 0.0
    c = cost(model, usage)
    db.x("UPDATE llm_calls SET status='done', reserved_usd=0, cost_usd=?, input_tokens=?, output_tokens=?, cache_read=?, cache_write=? WHERE id=?",
         (c, usage.get("input_tokens"), usage.get("output_tokens"), usage.get("cache_read_input_tokens"), usage.get("cache_creation_input_tokens"), call_id))
    return c


def record(model: str, usage: dict, purpose: str, ref: str = ""):
    """Enregistre un appel déjà fait (professeur) : coût réel, sans plafond de veille."""
    c = cost(model, usage)
    db.upsert("llm_calls", {"id": db.new_id("call"), "at": db.now(), "month": month(), "model": model, "purpose": purpose, "ref": ref,
                            "status": "done", "input_tokens": usage.get("input_tokens"), "output_tokens": usage.get("output_tokens"),
                            "cache_read": usage.get("cache_read_input_tokens"), "cache_write": usage.get("cache_creation_input_tokens"),
                            "reserved_usd": 0, "cost_usd": c, "origin": ORIGIN.get()})
    return c


def call(model: str, system: str, user: str, *, max_tokens: int, purpose: str, ref: str = "", schema: dict | None = None,
         effort: str = "medium", thinking: dict | None = None) -> dict:
    """Renvoie {"text", "data" (si schéma), "cost", "cached"}. Lève BudgetExceeded avant tout dépassement du plafond."""
    key = hashlib.sha256(json.dumps([model, system, user, schema, max_tokens, effort, thinking], ensure_ascii=False).encode()).hexdigest()
    hit = db.q("SELECT response FROM llm_cache WHERE key=?", (key,))
    if hit:
        text = hit[0]["response"]
        return {"text": text, "data": json.loads(text) if schema else None, "cost": 0.0, "cached": True}

    system_blocks = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]
    messages = [{"role": "user", "content": user}]
    n_in = client().messages.count_tokens(model=model, system=system_blocks, messages=messages).input_tokens
    pin, pout, _, pcw = _price(model, n_in)
    reserve = (n_in * max(pin, pcw) + max_tokens * pout) / 1e6
    call_id = db.new_id("call")
    with _lock:
        check(reserve, purpose)   # plafonds du mois (100 $, tout compris), du jour et de la veille
        db.upsert("llm_calls", {"id": call_id, "at": db.now(), "month": month(), "model": model, "purpose": purpose, "ref": ref,
                                "status": "reserved", "reserved_usd": reserve, "cost_usd": 0, "input_tokens": n_in, "origin": ORIGIN.get()})
    params = dict(model=model, max_tokens=max_tokens, system=system_blocks, messages=messages)
    oc = {"effort": effort}
    if schema:
        oc["format"] = {"type": "json_schema", "schema": schema}
    params["output_config"] = oc
    if thinking:
        params["thinking"] = thinking
    try:
        if max_tokens > 8000:   # longue réponse (composition d'une page) : en flux, pour ne pas dépasser le délai d'une requête unique
            with client().with_options(timeout=900).messages.stream(**params) as st:
                resp = st.get_final_message()
        else:
            resp = client().messages.create(**params)
    except Exception as e:
        db.x("UPDATE llm_calls SET status='failed', reserved_usd=0, error=? WHERE id=?", (f"{type(e).__name__}: {str(e)[:300]}", call_id))
        raise
    usage = resp.usage.model_dump() if resp.usage else {}
    c = cost(model, usage)
    db.x("UPDATE llm_calls SET status='done', reserved_usd=0, cost_usd=?, input_tokens=?, output_tokens=?, cache_read=?, cache_write=? WHERE id=?",
         (c, usage.get("input_tokens"), usage.get("output_tokens"), usage.get("cache_read_input_tokens"), usage.get("cache_creation_input_tokens"), call_id))
    if resp.stop_reason == "refusal":
        raise RuntimeError("le modèle a refusé (stop_reason refusal)")
    if resp.stop_reason == "max_tokens":
        raise RuntimeError("réponse tronquée (max_tokens)")
    text = next((b.text for b in resp.content if b.type == "text"), "")
    data = json.loads(text) if schema else None
    db.upsert("llm_cache", {"key": key, "model": model, "response": text, "at": db.now()}, key="key")
    return {"text": text, "data": data, "cost": c, "cached": False}
