"""Adaptateur Mistral Vibe (outil uv, ``~/.local/bin`` du vrai profil)."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from ...common.canonical import plain_json
from . import RunContext
from ._common import MAX_TURNS, local_bin, relay_v1, semver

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


def vibe_exe() -> Path:
    return local_bin() / "vibe.exe"


def _toml_str(value: str) -> str:
    """Chaîne TOML de base (l'échappement JSON convient)."""
    return plain_json(value)


class VibeAdapter:
    id = "vibe"
    expected_version = "3.2.3"

    def version_command(self) -> list[str]:
        return [str(vibe_exe()), "--version"]

    def parse_version(self, output: str) -> str:
        return semver(output, self.id)

    def command(self, ctx: RunContext) -> list[str]:
        return [
            str(vibe_exe()),
            "-p",
            ctx.instruction,
            "--auto-approve",
            "--trust",
            "--workdir",
            str(ctx.workdir),
            "--max-turns",
            str(MAX_TURNS),
        ]

    def environment(self, ctx: RunContext) -> Mapping[str, str]:
        # Trousseau du système coupé (``vibe/utils/keyring.py`` l. 63-64, 263, 384, 458 en
        # 3.2.3) : le profil redirigé ne le couvre pas ; la clé Mistral du poste, trouvée par le
        # fournisseur ``mistral`` par défaut, déclenchait la lecture de la configuration
        # d'organisation sur chat.mistral.ai (``app_server/_org_config_service.py`` l. 148-159).
        return {"VIBE_HOME": str(ctx.config_dir), "VIBE_TEST_DISABLE_KEYRING": "1"}

    def config_files(self, ctx: RunContext) -> Mapping[str, str]:
        text = _CONFIG.format(api_base=_toml_str(relay_v1(ctx)), model=_toml_str(ctx.model))
        return {"config.toml": text}


ADAPTER = VibeAdapter()
