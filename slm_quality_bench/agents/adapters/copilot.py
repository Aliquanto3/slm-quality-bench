"""Adaptateur de Copilot CLI dans sa version à 4 outils (décision du 2026-12-21), hors ligne.

Lancé par ``node npm-loader.js`` : le ``copilot`` du PATH est le raccourci de VS Code. Fournisseur
local par variables ``COPILOT_PROVIDER_*`` (la détection d'Ollama par ``OLLAMA_HOST`` exige GitHub,
que le mode hors ligne coupe). Aucun jeton GitHub : l'environnement réduit les retire."""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

from . import RunContext
from ._common import COMPLETION_RESERVE, relay_v1, semver

TOOLS = ("powershell", "view", "create", "edit")


def copilot_loader() -> Path:
    appdata = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    return appdata / "npm" / "node_modules" / "@github" / "copilot" / "npm-loader.js"


class CopilotAdapter:
    id = "copilot"
    expected_version = "1.0.129"

    def version_command(self) -> list[str]:
        return ["node", str(copilot_loader()), "--version"]

    def parse_version(self, output: str) -> str:
        return semver(output, self.id)

    def command(self, ctx: RunContext) -> list[str]:
        return [
            "node",
            str(copilot_loader()),
            "-p",
            ctx.instruction,
            "--allow-all-tools",
            "--allow-all-paths",
            "--no-custom-instructions",
            "--no-auto-update",
            "--disable-builtin-mcps",
            "--no-ask-user",
            "--log-dir",
            str(ctx.config_dir / "logs"),
            "--log-level",
            "info",
            "--stream",
            "off",
            "--available-tools",
            *TOOLS,
        ]

    def environment(self, ctx: RunContext) -> Mapping[str, str]:
        return {
            "COPILOT_HOME": str(ctx.config_dir),
            "COPILOT_CACHE_HOME": str(ctx.config_dir / "cache"),
            "COPILOT_OFFLINE": "true",
            "COPILOT_PROVIDER_TYPE": "openai",
            "COPILOT_PROVIDER_BASE_URL": relay_v1(ctx),
            "COPILOT_MODEL": ctx.model,
            "COPILOT_PROVIDER_MAX_PROMPT_TOKENS": str(ctx.num_ctx),
            "COPILOT_PROVIDER_MAX_OUTPUT_TOKENS": str(COMPLETION_RESERVE),
            "COPILOT_AUTO_UPDATE": "false",
            "COPILOT_TELEMETRY_DISABLED": "true",
            "COPILOT_DISABLE_DESKTOP_NOTIFICATIONS": "1",
            "COPILOT_TASK_WAIT_TIMEOUT_SECONDS": "30",
            "NO_COLOR": "1",
        }

    def config_files(self, ctx: RunContext) -> Mapping[str, str]:
        return {}


ADAPTER = CopilotAdapter()
