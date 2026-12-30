"""Adaptateur OpenCode (npm, binaire natif).

Ses dossiers ``XDG_*`` (configuration, données, cache, état) viennent du profil redirigé sous
``config_dir`` (contrat § 6) ; seule sa configuration propre est posée ici.

Trafic de démarrage coupé à la source (essai de fumée du 2026-12-21, source de la v1.19.6) :

- ``registry.npmjs.org`` : OpenCode installe ``@opencode-ai/plugin`` dans chaque dossier de
  configuration lu (``packages/opencode/src/config/config.ts`` l. 438-471), sauf si
  ``node_modules`` existe et que ``package-lock.json`` déclare déjà le paquet
  (``packages/core/src/npm.ts`` l. 147-198). Les deux dossiers lus, ``config_dir``
  (``OPENCODE_CONFIG_DIR``) et ``XDG_CONFIG_HOME/opencode``, reçoivent ce manifeste déjà
  « résolu » ; le paquet ne sert qu'aux greffons écrits par l'utilisateur, absents ici.
- ``github.com`` : sans ``rg`` sur le ``PATH``, OpenCode télécharge ripgrep 15.1.0 depuis les
  releases GitHub (``packages/core/src/ripgrep/binary.ts`` l. 94-118) ; sous Windows, ses outils
  grep et glob en dépendent (``OPENCODE_DISABLE_FFF`` vrai par défaut,
  ``packages/core/src/flag/flag.ts`` l. 34). Le même ``rg.exe`` 15.1.0, installé sous
  ``<racine des harnais>\\ripgrep\\``, passe en tête du ``PATH`` (``extra_path``)."""

from __future__ import annotations

import re
import subprocess
from collections.abc import Mapping
from pathlib import Path

from ...common.canonical import plain_json, pretty_bytes
from . import RunContext
from ._common import PROFILE_DIRS, harness_root, npm_modules, relay_v1, semver

VERSION = "1.19.6"
PLUGIN_PACKAGE = "@opencode-ai/plugin"
RIPGREP_VERSION = "15.1.0"  # celle que télécharge OpenCode 1.19.6 (``ripgrep/binary.ts``)
_RIPGREP_TIMEOUT_S = 30


def opencode_exe() -> Path:
    return npm_modules() / "opencode-ai" / "bin" / "opencode.exe"


def ripgrep_dir() -> Path:
    """Dossier du ``rg.exe`` 15.1.0 (release officielle, celle que télécharge OpenCode)."""
    return harness_root() / "ripgrep"


def read_ripgrep_version(exe: Path | None = None) -> str:
    """Version du ``rg.exe`` épinglé (``rg --version``, sans réseau) ; absent ou illisible : un
    texte qui le dit, jamais égal à ``RIPGREP_VERSION``."""
    exe = ripgrep_dir() / "rg.exe" if exe is None else exe
    if not exe.is_file():
        return f"<absent : {exe}>"
    try:
        done = subprocess.run(
            [str(exe), "--version"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=_RIPGREP_TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return f"<illisible : {type(exc).__name__}>"
    match = re.match(r"ripgrep (\d+\.\d+\.\d+)\b", done.stdout.decode("utf-8", errors="replace"))
    return match.group(1) if match else "<illisible : sortie inattendue>"


def _resolved_plugin_manifest(folder: str) -> dict[str, str]:
    """``package.json``, ``package-lock.json`` et ``node_modules`` qui font juger
    ``@opencode-ai/plugin`` déjà installé (aucun appel au registre npm)."""
    deps = {PLUGIN_PACKAGE: VERSION}
    lock = {"lockfileVersion": 3, "requires": True, "packages": {"": {"dependencies": deps}}}
    prefix = f"{folder}/" if folder else ""
    return {
        f"{prefix}package.json": pretty_bytes({"dependencies": deps}).decode("utf-8"),
        f"{prefix}package-lock.json": pretty_bytes(lock).decode("utf-8"),
        f"{prefix}node_modules/.vide": "",
    }


class OpenCodeAdapter:
    id = "opencode"
    expected_version = VERSION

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

    def extra_path(self) -> list[Path]:
        return [ripgrep_dir()]

    def tool_versions(self) -> dict[str, str]:
        """Outils auxiliaires épinglés (facultatif, hors du protocole) : nom → version attendue,
        bloquante au manifeste (``blocking.tools``) ; ripgrep fait les sorties de grep et glob."""
        return {"ripgrep": RIPGREP_VERSION}

    def read_tool_versions(self) -> dict[str, str]:
        return {"ripgrep": read_ripgrep_version()}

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
        files = {"opencode.json": pretty_bytes(config).decode("utf-8")}
        files.update(_resolved_plugin_manifest(""))
        files.update(_resolved_plugin_manifest(f"{PROFILE_DIRS['XDG_CONFIG_HOME']}/opencode"))
        return files


ADAPTER = OpenCodeAdapter()
