"""Contrat partagé des moteurs de génération (AD-19) : ``ChatResult``, erreurs ``Backend*`` et
protocole ``Backend``.

Le runner (``generation/``) ne connaît que ce module : il ne capture que les classes
``Backend*``, jamais une erreur propre à un moteur. Les clients (``ollama/client.py``,
``llamacpp/client.py``) n'importent que ``common/`` et lèvent des sous-classes de ces erreurs
(les erreurs ``Ollama*`` en héritent et gardent leur nom).

- ``BackendUnavailableError`` : panne du service (connexion refusée, flux coupé, 5xx).
- ``BackendRequestError`` : requête refusée ou échouée, service vivant (4xx, erreur dans le
  flux) ; ``BackendContextExceededError`` en est le refus d'un prompt plus long que ``num_ctx``.
- ``BackendGoneError`` : service resté absent, ou relance refusée au-delà de ``recover_limit``.
- ``BackendVersionChangedError`` : service revenu dans une autre version (AD-8).
- ``BackendCapabilityError`` : le service ne rend pas ce que la requête exige (``logprobs`` de la
  piste décision, AD-20) : erreur du banc ou du service, jamais un échec du modèle.

Aucune de ces erreurs n'est en soi un statut ``error`` de ligne : c'est au runner d'en décider
(AD-13).
"""

from __future__ import annotations

import math
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

# Avertissement du runner quand le moteur ne répond plus (panne, reprise sans compter l'essai),
# cherché dans ``log-generate.log`` par ``monitor/status.py``, ``monitor/notify.py`` et le
# rapport du pilote. ``LEGACY_UNRESPONSIVE_MESSAGE`` : libellé d'avant AD-19, encore présent dans
# les journaux des campagnes existantes.
UNRESPONSIVE_MESSAGE = "le moteur ne répond plus"
LEGACY_UNRESPONSIVE_MESSAGE = "Ollama ne répond plus"
UNRESPONSIVE_MESSAGES = (UNRESPONSIVE_MESSAGE, LEGACY_UNRESPONSIVE_MESSAGE)


def is_unresponsive_warning(line: str) -> bool:
    """Vrai si la ligne de journal est un avertissement « le moteur ne répond plus » (ou son
    ancien libellé)."""
    return any(message in line for message in UNRESPONSIVE_MESSAGES)


class BackendError(Exception):
    """Erreur d'un moteur de génération."""


class BackendUnavailableError(BackendError):
    """Le service ne répond pas (connexion refusée, coupure du flux, 5xx)."""


class BackendRequestError(BackendError):
    """Requête refusée ou échouée, service vivant (4xx, erreur ou flux illisible)."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        self.status_code = status_code
        super().__init__(message)


class BackendContextExceededError(BackendRequestError):
    """Refus d'un prompt plus long que ``num_ctx`` ; ``prompt_tokens`` et ``context_size`` sont
    les nombres annoncés par le moteur."""

    def __init__(
        self, message: str, status_code: int | None, prompt_tokens: int, context_size: int
    ) -> None:
        self.prompt_tokens = prompt_tokens
        self.context_size = context_size
        super().__init__(message, status_code)


class BackendGoneError(BackendError):
    """Le service n'est pas revenu (attente épuisée, relance en échec ou au-delà de
    ``recover_limit``) : arrêt sans écrire de ligne."""


class BackendVersionChangedError(BackendError):
    """Le service répond dans une autre version que celle de la campagne (AD-8)."""


class BackendCapabilityError(BackendError):
    """Le service répond, mais sans la capacité exigée (ex. aucun ``logprobs`` dans la réponse,
    story 3b) : arrêt du modèle en code 2, jamais une ligne ``error`` ni un échec du modèle."""


LOGPROB_TOLERANCE = 1e-6  # arrondi d'un log(1) calculé par le serveur


def read_top_logprobs(entries: Any, endpoint: str) -> list[tuple[str, float]]:
    """``[{"token": …, "logprob": …}, …]`` → ``[(token, logprob), …]`` ; toute forme inattendue
    (liste absente ou vide, jeton sans texte, ``logprob`` non numérique ou positif : une
    log-probabilité vaut au plus 0, et ``exp`` d'une valeur aberrante déborderait) lève
    ``BackendCapabilityError`` qui nomme ``logprobs``."""
    if not isinstance(entries, list) or not entries:
        raise BackendCapabilityError(
            f"{endpoint} : aucun top_logprobs dans la réponse (logprobs non rendus)"
        )
    top: list[tuple[str, float]] = []
    for entry in entries:
        token = entry.get("token") if isinstance(entry, dict) else None
        logprob = entry.get("logprob") if isinstance(entry, dict) else None
        if (
            not isinstance(token, str)
            or not isinstance(logprob, (int, float))
            or isinstance(logprob, bool)
            or math.isnan(logprob)
            or logprob > LOGPROB_TOLERANCE
        ):
            raise BackendCapabilityError(f"{endpoint} : logprobs de forme inattendue")
        top.append((token, float(logprob)))
    return top


@dataclass
class ChatResult:
    """Réponse agrégée d'un appel de chat en streaming."""

    content: str = ""
    thinking: str = ""
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    # Fragments du flux comptés par champ : estimations des tokens (issue Ollama #17843).
    chunks: dict[str, int] = field(
        default_factory=lambda: {"content": 0, "thinking": 0, "tool_calls": 0}
    )
    done_reason: str | None = None
    prompt_eval_count: int = 0
    prompt_eval_cached_count: int = 0
    eval_count: int = 0
    durations_ns: dict[str, int] = field(
        default_factory=lambda: {"total": 0, "load": 0, "prompt_eval": 0, "eval": 0}
    )
    wall_s: float = 0.0


class Backend(Protocol):
    """Moteur de génération vu par ``generation/runner.py`` et ``generation/commands.py``."""

    name: str  # "ollama" | "llamacpp"
    recover_limit: int | None  # relances par question : None (Ollama), 1 (llama.cpp)

    def version(self) -> str:
        """Version servie ; ``BackendUnavailableError`` si le service est mort."""
        ...

    def resolve_models(self, models: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
        """``models_resolved`` (AD-8, AD-9), dans l'ordre de la configuration."""
        ...

    def chat(
        self,
        model: str,
        messages: Sequence[Mapping[str, Any]],
        *,
        seed: int,
        num_ctx: int,
        num_predict: int,
        capabilities: Collection[str],
        format: Mapping[str, Any] | str | None = None,  # noqa: A002 (nom de l'API Ollama)
        think: bool | str | None = None,
        tools: Sequence[Mapping[str, Any]] | None = None,
    ) -> ChatResult:
        """Un appel de chat agrégé (voir ``ChatResult``)."""
        ...

    def loaded_models(self) -> list[dict[str, Any]]:
        """Modèles chargés, forme ``/api/ps`` : ``name``, ``size``, ``size_vram``."""
        ...

    def unload(self, model: str) -> None:
        """Décharge ``model``."""
        ...

    def recover(self) -> str:
        """Attend ou relance le service et rend sa version ; ``BackendGoneError`` ou
        ``BackendVersionChangedError`` sinon."""
        ...

    def close(self) -> None:
        """Libère le client (et arrête tout processus lancé)."""
        ...
