"""Adaptateurs de harnais, lot A (11.5) : témoin, Pi, mini-swe-agent, CodeAF ``exec``, Copilot.

Aucun harnais réel lancé, aucun Ollama ni réseau extérieur : commandes, environnements et
fichiers de configuration construits pour un dossier et un relais factices ; le témoin, lui,
joue de bout en bout contre le vrai relais du banc, adossé à un faux Ollama."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import httpx2
import pytest

from slm_quality_bench.agents.adapters import HarnessAdapter, RunContext, discover_adapters
from slm_quality_bench.agents.adapters._common import (
    clean_environment,
    harness_environment,
    is_secret_name,
)
from slm_quality_bench.agents.relay import Relay
from slm_quality_bench.agents.tasks import load_task
from slm_quality_bench.agents.temoin_harness import run_tool
from slm_quality_bench.common.jsonl import open_for_append
from slm_quality_bench.common.locks import FileLock

SAMPLE = Path(__file__).resolve().parent / "samples" / "agent_tasks" / "bureau" / "fichiers"
SAMPLE = SAMPLE / "fichiers-01"
IDS = ("temoin", "pi", "mini_swe_agent", "codeaf", "copilot")
VERSIONS = {
    "temoin": "1",
    "pi": "0.73.1",
    "mini_swe_agent": "3.1.0",
    "codeaf": "0.9.0",
    "copilot": "1.0.129",
}
PARENT = {
    "ANTHROPIC_API_KEY": "sk-ant-parent",
    "OPENAI_API_KEY": "sk-openai-parent",
    "GITHUB_TOKEN": "ghp_parent",
    "GH_TOKEN": "gh-parent",
    "MY_SERVICE_TOKEN": "tok-parent",
    "PATH": "/usr/bin",
    "TOKENIZERS_PARALLELISM": "false",
}
SECRET_VALUES = {"sk-ant-parent", "sk-openai-parent", "ghp_parent", "gh-parent", "tok-parent"}


@pytest.fixture
def registry() -> dict[str, HarnessAdapter]:
    return discover_adapters()


@pytest.fixture
def ctx(tmp_path: Path) -> RunContext:
    return RunContext(
        workdir=tmp_path / "ws",
        config_dir=tmp_path / "cfg",
        relay_url="http://127.0.0.1:43210",
        proxy_url="http://127.0.0.1:43211",
        model="qwen3.5:4b",
        instruction="Crée le fichier « é ».\nPuis arrête-toi.",
        num_ctx=16384,
        timeout_s=600,
    )


def test_registry_lists_the_five_adapters_with_pinned_versions(registry):
    for harness_id in IDS:
        assert registry[harness_id].id == harness_id
        assert registry[harness_id].expected_version == VERSIONS[harness_id]


@pytest.mark.parametrize("harness_id", IDS)
def test_command_carries_instruction_model_and_relay(registry, ctx, harness_id):
    adapter = registry[harness_id]
    command = adapter.command(ctx)
    assert all(isinstance(part, str) for part in command)
    assert command.count(ctx.instruction) == 1  # consigne passée telle quelle, en un argument
    assert ctx.model in [*command, *adapter.environment(ctx).values()]  # nom annoncé au harnais
    text = " ".join(
        [*command, *adapter.environment(ctx).values(), *adapter.config_files(ctx).values()]
    )
    assert "127.0.0.1:43210" in text  # seul le relais est nommé
    assert "11434" not in text  # jamais Ollama directement
    assert not any(part in ("python", "python.exe") for part in command)


@pytest.mark.parametrize("harness_id", IDS)
def test_environment_has_no_inherited_key_or_token(registry, ctx, harness_id):
    adapter = registry[harness_id]
    env = harness_environment(adapter, ctx, PARENT)
    for name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GITHUB_TOKEN", "GH_TOKEN"):
        # CodeAF seul pose une valeur factice (« ollama ») pour OPENAI_API_KEY, jamais celle du parent.
        assert env.get(name) in (None, "ollama")
    assert "MY_SERVICE_TOKEN" not in env
    assert not SECRET_VALUES & set(env.values())
    assert env["PATH"] == "/usr/bin"
    assert env["TOKENIZERS_PARALLELISM"] == "false"  # pas de faux positif sur « TOKEN »
    assert str(ctx.workdir) not in {value for value in env.values() if value == str(ctx.config_dir)}


def test_clean_environment_rules():
    assert clean_environment(
        {"a_api_key": "1", "B_SECRET": "2", "DB_PASSWORD": "3", "HOME": "h"}
    ) == {"HOME": "h"}
    assert is_secret_name("copilot_github_token")
    assert not is_secret_name("PATH")
    assert not is_secret_name("TOKENIZERS_PARALLELISM")


@pytest.mark.parametrize("harness_id", IDS)
def test_adapter_builds_nothing_on_disk_and_config_stays_outside_workdir(registry, ctx, harness_id):
    adapter = registry[harness_id]
    files = adapter.config_files(ctx)
    adapter.command(ctx)
    adapter.environment(ctx)
    assert not ctx.workdir.exists() and not ctx.config_dir.exists()
    for relative in files:
        assert not Path(relative).is_absolute() and ".." not in Path(relative).parts
    for value in adapter.environment(ctx).values():
        assert str(ctx.workdir) not in value  # le dossier de travail ne sert pas de profil


def test_version_parsing(registry):
    assert registry["pi"].parse_version("0.73.1\n") == "0.73.1"
    assert (
        registry["codeaf"].parse_version("codeaf v0.9.0 built 2026-12-12 04:29 · go1.26.5")
        == "0.9.0"
    )
    assert (
        registry["copilot"].parse_version("GitHub Copilot CLI 1.0.129.\nRun 'copilot update'")
        == "1.0.129"
    )
    assert registry["mini_swe_agent"].parse_version("3.1.0\n") == "3.1.0"
    assert registry["temoin"].parse_version("temoin 1\n") == "1"
    with pytest.raises(ValueError, match="version illisible"):
        registry["pi"].parse_version("erreur")


def test_version_commands_never_use_a_bare_python(registry):
    assert registry["temoin"].version_command()[0] == sys.executable
    assert registry["pi"].version_command()[-1] == "--version"
    assert registry["codeaf"].version_command()[-1] == "--version"
    assert registry["copilot"].version_command()[-1] == "--version"
    assert registry["mini_swe_agent"].version_command()[0].endswith(("python.exe", "/python"))


def test_pi_files_and_command(registry, ctx):
    adapter = registry["pi"]
    models = json.loads(adapter.config_files(ctx)["models.json"])
    assert models == {
        "providers": {
            "ollama": {
                "baseUrl": "http://127.0.0.1:43210/v1",
                "api": "openai-completions",
                "apiKey": "ollama",
                "models": [{"id": "qwen3.5:4b"}],
            }
        }
    }
    command = adapter.command(ctx)
    assert command[0] == "node" and command[1].endswith("cli.js")
    assert command[2:9] == [
        "-p",
        "--provider",
        "ollama",
        "--model",
        "qwen3.5:4b",
        "--no-session",
        "--offline",
    ]
    assert command[-1] == ctx.instruction
    assert adapter.environment(ctx) == {
        "PI_CODING_AGENT_DIR": str(ctx.config_dir),
        "PI_OFFLINE": "1",
        "PI_TELEMETRY": "0",
    }


def test_mini_swe_agent_uses_its_launcher_and_own_venv(registry, ctx):
    adapter = registry["mini_swe_agent"]
    command = adapter.command(ctx)
    launcher = Path(command[1])
    assert launcher.name == "mini_lance.py" and launcher.is_file()
    assert command[2:] == [
        "http://127.0.0.1:43210/v1",
        "qwen3.5:4b",
        ctx.instruction,
        "16384",
        "15",
    ]
    env = adapter.environment(ctx)
    assert env["MSWEA_CONFIG_DIR"] == str(ctx.config_dir)
    assert env["MSWEA_COST_TRACKING"] == "ignore_errors"
    assert env["LITELLM_LOCAL_MODEL_COST_MAP"] == "True"


def test_codeaf_exec_mode(registry, ctx):
    adapter = registry["codeaf"]
    command = adapter.command(ctx)
    assert command[1:3] == ["exec", ctx.instruction]
    assert command[command.index("--dir") + 1] == str(ctx.workdir)
    assert command[command.index("--model") + 1] == "qwen3.5:4b"
    assert command[command.index("--completion-reserve") + 1] == "2048"
    assert command[command.index("--max-turns") + 1] == "15"
    assert command[-1] == "--json"
    assert "do" not in command[1:2]
    env = adapter.environment(ctx)
    assert env["CODEAF_HOME"] == str(ctx.config_dir)
    assert env["CODEAF_BASE_URL"] == "http://127.0.0.1:43210/v1"
    assert env["CODEAF_TELEMETRY"] == "off" and env["DO_NOT_TRACK"] == "1"
    assert env["CODEAF_NO_UPDATE_CHECK"] == "1"


def test_copilot_is_offline_with_four_tools_and_budget(registry, ctx):
    adapter = registry["copilot"]
    env = harness_environment(adapter, ctx, PARENT)
    assert env["COPILOT_OFFLINE"] == "true"
    assert env["COPILOT_PROVIDER_MAX_PROMPT_TOKENS"] == "16384"
    assert env["COPILOT_PROVIDER_MAX_OUTPUT_TOKENS"] == "2048"
    assert env["COPILOT_PROVIDER_TYPE"] == "openai"
    assert env["COPILOT_PROVIDER_BASE_URL"] == "http://127.0.0.1:43210/v1"
    assert env["COPILOT_MODEL"] == "qwen3.5:4b"
    assert env["COPILOT_HOME"] == str(ctx.config_dir)
    assert env["COPILOT_TELEMETRY_DISABLED"] == "true" and env["COPILOT_AUTO_UPDATE"] == "false"
    assert not {"GITHUB_TOKEN", "GH_TOKEN", "COPILOT_GITHUB_TOKEN"} & set(env)
    assert "OLLAMA_HOST" not in env  # la détection d'Ollama exige GitHub : exclue
    command = adapter.command(ctx)
    assert command[0] == "node" and command[1].endswith("npm-loader.js")
    assert command[command.index("--available-tools") + 1 :] == [
        "powershell",
        "view",
        "create",
        "edit",
    ]
    assert command[command.index("-p") + 1] == ctx.instruction
    for flag in (
        "--no-ask-user",
        "--no-auto-update",
        "--disable-builtin-mcps",
        "--no-custom-instructions",
    ):
        assert flag in command
    assert command[command.index("--log-dir") + 1] == str(ctx.config_dir / "logs")


def test_copilot_budget_follows_num_ctx(registry, ctx):
    small = RunContext(**{**ctx.__dict__, "num_ctx": 8192})
    assert registry["copilot"].environment(small)["COPILOT_PROVIDER_MAX_PROMPT_TOKENS"] == "8192"


# -- Témoin : ses outils, puis le passage de bout en bout contre le relais ----------------------


def test_temoin_tools(tmp_path):
    target = tmp_path / "a.txt"
    assert run_tool("write_file", {"path": str(target), "content": "é\n"}) == "écrit"
    assert target.read_bytes() == "é\n".encode()  # pas de CRLF imposé sous Windows
    assert run_tool("read_file", {"path": str(target)}) == "é\n"
    assert run_tool("read_file", {"path": str(tmp_path / "absent")}).startswith("erreur : ")
    assert run_tool("inconnu", {}) == "outil inconnu : inconnu"
    assert "bonjour" in run_tool("run_command", {"command": "echo bonjour"})


class ScriptedOllama:
    """Faux Ollama (``/api/chat`` non découpé) : un appel d'outil, puis la réponse finale."""

    def __init__(self, liste: Path) -> None:
        self.liste = liste
        self.bodies: list[dict[str, Any]] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        self.bodies.append(body)
        if len(self.bodies) == 1:
            message = {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "function": {
                            "name": "write_file",
                            "arguments": {
                                "path": str(self.liste),
                                "content": "alpha.txt\nbeta.txt\n",
                            },
                        }
                    }
                ],
            }
        else:
            message = {"role": "assistant", "content": "C'est fait."}
        done = {"message": message, "done": True, "prompt_eval_count": 40, "eval_count": 9}
        return httpx2.Response(200, json=done)


def test_temoin_plays_a_task_end_to_end_through_the_relay(registry, tmp_path):
    adapter = registry["temoin"]
    workdir = tmp_path / "ws"
    shutil.copytree(SAMPLE / "fixture", workdir)
    upstream = ScriptedOllama(workdir / "liste.txt")
    with (
        FileLock(tmp_path / "c.lock") as lock,
        open_for_append(tmp_path / "req.jsonl", lock) as sink,
    ):
        relay = Relay(
            model="qwen3.5:4b",
            upstream="http://127.0.0.1:11434",
            requests=sink,
            transport=httpx2.MockTransport(upstream),
        )
        with relay, relay.run("temoin|qwen3.5:4b|fichiers-01|1") as passage:
            task = load_task(SAMPLE)
            ctx = RunContext(
                workdir=workdir,
                config_dir=tmp_path / "cfg",
                relay_url=relay.url,
                proxy_url="http://127.0.0.1:1",
                model="alias-du-harnais",
                instruction=task.instruction,
                num_ctx=16384,
                timeout_s=120,
            )
            done = subprocess.run(
                adapter.command(ctx),
                cwd=workdir,
                env=harness_environment(adapter, ctx),
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=120,
                check=False,
            )
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "C'est fait."
    assert task.verify(workdir).verdict == "reussi"
    assert passage.result.requests == 2
    assert [b["model"] for b in upstream.bodies] == ["qwen3.5:4b", "qwen3.5:4b"]  # réécrit
    assert upstream.bodies[0]["options"]["num_ctx"] == 16384
    assert upstream.bodies[0]["think"] is False
    assert [t["function"]["name"] for t in upstream.bodies[0]["tools"]] == [
        "read_file",
        "write_file",
        "run_command",
    ]
    assert upstream.bodies[0]["messages"][1] == {"role": "user", "content": task.instruction}
    assert upstream.bodies[1]["messages"][-1] == {
        "role": "tool",
        "tool_name": "write_file",
        "content": "écrit",
    }
