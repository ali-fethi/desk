"""Santé de la veille : quand un passage est dû, et ce que dit l'alerte (non exécuté, en échec, réussi sans publication)."""
import json
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from veille import db, sante


@pytest.fixture()
def mem(monkeypatch):
    c = sqlite3.connect(":memory:", check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.executescript(db.SCHEMA)
    monkeypatch.setattr(db, "_conn", c)
    return c


def ago(h):
    return (datetime.now(timezone.utc) - timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ")


def run(c, start_h, end_h=None, error=None, published=0):
    stats = {"analyse": [{"status": "published"}] * published + [{"status": "held"}]}
    c.execute("INSERT INTO runs VALUES (?,?,?,?,?)", (f"run_{start_h}", ago(start_h), ago(end_h) if end_h is not None else None, json.dumps(stats), error))


def test_due_after_interval_and_quick_retry_after_failure(mem):
    run(mem, 1, 0.9, published=2)
    assert sante.due()[0] is False                       # passage réussi il y a 1 h
    mem.execute("DELETE FROM runs")
    run(mem, 4, 3.9)
    run(mem, 0.1, 0.1, error="hors ligne : gaierror")
    assert sante.due()[0] is False                       # nouvel essai seulement 15 min après l'échec
    mem.execute("UPDATE runs SET started_at=?, ended_at=? WHERE error LIKE 'hors ligne%'", (ago(0.5), ago(0.5)))
    assert sante.due()[0] is True


def test_alert_distinguishes_not_run_failed_and_nothing_published(mem):
    run(mem, 2, 1.9, published=0)
    h = sante.health()
    assert h["alert"] is None and "rien de nouveau" in h["note"]     # réussi sans rien publier : pas une panne
    mem.execute("DELETE FROM runs")
    run(mem, 30, 29.9, published=3)
    h = sante.health()
    assert h["alert"]["kind"] == "non exécuté" and "aucun n'a été lancé" in h["alert"]["text"]
    run(mem, 2, 1.5, error="APIConnectionError: Connection error.")
    run(mem, 1, 0.9, error="hors ligne : gaierror")
    h = sante.health()
    assert h["alert"]["kind"] == "en échec" and "2 tentatives" in h["alert"]["text"] and "hors ligne" in h["alert"]["text"]


def test_frozen_run_counts_as_abandoned(mem):
    run(mem, 20)                                         # commencé, jamais fini (machine mise en veille)
    assert sante.kind(dict(mem.execute("SELECT * FROM runs").fetchone())) == "abandonné"
    assert sante.due()[0] is True
