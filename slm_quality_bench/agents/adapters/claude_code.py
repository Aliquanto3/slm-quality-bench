"""Adaptateur Claude Code, point de repère (outil uv, ``~/.local/bin``), branché sur le relais
par l'API Anthropic ``/messages``."""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path

from . import RunContext

LOCAL_BIN = Path.home() / ".local" / "bin"
_EXE = str(LOCAL_BIN / "claude.exe")


_VERSION = re.compile(r"\d+\.\d+\.\d+")


def _read_version(output: str) -> str:
    """Première version ``x.y.z`` de la sortie (``""`` si aucune)."""
    match = _VERSION.search(output)
    return match.group(0) if match else ""


class ClaudeCodeAdapter:
    id = "claude_code"
    expected_version = "2.1.353"

    def version_command(self) -> list[str]:
        return [_EXE, "--version"]

    def parse_version(self, output: str) -> str:
        return _read_version(output)

    def command(self, ctx: RunContext) -> list[str]:
        return [
            _EXE,
            "-p",
            ctx.instruction,
            "--model",
            ctx.model,
            "--permission-mode",
            "acceptEdits",
            "--max-turns",
            "15",
        ]

    def environment(self, ctx: RunContext) -> Mapping[str, str]:
        return {
            "CLAUDE_CONFIG_DIR": str(ctx.config_dir),
            "ANTHROPIC_BASE_URL": ctx.relay_url,
            "ANTHROPIC_API_KEY": "ollama",  # clé factice : le harnais en exige une pour démarrer
            "ANTHROPIC_SMALL_FAST_MODEL": ctx.model,
            "ANTHROPIC_DEFAULT_HAIKU_MODEL": ctx.model,
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
            "DISABLE_AUTOUPDATER": "1",
            "DISABLE_TELEMETRY": "1",
            "DISABLE_ERROR_REPORTING": "1",
        }

    def config_files(self, ctx: RunContext) -> Mapping[str, str]:
        return {}


ADAPTER = ClaudeCodeAdapter()
