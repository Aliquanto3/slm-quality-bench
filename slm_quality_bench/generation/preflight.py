"""Préflight des modèles (AD-8, AD-9) : déplacé dans ``common/preflight.py`` (AD-19) pour que
chaque client de moteur (``ollama/``, ``llamacpp/``, qui n'importent que ``common/``) applique
les mêmes refus ; réexporté ici pour les appelants de ``generation/``."""

from __future__ import annotations

from ..common.preflight import (
    COMPLETION,
    CONTEXT_LIMIT_BENCH,
    CONTEXT_LIMIT_MARGIN,
    CONTEXT_LIMIT_MODEL,
    DECISION,
    THINKING,
    TOOLS,
    LaunchError,
    check_launch,
    context_limit_cause,
    declared_context_length,
    effective_ctx_max,
    find_tag,
    published_think_values,
    resolve_model,
)

__all__ = [
    "COMPLETION",
    "CONTEXT_LIMIT_BENCH",
    "CONTEXT_LIMIT_MARGIN",
    "CONTEXT_LIMIT_MODEL",
    "DECISION",
    "THINKING",
    "TOOLS",
    "LaunchError",
    "check_launch",
    "context_limit_cause",
    "declared_context_length",
    "effective_ctx_max",
    "find_tag",
    "published_think_values",
    "resolve_model",
]
