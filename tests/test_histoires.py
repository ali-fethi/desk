"""Mémoire : état d'une histoire à une date, rattachement prudent, chiffres signalés."""
import json
import sqlite3

import pytest

from veille import db, histoires, kb


@pytest.fixture()
def mem(monkeypatch):
    c = sqlite3.connect(":memory:", check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.executescript(db.SCHEMA)
    c.executescript(kb.SCHEMA)
    c.executescript(histoires.SCHEMA)
    for col in ("statut", "story", "domain", "zone", "links", "quality", "angle", "page"):
        c.execute(f"ALTER TABLE events ADD COLUMN {col} TEXT")
    monkeypatch.setattr(db, "_conn", c)
    return c


def ev(eid, at, title, figs=(), ents=("Acme",)):
    db.upsert("events", {"id": eid, "item_id": eid[3:], "title": title, "status": "published", "source_published_at": at, "detected_at": at,
                         "card": {"headline": title, "dek": "", "points": [], "caveat": "", "entities": list(ents)},
                         "figures": [{"label": "x", "value": v, "unit": "M$"} for v in figs], "company": ents[0], "domain": "fusions-acquisitions"})


def fake(monkeypatch, data):
    monkeypatch.setattr(histoires, "call", lambda *a, **k: {"data": data, "cost": 0.01})


BASE = {"thread_id": "", "raison": "r", "titre": "Acme rachète Beta", "avant": "", "change": "Offre de 500 M$.", "pourquoi": "p",
        "hypotheses": [{"id": "", "texte": "Le régulateur bloquera", "statut": "ouverte", "pourquoi": ""}], "nouvelles_questions": ["prix ?"],
        "consequences": [], "tournant": False, "interpretation": "", "comprehension": "Acme propose 500 M$.", "liens": []}


def test_state_is_point_in_time_and_episodes_follow(mem, monkeypatch):
    ev("ev_a", "2026-11-01T00:00:00Z", "Acme propose de racheter Beta", figs=(500,))
    fake(monkeypatch, {**BASE, "decision": "nouvelle"})
    assert histoires.attach("ev_a")["decision"] == "nouvelle"
    ev("ev_b", "2026-11-10T00:00:00Z", "Le régulateur ouvre une enquête sur Acme-Beta")
    fake(monkeypatch, {**BASE, "decision": "suite", "thread_id": "th_a", "avant": "Acme proposait 500 M$.", "change": "Enquête ouverte.",
                       "hypotheses": [{"id": "h1", "texte": "Le régulateur bloquera", "statut": "confirmée", "pourquoi": "enquête"}], "tournant": True,
                       "comprehension": "L'opération est menacée."})
    assert histoires.attach("ev_b")["decision"] == "suite"
    early = histoires.state_at("th_a", "2026-11-05T00:00:00Z")
    assert early["comprehension"] == "Acme propose 500 M$." and early["hypotheses"][0]["statut"] == "ouverte"
    late = histoires.of_event("ev_b")
    assert late["entry"]["hypotheses"][0]["avant"] == "ouverte" and late["entry"]["hypotheses"][0]["statut"] == "confirmée"
    assert histoires.thread("th_a")["n"] == 2
    assert histoires.attach("ev_b")["decision"] == "déjà examiné"


def test_unknown_or_later_story_is_not_forced(mem, monkeypatch):
    ev("ev_c", "2026-11-01T00:00:00Z", "Fait isolé")
    fake(monkeypatch, {**BASE, "decision": "suite", "thread_id": "th_inexistante"})
    assert histoires.attach("ev_c")["decision"] == "independant"
    assert db.q("SELECT COUNT(*) n FROM thread_entries")[0]["n"] == 0


def test_numbers_absent_from_figures_are_flagged(mem, monkeypatch):
    ev("ev_d", "2026-11-01T00:00:00Z", "Acme propose 500 M$", figs=(500,))
    fake(monkeypatch, {**BASE, "decision": "nouvelle", "comprehension": "Acme propose 500 M$, soit une prime de 38 %."})
    histoires.attach("ev_d")
    assert "38" in db.q("SELECT alerte FROM thread_entries")[0]["alerte"]
