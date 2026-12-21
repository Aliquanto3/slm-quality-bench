"""``score-decisions`` (story 5a) : paires, seuils, verdicts, robustesse, plafond, « décider ou
rédiger », latences, exclusions et déterminisme, sur une campagne de lignes inventées. Aucune
requête de modèle ; valeurs attendues écrites en dur."""

from __future__ import annotations

import json

import pytest

from slm_quality_bench.__main__ import main
from slm_quality_bench.common import paths
from slm_quality_bench.common.config import ConfigError
from slm_quality_bench.common.jsonl import read_jsonl, rewrite_jsonl
from slm_quality_bench.decision import campaign as dc
from slm_quality_bench.decision.items import finalize
from slm_quality_bench.decision.scoring import (
    NOT_MEASURED,
    SCORES_FILE,
    SUMMARY_FILE,
    CampaignInfo,
    Data,
    ModelInfo,
    decide_or_write_summary,
    make_units,
    measures,
    score_decisions,
    slice_of,
)
from slm_quality_bench.decision.sources import SOURCES, DecisionSource

from .decision_factories import choice_question, score_question

CAMPAIGN = "decision-score"
SET = "decision-fr-v1"
GROUPS = "gen-a"
STATE_TEXT = "Texte d'état secret"
HASH = "0" * 64
LIKELY = DecisionSource("likely-src", "cc0", False, True, "test", "likely")


def choice_a():
    question = choice_question(2)
    question["answer"] = "A"
    return question


def item(n, *, split, source="decision-fr", cloud_ok=False, origin_qid=None, variant="base"):
    base_id = f"decision/{source}/{n}"
    private = source == "decision-fr"
    return finalize(
        {
            "schema": "qb.decision_item/1",
            "id": base_id if variant == "base" else f"{base_id}~{variant}",
            "source": source,
            "license": "private" if private else "cc0",
            "private": private,
            "cloud_ok": cloud_ok or not private,
            "group": f"{source}/{(n + 1) // 2:04d}",
            "split": split,
            "variant": variant,
            "origin": None if variant == "base" else base_id,
            "origin_question_id": origin_qid,
            "decision_type": "triage",
            "state": f"{STATE_TEXT} {n}.",
            "questions": {"q1": choice_a()},
        }
    )


def d_probs(index):
    """D a raison pour les 60 premiers cas (confiance 0,81 à 0,99), tort ensuite (0,51 à 0,78)."""
    if index < 60:
        confidence = round(0.81 + 0.18 * index / 60, 6)
        return {"A": confidence, "B": round(1 - confidence, 6)}
    confidence = round(0.51 + 0.28 * (index - 60) / 40, 6)
    return {"A": round(1 - confidence, 6), "B": confidence}


def s_probs(index):
    """S a raison à 70 % (index % 10 < 7)."""
    return {"A": 0.7, "B": 0.3} if index % 10 < 7 else {"A": 0.3, "B": 0.7}


def row(model, engine, device, it, probs, *, status="ok", wall=0.2, backend="ollama", **extra):
    answers = {"q1": {"probabilities": probs, "label_mass": None}} if status == "ok" else {}
    return {
        "schema": "qb.decision/1",
        "key": f"{CAMPAIGN}|{model}|{device}|{it['id']}|all",
        "manifest": HASH,
        "campaign": CAMPAIGN,
        "model": model,
        "engine": engine,
        "backend": backend,
        "device": device,
        "item_id": it["id"],
        "split": it["split"],
        "variant": it["variant"],
        "decision_type": it["decision_type"],
        "mode": "all",
        "status": status,
        "answers": answers,
        "wall_s": wall,
        "tokens": {"input": 10},
        "model_reported": extra.pop("model_reported", None),
        "error": "panne du banc" if status == "error" else None,
        "created_at": extra.pop("created_at", "2026-12-16T10:00:00Z"),
        **extra,
    }


def model_entry(model_id, engine, backend="ollama", **extra):
    entry = {"id": model_id, "engine": engine, "backend": backend, "devices": ["gpu"], **extra}
    if backend == "gemini":
        entry["devices"] = ["cloud"]
    return entry


@pytest.fixture
def written(monkeypatch):
    """Campagne complète sur disque ; rend le dictionnaire des items par numéro."""
    monkeypatch.setitem(SOURCES, "likely-src", LIKELY)
    calib = [item(n, split="calib") for n in range(1, 201)]
    test = [
        item(
            n,
            split="test",
            cloud_ok=n <= 240,
            origin_qid=f"set-v3/q{n}" if n <= 210 else None,
        )
        for n in range(201, 401)
    ]
    extras = [item(411, split="test")]
    likely = [item(n, split="test", source="likely-src") for n in range(401, 406)]
    accents = [item(n, split="test", variant="no_accents") for n in range(201, 231)]
    items = calib + test + extras + likely + accents
    rewrite_jsonl(dc.items_path(SET), items)

    models = [
        model_entry("dec", "systemone", tag="dec:4b"),
        model_entry("dec2", "systemone", tag="dec2:4b"),
        model_entry("dec3", "systemone", tag="dec3:4b"),
        model_entry("slm", "slm_probs", tag="slm:1b"),
        model_entry("slm2", "slm_probs", tag="slm2:3b"),
        model_entry("gem", "systemone", "gemini", model="gemini-decision-2"),
    ]
    manifest = {
        "schema": "qb.decision_manifest/1",
        "campaign": CAMPAIGN,
        "blocking": {
            "set": {"id": SET, "set_hash": HASH, "items": len(items)},
            "seed": 20261216,
            "models": models,
            "harness_hash": HASH,
            "cloud_filter": {},
        },
        "informative": {},
    }
    dc.manifest_path(CAMPAIGN).parent.mkdir(parents=True, exist_ok=True)
    dc.manifest_path(CAMPAIGN).write_text(json.dumps(manifest), encoding="utf-8")

    rows = []
    for position, it in enumerate(calib + test):
        index = position % 100
        rows.append(row("dec", "systemone", "gpu", it, d_probs(index), wall=0.2))
        rows.append(row("slm", "slm_probs", "gpu", it, s_probs(index), wall=0.5))
        rows.append(row("dec2", "systemone", "gpu", it, s_probs(index)))
    for it in calib[:20] + test[:20]:
        index = int(it["id"].rsplit("/", 1)[1]) % 100
        rows.append(row("dec3", "systemone", "gpu", it, d_probs(index)))
    # Erreur du banc : exclue et comptée, jamais comptée fausse.
    rows.append(row("dec", "systemone", "gpu", extras[0], {}, status="error"))
    # Tranche contaminée : mesurée à part, hors des paires.
    for it in likely:
        rows.append(row("dec", "systemone", "gpu", it, {"A": 0.9, "B": 0.1}))
        rows.append(row("slm", "slm_probs", "gpu", it, {"A": 0.9, "B": 0.1}))
    # Robustesse : D se trompe sur 5 des 30 variantes sans accents (base juste).
    for number, it in enumerate(accents):
        probs = d_probs(number)
        if number < 5:
            probs = {"A": 0.1, "B": 0.9}
        rows.append(row("dec", "systemone", "gpu", it, probs))
    # Gemini : 40 items cloud_ok, 10 bloqués ; le reste juste.
    for number, it in enumerate(test[:40]):
        status = "blocked" if number % 4 == 3 else "ok"
        rows.append(
            row(
                "gem",
                "systemone",
                "cloud",
                it,
                {"A": 0.95, "B": 0.05},
                status=status,
                backend="gemini",
                model_reported="gemini-decision-2-preview-1216",
                created_at="2026-12-16T11:00:00Z",
                cost_usd=0.001,
            )
        )
    for number, it in enumerate(test[:10]):
        for suffix, probs in (("start", {"A": 0.9, "B": 0.1}), ("end", {"A": 0.8, "B": 0.2})):
            if suffix == "end" and number == 0:
                probs = {"A": 0.2, "B": 0.8}
            rows.append(
                row(
                    f"gem-replay-{suffix}",
                    "systemone",
                    "cloud",
                    it,
                    probs,
                    backend="gemini",
                    model_reported=f"gemini-decision-2-{suffix}",
                )
            )
    # Décider ou rédiger : slm2 n'a que des notes think_on.
    for it in test[:10]:
        rows.append(row("slm2", "slm_probs", "gpu", it, {"A": 0.6, "B": 0.4}))
    rewrite_jsonl(dc.decisions_path(CAMPAIGN), rows)

    def memory(model, vram, ram):
        return {
            "model": model,
            "device": "gpu",
            "vram_peak_mib": vram,
            "vram_baseline_mib": 500,
            "ram_peak_mib": ram,
            "ram_baseline_mib": 1000,
        }

    rewrite_jsonl(
        dc.memory_path(CAMPAIGN),
        [memory("dec", 3000, 4000), memory("dec", 3200, 3900), memory("slm", 2000, 2500)],
    )
    grading = []
    for number in range(201, 211):
        for track, score in (("think_off", 0.5), ("think_off", 0.7), ("think_on", 0.1)):
            seed = 1000 + len(grading)
            grading.append(
                {
                    "key": f"{GROUPS}|slm:1b|{track}|set-v3/q{number}|{seed}",
                    "status": "ok",
                    "score": score if number != 210 else None,
                }
            )
        grading.append(
            {"key": f"{GROUPS}|slm2:3b|think_on|set-v3/q{number}|1000", "status": "ok", "score": 1}
        )
    rewrite_jsonl(paths.grading_path(GROUPS), grading)
    return items


def run_scores(*extra):
    return main(["score-decisions", "--campaign", CAMPAIGN, *extra])


@pytest.fixture
def results(written):
    assert run_scores("--compare-campaigns", GROUPS) == 0
    folder = dc.decision_dir(CAMPAIGN)
    return (
        read_jsonl(folder / SCORES_FILE),
        json.loads((folder / SUMMARY_FILE).read_text(encoding="utf-8")),
    )


def find(records, **wanted):
    found = [r for r in records if all(r.get(k) == v for k, v in wanted.items())]
    assert len(found) == 1, (wanted, len(found))
    return found[0]


def pair(summary, decider, slm="slm", dtype="triage"):
    return find(
        summary["pairs"],
        decider=decider,
        slm=slm,
        device="gpu",
        slice="private",
        decision_type=dtype,
    )


# --- Seuil, cascade, témoin, verdicts -------------------------------------------------------


def test_threshold_is_tuned_on_calib_and_the_cascade_beats_the_random_baseline(results):
    _, summary = results
    record = pair(summary, "dec")
    assert record["calib"] == {
        "n": 200,
        "threshold": 0.601,
        "threshold_status": "found",
        "coverage": 0.87,
        "cascade_accuracy": 0.7,
        "decider_accuracy": 0.6,
        "slm_accuracy": 0.7,
    }
    test = record["test"]
    assert (test["n"], test["accepted"], test["coverage"]) == (200, 174, 0.87)
    assert test["cascade_accuracy"] == 0.7
    assert test["random_accuracy"] == 0.613
    assert (test["decider_accuracy"], test["slm_accuracy"]) == (0.6, 0.7)
    assert (test["oracle_accuracy"], test["oracle_coverage"]) == (0.88, 0.72)
    gap = record["gaps"]["cascade_minus_random"]
    assert gap["diff"] == 0.087
    assert 0 < gap["low"] < gap["diff"] < gap["high"]
    assert gap["p_holm"] < 0.05
    assert record["gaps"]["cascade_minus_slm"]["diff"] == 0.0
    assert record["verdict"] == "aiguillage utile"


def test_latency_and_memory_of_the_cascade(results):
    _, summary = results
    test = pair(summary, "dec")["test"]
    # D pour tous les cas (0,2 s) plus S pour les 26 cas renvoyés sur 200 (0,5 s).
    assert test["latency_s"] == {"cascade": 0.265, "decider": 0.2, "slm": 0.5}
    memory = test["memory_mib"]
    assert memory["cascade"] == {
        "vram_peak_mib": 5200,
        "vram_delta_mib": 4200,
        "ram_peak_mib": 6500,
        "ram_delta_mib": 4500,
    }
    assert memory["decider"]["vram_peak_mib"] == 3200  # le plus haut de deux passes


def test_decider_as_good_as_the_slm_suffices_alone(results):
    _, summary = results
    record = pair(summary, "dec2")
    assert record["calib"]["coverage"] == 1.0
    assert record["test"]["coverage"] == 1.0
    assert record["gaps"]["decider_minus_slm"]["diff"] == 0.0
    assert record["verdict"] == "la décision suffit seule"


def test_too_few_accepted_cases_are_not_conclusive(results):
    _, summary = results
    record = pair(summary, "dec3")
    assert record["calib"]["n"] == 20
    assert record["calib"]["threshold"] == 1.0
    assert record["calib"]["threshold_status"] == "too_few"
    assert record["test"]["accepted"] == 0
    assert record["verdict"] == "non concluant"


def test_contaminated_source_never_enters_a_head_figure(results):
    lines, summary = results
    assert (
        find(lines, model="dec", slice="contaminated", decision_type="triage", split="test")["n"]
        == 5
    )
    assert all(p["slice"] in ("private", "public") for p in summary["pairs"])
    assert all(r["slice"] in ("private", "public") for r in summary["robustness"])
    # Le cœur privé ne contient aucun des cinq cas contaminés.
    assert pair(summary, "dec")["test"]["n"] == 200


def test_slice_of_follows_the_registry(monkeypatch):
    monkeypatch.setitem(SOURCES, "likely-src", LIKELY)
    assert slice_of({"source": "decision-fr", "private": True}) == "private"
    assert slice_of({"source": "likely-src", "private": False}) == "contaminated"
    assert slice_of({"source": "inconnue", "private": False}) == "contaminated"
    unknown = DecisionSource("plain-src", "cc0", False, True, "test", "unknown")
    monkeypatch.setitem(SOURCES, "plain-src", unknown)
    assert slice_of({"source": "plain-src", "private": False}) == "public"


# --- Lignes de mesure, erreurs et blocages --------------------------------------------------


def test_score_lines_carry_the_per_part_measures(results):
    lines, _ = results
    calib = find(lines, model="dec", slice="private", decision_type="triage", split="calib")
    assert calib["schema"] == "qb.decision_scores/1"
    assert (calib["n"], calib["accuracy"]) == (200, 0.6)
    assert calib["brier"] > 0 and calib["n_answered"] == 200
    # Deux options : (0,6 - 0,5) / (1 - 0,5) = 0,2.
    assert calib["chance_corrected"] == 0.2
    assert calib["accuracy_low"] < 0.6 < calib["accuracy_high"]
    test = find(lines, model="slm", slice="private", decision_type="*", split="test")
    assert (test["n"], test["accuracy"], test["coverage"]) == (200, 0.7, 1.0)
    variant = find(
        lines, model="dec", slice="private", decision_type="triage", variant="no_accents"
    )
    assert (variant["split"], variant["n"], variant["accuracy"]) == ("test", 30, 0.833333)


def test_error_rows_are_excluded_and_counted(results):
    lines, summary = results
    counts = find(summary["counts"], model="dec", device="gpu", mode="all")
    assert counts["error"] == 1
    assert counts["blocked"] == 0
    extra = find(
        lines,
        model="dec",
        slice="private",
        decision_type="triage",
        split="test",
        variant="base",
    )
    assert extra["n_error"] == 1
    assert extra["n"] == 200  # l'unité en erreur n'est pas comptée fausse


def test_blocked_rows_count_as_wrong_and_lower_the_coverage(results):
    _, summary = results
    ceiling = find(summary["ceiling"], model="gem", slice="private")
    assert ceiling["n"] == 40
    assert ceiling["n_blocked"] == 10
    assert ceiling["coverage"] == 0.75
    assert ceiling["accuracy"] == 0.75  # 30 justes sur 40 : les 10 bloquées comptent fausses
    assert ceiling["date_first"] == ceiling["date_last"] == "2026-12-16"
    assert ceiling["model_reported"] == ["gemini-decision-2-preview-1216"]


# --- Plafond, rejeu, robustesse -------------------------------------------------------------


def test_ceiling_recomputes_the_locals_on_the_same_subset(results):
    _, summary = results
    locals_ = {
        (r["model"], r["device"]): r
        for r in find(summary["ceiling"], model="gem", slice="private")["locals_same_subset"]
    }
    # Les 40 items cloud_ok (10 bloqués pour Gemini) ; D juste sur ces 40 cas, S juste à 70 %.
    dec = locals_[("dec", "gpu")]
    slm = locals_[("slm", "gpu")]
    assert (dec["n"], dec["local_accuracy"], dec["ceiling_accuracy"]) == (40, 1.0, 0.75)
    assert dec["diff"] == -0.25
    assert slm["local_accuracy"] == pytest.approx(0.7)
    assert slm["diff"] == pytest.approx(0.05)


def test_replay_gap_between_the_start_and_the_end(results):
    _, summary = results
    replay = find(summary["ceiling"], model="gem", slice="private")["replay"]
    assert replay["n"] == 10
    assert replay["changed_choice"] == 1
    assert replay["accuracy_start"] == 1.0
    assert replay["accuracy_end"] == 0.9
    # Vingt écarts par option : dix-huit de 0,1 et deux de 0,7 (item retourné) : 3,2 / 20.
    assert replay["mean_abs_probability_gap"] == 0.16
    assert replay["max_abs_probability_gap"] == 0.7
    assert replay["model_reported_start"] == ["gemini-decision-2-start"]
    assert replay["model_reported_end"] == ["gemini-decision-2-end"]


def test_robustness_pairs_each_variant_with_its_base(results):
    _, summary = results
    record = find(summary["robustness"], model="dec", slice="private", variant="no_accents")
    assert record["n"] == 30
    assert record["base_accuracy"] == 1.0
    assert record["variant_accuracy"] == pytest.approx(25 / 30, abs=1e-6)
    assert (record["only_base_right"], record["only_variant_right"]) == (5, 0)
    assert record["mcnemar_p"] == 0.0625


# --- Décider ou rédiger ---------------------------------------------------------------------


def test_decide_or_write_reads_the_think_off_scores_of_the_comparison_campaign(results):
    _, summary = results
    record = find(summary["decide_or_write"], slm="slm", device="gpu")
    assert record["status"] == "mesuré"
    assert record["writing_campaign"] == GROUPS
    # Neuf questions notées (la dixième n'a pas de score) ; moyenne think_off = 0,6.
    assert record["n"] == 9
    assert record["writing_score"] == 0.6
    assert record["decision_accuracy"]["slm"] == {"n": 9, "accuracy": 0.777778}  # 7 justes sur 9
    assert record["decision_accuracy"]["dec"]["accuracy"] == 1.0


def test_slm_without_think_off_row_is_not_measured_without_error(results):
    _, summary = results
    record = find(summary["decide_or_write"], slm="slm2", device="gpu")
    assert record == {"slm": "slm2", "device": "gpu", "slice": "private", "status": NOT_MEASURED}
    assert NOT_MEASURED == "non mesuré"


def test_without_comparison_campaign_every_slm_is_not_measured(written):
    assert run_scores() == 0
    summary = json.loads((dc.decision_dir(CAMPAIGN) / SUMMARY_FILE).read_text(encoding="utf-8"))
    assert {r["status"] for r in summary["decide_or_write"]} == {NOT_MEASURED}


def test_latency_percentiles(results):
    _, summary = results
    record = find(summary["latency"], model="slm", device="gpu", mode="all")
    assert (record["p50_s"], record["p95_s"]) == (0.5, 0.5)
    assert record["n"] == 205  # 200 cas du test et 5 cas contaminés


# --- Sorties --------------------------------------------------------------------------------


def test_two_runs_write_identical_bytes(written):
    assert run_scores("--compare-campaigns", GROUPS) == 0
    folder = dc.decision_dir(CAMPAIGN)
    first = [(folder / name).read_bytes() for name in (SCORES_FILE, SUMMARY_FILE)]
    assert run_scores("--compare-campaigns", GROUPS) == 0
    second = [(folder / name).read_bytes() for name in (SCORES_FILE, SUMMARY_FILE)]
    assert first == second


def test_outputs_never_contain_question_or_answer_text(results):
    folder = dc.decision_dir(CAMPAIGN)
    for name in (SCORES_FILE, SUMMARY_FILE):
        text = (folder / name).read_text(encoding="utf-8")
        assert STATE_TEXT not in text
        assert "Libellé élu" not in text
        assert "panne du banc" not in text


def test_missing_manifest_is_an_error_exit(tmp_path):
    assert run_scores() == 1


def test_invalid_campaign_identifier_is_refused():
    assert main(["score-decisions", "--campaign", "../x"]) == 2


def test_function_returns_both_paths(written):
    scores, summary = score_decisions(CAMPAIGN)
    assert scores.name == SCORES_FILE and summary.name == SUMMARY_FILE
    assert scores.parent == dc.decision_dir(CAMPAIGN)


# --- Revue (passe 1) ------------------------------------------------------------------------


def test_blocked_units_are_scored_as_confidently_wrong(results):
    lines, _ = results
    it = item(500, split="test")
    it["questions"] = {"q1": score_question()}  # niveaux 1 à 4, bonne réponse « 3 »
    (unit,) = make_units(row("gem", "systemone", "cloud", it, {}, status="blocked"), it)
    assert (unit.credit, unit.brier, unit.true_prob, unit.rank_error) == (0.0, 2.0, 0.0, 2.0)
    # 30 réponses (Brier 0,005, probabilité 0,95) et 10 blocages (Brier 2, probabilité 0).
    gem = find(lines, model="gem", slice="private", decision_type="*", split="test")
    assert (gem["n"], gem["n_answered"], gem["coverage"]) == (40, 30, 0.75)
    assert gem["brier"] == 0.50375
    assert gem["true_probability"] == 0.7125


def test_decide_or_write_never_mixes_private_and_public(monkeypatch):
    monkeypatch.setitem(
        SOURCES, "pub-src", DecisionSource("pub-src", "cc0", False, True, "test", "unknown")
    )
    private = [item(n, split="test", origin_qid=f"set-v3/q{n}") for n in (1, 2)]
    public = [item(n, split="test", source="pub-src", origin_qid=f"set-v3/q{n}") for n in (3, 4)]
    units = {}
    for model in ("slm", "dec"):
        units[(model, "gpu", "all")] = [
            unit
            for it in private + public
            for unit in make_units(
                row(
                    model,
                    "slm_probs",
                    "gpu",
                    it,
                    {"A": 0.9, "B": 0.1} if it in private else {"A": 0.1, "B": 0.9},
                ),
                it,
            )
        ]
    rewrite_jsonl(
        paths.grading_path(GROUPS),
        [
            {"key": f"{GROUPS}|slm:1b|think_off|set-v3/q{n}|1", "status": "ok", "score": score}
            for n, score in ((1, 0.8), (2, 0.8), (3, 0.2), (4, 0.2))
        ],
    )
    models = (
        ModelInfo("dec", "systemone", "ollama", None),
        ModelInfo("slm", "slm_probs", "ollama", "slm:1b"),
    )
    data = Data(CampaignInfo(CAMPAIGN, SET, 1, models), {}, units, {}, {}, {})
    records = {r["slice"]: r for r in decide_or_write_summary(data, [GROUPS])}
    assert sorted(records) == ["private", "public"]
    assert (records["private"]["n"], records["private"]["writing_score"]) == (2, 0.8)
    assert records["private"]["decision_accuracy"]["slm"] == {"n": 2, "accuracy": 1.0}
    assert (records["public"]["n"], records["public"]["writing_score"]) == (2, 0.2)
    assert records["public"]["decision_accuracy"]["slm"] == {"n": 2, "accuracy": 0.0}


def test_unreadable_manifest_is_an_error_exit(written):
    dc.manifest_path(CAMPAIGN).write_text("{pas du JSON", encoding="utf-8")
    assert run_scores() == 1


def test_summary_copies_not_measured_from_the_campaign_yaml(written, monkeypatch, tmp_path):
    assert run_scores() == 0
    summary_file = dc.decision_dir(CAMPAIGN) / SUMMARY_FILE
    assert json.loads(summary_file.read_text(encoding="utf-8"))["not_measured"] == []
    (tmp_path / f"{CAMPAIGN}.yaml").write_text(
        "kind: decision\nnot_measured:\n  - {id: lfm25-26b, reason: R}\n", encoding="utf-8"
    )
    monkeypatch.setattr(paths, "campaign_config_path", lambda c: tmp_path / f"{c}.yaml")
    assert run_scores() == 0
    summary = json.loads(summary_file.read_text(encoding="utf-8"))
    assert summary["not_measured"] == [{"id": "lfm25-26b", "reason": "R"}]


def test_invalid_not_measured_is_an_error_exit(written, monkeypatch, tmp_path):
    (tmp_path / f"{CAMPAIGN}.yaml").write_text(
        "kind: decision\nnot_measured:\n  - {id: x, reason: ''}\n", encoding="utf-8"
    )
    monkeypatch.setattr(paths, "campaign_config_path", lambda c: tmp_path / f"{c}.yaml")
    assert run_scores() == 2


def test_not_measured_model_also_measured_is_an_error_exit(written, monkeypatch, tmp_path):
    # Modèle du manifeste déplacé dans not_measured après le lancement : refus, code 2.
    (tmp_path / f"{CAMPAIGN}.yaml").write_text(
        "kind: decision\nnot_measured:\n  - {id: dec, reason: R}\n", encoding="utf-8"
    )
    monkeypatch.setattr(paths, "campaign_config_path", lambda c: tmp_path / f"{c}.yaml")
    assert run_scores() == 2


def test_read_not_measured_without_yaml_or_with_multiline_reason(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "campaign_config_path", lambda c: tmp_path / f"{c}.yaml")
    assert dc.read_not_measured("absente") == ()
    (tmp_path / "multi.yaml").write_text(
        'kind: decision\nnot_measured:\n  - {id: x, reason: "ligne\\n## titre"}\n',
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="une seule ligne"):
        dc.read_not_measured("multi")


def test_triage_secondary_question_is_out_of_accuracy_but_in_latency(results):
    _, summary = results
    assert summary["excluded_from_accuracy"] == {"email_triage": ["q2"]}
    it = item(600, split="test")
    it["decision_type"] = "email_triage"
    it["questions"] = {"q1": choice_a(), "q2": {"type": "noul", "answer": True}}
    probs = {"A": 0.9, "B": 0.1}  # q1 juste ; q2 sans réponse : elle compterait en erreur
    units = make_units(row("dec", "systemone", "gpu", it, probs, wall=0.4), it)
    assert [(u.qid, u.status, u.credit) for u in units] == [("q1", "ok", 1.0)]
    assert units[0].wall_share == 0.4  # tout le temps de la ligne, q2 comprise
    measured = measures(units)
    assert (measured["n"], measured["accuracy"], measured["n_error"]) == (1, 1.0, 0)
    # Un autre type garde sa q2.
    it["decision_type"] = "triage"
    assert [u.qid for u in make_units(row("dec", "systemone", "gpu", it, probs), it)] == [
        "q1",
        "q2",
    ]


def test_pairs_carry_the_test_curve_at_the_calib_candidate_thresholds(results):
    _, summary = results
    curve = pair(summary, "dec")["test"]["curve"]
    # 100 confiances distinctes sur calib : 50 seuils échantillonnés, extrêmes gardés ; couverture
    # 1 = D seul (60 %) ; le seuil retenu (couverture 0,87, justesse 0,7) tombe entre deux points.
    assert len(curve) == 50
    assert curve[:3] == [[0.01, 0.71], [0.03, 0.73], [0.05, 0.73]]
    assert curve[-3:] == [[0.96, 0.64], [0.98, 0.62], [1.0, 0.6]]
    assert [p for p in curve if 0.85 < p[0] < 0.89] == [[0.86, 0.71], [0.88, 0.69]]
    assert pair(summary, "dec2")["test"]["curve"] == [[1.0, 0.7]]
