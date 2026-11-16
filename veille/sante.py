"""Santé de la veille : quand un passage est dû, et ce que le Desk doit dire quand la veille ne tourne plus.

Cause observée le week-end du 14-15 novembre 2026 : le Mac était fermé (veille « Clamshell Sleep ») presque tout le temps.
Les passages lancés juste avant une mise en veille restaient figés, puis échouaient au réveil (réseau absent pendant les
réveils techniques « DarkWake »), et le passage suivant attendait trois heures après le début du passage raté.

Règles :
- un passage est dû si le dernier passage réussi a commencé il y a au moins RUN_EVERY_HOURS heures ;
- après un échec ou une absence de réseau, on réessaie au bout de RETRY_MIN minutes, pas trois heures ;
- l'alerte du Desk se déclenche quand aucun passage n'a réussi depuis ALERT_HOURS heures, et dit si des passages ont été
  tentés (et pourquoi ils ont échoué) ou si aucun n'a été lancé ; un passage réussi qui n'a rien publié n'est pas une panne.
"""
from __future__ import annotations

import json
import socket
from datetime import datetime, timezone

from veille import db
from veille.config import RUN_EVERY_HOURS

RETRY_MIN = 15
ALERT_HOURS = 6
API_HOST = "api.anthropic.com"


def _age_h(iso: str | None) -> float | None:
    if not iso:
        return None
    return (datetime.now(timezone.utc) - datetime.fromisoformat(iso.replace("Z", "+00:00"))).total_seconds() / 3600


def online(timeout: float = 5.0) -> tuple[bool, str]:
    """Le réseau joint-il l'API ? (au réveil d'une mise en veille, la résolution DNS échoue souvent quelques secondes)"""
    try:
        socket.create_connection((API_HOST, 443), timeout=timeout).close()
        return True, ""
    except OSError as e:
        return False, f"{type(e).__name__}: {e}"


def kind(r: dict) -> str:
    """réussi, hors ligne, échoué, abandonné ou en cours."""
    if not r.get("ended_at"):
        age = _age_h(r.get("started_at"))
        return "abandonné" if age is not None and age > 2 else "en cours"   # figé par une mise en veille ou un arrêt du processus
    err = r.get("error") or ""
    if err.startswith("hors ligne"):
        return "hors ligne"
    if err.startswith("abandonné"):
        return "abandonné"
    return "échoué" if err else "réussi"


def published(r: dict) -> int:
    s = r.get("stats")
    s = json.loads(s) if isinstance(s, str) else (s or {})
    return sum(1 for a in s.get("analyse") or [] if a.get("status") == "published")


def due() -> tuple[bool, str]:
    """Un passage est-il dû maintenant ? (même règle pour le serveur et l'agent launchd)"""
    if db.q("SELECT 1 FROM runs WHERE ended_at IS NULL AND started_at >= strftime('%Y-%m-%dT%H:%M:%SZ','now','-45 minutes')"):
        return False, "un passage est en cours"
    ok = db.q("SELECT started_at FROM runs WHERE ended_at IS NOT NULL AND (error IS NULL OR error = '') ORDER BY started_at DESC LIMIT 1")
    age_ok = _age_h(ok[0]["started_at"]) if ok else None
    if age_ok is not None and age_ok < RUN_EVERY_HOURS:
        return False, f"dernier passage réussi il y a {age_ok:.1f} h"
    last = db.q("SELECT * FROM runs ORDER BY started_at DESC LIMIT 1")
    if last and kind(last[0]) in ("échoué", "hors ligne", "abandonné"):
        age = _age_h(last[0]["ended_at"] or last[0]["started_at"])
        if age is not None and age * 60 < RETRY_MIN:
            return False, f"dernière tentative ({kind(last[0])}) il y a {age * 60:.0f} min ; nouvel essai à {RETRY_MIN} min"
    return True, "dû"


def health() -> dict:
    """État lu par le Desk : dernier passage réussi, dernière tentative, et l'alerte éventuelle."""
    runs = db.q("SELECT id, started_at, ended_at, error, stats FROM runs ORDER BY started_at DESC LIMIT 60")
    ok = next((r for r in runs if kind(r) == "réussi"), None)
    last = runs[0] if runs else None
    since_ok = _age_h(ok["started_at"]) if ok else None
    out = {
        "every_hours": RUN_EVERY_HOURS, "alert_hours": ALERT_HOURS,
        "last_ok": {"at": ok["started_at"], "ended_at": ok["ended_at"], "published": published(ok)} if ok else None,
        "last_attempt": {"at": last["started_at"], "kind": kind(last), "error": (last["error"] or "").split("\n")[0][:200]} if last else None,
        "hours_since_ok": round(since_ok, 1) if since_ok is not None else None,
        "alert": None, "note": None,
    }
    if since_ok is None or since_ok > ALERT_HOURS:
        cutoff = ok["started_at"] if ok else ""
        tries = [r for r in runs if r["started_at"] > cutoff]
        depuis = f" depuis {since_ok:.0f} h" if since_ok is not None else ""
        asleep = "la machine était probablement en veille, ou l'agent de veille est arrêté"
        if not tries:
            out["alert"] = {"kind": "non exécuté", "text": f"Aucun passage de veille{depuis} : aucun n'a été lancé ; {asleep}."}
        else:
            kinds = {}
            for r in tries:
                kinds[kind(r)] = kinds.get(kind(r), 0) + 1
            fem = {"échoué": "échouée", "abandonné": "abandonnée", "réussi": "réussie"}   # accord avec « tentative »
            detail = ", ".join(f"{n} {fem.get(k, k)}{'s' if n > 1 and k in fem else ''}" for k, n in kinds.items())
            reason = next(((r["error"] or "").split("\n")[0][:140].rstrip(". ") for r in tries if r["error"] and not r["error"].startswith("abandonné")), "")
            last_try = _age_h(tries[0]["started_at"]) or 0
            text = (f"Aucun passage de veille réussi{depuis} : {len(tries)} tentative{'s' if len(tries) > 1 else ''} ({detail})"
                    + (f", dernière erreur : {reason}" if reason else "") + ".")
            if kind(tries[0]) == "en cours":   # reprise après une panne : on le dit, sans crier à l'échec
                out["alert"] = {"kind": "en cours", "text": f"Un passage de veille est en cours ; le dernier passage réussi date de {since_ok:.0f} h." if since_ok is not None else "Un passage de veille est en cours."}
            elif last_try > ALERT_HOURS:   # des tentatives, mais plus rien depuis : la machine dort ou l'agent est arrêté
                out["alert"] = {"kind": "non exécuté", "text": text + f" Plus aucune tentative depuis {last_try:.0f} h ; {asleep}."}
            else:
                out["alert"] = {"kind": "en échec", "text": text}
    elif ok and published(ok) == 0:
        out["note"] = "Dernier passage réussi : rien de nouveau ne méritait d'être publié."
    return out
