"""Adaptateurs du lot 2 (11.6) : goose, codex, opencode, vibe, claude_code. Rien n'est lancé."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

import pytest

from slm_quality_bench.agents.adapters import RunContext, discover_adapters

IDS = ("goose", "codex", "opencode", "vibe", "claude_code")
VERSIONS = {
    "goose": "1.64.0",
    "codex": "0.179.0",
    "opencode": "1.19.6",
    "vibe": "3.2.3",
    "claude_code": "2.1.353",
}
SECRETS = {
    "ANTHROPIC_API_KEY": "vraie-cle-anthropic",
    "OPENAI_API_KEY": "vraie-cle-openai",
    "MISTRAL_API_KEY": "vraie-cle-mistral",
    "GITHUB_TOKEN": "vrai-jeton",
}
INSTRUCTION = 'Crée bonjour.txt avec "Bonjour" et rien d\'autre.'


@pytest.fixture
def ctx(tmp_path: Path) -> RunContext:
    return RunContext(
        workdir=tmp_path / "ws",
        config_dir=tmp_path / "cfg",
        relay_url="http://127.0.0.1:45123",
        proxy_url="http://127.0.0.1:45124",
        model="qwen3.5:4b",
        instruction=INSTRUCTION,
        num_ctx=16384,
        timeout_s=600,
    )


def adapter(name: str):
    return discover_adapters()[name]


def test_registry_has_the_five_adapters():
    found = discover_adapters()
    for name in IDS:
        assert found[name].id == name
        assert found[name].expected_version == VERSIONS[name]


@pytest.mark.parametrize(
    ("name", "output"),
    [
        ("goose", " 1.64.0\n"),
        ("codex", "codex-cli 0.179.0\n"),
        ("opencode", "1.19.6\n"),
        ("vibe", "vibe 3.2.3\n"),
        ("claude_code", "2.1.353 (Claude Code)\n"),
    ],
)
def test_version_reading(name: str, output: str):
    a = adapter(name)
    assert a.parse_version(output) == VERSIONS[name]
    assert a.parse_version("rien") == ""
    assert a.version_command()[1:] == ["--version"]


@pytest.mark.parametrize("name", IDS)
def test_command_carries_instruction_and_workdir(name: str, ctx: RunContext):
    argv = adapter(name).command(ctx)
    assert all(isinstance(a, str) for a in argv)
    assert argv.count(INSTRUCTION) == 1
    if name in ("codex", "vibe"):
        assert str(ctx.workdir) in argv


@pytest.mark.parametrize("name", IDS)
def test_environment_has_no_inherited_secret(name: str, ctx: RunContext, monkeypatch):
    for key, value in SECRETS.items():
        monkeypatch.setenv(key, value)
    env = adapter(name).environment(ctx)
    assert not set(env.values()) & set(SECRETS.values())
    for key in ("OPENAI_API_KEY", "MISTRAL_API_KEY", "GITHUB_TOKEN"):
        assert key not in env
    if name == "claude_code":  # clé factice seulement
        assert env["ANTHROPIC_API_KEY"] == "ollama"
    else:
        assert "ANTHROPIC_API_KEY" not in env


@pytest.mark.parametrize("name", IDS)
def test_nothing_points_at_the_user_profile(name: str, ctx: RunContext):
    a = adapter(name)
    files = a.config_files(ctx)
    for rel in files:
        target = (ctx.config_dir / rel).resolve()
        assert not Path(rel).is_absolute()
        assert target.is_relative_to(ctx.config_dir.resolve())
    profile = str(Path.home())
    for value in a.environment(ctx).values():
        assert profile not in value or value.startswith(str(ctx.config_dir))
    for text in files.values():
        assert profile not in text


def test_goose(ctx: RunContext):
    a = adapter("goose")
    assert a.command(ctx)[1:] == [
        "run",
        "-t",
        INSTRUCTION,
        "--no-session",
        "--with-builtin",
        "developer",
    ]
    env = a.environment(ctx)
    assert env["GOOSE_DISABLE_SESSION_NAMING"] == "true"
    assert env["GOOSE_PATH_ROOT"] == str(ctx.config_dir)
    assert env["OLLAMA_HOST"] == ctx.relay_url
    assert env["GOOSE_MODEL"] == "qwen3.5:4b"
    assert env["GOOSE_CONTEXT_LIMIT"] == "16384"
    assert env["GOOSE_MODE"] == "auto"
    assert a.config_files(ctx) == {}


def test_codex(ctx: RunContext):
    a = adapter("codex")
    argv = a.command(ctx)
    assert "--dangerously-bypass-approvals-and-sandbox" in argv
    assert argv[argv.index("-C") + 1] == str(ctx.workdir)
    assert argv[argv.index("-m") + 1] == "qwen3.5:4b"
    env = a.environment(ctx)
    assert env["CODEX_HOME"] == str(ctx.config_dir)
    assert env["CODEX_OSS_BASE_URL"] == "http://127.0.0.1:45123/v1"
    assert env["CODEX_OSS_PORT"] == "45123"
    config = tomllib.loads(a.config_files(ctx)["config.toml"])
    assert config["model"] == "qwen3.5:4b"
    assert config["analytics"] == {"enabled": False}
    assert config["feedback"] == {"enabled": False}
    assert config["check_for_update_on_startup"] is False


def test_codex_adds_latest_to_a_bare_model(ctx: RunContext):
    bare = RunContext(**{**ctx.__dict__, "model": "harnais-qwen"})
    assert adapter("codex").command(bare)[adapter("codex").command(bare).index("-m") + 1] == (
        "harnais-qwen:latest"
    )


def test_opencode(ctx: RunContext):
    a = adapter("opencode")
    argv = a.command(ctx)
    assert argv[argv.index("-m") + 1] == "ollama/qwen3.5:4b"
    config = json.loads(a.config_files(ctx)["opencode.json"])
    assert config["agent"]["title"]["disable"] is True
    assert config["provider"]["ollama"]["options"]["baseURL"] == "http://127.0.0.1:45123/v1"
    assert config["model"] == "ollama/qwen3.5:4b"
    assert config["autoupdate"] is False
    env = a.environment(ctx)
    assert env["OPENCODE_CONFIG"] == str(ctx.config_dir / "opencode.json")
    assert json.loads(env["OPENCODE_PERMISSION"]) == {"*": "allow"}
    for key in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME"):
        assert Path(env[key]).is_relative_to(ctx.config_dir)


def test_vibe(ctx: RunContext):
    a = adapter("vibe")
    argv = a.command(ctx)
    assert argv[argv.index("--workdir") + 1] == str(ctx.workdir)
    assert "--auto-approve" in argv
    assert a.environment(ctx) == {"VIBE_HOME": str(ctx.config_dir)}
    config = tomllib.loads(a.config_files(ctx)["config.toml"])
    assert config["providers"][0]["api_base"] == "http://127.0.0.1:45123/v1"
    assert config["models"][0]["name"] == "qwen3.5:4b"
    assert config["enable_telemetry"] is False
    assert config["enable_mcp"] is False


def test_claude_code(ctx: RunContext):
    a = adapter("claude_code")
    argv = a.command(ctx)
    assert argv[argv.index("--model") + 1] == "qwen3.5:4b"
    env = a.environment(ctx)
    assert env["ANTHROPIC_BASE_URL"] == ctx.relay_url
    assert env["CLAUDE_CONFIG_DIR"] == str(ctx.config_dir)
    assert env["ANTHROPIC_SMALL_FAST_MODEL"] == "qwen3.5:4b"
    assert env["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] == "1"
    assert a.config_files(ctx) == {}
