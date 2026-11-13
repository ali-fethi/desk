"""Enquête : comparaisons cohérentes, vérification des constats, règle point-in-time."""
import sqlite3

import pytest

from veille import db, enquete, kb


@pytest.fixture()
def q(monkeypatch):
    c = sqlite3.connect(":memory:", check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.executescript(db.SCHEMA)
    c.executescript(kb.SCHEMA)
    monkeypatch.setattr(db, "_conn", c)
    ev = {"id": "ev_x", "source_published_at": "2026-11-12T08:00:00Z", "detected_at": "2026-11-12T09:00:00Z", "figures": [], "sources": [], "card": {}}
    inq = enquete.Inquiry(ev, "inv_t")
    inq.add("e:coupon", label="Coupon", value=5.0, unit="%", available_at=inq.as_of, kind="fait")
    inq.add("v_bund5", label="AAA 5 ans", value=3.10, unit="%", available_at="2026-11-12T00:00:00Z", kind="fait", currency="EUR")
    inq.add("v_ust5", label="Treasury 5 ans", value=4.0, unit="%", available_at="2026-11-12T00:00:00Z", kind="fait", currency="USD")
    return inq


def rate(p, dev="EUR", mat=5.3, sen="senior", d="2026-11-11", lib="x"):
    return {"preuve": p, "devise": dev, "maturite_ans": mat, "seniorite": sen, "date": d, "libelle": lib}


def test_spread_against_matching_sovereign(q):
    r = enquete.compare_rates(q, "spread", rate("e:coupon", lib="coupon"), rate("v_bund5", mat=5, sen="souverain", lib="AAA 5 ans"))
    assert r["ecart_pb"] == 190.0 and q.proofs[r["preuve"]]["kind"] == "calcul"


def test_incoherent_comparisons_are_refused(q):
    r = enquete.compare_rates(q, "spread", rate("e:coupon"), rate("v_bund5", mat=10, sen="souverain"))
    assert r["refuse"] and "maturités" in r["motifs"][0]
    r = enquete.compare_rates(q, "comparaison", rate("e:coupon"), rate("v_bund5", sen="subordonnée"))
    assert r["refuse"] and any("séniorités" in m for m in r["motifs"])
    with pytest.raises(ValueError):   # la preuve est en dollars : on ne peut pas la déclarer en euros
        enquete.compare_rates(q, "spread", rate("e:coupon"), rate("v_ust5", sen="souverain"))
    r = enquete.compare_rates(q, "spread", rate("e:coupon"), rate("v_bund5", sen="souverain", d="2026-11-20"))
    assert r["refuse"] and any("postérieure" in m for m in r["motifs"])


def test_unsupported_numbers_are_marked_unverified_never_hypothesis(q):
    k = enquete.compare_rates(q, "spread", rate("e:coupon"), rate("v_bund5", mat=5, sen="souverain"))["preuve"]
    res = enquete.verify(q, {"questions": [], "conclusion": "", "manque_decisif": [], "chiffres": [{"libelle": "Écart", "preuve": k}],
                             "representation": {"type": "none", "why": "", "params_json": "{}"},
                             "constats": [{"question": 0, "texte": "Le coupon de 5 % dépasse de 190 pb le taux AAA à 5 ans (3,1 %).", "nature": "calcul", "preuves": [k]},
                                          {"question": 0, "texte": "Le spread de Stellantis est de 145 pb.", "nature": "fait", "preuves": ["v_bund5"]},
                                          {"question": 0, "texte": "Un prix sous le pair relèverait le coût.", "nature": "hypothese", "preuves": []}]})
    n = [c["nature"] for c in res["constats"]]
    assert n == ["calcul", "non_verifie", "hypothese"] and "145" in res["constats"][1]["alerte"]
    assert {"e:coupon", "v_bund5", k} <= set(res["preuves"])


def test_knowledge_base_reads_are_point_in_time(q):
    db.x("INSERT INTO kb_values VALUES ('v1','acme','c','Dette',10,'EUR',NULL,'2025-12-31',NULL,'ESEF','', 's','2026-03-01T00:00:00Z','')")
    db.x("INSERT INTO kb_values VALUES ('v2','acme','c','Dette',12,'EUR',NULL,'2025-12-31',NULL,'ESEF','', 's','2026-12-01T00:00:00Z','')")  # révision publiée après
    rows = kb.values("acme", "2026-11-12T08:00:00Z", concepts=["c"])
    assert [r["value"] for r in rows] == [10]
    db.x("INSERT INTO kb_docs (id, entity, kind, title, url, available_at, text) VALUES ('d_late','acme','SEC 8-K','t','u','2026-11-13T00:00:00Z','x')")
    with pytest.raises(ValueError, match="après"):
        kb.doc_text("d_late", "2026-11-12T08:00:00Z")


def test_dates_and_durations_are_not_figures():
    assert enquete._numbers("le 12 novembre 2026, un taux de 3,13 % sur environ 5,3 ans") == [3.13]


def test_amounts_in_m_and_bn_are_put_on_one_scale():
    out = enquete._same_scale([{"label": "émis", "value": 750, "unit": "M€"}, {"label": "dette", "value": 4.633, "unit": "Md€"}])
    assert out[1]["unit"] == "M€" and abs(out[1]["value"] - 4633) < 1e-9


def test_percent_and_basis_points_are_the_same_figure(q):
    assert enquete._supported(310, [q.proofs["v_bund5"]], q.proofs)


def test_slash_dates_are_not_figures():
    assert enquete._numbers("au 27/09/2026, entre le 12/10 et le 06/11, 14,6 Md$") == [14.6]


def test_figure_read_in_an_extract_can_feed_a_calculation(q):
    q.add("d_x@0", label="Communiqué", text="Total debt of $14,620 million at quarter end", available_at=q.as_of, kind="extrait")
    assert q.fig_of("d_x@0|14620|M$")["value"] == 14620
    with pytest.raises(ValueError):
        q.fig_of("d_x@0|15000|M$")


def test_spreads_in_basis_points_compare_with_percent_rates(q):
    q.add("e:spread", label="Spread 2036", value=95, unit="pb", available_at=q.as_of, kind="fait")
    q.add("v_idx", label="OAS A", value=0.77, unit="%", available_at=q.as_of, kind="fait", currency="USD")
    r = enquete.compare_rates(q, "comparaison", rate("e:spread", dev="USD", mat=10, sen="senior"), rate("v_idx", dev="USD", mat=10, sen="senior"))
    assert r["ecart_pb"] == 18.0


def test_secondary_sources_never_prove_and_reference_press_is_reported(q):
    q.add("w_blog", label="blog", text="Le spread est de 140 pb.", kind="extrait", niveau="secondaire", source="tradingview.com")
    q.add("w_ft", label="FT", text="The bonds priced at 99.5 to yield 5.1%.", kind="extrait", niveau="reference", source="Financial Times")
    res = enquete.verify(q, {"questions": [], "conclusion": "", "manque_decisif": [], "chiffres": [], "representation": {"type": "none", "why": "", "params_json": "{}"},
                             "constats": [{"question": 0, "texte": "Le spread est de 140 pb.", "nature": "fait", "preuves": ["w_blog"]},
                                          {"question": 0, "texte": "Émise à 99,5, rendement 5,1 %.", "nature": "fait", "preuves": ["w_ft"]}]})
    a, b = res["constats"]
    assert a["nature"] == "non_verifie" and a["preuves"] == []
    assert b["nature"] == "rapporte" and b["attribution"] == "Financial Times"


def test_peers_must_share_sector_and_rating_band(q):
    q.add("v_meta", label="Meta 2031", value=4.3, unit="%", available_at=q.as_of, kind="fait")
    r = enquete.compare_rates(q, "comparaison", {**rate("e:coupon"), "secteur": "automobile", "notation": "BBB-"},
                              {**rate("v_meta", mat=5), "secteur": "technologie", "notation": "AA-"})
    assert r["refuse"] and any("secteurs" in m for m in r["motifs"]) and any("notations" in m for m in r["motifs"])


def test_source_tiers():
    from veille.web import tier_of, tier_of_item
    assert tier_of("https://www.reuters.com/x")[0] == "reference"
    assert tier_of("https://www.globenewswire.com/x")[0] == "officiel"
    assert tier_of("https://ir.tesla.com/x", "Tesla")[0] == "officiel"
    assert tier_of("https://www.teslarati.com/x", "Tesla")[0] == "secondaire"
    assert tier_of_item({"url": "https://news.google.com/rss/x", "publisher": "Bloomberg (via Google Actualités)"}) == ("reference", "Bloomberg")
    assert tier_of_item({"url": "https://news.google.com/rss/x", "publisher": "Some Blog (via Google Actualités)"})[0] == "secondaire"


def test_a_web_page_is_primary_only_for_its_own_actor_and_date():
    from veille.editorial import is_primary_for
    g = {"company": "", "histoire": "AIE : retour du marché pétrolier en excédent", "items": [{"published_at": "2026-11-13T08:00:00Z"}]}
    assert not is_primary_for("https://blogs.worldbank.org/fr/opendata/x", "2026-11-13T09:00:00Z", g)[0]
    assert is_primary_for("https://www.iea.org/reports/oil-market-report-november-2026", "2026-11-13T09:00:00Z", g)[0]
    g2 = {"company": "BCE", "histoire": "BCE : poste de chef économiste", "items": [{"published_at": "2026-11-13T08:00:00Z"}]}
    assert not is_primary_for("https://www.imf.org/external/pubs/ft/fandd/fre/1999/03/pdf/issing.pdf", None, g2)[0]
    assert not is_primary_for("https://www.ecb.europa.eu/press/pr/date/1999/x.html", "1999-03-01T00:00:00Z", g2)[0]
    g3 = {"company": "Renault", "histoire": "Renault : émission obligataire", "items": [{"published_at": "2026-11-13T07:00:00Z"}]}
    assert is_primary_for("https://www.renaultgroup.com/news/x", "2026-11-13T07:00:00Z", g3)[0]
