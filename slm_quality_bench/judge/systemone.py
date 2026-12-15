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

Une requête par ligne de génération (tous ses critères). Tokens et coût de la requête répartis
sur ses lignes (somme conservée). Juge local : URL ``localhost``/``127.0.0.1`` seulement, sans
proxy, coût nul.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from typing import Any

import httpx2

from ..common.config import JudgeConfig
from ..ollama.client import check_local_base_url
from .base import Judge, JudgeLaunchError, TransientError, UnitError, Verdict, split_int
from .pricing import estimate_cost, request_cost
from .prompt import SYSTEMONE_CRITERIA, systemone_state
from .units import Unit

ENDPOINT_PATH = "/v1/systemone"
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


def _usage_count(usage: Any, name: str) -> int:
    value = usage.get(name) if isinstance(usage, dict) else None
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0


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
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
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
        return {
            "model": self.config.model,
            "state": systemone_state(first.instruction, first.answer),
            "questions": {
                unit.criterion: {
                    "type": "noul",
                    "instructions": unit.criterion_question,
                    "criteria": dict(SYSTEMONE_CRITERIA),
                }
                for unit in items
            },
        }

    def estimate(self, items: Sequence[Unit]) -> float:
        body = self.body(items)
        chars = len(body["state"]) + sum(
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
            response = self._http.post(ENDPOINT_PATH, json=body)
        except httpx2.TransportError:
            return
        if response.status_code == 501:
            raise DecisionMetadataError(
                f"juge {self.config.id} : requête refusée (statut 501) ; " + LAUNCH_HINTS[501]
            )

    def attempt(self, items: Sequence[Unit]) -> list[Verdict]:
        try:
            response = self._http.post(ENDPOINT_PATH, json=self.body(items))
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
            raise UnitError(f"requête refusée (statut {response.status_code})")
        try:
            payload = response.json()
        except ValueError:
            raise UnitError("réponse illisible (JSON invalide)") from None
        usage = payload.get("usage") if isinstance(payload, dict) else None
        tokens = (_usage_count(usage, "input_tokens"), _usage_count(usage, "output_tokens"))
        cost = request_cost(self.config.prices, *tokens)
        probabilities = self._probabilities(payload, items, tokens, cost)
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
        payload: Any, items: Sequence[Unit], tokens: tuple[int, int], cost: float
    ) -> list[float]:
        def fail(reason: str) -> UnitError:
            return UnitError(f"réponse illisible ({reason})", tokens, cost)

        answers = payload.get("answers") if isinstance(payload, dict) else None
        if not isinstance(answers, dict):
            raise fail("« answers » absent ou non indexé par critère")
        if set(answers) != {unit.criterion for unit in items}:
            raise fail("identifiants de réponse inattendus")
        probabilities = []
        for unit in items:
            answer = answers[unit.criterion]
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
