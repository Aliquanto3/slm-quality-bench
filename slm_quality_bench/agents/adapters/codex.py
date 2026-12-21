"""Adaptateur Codex CLI (OpenAI), sans bac à sable (décision d'Anaël du 2026-12-20).

``-C`` fixe le dossier courant sans confiner : Codex écrit où le modèle le lui demande, comme
les autres harnais ; le relevé ``outside_writes`` du runner est le garde-fou (contrat § 6)."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urlsplit

from ...common.canonical import plain_json
from . import RunContext
from ._common import npm_modules, relay_v1, semver

# ``[features] plugins = false`` : sans lui, la synchro des greffons « curated » joint
# github.com, api.github.com puis chatgpt.com à chaque démarrage (``core-plugins/src/manager.rs``
# l. 1033-1048, ``features/src/lib.rs`` l. 2138-2143 en rust-v0.179.0) ; un CODEX_HOME neuf n'a
# aucun greffon installé, la consigne et les outils envoyés au modèle ne changent pas.
# Trousseau du système : identifiants de connexion et d'OAuth MCP en fichier sous CODEX_HOME,
# explicitement (``cli_auth_credentials_store`` vaut déjà ``file`` par défaut,
# ``config/src/types.rs`` l. 154-164 ; ``mcp_oauth_credentials_store`` vaut ``auto``, trousseau
# d'abord, l. 169-175) ; les entrées de trousseau de Codex sont de toute façon nommées d'après
# l'empreinte du chemin de CODEX_HOME (``login/src/auth/storage.rs`` l. 428-438).
_CONFIG = """model = {model}
model_provider = "ollama"
check_for_update_on_startup = false
cli_auth_credentials_store = "file"
mcp_oauth_credentials_store = "file"

[analytics]
enabled = false

[feedback]
enabled = false

[features]
plugins = false
"""


def codex_exe() -> Path:
    return (
        npm_modules()
        / "@openai"
        / "codex-win32-x64"
        / "vendor"
        / "x86_64-pc-windows-msvc"
        / "bin"
        / "codex.exe"
    )


def _full_model(model: str) -> str:
    """Codex (``--oss``) veut le nom complet d'Ollama, étiquette comprise."""
    return model if ":" in model else f"{model}:latest"


def _toml_str(value: str) -> str:
    """Chaîne TOML de base (l'échappement JSON convient)."""
    return plain_json(value)


def _relay_port(relay_url: str) -> int:
    port = urlsplit(relay_url).port
    if port is None:
        raise ValueError(f"URL de relais sans port : {relay_url!r}")
    return port


class CodexAdapter:
    id = "codex"
    expected_version = "0.179.0"

    def version_command(self) -> list[str]:
        return [str(codex_exe()), "--version"]

    def parse_version(self, output: str) -> str:
        return semver(output, self.id)

    def command(self, ctx: RunContext) -> list[str]:
        # sans bac à sable ; -C donne le dossier courant, pas un confinement ; Ollama intégré
        return [
            str(codex_exe()),
            "exec",
            "--oss",
            "--local-provider",
            "ollama",
            "-m",
            _full_model(ctx.model),
            "--skip-git-repo-check",
            "--dangerously-bypass-approvals-and-sandbox",
            "-C",
            str(ctx.workdir),
            ctx.instruction,
        ]

    def environment(self, ctx: RunContext) -> Mapping[str, str]:
        return {
            "CODEX_HOME": str(ctx.config_dir),
            "CODEX_OSS_BASE_URL": relay_v1(ctx),
            "CODEX_OSS_PORT": str(_relay_port(ctx.relay_url)),
        }

    def config_files(self, ctx: RunContext) -> Mapping[str, str]:
        return {"config.toml": _CONFIG.format(model=_toml_str(_full_model(ctx.model)))}


ADAPTER = CodexAdapter()
