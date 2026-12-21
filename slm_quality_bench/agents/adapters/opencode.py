"""Adaptateur OpenCode (npm, binaire natif).

Ses dossiers ``XDG_*`` (configuration, données, cache, état) viennent du profil redirigé sous
``config_dir`` (contrat § 6) ; seule sa configuration propre est posée ici."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from ...common.canonical import plain_json, pretty_bytes
from . import RunContext
from ._common import npm_modules, relay_v1, semver


def opencode_exe() -> Path:
    return npm_modules() / "opencode-ai" / "bin" / "opencode.exe"


class OpenCodeAdapter:
    id = "opencode"
    expected_version = "1.19.6"

    def version_command(self) -> list[str]:
        return [str(opencode_exe()), "--version"]

    def parse_version(self, output: str) -> str:
        return semver(output, self.id)

    def command(self, ctx: RunContext) -> list[str]:
        return [
            str(opencode_exe()),
            "run",
            "--format",
            "json",
            "-m",
            f"ollama/{ctx.model}",
            ctx.instruction,
        ]

    def environment(self, ctx: RunContext) -> Mapping[str, str]:
        cfg = ctx.config_dir
        return {
            "OPENCODE_CONFIG": str(cfg / "opencode.json"),
            "OPENCODE_CONFIG_DIR": str(cfg),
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
                    "options": {"baseURL": relay_v1(ctx)},
                    "models": {ctx.model: {"name": ctx.model}},
                }
            },
        }
        return {"opencode.json": pretty_bytes(config).decode("utf-8")}


ADAPTER = OpenCodeAdapter()
