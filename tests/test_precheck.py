"""Sous-commande ``precheck`` : contrôles d'avant campagne en lecture seule, sur un jeu
synthétique et un Ollama simulé (aucun modèle, aucun GPU)."""

from __future__ import annotations

import pytest

from slm_quality_bench.__main__ import main
from slm_quality_bench.common import gpu, manifest, memory, paths
from slm_quality_bench.grading import nlp
from slm_quality_bench.precheck import run_checks

from .gpu_fakes import FakeSmi
from .test_generate_command import CAMPAIGN, _reset_logging, env  # noqa: F401

VERSION_LINE = 'ollama_version: "0.40.2"' + chr(10)


@pytest.fixture
def ready(env, monkeypatch, tmp_path):  # noqa: F811
    """Tout est en place : données, NLTK, fichiers de Frugal AI Workbench, rejeu de même jeu."""
    old_bench = tmp_path / "ancien.json"
    catalog = tmp_path / "catalogue.json"
    old_bench.write_text("{}", encoding="utf-8")
    catalog.write_text("{}", encoding="utf-8")
    monkeypatch.setenv(paths.OLD_BENCH_ENV, str(old_bench))
    monkeypatch.setenv(paths.CATALOG_ENV, str(catalog))
    monkeypatch.setattr(nlp, "missing_resources", lambda: [])
    monkeypatch.setattr(memory, "read_ram_available", lambda: (32768, 9000))  # RAM simulée
    monkeypatch.delenv(manifest.MACHINE_ENV, raising=False)  # nom d'hôte : hors PUBLIC_MACHINES
    config_path = env["config_dir"] / f"{CAMPAIGN}.yaml"
    config_text = config_path.read_text(encoding="utf-8") + VERSION_LINE
    config_path.write_text(config_text, encoding="utf-8")
    (env["config_dir"] / f"{CAMPAIGN}-replay.yaml").write_text(config_text, encoding="utf-8")
    env["replay"] = f"{CAMPAIGN}-replay"
    return env


def _checks(env, **kwargs):
    return run_checks(CAMPAIGN, env.get("replay"), "http://127.0.0.1:11434", **kwargs)


def test_everything_ready_has_no_failure_and_writes_nothing(ready):
    before = sorted(paths.data_root().rglob("*"))
    assert _checks(ready) == []
    assert sorted(paths.data_root().rglob("*")) == before  # lecture seule


def test_cli_exit_codes(ready, capsys):
    argv = ["precheck", "--campaign", CAMPAIGN, "--replay", ready["replay"]]
    assert main(argv) == 0
    ready["fake"].version = "0.40.3"
    assert main(argv) == 2
    assert "0.40.3" in capsys.readouterr().err


def test_wrong_ollama_version_is_refused_unless_chosen(ready):
    ready["fake"].version = "0.41.0"
    failures = _checks(ready)
    assert len(failures) == 1 and "0.41.0" in failures[0]
    assert _checks(ready, expected_version="0.41.0") == []
    assert _checks(ready, expected_version="") == []  # aucun contrôle de version


def test_expected_version_comes_from_the_campaign_yaml(ready, capsys):
    """Sans --ollama-version, la version attendue est ollama_version du YAML de campagne."""
    for name in (CAMPAIGN, ready["replay"]):
        path = ready["config_dir"] / f"{name}.yaml"
        path.write_text(
            path.read_text(encoding="utf-8").replace("0.40.2", "0.40.6"), encoding="utf-8"
        )
    failures = _checks(ready)
    assert len(failures) == 1 and "au lieu de 0.40.6" in failures[0]
    argv = ["precheck", "--campaign", CAMPAIGN, "--replay", ready["replay"]]
    assert main(argv) == 2
    assert main([*argv, "--ollama-version", "0.40.2"]) == 0
    ready["fake"].version = "0.40.6"
    assert main(argv) == 0


def test_replay_with_another_ollama_version_is_refused(ready):
    path = ready["config_dir"] / f"{ready['replay']}.yaml"
    path.write_text(path.read_text(encoding="utf-8").replace("0.40.2", "0.40.6"), encoding="utf-8")
    failures = _checks(ready)
    assert len(failures) == 1 and "même version d'Ollama" in failures[0]


def test_campaign_without_version_is_not_version_checked(ready):
    for name in (CAMPAIGN, ready["replay"]):
        path = ready["config_dir"] / f"{name}.yaml"
        text = path.read_text(encoding="utf-8").replace(VERSION_LINE, "")
        path.write_text(text, encoding="utf-8")
    ready["fake"].version = "0.41.0"
    assert _checks(ready) == []


def test_missing_nltk_is_refused_with_the_fetch_command(ready, monkeypatch):
    monkeypatch.setattr(nlp, "missing_resources", lambda: ["tokenizers/punkt"])
    failures = _checks(ready)
    assert len(failures) == 1 and "fetch-nltk" in failures[0]


def test_data_root_defaults_to_the_repository_and_must_exist(ready, monkeypatch, tmp_path):
    default = tmp_path / "depot" / "data" / "quality_bench"
    default.mkdir(parents=True)
    monkeypatch.delenv(paths.DATA_ENV)
    monkeypatch.setattr(paths, "REPO_ROOT", tmp_path / "depot")
    (tmp_path / "depot" / "pyproject.toml").write_text("", encoding="utf-8")  # dépôt réel
    assert not [f for f in _checks(ready) if "racine des données" in f]  # défaut existant : OK
    default.rmdir()
    assert any("racine des données absente (défaut du dépôt)" in f for f in _checks(ready))
    monkeypatch.setenv(paths.DATA_ENV, str(tmp_path / "absent"))
    assert any(f"absente ({paths.DATA_ENV})" in f for f in _checks(ready))
    monkeypatch.setenv(paths.DATA_ENV, "   ")  # définie mais blanche : libellé exact
    assert any(f"absente ({paths.DATA_ENV})" in f for f in _checks(ready))


def test_missing_frugal_ai_workbench_files_name_the_variables(ready, monkeypatch, tmp_path):
    monkeypatch.setenv(paths.OLD_BENCH_ENV, str(tmp_path / "nulle-part.json"))
    failures = _checks(ready)
    assert len(failures) == 1
    assert paths.OLD_BENCH_ENV in failures[0]


def test_missing_set_and_missing_model_are_listed_together(ready):
    paths.set_tracks_path("small-gen").unlink()
    ready["fake"].models.pop("m-plain:1b")
    failures = _checks(ready)
    assert any("jeu small-gen" in failure for failure in failures)
    assert any("m-plain:1b" in failure for failure in failures)


def test_unreachable_ollama_is_a_refusal(ready, monkeypatch):
    from slm_quality_bench.generation import commands
    from slm_quality_bench.ollama.client import OllamaClient

    monkeypatch.setattr(commands, "make_client", lambda url: OllamaClient("http://127.0.0.1:9"))
    failures = _checks(ready)
    assert failures and "Ollama joignable" in failures[0]


def test_missing_campaign_configuration_is_refused(ready):
    (ready["config_dir"] / f"{CAMPAIGN}-replay.yaml").unlink()
    failures = _checks(ready)
    assert any(f"{CAMPAIGN}-replay" in failure for failure in failures)


def test_public_machine_label_must_match_the_gpu_read_by_nvidia_smi(ready, monkeypatch):
    """Campagne lancée sur le portable avec le libellé de la tour : refus avant generate."""
    smi = FakeSmi()
    smi.names = ["NVIDIA GeForce RTX 3060 Laptop GPU"]
    monkeypatch.setattr(gpu, "RUN", smi)
    monkeypatch.setenv(manifest.MACHINE_ENV, "tour-rtx3050")
    failures = _checks(ready)
    assert len(failures) == 1 and "RTX 3060 Laptop GPU" in failures[0]
    assert "tour-rtx3050" in failures[0]
    monkeypatch.setenv(manifest.MACHINE_ENV, "portable-rtx3060")
    assert _checks(ready) == []


def test_unverifiable_gpu_of_a_public_label_is_refused(ready, monkeypatch):
    monkeypatch.setattr(gpu, "RUN", FakeSmi(error=FileNotFoundError()))
    monkeypatch.setenv(manifest.MACHINE_ENV, "portable-rtx3060")
    failures = _checks(ready)
    assert any("libellé de la machine" in f and "introuvable" in f for f in failures)


def test_label_outside_public_machines_skips_the_gpu_name_check(ready, monkeypatch):
    smi = FakeSmi()
    monkeypatch.setattr(gpu, "RUN", smi)
    monkeypatch.setenv(manifest.MACHINE_ENV, "poste-de-test")
    assert _checks(ready) == []
    assert not any("--query-gpu=name" in command for command in smi.commands)


def test_llamacpp_campaign_is_refused_without_calling_ollama(ready):
    from .test_generate_command import write_llamacpp_campaign

    write_llamacpp_campaign(ready["config_dir"])
    failures = run_checks(CAMPAIGN, None, "http://127.0.0.1:11434")
    assert failures == [
        "moteur de génération pris en charge : generation.backend: llamacpp pas encore pris en "
        "charge par generate ni precheck (seul ollama l'est)"
    ]
    assert ready["fake"].requests == []
