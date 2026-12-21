"""Aide commune des adaptateurs de harnais (contrat § 6) : emplacements des harnais installés,
lecture de version, environnement réduit. Aucun processus lancé, aucun fichier écrit."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping

from ..schema import DEFAULT_RUNS_ROOT
from . import AdapterError, HarnessAdapter, RunContext

# Dossier des harnais installés et épinglés (``C:\tools\harnais\`` : ``bin\``, ``npm\``),
# parent du dossier des passages (``DEFAULT_RUNS_ROOT``).
TOOLS_DIR = DEFAULT_RUNS_ROOT.parent
NPM_MODULES = TOOLS_DIR / "npm" / "node_modules"

# Variables qui portent une clé d'API ou un jeton : jamais héritées d'un harnais à l'autre ni de
# l'environnement de l'utilisateur. Le motif attrape aussi celles que la liste n'a pas prévues.
SECRET_VARS = frozenset(
    {
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_AUTH_TOKEN",
        "OPENAI_API_KEY",
        "MISTRAL_API_KEY",
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
        "OPENROUTER_API_KEY",
        "HF_TOKEN",
        "DEEPSEEK_API_KEY",
        "GROQ_API_KEY",
        "CLAUDE_CODE_OAUTH_TOKEN",
        "GH_TOKEN",
        "GITHUB_TOKEN",
        "COPILOT_GITHUB_TOKEN",
        "GH_ENTERPRISE_TOKEN",
    }
)
_SECRET_PATTERN = re.compile(r"(_API_KEY|_TOKEN|_SECRET|_SECRET_KEY|_PASSWORD)$", re.IGNORECASE)

# Valeur factice que certains harnais exigent pour un fournisseur local (jamais une vraie clé).
LOCAL_KEY = "ollama"
# Budget de sortie et nombre de tours des essais du 2026-12-20.
COMPLETION_RESERVE = 2048
MAX_TURNS = 15


def is_secret_name(name: str) -> bool:
    return name.upper() in SECRET_VARS or _SECRET_PATTERN.search(name) is not None


def clean_environment(parent: Mapping[str, str] | None = None) -> dict[str, str]:
    """Copie de ``parent`` (défaut : ``os.environ``) sans clé d'API ni jeton."""
    source = os.environ if parent is None else parent
    return {name: value for name, value in source.items() if not is_secret_name(name)}


def harness_environment(
    adapter: HarnessAdapter, ctx: RunContext, parent: Mapping[str, str] | None = None
) -> dict[str, str]:
    """Environnement d'un passage avant le proxy piège (``egress``, ajouté par le runner) :
    environnement réduit, puis réglages de l'adaptateur (qui l'emportent)."""
    env = clean_environment(parent)
    env.update(adapter.environment(ctx))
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
