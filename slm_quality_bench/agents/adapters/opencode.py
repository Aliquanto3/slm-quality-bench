"""Adaptateur OpenCode (npm, binaire natif)."""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path

from ...common.canonical import plain_json, pretty_bytes
from . import RunContext

NPM_MODULES = Path(r"C:\tools\harnais\npm\node_modules")
_EXE = str(NPM_MODULES / "opencode-ai" / "bin" / "opencode.exe")


_VERSION = re.compile(r"\d+\.\d+\.\d+")


def _read_version(output: str) -> str:
    """Première version ``x.y.z`` de la sortie (``""`` si aucune)."""
    match = _VERSION.search(output)
    return match.group(0) if match else ""


class OpenCodeAdapter:
    id = "opencode"
    expected_version = "1.19.6"

    def version_command(self) -> list[str]:
        return [_EXE, "--version"]

    def parse_version(self, output: str) -> str:
        return _read_version(output)

    def command(self, ctx: RunContext) -> list[str]:
        return [_EXE, "run", "--format", "json", "-m", f"ollama/{ctx.model}", ctx.instruction]

    def environment(self, ctx: RunContext) -> Mapping[str, str]:
        cfg = ctx.config_dir
        return {
            "OPENCODE_CONFIG": str(cfg / "opencode.json"),
            "OPENCODE_CONFIG_DIR": str(cfg),
            "XDG_CONFIG_HOME": str(cfg / "xdg"),
            "XDG_DATA_HOME": str(cfg / "xdg-data"),
            "XDG_CACHE_HOME": str(cfg / "xdg-cache"),
            "XDG_STATE_HOME": str(cfg / "xdg-state"),
            "OPENCODE_DISABLE_AUTOUPDATE": "1",
            "OPENCODE_DISABLE_MODELS_FETCH": "1",
            "OPENCODE_DISABLE_SHARE": "1",
            "OPENCODE_DISABLE_CLAUDE_CODE": "1",
            "OPENCODE_PERMISSION": plain_json({"*": "allow"}),
        }

    def config_files(self, ctx: RunContext) -> Mapping[str, str]:
        config = {
            "$schema": "https://opencode.ai/config.json",
            "autoupdate": False,
            "share": "disabled",
            "model": f"ollama/{ctx.model}",
            "agent": {"title": {"disable": True}},  # pas de requête de titre
            "provider": {
                "ollama": {
                    "npm": "@ai-sdk/openai-compatible",
                    "name": "Ollama (relais)",
                    "options": {"baseURL": f"{ctx.relay_url}/v1"},
                    "models": {ctx.model: {"name": ctx.model}},
                }
            },
        }
        return {"opencode.json": pretty_bytes(config).decode("utf-8")}


ADAPTER = OpenCodeAdapter()
