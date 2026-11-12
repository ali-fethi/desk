"""Orchestration du professeur, testée avec le fournisseur « replay » (déterministe, sans réseau).
Ces tests valident les outils, le vérificateur de chiffres, le contrôle temporel et les modes — pas la qualité du modèle réel."""
import json
import os
import tempfile

from server.evidence import Evidence
from server.professor import Professor

ev = Evidence()
MODEL = {"cells": [
    {"addr": "B11", "label": "Duration HTM", "kind": "fact", "fact": "k_htm_duration", "value": 6.2, "nature": "original"},
    {"addr": "B17", "label": "Choc de taux", "kind": "hyp", "value": 100, "nature": "hypothesis"},
    {"addr": "B19", "label": "Convexité HTM", "kind": "hyp", "formula": "=B11*2", "value": 12.4, "nature": "hypothesis"},
]}


def prof_with(script):
    f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump(script, f); f.close()
    os.environ["LLM_PROVIDER"] = "replay"
    os.environ["DESK_REPLAY_SCRIPT"] = f.name
    p = Professor(ev)
    os.environ["LLM_PROVIDER"] = "anthropic"
    return p


def test_numbers_verified_against_tool_results():
    p = prof_with([
        {"tool_uses": [{"name": "query_evidence", "input": {"ids": ["c_htm_unrealized_loss", "k_equity"]}},
                       {"name": "run_calc", "input": {"name": "price_change_duration", "args": {"duration": 6.2, "shock_bp": 100}}}]},
        {"text": "La perte latente HTM atteint 15 158 M$ [c_htm_unrealized_loss] pour 16 004 M$ de fonds propres [k_equity]. "
                 "Un choc de +100 pb donne environ -6,2 % [calc]. Un chiffre inventé : 37,5 %."},
    ])
    t = p.ask("Quelle est la perte latente ?", {"snapshot": "A", "mode": "copilot", "model": MODEL})["turn"]
    by = {n["text"]: n["verified"] for n in t["numbers"]}
    assert {n["text"]: n["status"] for n in t["numbers"]}["37,5 %"] == "unverified"
    assert by["15 158 M$"] and by["16 004 M$"] and by["-6,2 %"]
    assert by["37,5 %"] is False
    assert "c_htm_unrealized_loss" in t["cited_ids"]


def test_tools_respect_snapshot():
    p = prof_with([{"tool_uses": [{"name": "query_evidence", "input": {"ids": ["e_afs_loss"]}},
                                  {"name": "read_document", "input": {"source_id": "fdic-pr23016"}},
                                  {"name": "search_documents", "input": {"query": "Bank Term Funding Program"}}]},
                   {"text": "Rien à cette date."}])
    t = p.ask("Que sait-on de la vente ?", {"snapshot": "A", "mode": "copilot"})["turn"]
    outs = [json.loads(x["output_preview"]) if x["output_preview"].endswith("}") else x["output_preview"] for x in t["tools"]]
    assert '"facts": []' in t["tools"][0]["output_preview"] and "e_afs_loss" in t["tools"][0]["output_preview"]  # signalé non visible
    assert "postérieur" in t["tools"][1]["output_preview"]
    assert all(s in ("10k-2022",) or s.startswith("fomc") for s in __import__("re").findall(r'"source_id": "([^"]+)"', t["tools"][2]["output_preview"]))


def test_leak_retry_then_flag():
    p = prof_with([{"text": "La BTFP du 12 mars 2023 change tout."}, {"text": "La BTFP, encore."}])
    t = p.ask("Et ensuite ?", {"snapshot": "A", "mode": "copilot"})["turn"]
    assert t["leak_retry"] and t["leaks"]
    p = prof_with([{"text": "La BTFP du 12 mars 2023 change tout."}, {"text": "À cette date, je ne peux raisonner que sur des scénarios."}])
    t = p.ask("Et ensuite ?", {"snapshot": "A", "mode": "copilot"})["turn"]
    assert t["leak_retry"] and not t["leaks"]
    p = prof_with([{"text": "La BTFP du 12 mars 2023 aide les banques."}])
    t = p.ask("BTFP ?", {"snapshot": "B", "mode": "copilot"})["turn"]
    assert not t["leaks"]


def test_copilot_proposes_never_on_sourced_cell():
    p = prof_with([{"tool_uses": [{"name": "propose_model_change", "input": {"cell": "B11", "new_value": 7, "rationale": "x"}},
                                  {"name": "propose_model_change", "input": {"cell": "B17", "new_value": 200, "rationale": "Tester un choc plus sévère."}}]},
                   {"text": "Je propose un choc de 200 pb."}])
    t = p.ask("Teste un autre choc", {"snapshot": "A", "mode": "copilot", "model": MODEL})["turn"]
    assert "cellule sourcée" in t["tools"][0]["error"]
    assert len(t["suggestions"]) == 1 and t["suggestions"][0]["cell"] == "B17" and t["suggestions"][0]["status"] == "proposée"
    assert t["suggestions"][0]["before"]["value"] == 100 and t["suggestions"][0]["after"]["value"] == 200
    sg = p.set_suggestion_status("A", t["suggestions"][0]["id"], "refusée")
    assert sg["status"] == "refusée"


def test_learning_mode_flags_without_fixing():
    p = prof_with([{"tool_uses": [{"name": "propose_model_change", "input": {"cell": "B19", "new_formula": "=1", "rationale": "x"}},
                                  {"name": "flag_issue", "input": {"cell": "B19", "issue": "La convexité utilisée ne tient pas compte des MBS.",
                                                                   "question": "Que fait l'option de remboursement anticipé quand les taux montent ?"}}]},
                   {"text": "Regarde la cellule B19 : quelle hypothèse fais-tu sur les MBS ?"}])
    t = p.ask("Mon modèle est-il bon ?", {"snapshot": "A", "mode": "learning", "model": MODEL})["turn"]
    assert "copilote" in t["tools"][0]["error"]
    assert not t["suggestions"] and len(t["flags"]) == 1


def test_conversation_is_per_snapshot():
    p = prof_with([{"text": "Réponse sur B."}])
    p.reset("B"); p.reset("A")
    p.ask("Question B", {"snapshot": "B", "mode": "copilot"})
    assert p.conversation("A")["turns"] == []
    assert len(p.conversation("B")["turns"]) == 1


def test_long_decimals_not_split_as_thousands():
    from server.verify import verify_numbers
    r = verify_numbers("Soit 16,597501 % du coût et 94,713822 % des fonds propres, ou 15 158 M$.", [{"a": 16.597501, "b": 94.713822, "c": 15158}])
    assert [(n["text"], n["verified"]) for n in r] == [("16,597501 %", True), ("94,713822 %", True), ("15 158 M$", True)]


def test_definition_mismatch_is_refused():
    """Exemple réel du 10-K FY2022 : 91 327 M$ = coût amorti brut, 91 321 M$ = valeur nette après 6 M$ de provision."""
    p = prof_with([{"tool_uses": [{"name": "query_evidence", "input": {"ids": ["x_htm_amortized_cost", "k_htm_carrying", "k_htm_allowance"]}}]},
                   {"text": "Le coût amorti des HTM est de 91 321 M$ [x_htm_amortized_cost]. Le coût amorti brut est de 91 327 M$ [x_htm_amortized_cost], "
                            "et la valeur nette au bilan de 91 321 M$ [k_htm_carrying] après 6 M$ de provision [k_htm_allowance]. Sans citation : le coût amorti atteint 91 321 M$."}])
    t = p.ask("HTM ?", {"snapshot": "A", "mode": "copilot"})["turn"]
    st = [(n["text"], n["status"]) for n in t["numbers"]]
    assert st == [("91 321 M$", "mismatch"), ("91 327 M$", "verified"), ("91 321 M$", "verified"), ("6 M$", "verified"), ("91 321 M$", "mismatch")], st


def test_metric_unit_and_period():
    from server.verify import verify_metrics
    tools = [{"facts": [{"id": "c_htm_unrealized_loss", "label": "Perte latente sur titres HTM", "value": 15158.0, "unit": "M$", "period": "31/12/2022"},
                        {"id": "k_deposits", "label": "Dépôts totaux, SVB Financial Group (consolidé)", "value": 173109.0, "unit": "M$", "period": "31/12/2022"}]}]
    st = lambda a: [(x["text"], x["status"]) for x in verify_metrics(a, tools)]
    assert st("La perte latente HTM est de 15 158 M$ [c_htm_unrealized_loss].") == [("15 158 M$", "verified")]
    assert st("La perte latente HTM est de 15,2 Md$ [c_htm_unrealized_loss].") == [("15,2 Md$", "verified")]
    assert st("La perte latente HTM est de 15 158 Md$ [c_htm_unrealized_loss].") == [("15 158 Md$", "mismatch")]   # unité
    assert st("Fin 2021, les dépôts totaux étaient de 173 109 M$ [k_deposits].") == [("173 109 M$", "mismatch")]  # période
    assert st("Fin 2022, les dépôts totaux étaient de 173 109 M$ [k_deposits].") == [("173 109 M$", "verified")]


def test_new_subject_numbers_oracle():
    """Faux positifs relevés en test réel sur Oracle : décimales françaises et année du nom de l'instrument."""
    from server.verify import verify_metrics
    tools = [{"facts": [
        {"id": "o_b2046_coupon", "label": "Oracle, obligation 2046 : coupon", "value": 8.65, "unit": "%", "period": "émission du 2 nov. 2026"},
        {"id": "o_b2046_ytm", "label": "Oracle, obligation 2046 : rendement à l'échéance à l'émission", "value": 8.667, "unit": "%", "period": "émission du 2 nov. 2026"},
        {"id": "o_b2046_spread", "label": "Oracle, obligation 2046 : spread sur le Treasury de référence", "value": 335.0, "unit": "pb", "period": "émission du 2 nov. 2026"},
        {"id": "o_b2029_ytm", "label": "Oracle, obligation 2029 : rendement à l'échéance à l'émission", "value": 7.062, "unit": "%", "period": "émission du 2 nov. 2026"}]},
        {"quote": "Yield to Maturity: | 8.667%  Principal Amount: | $1,500,000,000"}]
    st = lambda a: [(x["text"], x["status"]) for x in verify_metrics(a, tools)]
    assert st("La tranche 2046 porte un coupon de 8,65 % [o_b2046_coupon].") == [("8,65 %", "verified")]
    assert st("Son rendement à l'émission est de 8,667 % [o_b2046_ytm].") == [("8,667 %", "verified")]
    assert st("Le spread de la tranche 2046 est de +335 pb [o_b2046_spread].") == [("+335 pb", "verified")]
    assert st("La tranche 2046 rend 8,667 % [o_b2029_ytm].")[0][1] == "mismatch"   # mauvaise tranche citée
    assert st("Fin 2025, le rendement 2046 était de 8,667 % [o_b2046_ytm].")[0][1] == "mismatch"  # période fausse
