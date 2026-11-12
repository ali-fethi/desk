"""Mémoire locale en fichiers ouverts (JSON / JSONL), indépendante du fournisseur d'IA.

data/memory/
  journal.jsonl            consulté : pages vues (automatique)
  notes.json               notes libres
  positions.json           pensé : positions et hypothèses datées, avec niveau de confiance
  understood.json          compris : seulement avec preuve explicite
  workspace.json           état du modèle (cellules modifiées) et préférences
  conversation.json        fil d'échanges avec le professeur
  dossiers/<id>.json       recherches gardées, figées (jamais réécrites)
"""
from __future__ import annotations

import json
import os
import threading
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MEM = Path(os.environ.get("DESK_MEMORY_DIR", ROOT / "data" / "memory"))
LOCK = threading.Lock()


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def _p(name):
    MEM.mkdir(parents=True, exist_ok=True)
    (MEM / "dossiers").mkdir(exist_ok=True)
    return MEM / name


def _read(name, default):
    p = _p(name)
    if not p.exists():
        return default
    return json.loads(p.read_text())


def _write(name, data):
    p = _p(name)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1))
    tmp.replace(p)


def new_id(prefix):
    return f"{prefix}-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4]}"


# ---------- consulté ----------
def log_view(item: dict):
    with LOCK:
        with open(_p("journal.jsonl"), "a") as fh:
            fh.write(json.dumps({**item, "at": _now()}, ensure_ascii=False) + "\n")


def journal(limit=500):
    p = _p("journal.jsonl")
    if not p.exists():
        return []
    lines = p.read_text().splitlines()[-limit:]
    return [json.loads(l) for l in lines]


# ---------- notes, positions, compris ----------
def list_items(name):
    return _read(f"{name}.json", [])


def add_item(name, item):
    with LOCK:
        items = _read(f"{name}.json", [])
        item = {"id": new_id(name[:3]), "created_at": _now(), **item}
        items.append(item)
        _write(f"{name}.json", items)
        return item


def update_item(name, iid, patch):
    with LOCK:
        items = _read(f"{name}.json", [])
        for it in items:
            if it["id"] == iid:
                it.update(patch)
                it["updated_at"] = _now()
                _write(f"{name}.json", items)
                return it
    return None


def delete_item(name, iid):
    with LOCK:
        items = [i for i in _read(f"{name}.json", []) if i["id"] != iid]
        _write(f"{name}.json", items)


# ---------- workspace et préférences ----------
def get_workspace():
    return _read("workspace.json", {"overrides": {}, "prefs": {"layout": "side", "mode": "copilot", "theme": "auto"}})


def save_workspace(ws):
    with LOCK:
        _write("workspace.json", ws)
    return ws


# ---------- conversation ----------
def get_conversation():
    return _read("conversation.json", {"messages": []})


def save_conversation(conv):
    with LOCK:
        _write("conversation.json", conv)


# ---------- dossiers ----------
def save_dossier(d: dict) -> dict:
    with LOCK:
        d = {**d, "id": new_id("dos"), "created_at": _now(), "immutable": True}
        p = _p(f"dossiers/{d['id']}.json")
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1))
        os.chmod(p, 0o444)  # figé : lecture seule
        return d


def list_dossiers():
    out = []
    for p in sorted(_p("dossiers").glob("*.json")):
        d = json.loads(p.read_text())
        out.append({k: d.get(k) for k in ("id", "title", "snapshot", "created_at", "summary")} | {"n_pages": len(d.get("pages", [])), "n_notes": len(d.get("notes", []))})
    return out


def get_dossier(did):
    p = _p(f"dossiers/{did}.json")
    return json.loads(p.read_text()) if p.exists() else None
