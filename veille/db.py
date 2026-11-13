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
    c = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    return c


_conn = None


def conn():
    global _conn
    with _lock:
        if _conn is None:
            _conn = connect()
            _conn.executescript(SCHEMA)
            from veille.kb import SCHEMA as KB_SCHEMA
            from veille.histoires import SCHEMA as TH_SCHEMA
            _conn.executescript(KB_SCHEMA)
            _conn.executescript(TH_SCHEMA)
            for table, col, typ in (("items", "zone", "TEXT"), ("events", "zone", "TEXT"), ("events", "links", "TEXT"), ("events", "quality", "TEXT"),
                               ("events", "statut", "TEXT"), ("events", "story", "TEXT"), ("events", "domain", "TEXT"),
                               ("llm_calls", "origin", "TEXT"), ("events", "angle", "TEXT")):
                if col not in {r[1] for r in _conn.execute(f"PRAGMA table_info({table})")}:
                    _conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
            _conn.commit()
        return _conn


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def new_id(prefix):
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _retry(fn):
    """Une connexion restée dans un état incohérent (« file is not a database » alors que le fichier est sain, vu le 13/11
    après un arrêt du serveur pendant une écriture) est rouverte une fois ; toute autre erreur remonte."""
    global _conn
    try:
        return fn()
    except sqlite3.DatabaseError as e:
        if "file is not a database" not in str(e):
            raise
        with _lock:
            try:
                _conn.close()
            except Exception:
                pass
            _conn = None
        return fn()


def q(sql, args=()):
    def run():
        with _lock:
            return [dict(r) for r in conn().execute(sql, args).fetchall()]
    return _retry(run)


def x(sql, args=()):
    def run():
        with _lock:
            cur = conn().execute(sql, args)
            conn().commit()
            return cur
    return _retry(run)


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
