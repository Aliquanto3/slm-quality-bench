"""Fabrique du moteur de génération d'une campagne (AD-19) : seul module de ``generation/`` qui
choisit entre ``ollama/`` et ``llamacpp/``. Le runner ne voit que le protocole ``Backend``.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from typing import Any

from ..common import paths
from ..common.backend import Backend, BackendError
from ..common.config import BACKEND_LLAMACPP, BACKEND_OLLAMA, CampaignConfig, llamacpp_version
from ..common.memory import read_vram
from ..llamacpp import client as llamacpp_client
from ..llamacpp.client import LlamaServerBackend
from ..ollama.client import DEFAULT_BASE_URL, OllamaClient

_MIB = 1024 * 1024


class BackendNotAvailableError(BackendError):
    """Moteur demandé par la campagne mais inconnu de ce code."""


def nvidia_vram_used() -> int | None:
    """VRAM utilisée de toutes les cartes en octets (``nvidia-smi``, comme ``size_vram`` de
    ``/api/ps``) ; ``None`` si elle est illisible. Jamais appelée par les tests."""
    _, used = read_vram()
    return None if used is None else used * _MIB


def backend_name(campaign: CampaignConfig) -> str:
    """``generation.backend`` de la campagne (Ollama si absent)."""
    return campaign.generation.get("backend", BACKEND_OLLAMA)


def expected_version(campaign: CampaignConfig) -> str | None:
    """Version exigée du moteur : ``<fork>-<build>`` sous llama.cpp (contrôlée à chaque
    lancement du serveur), ``ollama_version`` du YAML sous Ollama (facultative)."""
    if backend_name(campaign) == BACKEND_LLAMACPP:
        return llamacpp_version(campaign.generation)
    return campaign.ollama_version


def stop_stale_server(campaign: CampaignConfig) -> str | None:
    """Sous llama.cpp, arrête le ``llama-server`` resté vivant de la campagne (fichier pid) ;
    à appeler ``machine.lock`` détenu, avant tout lancement. Rend le message à journaliser
    (``None`` sans fichier pid, et toujours sous Ollama)."""
    if backend_name(campaign) != BACKEND_LLAMACPP:
        return None
    return llamacpp_client.stop_stale_server(
        paths.campaign_dir(campaign.campaign), campaign.generation["llamacpp"]["binary"]
    )


def make_backend(
    campaign: CampaignConfig,
    *,
    base_url: str = DEFAULT_BASE_URL,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    ollama_factory: Callable[[str], OllamaClient] | None = None,
    llamacpp_options: Mapping[str, Any] | None = None,
) -> Backend:
    """Moteur de ``campaign`` (``generation.backend``, Ollama si absent).

    Ollama : client sur ``base_url`` (``ollama_factory`` le remplace : tests), relance réglée
    par ``ollama_wait_s`` et ``ollama_version``. llama.cpp : ``LlamaServerBackend`` de la
    campagne (journaux et pid sous ``campaigns/<c>/``, VRAM lue par ``nvidia-smi``) ;
    ``llamacpp_options`` remplace ses frontières (processus, transport, port, VRAM : tests).
    ``sleep`` et ``clock`` règlent les attentes (injectées par les tests).
    """
    backend = backend_name(campaign)
    if backend == BACKEND_OLLAMA:
        if ollama_factory is None:
            return OllamaClient(
                base_url,
                wait_s=campaign.generation["ollama_wait_s"],
                expected_version=campaign.ollama_version,
                sleep=sleep,
                clock=clock,
            )
        client = ollama_factory(base_url)
        client.configure_recovery(
            wait_s=campaign.generation["ollama_wait_s"],
            expected_version=campaign.ollama_version,
            sleep=sleep,
            clock=clock,
        )
        return client
    if backend == BACKEND_LLAMACPP:
        options: dict[str, Any] = {"sleep": sleep, "clock": clock, "vram_used": nvidia_vram_used}
        options.update(llamacpp_options or {})
        return LlamaServerBackend(
            campaign_dir=paths.campaign_dir(campaign.campaign),
            llamacpp=campaign.generation["llamacpp"],
            models=campaign.generation["models"],
            **options,
        )
    raise BackendNotAvailableError(f"moteur inconnu : {backend!r}")
