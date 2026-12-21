"""Adaptateur Codex CLI (OpenAI), sans bac à sable (décision du 2026-12-20)."""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urlsplit

from ...common.canonical import plain_json
from . import RunContext

NPM_MODULES = Path(r"C:\tools\harnais\npm\node_modules")
_EXE = str(
    NPM_MODULES
    / "@openai"
    / "codex-win32-x64"
    / "vendor"
    / "x86_64-pc-windows-msvc"
    / "bin"
    / "codex.exe"
)

_CONFIG = """model = {model}
model_provider = "ollama"
check_for_update_on_startup = false

[analytics]
enabled = false

[feedback]
enabled = false
"""


def _full_model(model: str) -> str:
    """Codex (``--oss``) veut le nom complet d'Ollama, étiquette comprise."""
    return model if ":" in model else f"{model}:latest"


_VERSION = re.compile(r"\d+\.\d+\.\d+")


def _read_version(output: str) -> str:
    """Première version ``x.y.z`` de la sortie (``""`` si aucune)."""
    match = _VERSION.search(output)
    return match.group(0) if match else ""


def _toml_str(value: str) -> str:
    """Chaîne TOML de base (l'échappement JSON convient)."""
    return plain_json(value)


def _relay_port(relay_url: str) -> int:
    port = urlsplit(relay_url).port
    if port is None:
        raise ValueError(f"URL de relais sans port : {relay_url!r}")
    return port


class CodexAdapter:
    id = "codex"
    expected_version = "0.179.0"

    def version_command(self) -> list[str]:
        return [_EXE, "--version"]

    def parse_version(self, output: str) -> str:
        return _read_version(output)

    def command(self, ctx: RunContext) -> list[str]:
        # sans bac à sable, confiné par -C au dossier de travail ; fournisseur Ollama intégré
        return [
            _EXE,
            "exec",
            "--oss",
            "--local-provider",
            "ollama",
            "-m",
            _full_model(ctx.model),
            "--skip-git-repo-check",
            "--dangerously-bypass-approvals-and-sandbox",
            "-C",
            str(ctx.workdir),
            ctx.instruction,
        ]

    def environment(self, ctx: RunContext) -> Mapping[str, str]:
        return {
            "CODEX_HOME": str(ctx.config_dir),
            "CODEX_OSS_BASE_URL": f"{ctx.relay_url}/v1",
            "CODEX_OSS_PORT": str(_relay_port(ctx.relay_url)),
        }

    def config_files(self, ctx: RunContext) -> Mapping[str, str]:
        return {"config.toml": _CONFIG.format(model=_toml_str(_full_model(ctx.model)))}


ADAPTER = CodexAdapter()
