"""Deux colonnes AA du rapport (story 1.2) : version de référence et dernière version, jamais
mélangées ; corrélation propre à la dernière version ; avertissements ; lecteur ``/1`` et ``/2``."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from slm_quality_bench.common import paths
from slm_quality_bench.common.config import ConfigError
from slm_quality_bench.report import inputs as report_inputs
from slm_quality_bench.report.inputs import ReportError, _read_aa_file, aa_reference_version

from .report_factories import CAMPAIGN, aa_reference, make_campaign, write_aa_reference

ROOT = Path(__file__).resolve().parents[1]
REFERENCES = ROOT / "benchmarks" / "quality" / "references"


@pytest.fixture
def campaign(tmp_path, monkeypatch):
    return make_campaign(tmp_path, monkeypatch, n_models=4)


def _run(*extra):
    from slm_quality_bench.__main__ import main

    return main(["report", "--campaign", CAMPAIGN, *extra])


def _summary():
    path = paths.campaign_exports_dir(CAMPAIGN) / "summary.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _markdown():
    return (paths.campaign_exports_dir(CAMPAIGN) / "report.md").read_text(encoding="utf-8")


def _entries(tags, values, variant="non_reasoning"):
    return [
        {"tag": tag, "index": float(value), "status": "measured", "variant": variant}
        for tag, value in zip(tags, values, strict=False)
    ]


def _think_off(summary):
    return next(b for b in summary["tracks"] if b["track"] == "think_off")["spearman"]


def test_reference_and_latest_columns_never_mix(campaign):
    tags = campaign.models
    write_aa_reference(aa_reference("2026-10-01", _entries(tags, [40, 30, 20, 10])))
    write_aa_reference(aa_reference("2026-12-09", _entries(tags[:3], [3, 2, 1]), "5.0.2"))
    assert _run() == 0
    summary = _summary()
    spearman = _think_off(summary)
    assert spearman["version"] == "4.3.2"
    assert spearman["n"] == 4
    assert [r["reference"] for r in spearman["rows"]] == [40.0, 30.0, 20.0, 10.0]
    # Dernière version : valeurs v5.0.2 ; le 4e modèle n'y est pas, sa case reste vide.
    assert [r["latest"] for r in spearman["rows"]] == [3.0, 2.0, 1.0, None]
    assert spearman["latest"]["status"] == "computed"
    assert spearman["latest"]["version"] == "5.0.2"
    assert spearman["latest"]["date"] == "2026-12-09"
    assert spearman["latest"]["n"] == 3
    assert spearman["latest"]["models"] == tags[:3]
    assert summary["aa_reference"]["version"] == "4.3.2"
    assert summary["aa_reference"]["latest"]["version"] == "5.0.2"
    markdown = _markdown()
    assert "AA référence v4.3.2" in markdown
    assert "AA dernière version v5.0.2" in markdown
    assert "Indice AA v4.3.2 (référence) du 2026-10-01" in markdown
    assert "Indice AA v5.0.2 (dernière version) du 2026-12-09" in markdown


def test_model_missing_from_latest_has_an_empty_cell(campaign):
    tags = campaign.models
    write_aa_reference(aa_reference("2026-10-01", _entries(tags, [40, 30, 20, 10])))
    write_aa_reference(aa_reference("2026-12-09", _entries(tags[1:], [9, 8, 7]), "5.0.2"))
    assert _run() == 0
    first = _think_off(_summary())["rows"][0]
    assert first["model"] == tags[0]
    assert first["reference"] == 40.0
    assert first["latest"] is None
    line = next(row for row in _markdown().splitlines() if f"`{tags[0]}`" in row and "40,0" in row)
    assert line.endswith("| — |")


def test_latest_with_fewer_than_three_models_has_no_correlation(campaign):
    tags = campaign.models
    write_aa_reference(aa_reference("2026-10-01", _entries(tags, [40, 30, 20, 10])))
    write_aa_reference(aa_reference("2026-12-09", _entries(tags[:2], [5, 4]), "5.0.2"))
    assert _run() == 0
    latest = _think_off(_summary())["latest"]
    assert latest["status"] == "too_few"
    assert latest["n"] == 2
    assert latest["rho"] is None and latest["conclusion"] is None
    assert "trop peu de modèles notés" in _markdown()
    # La corrélation de référence n'est pas touchée.
    assert _think_off(_summary())["status"] == "computed"


def test_without_a_newer_version_there_is_no_latest_column(campaign):
    write_aa_reference(aa_reference("2026-10-01", _entries(campaign.models, [4, 3, 2, 1])))
    assert _run() == 0
    spearman = _think_off(_summary())
    assert spearman["latest"]["status"] == "absent"
    assert all(row["latest"] is None for row in spearman["rows"])
    assert "AA dernière version" not in _markdown()
    assert "Aucun relevé d'une version plus récente" in _markdown()


def test_stale_reading_warns(campaign):
    # Les générations de la campagne synthétique datent du 2026-10-15.
    write_aa_reference(aa_reference("2026-10-01", _entries(campaign.models, [4, 3, 2, 1])))
    assert _run() == 0
    warnings = _summary()["aa_warnings"]
    stale = [w for w in warnings if "antérieur à la fin de la campagne" in w]
    assert stale == [
        "le relevé AA le plus récent (2026-10-01) est antérieur à la fin de la campagne "
        "(2026-10-15) : refaire un relevé AA daté avant ce rapport."
    ]
    assert "Avertissement : le relevé AA le plus récent (2026-10-01)" in _markdown()


def test_recent_reading_does_not_warn_about_age(campaign):
    write_aa_reference(aa_reference("2026-10-01", _entries(campaign.models, [4, 3, 2, 1])))
    write_aa_reference(aa_reference("2026-12-09", _entries(campaign.models, [4, 3, 2, 1]), "5.0.2"))
    assert _run() == 0
    assert not [w for w in _summary()["aa_warnings"] if "antérieur" in w]


def test_unknown_tag_is_named_in_a_warning(campaign):
    entries = _entries(campaign.models, [4, 3, 2, 1])
    entries.append(
        {"tag": "ghost:1b", "index": 9.0, "status": "measured", "variant": "non_reasoning"}
    )
    write_aa_reference(aa_reference("2026-10-01", entries))
    assert _run() == 0
    unknown = [w for w in _summary()["aa_warnings"] if "ghost:1b" in w]
    assert unknown == [
        "le tag `ghost:1b` du relevé AA v4.3.2 du 2026-10-01 est absent de models.yaml : "
        "il ne s'apparie à aucun modèle."
    ]


def test_v1_reading_gets_its_version_from_the_source():
    path = paths.references_dir() / "aa-2026-10-17.json"
    path.parent.mkdir(parents=True)
    path.write_text(
        json.dumps(
            {
                "schema": "qb.aa_reference/1",
                "date": "2026-10-17",
                "source": "Artificial Analysis Intelligence Index v4.3.2, relevé manuel",
                "entries": [],
            }
        ),
        encoding="utf-8",
    )
    reading = _read_aa_file(path)
    assert reading.version == "4.3.2"
    assert reading.date == "2026-10-17"


def test_v1_reading_without_version_in_source_is_refused():
    path = paths.references_dir() / "aa-2026-10-17.json"
    path.parent.mkdir(parents=True)
    path.write_text(
        '{"schema": "qb.aa_reference/1", "date": "2026-10-17", "source": "x", "entries": []}',
        encoding="utf-8",
    )
    with pytest.raises(ReportError, match="version AA non déduisible de source"):
        _read_aa_file(path)


def test_committed_readings_carry_their_versions():
    paths.references_dir().mkdir(parents=True)
    for name, version in (("aa-2026-10-17.json", "4.3.2"), ("aa-2026-12-09.json", "5.0.2")):
        copy = paths.references_dir() / name
        shutil.copyfile(REFERENCES / name, copy)
        assert _read_aa_file(copy).version == version


def test_reference_version_is_a_versioned_setting():
    assert aa_reference_version() == "4.3.2"


def test_reference_version_setting_selects_the_reading(campaign, monkeypatch, tmp_path):
    write_aa_reference(aa_reference("2026-10-01", _entries(campaign.models, [4, 3, 2, 1])))
    write_aa_reference(aa_reference("2026-12-09", _entries(campaign.models, [1, 2, 3, 4]), "5.0.2"))
    setting = tmp_path / "aa.yaml"
    setting.write_text('reference_version: "5.0.2"\n', encoding="utf-8")
    monkeypatch.setattr(paths, "aa_settings_path", lambda: setting)
    assert _run() == 0
    summary = _summary()
    assert summary["aa_reference"]["version"] == "5.0.2"
    assert summary["aa_reference"]["latest"] is None
    assert [r["reference"] for r in _think_off(summary)["rows"]] == [1.0, 2.0, 3.0, 4.0]


def test_invalid_reference_version_setting_is_refused(monkeypatch, tmp_path):
    setting = tmp_path / "aa.yaml"
    setting.write_text("reference_version: latest\n", encoding="utf-8")
    monkeypatch.setattr(report_inputs.paths, "aa_settings_path", lambda: setting)
    with pytest.raises(ConfigError, match="reference_version"):
        aa_reference_version()


def test_aa_date_of_another_version_is_refused(campaign, capsys):
    # La version de référence ne change que dans aa.yaml : --aa-date ne peut pas désigner un
    # relevé v5.0.2 comme référence.
    write_aa_reference(aa_reference("2026-10-01", _entries(campaign.models, [4, 3, 2, 1])))
    write_aa_reference(aa_reference("2026-12-09", _entries(campaign.models, [4, 3, 2, 1]), "5.0.2"))
    assert _run("--aa-date", "2026-12-09") == 1
    assert "référence AA du 2026-12-09 en v5.0.2, alors que la version de référence est v4.3.2" in (
        capsys.readouterr().err
    )
    assert not (paths.campaign_exports_dir(CAMPAIGN) / "summary.json").exists()


def test_aa_date_of_the_reference_version_is_accepted(campaign):
    write_aa_reference(aa_reference("2026-09-01", _entries(campaign.models, [1, 2, 3, 4])))
    write_aa_reference(aa_reference("2026-10-01", _entries(campaign.models, [4, 3, 2, 1])))
    assert _run("--aa-date", "2026-09-01") == 0
    summary = _summary()
    assert summary["aa_reference"]["date"] == "2026-09-01"
    assert _think_off(summary)["rows"][0]["reference"] == 1.0


def test_summary_is_report_v2_and_v1_stays_closed(campaign):
    from slm_quality_bench.common.schemas import SchemaValidationError, validate

    write_aa_reference(aa_reference("2026-10-01", _entries(campaign.models, [4, 3, 2, 1])))
    assert _run() == 0
    summary = _summary()
    assert summary["schema"] == "qb.report/2"
    # Un résumé /2 relabellisé /1 est refusé : le schéma /1 publié n'a pas gagné de champ.
    with pytest.raises(SchemaValidationError):
        validate({**summary, "schema": "qb.report/1"})
