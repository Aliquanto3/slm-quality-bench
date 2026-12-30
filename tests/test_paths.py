"""Chemins des données (AD-2) : racine ``$QUALITY_BENCH_DATA``."""

from pathlib import Path

import pytest

from slm_quality_bench.common import paths


def test_data_root_follows_environment(_isolated_data_root):
    assert paths.data_root() == _isolated_data_root
    assert paths.machine_lock_path() == _isolated_data_root / "machine.lock"


def test_default_data_root_is_repo_data(monkeypatch):
    monkeypatch.delenv("QUALITY_BENCH_DATA")
    expected = Path(__file__).resolve().parents[1] / "data" / "quality_bench"
    assert paths.data_root() == expected


def test_campaign_paths(_isolated_data_root):
    base = _isolated_data_root / "campaigns" / "pilot-20261015"
    assert paths.campaign_dir("pilot-20261015") == base
    assert paths.generation_path("pilot-20261015") == base / "generation.jsonl"
    assert paths.generation_manifest_path("pilot-20261015") == base / "manifest.json"
    assert paths.warmups_path("pilot-20261015") == base / "warmups.jsonl"
    assert paths.generation_lock_path("pilot-20261015") == base / "generation.lock"
    assert paths.generation_stop_path("pilot-20261015") == base / "STOP"
    assert paths.grading_path("pilot-20261015") == base / "grading.jsonl"
    assert paths.log_path("pilot-20261015", "generate") == base / "log-generate.log"


def test_judgment_paths(_isolated_data_root):
    base = _isolated_data_root / "campaigns" / "c1" / "judgment-haiku"
    assert paths.judgment_dir("c1", "haiku") == base
    assert paths.judgment_path("c1", "haiku") == base / "judgment.jsonl"
    assert paths.judgment_manifest_path("c1", "haiku") == base / "manifest.json"
    assert paths.batches_path("c1", "haiku") == base / "batches.jsonl"
    assert paths.judgment_lock_path("c1", "haiku") == base / "judgment.lock"
    assert paths.judgment_stop_path("c1", "haiku") == base / "STOP"


def test_campaign_config_path_in_package():
    assert paths.campaign_config_path("pilot-20261015") == (
        paths.PACKAGE_DIR / "campaigns" / "pilot-20261015.yaml"
    )


@pytest.mark.parametrize("bad", ["", "../x", "a/b", "a\\b", "a|b", "..", ".hidden", "a b", "abc\n"])
def test_invalid_identifiers_refused(bad):
    with pytest.raises(ValueError):
        paths.campaign_dir(bad)


def test_set_paths(_isolated_data_root, tmp_path, monkeypatch):
    assert paths.set_config_path("set-v1") == paths.PACKAGE_DIR / "sets" / "set-v1.yaml"
    base = _isolated_data_root / "sets" / "set-v1"
    assert paths.set_dir("set-v1") == base
    assert paths.set_questions_path("set-v1") == base / "questions.jsonl"
    assert paths.set_tracks_path("set-v1") == base / "tracks.json"
    assert paths.sets_log_path("build-set") == _isolated_data_root / "sets" / "log-build-set.log"
    assert paths.private_dir() == _isolated_data_root / "private"
    assert paths.private_source_path("var-math-fr") == (
        _isolated_data_root / "private" / "var-math-fr.yaml"
    )
    assert paths.review_dir() == _isolated_data_root / "review"
    exports = tmp_path / "exports"
    monkeypatch.setenv("QUALITY_BENCH_EXPORTS", str(exports))
    assert paths.exports_root() == exports
    assert paths.set_index_path("set-v1") == exports / "sets" / "set-v1" / "index.jsonl"


def test_default_exports_root_is_repo_benchmarks(monkeypatch):
    monkeypatch.delenv("QUALITY_BENCH_EXPORTS")
    expected = Path(__file__).resolve().parents[1] / "benchmarks" / "quality"
    assert paths.exports_root() == expected


@pytest.mark.parametrize("bad", ["../x", "a/b", "a|b"])
def test_invalid_set_identifiers_refused(bad):
    with pytest.raises(ValueError):
        paths.set_dir(bad)


@pytest.mark.parametrize("name", ["sets", "references", "calibration", "References", "SETS"])
def test_reserved_export_dirs_are_refused_case_insensitively(name):
    """Sous Windows, « References » désigne le dossier réservé ``references/``."""
    with pytest.raises(ValueError, match="dossier réservé"):
        paths.campaign_exports_dir(name)


def test_campaign_exports_dir():
    assert paths.campaign_exports_dir("pilot-20261015") == paths.exports_root() / "pilot-20261015"


def test_calibration_paths(_isolated_data_root):
    base = _isolated_data_root / "calibration"
    assert paths.calibration_dir() == base
    assert paths.labels_path() == base / "labels.jsonl"
    assert paths.labels_todo_path("pilot-20261015", ".md") == base / "labels-todo-pilot-20261015.md"
    assert paths.calibration_report_path("c1", ".json") == (
        _isolated_data_root / "campaigns" / "c1" / "calibration-report.json"
    )
    with pytest.raises(ValueError):
        paths.labels_todo_path("../x", ".jsonl")


@pytest.mark.parametrize("command", ["generate", "judge", "grade", "precheck"])
def test_non_editable_install_without_data_env_is_refused(command, monkeypatch, tmp_path, capsys):
    """Paquet hors dépôt (pas de pyproject.toml au-dessus) et QUALITY_BENCH_DATA absent : les
    données iraient dans site-packages, la commande refuse (code 2) sans rien écrire."""
    from slm_quality_bench.__main__ import main

    site = tmp_path / "site-packages"
    monkeypatch.setattr(paths, "REPO_ROOT", site)
    monkeypatch.delenv(paths.DATA_ENV, raising=False)
    extra = ["--judge", "haiku", "--max-cost-usd", "1"] if command == "judge" else []
    assert main([command, "--campaign", "c1", *extra]) == 2
    assert paths.DATA_ENV in capsys.readouterr().err
    assert not site.exists()


def test_editable_install_or_data_env_is_accepted(monkeypatch, tmp_path):
    monkeypatch.delenv(paths.DATA_ENV, raising=False)
    assert paths.data_root_is_defined()  # dépôt : pyproject.toml au-dessus du paquet
    monkeypatch.setattr(paths, "REPO_ROOT", tmp_path)
    assert not paths.data_root_is_defined()
    monkeypatch.setenv(paths.DATA_ENV, str(tmp_path / "donnees"))
    assert paths.data_root_is_defined()
    paths.require_data_root()


def test_origin_dir_uses_new_name_by_default(_isolated_data_root, recwarn):
    assert paths.origin_dir() == paths.data_root() / "frugal-ai-workbench"
    assert not [w for w in recwarn if issubclass(w.category, FutureWarning)]


def test_origin_dir_falls_back_to_legacy_folder_with_warning(_isolated_data_root):
    legacy = paths.data_root() / "wavelocalai"
    legacy.mkdir(parents=True)
    with pytest.warns(FutureWarning, match="frugal-ai-workbench") as caught:
        assert paths.origin_dir() == legacy
    assert str(legacy) in str(caught[0].message)


def test_origin_dir_prefers_new_folder_when_both_exist(_isolated_data_root, recwarn):
    (paths.data_root() / "wavelocalai").mkdir(parents=True)
    new = paths.data_root() / "frugal-ai-workbench"
    new.mkdir()
    assert paths.origin_dir() == new
    assert not [w for w in recwarn if issubclass(w.category, FutureWarning)]


def test_annotator_files_and_export_name_are_built_in_one_place(tmp_path, monkeypatch):
    monkeypatch.setenv("QUALITY_BENCH_DATA", str(tmp_path))
    for suffix in (".jsonl", ".md", ".html"):
        assert (
            paths.labels_todo_path("c1", suffix, "t", "A1").name == f"labels-todo-c1-t-A1{suffix}"
        )
    assert paths.labels_export_name("c1", "t", "A1") == "labels-export-c1-t-A1.jsonl"
    with pytest.raises(ValueError, match="sans nom"):
        paths.labels_todo_path("c1", ".md", None, "A1")
    with pytest.raises(ValueError, match="annotateur invalide"):
        paths.labels_todo_path("c1", ".md", "t", "../x")
    with pytest.raises(ValueError, match="annotateur invalide"):
        paths.labels_export_name("c1", "t", "a/b")
