"""Faux positifs relevés le 12/11/2026 dans les conversations réelles : ils ne doivent pas revenir."""
from server.verify import verify_metrics

SPREADS = [{"facts": [
    {"id": "o_b2029_spread", "label": "Oracle, obligation 2029 : spread", "value": 240, "unit": "pb", "period": "émission du 2 nov. 2026"},
    {"id": "o_b2046_spread", "label": "Oracle, obligation 2046 : spread", "value": 335, "unit": "pb", "period": "émission du 2 nov. 2026"}]}]


def test_year_of_previous_number_does_not_leak_into_next_period():
    a = "Le spread croît avec la maturité, de +240 pb sur 2029 [o_b2029_spread] à +335 pb sur 2046 [o_b2046_spread]."
    assert [n["status"] for n in verify_metrics(a, SPREADS)] == ["verified", "verified"]


def test_cited_fact_not_read_in_this_turn_is_looked_up():
    a = "Le flux d'exploitation du T2 de l'exercice 2026 atteint 2,07 Md$ [c_o_cfo_q2fy26]."
    fact = {"id": "c_o_cfo_q2fy26", "label": "Oracle : flux de trésorerie d'exploitation, T2 de l'exercice 2026", "value": 2.07, "unit": "Md$", "period": "T2 de l'exercice 2026"}
    assert verify_metrics(a, [])[0]["status"] == "unverified"
    assert verify_metrics(a, [], lookup=lambda ids: [fact] if "c_o_cfo_q2fy26" in ids else [])[0]["status"] == "verified"


def test_true_unsourced_number_still_flagged():
    a = "Ajouter le terme de convexité réduit l'erreur de près de 80 pb de prix."
    assert verify_metrics(a, SPREADS)[0]["status"] == "unverified"
