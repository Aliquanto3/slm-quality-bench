"""Adaptateur Claude Code, point de repère (installeur natif, ``~/.local/bin`` du vrai profil),
branché sur le relais par l'API Anthropic ``/messages``.

Toutes les permissions accordées, comme les autres harnais (``acceptEdits`` refusait en ``-p``
toute commande hors édition de fichiers) ; WebFetch et WebSearch refusés deux fois (``settings.json`` et
``--disallowedTools``) : un passage ne sort pas du poste."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from ...common.canonical import pretty_bytes
from . import RunContext
from ._common import LOCAL_KEY, MAX_TURNS, local_bin, semver

DENIED_TOOLS = ("WebFetch", "WebSearch")
# Choix en attente d'Anaël (revue 11.6) : ``bypassPermissions`` (posé en passe 1, aligné sur les
# autres harnais) ou ``acceptEdits`` (mode de l'essai du 2026-12-20, qui refuse en ``-p`` toute
# commande hors édition de fichiers). Seul endroit à changer.
PERMISSION_MODE = "bypassPermissions"


def claude_exe() -> Path:
    return local_bin() / "claude.exe"


class ClaudeCodeAdapter:
    id = "claude_code"
    expected_version = "2.1.353"

    def version_command(self) -> list[str]:
        return [str(claude_exe()), "--version"]

    def parse_version(self, output: str) -> str:
        return semver(output, self.id)

    def command(self, ctx: RunContext) -> list[str]:
        return [
            str(claude_exe()),
            "-p",
            ctx.instruction,
            "--model",
            ctx.model,
            "--permission-mode",
            PERMISSION_MODE,
            "--disallowedTools",
            ",".join(DENIED_TOOLS),
            "--max-turns",
            str(MAX_TURNS),
        ]

    def environment(self, ctx: RunContext) -> Mapping[str, str]:
        return {
            "CLAUDE_CONFIG_DIR": str(ctx.config_dir),
            "ANTHROPIC_BASE_URL": ctx.relay_url,
            "ANTHROPIC_API_KEY": LOCAL_KEY,  # clé factice : le harnais en exige une pour démarrer
            "ANTHROPIC_SMALL_FAST_MODEL": ctx.model,
            "ANTHROPIC_DEFAULT_HAIKU_MODEL": ctx.model,
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
            "DISABLE_AUTOUPDATER": "1",
            "DISABLE_TELEMETRY": "1",
            "DISABLE_ERROR_REPORTING": "1",
        }

    def config_files(self, ctx: RunContext) -> Mapping[str, str]:
        settings = {"permissions": {"deny": list(DENIED_TOOLS)}}
        return {"settings.json": pretty_bytes(settings).decode("utf-8")}


ADAPTER = ClaudeCodeAdapter()
