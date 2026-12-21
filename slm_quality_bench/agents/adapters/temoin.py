"""Adaptateur du harnais témoin (``agents/temoin_harness.py``), lancé par l'interpréteur du banc."""

from __future__ import annotations

import sys
from collections.abc import Mapping
from pathlib import Path

from ..temoin_harness import VERSION
from . import RunContext

_MODULE = "slm_quality_bench.agents.temoin_harness"
_PACKAGE_PARENT = Path(__file__).resolve().parents[3]


class TemoinAdapter:
    id = "temoin"
    expected_version = VERSION

    def version_command(self) -> list[str]:
        return [sys.executable, "-m", _MODULE, "--version"]

    def parse_version(self, output: str) -> str:
        return output.strip().rsplit(" ", 1)[-1]

    def command(self, ctx: RunContext) -> list[str]:
        return [
            sys.executable,
            "-m",
            _MODULE,
            ctx.relay_url,
            ctx.model,
            ctx.instruction,
            "--num-ctx",
            str(ctx.num_ctx),
        ]

    def environment(self, ctx: RunContext) -> Mapping[str, str]:
        # Le dossier courant est le dossier de travail : le paquet se trouve par PYTHONPATH.
        return {"PYTHONPATH": str(_PACKAGE_PARENT), "PYTHONIOENCODING": "utf-8"}

    def config_files(self, ctx: RunContext) -> Mapping[str, str]:
        return {}


ADAPTER = TemoinAdapter()
