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
    HARNESS_ROOT_ENV,
    harness_environment,
    is_system_name,
    system_environment,
)
from slm_quality_bench.agents.egress import EgressGuard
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
    "AWS_SECRET_ACCESS_KEY": "aws-parent",
    "AZURE_OPENAI_KEY": "azure-parent",
    "CODEAF_SYNC_URL": "https://sync.example",
    "OPENAI_BASE_URL": "https://api.example/v1",
    "NODE_OPTIONS": "--require=C:/hook.js",
    "MSWEA_GLOBAL_CONFIG_DIR": "C:/Users/u/AppData/Roaming/mini-swe-agent",
    "APPDATA": "C:/Users/u/AppData/Roaming",
    "USERPROFILE": "C:/Users/u",
    "HOME": "C:/Users/u",
    "TEMP": "C:/Users/u/AppData/Local/Temp",
    "PATH": "/usr/bin",
    "SystemRoot": "C:/Windows",
    "LC_ALL": "fr_FR.UTF-8",
    "TOKENIZERS_PARALLELISM": "false",
}
SECRET_VALUES = {
    "sk-ant-parent",
    "sk-openai-parent",
    "ghp_parent",
    "gh-parent",
    "tok-parent",
    "aws-parent",
    "azure-parent",
}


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
    assert set(IDS) <= set(registry)  # un registre vide ou incomplet échoue ici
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
def test_environment_keeps_only_the_whitelist_and_redirects_the_profile(registry, ctx, harness_id):
    adapter = registry[harness_id]
    env = harness_environment(adapter, ctx, PARENT)
    for name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GITHUB_TOKEN", "GH_TOKEN"):
        # CodeAF seul pose une valeur factice (« ollama ») pour OPENAI_API_KEY, jamais celle du parent.
        assert env.get(name) in (None, "ollama")
    for name in (
        "MY_SERVICE_TOKEN",
        "AWS_SECRET_ACCESS_KEY",
        "AZURE_OPENAI_KEY",
        "CODEAF_SYNC_URL",
        "OPENAI_BASE_URL",
        "NODE_OPTIONS",
        "TOKENIZERS_PARALLELISM",
    ):
        assert name not in env
    assert not SECRET_VALUES & set(env.values())
    assert not any(value.startswith("C:/Users/u") for value in env.values())
    assert env["PATH"] == "/usr/bin"
    assert env["SystemRoot"] == "C:/Windows"
    assert env["LC_ALL"] == "fr_FR.UTF-8"
    home = ctx.config_dir / "home"
    assert env["USERPROFILE"] == env["HOME"] == str(home)
    assert env["APPDATA"] == str(home / "AppData" / "Roaming")
    assert env["LOCALAPPDATA"] == str(home / "AppData" / "Local")
    assert env["XDG_CONFIG_HOME"] == str(home / ".config")
    assert env["TEMP"] == env["TMP"] == str(ctx.config_dir / "tmp")
    for name in ("USERPROFILE", "APPDATA", "LOCALAPPDATA", "XDG_CACHE_HOME", "TEMP"):
        assert Path(env[name]).is_dir()
    assert not ctx.workdir.exists()


def test_proxy_variables_are_added_last_and_keep_node_env_proxy(registry, ctx):
    base = harness_environment(registry["pi"], ctx, PARENT)
    guard = EgressGuard(snapshot=lambda pids: [])
    try:
        env = guard.env(base)
    finally:
        guard.stop()
    assert env["NODE_USE_ENV_PROXY"] == "1"
    assert env["HTTPS_PROXY"] == guard._trap.url
    assert "NODE_OPTIONS" not in env
    assert env["APPDATA"] == base["APPDATA"]


def test_whitelist_rules():
    assert system_environment(
        {"Path": "p", "PATHEXT": ".EXE", "COMSPEC": "cmd", "LANG": "fr", "LC_CTYPE": "x", "X": "y"}
    ) == {"Path": "p", "PATHEXT": ".EXE", "COMSPEC": "cmd", "LANG": "fr", "LC_CTYPE": "x"}
    assert is_system_name("ProgramFiles(x86)")
    assert not is_system_name("PSModulePath")
    assert not is_system_name("NODE_OPTIONS")


def test_harness_root_follows_its_variable(registry, ctx, monkeypatch, tmp_path):
    monkeypatch.delenv(HARNESS_ROOT_ENV, raising=False)
    assert registry["codeaf"].command(ctx)[0] == str(
        Path(r"C:\tools\harnais") / "bin" / "codeaf.exe"
    )
    monkeypatch.setenv(HARNESS_ROOT_ENV, str(tmp_path / "h"))
    assert registry["codeaf"].command(ctx)[0] == str(tmp_path / "h" / "bin" / "codeaf.exe")
    cli = tmp_path / "h" / "npm" / "node_modules" / "@mariozechner" / "pi-coding-agent"
    assert registry["pi"].command(ctx)[1] == str(cli / "dist" / "cli.js")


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
    # Son dossier global (et le ``.env`` qu'il y charge) reste sous config_dir, jamais le profil.
    assert env["MSWEA_GLOBAL_CONFIG_DIR"] == str(ctx.config_dir / "mini-swe-agent")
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


def test_temoin_decodes_string_arguments_like_the_trial(tmp_path):
    target = tmp_path / "b.txt"
    encoded = json.dumps({"path": str(target), "content": "x"})
    assert run_tool("write_file", encoded) == "écrit"
    assert target.read_text(encoding="utf-8") == "x"
    assert run_tool("read_file", "{pas du json").startswith("erreur : ")


MINI_STUB = {
    "__init__.py": "from pathlib import Path\npackage_dir = Path(__file__).resolve().parent\n",
    "config/__init__.py": (
        "def get_config_from_spec(spec):\n"
        "    assert str(spec).endswith('default.yaml'), spec\n"
        "    return {'agent': {'system_template': 's', 'step_limit': 250},\n"
        "            'model': {'model_kwargs': {'drop_params': True}},\n"
        "            'environment': {'timeout': 60}}\n"
    ),
    "agents/__init__.py": "",
    "agents/default.py": (
        "import json\n"
        "class DefaultAgent:\n"
        "    def __init__(self, model, env, **kwargs):\n"
        "        self.seen = {'model': model.kwargs, 'env': env.kwargs, 'agent': kwargs}\n"
        "    def run(self, task):\n"
        "        return json.dumps({**self.seen, 'task': task}, ensure_ascii=False)\n"
    ),
    "environments/__init__.py": "",
    "environments/local.py": (
        "class LocalEnvironment:\n    def __init__(self, **kwargs):\n        self.kwargs = kwargs\n"
    ),
    "models/__init__.py": "",
    "models/litellm_textbased_model.py": (
        "class LitellmTextbasedModel:\n"
        "    def __init__(self, **kwargs):\n        self.kwargs = kwargs\n"
    ),
}


def test_mini_lance_builds_the_agent_from_its_arguments(registry, ctx, tmp_path):
    """``mini_lance.py`` exécuté pour de vrai, devant une doublure de ``minisweagent`` (paquet
    externe, installé dans son seul venv d'outil)."""
    stub = tmp_path / "stub"
    for relative, text in MINI_STUB.items():
        path = stub / "minisweagent" / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    workdir = tmp_path / "ws"
    workdir.mkdir()
    command = [sys.executable, *registry["mini_swe_agent"].command(ctx)[1:]]
    env = {**harness_environment(registry["mini_swe_agent"], ctx), "PYTHONPATH": str(stub)}
    done = subprocess.run(
        command,
        cwd=workdir,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    seen = json.loads(done.stdout)
    assert seen["task"] == ctx.instruction
    assert seen["agent"] == {"system_template": "s", "step_limit": 15, "cost_limit": 0.0}
    assert seen["model"] == {
        "model_name": "openai/qwen3.5:4b",
        "model_kwargs": {
            "drop_params": True,
            "api_base": "http://127.0.0.1:43210/v1",
            "api_key": "ollama",
        },
        "cost_tracking": "ignore_errors",
        "context_window": 16384,
    }
    assert seen["env"] == {"timeout": 60, "cwd": str(workdir)}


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
