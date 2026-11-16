"""Un passage de veille : collecte → filtre → tri → remontée aux sources → analyse → publication.

Usage : python -m veille.run [--no-gdelt] [--max N] [--if-due]
"""
from __future__ import annotations

import argparse
import json
import threading
import time
import traceback

from dotenv import load_dotenv

from veille.config import MAX_ANALYSES_PER_RUN, PUBLISH_MIN_IMPORTANCE, ROOT  # noqa: F401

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
    from veille import sante
    up, why = sante.online()
    if not up:   # réveil technique (DarkWake) ou réseau absent : on le note, et on réessaie au bout de sante.RETRY_MIN minutes
        db.upsert("runs", {"id": rid, "started_at": db.now(), "ended_at": db.now(), "stats": {"skipped": "hors ligne"}, "error": f"hors ligne : {why}"})
        _running.release()
        return {"id": rid, "skipped": "hors ligne", "error": why}
    stats = {}
    db.upsert("runs", {"id": rid, "started_at": db.now()})
    err = None
    try:
        stats["collect"] = collect.collect(with_gdelt=with_gdelt)
        stats["filter"] = filters.run()
        try:
            stats["triage"] = analyse.triage()
            # rédaction : histoires choisies par note éditoriale et équilibre des domaines, vérifiées, puis analysées
            from veille import editorial
            stats["analyse"] = []
            for g in editorial.select(max_analyses):
                try:
                    stats["analyse"].append(editorial.publish(g))
                except BudgetExceeded:
                    raise
                except Exception as e:
                    ids = [i["id"] for i in g["items"]]
                    db.x(f"UPDATE items SET status='failed', reason=? WHERE id IN ({','.join('?' * len(ids))})", [f"{type(e).__name__}: {str(e)[:200]}"] + ids)
                    stats["analyse"].append({"histoire": g["histoire"], "error": f"{type(e).__name__}: {str(e)[:200]}"})
        except BudgetExceeded as e:
            stats["budget_stop"] = str(e)
        # enquêtes automatiques : seuil d'importance, sans quota ; le plafond du jour décide
        from veille import budget, enquete
        stats["enquetes"] = []
        for eid in enquete.auto_candidates():
            b = budget.status()
            if b["day_auto_spent_usd"] + enquete.ENQUETE_CAP_USD > b["day_cap_usd"] or b["month_remaining_usd"] < 3 * enquete.ENQUETE_CAP_USD:
                stats["enquetes"].append({"event": eid, "skipped": "budget du jour"})
                break
            inv = enquete.investigate(eid, "auto")
            stats["enquetes"].append({"event": eid, "status": inv["status"], "cost": round(inv["cost_usd"], 3)})
        # rattrapage : les pages restées simples faute de budget du jour sont recomposées dès que le budget le permet (3 par passage)
        stats["rattrapage"] = []
        from veille import redaction
        for r in db.q("SELECT id FROM events WHERE status='published' AND published_at >= datetime('now','-3 days') "
                      "AND json_extract(page,'$.simple') = 1 AND json_extract(page,'$.erreur_composition') IS NULL ORDER BY published_at DESC LIMIT 3"):
            b = budget.status()
            if b["day_auto_spent_usd"] + 0.15 > b["day_cap_usd"]:
                break
            p = redaction.ensure_page(r["id"], effort="medium")
            stats["rattrapage"].append({"event": r["id"], "simple": bool(p.get("simple"))})
        db.x("UPDATE items SET status='expired', reason='retenu mais pas analysé dans les 4 jours' WHERE status='kept' AND published_at < datetime('now','-4 days')")
    except Exception as e:
        err = f"{type(e).__name__}: {e}\n{traceback.format_exc()[-1500:]}"
    finally:
        stats["spent_month"] = spent()
        db.upsert("runs", {"id": rid, "ended_at": db.now(), "stats": stats, "error": err})
        _running.release()
    return {"id": rid, **stats, "error": err}


def scheduler():
    """Boucle du serveur : vérifie toutes les 10 min si un passage est dû (sante.due), le premier contrôle une minute après le démarrage."""
    def loop():
        time.sleep(60)
        while True:
            from veille import sante
            if sante.due()[0]:   # dernier passage réussi trop ancien, ou nouvel essai après un échec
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
    ap.add_argument("--if-due", action="store_true", help="ne lance le passage que s'il est dû (agent launchd, appelé toutes les 15 min)")
    a = ap.parse_args()
    if a.if_due:
        from veille import sante
        ok, why = sante.due()
        if not ok:
            print(f"{db.now()} pas de passage : {why}")
            sys.exit(0)
    print(json.dumps(run(a.max, not a.no_gdelt), ensure_ascii=False, indent=1, default=str))
