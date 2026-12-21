"""Adaptateur Goose (Block), binaire Windows des releases GitHub.

Goose range configuration, sessions et journaux sous ``GOOSE_PATH_ROOT`` (``config_dir``) ; ce
qui lui échapperait (journaux sous ``%APPDATA%\\Block\\goose``) tombe dans le profil redirigé
(contrat § 6)."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from . import RunContext
from ._common import harness_root, semver

# Choix en attente d'Anaël (revue 11.6) : True garde les extensions de plateforme actives par
# défaut dans un GOOSE_PATH_ROOT vierge (summon, tom, scheduler, analyze, extensionmanager, apps,
# relevé par `goose info -v` en 1.64.0), comme à l'essai du 2026-12-20 ; False ajoute
# ``--no-profile`` (« only use CLI-specified extensions ») et ne laisse que ``developer``.
LOAD_DEFAULT_EXTENSIONS = True


def goose_exe() -> Path:
    return harness_root() / "bin" / "goose.exe"


class GooseAdapter:
    id = "goose"
    expected_version = "1.64.0"
    # Catalogue de modèles contacté à chaque démarrage (fonctionnalité de compilation
    # ``online-model-meta``) : bloqué par le proxy piège et relevé, sans invalider le passage
    # (décision d'Anaël du 2026-12-21, option A).
    startup_hosts = frozenset({"models.dev:443"})

    def version_command(self) -> list[str]:
        return [str(goose_exe()), "--version"]

    def parse_version(self, output: str) -> str:
        return semver(output, self.id)

    def command(self, ctx: RunContext) -> list[str]:
        # developer, plus les extensions par défaut selon LOAD_DEFAULT_EXTENSIONS ; aucune
        # extension MCP ; pas de session
        argv = [
            str(goose_exe()),
            "run",
            "-t",
            ctx.instruction,
            "--no-session",
            "--with-builtin",
            "developer",
        ]
        if not LOAD_DEFAULT_EXTENSIONS:
            argv.append("--no-profile")
        return argv

    def environment(self, ctx: RunContext) -> Mapping[str, str]:
        return {
            "GOOSE_PATH_ROOT": str(ctx.config_dir),
            "GOOSE_PROVIDER": "ollama",
            "GOOSE_MODEL": ctx.model,
            "OLLAMA_HOST": ctx.relay_url,
            "GOOSE_TELEMETRY_OFF": "1",
            "GOOSE_TELEMETRY_ENABLED": "false",
            "GOOSE_DISABLE_KEYRING": "1",
            "GOOSE_MODE": "auto",
            "GOOSE_CONTEXT_LIMIT": str(ctx.num_ctx),
            # valeur typée : Goose ne lit pas « 1 » comme un booléen (essai du 2026-12-20)
            "GOOSE_DISABLE_SESSION_NAMING": "true",
        }

    def config_files(self, ctx: RunContext) -> Mapping[str, str]:
        return {}


ADAPTER = GooseAdapter()
