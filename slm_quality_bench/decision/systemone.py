"""Moteur ``systemone`` de la piste décision : item ``qb.decision_item/1`` → requête, réponse →
``probabilities`` (contrat § 3, tableau « Correspondance avec les API », relevé le 2026-12-16).

Aucune requête n'est envoyée ici : les corps sont envoyés par ``ollama/client.py`` et
``llamacpp/client.py`` (``systemone(body)``) ou par ``decision/hosted.py`` (Gemini).

Requête, dialecte TypeSafe (Ollama, llama-server) ::

    {"model": "…", "state": "<état>",
     "questions": {"q1": {"type": "choice", "instructions": "…",
                          "criteria": {"Facture": "", "Relance": "…"}},
                   "q2": {"type": "noul", "instructions": "…",
                          "criteria": {"true": "Oui.", "false": "Non."}},
                   "q3": {"type": "score", "instructions": "…",
                          "criteria": ["Faible", "Moyen", "Fort"]}}}

Dialecte Gemini : ``input`` au lieu de ``state`` ; ``criteria`` de ``noul`` en
``true_description`` / ``false_description``. ``instructions`` est toujours envoyé.

Lecture : ``answers`` doit porter exactement les clés de la requête.
- ``noul`` : ``{"noul": p}`` → ``{"true": p, "false": 1 - p}`` ;
- ``choice`` : ``{"probabilities": {libellé: p}}`` → clés ``A``… de l'item (par libellé) ;
- ``score`` : ``{"probabilities": {"0": p, "1": …}}`` → clés de niveau de l'item, par rang.
Un libellé ou un rang absent compte 0 ; un libellé ou un rang inconnu, une valeur hors de
[0, 1] ou une masse nulle rendent la réponse illisible (``DecisionResponseError``, ligne
``error`` : erreur du banc, jamais un échec du modèle). Les probabilités sont renormalisées sur
les clés de la question.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from .items import entries_of

DIALECT_TYPESAFE = "typesafe"
DIALECT_GEMINI = "gemini"
# Libellés des deux issues d'une question ``noul`` (texte fixe, sans donnée de campagne).
NOUL_CRITERIA = {"true": "Oui.", "false": "Non."}
GEMINI_NOUL_CRITERIA = {
    "true_description": NOUL_CRITERIA["true"],
    "false_description": NOUL_CRITERIA["false"],
}
MAX_QUESTIONS = 64  # limite d'Ollama ; un item en porte 8 au plus


class DecisionResponseError(ValueError):
    """Réponse ``/v1/systemone`` illisible : ligne ``error`` (erreur du banc)."""


def question_body(question: Mapping[str, Any], dialect: str) -> dict[str, Any]:
    kind = question["type"]
    body: dict[str, Any] = {"type": kind, "instructions": question["instructions"]}
    if kind == "noul":
        body["criteria"] = dict(
            GEMINI_NOUL_CRITERIA if dialect == DIALECT_GEMINI else NOUL_CRITERIA
        )
    elif kind == "choice":
        body["criteria"] = {
            entry["label"]: entry.get("description", "") for entry in entries_of(question)
        }
    else:  # score : libellés du plus bas au plus haut
        body["criteria"] = [entry["label"] for entry in entries_of(question)]
    return body


def build_body(
    item: Mapping[str, Any], question_ids: Sequence[str], *, model: str, dialect: str
) -> dict[str, Any]:
    """Corps d'une requête : l'état de l'item et ses questions ``question_ids`` (toutes en mode
    ``all``, une seule en mode ``single``)."""
    if not question_ids or len(question_ids) > MAX_QUESTIONS:
        raise ValueError(f"1 à {MAX_QUESTIONS} questions par requête, reçu {len(question_ids)}")
    questions = item["questions"]
    return {
        "model": model,
        "input" if dialect == DIALECT_GEMINI else "state": item["state"],
        "questions": {qid: question_body(questions[qid], dialect) for qid in question_ids},
    }


def body_chars(body: Mapping[str, Any]) -> int:
    """Caractères envoyés (état, consignes, libellés et descriptions) : base de l'estimation
    de coût d'une requête hébergée."""
    text = body.get("input", body.get("state", ""))
    total = len(text)
    for question in body["questions"].values():
        total += len(question["instructions"])
        criteria = question["criteria"]
        if isinstance(criteria, Mapping):
            total += sum(len(str(k)) + len(str(v)) for k, v in criteria.items())
        else:
            total += sum(len(str(label)) for label in criteria)
    return total


def _probability(value: Any, where: str) -> float:
    if (
        not isinstance(value, (int, float))
        or isinstance(value, bool)
        or not math.isfinite(value)
        or not 0 <= value <= 1
    ):
        raise DecisionResponseError(f"{where} : probabilité absente ou hors de [0, 1]")
    return float(value)


def _normalized(masses: dict[str, float], where: str) -> dict[str, float]:
    total = sum(masses.values())
    if total <= 0:
        raise DecisionResponseError(f"{where} : masse nulle sur les clés de la question")
    return {key: value / total for key, value in masses.items()}


def read_answer(question: Mapping[str, Any], answer: Any, qid: str) -> dict[str, float]:
    """``probabilities`` d'une question, sur ses clés (voir la docstring du module)."""
    kind = question["type"]
    if not isinstance(answer, Mapping) or answer.get("type", kind) != kind:
        raise DecisionResponseError(f"{qid} : réponse de type inattendu")
    if kind == "noul":
        p = _probability(answer.get("noul"), f"{qid}.noul")
        return {"true": p, "false": 1.0 - p}
    received = answer.get("probabilities")
    if not isinstance(received, Mapping):
        raise DecisionResponseError(f"{qid} : « probabilities » absent")
    entries = entries_of(question)
    if kind == "choice":
        by_name = {entry["label"]: entry["key"] for entry in entries}
    else:
        by_name = {str(rank): entry["key"] for rank, entry in enumerate(entries)}
    masses = {entry["key"]: 0.0 for entry in entries}
    for name, value in received.items():
        if name not in by_name:
            raise DecisionResponseError(f"{qid} : option inconnue dans la réponse")
        masses[by_name[name]] = _probability(value, f"{qid}.probabilities")
    return _normalized(masses, qid)


def read_answers(
    payload: Any, item: Mapping[str, Any], question_ids: Sequence[str]
) -> dict[str, dict[str, Any]]:
    """``answers`` d'une ligne ``qb.decision/1`` : ``{qid: {"probabilities", "label_mass"}}``."""
    answers = payload.get("answers") if isinstance(payload, Mapping) else None
    if not isinstance(answers, Mapping):
        raise DecisionResponseError("« answers » absent ou non indexé par question")
    if set(answers) != set(question_ids):
        raise DecisionResponseError("identifiants de réponse inattendus")
    return {
        qid: {
            "probabilities": read_answer(item["questions"][qid], answers[qid], qid),
            "label_mass": None,
        }
        for qid in question_ids
    }


def usage_tokens(payload: Any, dialect: str) -> tuple[int | None, int | None]:
    """Tokens d'entrée et de sortie annoncés (``None`` si absents ou illisibles)."""
    usage = payload.get("usage") if isinstance(payload, Mapping) else None
    names = (
        ("total_input_tokens", "total_output_tokens")
        if dialect == DIALECT_GEMINI
        else ("input_tokens", "output_tokens")
    )

    def count(name: str) -> int | None:
        value = usage.get(name) if isinstance(usage, Mapping) else None
        ok = isinstance(value, int) and not isinstance(value, bool) and value >= 0
        return value if ok else None

    return count(names[0]), count(names[1])


def model_reported(payload: Any) -> str | None:
    value = payload.get("model") if isinstance(payload, Mapping) else None
    return value if isinstance(value, str) and value else None
