"""Lecture des réponses d'erreur de l'API Decisions de Google (dialecte ``gemini``).

Partagé par le juge hébergé (``judge/systemone.py``) et le moteur de décision hébergé
(``decision/hosted.py``, AD-20). Aucune requête ici : seulement des constantes et l'analyse
d'une réponse déjà reçue. Statut 400 de sécurité (``error.code``, ``error.status`` ou
``details[].reason``) : contenu bloqué ; statut 400 de clé refusée (``API_KEY_INVALID``) :
arrêt de lancement.
"""

from __future__ import annotations

import re
from typing import Any

GEMINI_ENDPOINT_PATH = "/v1beta/decisions"
GEMINI_KEY_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,64}")
# ``error.code`` d'un statut 400 de Google : contenu bloqué par un filtre (échec de l'unité).
GEMINI_SAFETY_CODES = (
    "safety",
    "prohibited_content",
    "blocklist",
    "image_safety",
    "content_blocked",
)
# Clé d'API refusée par Google : statut 400 (format d'erreur standard, raison API_KEY_INVALID).
GEMINI_KEY_REASONS = ("API_KEY_INVALID",)


def google_error(response: Any) -> dict[str, Any]:
    """Objet ``error`` d'une réponse d'erreur de Google (``httpx2.Response``), ``{}`` s'il est
    absent ou illisible."""
    try:
        payload = response.json()
    except ValueError:
        return {}
    error = payload.get("error") if isinstance(payload, dict) else None
    return error if isinstance(error, dict) else {}


def google_reasons(error: dict[str, Any]) -> list[str]:
    details = error.get("details")
    if not isinstance(details, list):
        return []
    return [
        item["reason"]
        for item in details
        if isinstance(item, dict) and isinstance(item.get("reason"), str)
    ]


def google_key_refused(error: dict[str, Any]) -> bool:
    """Clé d'API refusée : raison ``API_KEY_INVALID`` (format standard de Google) ou, en
    garde-fou, message qui parle de clé d'API."""
    if any(reason in GEMINI_KEY_REASONS for reason in google_reasons(error)):
        return True
    message = error.get("message")
    return isinstance(message, str) and "api key" in message.lower()


def google_safety_code(error: dict[str, Any]) -> str | None:
    """Code de sécurité d'une erreur 400 de Google, sinon ``None`` : ``error.code`` en chaîne
    (format de la page Decisions), ou ``error.status`` / ``details[].reason`` (format standard,
    ``error.code`` numérique), sans tenir compte de la casse."""
    candidates = [error.get("code"), error.get("status"), *google_reasons(error)]
    for value in candidates:
        if isinstance(value, str) and value.lower() in GEMINI_SAFETY_CODES:
            return value.lower()
    return None
