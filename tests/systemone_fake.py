"""Route ``POST /v1/systemone`` de la piste décision, partagée par les faux serveurs
(``ollama_fake.py``, ``llamacpp_fake.py``) : validation de la forme du contrat (§ 3, tableau
« Correspondance avec les API ») et réponses par défaut. Aucun réseau."""

from __future__ import annotations

from typing import Any

MAX_OLLAMA_QUESTIONS = 64
NOUL_P = 0.75
CHOICE_TOP = 0.6  # premier libellé reçu ; le reste se partage 0,4
SCORE_TOP = 0.7  # dernier niveau ; le reste se partage 0,3


# ``top_logprobs`` du premier jeton rendu par défaut aux requêtes de probabilités d'options
# (story 3b) : masse 0,995 sur A et B, le reste sur un jeton qui n'est pas une option.
DEFAULT_TOP_LOGPROBS = [(" A", -0.1), (" B", -2.4), ("Le", -3.0)]


def decision_rejection(body: Any, *, max_questions: int | None = None) -> str | None:
    """Motif de refus (422) d'une requête hors du contrat ``/v1/systemone``, sinon ``None``."""
    if not isinstance(body, dict):
        return "corps non objet"
    if not isinstance(body.get("model"), str) or not body["model"]:
        return "« model » absent"
    if not isinstance(body.get("state"), str) or not body["state"]:
        return "« state » absent ou vide"
    questions = body.get("questions")
    if not isinstance(questions, dict) or not questions:
        return "« questions » doit être un objet indexé par nom"
    if max_questions is not None and len(questions) > max_questions:
        return f"{max_questions} questions au plus par requête"
    for name, question in questions.items():
        if not isinstance(question, dict):
            return f"question {name} : objet attendu"
        instructions = question.get("instructions")
        if not isinstance(instructions, str) or not instructions:
            return f"question {name} : « instructions » obligatoire"
        criteria = question.get("criteria")
        kind = question.get("type")
        if kind == "noul":
            if not isinstance(criteria, dict) or set(criteria) != {"true", "false"}:
                return f"question {name} : criteria {{true, false}} attendu"
        elif kind == "choice":
            if not isinstance(criteria, dict) or len(criteria) < 2:
                return f"question {name} : criteria objet libellé → description attendu"
            if not all(isinstance(v, str) for v in criteria.values()):
                return f"question {name} : descriptions en texte attendues"
        elif kind == "score":
            if not isinstance(criteria, list) or len(criteria) < 2:
                return f"question {name} : criteria tableau de libellés attendu"
        else:
            return f"question {name} : type inconnu"
    return None


def decision_answers(body: dict[str, Any], *, model: str = "fake-decider") -> dict[str, Any]:
    """Réponse par défaut : ``noul`` 0,75 ; ``choice`` 0,6 au premier libellé ; ``score`` 0,7
    au dernier niveau."""
    answers: dict[str, Any] = {}
    for name, question in body["questions"].items():
        kind = question["type"]
        if kind == "noul":
            answers[name] = {"type": "noul", "noul": NOUL_P}
            continue
        labels = (
            list(question["criteria"])
            if kind == "choice"
            else [str(rank) for rank in range(len(question["criteria"]))]
        )
        top = labels[0] if kind == "choice" else labels[-1]
        share = (1 - (CHOICE_TOP if kind == "choice" else SCORE_TOP)) / (len(labels) - 1)
        answers[name] = {
            "type": kind,
            "probabilities": {
                label: (CHOICE_TOP if kind == "choice" else SCORE_TOP) if label == top else share
                for label in labels
            },
        }
    return {"model": model, "answers": answers, "usage": {"input_tokens": 120, "output_tokens": 0}}
