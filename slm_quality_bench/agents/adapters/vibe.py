"""Adaptateur Mistral Vibe (outil uv, ``~/.local/bin``)."""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path

from ...common.canonical import plain_json
from . import RunContext

LOCAL_BIN = Path.home() / ".local" / "bin"
_EXE = str(LOCAL_BIN / "vibe.exe")

_CONFIG = """active_model = "local"
enable_telemetry = false
enable_update_checks = false
enable_auto_update = false
enable_connectors = false
enable_mcp = false
enable_model_catalog = false
enable_notifications = false
enable_otel = false

[[providers]]
name = "ollama"
api_base = {api_base}
api_key_env_var = ""
api_style = "openai"
backend = "generic"

[[models]]
name = {model}
provider = "ollama"
alias = "local"
"""


_VERSION = re.compile(r"\d+\.\d+\.\d+")


def _read_version(output: str) -> str:
    """Première version ``x.y.z`` de la sortie (``""`` si aucune)."""
    match = _VERSION.search(output)
    return match.group(0) if match else ""


def _toml_str(value: str) -> str:
    """Chaîne TOML de base (l'échappement JSON convient)."""
    return plain_json(value)


class VibeAdapter:
    id = "vibe"
    expected_version = "3.2.3"

    def version_command(self) -> list[str]:
        return [_EXE, "--version"]

    def parse_version(self, output: str) -> str:
        return _read_version(output)

    def command(self, ctx: RunContext) -> list[str]:
        return [
            _EXE,
            "-p",
            ctx.instruction,
            "--auto-approve",
            "--trust",
            "--workdir",
            str(ctx.workdir),
            "--max-turns",
            "15",
        ]

    def environment(self, ctx: RunContext) -> Mapping[str, str]:
        return {"VIBE_HOME": str(ctx.config_dir)}

    def config_files(self, ctx: RunContext) -> Mapping[str, str]:
        text = _CONFIG.format(api_base=_toml_str(f"{ctx.relay_url}/v1"), model=_toml_str(ctx.model))
        return {"config.toml": text}


ADAPTER = VibeAdapter()
