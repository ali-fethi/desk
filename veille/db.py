"""Stockage de la veille (SQLite) : éléments bruts, sources, événements, appels de modèles, mémoire, gestes d'Ali."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid

from veille.config import DB_PATH

_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
  id TEXT PRIMARY KEY, source TEXT, publisher TEXT, kind TEXT, url TEXT, title TEXT, summary TEXT,
  published_at TEXT, fetched_at TEXT, cik TEXT, company TEXT, form TEXT, items TEXT,
  status TEXT, reason TEXT, triage TEXT, event_id TEXT, cluster TEXT, zone TEXT
);
CREATE INDEX IF NOT EXISTS items_status ON items(status);
CREATE INDEX IF NOT EXISTS items_cik ON items(cik, published_at);
CREATE TABLE IF NOT EXISTS sources (
  id TEXT PRIMARY KEY, url TEXT, title TEXT, publisher TEXT, published_at TEXT, fetched_at TEXT, text TEXT, sha TEXT
);
CREATE TABLE IF NOT EXISTS events (
  id TEXT PRIMARY KEY, item_id TEXT, title TEXT, category TEXT, importance REAL, card TEXT, figures TEXT, mechanism TEXT,
  sources TEXT, status TEXT, reason TEXT, source_published_at TEXT, detected_at TEXT, published_at TEXT, cost_usd REAL,
  company TEXT, rejected_figures INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS llm_calls (
  id TEXT PRIMARY KEY, at TEXT, month TEXT, model TEXT, purpose TEXT, ref TEXT, status TEXT,
  input_tokens INTEGER, output_tokens INTEGER, cache_read INTEGER, cache_write INTEGER, reserved_usd REAL, cost_usd REAL, error TEXT, origin TEXT
);
CREATE TABLE IF NOT EXISTS llm_cache (key TEXT PRIMARY KEY, model TEXT, response TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS views (id TEXT PRIMARY KEY, event_id TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS questions (id TEXT PRIMARY KEY, event_id TEXT, at TEXT, question TEXT, cost_usd REAL);
CREATE TABLE IF NOT EXISTS saved (id TEXT PRIMARY KEY, event_id TEXT, at TEXT, note TEXT, state TEXT);
CREATE TABLE IF NOT EXISTS feedback (id TEXT PRIMARY KEY, event_id TEXT, at TEXT, kind TEXT, note TEXT, url TEXT, diagnosis TEXT);
CREATE TABLE IF NOT EXISTS fetches (id TEXT PRIMARY KEY, at TEXT, month TEXT, host TEXT, url TEXT, bytes INTEGER, cached INTEGER, category TEXT, cost_usd REAL);
CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, started_at TEXT, ended_at TEXT, stats TEXT, error TEXT);
"""


def connect():
    # une connexion = un fil d'exécution (sqlite3.threadsafety == 1) ; autocommit, les écritures ouvrent leur transaction elles-mêmes
    c = sqlite3.connect(DB_PATH, timeout=30, isolation_level=None)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA busy_timeout=30000")
    return c


# Une connexion par fil d'exécution. Cause de l'erreur « file is not a database » du 13/11 : une connexion unique partagée par
# tous les fils (serveur, import, enquêtes) avec check_same_thread=False, alors que le module ne le permet pas (threadsafety 1),
# et des appels hors verrou (histoires.init, kb.init) ; reproduit : erreurs en rafale et plantages du processus (code 139).
# Chaque fil a désormais sa propre connexion ; SQLite (WAL, busy_timeout) arbitre les accès entre fils et entre processus.
_conn = None                     # remplacée par une base en mémoire dans les tests (connexion unique, mono-fil)
_local = threading.local()
_schema_done = False


def _ensure_schema(c):
    global _schema_done
    with _lock:
        if _schema_done:
            return
        c.execute("PRAGMA journal_mode=WAL")   # mode persistant du fichier : réglé une fois, par un seul fil
        c.executescript(SCHEMA)
        from veille.kb import SCHEMA as KB_SCHEMA
        from veille.histoires import SCHEMA as TH_SCHEMA
        c.executescript(KB_SCHEMA)
        c.executescript(TH_SCHEMA)
        for table, col, typ in (("items", "zone", "TEXT"), ("events", "zone", "TEXT"), ("events", "links", "TEXT"), ("events", "quality", "TEXT"),
                                ("events", "statut", "TEXT"), ("events", "story", "TEXT"), ("events", "domain", "TEXT"),
                                ("llm_calls", "origin", "TEXT"), ("events", "angle", "TEXT"), ("events", "attribution", "TEXT"), ("events", "page", "TEXT"), ("threads", "page", "TEXT"), ("events", "precedents", "TEXT")):
            if col not in {r[1] for r in c.execute(f"PRAGMA table_info({table})")}:
                c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
        c.commit()
        _schema_done = True


def conn():
    if _conn is not None:
        return _conn
    c = getattr(_local, "c", None)
    if c is None:
        c = _local.c = connect()
        _ensure_schema(c)
    return c


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def new_id(prefix):
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def q(sql, args=()):
    return [dict(r) for r in conn().execute(sql, args).fetchall()]


def _write(fn):
    """Écriture : verrou d'écriture pris d'emblée (BEGIN IMMEDIATE), ce qui évite les conflits de passage lecture → écriture ;
    entre processus (serveur, agent launchd), SQLite fait attendre jusqu'à busy_timeout."""
    with _lock:
        c = conn()
        if c.in_transaction:          # base de test en mémoire : déjà dans une transaction
            r = fn(c)
            c.commit()
            return r
        c.execute("BEGIN IMMEDIATE")
        try:
            r = fn(c)
            c.execute("COMMIT")
            return r
        except Exception:
            c.execute("ROLLBACK")
            raise


def x(sql, args=()):
    return _write(lambda c: c.execute(sql, args))


def many(sql, rows):
    return _write(lambda c: c.executemany(sql, rows))


def upsert(table, row: dict, key="id"):
    cols = list(row)
    vals = [json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v for v in row.values()]
    sql = (f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))}) "
           f"ON CONFLICT({key}) DO UPDATE SET {','.join(f'{c}=excluded.{c}' for c in cols if c != key)}")
    x(sql, vals)


def loads(row: dict, *fields):
    for f in fields:
        if row.get(f):
            try:
                row[f] = json.loads(row[f])
            except (TypeError, ValueError):
                pass
    return row
