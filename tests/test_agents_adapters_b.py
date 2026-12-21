"""Adaptateurs du lot 2 (11.6) : goose, codex, opencode, vibe, claude_code. Rien n'est lancé."""

from __future__ import annotations

import importlib
import json
import os
import subprocess
import tomllib
from pathlib import Path

import pytest

from slm_quality_bench.agents.adapters import AdapterError, RunContext, discover_adapters
from slm_quality_bench.agents.adapters._common import HARNESS_ROOT_ENV, harness_environment
from slm_quality_bench.agents.egress import EgressGuard

IDS = ("goose", "codex", "opencode", "vibe", "claude_code")
VERSIONS = {
    "goose": "1.64.0",
    "codex": "0.179.0",
    "opencode": "1.19.6",
    "vibe": "3.2.3",
    "claude_code": "2.1.353",
}
PARENT = {
    "ANTHROPIC_API_KEY": "vraie-cle-anthropic",
    "OPENAI_API_KEY": "vraie-cle-openai",
    "MISTRAL_API_KEY": "vraie-cle-mistral",
    "GITHUB_TOKEN": "vrai-jeton",
    "AWS_SECRET_ACCESS_KEY": "vraie-cle-aws",
    "GOOSE_PROVIDER": "openai",
    "OPENCODE_CONFIG": "C:/Users/u/.config/opencode/opencode.json",
    "CODEX_HOME": "C:/Users/u/.codex",
    "USERPROFILE": "C:/Users/u",
    "HOME": "C:/Users/u",
    "APPDATA": "C:/Users/u/AppData/Roaming",
    "LOCALAPPDATA": "C:/Users/u/AppData/Local",
    "XDG_CONFIG_HOME": "C:/Users/u/.config",
    "TEMP": "C:/Users/u/AppData/Local/Temp",
    "PATH": "/usr/bin",
    "SystemRoot": "C:/Windows",
}
SECRET_VALUES = {
    "vraie-cle-anthropic",
    "vraie-cle-openai",
    "vraie-cle-mistral",
    "vrai-jeton",
    "vraie-cle-aws",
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
    with pytest.raises(AdapterError, match="version illisible"):
        a.parse_version("rien")
    assert a.version_command()[1:] == ["--version"]


def test_executables_follow_the_harness_root(monkeypatch, tmp_path, ctx):
    monkeypatch.setenv(HARNESS_ROOT_ENV, str(tmp_path / "h"))
    assert adapter("goose").command(ctx)[0] == str(tmp_path / "h" / "bin" / "goose.exe")
    npm = tmp_path / "h" / "npm" / "node_modules"
    assert adapter("opencode").version_command()[0] == str(
        npm / "opencode-ai" / "bin" / "opencode.exe"
    )
    assert adapter("codex").command(ctx)[0].startswith(str(npm / "@openai" / "codex-win32-x64"))
    local_bin = Path.home() / ".local" / "bin"  # outils uv et Claude Code : vrai profil du banc
    assert adapter("vibe").command(ctx)[0] == str(local_bin / "vibe.exe")
    assert adapter("claude_code").command(ctx)[0] == str(local_bin / "claude.exe")


@pytest.mark.parametrize("name", IDS)
def test_command_carries_instruction_and_names_only_the_relay(name: str, ctx: RunContext):
    a = adapter(name)
    argv = a.command(ctx)
    assert all(isinstance(part, str) for part in argv)
    assert argv.count(INSTRUCTION) == 1
    if name in ("codex", "vibe"):
        assert str(ctx.workdir) in argv
    text = " ".join([*argv, *a.environment(ctx).values(), *a.config_files(ctx).values()])
    assert "127.0.0.1:45123" in text
    assert "11434" not in text


@pytest.mark.parametrize("name", IDS)
def test_assembled_environment_has_no_inherited_secret(name: str, ctx: RunContext, monkeypatch):
    monkeypatch.delenv(HARNESS_ROOT_ENV, raising=False)
    env = harness_environment(adapter(name), ctx, PARENT)
    assert not SECRET_VALUES & set(env.values())
    for key in ("OPENAI_API_KEY", "MISTRAL_API_KEY", "GITHUB_TOKEN", "AWS_SECRET_ACCESS_KEY"):
        assert key not in env
    if name == "claude_code":  # clé factice seulement
        assert env["ANTHROPIC_API_KEY"] == "ollama"
    else:
        assert "ANTHROPIC_API_KEY" not in env
    assert env.get("GOOSE_PROVIDER") in (None, "ollama")  # réglage du poste jamais hérité
    assert env.get("CODEX_HOME") in (None, str(ctx.config_dir))
    assert env.get("OPENCODE_CONFIG") in (None, str(ctx.config_dir / "opencode.json"))
    if name == "opencode":  # ripgrep épinglé en tête, PATH du parent ensuite
        ripgrep = Path(r"C:\tools\harnais") / "ripgrep"
        assert env["PATH"] == f"{ripgrep}{os.pathsep}/usr/bin"
    else:
        assert env["PATH"] == "/usr/bin"


@pytest.mark.parametrize("name", IDS)
def test_assembled_environment_redirects_the_profile_under_config_dir(name, ctx: RunContext):
    a = adapter(name)
    env = harness_environment(a, ctx, PARENT)
    home = ctx.config_dir / "home"
    assert env["USERPROFILE"] == env["HOME"] == str(home)
    assert env["APPDATA"] == str(home / "AppData" / "Roaming")
    assert env["LOCALAPPDATA"] == str(home / "AppData" / "Local")
    assert env["XDG_CONFIG_HOME"] == str(home / ".config")
    assert env["XDG_DATA_HOME"] == str(home / ".local" / "share")
    assert env["TEMP"] == env["TMP"] == str(ctx.config_dir / "tmp")
    assert not any("C:/Users/u" in value for value in env.values())
    for value in a.environment(ctx).values():
        assert str(ctx.workdir) not in value  # le dossier de travail ne sert pas de profil
    for rel in a.config_files(ctx):
        assert not Path(rel).is_absolute() and ".." not in Path(rel).parts


@pytest.mark.parametrize("name", IDS)
def test_proxy_is_posed_last_for_every_harness(name: str, ctx: RunContext):
    base = harness_environment(adapter(name), ctx, PARENT)
    guard = EgressGuard(snapshot=lambda pids: [])
    try:
        env = guard.env(base)
        trap = guard._trap.url
    finally:
        guard.stop()
    assert env["HTTPS_PROXY"] == env["HTTP_PROXY"] == trap
    assert env["NODE_USE_ENV_PROXY"] == "1"
    assert env["APPDATA"] == base["APPDATA"]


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
    assert env["OLLAMA_HOST"] == "http://127.0.0.1:45123"
    assert env["GOOSE_MODEL"] == "qwen3.5:4b"
    assert env["GOOSE_CONTEXT_LIMIT"] == "16384"
    assert env["GOOSE_MODE"] == "auto"
    # trousseau « goose »/« secrets » du poste jamais lu : secrets.yaml sous GOOSE_PATH_ROOT
    assert env["GOOSE_DISABLE_KEYRING"] == "1"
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
    # synchro des greffons « curated » (github.com, api.github.com, chatgpt.com) coupée
    assert config["features"] == {"plugins": False}
    # trousseau du système jamais lu : identifiants en fichier sous CODEX_HOME
    assert config["cli_auth_credentials_store"] == "file"
    assert config["mcp_oauth_credentials_store"] == "file"


def test_codex_adds_latest_to_a_bare_model(ctx: RunContext):
    bare = RunContext(**{**ctx.__dict__, "model": "harnais-qwen"})
    argv = adapter("codex").command(bare)
    assert argv[argv.index("-m") + 1] == "harnais-qwen:latest"


def test_codex_refuses_a_relay_without_port(ctx: RunContext):
    no_port = RunContext(**{**ctx.__dict__, "relay_url": "http://127.0.0.1"})
    with pytest.raises(ValueError, match="sans port"):
        adapter("codex").environment(no_port)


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
    assert not any(key.startswith("XDG_") for key in env)  # pris au profil redirigé


def test_opencode_marks_its_plugin_package_installed(ctx: RunContext):
    files = adapter("opencode").config_files(ctx)
    assert sorted(files) == [
        "home/.config/opencode/node_modules/.vide",
        "home/.config/opencode/package-lock.json",
        "home/.config/opencode/package.json",
        "node_modules/.vide",
        "opencode.json",
        "package-lock.json",
        "package.json",
    ]
    for prefix in ("", "home/.config/opencode/"):
        assert json.loads(files[f"{prefix}package.json"]) == {
            "dependencies": {"@opencode-ai/plugin": "1.19.6"}
        }
        assert json.loads(files[f"{prefix}package-lock.json"]) == {
            "lockfileVersion": 3,
            "requires": True,
            "packages": {"": {"dependencies": {"@opencode-ai/plugin": "1.19.6"}}},
        }
        assert files[f"{prefix}node_modules/.vide"] == ""
    # même dossier que XDG_CONFIG_HOME/opencode du profil redirigé
    env = harness_environment(adapter("opencode"), ctx, PARENT)
    assert Path(env["XDG_CONFIG_HOME"]) / "opencode" == ctx.config_dir / "home/.config/opencode"


def test_opencode_puts_pinned_ripgrep_first_on_path(monkeypatch, tmp_path, ctx: RunContext):
    monkeypatch.setenv(HARNESS_ROOT_ENV, str(tmp_path / "h"))
    assert adapter("opencode").extra_path() == [tmp_path / "h" / "ripgrep"]
    env = harness_environment(adapter("opencode"), ctx, {"Path": "C:/Windows"})
    assert env["Path"] == f"{tmp_path / 'h' / 'ripgrep'}{os.pathsep}C:/Windows"
    assert "PATH" not in env  # casse du parent gardée, pas de doublon
    env = harness_environment(adapter("opencode"), ctx, {})
    assert env["PATH"] == str(tmp_path / "h" / "ripgrep")


def test_opencode_pins_ripgrep_as_a_blocking_tool(monkeypatch, tmp_path):
    a = adapter("opencode")
    assert a.tool_versions() == {"ripgrep": "15.1.0"}
    monkeypatch.setenv(HARNESS_ROOT_ENV, str(tmp_path / "h"))
    absent = tmp_path / "h" / "ripgrep" / "rg.exe"
    assert a.read_tool_versions() == {"ripgrep": f"<absent : {absent}>"}
    absent.parent.mkdir(parents=True)
    absent.write_bytes(b"MZ")
    calls = []

    def fake_run(argv, **kw):  # processus imité : sortie réelle de rg 15.1.0 sous Windows
        calls.append(argv)
        out = b"ripgrep 15.1.0 (rev af60c2de9d)\r\n\r\nfeatures:+pcre2\r\n"
        return subprocess.CompletedProcess(argv, 0, out, b"")

    monkeypatch.setattr(subprocess, "run", fake_run)
    assert a.read_tool_versions() == {"ripgrep": "15.1.0"}
    assert calls == [[str(absent), "--version"]]


def test_ripgrep_version_unreadable_never_matches(monkeypatch, tmp_path):
    from slm_quality_bench.agents.adapters.opencode import read_ripgrep_version

    exe = tmp_path / "rg.exe"
    assert read_ripgrep_version(exe) == f"<absent : {exe}>"
    exe.write_bytes(b"MZ")
    outputs = iter([b"Python 3.14.2\r\n", b"ripgrep 15.1\r\n"])  # autre outil, version tronquée

    def fake_run(argv, **kw):
        return subprocess.CompletedProcess(argv, 0, next(outputs), b"")

    monkeypatch.setattr(subprocess, "run", fake_run)
    assert read_ripgrep_version(exe) == "<illisible : sortie inattendue>"
    assert read_ripgrep_version(exe) == "<illisible : sortie inattendue>"

    def broken(argv, **kw):
        raise OSError("bloqué")

    monkeypatch.setattr(subprocess, "run", broken)
    assert read_ripgrep_version(exe) == "<illisible : OSError>"


def test_vibe(ctx: RunContext):
    a = adapter("vibe")
    argv = a.command(ctx)
    assert argv[argv.index("--workdir") + 1] == str(ctx.workdir)
    assert argv[argv.index("--max-turns") + 1] == "15"
    assert "--auto-approve" in argv
    # trousseau du système coupé : sinon la clé Mistral du poste déclenche la lecture de la
    # configuration d'organisation sur chat.mistral.ai
    assert a.environment(ctx) == {
        "VIBE_HOME": str(ctx.config_dir),
        "VIBE_TEST_DISABLE_KEYRING": "1",
    }
    config = tomllib.loads(a.config_files(ctx)["config.toml"])
    assert config["providers"][0]["api_base"] == "http://127.0.0.1:45123/v1"
    assert config["models"][0]["name"] == "qwen3.5:4b"
    assert config["enable_telemetry"] is False
    assert config["enable_mcp"] is False


def test_claude_code(ctx: RunContext):
    a = adapter("claude_code")
    argv = a.command(ctx)
    assert argv[argv.index("--model") + 1] == "qwen3.5:4b"
    assert argv[argv.index("--permission-mode") + 1] == "bypassPermissions"
    assert argv[argv.index("--max-turns") + 1] == "15"
    assert argv[argv.index("--disallowedTools") + 1] == "WebFetch,WebSearch"
    env = a.environment(ctx)
    assert env["ANTHROPIC_BASE_URL"] == "http://127.0.0.1:45123"
    assert env["CLAUDE_CONFIG_DIR"] == str(ctx.config_dir)
    assert env["ANTHROPIC_SMALL_FAST_MODEL"] == "qwen3.5:4b"
    assert env["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] == "1"
    assert env["DISABLE_TELEMETRY"] == "1"
    settings = json.loads(a.config_files(ctx)["settings.json"])
    assert settings == {"permissions": {"deny": ["WebFetch", "WebSearch"]}}


def test_goose_default_extensions_switch(ctx: RunContext, monkeypatch):
    goose = importlib.import_module("slm_quality_bench.agents.adapters.goose")
    assert goose.LOAD_DEFAULT_EXTENSIONS is True  # valeur de l'essai, en attente d'Anaël
    assert "--no-profile" not in adapter("goose").command(ctx)
    monkeypatch.setattr(goose, "LOAD_DEFAULT_EXTENSIONS", False)
    argv = adapter("goose").command(ctx)
    assert argv[-1] == "--no-profile"
    assert argv[argv.index("--with-builtin") + 1] == "developer"


def test_claude_code_permission_mode_switch(ctx: RunContext, monkeypatch):
    claude = importlib.import_module("slm_quality_bench.agents.adapters.claude_code")
    assert claude.PERMISSION_MODE == "bypassPermissions"  # passe 1, en attente d'Anaël
    monkeypatch.setattr(claude, "PERMISSION_MODE", "acceptEdits")
    argv = adapter("claude_code").command(ctx)
    assert argv[argv.index("--permission-mode") + 1] == "acceptEdits"
    assert argv[argv.index("--disallowedTools") + 1] == "WebFetch,WebSearch"


def test_goose_declares_models_dev_as_startup_host():
    from slm_quality_bench.agents.adapters.goose import GooseAdapter

    assert GooseAdapter.startup_hosts == frozenset({"models.dev:443"})
