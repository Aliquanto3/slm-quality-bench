"""Adaptateur de CodeAF, mode ``exec`` (agent à outils ; ``do`` est exclu du banc)."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from . import RunContext
from ._common import COMPLETION_RESERVE, LOCAL_KEY, MAX_TURNS, harness_root, relay_v1, semver


def codeaf_binary() -> Path:
    return harness_root() / "bin" / "codeaf.exe"


class CodeafAdapter:
    id = "codeaf"
    expected_version = "0.9.0"

    def version_command(self) -> list[str]:
        return [str(codeaf_binary()), "--version"]

    def parse_version(self, output: str) -> str:
        return semver(output, self.id)

    def command(self, ctx: RunContext) -> list[str]:
        return [
            str(codeaf_binary()),
            "exec",
            ctx.instruction,
            "--dir",
            str(ctx.workdir),
            "--model",
            ctx.model,
            "--completion-reserve",
            str(COMPLETION_RESERVE),
            "--max-turns",
            str(MAX_TURNS),
            "--json",
        ]

    def environment(self, ctx: RunContext) -> Mapping[str, str]:
        return {
            "CODEAF_HOME": str(ctx.config_dir),
            "CODEAF_BASE_URL": relay_v1(ctx),
            "CODEAF_MODEL": ctx.model,
            "CODEAF_TELEMETRY": "off",
            "CODEAF_TELEMETRY_ENDPOINT": "",
            "CODEAF_NO_UPDATE_CHECK": "1",
            "DO_NOT_TRACK": "1",
            # Valeur factice exigée par le client OpenAI de CodeAF, jamais une vraie clé.
            "OPENAI_API_KEY": LOCAL_KEY,
        }

    def config_files(self, ctx: RunContext) -> Mapping[str, str]:
        return {}


ADAPTER = CodeafAdapter()
