"""Marque ‡ des résultats llama.cpp (story 3.6, AD-19) : rapport, graphiques, résumé, écart de
calibration versionné (``calibration_gap.yaml``) et ``campaigns[]`` de l'export publié."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from slm_quality_bench.common import config, paths
from slm_quality_bench.common.schemas import validate
from slm_quality_bench.report import release
from slm_quality_bench.report.commands import report_campaign
from slm_quality_bench.report.inputs import campaign_engine, load_engine_gap
from slm_quality_bench.report.markdown import engine_note

from .report_factories import CAMPAIGN, make_campaign
from .test_release import SCHEMA_PATH, _registry

LLAMACPP = "calib-llamacpp-20261209"
NBSP = " "
GAP = {
    "date": "2026-12-15",
    "model": "gemma4:e4b-it-qat",
    "global_points": -2.5,
    "ci_low": -4.0,
    "ci_high": -1.0,
    "source": "docs/deferred-work.md",
}


@pytest.fixture(autouse=True)
def _reset_logging():
    yield
    from slm_quality_bench.common.logs import setup_logging

    setup_logging("test", None)


def _gap_file(tmp_path, monkeypatch, text: str) -> None:
    path = tmp_path / "calibration_gap.yaml"
    path.write_text(text, encoding="utf-8")
    monkeypatch.setattr(paths, "engine_gap_settings_path", lambda: path)


GAP_YAML = """gap:
  date: "2026-12-15"
  model: gemma4:e4b-it-qat
  global_points: -2.5
  ci_low: -4.0
  ci_high: -1.0
  source: docs/deferred-work.md
"""


# -- Écart de calibration versionné -----------------------------------------------------------


def test_shipped_gap_file_loads_the_story_4_1_measurement():
    # Le fichier livré est valide et porte l'écart mesuré par la story 4.1 (calib-llamacpp-20261209).
    gap = load_engine_gap()
    assert gap is not None and gap["model"] == "gemma4:e4b-it-qat"
    assert gap["ci_low"] <= gap["global_points"] <= gap["ci_high"]


def test_gap_file_null_and_filled(tmp_path, monkeypatch):
    _gap_file(tmp_path, monkeypatch, "gap: null\n")
    assert load_engine_gap() is None
    _gap_file(tmp_path, monkeypatch, GAP_YAML)
    assert load_engine_gap() == GAP


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("{}\n", "clé unique `gap`"),
        ("gap: null\nautre: 1\n", "clé unique `gap`"),
        ("gap: 3\n", "gap attend exactement"),
        (GAP_YAML.replace("  source: docs/deferred-work.md\n", ""), "gap attend exactement"),
        (GAP_YAML.replace('"2026-12-15"', "2026-12-15"), "gap.date attendu"),
        (GAP_YAML.replace('"2026-12-15"', '"15/12/2026"'), "AAAA-MM-JJ"),
        (GAP_YAML.replace('"2026-12-15"', '"2026-02-30"'), "AAAA-MM-JJ"),
        (GAP_YAML.replace("-2.5", "beaucoup"), "gap.global_points attendu .nombre"),
        (GAP_YAML.replace("-4.0", ".inf"), "gap.ci_low attendu fini"),
        (GAP_YAML.replace("-4.0", "-2.0"), "ci_low <= gap.global_points <= gap.ci_high"),
        (GAP_YAML.replace("gemma4:e4b-it-qat", '""'), "gap.model attendu"),
    ],
)
def test_gap_file_refuses_an_invalid_setting(tmp_path, monkeypatch, text, message):
    _gap_file(tmp_path, monkeypatch, text)
    with pytest.raises(config.ConfigError, match=message):
        load_engine_gap()


def test_missing_gap_file_is_a_configuration_error(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "engine_gap_settings_path", lambda: tmp_path / "absent.yaml")
    with pytest.raises(config.ConfigError, match="absent"):
        load_engine_gap()


# -- Note ‡ -------------------------------------------------------------------------------------


def test_note_without_a_measured_gap():
    note = engine_note({"backend": "llamacpp", "version": "ovh-b13097", "calibration_gap": None})
    assert note == (
        "‡ Résultat mesuré sous llama.cpp (`ovh-b13097`) et non sous Ollama : à ne comparer aux "
        "scores Ollama qu'avec cet écart en tête ; écart de calibration non encore mesuré. "
        "Aucun score n'est corrigé par cet écart."
    )


def test_note_cites_the_measured_gap():
    note = engine_note({"backend": "llamacpp", "version": None, "calibration_gap": GAP})
    assert note == (
        "‡ Résultat mesuré sous llama.cpp et non sous Ollama : à ne comparer aux scores Ollama "
        "qu'avec cet écart en tête ; écart de calibration mesuré sur `gemma4:e4b-it-qat` (même "
        "modèle, deux moteurs ; relevé du 2026-12-15, source `docs/deferred-work.md`) : "
        f"−2,5{NBSP}pts au score global, IC à 95 % [−4,0{NBSP}pts ; −1,0{NBSP}pts] "
        "(llama.cpp moins Ollama). Aucun score n'est corrigé par cet écart."
    )


# -- Rapport et graphiques ---------------------------------------------------------------------


def _report(campaign_id: str) -> tuple[str, dict, dict[str, str]]:
    report_campaign(campaign_id)
    root = paths.campaign_exports_dir(campaign_id)
    charts = {p.name: p.read_text(encoding="utf-8") for p in (root / "charts").glob("*.svg")}
    summary = json.loads((root / "summary.json").read_text(encoding="utf-8"))
    return (root / "report.md").read_text(encoding="utf-8"), summary, charts


def test_llamacpp_report_marks_every_model_and_cites_the_gap(tmp_path, monkeypatch):
    _gap_file(tmp_path, monkeypatch, GAP_YAML)
    synthetic = make_campaign(
        tmp_path, monkeypatch, small=True, campaign=LLAMACPP, llamacpp_version="ovh-b13097"
    )
    markdown, summary, charts = _report(LLAMACPP)
    validate(summary)
    assert summary["engine"] == {
        "backend": "llamacpp",
        "version": "ovh-b13097",
        "calibration_gap": GAP,
    }
    assert summary["models"][0]["tag"] == "model-0:4b"
    for tag in synthetic.models:
        # Tableau des modèles et chaque tableau de périmètre : une marque après le tag.
        assert f"| `{tag}`{NBSP}‡ |" in markdown
    # Tableaux de score par périmètre (colonnes groupe et rang) : toutes les lignes marquées.
    score_rows = [
        row for row in markdown.splitlines() if re.match(r"\| (\d+|—) \| (\d+|—) \| `model-", row)
    ]
    assert len(score_rows) >= len(synthetic.models)
    assert all(re.match(rf"[^|]*\|[^|]*\|[^|]*\| `model-\d:4b`{NBSP}‡ \|", r) for r in score_rows)
    # Toute autre mention d'un modèle mesuré (comparaisons au meneur, matrice, k̂_Bonferroni,
    # colonnes AA, meneurs) porte aussi la marque (revue de la story 3.6).
    mentions = re.findall(r"`(model-\d:4b)`(.?.?)", markdown)
    assert len(mentions) > 3 * len(synthetic.models)
    assert all(after == f"{NBSP}‡" for _, after in mentions), [
        line for line in markdown.splitlines() if re.search(r"`model-\d:4b`(?!\xa0‡)", line)
    ]
    assert re.search(rf"Meneur : `model-\d:4b`{NBSP}‡", markdown)
    assert "bat chaque modèle" in markdown
    assert re.search(rf"\| `model-\d:4b`{NBSP}‡ \| \d+ / \d+ \|", markdown)  # k̂_Bonferroni
    note = engine_note(summary["engine"])
    assert f"> {note}" in markdown
    assert "−2,5" in note and "non encore mesuré" not in markdown
    assert charts
    for svg in charts.values():
        labels = re.findall(r'text-anchor="end">([^<]*)</text>', svg)
        assert labels
        assert all(re.fullmatch(rf"model-\d:4b{NBSP}‡", label) for label in labels), labels
        assert f"model-0:4b{NBSP}‡ : " in svg  # aria-label et <desc>


def test_llamacpp_report_without_a_measured_gap_says_so(tmp_path, monkeypatch):
    _gap_file(tmp_path, monkeypatch, "gap: null\n")
    make_campaign(
        tmp_path, monkeypatch, small=True, campaign=LLAMACPP, llamacpp_version="ovh-b13097"
    )
    markdown, summary, _ = _report(LLAMACPP)
    assert summary["engine"]["calibration_gap"] is None
    assert "écart de calibration non encore mesuré" in markdown


def test_ollama_report_is_unmarked(tmp_path, monkeypatch):
    make_campaign(tmp_path, monkeypatch, small=True)
    markdown, summary, charts = _report(CAMPAIGN)
    assert "engine" not in summary
    assert "‡" not in markdown
    assert all("‡" not in svg for svg in charts.values())


def test_campaign_engine_reads_the_manifest():
    assert campaign_engine({"blocking": {"ollama_version": "0.40.2"}}) == ("ollama", "0.40.2")
    llamacpp = {"blocking": {"backend": "llamacpp", "backend_version": "ovh-b13097"}}
    assert campaign_engine(llamacpp) == ("llamacpp", "ovh-b13097")


# -- Export publié -----------------------------------------------------------------------------


def test_release_with_both_engines_records_the_backend_and_validates(tmp_path, monkeypatch):
    make_campaign(tmp_path, monkeypatch, small=True)
    make_campaign(
        tmp_path, monkeypatch, small=True, campaign=LLAMACPP, llamacpp_version="ovh-b13097"
    )
    target = release.export_release([CAMPAIGN, LLAMACPP], "1.2.3", _registry())
    document = json.loads(target.read_text(encoding="utf-8"))
    assert [p.message for p in Draft202012Validator(_schema()).iter_errors(document)] == []
    records = {c["id"]: c for c in document["campaigns"]}
    assert records[CAMPAIGN]["backend"] == "ollama"
    assert records[CAMPAIGN]["backend_version"] == "0.40.2"
    assert records[CAMPAIGN]["ollama_version"] == "0.40.2"
    assert records[LLAMACPP]["backend"] == "llamacpp"
    assert records[LLAMACPP]["backend_version"] == "ovh-b13097"
    assert records[LLAMACPP]["ollama_version"] is None
    # Chaque résultat se rattache à sa campagne, donc à son moteur : la page publique marque ‡
    # ceux dont la campagne est llama.cpp.
    by_engine = {"ollama": 0, "llamacpp": 0}
    for result in document["results"]:
        by_engine[records[result["campaign"]]["backend"]] += 1
    assert by_engine["llamacpp"] > 0 and by_engine["ollama"] > 0


def _schema() -> dict:
    return json.loads(Path(SCHEMA_PATH).read_text(encoding="utf-8"))
