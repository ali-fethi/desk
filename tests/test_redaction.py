"""Rédacteur en chef : garde-fous appliqués par le code après la composition."""
import json
import sqlite3

import pytest

from veille import db, histoires, kb, redaction


@pytest.fixture()
def mem(monkeypatch):
    c = sqlite3.connect(":memory:", check_same_thread=False)
    c.row_factory = sqlite3.Row
    for sch in (db.SCHEMA, kb.SCHEMA, histoires.SCHEMA):
        c.executescript(sch)
    for col in ("statut", "story", "domain", "zone", "links", "quality", "angle", "page", "attribution"):
        c.execute(f"ALTER TABLE events ADD COLUMN {col} TEXT")
    monkeypatch.setattr(db, "_conn", c)
    db.upsert("sources", {"id": "s1", "url": "https://www.fnacdarty.com/x", "title": "Communiqué", "publisher": "Fnac Darty", "published_at": "2026-11-12",
                          "fetched_at": "", "text": "EP Group détient déjà à ce jour 69,3 % du capital et des droits de vote. Prix : 35 € par action.", "sha": ""})
    db.upsert("events", {"id": "ev_t", "item_id": "t", "title": "T", "status": "held", "reason": "chiffres sans citation vérifiée dans le texte : 4",
                         "source_published_at": "2026-11-12T07:00:00Z", "detected_at": "", "category": "fusions et acquisitions",
                         "card": {"headline": "H", "dek": "D", "points": [], "caveat": ""},
                         "figures": [{"id": "fig0", "label": "Prix", "value": 35, "unit": "€", "quote": "35 € par action", "raw": "35", "verified": True}],
                         "sources": [{"id": "s1", "role": "presse", "publisher": "Presse X", "url": "https://x"}], "mechanism": None})
    return c


def page(**kw):
    base = {"idee_centrale": "i", "profondeur": "riche", "titre": "EP Group contrôle Fnac Darty", "chapeau": "EP Group détient 69,3 % du capital.",
            "statut": "confirmé", "statut_detail": "", "pistes": [],
            "visuel_central": {"type": "mecanisme", "legende": "", "a_explorer": "", "params_json": json.dumps({"type": "controle", "detention_fig": "new0"})},
            "blocs": [{"type": "texte", "titre": "Prix", "corps": ["Le prix est de 35 €.", "La prime est de 27 %."], "approfondir": [], "items_json": "null"}],
            "nouveaux_chiffres": [{"label": "Participation", "raw": "69,3", "value": 69.3, "unit": "%", "period": "", "quote": "détient déjà à ce jour 69,3 % du capital", "source": 0}],
            "calculs": []}
    base.update(kw)
    return base


def test_guards(mem, monkeypatch):
    calls = []
    def fake(model, system, user, **k):
        calls.append(k.get("ref"))
        if k["ref"].endswith(":page"):
            return {"data": page(), "cost": 0.01}
        return {"data": {"passages": [{"chemin": "blocs.0.corps.1", "texte": "La prime est de 27 % selon un analyste."}]}, "cost": 0.0}  # la correction échoue
    monkeypatch.setattr(redaction, "call", fake)
    p = redaction.compose("ev_t")
    assert p["chapeau"] == "EP Group détient 69,3 % du capital."           # chiffre relevé et vérifié mot pour mot (virgule décimale)
    assert p["blocs"][0]["corps"] == ["Le prix est de 35 €."]               # nombre non sourcé : correction tentée, puis passage retiré
    assert p["statut"] == "rapporté"                                        # aucune source primaire : jamais « confirmé »
    assert p["visuel"]["mechanism"]["type"] == "controle" and p["visuel"]["mechanism"]["params"]["detention_fig"] == 1
    assert db.q("SELECT status FROM events WHERE id='ev_t'")[0]["status"] == "published"   # la page vérifiée peut paraître


def test_invalid_visual_is_dropped_and_lede_never_empty(mem, monkeypatch):
    bad = page(chapeau="Une prime de 41 % sur le cours.", visuel_central={"type": "mecanisme", "legende": "", "a_explorer": "",
                                                                         "params_json": json.dumps({"type": "controle", "detention_fig": "fig0"})})
    monkeypatch.setattr(redaction, "call", lambda *a, **k: {"data": bad if k["ref"].endswith(":page") else {"passages": []}, "cost": 0})
    p = redaction.compose("ev_t")
    assert p["visuel"] is None            # un prix en € n'est pas une participation en %
    assert p["chapeau"] == "D"            # chapeau non sourcé retiré : repli sur celui de l'analyste
