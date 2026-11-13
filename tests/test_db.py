"""Base de la veille : une connexion par fil d'exécution (cause de l'erreur « file is not a database » du 13/11)."""
import threading

from veille import db


def test_concurrent_threads_each_get_their_own_connection(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "veille.db")
    monkeypatch.setattr(db, "_conn", None)
    monkeypatch.setattr(db, "_local", threading.local())
    monkeypatch.setattr(db, "_schema_done", False)
    errors, conns = [], set()

    def work(k):
        try:
            conns.add(id(db.conn()))
            for i in range(200):
                db.upsert("views", {"id": f"v{k}_{i}", "event_id": "e", "at": db.now()})
                db.q("SELECT COUNT(*) n FROM views")
                db.conn().executescript("CREATE TABLE IF NOT EXISTS t_test (a TEXT);")   # hors verrou : sans risque, connexion propre au fil
        except Exception as e:
            errors.append(repr(e))

    ts = [threading.Thread(target=work, args=(k,)) for k in range(5)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert errors == [] and len(conns) == 5
    assert db.q("SELECT COUNT(*) n FROM views")[0]["n"] == 1000
