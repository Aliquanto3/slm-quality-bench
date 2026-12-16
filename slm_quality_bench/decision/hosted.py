"""Requête de décision hébergée (API Decisions de Google, dialecte ``gemini``) : seule origine
d'une requête hébergée de la piste décision (AD-20, REVIEW §1). L'appelant
(``decision/commands.py``) n'y envoie que des items ``cloud_ok: true``.

- ``POST /v1beta/decisions`` en ``https``, en-tête ``x-goog-api-key``, proxy de l'environnement
  permis (``trust_env``), comme le juge hébergé.
- Plafond : avant chaque envoi, dépense cumulée du modèle (lignes déjà écrites comprises) +
  estimation de l'envoi (caractères / ``chars_per_token`` en entrée, 16 tokens de sortie par
  question) >= ``max_cost_usd`` (plafond atteint ou dépassé) → ``CostCapReachedError``, rien
  n'est envoyé. Un envoi en échec (408, 429, 5xx) ne rend pas d'``usage`` et n'est pas
  compté ; la dépense ne change pas entre deux essais, le contrôle fait avant le premier vaut. Coût réel lu dans
  ``usage`` (``total_input_tokens``, ``total_output_tokens``), estimation à défaut.
- Statut 400 de sécurité → résultat ``blocked`` (non-réponse du modèle) ; statut 400 de clé
  refusée, 401, 402, 403, 404 → ``HostedLaunchError`` (arrêt du modèle, aucune ligne) ; autre
  4xx → résultat ``error`` (erreur du banc) ; 408, 429, 5xx et connexion en échec → nouvel essai
  après ``retry_wait_s`` secondes, au plus ``max_attempts`` envois, puis
  ``HostedUnavailableError`` (arrêt du modèle, aucune ligne).
"""

from __future__ import annotations

import logging
import math
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

import httpx2

from ..common.gemini import (
    GEMINI_ENDPOINT_PATH,
    google_error,
    google_key_refused,
    google_safety_code,
)
from .systemone import DIALECT_GEMINI, body_chars, usage_tokens

logger = logging.getLogger(__name__)

DEFAULT_ENDPOINT = "https://generativelanguage.googleapis.com"
OUTPUT_TOKENS_PER_QUESTION = 16  # estimation : une distribution par question, quelques tokens
LAUNCH_STATUSES = (401, 402, 403, 404)
RETRY_STATUSES = (408, 429)


class HostedError(RuntimeError):
    """Arrêt du modèle hébergé, sans ligne pour l'item en cours."""


class HostedLaunchError(HostedError):
    """Clé refusée, chemin ou modèle introuvable, crédit épuisé."""


class HostedUnavailableError(HostedError):
    """Service saturé ou en panne après ``max_attempts`` envois."""


class CostCapReachedError(HostedError):
    """L'envoi suivant dépasserait ``max_cost_usd`` : rien n'est envoyé."""


@dataclass
class HostedResult:
    status: str  # ok | blocked | error
    payload: dict[str, Any] | None
    input_tokens: int | None
    cost_usd: float
    error: str | None = None


def request_cost(prices: Mapping[str, Any], input_tokens: int, output_tokens: int) -> float:
    return (
        input_tokens * prices["input_per_mtok"] + output_tokens * prices["output_per_mtok"]
    ) / 1_000_000


class GeminiDecider:
    """Client Gemini d'un modèle de la campagne ; ``transport`` et ``sleep`` sont les
    frontières injectées par les tests (``httpx2.MockTransport``, attente sans horloge)."""

    def __init__(
        self,
        *,
        model: str,
        api_key: str,
        prices: Mapping[str, Any],
        max_cost_usd: float,
        spent_usd: float = 0.0,
        chars_per_token: float = 3.0,
        max_attempts: int = 3,
        retry_wait_s: float = 10.0,
        timeout_s: float = 120.0,
        endpoint: str = DEFAULT_ENDPOINT,
        transport: httpx2.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not endpoint.startswith("https://"):
            raise ValueError(f"point d'accès Gemini en https attendu : {endpoint!r}")
        self.model = model
        self.prices = dict(prices)
        self.max_cost_usd = max_cost_usd
        self.spent_usd = spent_usd
        self.chars_per_token = chars_per_token
        self.max_attempts = max_attempts
        self.retry_wait_s = retry_wait_s
        self._sleep = sleep
        self._http = httpx2.Client(
            base_url=endpoint.rstrip("/"),
            transport=transport,
            headers={"x-goog-api-key": api_key},
            trust_env=True,  # service hébergé : proxy de l'environnement permis
            timeout=httpx2.Timeout(timeout_s, connect=10.0),
        )

    def close(self) -> None:
        self._http.close()

    def estimate(self, body: Mapping[str, Any]) -> float:
        input_tokens = math.ceil(body_chars(body) / self.chars_per_token)
        output_tokens = OUTPUT_TOKENS_PER_QUESTION * len(body["questions"])
        return request_cost(self.prices, input_tokens, output_tokens)

    def decide(self, body: Mapping[str, Any]) -> HostedResult:
        estimate = self.estimate(body)
        if self.spent_usd + estimate >= self.max_cost_usd:
            raise CostCapReachedError(
                f"modèle {self.model} : plafond de {self.max_cost_usd:.4f} $ atteint (dépense "
                f"{self.spent_usd:.4f} $ + estimation de l'envoi suivant {estimate:.4f} $) ; "
                "aucun envoi de plus (reprenable, plafond relevé)"
            )
        response = self._send(body)
        status = response.status_code
        if status == 200:
            return self._read(response, estimate)
        error = google_error(response)
        if status == 400 and google_key_refused(error):
            raise HostedLaunchError(
                f"modèle {self.model} : clé d'API refusée par Google (statut 400)"
            )
        if status in LAUNCH_STATUSES:
            raise HostedLaunchError(
                f"modèle {self.model} : requête refusée (statut {status}) ; vérifier la clé, le "
                "modèle et le point d'accès"
            )
        code = google_safety_code(error) if status == 400 else None
        if code is not None:
            return HostedResult("blocked", None, None, 0.0, f"filtre de sécurité : {code}")
        return HostedResult("error", None, None, 0.0, f"requête refusée (statut {status})")

    def _send(self, body: Mapping[str, Any]) -> httpx2.Response:
        """Envoi, avec nouveaux essais sur 408, 429, 5xx et connexion en échec."""
        reason = ""
        for attempt in range(1, self.max_attempts + 1):
            try:
                response = self._http.post(GEMINI_ENDPOINT_PATH, json=dict(body))
            except httpx2.TransportError as exc:
                reason = f"service injoignable ({type(exc).__name__})"
            else:
                if response.status_code not in RETRY_STATUSES and response.status_code < 500:
                    return response
                reason = f"statut {response.status_code}"
            if attempt < self.max_attempts:
                logger.warning(
                    "Gemini %s : %s, essai %d/%d, nouvel envoi dans %g s",
                    self.model,
                    reason,
                    attempt,
                    self.max_attempts,
                    self.retry_wait_s,
                )
                self._sleep(self.retry_wait_s)
        raise HostedUnavailableError(
            f"modèle {self.model} : {reason} après {self.max_attempts} envoi(s)"
        )

    def _read(self, response: httpx2.Response, estimate: float) -> HostedResult:
        try:
            payload = response.json()
        except ValueError:
            payload = None
        input_tokens, output_tokens = usage_tokens(payload, DIALECT_GEMINI)
        if input_tokens is None:
            cost = estimate
            logger.warning(
                "Gemini %s : « usage.total_input_tokens » absent, coût estimé (%.6f $)",
                self.model,
                cost,
            )
        else:
            cost = request_cost(self.prices, input_tokens, output_tokens or 0)
        self.spent_usd += cost
        if not isinstance(payload, dict):
            return HostedResult("error", None, None, cost, "réponse illisible (JSON invalide)")
        return HostedResult("ok", payload, input_tokens, cost)
