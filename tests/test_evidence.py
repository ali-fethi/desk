"""Couche de preuves : provenance complète et point-in-time strict."""
import json
import sqlite3

import pytest

from server.evidence import DB_PATH, Evidence

ev = Evidence()
SNAPS = ["A", "A2", "B"]


def test_build_checks_all_passed():
    db = sqlite3.connect(DB_PATH)
    bad = db.execute("SELECT check_name, detail FROM build_log WHERE status!='OK'").fetchall()
    n = db.execute("SELECT COUNT(*) FROM build_log").fetchone()[0]
    assert n > 200 and not bad, bad


@pytest.mark.parametrize("snap", SNAPS)
def test_no_fact_event_source_after_cutoff(snap):
    cut = ev.cutoff(snap)
    assert all(f["published_at"] <= cut for f in ev.facts(snap))
    assert all(e["published_at"] <= cut for e in ev.events(snap))
    assert all((s["published_at"] or "") <= cut for s in ev.sources(snap))


@pytest.mark.parametrize("snap", SNAPS)
def test_series_vintage_never_after_snapshot(snap):
    d = ev.snapshot(snap)["date"]
    for s in ev.series_list():
        data = ev.series(snap, s["id"])
        assert all(o["date"] <= d for o in data["obs"]), s["id"]
        assert all(o["known_by"] <= d for o in data["obs"]), s["id"]


@pytest.mark.parametrize("snap", SNAPS)
def test_every_fact_has_full_provenance(snap):
    for f in ev.facts(snap):
        for k in ("value", "unit", "nature", "period", "published_at", "definition", "verification", "verification_label"):
            assert f.get(k) not in (None, ""), (f["id"], k)
        assert f["nature"] in ("original", "calculated", "hypothesis", "interpretation", "simulation")
        if f["nature"] == "original":
            assert f["source"] and f["source"]["url"], f["id"]
        if f["verification"] in ("doc_anchored", "doc_xbrl"):
            assert f["block_id"] and f["quote"], f["id"]


def test_snapshot_A_hides_later_material():
    ids = {f["id"] for f in ev.facts("A")}
    assert "e_afs_loss" not in ids and "f_bank_deposits" not in ids and "b_esf_backstop" not in ids
    assert "c_htm_unrealized_loss" in ids
    assert not any(e["id"] in ("ev-fdic-close", "ev-btfp", "ev-8k-0308") for e in ev.events("A"))
    assert ev.source("A", "fdic-pr23016") is None
    assert "btfp" not in {e["id"] for e in ev.entities("A")}
    names = " ".join(e["name"] + " " + (e["explain"] or "") for e in ev.entities("A")).lower()
    for w in ("chute", "faillite", "fermée", "btfp", "bridge bank"):
        assert w not in names, w
    for q in ("BTFP", "receiver", "bridge", "Chapter 11", "systemic"):
        assert not [r for r in ev.search("A", q) if r["kind"] != "entité" or r["id"] == "btfp"], q
        assert all(ev.source("A", h["source_id"]) for h in ev.search_blocks("A", q)), q


def test_snapshot_B_shows_crisis_and_revisions():
    ids = {f["id"] for f in ev.facts("B")}
    assert {"e_afs_loss", "f_bank_deposits", "b_esf_backstop"} <= ids
    d = ev.diff("A", "B")
    h8 = next(s for s in d["series"] if s["series_id"] == "DPSACBW027SBOG")
    assert h8["revised"], "le H.8 doit montrer des révisions entre vintages"
    assert d["new_events"] and d["new_facts"]


def test_known_values_against_sources():
    f = {x["id"]: x["value"] for x in ev.facts("B")}
    assert f["x_htm_amortized_cost"] == 91327 and f["k_htm_fv"] == 76169 and f["c_htm_unrealized_loss"] == 15158
    assert f["k_htm_duration"] == 6.2 and f["k_cet1_ratio"] == 12.05 and f["e_afs_sold"] == 21
    assert ev.series_point("A", "DGS2")["value"] == 4.78 and ev.series_point("A", "DGS2")["period"] == "2023-02-24"
    assert ev.series_point("B", "WLCFLPCL")["value"] == 152853


def test_2026_snapshots_point_in_time():
    o1 = {f["id"] for f in ev.facts("O1")}
    o2 = {f["id"] for f in ev.facts("O2")}
    assert "o_eq_price" not in o1 and "o_b2029_ytm" not in o1 and "o_capex_q1fy27" in o1  # le 10-Q de septembre est déjà connu
    assert {"o_eq_price", "o_b2029_ytm", "c_o_disc_oct30"} <= o2
    f1 = {f["id"] for f in ev.facts("F1")}
    assert "f_vote_for_0916" not in f1 and "o_capex_fy26" in f1
    assert ev.series_point("F1", "DFEDTARU")["value"] == 3.75
    assert ev.series_point("F2", "DFEDTARU")["value"] == 3.75   # la hausse s'applique le 17 septembre
    assert ev.series_point("F3", "DFEDTARU")["value"] == 4.0
    titles = [e["title"] for e in ev.events("F3")]
    assert "FOMC : fourchette cible relevée à 3,75 – 4,00 %" in titles
