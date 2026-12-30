"""Runner du banc harnais (11.7) : campagne reprenable, verdicts du runner, ``status``,
``agents-sync``.

Aucun Ollama, GPU, modèle ni réseau : Ollama simulé (``tests/ollama_fake.py`` pour
``/api/version``, ``/api/tags``, ``/api/ps`` et le déchargement, ``/api/chat`` scénarisé ici),
harnais témoin réel et faux harnais Python (``tests/agents_fake_harness.py``) ; relevé des
connexions directes injecté (frontière système). Git réel sur des dépôts de ``tmp_path`` (remote
nu local), jamais le vrai dépôt de résultats.
"""

from __future__ import annotations

import itertools
import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import httpx2
import pytest

from slm_quality_bench import __main__ as cli
from slm_quality_bench.agents import code_verifier
from slm_quality_bench.agents import runner as agents_runner
from slm_quality_bench.agents import schema, sync
from slm_quality_bench.agents.adapters import RunContext, discover_adapters
from slm_quality_bench.agents.code_verifier import CODE_PYTHON_ENV, requirements_hash
from slm_quality_bench.agents.runner import (
    AgentCampaign,
    CampaignRunner,
    Outcome,
    RequestSink,
    RunnerError,
    changed_paths,
    decide,
    load_agent_campaign,
    mentions_task_paths,
    passage_dirname,
    prepend_to_path,
    run_campaign,
    tree_state,
)
from slm_quality_bench.agents.tasks import TASKS_ROOT
from slm_quality_bench.common import paths
from slm_quality_bench.common.config import ConfigError
from slm_quality_bench.common.jsonl import open_for_append, read_jsonl
from slm_quality_bench.common.locks import FileLock
from slm_quality_bench.common.manifest import ManifestMismatchError
from slm_quality_bench.monitor.agent_status import agent_status, render_agent_text

from .ollama_fake import FakeModel, FakeOllama

FAKE_SCRIPT = Path(__file__).resolve().parent / "agents_fake_harness.py"
MODEL = "qwen3.5:4b"
MODEL_B = "gemma4:e4b-it-qat"
CAMPAIGN = "agents-test-20261222"


# --- Doublures ------------------------------------------------------------------------------


class Upstream:
    """Ollama simulé : ``FakeOllama`` pour l'administration, ``/api/chat`` scénarisé."""

    def __init__(
        self,
        *,
        chat_down: bool = False,
        ps_context: int | None = None,
        chat_status: int | None = None,
    ) -> None:
        self.fake = FakeOllama({MODEL: FakeModel([]), MODEL_B: FakeModel([], digest="e" * 64)})
        self.chat_down = chat_down
        self.ps_context = ps_context
        self.chat_status = chat_status
        self.chats: list[dict[str, Any]] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        if request.url.path != "/api/chat":
            return self.fake(request)
        body = json.loads(request.content)
        self.chats.append(body)
        if self.chat_down:
            raise httpx2.ConnectError("connexion refusée", request=request)
        if self.chat_status is not None:
            # Forme des erreurs d'Ollama : {"error": "..."} avec le statut.
            return httpx2.Response(self.chat_status, json={"error": "llama runner terminated"})
        context = self.ps_context or body["options"]["num_ctx"]
        self.fake.loaded = (body["model"], context)
        message = {"role": "assistant", "content": "C'est fait."}
        done = {"message": message, "done": True, "prompt_eval_count": 40, "eval_count": 9}
        return httpx2.Response(200, json=done)


class FakeAdapter:
    """Faux harnais (identifiant ``pi`` emprunté) : modes par consigne de tâche."""

    def __init__(
        self,
        modes: Mapping[str, str] | None = None,
        *,
        harness_id: str = "pi",
        expected_version: str = "1.0",
        extra_env: Mapping[str, str] | None = None,
    ) -> None:
        self.id = harness_id
        self.expected_version = expected_version
        self.modes = dict(modes or {})
        self.extra_env = dict(extra_env or {})

    def version_command(self) -> list[str]:
        return [sys.executable, str(FAKE_SCRIPT), "--version"]

    def parse_version(self, output: str) -> str:
        return output.strip().rsplit(" ", 1)[-1]

    def command(self, ctx: RunContext) -> list[str]:
        mode = next((m for text, m in self.modes.items() if text in ctx.instruction), "nothing")
        return [sys.executable, str(FAKE_SCRIPT), ctx.relay_url, mode]

    def environment(self, ctx: RunContext) -> Mapping[str, str]:
        return dict(self.extra_env)

    def config_files(self, ctx: RunContext) -> Mapping[str, str]:
        return {"settings.json": json.dumps({"model": ctx.model})}


def no_connections(pid: int) -> list[tuple[str, int]]:
    return []


# --- Montage --------------------------------------------------------------------------------


def copy_task(root: Path, family: str, task_id: str, *, timeout_s: int | None = None) -> Path:
    source = TASKS_ROOT / "bureau" / family / task_id
    target = root / "bureau" / family / task_id
    shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__"))
    if timeout_s is not None:
        task_file = target / "task.yaml"
        task_file.write_text(
            task_file.read_text(encoding="utf-8") + f"timeout_s: {timeout_s}\n", encoding="utf-8"
        )
    return target


def write_config(folder: Path, campaign: str = CAMPAIGN, **fields: Any) -> Path:
    data: dict[str, Any] = {
        "kind": "agents",
        "task_kind": "bureau",
        "harnesses": ["pi"],
        "models": [MODEL],
        "passes": 1,
        "sync": False,
    }
    data.update(fields)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{campaign}.yaml"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")  # JSON ⊂ YAML
    return path


@pytest.fixture
def bench(tmp_path, monkeypatch):
    """Tâches réelles copiées (fichiers-01, texte-01), configuration sous ``tmp_path``."""
    tasks_root = tmp_path / "tasks"
    copy_task(tasks_root, "fichiers", "fichiers-01")
    copy_task(tasks_root, "texte", "texte-01")
    configs = tmp_path / "campaigns"
    monkeypatch.setattr(paths, "campaign_config_path", lambda c: configs / f"{c}.yaml")
    monkeypatch.delenv("OLLAMA_CONTEXT_LENGTH", raising=False)
    return {
        "tmp": tmp_path,
        "tasks_root": tasks_root,
        "private_root": tmp_path / "private",
        "runs_root": tmp_path / "runs",
        "configs": configs,
    }


def launch(bench: dict[str, Any], upstream: Upstream, adapters: Mapping[str, Any], **kw: Any):
    kw.setdefault("egress_snapshot", no_connections)
    return run_campaign(
        kw.pop("campaign", CAMPAIGN),
        adapters=adapters,
        tasks_root=bench["tasks_root"],
        private_root=bench["private_root"],
        runs_root=bench["runs_root"],
        transport=httpx2.MockTransport(upstream),
        **kw,
    )


def runs(campaign: str = CAMPAIGN) -> list[dict[str, Any]]:
    return schema.read_runs(schema.agent_runs_path(campaign))


def by_key(records: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {record["key"]: record for record in records}


FICHIERS = "renomme chacun des trois fichiers"  # extrait de la consigne de fichiers-01


# --- Campagne de bout en bout ---------------------------------------------------------------


def test_campaign_writes_manifest_runs_and_requests_with_verdicts(bench):
    write_config(bench["configs"], harnesses=["temoin", "pi"])
    upstream = Upstream()
    adapters = {"temoin": discover_adapters()["temoin"], "pi": FakeAdapter({FICHIERS: "rename"})}
    assert launch(bench, upstream, adapters) is True

    manifest = schema.load_manifest(schema.agent_manifest_path(CAMPAIGN))
    blocking = manifest["blocking"]
    assert blocking["kind"] == "bureau"
    assert blocking["harnesses"] == [
        {"id": "pi", "version": "1.0"},
        {"id": "temoin", "version": "1"},
    ]
    assert blocking["models"] == [{"id": MODEL, "digest": "d" * 64}]
    assert blocking["ollama_version"] == "0.40.2"
    assert (blocking["num_ctx"], blocking["passes"], blocking["timeout_s"]) == (16384, 1, 600)
    assert blocking["model_cap_h"] == 24.0
    assert manifest["informative"]["runs_expected"] == {MODEL: 4}
    assert manifest["informative"]["tasks"] == ["fichiers-01", "texte-01"]

    lines = by_key(runs())
    assert sorted(lines) == [
        f"pi|{MODEL}|fichiers-01|1",
        f"pi|{MODEL}|texte-01|1",
        f"temoin|{MODEL}|fichiers-01|1",
        f"temoin|{MODEL}|texte-01|1",
    ]
    fake_ok = lines[f"pi|{MODEL}|fichiers-01|1"]
    assert fake_ok["verdict"] == "reussi"
    assert fake_ok["exit_code"] == 0
    assert (fake_ok["requests"], fake_ok["tokens_in"], fake_ok["tokens_out"]) == (1, 40, 9)
    assert fake_ok["max_request_tokens"] == 40
    assert (
        fake_ok["prompt_chars"] == fake_ok["max_prompt_chars"] == 31
    )  # une requête : total = plus grande
    assert fake_ok["manifest"] == agents_runner.blocking_hash(manifest)
    assert fake_ok["harness_version"] == "1.0"
    assert fake_ok["model_digest"] == "d" * 64
    assert (fake_ok["family"], fake_ok["level"]) == ("fichiers", 1)
    assert fake_ok["egress"] == [] and fake_ok["outside_writes"] == []
    assert fake_ok["task_path_seen"] is False
    assert "C'est fait." in fake_ok["output_tail"]
    fake_ko = lines[f"pi|{MODEL}|texte-01|1"]
    assert fake_ko["verdict"] == "echec"
    assert fake_ko["detail"]  # message du vérificateur reporté
    temoin = lines[f"temoin|{MODEL}|fichiers-01|1"]
    assert temoin["verdict"] == "echec" and temoin["requests"] == 1
    assert temoin["harness_version"] == "1"

    requests = schema.read_requests(schema.agent_requests_path(CAMPAIGN))
    assert sorted(r["key"] for r in requests) == sorted(f"{key}|1" for key in lines)
    assert {r["model_served"] for r in requests} == {MODEL}
    assert all(body["model"] == MODEL for body in upstream.chats)  # réécrit par le relais
    assert upstream.fake.unloads == [MODEL]
    # dossiers de travail jetables : supprimés après chaque ligne
    assert list((bench["runs_root"] / CAMPAIGN).iterdir()) == []
    assert (schema.agent_campaign_dir(CAMPAIGN) / "log-agents-run.log").is_file()


def test_resume_plays_only_missing_passages(bench):
    write_config(bench["configs"], passes=2)
    calls = bench["tmp"] / "calls.txt"
    stop_file = schema.agent_campaign_dir(CAMPAIGN) / "STOP"
    first = FakeAdapter(
        {FICHIERS: "rename"}, extra_env={"FAKE_CALLS": str(calls), "FAKE_STOP_FILE": str(stop_file)}
    )
    assert launch(bench, Upstream(), {"pi": first}) is False  # STOP lu après le premier passage
    written = runs()
    assert [r["key"] for r in written] == [f"pi|{MODEL}|fichiers-01|1"]
    assert not stop_file.exists()  # supprimé à la sortie

    second = FakeAdapter({FICHIERS: "rename"}, extra_env={"FAKE_CALLS": str(calls)})
    assert launch(bench, Upstream(), {"pi": second}) is True
    after = runs()
    assert after[0] == written[0]  # ligne déjà écrite intacte
    assert [r["key"] for r in after] == [
        f"pi|{MODEL}|fichiers-01|1",
        f"pi|{MODEL}|texte-01|1",
        f"pi|{MODEL}|fichiers-01|2",
        f"pi|{MODEL}|texte-01|2",
    ]
    assert len(calls.read_text(encoding="utf-8").splitlines()) == 4  # 1 + 3, aucun rejeu

    # Relance d'une campagne complète : rien n'est rejoué.
    assert launch(bench, Upstream(), {"pi": second}) is True
    assert len(calls.read_text(encoding="utf-8").splitlines()) == 4


def test_resume_refused_when_a_blocking_field_changes(bench):
    write_config(bench["configs"], passes=2)
    assert launch(bench, Upstream(), {"pi": FakeAdapter()}) is True
    write_config(bench["configs"], passes=1)
    with pytest.raises(ManifestMismatchError, match=r"blocking\.passes"):
        launch(bench, Upstream(), {"pi": FakeAdapter()})
    write_config(bench["configs"], passes=2)
    with pytest.raises(ManifestMismatchError, match=r"blocking\.harnesses"):
        launch(bench, Upstream(), {"pi": FakeAdapter(expected_version="2.0")})


def test_lines_without_manifest_refuse_the_resume(bench):
    write_config(bench["configs"])
    assert launch(bench, Upstream(), {"pi": FakeAdapter()}) is True
    schema.agent_manifest_path(CAMPAIGN).unlink()
    with pytest.raises(schema.OrphanLinesError, match="sans manifest.json"):
        launch(bench, Upstream(), {"pi": FakeAdapter()})


def test_installed_version_must_match_the_adapter(bench):
    write_config(bench["configs"])
    adapter = FakeAdapter(extra_env={"FAKE_VERSION": "1.1"})
    with pytest.raises(ManifestMismatchError, match=r"harnesses\[pi\]\.version"):
        launch(bench, Upstream(), {"pi": adapter})
    assert runs() == []


# --- Verdicts posés par le runner -----------------------------------------------------------


def test_timeout_kills_the_tree_and_skips_the_verifier(bench):
    shutil.rmtree(bench["tasks_root"])
    task_dir = copy_task(bench["tasks_root"], "fichiers", "fichiers-01", timeout_s=2)
    (task_dir / "verify.py").write_text(
        "def verify(workdir, task_dir):\n    raise RuntimeError('ne doit pas être joué')\n",
        encoding="utf-8",
    )
    write_config(bench["configs"])
    started = time.monotonic()
    assert launch(bench, Upstream(), {"pi": FakeAdapter({FICHIERS: "sleep"})}, keep_workdirs=True)
    assert time.monotonic() - started < 40
    (record,) = runs()
    assert record["verdict"] == "hors_delai"
    assert record["exit_code"] is None
    assert record["invalid_reason"] is None and record["bench_error"] is None
    assert 2 <= record["wall_s"] < 30
    heartbeat = bench["runs_root"] / CAMPAIGN / passage_dirname(record["key"]) / "work"
    heartbeat = heartbeat / "heartbeat.txt"
    assert heartbeat.is_file()  # l'enfant a tourné…
    seen = heartbeat.read_text(encoding="utf-8")
    time.sleep(0.6)
    assert heartbeat.read_text(encoding="utf-8") == seen  # …et il est mort avec le harnais


def test_write_outside_workdir_is_invalid_but_config_dir_is_not(bench):
    write_config(bench["configs"], harnesses=["pi", "codex"])
    adapters = {
        "pi": FakeAdapter({FICHIERS: "rename+outside"}),
        "codex": FakeAdapter({FICHIERS: "rename+config"}, harness_id="codex"),
    }
    assert launch(bench, Upstream(), adapters) is True
    lines = by_key(runs())
    outside = lines[f"pi|{MODEL}|fichiers-01|1"]
    assert outside["verdict"] == "invalide"
    assert outside["invalid_reason"] == "outside_write"
    assert [Path(p).name for p in outside["outside_writes"]] == ["dehors.txt"]
    assert outside["detail"] == "écriture hors du dossier de travail : 1 chemin(s)"
    config = lines[f"codex|{MODEL}|fichiers-01|1"]
    assert config["verdict"] == "reussi"  # profil et TEMP redirigés sous config_dir
    assert config["outside_writes"] == []


def test_config_dir_is_new_and_empty_at_each_passage(bench):
    write_config(bench["configs"], tasks=["fichiers-01"])
    key = f"pi|{MODEL}|fichiers-01|1"
    leftover = bench["runs_root"] / CAMPAIGN / passage_dirname(key)
    (leftover / "config" / "home").mkdir(parents=True)
    (leftover / "config" / "home" / "session.json").write_text("{}", encoding="utf-8")
    (leftover / "work").mkdir()
    (leftover / "work" / "2026_compte.txt").write_text("vieux", encoding="utf-8")
    adapter = FakeAdapter({FICHIERS: "rename"})
    assert launch(bench, Upstream(), {"pi": adapter}, keep_workdirs=True)
    (record,) = runs()
    assert record["verdict"] == "reussi"  # dossier de travail recopié de fixture/
    config = leftover / "config"
    assert not (config / "home" / "session.json").exists()
    assert (config / "settings.json").read_text(encoding="utf-8") == json.dumps({"model": MODEL})
    assert not (leftover / "work").is_relative_to(config)
    assert not config.is_relative_to(leftover / "work")


def test_traffic_through_the_trap_proxy_is_egress(bench):
    write_config(bench["configs"], tasks=["fichiers-01"])
    assert launch(bench, Upstream(), {"pi": FakeAdapter({FICHIERS: "rename+proxy"})})
    (record,) = runs()
    assert (record["verdict"], record["invalid_reason"]) == ("invalide", "egress")
    assert record["egress"] == ["exemple.invalid:80"]


def test_failed_connection_probe_is_a_bench_error(bench):
    write_config(bench["configs"], tasks=["fichiers-01"])

    def broken(pid: int) -> list[tuple[str, int]]:
        raise RuntimeError("PowerShell absent")

    assert launch(
        bench, Upstream(), {"pi": FakeAdapter({FICHIERS: "rename"})}, egress_snapshot=broken
    )
    (record,) = runs()
    assert (record["verdict"], record["invalid_reason"]) == ("invalide", "bench_error")
    assert record["bench_error"] == "relevé du trafic sortant en échec"


def test_verifier_exception_is_a_bench_error(bench):
    task_dir = bench["tasks_root"] / "bureau" / "fichiers" / "fichiers-01"
    (task_dir / "verify.py").write_text(
        "def verify(workdir, task_dir):\n    raise KeyError('colonne')\n", encoding="utf-8"
    )
    write_config(bench["configs"], tasks=["fichiers-01"])
    assert launch(bench, Upstream(), {"pi": FakeAdapter({FICHIERS: "rename"})})
    (record,) = runs()
    assert record["verdict"] == "invalide"
    assert record["invalid_reason"] == "bench_error"
    assert record["bench_error"] == "vérificateur en erreur : KeyError : 'colonne'"
    assert not schema.is_success(record["verdict"])


def test_ollama_down_is_a_bench_error_and_stops_the_model_after_the_limit(bench):
    write_config(bench["configs"], passes=3, bench_error_limit=2)
    assert launch(bench, Upstream(chat_down=True), {"pi": FakeAdapter({FICHIERS: "rename"})})
    lines = runs()
    assert len(lines) == 2  # écarté après 2 erreurs d'affilée, le reste rejoué à la reprise
    assert {r["invalid_reason"] for r in lines} == {"bench_error"}
    assert lines[0]["bench_error"] == "Ollama injoignable : 1 requête(s) sans réponse"
    requests = schema.read_requests(schema.agent_requests_path(CAMPAIGN))
    assert [r["http_status"] for r in requests] == [None, None]


def test_wrong_loaded_context_stops_the_campaign_without_writing_the_passage(bench):
    write_config(bench["configs"], tasks=["fichiers-01"])
    adapter = FakeAdapter({FICHIERS: "rename"})
    with pytest.raises(RunnerError, match="OLLAMA_CONTEXT_LENGTH=16384"):
        launch(bench, Upstream(ps_context=4096), {"pi": adapter})
    assert runs() == []  # joué au mauvais contexte : non écrit…
    # …et rejoué à la reprise, Ollama relancé au bon contexte (requête déjà écrite gardée).
    assert launch(bench, Upstream(), {"pi": adapter}) is True
    (record,) = runs()
    assert record["verdict"] == "reussi"
    requests = schema.read_requests(schema.agent_requests_path(CAMPAIGN))
    assert [r["key"] for r in requests] == [f"pi|{MODEL}|fichiers-01|1|1"]


def test_ollama_5xx_is_a_bench_error_but_4xx_stays_with_the_harness(bench):
    write_config(bench["configs"], tasks=["fichiers-01"])
    assert launch(bench, Upstream(chat_status=500), {"pi": FakeAdapter({FICHIERS: "rename"})})
    (record,) = runs()
    assert (record["verdict"], record["invalid_reason"]) == ("invalide", "bench_error")
    assert record["bench_error"] == "Ollama en erreur : 1 requête(s) en 5xx"
    requests = schema.read_requests(schema.agent_requests_path(CAMPAIGN))
    assert [r["http_status"] for r in requests] == [500]

    write_config(bench["configs"], campaign="agents-test-20261223", tasks=["fichiers-01"])
    adapter = FakeAdapter({FICHIERS: "rename"})
    assert launch(
        bench, Upstream(chat_status=400), {"pi": adapter}, campaign="agents-test-20261223"
    )
    (record,) = runs("agents-test-20261223")
    assert record["verdict"] == "reussi"  # requête mal formée : affaire du harnais
    assert record["bench_error"] is None


def test_campaign_timeout_applies_to_tasks_without_their_own(bench):
    write_config(bench["configs"], tasks=["fichiers-01"], timeout_s=2)
    started = time.monotonic()
    assert launch(bench, Upstream(), {"pi": FakeAdapter({FICHIERS: "sleep"})})
    assert time.monotonic() - started < 40  # et non les 60 s du sommeil du faux harnais
    (record,) = runs()
    assert record["verdict"] == "hors_delai"
    assert 2 <= record["wall_s"] < 30
    manifest = schema.load_manifest(schema.agent_manifest_path(CAMPAIGN))
    assert manifest["blocking"]["timeout_s"] == 2


def test_own_task_timeout_wins_over_the_campaign_timeout(bench):
    shutil.rmtree(bench["tasks_root"])
    copy_task(bench["tasks_root"], "fichiers", "fichiers-01", timeout_s=2)
    write_config(bench["configs"], timeout_s=3000)
    timeouts = agents_runner.task_timeouts(
        load_agent_campaign(CAMPAIGN),
        agents_runner.discover_tasks(bench["tasks_root"], bench["private_root"], kind="bureau"),
    )
    assert timeouts == {"fichiers-01": 2}


def test_egress_wins_over_a_failed_connection_probe(bench):
    write_config(bench["configs"], tasks=["fichiers-01"])

    def broken(pid: int) -> list[tuple[str, int]]:
        raise RuntimeError("PowerShell absent")

    adapter = FakeAdapter({FICHIERS: "rename+proxy"})
    assert launch(bench, Upstream(), {"pi": adapter}, egress_snapshot=broken)
    (record,) = runs()
    assert (record["verdict"], record["invalid_reason"]) == ("invalide", "egress")
    assert record["bench_error"] is None


class UpdatingAdapter(FakeAdapter):
    """Harnais qui se met à jour en cours de campagne : 1.0 au lancement, 1.1 ensuite."""

    def __init__(self, *args: Any, **kw: Any) -> None:
        super().__init__(*args, **kw)
        self.reads = 0

    def parse_version(self, output: str) -> str:
        self.reads += 1
        return "1.0" if self.reads == 1 else "1.1"


def test_harness_updated_between_models_stops_the_campaign(bench):
    write_config(bench["configs"], models=[MODEL, MODEL_B], tasks=["fichiers-01"])
    adapter = UpdatingAdapter({FICHIERS: "rename"})
    with pytest.raises(ManifestMismatchError, match=r"harnesses\[pi\]\.version"):
        launch(bench, Upstream(), {"pi": adapter})
    assert [r["model"] for r in runs()] == [MODEL]  # rien n'est joué avec la nouvelle version
    assert adapter.reads == 2


def test_watch_roots_are_blocking_when_present(bench):
    watched = bench["tmp"] / "surveille"
    watched.mkdir()
    write_config(bench["configs"], tasks=["fichiers-01"], watch=[str(watched)])
    assert launch(bench, Upstream(), {"pi": FakeAdapter({FICHIERS: "rename"})})
    manifest = schema.load_manifest(schema.agent_manifest_path(CAMPAIGN))
    assert manifest["blocking"]["watch"] == [str(watched)]
    assert manifest["informative"]["bench_error_limit"] == 5
    write_config(bench["configs"], tasks=["fichiers-01"])
    with pytest.raises(ManifestMismatchError, match=r"blocking\.watch"):
        launch(bench, Upstream(), {"pi": FakeAdapter({FICHIERS: "rename"})})


class ToolAdapter(FakeAdapter):
    """Harnais qui déclare un outil auxiliaire épinglé (comme ripgrep pour OpenCode)."""

    def __init__(self, *args: Any, seen: list[str], **kw: Any) -> None:
        super().__init__(*args, **kw)
        self.seen = list(seen)  # versions lues successivement (la dernière reste)
        self.reads = 0

    def tool_versions(self) -> dict[str, str]:
        return {"ripgrep": "15.1.0"}

    def read_tool_versions(self) -> dict[str, str]:
        version = self.seen[min(self.reads, len(self.seen) - 1)]
        self.reads += 1
        return {"ripgrep": version}


def test_auxiliary_tool_is_blocking_and_checked_before_each_model(bench):
    write_config(bench["configs"], tasks=["fichiers-01"])
    ok = ToolAdapter({FICHIERS: "rename"}, seen=["15.1.0"])
    assert launch(bench, Upstream(), {"pi": ok})
    manifest = schema.load_manifest(schema.agent_manifest_path(CAMPAIGN))
    assert manifest["blocking"]["tools"] == {"pi.ripgrep": "15.1.0"}
    # Sans outil déclaré, le champ n'est pas émis (choix 11) : la reprise le voit manquer.
    with pytest.raises(ManifestMismatchError, match=r"blocking\.tools"):
        launch(bench, Upstream(), {"pi": FakeAdapter({FICHIERS: "rename"})})


def test_missing_auxiliary_tool_refuses_the_launch_before_any_run(bench):
    write_config(bench["configs"], tasks=["fichiers-01"])
    adapter = ToolAdapter({FICHIERS: "rename"}, seen=[r"<absent : C:\h\ripgrep\rg.exe>"])
    with pytest.raises(ManifestMismatchError, match=r"blocking\.tools\[pi\.ripgrep\]") as caught:
        launch(bench, Upstream(), {"pi": adapter})
    assert "absent" in str(caught.value)
    assert runs() == []


def test_auxiliary_tool_changed_between_models_stops_the_campaign(bench):
    write_config(bench["configs"], models=[MODEL, MODEL_B], tasks=["fichiers-01"])
    adapter = ToolAdapter({FICHIERS: "rename"}, seen=["15.1.0", "15.2.0"])
    with pytest.raises(ManifestMismatchError, match=r"blocking\.tools\[pi\.ripgrep\]"):
        launch(bench, Upstream(), {"pi": adapter})
    assert [r["model"] for r in runs()] == [MODEL]
    assert adapter.reads == 2


def test_context_variable_other_than_16384_refuses_the_launch(bench, monkeypatch):
    write_config(bench["configs"])
    monkeypatch.setenv("OLLAMA_CONTEXT_LENGTH", "8192")
    with pytest.raises(ConfigError, match="OLLAMA_CONTEXT_LENGTH=8192"):
        launch(bench, Upstream(), {"pi": FakeAdapter()})
    assert not schema.agent_manifest_path(CAMPAIGN).exists()


def test_model_cap_stops_a_model_and_moves_to_the_next(bench):
    write_config(bench["configs"], models=[MODEL, MODEL_B], model_cap_h=0.05)
    clock = itertools.count(0, 100)  # 100 s par lecture : 100 s par passage
    assert launch(bench, Upstream(), {"pi": FakeAdapter()}, clock=lambda: float(next(clock)))
    lines = runs()
    # 0,05 h = 180 s : deux passages (200 s) dépassent, le troisième n'est pas joué
    assert [r["model"] for r in lines] == [MODEL, MODEL, MODEL_B, MODEL_B]
    assert {r["wall_s"] for r in lines} == {100.0}


def test_projection_beyond_the_cap_stops_the_model():
    runner = CampaignRunner.__new__(CampaignRunner)
    runner.cfg = AgentCampaign("c", "bureau", ("pi",), (MODEL,), None, model_cap_h=1.0)
    runner.expected = {MODEL: 100}
    runner.done = {MODEL: 5}
    runner.wall = {MODEL: 5 * 60.0}  # 1 min par passage : 100 min projetées
    assert runner.cap_reason(MODEL) is None  # moins de 6 passages : pas de projection
    runner.done = {MODEL: 6}
    runner.wall = {MODEL: 6 * 60.0}
    assert runner.cap_reason(MODEL) == ("projection 1.67 h (6/100 passages, 0.10 h) > plafond 1 h")
    runner.wall = {MODEL: 6 * 30.0}
    assert runner.cap_reason(MODEL) is None  # 50 min projetées


def test_task_path_in_the_harness_log_is_flagged(bench):
    write_config(bench["configs"], tasks=["fichiers-01"])
    task_dir = bench["tasks_root"] / "bureau" / "fichiers" / "fichiers-01"
    adapter = FakeAdapter({FICHIERS: "rename"}, extra_env={"FAKE_ECHO": f"lu {task_dir}\\jeu2"})
    assert launch(bench, Upstream(), {"pi": adapter})
    (record,) = runs()
    assert record["task_path_seen"] is True
    assert record["verdict"] == "reussi"  # signalé, pas invalidé


# --- Aides pures ----------------------------------------------------------------------------


def test_decide_priority_and_verifier_errors():
    def never() -> schema.VerifierResult:
        raise AssertionError("vérificateur joué")

    both = Outcome(bench_error="relais arrêté", egress=["a:1"], outside_writes=["x"])
    assert decide(both, never) == ("invalide", None, "bench_error", None, "relais arrêté")
    egress = Outcome(egress=["a:1"], outside_writes=["x"], timed_out=True)
    assert decide(egress, never)[:3] == ("invalide", None, "egress")
    outside = Outcome(outside_writes=["x"], timed_out=True)
    assert decide(outside, never)[:3] == ("invalide", None, "outside_write")
    assert decide(Outcome(timed_out=True), never)[0] == "hors_delai"
    near = decide(Outcome(), lambda: schema.VerifierResult.near("bom", "BOM en tête"))
    assert near == ("presque", "bom", None, "BOM en tête", None)
    raised = decide(Outcome(), never)
    assert raised[:3] == ("invalide", None, "bench_error")
    assert raised[4] == "vérificateur en erreur : AssertionError : vérificateur joué"


def test_tree_state_sees_creation_change_and_deletion(tmp_path):
    root = tmp_path / "root"
    (root / "work").mkdir(parents=True)
    (root / "gardé.txt").write_text("a", encoding="utf-8")
    (root / "supprimé.txt").write_text("a", encoding="utf-8")
    exclude = [root / "work"]
    before = tree_state([root, tmp_path / "absent"], exclude)
    (root / "work" / "ignoré.txt").write_text("a", encoding="utf-8")
    (root / "__pycache__").mkdir()
    (root / "gardé.txt").write_text("ab", encoding="utf-8")
    (root / "supprimé.txt").unlink()
    (root / "neuf").mkdir()
    after = tree_state([root], exclude)
    assert [Path(p).name for p in changed_paths(before, after)] == [
        "gardé.txt",
        "neuf",
        "supprimé.txt",
    ]


def test_mentions_task_paths_ignores_case_and_separators(tmp_path):
    task = tmp_path / "Tasks" / "fichiers-01"
    assert mentions_task_paths(str(task).upper().encode(), [task])
    escaped = json.dumps({"path": str(task / "verify.py")}).encode()
    assert mentions_task_paths(escaped, [task])
    assert not mentions_task_paths(b"rien a voir", [task])


def test_request_sink_skips_a_key_left_by_an_interrupted_attempt(tmp_path):
    record = {"key": "pi|m|fichiers-01|1|1", "run_key": "pi|m|fichiers-01|1", "http_status": None}
    with FileLock(tmp_path / "c.lock") as lock, open_for_append(tmp_path / "r.jsonl", lock) as app:
        sink = RequestSink(app)
        sink.append(dict(record))
        sink.append(dict(record))  # rejoué après un arrêt brutal : pas d'exception
    assert len(read_jsonl(tmp_path / "r.jsonl")) == 1
    assert sink.unanswered["pi|m|fichiers-01|1"] == 2


def test_passage_dirname_is_short_and_safe():
    name = passage_dirname("pi|hf.co/org/Modèle-GGUF:UD-Q4_K_XL|fichiers-01|2")
    assert name.startswith("pi_hf.co_org_Mod_le-GGUF_UD-Q4_K_XL_fichiers-01_2-")
    assert len(name) <= 69
    assert passage_dirname("a|b|c|1") != passage_dirname("a|b|c|2")


def test_runs_root_inside_a_git_repository_is_refused(bench):
    write_config(bench["configs"])
    with pytest.raises(RunnerError, match="dépôt git"):
        run_campaign(
            CAMPAIGN,
            adapters={"pi": FakeAdapter()},
            tasks_root=bench["tasks_root"],
            private_root=bench["private_root"],
            runs_root=paths.REPO_ROOT / "runs",
            transport=httpx2.MockTransport(Upstream()),
        )


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"harnesses": ["pi", "inconnu"]}, "inconnu"),
        ({"models": []}, "liste non vide"),
        ({"models": ["a|b"]}, "sans « | »"),
        ({"passes": 4}, "entier de 1 à 3"),
        ({"model_cap_h": 0}, "positif"),
        ({"task_kind": "maison"}, "bureau, code"),
        ({"timout_s": 5}, "clé\\(s\\) inconnue\\(s\\) timout_s"),
    ],
)
def test_campaign_config_is_validated(bench, fields, message):
    write_config(bench["configs"], **fields)
    with pytest.raises(ConfigError, match=message):
        load_agent_campaign(CAMPAIGN)


def test_unknown_task_is_refused(bench):
    write_config(bench["configs"], tasks=["fichiers-99"])
    with pytest.raises(ConfigError, match="introuvable.*fichiers-99"):
        launch(bench, Upstream(), {"pi": FakeAdapter()})


def test_versioned_example_campaign_is_valid():
    cfg = load_agent_campaign("agents-bureau-20261222")
    assert cfg.task_kind == "bureau"
    assert set(cfg.harnesses) == set(schema.HARNESSES)
    assert cfg.models == (
        MODEL,
        MODEL_B,
        "lfm2.5:8b-a1b-q4_K_M",
        "hf.co/unsloth/NVIDIA-Nemotron-3.5-Bolt-E4B-GGUF:UD-Q4_K_XL",
    )
    assert (cfg.passes, cfg.model_cap_h, cfg.tasks) == (3, 24.0, None)


# --- status ---------------------------------------------------------------------------------


def test_status_reports_progress_per_model(bench, capsys):
    write_config(bench["configs"], models=[MODEL, MODEL_B], passes=2)
    stop_file = schema.agent_campaign_dir(CAMPAIGN) / "STOP"
    adapter = FakeAdapter({FICHIERS: "rename"}, extra_env={"FAKE_STOP_FILE": str(stop_file)})
    assert launch(bench, Upstream(), {"pi": adapter}) is False
    status = agent_status(CAMPAIGN)
    assert status["kind"] == "agents"
    assert status["state"] == "running"
    assert (status["runs_done"], status["runs_expected"], status["percent"]) == (1, 8, 12.5)
    assert status["verdicts"] == {"reussi": 1}
    assert [(m["id"], m["runs_done"], m["runs_expected"]) for m in status["models"]] == [
        (MODEL_B, 0, 4),  # ordre du manifeste (clés triées)
        (MODEL, 1, 4),
    ]
    assert status["runner"] == {"lock_held": False, "stop_requested": False}
    assert cli.main(["status", "--campaign", CAMPAIGN]) == 0
    text = capsys.readouterr().out
    assert f"Campagne d'agents {CAMPAIGN} : running, 1/8 passages (12.5 %)" in text
    assert f"  {MODEL} : 1/4 (25.0 %)" in text
    assert f"  {MODEL_B} : 0/4 (0.0 %), 0.00 h" in text
    assert cli.main(["status", "--campaign", CAMPAIGN, "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["schema"] == "qb.agent_status/1"


def test_status_before_the_first_launch(bench):
    write_config(bench["configs"])
    status = agent_status(CAMPAIGN)
    assert (status["state"], status["runs_done"], status["runs_expected"]) == (
        "not_started",
        0,
        None,
    )
    assert "0/? passages" in render_agent_text(status)


# --- agents-sync ----------------------------------------------------------------------------


def git(cwd: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=True, encoding="utf-8"
    )
    return done.stdout.strip()


@pytest.fixture
def results(tmp_path, monkeypatch):
    remote = tmp_path / "slm-quality-bench-resultats.git"
    git(tmp_path, "init", "--bare", "-b", "main", str(remote))
    clone = tmp_path / "resultats"
    git(tmp_path, "clone", str(remote), str(clone))
    git(clone, "config", "user.name", "Banc")
    git(clone, "config", "user.email", "banc@example.invalid")
    git(clone, "checkout", "-B", "main")
    (clone / "README.md").write_text("résultats\n", encoding="utf-8")
    git(clone, "add", "README.md")
    git(clone, "commit", "-m", "init")
    git(clone, "push", "origin", "main")
    monkeypatch.setenv(sync.RESULTS_REPO_ENV, str(clone))
    return {"remote": remote, "clone": clone}


def fill_campaign(campaign: str = CAMPAIGN) -> Path:
    folder = schema.agent_campaign_dir(campaign)
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text('{"schema": "x"}\n', encoding="utf-8")
    (folder / "runs.jsonl").write_bytes(b'{"key": "a"}\n{"key": "b"')  # fragment en cours
    (folder / "requests.jsonl").write_bytes(b'{"key": "a|1"}\n')
    (folder / "log-agents-run.log").write_text("journal\n", encoding="utf-8")
    (folder / "agents-run.lock").write_text("", encoding="utf-8")
    return folder


def test_sync_copies_results_commits_and_pushes(results):
    fill_campaign()
    outcome = sync.sync_campaign(CAMPAIGN)
    assert outcome.copied == ["manifest.json", "requests.jsonl", "runs.jsonl"]
    assert (outcome.committed, outcome.pushed, outcome.warning) == (True, True, None)
    files = git(results["remote"], "ls-tree", "-r", "--name-only", "main").splitlines()
    assert sorted(files) == [
        "README.md",
        f"agent-campaigns/{CAMPAIGN}/manifest.json",
        f"agent-campaigns/{CAMPAIGN}/requests.jsonl",
        f"agent-campaigns/{CAMPAIGN}/runs.jsonl",
    ]
    runs_file = git(results["remote"], "show", f"main:agent-campaigns/{CAMPAIGN}/runs.jsonl")
    assert runs_file == '{"key": "a"}'  # dernière ligne complète seulement
    assert git(results["remote"], "log", "-1", "--format=%s", "main").startswith(
        f"Synchro : {CAMPAIGN} ("
    )
    again = sync.sync_campaign(CAMPAIGN)
    assert (again.copied, again.committed, again.pushed) == ([], False, True)


def test_unreachable_remote_warns_without_failing(results, caplog):
    fill_campaign()
    git(
        results["clone"],
        "remote",
        "set-url",
        "origin",
        str(results["clone"].parent / "absent" / "slm-quality-bench-resultats.git"),
    )
    outcome = sync.sync_campaign(CAMPAIGN)
    assert (outcome.committed, outcome.pushed) == (True, False)
    assert outcome.warning.startswith("push en échec")
    assert "commit local gardé" in caplog.text
    assert cli.main(["agents-sync", "--campaign", CAMPAIGN]) == 0


def test_sync_refuses_another_branch_or_a_missing_repo(results, tmp_path):
    fill_campaign()
    git(results["clone"], "checkout", "-b", "autre")
    assert cli.main(["agents-sync", "--campaign", CAMPAIGN]) == 2
    assert cli.main(["agents-sync", "--campaign", CAMPAIGN, "--repo", str(tmp_path / "x")]) == 2
    assert cli.main(["agents-sync", "--campaign", "inconnue"]) == 2


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/Aliquanto3/slm-quality-bench.git",
        "git@github.com:Aliquanto3/slm-quality-bench",
        "https://github.com/Aliquanto3/slm-quality-bench-resultats-copie.git",
    ],
)
def test_sync_refuses_a_clone_that_pushes_elsewhere_than_the_results_repo(results, url):
    fill_campaign()
    git(
        results["clone"], "remote", "set-url", "--push", "origin", url
    )  # aucun réseau : refus avant
    assert cli.main(["agents-sync", "--campaign", CAMPAIGN]) == 2
    assert not (results["clone"] / "agent-campaigns").exists()
    assert git(results["remote"], "log", "-1", "--format=%s", "main") == "init"


def test_sync_refuses_a_second_push_url_towards_the_public_repo(results):
    fill_campaign()
    good = str(results["remote"])
    git(results["clone"], "remote", "set-url", "--add", "--push", "origin", good)
    # ``git push origin`` pousse vers chaque pushurl : la seconde ne doit pas passer.
    public = "https://github.com/Aliquanto3/slm-quality-bench.git"
    git(results["clone"], "remote", "set-url", "--add", "--push", "origin", public)
    assert cli.main(["agents-sync", "--campaign", CAMPAIGN]) == 2
    assert not (results["clone"] / "agent-campaigns").exists()
    git(
        results["clone"],
        "remote",
        "set-url",
        "--delete",
        "--push",
        "origin",
        r"slm-quality-bench\.git$",
    )
    assert sync.sync_campaign(CAMPAIGN).pushed is True


def test_remote_repo_name_reads_every_url_form():
    assert sync.remote_repo_name(
        "https://github.com/Aliquanto3/slm-quality-bench-resultats.git"
    ) == ("slm-quality-bench-resultats")
    assert sync.remote_repo_name("git@github.com:Aliquanto3/Slm-Quality-Bench-Resultats") == (
        "slm-quality-bench-resultats"
    )
    assert sync.remote_repo_name("C:\\depots\\slm-quality-bench-resultats.git\\") == (
        "slm-quality-bench-resultats"
    )
    assert sync.remote_repo_name("") == ""


def test_runner_end_sync_with_unreachable_remote_does_not_fail(bench, results):
    write_config(bench["configs"], tasks=["fichiers-01"], sync=True)
    git(
        results["clone"],
        "remote",
        "set-url",
        "origin",
        str(results["clone"].parent / "absent" / "slm-quality-bench-resultats.git"),
    )
    assert launch(bench, Upstream(), {"pi": FakeAdapter({FICHIERS: "rename"})}) is True
    synced = results["clone"] / "agent-campaigns" / CAMPAIGN / "runs.jsonl"
    assert synced.read_bytes() == schema.agent_runs_path(CAMPAIGN).read_bytes()


# --- Écran ----------------------------------------------------------------------------------


def test_runner_keeps_the_system_awake_but_lets_the_screen_sleep(bench, monkeypatch):
    """Retouche de 11.8 : ``keep_awake(display=False)``, pas d'``ES_DISPLAY_REQUIRED``."""
    from contextlib import contextmanager

    seen = []

    @contextmanager
    def recorder(display=True):
        seen.append(display)
        yield

    monkeypatch.setattr(agents_runner, "keep_awake", recorder)
    write_config(bench["configs"], harnesses=["temoin"])
    assert launch(bench, Upstream(), {"temoin": discover_adapters()["temoin"]}) is True
    assert seen == [False]


# --- Campagnes de code : environnement partagé (reports de 11.7 et 11.10) -----------------------


class PathProbe(FakeAdapter):
    """Faux harnais qui écrit le ``PATH`` reçu dans ``probe.txt`` (dossier de travail)."""

    def command(self, ctx: RunContext) -> list[str]:
        code = "import os, pathlib; pathlib.Path('probe.txt').write_text(os.environ['PATH'])"
        return [sys.executable, "-c", code]


def fake_code_python(folder: Path, *, missing: str = "", broken: bool = False) -> Path:
    """Faux interpréteur (script) : affiche la version puis les paquets absents, comme le
    contrôle de ``check_code_environment`` ; sans Ollama ni réseau."""
    folder.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        path = folder / "python.cmd"
        lines = ["@echo off"] + (["exit /b 3"] if broken else ["echo 3.14.8", f"echo.{missing}"])
        path.write_text("\r\n".join(lines) + "\r\n", encoding="ascii")
    else:
        path = folder / "python"
        body = "exit 3" if broken else f"echo 3.14.8\necho '{missing}'"
        path.write_text(f"#!/bin/sh\n{body}\n", encoding="ascii")
        path.chmod(0o755)
    return path


@pytest.fixture
def code_bench(bench, monkeypatch):
    task = TASKS_ROOT / "code" / "code-n1-01"
    target = bench["tasks_root"] / "code" / "code-n1-01"
    shutil.copytree(task, target, ignore=shutil.ignore_patterns("__pycache__"))
    write_config(bench["configs"], task_kind="code", tasks=["code-n1-01"])
    interpreter = fake_code_python(bench["tmp"] / "code-env" / "Scripts")
    monkeypatch.setenv(CODE_PYTHON_ENV, str(interpreter))
    bench["python"] = interpreter
    return bench


def test_code_campaign_puts_the_shared_scripts_first_in_path_and_in_the_manifest(code_bench):
    assert launch(code_bench, Upstream(), {"pi": PathProbe()}, keep_workdirs=True)
    probes = list((code_bench["runs_root"]).rglob("probe.txt"))
    assert len(probes) == 1
    first = probes[0].read_text(encoding="utf-8").split(os.pathsep)[0]
    assert first == str(code_bench["python"].parent)
    blocking = schema.load_manifest(schema.agent_manifest_path(CAMPAIGN))["blocking"]
    assert blocking["code_env"] == {
        "requirements_hash": requirements_hash(),
        "python": "3.14.8",
    }
    assert len(blocking["code_env"]["requirements_hash"]) == 64


def test_code_campaign_resume_refused_when_the_requirements_change(code_bench, monkeypatch):
    assert launch(code_bench, Upstream(), {"pi": FakeAdapter()})
    before = len(runs())
    other = code_bench["tmp"] / "autre.txt"
    other.write_text("pytest==1\n", encoding="utf-8")
    monkeypatch.setattr(code_verifier, "REQUIREMENTS", other)
    with pytest.raises(ManifestMismatchError, match="requirements_hash"):
        launch(code_bench, Upstream(), {"pi": FakeAdapter()})
    assert len(runs()) == before


def test_code_campaign_refused_without_a_working_shared_interpreter(code_bench, monkeypatch):
    broken = fake_code_python(code_bench["tmp"] / "casse", broken=True)
    incomplete = fake_code_python(code_bench["tmp"] / "incomplet", missing="numpy cvss")
    absent = code_bench["tmp"] / "rien" / "python.exe"
    for interpreter, message in (
        (absent, "introuvable"),
        (broken, "cassé"),
        (incomplete, "numpy, cvss"),
    ):
        monkeypatch.setenv(CODE_PYTHON_ENV, str(interpreter))
        with pytest.raises(RunnerError, match=message):
            launch(code_bench, Upstream(), {"pi": FakeAdapter()})
        assert not schema.agent_runs_path(CAMPAIGN).exists()
        assert not schema.agent_manifest_path(CAMPAIGN).exists()


def test_bureau_campaign_ignores_the_shared_environment(bench, monkeypatch):
    monkeypatch.setenv(CODE_PYTHON_ENV, str(bench["tmp"] / "inexistant" / "python.exe"))
    write_config(bench["configs"], tasks=["fichiers-01"])
    assert launch(bench, Upstream(), {"pi": PathProbe()}, keep_workdirs=True)
    manifest = schema.load_manifest(schema.agent_manifest_path(CAMPAIGN))
    assert "code_env" not in manifest["blocking"]
    probe = next(bench["runs_root"].rglob("probe.txt")).read_text(encoding="utf-8")
    assert not probe.startswith(str(bench["tmp"] / "inexistant"))


def test_prepend_to_path_finds_the_name_whatever_its_case(tmp_path):
    out = prepend_to_path({"Path": "a", "X": "1"}, tmp_path)
    assert out == {"Path": f"{tmp_path}{os.pathsep}a", "X": "1"}
    assert prepend_to_path({}, tmp_path) == {"PATH": str(tmp_path)}


def test_requirements_hash_ignores_line_endings(tmp_path):
    unix, windows = tmp_path / "u.txt", tmp_path / "w.txt"
    unix.write_bytes(b"a==1\nb==2\n")
    windows.write_bytes(b"a==1\r\nb==2\r\n")
    assert requirements_hash(unix) == requirements_hash(windows)
    unix.write_bytes(b"a==1\nb==3\n")
    assert requirements_hash(unix) != requirements_hash(windows)
    assert len(requirements_hash()) == 64


# --- Hôtes de démarrage connus (décision d'Anaël du 2026-12-21, option A) --------------------


class StartupAdapter(FakeAdapter):
    """Harnais qui déclare un hôte de démarrage connu (comme Goose et models.dev)."""

    startup_hosts = frozenset({"models.dev:443"})


def connections(*targets: tuple[str, int]):
    def snapshot(pid: int) -> list[tuple[str, int]]:
        return list(targets)

    return snapshot


def test_known_startup_host_alone_is_recorded_without_invalidating(bench):
    write_config(bench["configs"], tasks=["fichiers-01"])
    snapshot = connections(("models.dev", 443))
    assert launch(
        bench, Upstream(), {"pi": StartupAdapter({FICHIERS: "rename"})}, egress_snapshot=snapshot
    )
    (record,) = runs()
    assert record["verdict"] == "reussi" and record["invalid_reason"] is None
    assert record["egress"] == [] and record["bench_error"] is None
    assert record["egress_startup"] == ["models.dev:443"]


def test_other_host_with_known_startup_host_stays_egress(bench):
    write_config(bench["configs"], tasks=["fichiers-01"])
    snapshot = connections(("models.dev", 443), ("pypi.org", 443))
    assert launch(
        bench, Upstream(), {"pi": StartupAdapter({FICHIERS: "rename"})}, egress_snapshot=snapshot
    )
    (record,) = runs()
    assert (record["verdict"], record["invalid_reason"]) == ("invalide", "egress")
    assert record["egress"] == ["pypi.org:443"]
    assert record["egress_startup"] == ["models.dev:443"]


def test_startup_host_without_declaration_is_egress_and_field_absent(bench):
    write_config(bench["configs"], tasks=["fichiers-01"])
    snapshot = connections(("models.dev", 443))
    assert launch(
        bench, Upstream(), {"pi": FakeAdapter({FICHIERS: "rename"})}, egress_snapshot=snapshot
    )
    (record,) = runs()
    assert (record["verdict"], record["invalid_reason"]) == ("invalide", "egress")
    assert record["egress"] == ["models.dev:443"]
    assert "egress_startup" not in record


def test_failed_probe_with_only_a_known_host_stays_a_bench_error(bench):
    write_config(bench["configs"], tasks=["fichiers-01"])
    calls: list[int] = []

    def flaky(pid: int) -> list[tuple[str, int]]:
        calls.append(pid)
        if len(calls) == 1:
            raise RuntimeError("PowerShell absent")
        return [("models.dev", 443)]

    assert launch(
        bench, Upstream(), {"pi": StartupAdapter({FICHIERS: "rename"})}, egress_snapshot=flaky
    )
    (record,) = runs()
    # Un hôte connu ne prouve pas que la fenêtre ratée était vide (revue passe 1).
    assert (record["verdict"], record["invalid_reason"]) == ("invalide", "bench_error")
    assert record["bench_error"] == "relevé du trafic sortant en échec"
    assert record["egress"] == [] and record["egress_startup"] == ["models.dev:443"]


def test_failed_probe_with_an_unknown_host_is_egress_not_bench_error(bench):
    write_config(bench["configs"], tasks=["fichiers-01"])
    calls: list[int] = []

    def flaky(pid: int) -> list[tuple[str, int]]:
        calls.append(pid)
        if len(calls) == 1:
            raise RuntimeError("PowerShell absent")
        return [("models.dev", 443), ("pypi.org", 443)]

    assert launch(
        bench, Upstream(), {"pi": StartupAdapter({FICHIERS: "rename"})}, egress_snapshot=flaky
    )
    (record,) = runs()
    assert (record["verdict"], record["invalid_reason"]) == ("invalide", "egress")
    assert record["egress"] == ["pypi.org:443"]


def proxied(urls: str, *, harness_id: str = "pi", startup: bool = True) -> FakeAdapter:
    cls = StartupAdapter if startup else FakeAdapter
    return cls(
        {FICHIERS: "rename+proxy"}, harness_id=harness_id, extra_env={"FAKE_PROXY_URLS": urls}
    )


def test_known_startup_host_through_the_trap_proxy_is_not_egress(bench):
    # Chemin réel de Goose : CONNECT models.dev:443 au proxy piège ; la casse de l'hôte est
    # ramenée en minuscules par le proxy (DNS insensible à la casse).
    write_config(bench["configs"], tasks=["fichiers-01"])
    adapter = proxied("https://models.dev/api.json,https://MODELS.DEV/api.json")
    assert launch(bench, Upstream(), {"pi": adapter})
    (record,) = runs()
    assert record["verdict"] == "reussi" and record["invalid_reason"] is None
    assert record["egress"] == [] and record["egress_startup"] == ["models.dev:443"]


@pytest.mark.parametrize(
    ("url", "target"),
    [("http://models.dev/api.json", "models.dev:80"), ("https://models.dev./", "models.dev.:443")],
)
def test_near_miss_of_a_known_startup_host_stays_egress(bench, url, target):
    # Comparaison exacte sur ``hôte:port`` : autre port ou point final, invalidant.
    write_config(bench["configs"], tasks=["fichiers-01"])
    assert launch(bench, Upstream(), {"pi": proxied(url)})
    (record,) = runs()
    assert (record["verdict"], record["invalid_reason"]) == ("invalide", "egress")
    assert record["egress"] == [target]
    assert "egress_startup" not in record


def test_known_startup_host_of_one_harness_invalidates_another(bench):
    write_config(bench["configs"], tasks=["fichiers-01"], harnesses=["goose", "pi"])
    url = "https://models.dev/api.json"
    adapters = {
        "goose": proxied(url, harness_id="goose"),
        "pi": proxied(url, startup=False),
    }
    assert launch(bench, Upstream(), adapters)
    by_harness = {r["harness"]: r for r in runs()}
    assert by_harness["goose"]["verdict"] == "reussi"
    assert by_harness["goose"]["egress_startup"] == ["models.dev:443"]
    assert (by_harness["pi"]["verdict"], by_harness["pi"]["invalid_reason"]) == (
        "invalide",
        "egress",
    )
    assert by_harness["pi"]["egress"] == ["models.dev:443"]
    assert "egress_startup" not in by_harness["pi"]
    manifest = schema.load_manifest(schema.agent_manifest_path(CAMPAIGN))
    assert manifest["blocking"]["startup_hosts"] == {"goose": ["models.dev:443"]}


def test_failed_probe_without_any_target_stays_a_bench_error(bench):
    write_config(bench["configs"], tasks=["fichiers-01"])

    def broken(pid: int) -> list[tuple[str, int]]:
        raise RuntimeError("PowerShell absent")

    assert launch(
        bench, Upstream(), {"pi": StartupAdapter({FICHIERS: "rename"})}, egress_snapshot=broken
    )
    (record,) = runs()
    assert (record["verdict"], record["invalid_reason"]) == ("invalide", "bench_error")


def test_startup_hosts_are_blocking_and_resume_refused_when_they_change(bench):
    write_config(bench["configs"], tasks=["fichiers-01"])
    assert launch(bench, Upstream(), {"pi": StartupAdapter({FICHIERS: "rename"})})
    manifest = schema.load_manifest(schema.agent_manifest_path(CAMPAIGN))
    assert manifest["blocking"]["startup_hosts"] == {"pi": ["models.dev:443"]}
    other = StartupAdapter({FICHIERS: "rename"})
    other.startup_hosts = frozenset({"models.dev:443", "cdn.example:443"})
    with pytest.raises(ManifestMismatchError):
        launch(bench, Upstream(), {"pi": other})
    with pytest.raises(ManifestMismatchError):
        launch(bench, Upstream(), {"pi": FakeAdapter({FICHIERS: "rename"})})


def test_no_startup_hosts_field_when_no_harness_declares_one(bench):
    write_config(bench["configs"], tasks=["fichiers-01"])
    assert launch(bench, Upstream(), {"pi": FakeAdapter({FICHIERS: "rename"})})
    manifest = schema.load_manifest(schema.agent_manifest_path(CAMPAIGN))
    assert "startup_hosts" not in manifest["blocking"]
