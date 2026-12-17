"""Rapport « décider ou rédiger » (story 5b) : ``report`` sur une campagne de décision dont le
résumé vient du vrai ``score-decisions`` (lignes et items inventés sous ``tmp_path``). Aucune
requête de modèle ; valeurs attendues écrites en dur."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from slm_quality_bench.__main__ import main
from slm_quality_bench.common import paths
from slm_quality_bench.common.jsonl import rewrite_jsonl
from slm_quality_bench.decision import campaign as dc
from slm_quality_bench.decision import scoring, variants
from slm_quality_bench.decision.items import finalize
from slm_quality_bench.report import decision as rd
from slm_quality_bench.report.markdown import NBSP, NNBSP
from slm_quality_bench.stats import selective as ss

from .test_decision_scoring import (
    CAMPAIGN,
    GROUPS,
    HASH,
    SET,
    STATE_TEXT,
    d_probs,
    item,
    model_entry,
    row,
    s_probs,
)
from .test_report_command import campaign as generation_campaign  # noqa: F401  (fixture)

LABELS = ("Libellé élu 0", "Libellé élu 1", "Label 0", "Label 1")


def typed(n, dtype, **kwargs):
    return finalize({**item(n, **kwargs), "decision_type": dtype})


def type_of(n):
    return "triage" if n % 2 == 0 else "scheduling"


@pytest.fixture
def written(monkeypatch):
    """Campagne de décision à deux types et deux paires, écrite sur disque, puis notée."""
    calib = [typed(n, type_of(n), split="calib") for n in range(1, 201)]
    test = [
        typed(n, type_of(n), split="test", cloud_ok=n <= 240, origin_qid=f"set-v3/q{n}")
        for n in range(201, 401)
    ]
    accents = [typed(n, type_of(n), split="test", variant="no_accents") for n in range(201, 231)]
    # Sonde de la tranche contaminée : massive-fr, absente du registre, donc « contaminated ».
    massive = [typed(n, type_of(n), split="test", source="massive-fr") for n in range(401, 406)]
    rewrite_jsonl(dc.items_path(SET), calib + test + accents + massive)
    models = [
        model_entry("dec", "systemone", tag="dec:4b"),
        model_entry("dec2", "systemone", tag="dec2:4b"),
        model_entry("slm", "slm_probs", tag="slm:1b"),
        model_entry("gem", "systemone", "gemini", model="gemini-decision-2"),
    ]
    manifest = {
        "schema": "qb.decision_manifest/1",
        "campaign": CAMPAIGN,
        "blocking": {
            "set": {"id": SET, "set_hash": HASH, "items": len(calib + test + accents + massive)},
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
    for it in massive:
        rows.append(row("dec", "systemone", "gpu", it, {"A": 0.99, "B": 0.01}, wall=0.2))
        rows.append(row("slm", "slm_probs", "gpu", it, {"A": 0.1, "B": 0.9}, wall=0.5))
    for number, it in enumerate(accents):
        probs = {"A": 0.1, "B": 0.9} if number < 5 else d_probs(number)
        rows.append(row("dec", "systemone", "gpu", it, probs))
    for number, it in enumerate(test[:40]):
        rows.append(
            row(
                "gem",
                "systemone",
                "cloud",
                it,
                {"A": 0.95, "B": 0.05},
                status="blocked" if number % 4 == 3 else "ok",
                backend="gemini",
                model_reported="gemini-decision-2-preview-1216",
                created_at="2026-12-16T11:00:00Z",
            )
        )
    for number, it in enumerate(test[:10]):
        for suffix, probs in (("start", {"A": 0.9, "B": 0.1}), ("end", {"A": 0.8, "B": 0.2})):
            if suffix == "end" and number == 0:
                probs = {"A": 0.2, "B": 0.8}
            rows.append(
                row(f"gem-replay-{suffix}", "systemone", "cloud", it, probs, backend="gemini")
            )
    rewrite_jsonl(dc.decisions_path(CAMPAIGN), rows)

    def memory(model, vram):
        return {
            "model": model,
            "device": "gpu",
            "vram_peak_mib": vram,
            "vram_baseline_mib": 500,
            "ram_peak_mib": 4000,
            "ram_baseline_mib": 1000,
        }

    rewrite_jsonl(
        dc.memory_path(CAMPAIGN),
        [memory("dec", 3200), memory("dec2", 1500), memory("slm", 2000)],
    )
    grading = [
        {
            "key": f"{GROUPS}|slm:1b|think_off|set-v3/q{number}|{1000 + number}",
            "status": "ok",
            "score": 0.5,
        }
        for number in range(201, 211)
    ]
    rewrite_jsonl(paths.grading_path(GROUPS), grading)
    assert main(["score-decisions", "--campaign", CAMPAIGN, "--compare-campaigns", GROUPS]) == 0


def run_report(*extra):
    return main(["report", "--campaign", CAMPAIGN, *extra])


def export_dir():
    return paths.campaign_exports_dir(CAMPAIGN)


def tree(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def summary_of():
    return json.loads(
        (dc.decision_dir(CAMPAIGN) / scoring.SUMMARY_FILE).read_text(encoding="utf-8")
    )


@pytest.fixture
def report(written):
    assert run_report() == 0
    return (export_dir() / "report.md").read_text(encoding="utf-8")


def section(text, title):
    start = text.index(f"## {title}")
    nxt = text.find("\n## ", start + 1)
    return text[start : nxt if nxt != -1 else len(text)]


# --- Écriture et déterminisme ---------------------------------------------------------------


def test_report_writes_the_expected_files(report):
    assert sorted(tree(export_dir())) == [
        "charts/decision-private-all.svg",
        "charts/decision-private-scheduling.svg",
        "charts/decision-private-triage.svg",
        "decision_summary.json",
        "report.md",
    ]
    copy = json.loads((export_dir() / "decision_summary.json").read_text(encoding="utf-8"))
    assert copy == summary_of()


def test_two_runs_are_byte_identical(written):
    assert run_report() == 0
    first = tree(export_dir())
    assert run_report() == 0
    assert tree(export_dir()) == first
    assert [p.name for p in paths.exports_root().iterdir()] == [CAMPAIGN]


def test_shared_constants_follow_the_decision_package():
    assert rd.SUMMARY_SCHEMA_ID == scoring.SUMMARY_SCHEMA_ID
    assert rd.SCORES_SCHEMA_ID == scoring.SCORES_SCHEMA_ID
    assert (rd.SUMMARY_FILE, rd.SCORES_FILE) == (scoring.SUMMARY_FILE, scoring.SCORES_FILE)
    assert rd.ALL_TYPES == scoring.ALL_TYPES and rd.NOT_MEASURED == scoring.NOT_MEASURED
    assert rd.HEAD_SLICES == scoring.HEAD_SLICES and rd.CONTAMINATED == scoring.CONTAMINATED
    assert set(rd.SLICE_LABELS) == {*scoring.HEAD_SLICES, scoring.CONTAMINATED}
    assert tuple(rd.VARIANT_LABELS) == variants.VARIANT_NAMES
    assert rd.decision_folder(CAMPAIGN) == dc.decision_dir(CAMPAIGN)


# --- Contenu --------------------------------------------------------------------------------


def test_brief_gives_one_verdict_per_type(report):
    brief = section(report, "En bref")
    assert brief.count("\n- ") == 3
    for label in ("`scheduling`", "`triage`", "Tous types réunis"):
        assert f"- **{label} (questions privées)**, meilleure de 2 paires comparées : " in brief
    # dec2 répond comme le SLM partout : la décision suffit seule, avec sa taille mesurée, et la
    # phrase dit la marge de 2 points du verdict (borne basse de D − S), pas « sans perte ».
    assert (
        f"un modèle de décision local de 1{NNBSP}000{NBSP}Mio suffit : dec2 répond seul sur "
        f"100,0{NBSP}% des questions, et sa justesse reste à 2{NBSP}points au plus sous celle de "
        f"slm (écart 0,0{NBSP}pts, IC à 95{NBSP}% [0,0{NBSP}pts ; 0,0{NBSP}pts])." in brief
    )
    assert "sans perte" not in brief and "massive" not in brief and "améliore" not in brief


def test_contaminated_slice_is_published_apart_and_never_in_the_head(report):
    # Sonde massive-fr : dec y a toujours raison (100 %), slm toujours tort (0 %).
    apart = section(report, "À part : sources probablement vues à l'entraînement")
    rows = [ln for ln in apart.splitlines() if ln.startswith("| ") and "| gpu |" in ln]
    assert [ln.split("|")[1:5] for ln in rows] == [
        [" dec ", " gpu ", " sources probablement vues à l'entraînement ", " 5 "],
        [" slm ", " gpu ", " sources probablement vues à l'entraînement ", " 5 "],
    ]
    assert f"| 100,0{NBSP}% [" in rows[0] and f"| 0,0{NBSP}% [" in rows[1]
    head = report[: report.index("## À part")]
    assert "vues à l'entraînement |" not in head  # ni En bref, ni paires, ni modèles seuls
    assert all("contaminated" not in name for name in rd.charts(summary_of()))


def test_pairs_table_has_every_pair(report):
    pairs = section(report, "Paires (modèle de décision, SLM)")
    lines = [ln for ln in pairs.splitlines() if ln.startswith("| ")]
    assert len(lines) == 1 + 2 * 3  # en-tête ; 2 paires × (2 types + tous types)
    assert lines[0].startswith("| Type | Tranche | Appareil | Décision | SLM | Seuil | Traité seul")
    row_dec2 = next(ln for ln in lines if "| dec2 |" in ln and "`triage`" in ln)
    cells = [c.strip() for c in row_dec2.strip("|").split("|")]
    assert cells[:5] == ["`triage`", "questions privées", "gpu", "dec2", "slm"]
    assert cells[5] == "0,700"  # sa seule confiance (celle de slm)
    assert cells[6] == f"100,0{NBSP}%"
    assert cells[-1] == ss.VERDICT_ALONE


def test_gemini_ceiling_has_date_name_gap_and_coverage(report):
    ceiling = section(report, "Plafond en ligne : Gemini Decision 2")
    assert "préversion, nom non daté" in ceiling
    assert "`cloud_ok`" in ceiling
    assert "2026-12-16" in ceiling
    assert "`gemini-decision-2-preview-1216`" in ceiling
    # 40 questions, 10 bloquées : couverture 75 %.
    assert f"| gem | questions privées | 40 | 10 | 75,0{NBSP}% |" in ceiling
    assert "Rejeu `-replay-start` contre `-replay-end`" in ceiling
    assert "10 questions communes, 1 changements de choix" in ceiling


def test_decide_or_write_is_measured_or_not(report):
    text = section(report, "Décider ou rédiger")
    assert (
        f"- **slm** (gpu, questions privées) : rédaction 50,0{NBSP}% (campagne `{GROUPS}`," in text
    )
    assert "10 questions)" in text


def test_robustness_lists_the_variant(report):
    text = section(report, "Robustesse")
    assert "| sans accents | dec | gpu | questions privées | 30 |" in text


def test_models_table_lists_each_model_alone(report):
    text = section(report, "Chaque modèle seul")
    assert any(
        ln.startswith("| dec2 | gpu | questions privées | 200 |") for ln in text.splitlines()
    )


def test_method_section_carries_the_decided_sentence_and_the_reserves(report):
    method = section(report, "Méthode et réserves")
    assert (
        "La question secondaire « Le message demande-t-il une action de ma part ? » des items de "
        "tri de courriels est exclue des mesures de justesse (elle reste dans la latence), parce "
        "que sa réponse découle de l'action choisie à la première question. Questions exclues : "
        "`email_triage` (`q2`)." in method
    )
    assert "calibration" in method and "témoin au hasard" in method
    assert "`massive-fr`" in method and "n'est publiée que dans sa section" in method
    # Ni d1 ni Kev-4B dans cette campagne : pas de réserve de famille.
    assert "LFM" not in method and "Kev-4B" not in method
    assert "## Lexique" in report and "**Brier**" in report and "**McNemar**" in report


def test_not_measured_models_are_listed_in_the_method_section(written):
    path = dc.decision_dir(CAMPAIGN) / scoring.SUMMARY_FILE
    assert run_report() == 0
    before = (export_dir() / "report.md").read_text(encoding="utf-8")
    assert "Modèles non mesurés" not in before
    summary = summary_of()
    summary["not_measured"] = [
        {"id": "lfm25-26b", "reason": "modèle à réflexion obligatoire"},
        {"id": "autre", "reason": "R2"},
    ]
    path.write_text(json.dumps(summary), encoding="utf-8")
    assert run_report() == 0
    after = (export_dir() / "report.md").read_text(encoding="utf-8")
    method = section(after, "Méthode et réserves")
    assert (
        "### Modèles non mesurés\n\n"
        "- lfm25-26b : non mesuré : modèle à réflexion obligatoire\n"
        "- autre : non mesuré : R2\n"
    ) in method
    # Un résumé sans le champ (ancien) donne le même rapport que la liste vide.
    del summary["not_measured"]
    path.write_text(json.dumps(summary), encoding="utf-8")
    assert run_report() == 0
    assert (export_dir() / "report.md").read_text(encoding="utf-8") == before


def test_family_reserves_only_for_families_in_the_campaign():
    assert rd.family_reserves({"dec", "slm"}) == []
    both = rd.family_reserves({"d1-2b-q4", "kev-4b-q8", "slm"})
    assert len(both) == 2
    assert "licence LFM v1.0" in both[0] and "usage personnel" in both[0]
    assert both[1].startswith("- Kev-4B ne déclare pas le français")
    assert rd.family_reserves({"d1-omni:600m"})[0].startswith("- La famille d1")
    assert rd.family_reserves({"kd1-x", "kev-08b"}) == []
    julia = rd.family_reserves({"julia-1", "slm"})
    assert len(julia) == 1 and "Julia-1 ne déclare pas le français" in julia[0]
    assert "massive-fr" in julia[0]


def test_secondary_question_sentence_absent_when_nothing_is_excluded(written):
    path = dc.decision_dir(CAMPAIGN) / scoring.SUMMARY_FILE
    summary = summary_of()
    summary["excluded_from_accuracy"] = {}
    path.write_text(json.dumps(summary), encoding="utf-8")
    assert run_report() == 0
    method = section((export_dir() / "report.md").read_text(encoding="utf-8"), "Méthode")
    assert "question secondaire" not in method


def test_report_never_contains_state_or_item_labels(report):
    everything = report + "".join(d.decode("utf-8") for d in tree(export_dir()).values())
    assert STATE_TEXT not in everything
    for label in LABELS:
        assert label not in everything
    assert "decision/decision-fr/" not in everything  # identifiants d'items


# --- Sans Gemini, sans décider-ou-rédiger ----------------------------------------------------


def test_summary_without_gemini_says_not_measured(written):
    path = dc.decision_dir(CAMPAIGN) / scoring.SUMMARY_FILE
    summary = summary_of()
    summary["ceiling"] = []
    path.write_text(json.dumps(summary), encoding="utf-8")
    assert run_report() == 0
    text = section((export_dir() / "report.md").read_text(encoding="utf-8"), "Plafond en ligne")
    assert "Plafond en ligne : non mesuré" in text
    assert "Date de la mesure" not in text


def test_slm_without_think_off_scores_is_not_measured(written):
    path = dc.decision_dir(CAMPAIGN) / scoring.SUMMARY_FILE
    summary = summary_of()
    summary["decide_or_write"] = [
        {"slm": "slm", "device": "gpu", "slice": "private", "status": "non mesuré"}
    ]
    path.write_text(json.dumps(summary), encoding="utf-8")
    assert run_report() == 0
    text = section((export_dir() / "report.md").read_text(encoding="utf-8"), "Décider ou rédiger")
    assert "- **slm** (gpu, questions privées) : non mesuré" in text


def test_summary_without_decide_or_write_nor_robustness_says_so(written):
    path = dc.decision_dir(CAMPAIGN) / scoring.SUMMARY_FILE
    summary = summary_of()
    summary["decide_or_write"], summary["robustness"] = [], []
    path.write_text(json.dumps(summary), encoding="utf-8")
    assert run_report() == 0
    text = (export_dir() / "report.md").read_text(encoding="utf-8")
    assert "non mesuré (aucune question convertie" in text
    assert "Robustesse : non mesurée" in text


# --- Verdicts en phrases --------------------------------------------------------------------


def make_pair(verdict, *, cascade=0.4, slm=0.5, coverage=0.62, mem=3000.0):
    return {
        "decider": "d",
        "slm": "s",
        "device": "gpu",
        "verdict": verdict,
        "test": {
            "coverage": coverage,
            "cascade_accuracy": 0.8,
            "latency_s": {"cascade": cascade, "decider": 0.1, "slm": slm},
            "memory_mib": {"decider": {"vram_delta_mib": mem, "vram_peak_mib": mem + 500}},
        },
        "gaps": {
            "decider_minus_slm": {"diff": -0.005, "low": -0.015, "high": 0.004},
            "cascade_minus_slm": {"diff": 0.012, "low": -0.004, "high": 0.03, "p_holm": 0.31},
        },
    }


def test_sentence_for_each_verdict():
    nb = NBSP
    assert rd.verdict_sentence(make_pair(ss.VERDICT_ALONE)) == (
        f"un modèle de décision local de 3{NNBSP}000{nb}Mio suffit : d répond seul sur "
        f"62,0{nb}% des questions, et sa justesse reste à 2{nb}points au plus sous celle de s "
        f"(écart −0,5{nb}pts, IC à 95{nb}% [−1,5{nb}pts ; +0,4{nb}pts])."
    )
    # Sonde ROUTING : témoin battu, écart avec S non significatif après Holm (p = 0,31).
    assert rd.verdict_sentence(make_pair(ss.VERDICT_ROUTING)) == (
        f"l'aiguillage fait gagner en moyenne 20{nb}% du temps : d traite seul 62,0{nb}% des "
        "questions et renvoie le reste à s ; significativement mieux que le témoin au hasard, "
        f"sans écart de justesse significatif avec le SLM seul au seuil de 5{nb}% après "
        f"correction de Holm (écart +1,2{nb}pts, IC à 95{nb}% [−0,4{nb}pts ; +3,0{nb}pts])."
    )
    assert rd.verdict_sentence(make_pair(ss.VERDICT_SLM)) == (
        "le SLM seul reste préférable (s) : l'aiguillage avec d n'apporte pas de gain établi."
    )
    assert rd.verdict_sentence(make_pair(ss.VERDICT_INCONCLUSIVE)) == (
        "non concluant (d avec s) : trop peu de cas pour trancher."
    )


def test_routing_without_time_gain_does_not_claim_one():
    pair = make_pair(ss.VERDICT_ROUTING, cascade=0.6, slm=0.5)
    assert rd.verdict_sentence(pair).startswith("l'aiguillage ne fait pas gagner de temps : ")
    assert "améliore" not in rd.verdict_sentence(pair)
    better = make_pair(ss.VERDICT_ROUTING)
    better["gaps"]["cascade_minus_slm"].update(diff=0.05, low=0.02, high=0.08, p_holm=0.001)
    assert rd.verdict_sentence(better).endswith(
        f"justesse supérieure à celle du SLM seul, de façon significative (écart +5,0{NBSP}pts, "
        f"IC à 95{NBSP}% [+2,0{NBSP}pts ; +8,0{NBSP}pts])."
    )
    zero = make_pair(ss.VERDICT_ROUTING, slm=0.0)
    assert rd.time_gain(zero) is None


def test_alone_without_memory_does_not_invent_a_size():
    pair = make_pair(ss.VERDICT_ALONE)
    pair["test"]["memory_mib"] = {"decider": None}
    assert rd.verdict_sentence(pair).startswith("un modèle de décision local suffit : d répond")


def test_best_pair_prefers_verdict_then_the_lightest_decider():
    heavy, light, other = (make_pair(ss.VERDICT_ALONE, mem=m) for m in (4000.0, 900.0, 100.0))
    other["verdict"] = ss.VERDICT_ROUTING
    light["decider"] = "light"
    assert rd.best_pair([other, heavy, light])["decider"] == "light"


# --- Refus et erreurs -----------------------------------------------------------------------


def test_missing_summary_is_an_error_exit(written):
    (dc.decision_dir(CAMPAIGN) / scoring.SUMMARY_FILE).unlink()
    assert run_report() == 1
    assert not export_dir().exists()


def test_wrong_schema_is_refused_and_nothing_is_written(written):
    path = dc.decision_dir(CAMPAIGN) / scoring.SUMMARY_FILE
    summary = summary_of()
    summary["schema"] = "qb.decision_summary/2"
    path.write_text(json.dumps(summary), encoding="utf-8")
    assert run_report() == 1
    assert not export_dir().exists()


def test_missing_scores_is_an_error_exit(written):
    (dc.decision_dir(CAMPAIGN) / scoring.SCORES_FILE).unlink()
    assert run_report() == 1


def test_unreadable_summary_is_an_error_exit(written):
    (dc.decision_dir(CAMPAIGN) / scoring.SUMMARY_FILE).write_text("{pas du JSON", encoding="utf-8")
    assert run_report() == 1


# --- Non-régression : campagne de génération ------------------------------------------------


def test_generation_campaign_report_is_untouched(generation_campaign):
    """Un rapport de génération ne passe pas par le chemin de décision et garde ses fichiers."""
    from .test_report_command import CAMPAIGN as GEN_CAMPAIGN

    assert not rd.is_decision_campaign(GEN_CAMPAIGN)
    assert main(["report", "--campaign", GEN_CAMPAIGN]) == 0
    files = tree(paths.campaign_exports_dir(GEN_CAMPAIGN))
    assert {"report.md", "summary.json", "manifest.json"} <= set(files)
    assert "decision_summary.json" not in files
    digest = hashlib.sha256(files["report.md"]).hexdigest()
    assert digest == "6bbe8e89173ab9257bac5b2b042365f33ebf65993960f0004ea1f170db814ea4"


# --- Graphique ------------------------------------------------------------------------------


def test_chart_draws_the_curve_when_the_summary_carries_it():
    pair = make_pair(ss.VERDICT_ROUTING)
    pair["test"].update(
        slm_accuracy=0.5,
        decider_accuracy=0.4,
        random_accuracy=0.45,
        oracle_accuracy=0.9,
        oracle_coverage=0.7,
    )
    plain = rd.coverage_chart("Triage", pair)
    assert "<polyline" not in plain and "Courbe aux autres seuils" not in plain
    pair["test"]["curve"] = [[1.0, 0.4], [0.0, 0.5], [0.5, None], [0.5, 0.75]]
    drawn = rd.coverage_chart("Triage", pair)
    # Abscisse 60 + c × 500, ordonnée 64 + (1 − a) × 240 ; le point incomplet est écarté.
    assert '<polyline points="60.0,184.0 310.0,124.0 560.0,208.0" fill="none"' in drawn
    assert "Courbe aux autres seuils" in drawn and "3 points" in drawn
    # Sans le champ, le tracé reste celui d'avant (rétrocompatible).
    pair["test"].pop("curve")
    assert rd.coverage_chart("Triage", pair) == plain
