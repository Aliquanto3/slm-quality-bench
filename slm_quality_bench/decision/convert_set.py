"""Conversion des questions fermées françaises de set-v3 en items de décision (story 4b).

Lecture seule de ``$QUALITY_BENCH_DATA/sets/set-v3/questions.jsonl`` (jamais écrit). Trois
sources de décision, chacune avec son chargeur (``decision/sources.py``) :

- ``oneruler-fr-decision`` (publique, MIT) : ``oneruler-fr-niah`` et ``oneruler-fr-none`` →
  ``noul`` « La réponse à la question figure-t-elle dans le texte ? » (vrai pour ``niah``, faux
  pour ``none``), ``decision_type`` ``abstention`` ;
- ``abstention-fr-decision`` (privée, ``cloud_ok`` faux) : ``abstention-fr`` → ``noul`` « Le
  texte fourni permet-il de répondre ? ». Le correcteur d'origine n'attend que le marqueur
  d'abstention : toutes les réponses sont donc « non », ce que le journal signale ;
- ``tools-fr-decision`` (privée, ``cloud_ok`` faux) : ``tools-fr`` → ``choice`` « Quel outil
  appeler en premier ? » parmi les outils déclarés (au plus 20), ``decision_type`` ``tool_choice``.

L'état est le texte des messages de la question. ``origin_question_id`` = l'identifiant
``qb.question/1`` de set-v3. Un item de plus de ``MAX_EST_TOKENS`` tokens estimés (les modèles de
décision tournent à 8 192 de contexte) est sauté et compté, comme toute question non convertible
(raison dans le manifeste, ``items_skipped``). Le numéro d'item est le rang de la question
d'origine parmi toutes celles de la source de décision : un item sauté ne décale pas les autres.
"""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ..common import paths
from ..common.canonical import sha256_bytes
from ..common.jsonl import read_jsonl
from .items import estimate_tokens
from .sources import DecisionSource, LoadedSource, SourceFilesMissingError, register_source

logger = logging.getLogger(__name__)

SET_ID = "set-v3"
MAX_EST_TOKENS = 6000
MAX_TOOLS = 20
MAX_LABEL = 64
KEYS = "ABCDEFGHIJKLMNOPQRST"

SKIP_TOO_LONG = "plus_de_6000_tokens"
SKIP_NO_MESSAGE = "sans_message"
SKIP_TOO_MANY_TOOLS = "plus_de_20_outils"
SKIP_FEW_TOOLS = "moins_de_2_outils"
SKIP_BAD_TOOL = "outil_illisible"
SKIP_LONG_LABEL = "libelle_trop_long"
SKIP_DUPLICATE = "libelles_doubles"
SKIP_NO_ANSWER = "reponse_hors_outils"


@dataclass(frozen=True)
class Conversion:
    slug: str
    origins: tuple[str, ...]  # sources set-v3 converties
    decision_type: str
    license: str
    private: bool
    kind: str  # « noul » ou « tools »


CONVERSIONS = (
    Conversion(
        "oneruler-fr-decision",
        ("oneruler-fr-niah", "oneruler-fr-none"),
        "abstention",
        "MIT",
        False,
        "noul",
    ),
    Conversion("abstention-fr-decision", ("abstention-fr",), "abstention", "private", True, "noul"),
    Conversion("tools-fr-decision", ("tools-fr",), "tool_choice", "private", True, "tools"),
)
_NOUL_INSTRUCTIONS = {
    "oneruler-fr-niah": "La réponse à la question figure-t-elle dans le texte ?",
    "oneruler-fr-none": "La réponse à la question figure-t-elle dans le texte ?",
    "abstention-fr": "Le texte fourni permet-il de répondre ?",
}
# Réponse « vrai » des sources converties en ``noul`` : ``niah`` cache la réponse dans le texte ;
# ``none`` et ``abstention-fr`` n'ont pas de réponse (le correcteur attend « aucun » ou le marqueur).
_NOUL_ANSWERS = {"oneruler-fr-niah": True, "oneruler-fr-none": False, "abstention-fr": False}
TOOLS_INSTRUCTIONS = "Quel outil appeler en premier ?"


def state_of(question: Mapping[str, Any]) -> str:
    return "\n\n".join(
        message["content"].strip() for message in question["messages"] if message.get("content")
    ).strip()


def _tool(tool: Any) -> tuple[str, str] | None:
    function = tool.get("function", tool) if isinstance(tool, Mapping) else None
    name = function.get("name") if isinstance(function, Mapping) else None
    if not isinstance(name, str) or not name.strip():
        return None
    description = function.get("description")
    return name, description.strip() if isinstance(description, str) else ""


def _first_called(target: Any) -> str | None:
    """Nom du premier outil appelé par la cible BFCL (``[{nom: {arguments}}, ...]``)."""
    if isinstance(target, list) and target and isinstance(target[0], Mapping) and target[0]:
        return next(iter(target[0]))
    return None


def _same_name(a: str, b: str) -> bool:
    return a.replace(".", "_") == b.replace(".", "_")


def tools_questions(question: Mapping[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    """``({q1: choice}, None)`` ou ``(None, raison)``."""
    tools = [_tool(tool) for tool in question.get("tools") or ()]
    if any(tool is None for tool in tools):
        return None, SKIP_BAD_TOOL
    if len(tools) > MAX_TOOLS:
        return None, SKIP_TOO_MANY_TOOLS
    if len(tools) < 2:
        return None, SKIP_FEW_TOOLS
    names = [name for name, _ in tools]
    if any(len(name) > MAX_LABEL for name in names):
        return None, SKIP_LONG_LABEL
    if len(set(names)) != len(names):
        return None, SKIP_DUPLICATE
    called = _first_called(question.get("target"))
    matches = [rank for rank, name in enumerate(names) if called and _same_name(name, called)]
    if len(matches) != 1:
        return None, SKIP_NO_ANSWER
    options = []
    for rank, (name, description) in enumerate(tools):
        option: dict[str, Any] = {"key": KEYS[rank], "label": name}
        if description:
            option["description"] = description
        options.append(option)
    return {
        "q1": {
            "type": "choice",
            "instructions": TOOLS_INSTRUCTIONS,
            "options": options,
            "answer": KEYS[matches[0]],
        }
    }, None


def convert_question(
    conversion: Conversion, question: Mapping[str, Any], number: int
) -> tuple[dict[str, Any] | None, str | None]:
    """Entrée brute (forme d'une entrée du YAML privé) ou raison du saut."""
    state = state_of(question)
    if not state:
        return None, SKIP_NO_MESSAGE
    if conversion.kind == "noul":
        source = question["source"]
        questions = {
            "q1": {
                "type": "noul",
                "instructions": _NOUL_INSTRUCTIONS[source],
                "answer": _NOUL_ANSWERS[source],
            }
        }
    else:
        questions, reason = tools_questions(question)
        if questions is None:
            return None, reason
    entry = {
        "id": f"decision/{conversion.slug}/{number:04d}",
        "group": f"{conversion.slug}/{number:04d}",
        "decision_type": conversion.decision_type,
        "state": state,
        "questions": questions,
        "origin_question_id": question["id"],
    }
    if conversion.private:
        entry["generated"] = False  # question privée reprise de set-v3 : jamais envoyée au cloud
    if estimate_tokens(entry) > MAX_EST_TOKENS:
        return None, SKIP_TOO_LONG
    return entry, None


def convert_questions(
    conversion: Conversion, questions: Sequence[Mapping[str, Any]]
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Conversion pure : entrées valides et comptes des questions sautées par raison."""
    origin = sorted(
        (q for q in questions if q["source"] in conversion.origins), key=lambda q: q["id"]
    )
    items: list[dict[str, Any]] = []
    skipped: Counter = Counter()
    for number, question in enumerate(origin, 1):
        entry, reason = convert_question(conversion, question, number)
        if entry is None:
            skipped[reason] += 1
        else:
            items.append(entry)
    return items, dict(sorted(skipped.items()))


def _report(conversion: Conversion, items: list[dict[str, Any]], skipped: Mapping[str, int]):
    logger.info(
        "%s : %d items convertis de set-v3, sautés %s",
        conversion.slug,
        len(items),
        dict(skipped) or "aucun",
    )
    if conversion.kind == "noul" and items:
        answers = {item["questions"]["q1"]["answer"] for item in items}
        if len(answers) == 1:
            logger.warning(
                "%s : toutes les réponses (%d) tombent du même côté (%s) ; la source ne mesure "
                "pas l'abstention, seulement la reconnaissance d'un seul cas",
                conversion.slug,
                len(items),
                "oui" if answers == {True} else "non",
            )


def load_conversion(conversion: Conversion, set_id: str = SET_ID):
    """Chargeur d'une conversion : set-v3 lu, items et comptes rendus."""

    def loader(entry: Mapping[str, Any]) -> LoadedSource:
        del entry  # toutes les conversions admissibles sont rendues
        path = paths.set_questions_path(set_id)
        if not path.is_file():
            raise SourceFilesMissingError(
                f"jeu {set_id} absent : {path} (le construire avec `build-set --set {set_id}`)"
            )
        items, skipped = convert_questions(conversion, read_jsonl(path))
        _report(conversion, items, skipped)
        inputs: list[dict[str, str]] = []
        digests: dict[str, str] = {}
        if conversion.private:
            digests[f"{set_id}/questions.jsonl"] = sha256_bytes(path.read_bytes())
        else:
            manifest = paths.set_manifest_path(set_id)
            if manifest.is_file():
                inputs.append(
                    {
                        "source": conversion.slug,
                        "kind": "set_manifest",
                        "path": f"benchmarks/quality/sets/{set_id}/manifest.json",
                        "sha256": sha256_bytes(manifest.read_bytes().replace(b"\r\n", b"\n")),
                    }
                )
        return LoadedSource(items, inputs, skipped, digests)

    return loader


for _conversion in CONVERSIONS:
    register_source(
        DecisionSource(
            slug=_conversion.slug,
            license=_conversion.license,
            private=_conversion.private,
            cloud_ok=not _conversion.private,
            producer="decision/convert_set.py",
            contamination="unknown",
        ),
        load_conversion(_conversion),
    )
