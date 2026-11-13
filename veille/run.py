"""Un passage de veille : collecte → filtre → tri → remontée aux sources → analyse → publication.

Usage : python -m veille.run [--no-gdelt] [--max N]
"""
from __future__ import annotations

import argparse
import json
import threading
import time
import traceback

from dotenv import load_dotenv

from veille.config import MAX_ANALYSES_PER_RUN, PUBLISH_MIN_IMPORTANCE, ROOT, RUN_EVERY_HOURS

load_dotenv(ROOT / ".env")

from veille import analyse, collect, db, filters  # noqa: E402
from veille.llm import BudgetExceeded, spent  # noqa: E402

_running = threading.Lock()


def run(max_analyses: int = MAX_ANALYSES_PER_RUN, with_gdelt=True) -> dict:
    if not _running.acquire(blocking=False):
        return {"skipped": "un passage est déjà en cours"}
    # garde inter-processus (serveur et agent launchd) : un passage commencé il y a moins de 45 min et non terminé
    if db.q("SELECT 1 FROM runs WHERE ended_at IS NULL AND started_at >= strftime('%Y-%m-%dT%H:%M:%SZ','now','-45 minutes')"):
        _running.release()
        return {"skipped": "un autre processus fait déjà un passage"}
    # un passage resté sans fin depuis plus de 2 h est déclaré abandonné (processus tué ou machine en veille)
    db.x("UPDATE runs SET ended_at=?, error='abandonné : aucune fin enregistrée après 2 h' WHERE ended_at IS NULL AND started_at < strftime('%Y-%m-%dT%H:%M:%SZ','now','-2 hours')", (db.now(),))
    rid = db.new_id("run")
    stats = {}
    db.upsert("runs", {"id": rid, "started_at": db.now()})
    err = None
    try:
        stats["collect"] = collect.collect(with_gdelt=with_gdelt)
        stats["filter"] = filters.run()
        try:
            stats["triage"] = analyse.triage()
            stats["link"] = analyse.link_press()
            todo = db.q("SELECT * FROM items WHERE status='kept' AND kind != 'press' AND published_at >= datetime('now','-4 days')")
            todo = [t for t in todo if json.loads(t["triage"] or "{}").get("importance", 0) >= PUBLISH_MIN_IMPORTANCE]
            todo.sort(key=lambda t: t["published_at"], reverse=True)
            todo.sort(key=lambda t: json.loads(t["triage"])["importance"], reverse=True)
            stats["analyse"] = []
            for it in todo[:max_analyses]:
                try:
                    stats["analyse"].append({"item": it["id"], "title": it["title"], **analyse.analyse(it)})
                except BudgetExceeded:
                    raise
                except Exception as e:
                    db.x("UPDATE items SET status='failed', reason=? WHERE id=?", (f"{type(e).__name__}: {str(e)[:200]}", it["id"]))
                    stats["analyse"].append({"item": it["id"], "title": it["title"], "error": f"{type(e).__name__}: {str(e)[:200]}"})
        except BudgetExceeded as e:
            stats["budget_stop"] = str(e)
        # enquêtes automatiques : seuil d'importance, sans quota ; le plafond du jour décide
        from veille import budget, enquete
        stats["enquetes"] = []
        for eid in enquete.auto_candidates():
            b = budget.status()
            if b["day_spent_usd"] + enquete.ENQUETE_CAP_USD > b["day_cap_usd"] or b["month_remaining_usd"] < 3 * enquete.ENQUETE_CAP_USD:
                stats["enquetes"].append({"event": eid, "skipped": "budget du jour"})
                break
            inv = enquete.investigate(eid, "auto")
            stats["enquetes"].append({"event": eid, "status": inv["status"], "cost": round(inv["cost_usd"], 3)})
        db.x("UPDATE items SET status='expired', reason='retenu mais pas analysé dans les 4 jours' WHERE status='kept' AND published_at < datetime('now','-4 days')")
    except Exception as e:
        err = f"{type(e).__name__}: {e}\n{traceback.format_exc()[-1500:]}"
    finally:
        stats["spent_month"] = spent()
        db.upsert("runs", {"id": rid, "ended_at": db.now(), "stats": stats, "error": err})
        _running.release()
    return {"id": rid, **stats, "error": err}


def scheduler():
    """Boucle du serveur : un passage toutes les RUN_EVERY_HOURS heures, le premier une minute après le démarrage."""
    def loop():
        time.sleep(60)
        while True:
            last = db.q("SELECT started_at FROM runs ORDER BY started_at DESC LIMIT 1")
            due = True
            if last:
                from datetime import datetime, timezone
                age = (datetime.now(timezone.utc) - datetime.fromisoformat(last[0]["started_at"].replace("Z", "+00:00"))).total_seconds()
                due = age >= RUN_EVERY_HOURS * 3600
            if due:
                try:
                    run()
                except Exception:
                    traceback.print_exc()
            time.sleep(600)
    threading.Thread(target=loop, name="veille", daemon=True).start()


if __name__ == "__main__":
    import faulthandler
    import sys
    faulthandler.dump_traceback_later(1800, exit=True, file=sys.stderr)  # passage bloqué > 30 min : trace de pile dans le journal, puis arrêt
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-gdelt", action="store_true")
    ap.add_argument("--max", type=int, default=MAX_ANALYSES_PER_RUN)
    a = ap.parse_args()
    print(json.dumps(run(a.max, not a.no_gdelt), ensure_ascii=False, indent=1, default=str))
