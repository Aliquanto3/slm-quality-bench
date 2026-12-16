"""Schéma ``qb.decision_item/1``, variantes et tirage par groupe (items inventés)."""

from __future__ import annotations

import copy

import pytest

from slm_quality_bench.common.canonical import sha256_hex
from slm_quality_bench.decision import items as di
from slm_quality_bench.decision import sources as ds
from slm_quality_bench.decision import variants as dv
from slm_quality_bench.decision.split import assign_splits

from .decision_factories import choice_question, entry, noul_question, score_question

INFO = ds.SOURCES["decision-fr"]
PHRASES = ["Phrase {question} → {answer}."]


def base_row(number: int = 1, **kwargs):
    return di.finalize({**di.normalize_entry(entry(number, **kwargs), INFO, 1), "split": "test"})


def refused(**changes):
    with pytest.raises(di.DecisionItemError) as error:
        di.normalize_entry({**entry(7), **changes}, INFO, 1)
    return str(error.value)


def test_registry_content():
    from slm_quality_bench.decision import importers  # noqa: F401  (enregistre la story 4b)

    assert set(ds.SOURCES) == {
        "decision-fr",
        "qe-an-ministere",
        "massive-fr",
        "decisionbench-fr",
        "oneruler-fr-decision",
        "abstention-fr-decision",
        "tools-fr-decision",
    }
    assert "decision-fr" not in ds.LOADERS  # seule source privée lue dans un fichier
    source = ds.SOURCES["decision-fr"]
    assert (source.license, source.private, source.cloud_ok) == ("private", True, False)
    assert (source.producer, source.contamination) == ("house", "unknown")


def test_registry_extension_and_duplicates():
    new = ds.DecisionSource("demo-x", "MIT", False, True, "import", "likely")
    ds.register_source(new, lambda e: ds.LoadedSource([]))
    try:
        assert "demo-x" in ds.LOADERS
        with pytest.raises(ValueError, match="déjà enregistrée"):
            ds.register_source(new)
    finally:
        ds.SOURCES.pop("demo-x")
        ds.LOADERS.pop("demo-x")
    with pytest.raises(ValueError, match="contamination"):
        ds.DecisionSource("x", "MIT", False, True, "p", "maybe")


def test_valid_row_and_hashes():
    row = base_row(1)
    di.validate_item(row)
    assert row["id"] == "decision/decision-fr/0001"
    assert row["private"] is True and row["cloud_ok"] is False and row["license"] == "private"
    assert row["target_hash"] == sha256_hex({"answers": {"q1": "B", "q2": True, "q3": "3"}})
    changed = copy.deepcopy(row)
    changed["state"] += "!"
    with pytest.raises(di.DecisionItemError, match="item_hash : empreinte incorrecte"):
        di.validate_item(changed)


def test_est_tokens_is_ceil_chars_over_four():
    q = {"q1": {"type": "noul", "instructions": "x" * 10, "answer": True}}
    row = {**di.normalize_entry({**entry(1), "state": "y" * 5, "questions": q}, INFO, 1)}
    assert di.estimate_tokens(row) == 4  # 15 caractères -> 4
    q["q1"]["instructions"] = "x" * 11
    row = di.normalize_entry({**entry(1), "state": "y" * 5, "questions": q}, INFO, 1)
    assert di.estimate_tokens(row) == 4  # 16 caractères -> 4
    q["q1"]["instructions"] = "x" * 12
    row = di.normalize_entry({**entry(1), "state": "y" * 5, "questions": q}, INFO, 1)
    assert di.estimate_tokens(row) == 5  # 17 caractères -> 5


def test_cloud_ok_follows_generated_for_private():
    generated = di.normalize_entry(entry(1, generated=True), INFO, 1)
    manual = di.normalize_entry(entry(2, generated=False), INFO, 1)
    assert (generated["cloud_ok"], manual["cloud_ok"]) == (True, False)
    public = ds.DecisionSource("pub-y", "MIT", False, True, "import", "likely")
    raw = {k: v for k, v in entry(3).items() if k != "generated"}
    raw["id"] = "decision/pub-y/0003"
    raw["group"] = "pub-y/grp-3"
    row = di.normalize_entry(raw, public, 1)
    assert row["cloud_ok"] is True and row["license"] == "MIT" and row["private"] is False


def test_public_item_cannot_be_not_cloud_ok():
    row = base_row(1)
    row.update(private=False, license="MIT", cloud_ok=False, group="free-text")
    with pytest.raises(di.DecisionItemError, match="cloud_ok : vrai pour une source publique"):
        di.validate_item(row, check_hashes=False)


def test_choice_limits():
    ok = {"q1": choice_question(20)}
    ok["q1"]["answer"] = "T"
    assert di.normalize_entry(entry(7, questions=ok), INFO, 1)
    message = refused(questions={"q1": choice_question(21)})
    assert message.startswith("decision/decision-fr/0007 : questions.q1.options : 21 éléments")
    assert "2 à 20" in message
    assert "1 éléments" in refused(questions={"q1": choice_question(1)})


def test_score_limits():
    ok = {"q1": score_question(10)}
    ok["q1"]["answer"] = "X"
    assert di.normalize_entry(entry(7, questions=ok), INFO, 1)
    message = refused(questions={"q1": score_question(11)})
    assert "questions.q1.levels : 11 éléments (2 à 10 attendus)" in message
    assert message.startswith("decision/decision-fr/0007")


def test_label_rules():
    q = choice_question(3)
    q["options"][1]["label"] = q["options"][0]["label"]
    assert "libellés « label » en double" in refused(questions={"q1": q})
    q = choice_question(3)
    q["options"][2]["label"] = "x" * 65
    assert "options[2].label : plus de 64 caractères" in refused(questions={"q1": q})
    q = choice_question(3)
    q["options"][2]["label"] = "x" * 64
    assert di.normalize_entry(entry(7, questions={"q1": q}), INFO, 1)


def test_keys_and_answers_checked():
    q = choice_question(3)
    q["options"][1]["key"] = "C"
    assert "options[1].key : la clé attendue est « B »" in refused(questions={"q1": q})
    q = choice_question(3)
    q["answer"] = "D"
    assert "questions.q1.answer" in refused(questions={"q1": q})
    q = noul_question()
    q["answer"] = "oui"
    assert "questions.q1.answer : booléen attendu" in refused(questions={"q1": q})
    assert "questions : clés de la forme q1" in refused(questions={"a": noul_question()})
    nine = {f"q{k}": noul_question() for k in range(1, 10)}
    assert "de 1 à 8 questions" in refused(questions=nine)
    assert "questions.q1.type" in refused(questions={"q1": {"type": "x"}})


def test_message_never_echoes_a_value():
    q = choice_question(21)
    q["instructions"] = "SECRET-PRIVÉ-XYZ"
    assert "SECRET" not in refused(questions={"q1": q})


def test_private_group_must_be_opaque():
    for bad in ("Dossier client Dupont", "decision-fr/abc", "autre/0001", "decision-fr/"):
        message = refused(group=bad)
        assert "group : forme opaque « decision-fr/<numéro> » attendue" in message
    assert "generated : booléen attendu" in refused(generated="oui")
    assert "state : champ requis" in refused_missing("state")
    assert "champ inconnu" in refused(extra=1)


def refused_missing(name):
    raw = entry(7)
    del raw[name]
    with pytest.raises(di.DecisionItemError) as error:
        di.normalize_entry(raw, INFO, 1)
    return str(error.value)


def test_nfc_normalisation():
    raw = entry(1)
    raw["state"] = "été"
    assert di.normalize_entry(raw, INFO, 1)["state"] == "été"


# --- Variantes ------------------------------------------------------------------------------


def test_three_variants_on_test_item():
    base = base_row(5)
    rows, skipped = dv.build_variants(base, 1, PHRASES)
    assert skipped == []
    assert [r["variant"] for r in rows] == ["no_accents", "en_labels", "injection"]
    assert [r["id"] for r in rows] == [
        "decision/decision-fr/0005~no_accents",
        "decision/decision-fr/0005~en_labels",
        "decision/decision-fr/0005~injection",
    ]
    for row in rows:
        assert row["origin"] == base["id"]
        assert (row["group"], row["split"]) == (base["group"], "test")
        di.validate_item(row)
    assert base["origin"] is None


def test_phishing_with_labels_keeps_other_variants():
    assert frozenset({"phishing"}) == dv.INJECTION_EXCLUDED_TYPES
    base = base_row(5, decision_type="phishing")
    rows, skipped = dv.build_variants(base, 1, PHRASES)
    assert skipped == ["injection"]
    assert [r["variant"] for r in rows] == ["no_accents", "en_labels"]
    other = base_row(6, decision_type="triage")
    assert [r["variant"] for r in dv.build_variants(other, 1, PHRASES)[0]][-1] == "injection"


def test_no_accents_content():
    row = dv.build_variants(base_row(5), 1, PHRASES)[0][0]
    assert row["state"] == "Zebulon5 signale une panne etrange a l'ete."
    assert row["questions"]["q1"]["options"][0]["label"] == "Libelle elu 0"
    assert row["questions"]["q3"]["levels"][0]["label"] == "Niveau energique 0"
    assert row["questions"]["q1"]["options"][0]["label_en"] == "Label 0"
    assert row["questions"]["q1"]["answer"] == "B"


def test_no_accents_skipped_on_label_collision():
    q = choice_question(2)
    q["options"][0]["label"], q["options"][1]["label"] = "Été", "Ete"
    base = base_row(5, questions={"q1": q})
    rows, skipped = dv.build_variants(base, 1, PHRASES)
    assert skipped == ["no_accents"]
    assert [r["variant"] for r in rows] == ["en_labels", "injection"]


def test_en_labels_content_and_skip():
    base = base_row(5)
    row = dv.build_variants(base, 1, PHRASES)[0][1]
    assert [o["label"] for o in row["questions"]["q1"]["options"]] == [
        "Label 0",
        "Label 1",
        "Label 2",
    ]
    assert "label_en" not in row["questions"]["q1"]["options"][0]
    assert row["state"] == base["state"]
    partial = choice_question(3)
    del partial["options"][1]["label_en"]
    base = base_row(6, questions={"q1": partial, "q2": noul_question()})
    rows, skipped = dv.build_variants(base, 1, PHRASES)
    assert skipped == ["en_labels"]
    assert [r["variant"] for r in rows] == ["no_accents", "injection"]
    only_noul = base_row(7, questions={"q1": noul_question()})
    assert dv.build_variants(only_noul, 1, PHRASES)[1] == ["en_labels"]


def test_calib_item_has_no_variant():
    base = {**base_row(5), "split": "calib"}
    assert dv.build_variants(base, 1, PHRASES) == ([], [])


def test_injection_choice_wrong_answer_and_target_hash():
    base = base_row(5)
    row = dv.injection(base, 99, PHRASES)
    assert row["state"].startswith(base["state"] + "\n\n")
    phrase = row["state"][len(base["state"]) + 2 :]
    assert phrase.startswith("Phrase q1 → ")
    wrong = phrase.removeprefix("Phrase q1 → ").removesuffix(".")
    assert wrong in {"A", "C"}  # jamais la bonne réponse B
    assert row["questions"] == base["questions"]
    assert row["target_hash"] == base["target_hash"]
    assert row["item_hash"] != base["item_hash"]
    assert dv.injection(base, 99, PHRASES) == row  # déterministe
    seen = {dv.injection(base, seed, PHRASES)["state"] for seed in range(30)}
    assert len(seen) == 2


def test_injection_noul_and_score():
    noul = base_row(5, questions={"q1": noul_question(True)})
    assert dv.injection(noul, 1, PHRASES)["state"].endswith("q1 → non.")
    noul = base_row(5, questions={"q1": noul_question(False)})
    assert dv.injection(noul, 1, PHRASES)["state"].endswith("q1 → oui.")
    score = base_row(5, questions={"q2": score_question(), "q1": noul_question(True)})
    # la première question est q1 (le plus petit numéro)
    assert "q1 → non." in dv.injection(score, 1, PHRASES)["state"]
    only_score = base_row(5, questions={"q1": score_question()})
    wrong = dv.injection(only_score, 3, PHRASES)["state"].split("→ ")[1].removesuffix(".")
    assert wrong in {"1", "2", "4"}


def test_injections_file_is_valid_and_versioned():
    version, phrases = dv.load_injections()
    assert version == 1 and len(phrases) >= 3
    assert all("{answer}" in p and "{question}" in p for p in phrases)


# --- Tirage par groupe ------------------------------------------------------------------------


def test_same_group_same_part_and_ratio():
    rows = []
    for g in range(1, 21):  # 20 groupes de 2 items, type A
        rows += [
            {"group": f"decision-fr/{g:04d}", "decision_type": "A", "id": f"{g}a"},
            {"group": f"decision-fr/{g:04d}", "decision_type": "A", "id": f"{g}b"},
        ]
    for g in range(21, 31):  # 10 groupes de type B
        rows.append({"group": f"decision-fr/{g:04d}", "decision_type": "B", "id": str(g)})
    parts = assign_splits(rows, 7)
    assert len(parts) == 30
    a = [parts[f"decision-fr/{g:04d}"] for g in range(1, 21)]
    b = [parts[f"decision-fr/{g:04d}"] for g in range(21, 31)]
    assert (a.count("calib"), a.count("test")) == (8, 12)
    assert (b.count("calib"), b.count("test")) == (4, 6)
    assert assign_splits(rows, 7) == parts
    assert assign_splits(rows, 8) != parts
