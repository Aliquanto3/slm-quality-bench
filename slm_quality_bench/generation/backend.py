"""Fabrique du moteur de génération d'une campagne (AD-19) : seul module de ``generation/`` qui
choisit entre ``ollama/`` et ``llamacpp/``. Le runner ne voit que le protocole ``Backend``.
"""

from __future__ import annotations

import time
from collections.abc import Callable

from ..common.backend import Backend, BackendError
from ..common.config import BACKEND_LLAMACPP, BACKEND_OLLAMA, CampaignConfig
from ..ollama.client import DEFAULT_BASE_URL, OllamaClient


class BackendNotAvailableError(BackendError):
    """Moteur demandé par la campagne mais pas encore livré dans ce code."""


def make_backend(
    campaign: CampaignConfig,
    *,
    base_url: str = DEFAULT_BASE_URL,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> Backend:
    """Moteur de ``campaign`` (``generation.backend``, Ollama si absent).

    ``base_url`` ne vaut que pour Ollama ; ``sleep`` et ``clock`` règlent l'attente de
    ``recover`` (injectées par les tests).
    """
    backend = campaign.generation.get("backend", BACKEND_OLLAMA)
    if backend == BACKEND_OLLAMA:
        return OllamaClient(
            base_url,
            wait_s=campaign.generation["ollama_wait_s"],
            expected_version=campaign.ollama_version,
            sleep=sleep,
            clock=clock,
        )
    if backend == BACKEND_LLAMACPP:
        # Le client llama-server (llamacpp/client.py) est livré par la story 3.2 et branché
        # ici par la story 3.3.
        raise BackendNotAvailableError(
            f"moteur llamacpp non disponible dans ce code (campagne {campaign.campaign})"
        )
    raise BackendNotAvailableError(f"moteur inconnu : {backend!r}")
