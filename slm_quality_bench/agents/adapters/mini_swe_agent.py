"""Adaptateur de mini-swe-agent (outil uv), lancé par ``agents/mini_lance.py`` dans son propre
venv : son CLI exige une console Windows."""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

from . import RunContext
from ._common import MAX_TURNS, relay_v1, semver

_LAUNCHER = Path(__file__).resolve().parent.parent / "mini_lance.py"


def mini_python() -> Path:
    """Interpréteur du venv d'outil uv de mini-swe-agent."""
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "uv" / "tools" / "mini-swe-agent" / "Scripts" / "python.exe"
    return Path.home() / ".local" / "share" / "uv" / "tools" / "mini-swe-agent" / "bin" / "python"


class MiniSweAgentAdapter:
    id = "mini_swe_agent"
    expected_version = "3.1.0"

    def version_command(self) -> list[str]:
        code = "import importlib.metadata as m; print(m.version('mini-swe-agent'))"
        return [str(mini_python()), "-c", code]

    def parse_version(self, output: str) -> str:
        return semver(output, self.id)

    def command(self, ctx: RunContext) -> list[str]:
        return [
            str(mini_python()),
            str(_LAUNCHER),
            relay_v1(ctx),
            ctx.model,
            ctx.instruction,
            str(ctx.num_ctx),
            str(MAX_TURNS),
        ]

    def environment(self, ctx: RunContext) -> Mapping[str, str]:
        return {
            "MSWEA_CONFIG_DIR": str(ctx.config_dir),
            # Sans elle, mini-swe-agent crée son dossier sous le vrai profil (platformdirs lit le
            # dossier connu de Windows, pas APPDATA) et y charge un ``.env``.
            "MSWEA_GLOBAL_CONFIG_DIR": str(ctx.config_dir / "mini-swe-agent"),
            "MSWEA_COST_TRACKING": "ignore_errors",
            "LITELLM_LOCAL_MODEL_COST_MAP": "True",
            "MSWEA_SILENT_STARTUP": "1",
            "PYTHONIOENCODING": "utf-8",
        }

    def config_files(self, ctx: RunContext) -> Mapping[str, str]:
        return {}


ADAPTER = MiniSweAgentAdapter()
