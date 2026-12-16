"""Juge du contrat ``POST /v1/systemone`` (questions ``noul``), local ou hébergé (AD-16).

Contrat réel (OpenAPI TypeSafe 0.2.0, doc Ollama ≥ 0.35, llama-server PR #29818) :

    POST /v1/systemone
    {"model": "winnow-e4b",
     "state": "<système>\n\n<consigne et réponse à évaluer>",
     "questions": {"c1": {"type": "noul", "instructions": "…",
                          "criteria": {"true": "…", "false": "…"}}}}
    → {"model": "…", "answers": {"c1": {"type": "noul", "noul": 0.91}},
       "usage": {"input_tokens": 812, "output_tokens": 0}}

``questions`` et ``answers`` sont indexés par l'id du critère ; les clés de la réponse doivent
être exactement celles de la requête (aucun appariement par position). 1 à 64 questions par
requête (limite d'Ollama ; une génération de plus de 64 critères fait plusieurs requêtes). ``verdict = probabilité ≥ 0,5``. Statut 501 (llama-server : GGUF sans métadonnée
``{arch}.decision.type``) : panne de configuration, arrêt sans ligne. Statuts 400, 413 et 422 : requête
refusée, échec de l'unité ; 408, 429 et 5xx : essai à refaire ; 402, 401, 403, 404 : arrêt de lancement. llama.cpp rend toujours ``output_tokens: 0``.

Dialecte ``api: gemini`` (API Decisions de Google, juge hébergé) : ``POST /v1beta/decisions``,
en-tête ``x-goog-api-key``, champ ``input`` au lieu de ``state``, ``criteria`` en
``true_description`` / ``false_description``, ``usage.total_input_tokens`` /
``total_output_tokens``. Clés de question en ``[A-Za-z0-9_-]{1,64}`` : un identifiant de critère
hors de cette forme fait employer des clés de position (``q0``, ``q1``…) pour toute la requête,
remises sur les vrais identifiants à la lecture. Statut 400 de sécurité (``error.code``,
``error.status`` ou ``details[].reason``) : échec de l'unité ; statut 400 de clé refusée
(``API_KEY_INVALID``) : arrêt de lancement ; 429 et 5xx : essai à refaire ; 401, 403, 404 :
arrêt de lancement. Juge hébergé sans compte de tokens d'entrée : coût estimé (``estimate``).

Une requête par ligne de génération (tous ses critères). Tokens et coût de la requête répartis
sur ses lignes (somme conservée). Juge local : URL ``localhost``/``127.0.0.1`` seulement, sans
proxy, coût nul.
"""

from __future__ import annotations

import logging
import math
import re
from collections.abc import Callable, Sequence
from typing import Any

import httpx2

from ..common.config import JudgeConfig
from ..ollama.client import check_local_base_url
from .base import Judge, JudgeLaunchError, TransientError, UnitError, Verdict, split_int
from .pricing import estimate_cost, request_cost
from .prompt import GEMINI_CRITERIA, SYSTEMONE_CRITERIA, systemone_state
from .units import Unit

ENDPOINT_PATH = "/v1/systemone"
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
MAX_QUESTIONS = 64  # limite d'Ollama : 1 à 64 questions par requête
THRESHOLD = 0.5
# Statuts qui ne tiennent pas à l'unité (clé, chemin ou modèle) : arrêt sans ligne (code 1).
LAUNCH_STATUSES = (401, 402, 403, 404, 501)
LAUNCH_HINTS = {
    402: "crédit du compte épuisé",
    404: "vérifier le modèle et le point d'accès",
    501: "GGUF sans métadonnée de décision ({arch}.decision.type)",
}

# Sonde du juge ``llamacpp`` : texte fixe écrit ici, aucune question ni réponse de campagne.
PROBE_STATE = "Réponse à évaluer : Paris est la capitale de la France."
PROBE_QUESTION = "La réponse nomme-t-elle une ville ?"


class DecisionMetadataError(JudgeLaunchError):
    """Statut 501 : le GGUF servi par llama-server n'a pas la métadonnée ``{arch}.decision.type``."""


logger = logging.getLogger(__name__)


def _usage_valid(usage: Any, name: str) -> bool:
    value = usage.get(name) if isinstance(usage, dict) else None
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _usage_count(usage: Any, name: str) -> int:
    return usage[name] if _usage_valid(usage, name) else 0


class SystemOneJudge(Judge):
    """Juge ``/v1/systemone`` ; ``transport`` injecté par les tests (``httpx2.MockTransport``)."""

    def __init__(
        self,
        config: JudgeConfig,
        sleep: Callable[[float], None],
        *,
        api_key: str | None = None,
        transport: httpx2.BaseTransport | None = None,
        base_url: str | None = None,
    ) -> None:
        """``base_url`` : URL du ``llama-server`` lancé par le banc (juge local sans endpoint)."""
        super().__init__(config, sleep)
        endpoint = base_url or config.endpoint
        if endpoint is None:
            raise ValueError(f"juge {config.id} : endpoint nul")
        if config.local:
            base_url = check_local_base_url(endpoint)
        else:
            if not endpoint.startswith("https://"):
                raise ValueError(f"juge {config.id} : endpoint hébergé en https attendu")
            base_url = endpoint.rstrip("/")
        self._gemini = config.api == "gemini"
        self._path = GEMINI_ENDPOINT_PATH if self._gemini else ENDPOINT_PATH
        auth = "x-goog-api-key" if self._gemini else "Authorization"
        headers = {auth: api_key if self._gemini else f"Bearer {api_key}"} if api_key else {}
        self._http = httpx2.Client(
            base_url=base_url,
            transport=transport,
            headers=headers,
            trust_env=not config.local,  # juge local : aucun proxy, la requête reste locale
            timeout=httpx2.Timeout(config.options["timeout_s"], connect=10.0),
        )

    def close(self) -> None:
        self._http.close()

    def groups(self, units: Sequence[Unit]) -> list[list[Unit]]:
        by_generation: dict[str, list[Unit]] = {}
        for unit in units:
            by_generation.setdefault(unit.generation_key, []).append(unit)
        return [
            members[start : start + MAX_QUESTIONS]
            for members in by_generation.values()
            for start in range(0, len(members), MAX_QUESTIONS)
        ]

    def body(self, items: Sequence[Unit]) -> dict[str, Any]:
        if not items or len(items) > MAX_QUESTIONS:
            raise ValueError(f"1 à {MAX_QUESTIONS} questions par requête, reçu {len(items)}")
        ids = [unit.criterion for unit in items]
        if len(set(ids)) != len(ids):
            raise ValueError(f"identifiants de critère en double : {ids}")
        first = items[0]
        criteria = GEMINI_CRITERIA if self._gemini else SYSTEMONE_CRITERIA
        return {
            "model": self.config.model,
            "input" if self._gemini else "state": systemone_state(first.instruction, first.answer),
            "questions": {
                key: {
                    "type": "noul",
                    "instructions": unit.criterion_question,
                    "criteria": dict(criteria),
                }
                for key, unit in zip(self._keys(items), items, strict=True)
            },
        }

    def _keys(self, items: Sequence[Unit]) -> list[str]:
        """Clés de question de la requête : les identifiants de critère, sauf dialecte Gemini
        avec un identifiant hors de ``[A-Za-z0-9_-]{1,64}`` (clés de position ``q0``, ``q1``…)."""
        ids = [unit.criterion for unit in items]
        if self._gemini and not all(GEMINI_KEY_PATTERN.fullmatch(name) for name in ids):
            return [f"q{index}" for index in range(len(ids))]
        return ids

    def estimate(self, items: Sequence[Unit]) -> float:
        body = self.body(items)
        chars = len(body["input" if self._gemini else "state"]) + sum(
            len(q["instructions"]) + sum(len(text) for text in q["criteria"].values())
            for q in body["questions"].values()
        )
        # Sortie : une probabilité par question, quelques tokens chacune.
        return estimate_cost(
            self.config.prices, chars, 16 * len(items), self.config.options["chars_per_token"]
        )

    def probe(self) -> None:
        """Requête fixe, sans donnée de campagne, avant l'écriture du manifeste (juge
        ``llamacpp``) : statut 501 → ``DecisionMetadataError`` ; toute autre issue est laissée
        au jugement, qui la traite comme d'habitude (essais, échec d'unité, arrêt)."""
        body = {
            "model": self.config.model,
            "state": PROBE_STATE,
            "questions": {
                "probe": {
                    "type": "noul",
                    "instructions": PROBE_QUESTION,
                    "criteria": dict(SYSTEMONE_CRITERIA),
                }
            },
        }
        try:
            response = self._http.post(self._path, json=body)
        except httpx2.TransportError:
            return
        if response.status_code == 501:
            raise DecisionMetadataError(
                f"juge {self.config.id} : requête refusée (statut 501) ; " + LAUNCH_HINTS[501]
            )

    def attempt(self, items: Sequence[Unit]) -> list[Verdict]:
        try:
            response = self._http.post(self._path, json=self.body(items))
        except httpx2.TransportError as exc:
            raise TransientError(f"service injoignable ({type(exc).__name__})") from None
        if response.status_code in LAUNCH_STATUSES:
            # Clé refusée, chemin ou modèle introuvable : panne de configuration, aucune ligne.
            if response.status_code == 501:
                raise DecisionMetadataError(
                    f"juge {self.config.id} : requête refusée (statut 501) ; " + LAUNCH_HINTS[501]
                )
            raise JudgeLaunchError(
                f"juge {self.config.id} : requête refusée (statut {response.status_code}) ; "
                + LAUNCH_HINTS.get(response.status_code, "vérifier la clé et le point d'accès")
            )
        if response.status_code in (408, 429) or response.status_code >= 500:
            raise TransientError(f"statut {response.status_code}")
        if response.status_code >= 400:
            if self._gemini:
                error = _google_error(response)
                if response.status_code == 400 and _google_key_refused(error):
                    # Clé invalide ou expirée : Google rend 400, pas 401 ; aucune ligne.
                    raise JudgeLaunchError(
                        f"juge {self.config.id} : requête refusée (statut 400) ; "
                        "clé d'API refusée par Google, vérifier la clé"
                    )
                code = _google_safety_code(error)
                if code is not None:
                    raise UnitError(f"bloqué par le filtre de sécurité de Google : {code}")
            raise UnitError(f"requête refusée (statut {response.status_code})")
        try:
            payload = response.json()
        except ValueError:
            raise UnitError("réponse illisible (JSON invalide)") from None
        usage = payload.get("usage") if isinstance(payload, dict) else None
        names = (
            ("total_input_tokens", "total_output_tokens")
            if self._gemini
            else (
                "input_tokens",
                "output_tokens",
            )
        )
        tokens = (_usage_count(usage, names[0]), _usage_count(usage, names[1]))
        cost = request_cost(self.config.prices, *tokens)
        if not self.config.local and not _usage_valid(usage, names[0]):
            # Juge hébergé sans compte de tokens : coût estimé, sinon le plafond ne tient plus.
            cost = self.estimate(items)
            logger.warning(
                "juge %s : « usage.%s » absent ou illisible, coût estimé (%.6f $)",
                self.config.id,
                names[0],
                cost,
            )
        probabilities = self._probabilities(payload, items, self._keys(items), tokens, cost)
        ins = split_int(tokens[0], len(items))
        outs = split_int(tokens[1], len(items))
        return [
            Verdict(
                key=unit.key,
                verdict=probabilities[index] >= THRESHOLD,
                probability=probabilities[index],
                tokens=(ins[index], outs[index]),
                cost_usd=cost / len(items),
                attempts=0,
            )
            for index, unit in enumerate(items)
        ]

    @staticmethod
    def _probabilities(
        payload: Any,
        items: Sequence[Unit],
        keys: Sequence[str],
        tokens: tuple[int, int],
        cost: float,
    ) -> list[float]:
        def fail(reason: str) -> UnitError:
            return UnitError(f"réponse illisible ({reason})", tokens, cost)

        answers = payload.get("answers") if isinstance(payload, dict) else None
        if not isinstance(answers, dict):
            raise fail("« answers » absent ou non indexé par critère")
        if set(answers) != set(keys):
            raise fail("identifiants de réponse inattendus")
        probabilities = []
        for key in keys:
            answer = answers[key]
            if not isinstance(answer, dict) or answer.get("type", "noul") != "noul":
                raise fail("réponse de type inattendu")
            value = answer.get("noul")
            if (
                not isinstance(value, (int, float))
                or isinstance(value, bool)
                or not math.isfinite(value)
                or not 0 <= value <= 1
            ):
                raise fail("probabilité « noul » absente ou hors de [0, 1]")
            probabilities.append(float(value))
        return probabilities


def _google_error(response: httpx2.Response) -> dict[str, Any]:
    """Objet ``error`` d'une réponse d'erreur de Google, ``{}`` s'il est absent ou illisible."""
    try:
        payload = response.json()
    except ValueError:
        return {}
    error = payload.get("error") if isinstance(payload, dict) else None
    return error if isinstance(error, dict) else {}


def _google_reasons(error: dict[str, Any]) -> list[str]:
    details = error.get("details")
    if not isinstance(details, list):
        return []
    return [
        item["reason"]
        for item in details
        if isinstance(item, dict) and isinstance(item.get("reason"), str)
    ]


def _google_key_refused(error: dict[str, Any]) -> bool:
    """Clé d'API refusée : raison ``API_KEY_INVALID`` (format standard de Google) ou, en
    garde-fou, message qui parle de clé d'API."""
    if any(reason in GEMINI_KEY_REASONS for reason in _google_reasons(error)):
        return True
    message = error.get("message")
    return isinstance(message, str) and "api key" in message.lower()


def _google_safety_code(error: dict[str, Any]) -> str | None:
    """Code de sécurité d'une erreur 400 de Google, sinon ``None`` : ``error.code`` en chaîne
    (format de la page Decisions), ou ``error.status`` / ``details[].reason`` (format standard,
    ``error.code`` numérique), sans tenir compte de la casse."""
    candidates = [error.get("code"), error.get("status"), *_google_reasons(error)]
    for value in candidates:
        if isinstance(value, str) and value.lower() in GEMINI_SAFETY_CODES:
            return value.lower()
    return None
