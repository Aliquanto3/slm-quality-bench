"""Items de décision inventés pour les tests (aucune question réelle ni privée)."""

from __future__ import annotations

import copy
from typing import Any

import yaml

SOURCE = "decision-fr"


def choice_question(n: int = 3, *, english: bool = True) -> dict[str, Any]:
    options = []
    for rank in range(n):
        option: dict[str, Any] = {
            "key": ("ABCDEFGHIJKLMNOPQRST" + "UVWXYZ")[rank],
            "label": f"Libellé élu {rank}",
        }
        if english:
            option["label_en"] = f"Label {rank}"
        options.append(option)
    return {
        "type": "choice",
        "instructions": "Choisir la meilleure réponse.",
        "options": options,
        "answer": "B",
    }


def score_question(n: int = 4, *, english: bool = True) -> dict[str, Any]:
    levels = []
    for rank in range(n):
        level: dict[str, Any] = {
            "key": ("123456789X" + "YZ")[rank],
            "label": f"Niveau énergique {rank}",
        }
        if english:
            level["label_en"] = f"Level {rank}"
        levels.append(level)
    return {"type": "score", "instructions": "Noter l'état.", "levels": levels, "answer": "3"}


def noul_question(answer: bool = True) -> dict[str, Any]:
    return {"type": "noul", "instructions": "L'état est-il urgent ?", "answer": answer}


def entry(
    number: int,
    *,
    group: int | None = None,
    decision_type: str = "triage",
    generated: bool = False,
    questions: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Entrée du YAML privé (forme du contrat sans split ni variant)."""
    return {
        "id": f"decision/{SOURCE}/{number:04d}",
        "group": f"{SOURCE}/{group if group is not None else number:04d}",
        "decision_type": decision_type,
        "generated": generated,
        "state": f"Zébulon{number} signale une panne étrange à l'été.",
        "questions": (
            questions
            if questions is not None
            else {"q1": choice_question(), "q2": noul_question(), "q3": score_question()}
        ),
    }


def write_private(root, entries: list[dict[str, Any]], name: str = "decision-fr.yaml") -> None:
    path = root / "private" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(copy.deepcopy(entries), allow_unicode=True), encoding="utf-8")
