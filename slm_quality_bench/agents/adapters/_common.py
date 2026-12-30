"""Aide commune des adaptateurs de harnais (contrat § 6) : emplacements des harnais installés,
lecture de version, environnement d'un passage.

Les adaptateurs n'écrivent rien ; ``harness_environment``, appelée par le runner, crée les
dossiers du profil redirigé sous ``ctx.config_dir``."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from pathlib import Path

from . import AdapterError, HarnessAdapter, RunContext

# Dossier des harnais installés et épinglés (``bin\``, ``npm\``) : ``$QUALITY_BENCH_HARNESS_ROOT``,
# par défaut ``C:\tools\harnais``. Lu à chaque appel, comme ``QUALITY_BENCH_AGENT_RUNS``.
HARNESS_ROOT_ENV = "QUALITY_BENCH_HARNESS_ROOT"
DEFAULT_HARNESS_ROOT = Path(r"C:\tools\harnais")

# Liste blanche (contrat § 6) : seules ces variables du parent passent au harnais, ce qu'il faut
# pour trouver un exécutable (PATH, PATHEXT, COMSPEC), charger Python, Node ou .NET sous Windows
# (SYSTEMROOT, WINDIR, dossiers de programmes) et garder la langue du système (LANG, LC_*). Tout
# le reste (clés, jetons, réglages propres à un harnais comme ``CODEAF_SYNC_URL``,
# ``OPENAI_BASE_URL``, ``NODE_OPTIONS``, profil de l'utilisateur) est écarté.
SYSTEM_VARS = frozenset(
    {
        "PATH",
        "PATHEXT",
        "SYSTEMROOT",
        "SYSTEMDRIVE",
        "WINDIR",
        "COMSPEC",
        "OS",
        "NUMBER_OF_PROCESSORS",
        "PROCESSOR_ARCHITECTURE",
        "PROCESSOR_IDENTIFIER",
        "PROGRAMFILES",
        "PROGRAMFILES(X86)",
        "PROGRAMW6432",
        "PROGRAMDATA",
        "COMMONPROGRAMFILES",
        "COMMONPROGRAMFILES(X86)",
        "COMMONPROGRAMW6432",
        "LANG",
    }
)
_LOCALE_PREFIX = "LC_"

# Profil redirigé sous ``ctx.config_dir`` : aucun harnais n'écrit dans le vrai profil ni n'en lit
# la configuration (``.env``, journaux sous %APPDATA%…). Chemins relatifs à ``config_dir``.
PROFILE_DIRS = {
    "USERPROFILE": "home",
    "HOME": "home",
    "APPDATA": "home/AppData/Roaming",
    "LOCALAPPDATA": "home/AppData/Local",
    "XDG_CONFIG_HOME": "home/.config",
    "XDG_DATA_HOME": "home/.local/share",
    "XDG_CACHE_HOME": "home/.cache",
    "XDG_STATE_HOME": "home/.local/state",
    "TEMP": "tmp",
    "TMP": "tmp",
}

# Valeur factice que certains harnais exigent pour un fournisseur local (jamais une vraie clé).
LOCAL_KEY = "ollama"
# Budget de sortie et nombre de tours des essais du 2026-12-20.
COMPLETION_RESERVE = 2048
MAX_TURNS = 15


def harness_root() -> Path:
    override = os.environ.get(HARNESS_ROOT_ENV)
    return Path(override) if override else DEFAULT_HARNESS_ROOT


def npm_modules() -> Path:
    return harness_root() / "npm" / "node_modules"


def local_bin() -> Path:
    """``~/.local/bin`` du vrai profil (outils uv, installeur de Claude Code), lu dans le
    processus du banc : le harnais lancé, lui, ne voit que le profil redirigé."""
    return Path.home() / ".local" / "bin"


def is_system_name(name: str) -> bool:
    upper = name.upper()
    return upper in SYSTEM_VARS or upper.startswith(_LOCALE_PREFIX)


def system_environment(parent: Mapping[str, str] | None = None) -> dict[str, str]:
    """Variables de la liste blanche prises dans ``parent`` (défaut : ``os.environ``)."""
    source = os.environ if parent is None else parent
    return {name: value for name, value in source.items() if is_system_name(name)}


def profile_environment(ctx: RunContext) -> dict[str, str]:
    """Profil redirigé sous ``ctx.config_dir`` (dossiers non créés)."""
    return {name: str(ctx.config_dir / relative) for name, relative in PROFILE_DIRS.items()}


def harness_environment(
    adapter: HarnessAdapter, ctx: RunContext, parent: Mapping[str, str] | None = None
) -> dict[str, str]:
    """Environnement d'un passage avant le proxy piège (``egress``, ajouté ensuite par le
    runner, qui l'emporte) : liste blanche du parent, profil redirigé (dossiers créés), puis
    réglages de l'adaptateur (qui l'emportent sur les deux premiers). Un adaptateur peut exposer
    ``extra_path()`` (facultatif, hors du protocole) : dossiers placés en tête du ``PATH`` hérité,
    pour un outil auxiliaire épinglé sous la racine des harnais (ripgrep d'OpenCode)."""
    env = system_environment(parent)
    profile = profile_environment(ctx)
    for path in sorted(set(profile.values())):
        Path(path).mkdir(parents=True, exist_ok=True)
    env.update(profile)
    env.update(adapter.environment(ctx))
    extra = getattr(adapter, "extra_path", None)
    if extra is not None:
        key = next((name for name in env if name.upper() == "PATH"), "PATH")
        parts = [str(folder) for folder in extra()]
        if env.get(key):
            parts.append(env[key])
        env[key] = os.pathsep.join(parts)
    return env


def relay_v1(ctx: RunContext) -> str:
    """Base OpenAI du relais (``…/v1``)."""
    return f"{ctx.relay_url.rstrip('/')}/v1"


def semver(output: str, harness: str) -> str:
    """Première version ``x.y[.z…]`` de la sortie de la commande de version."""
    match = re.search(r"\d+(?:\.\d+)+", output)
    if match is None:
        raise AdapterError(f"{harness} : version illisible dans {output.strip()[:80]!r}")
    return match.group(0)
