"""Adaptateur de Pi (``@mariozechner/pi-coding-agent``, npm), mode non interactif ``-p``."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from ...common.canonical import plain_json
from . import RunContext
from ._common import LOCAL_KEY, npm_modules, relay_v1, semver


def pi_cli() -> Path:
    return npm_modules() / "@mariozechner" / "pi-coding-agent" / "dist" / "cli.js"


class PiAdapter:
    id = "pi"
    expected_version = "0.73.1"

    def version_command(self) -> list[str]:
        return ["node", str(pi_cli()), "--version"]

    def parse_version(self, output: str) -> str:
        return semver(output, self.id)

    def command(self, ctx: RunContext) -> list[str]:
        return [
            "node",
            str(pi_cli()),
            "-p",
            "--provider",
            "ollama",
            "--model",
            ctx.model,
            "--no-session",
            "--offline",
            ctx.instruction,
        ]

    def environment(self, ctx: RunContext) -> Mapping[str, str]:
        return {
            "PI_CODING_AGENT_DIR": str(ctx.config_dir),
            "PI_OFFLINE": "1",
            "PI_TELEMETRY": "0",
        }

    def config_files(self, ctx: RunContext) -> Mapping[str, str]:
        models = {
            "providers": {
                "ollama": {
                    "baseUrl": relay_v1(ctx),
                    "api": "openai-completions",
                    "apiKey": LOCAL_KEY,
                    "models": [{"id": ctx.model}],
                }
            }
        }
        return {"models.json": plain_json(models)}


ADAPTER = PiAdapter()
