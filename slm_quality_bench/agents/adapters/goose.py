"""Adaptateur Goose (Block), binaire Windows des releases GitHub."""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path

from . import RunContext

HARNESS_ROOT = Path(r"C:\tools\harnais")
_EXE = str(HARNESS_ROOT / "bin" / "goose.exe")


_VERSION = re.compile(r"\d+\.\d+\.\d+")


def _read_version(output: str) -> str:
    """Première version ``x.y.z`` de la sortie (``""`` si aucune)."""
    match = _VERSION.search(output)
    return match.group(0) if match else ""


class GooseAdapter:
    id = "goose"
    expected_version = "1.64.0"

    def version_command(self) -> list[str]:
        return [_EXE, "--version"]

    def parse_version(self, output: str) -> str:
        return _read_version(output)

    def command(self, ctx: RunContext) -> list[str]:
        # outils de base seulement (builtin developer), aucune extension MCP ; pas de session
        return [
            _EXE,
            "run",
            "-t",
            ctx.instruction,
            "--no-session",
            "--with-builtin",
            "developer",
        ]

    def environment(self, ctx: RunContext) -> Mapping[str, str]:
        return {
            "GOOSE_PATH_ROOT": str(ctx.config_dir),
            "GOOSE_PROVIDER": "ollama",
            "GOOSE_MODEL": ctx.model,
            "OLLAMA_HOST": ctx.relay_url,
            "GOOSE_TELEMETRY_OFF": "1",
            "GOOSE_TELEMETRY_ENABLED": "false",
            "GOOSE_DISABLE_KEYRING": "1",
            "GOOSE_MODE": "auto",
            "GOOSE_CONTEXT_LIMIT": str(ctx.num_ctx),
            "GOOSE_DISABLE_SESSION_NAMING": "true",
        }

    def config_files(self, ctx: RunContext) -> Mapping[str, str]:
        return {}


ADAPTER = GooseAdapter()
