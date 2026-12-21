"""Gabarits de prompt du juge et leur empreinte (``prompt_template_hash``, AD-8, AD-16).

- Consigne = messages de la question, rendus ``rôle : contenu`` et séparés par une ligne vide.
- Réponse jugée = contenu verbatim du dernier message ``assistant`` de ``output``, sans
  extraction ni nettoyage (``grading/answer.py`` n'est pas importable depuis ``judge/``).
- Juges LLM (Haiku, MiMo) : une requête par critère, verdict JSON ``{"verdict": booléen}``.
- Contrat ``/v1/systemone`` (Winnow, Decider) : une requête par réponse ; ``state`` = système,
  ligne vide, consigne et réponse ; un critère par question ``noul`` indexée par son id, avec
  ses ``instructions`` et les deux ``criteria`` constants ci-dessous.

Les gabarits sont des ``string.Template`` : seul le gabarit est analysé, jamais le texte
substitué (un ``$`` ou une accolade dans une réponse ne change rien).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from string import Template
from typing import Any

from ..common.canonical import sha256_hex

VERDICT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"verdict": {"type": "boolean"}},
    "required": ["verdict"],
    "additionalProperties": False,
}

LLM_SYSTEM = (
    "Tu es un évaluateur rigoureux de textes rédigés en français. On te donne une consigne de "
    "rédaction, la réponse d'un modèle à cette consigne et un critère formulé en question "
    "fermée. Décide si la réponse, telle qu'elle est écrite, satisfait ce seul critère. "
    'Réponds uniquement par un objet JSON : {"verdict": true} si le critère est satisfait, '
    '{"verdict": false} sinon, sans autre texte.'
)
LLM_USER = Template(
    "## Consigne\n\n$instruction\n\n"
    "## Réponse à évaluer\n\n$answer\n\n"
    "## Critère\n\n$criterion\n\n"
    'La réponse satisfait-elle ce critère ? Réponds par {"verdict": true} ou '
    '{"verdict": false}.'
)
RATIONALE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"verdict": {"type": "boolean"}, "rationale": {"type": "string"}},
    "required": ["verdict", "rationale"],
    "additionalProperties": False,
}

# Juge à justification (story H) : même consigne que LLM_SYSTEM, seul le format change.
LLM_RATIONALE_SYSTEM = (
    "Tu es un évaluateur rigoureux de textes rédigés en français. On te donne une consigne de "
    "rédaction, la réponse d'un modèle à cette consigne et un critère formulé en question "
    "fermée. Décide si la réponse, telle qu'elle est écrite, satisfait ce seul critère. "
    'Réponds uniquement par un objet JSON : {"verdict": true, "rationale": "…"} si le critère '
    'est satisfait, {"verdict": false, "rationale": "…"} sinon, sans autre texte. '
    "La clé « rationale » est une justification en français, de deux à quatre phrases, qui cite "
    "ce qui, dans la réponse, satisfait ou non le critère."
)
LLM_RATIONALE_USER = Template(
    "## Consigne\n\n$instruction\n\n"
    "## Réponse à évaluer\n\n$answer\n\n"
    "## Critère\n\n$criterion\n\n"
    'La réponse satisfait-elle ce critère ? Réponds par {"verdict": …, "rationale": "…"}.'
)
SYSTEMONE_SYSTEM = (
    "Tu évalues la réponse d'un modèle à une consigne de rédaction en français. Chaque "
    "question porte sur la réponse telle qu'elle est écrite."
)
SYSTEMONE_CRITERIA = {
    "true": "La réponse satisfait ce critère.",
    "false": "La réponse ne satisfait pas ce critère.",
}
# Dialecte Gemini (API Decisions de Google) : mêmes phrases, autres noms de clés.
GEMINI_CRITERIA = {
    "true_description": SYSTEMONE_CRITERIA["true"],
    "false_description": SYSTEMONE_CRITERIA["false"],
}
SYSTEMONE_USER = Template("## Consigne\n\n$instruction\n\n## Réponse à évaluer\n\n$answer")


def render_instruction(messages: Sequence[Mapping[str, Any]]) -> str:
    """Consigne : messages de la question rendus ``rôle : contenu``."""
    return "\n\n".join(f"{message['role']} : {message['content']}" for message in messages)


def final_answer(output: Sequence[Mapping[str, Any]]) -> str:
    """Contenu verbatim du dernier message ``assistant`` (chaîne vide s'il n'y en a aucun)."""
    for message in reversed(output):
        if message.get("role") == "assistant":
            return str(message.get("content") or "")
    return ""


def llm_user(instruction: str, answer: str, criterion: str) -> str:
    return LLM_USER.substitute(instruction=instruction, answer=answer, criterion=criterion)


def llm_rationale_user(instruction: str, answer: str, criterion: str) -> str:
    return LLM_RATIONALE_USER.substitute(
        instruction=instruction, answer=answer, criterion=criterion
    )


def systemone_user(instruction: str, answer: str) -> str:
    return SYSTEMONE_USER.substitute(instruction=instruction, answer=answer)


def systemone_state(instruction: str, answer: str) -> str:
    """Champ ``state`` : message système, ligne vide, puis consigne et réponse à évaluer."""
    return f"{SYSTEMONE_SYSTEM}\n\n{systemone_user(instruction, answer)}"


def prompt_template_hash(kind: str, api: str = "typesafe", rationale: bool = False) -> str:
    """Empreinte des gabarits qu'emploie un juge de ce ``kind`` (consignée dans le manifeste) ;
    ``api: gemini`` (juge ``systemone``) a la sienne : ``input`` et clés de critères différents ;
    ``rationale`` (juge à justification) aussi ; faux, l'empreinte est inchangée."""
    if kind == "systemone":
        templates: dict[str, Any] = {
            "state": "system, blank line, user",
            "system": SYSTEMONE_SYSTEM,
            "user": SYSTEMONE_USER.template,
            "question_type": "noul",
            "criteria": SYSTEMONE_CRITERIA,
            "instruction": "role : content, joined by blank lines",
        }
        if api == "gemini":
            templates["state"] = "input: system, blank line, user"
            templates["criteria"] = GEMINI_CRITERIA
    elif rationale:
        templates = {
            "system": LLM_RATIONALE_SYSTEM,
            "user": LLM_RATIONALE_USER.template,
            "verdict_schema": RATIONALE_SCHEMA,
            "instruction": "role : content, joined by blank lines",
        }
    else:
        templates = {
            "system": LLM_SYSTEM,
            "user": LLM_USER.template,
            "verdict_schema": VERDICT_SCHEMA,
            "instruction": "role : content, joined by blank lines",
        }
    return sha256_hex({"kind": kind, "templates": templates})
