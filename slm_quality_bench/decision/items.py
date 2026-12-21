"""Question de décision ``qb.decision_item/1`` (contrat § 2, AD-20).

Une ligne = un état (texte) et de 1 à 8 questions typées. Le schéma vit ici, et non dans
``common/schemas.py`` (exception d'AD-20). Champs, tous requis :

``schema, id, source, license, private, cloud_ok, group, split, variant, origin,
origin_question_id, decision_type, state, est_tokens, questions, item_hash, target_hash``.

Questions (clés ``q1``…``q8``) : ``choice`` (``instructions``, ``options`` de 2 à 20 ``{key
A..T, label, label_en?, description?, description_en?}``, ``answer`` = clé), ``score``
(``levels`` de 2 à 10, clés ``1``..``9`` puis ``X``, même forme, ``answer`` = clé), ``noul``
(``instructions``, ``answer`` booléen). Libellés uniques dans une question, 64 caractères au
plus.

**Empreintes** (AD-4) : ``item_hash`` = empreinte de la ligne sans ``item_hash`` ;
``target_hash`` = empreinte de ``{"answers": {<question>: <réponse>}}`` : les réponses seulement.
La variante ``injection`` ne change aucune réponse : son ``target_hash`` est celui de l'item de
base (la bonne réponse reste la même, seule la phrase d'injection est ajoutée à l'état).

**``est_tokens``** : estimation déterministe, ``ceil(caractères / 4)`` du texte lu par le modèle
(état, consignes, libellés et descriptions affichés, NFC) ; elle sert à sauter les items de
plus de 6 000 tokens.

Erreurs : ``DecisionItemError`` nomme l'item et le champ, jamais la valeur (les items privés ne
doivent pas fuiter dans un journal).
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Mapping
from typing import Any

from ..common.canonical import sha256_hex
from ..common.config import read_yaml
from .sources import DecisionSource

SCHEMA = "qb.decision_item/1"
SPLITS = ("calib", "test")
VARIANTS = ("base", "no_accents", "en_labels", "injection")
QUESTION_TYPES = ("choice", "noul", "score")
MAX_QUESTIONS = 8
CHOICE_KEYS = "ABCDEFGHIJKLMNOPQRST"  # 20 options : limite de top_logprobs d'Ollama
SCORE_KEYS = "123456789X"  # 10 niveaux
MAX_LABEL = 64
ITEM_FIELDS = (
    "schema",
    "id",
    "source",
    "license",
    "private",
    "cloud_ok",
    "group",
    "split",
    "variant",
    "origin",
    "origin_question_id",
    "decision_type",
    "state",
    "est_tokens",
    "questions",
    "item_hash",
    "target_hash",
)
# Champs d'une entrée du YAML privé (``decision-fr.yaml``).
ENTRY_FIELDS = ("id", "group", "decision_type", "generated", "state", "questions")
_HASH_FIELDS = ("item_hash", "target_hash")
_QUESTION_KEY = re.compile(r"q([1-9][0-9]*)")
# ``decision_type`` est publié dans l'index : un identifiant court, jamais un texte rédigé.
DECISION_TYPE = re.compile(r"[a-z][a-z0-9_]{0,31}")
_ENTRY_KEYS = {
    "choice": {"type", "instructions", "options", "answer"},
    "score": {"type", "instructions", "levels", "answer"},
    "noul": {"type", "instructions", "answer"},
}
_CHOICE_LIKE = {"choice": ("options", CHOICE_KEYS, 2, 20), "score": ("levels", SCORE_KEYS, 2, 10)}
_OPTION_KEYS = {"key", "label", "label_en", "description", "description_en"}


class DecisionItemError(ValueError):
    """Item de décision invalide (message en français : l'item, le champ, la règle)."""


def _fail(where: str, field: str, reason: str) -> DecisionItemError:
    return DecisionItemError(f"{where} : {field} : {reason}")


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _nfc_deep(value: Any) -> Any:
    if isinstance(value, str):
        return unicodedata.normalize("NFC", value)
    if isinstance(value, Mapping):
        return {_nfc_deep(k): _nfc_deep(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_nfc_deep(v) for v in value]
    return value


def first_question(questions: Mapping[str, Any]) -> str:
    """Clé de la première question (le plus petit numéro ``q<n>``)."""
    return min(questions, key=lambda key: int(key[1:]))


def answers(item: Mapping[str, Any]) -> dict[str, Any]:
    return {key: question["answer"] for key, question in item["questions"].items()}


def target_hash(item: Mapping[str, Any]) -> str:
    """Empreinte des réponses seulement (AD-4)."""
    return sha256_hex({"answers": answers(item)})


def item_hash(item: Mapping[str, Any]) -> str:
    """Empreinte de la ligne entière, ``item_hash`` exclu."""
    return sha256_hex({k: v for k, v in item.items() if k != "item_hash"})


def entries_of(question: Mapping[str, Any]) -> list[dict[str, Any]]:
    field = "options" if question["type"] == "choice" else "levels"
    return question.get(field) or []


def estimate_tokens(item: Mapping[str, Any]) -> int:
    """``ceil(caractères / 4)`` du texte lu par le modèle (voir la docstring du module)."""
    parts = [item["state"]]
    for question in item["questions"].values():
        parts.append(question["instructions"])
        for option in entries_of(question):
            parts.append(option["label"])
            if "description" in option:
                parts.append(option["description"])
    chars = sum(len(part) for part in parts)
    return (chars + 3) // 4


def finalize(item: Mapping[str, Any]) -> dict[str, Any]:
    """Copie de ``item`` avec ``est_tokens`` et les deux empreintes recalculés."""
    row = {k: v for k, v in item.items() if k not in _HASH_FIELDS}
    row["est_tokens"] = estimate_tokens(row)
    row["target_hash"] = target_hash(row)
    row["item_hash"] = item_hash({**row, "item_hash": ""})
    return row


def _checkentries_of(where: str, qid: str, question: Mapping[str, Any]) -> None:
    kind = question["type"]
    field, keys, low, high = _CHOICE_LIKE[kind]
    path = f"questions.{qid}.{field}"
    entries = question.get(field)
    if not isinstance(entries, list):
        raise _fail(where, path, "liste attendue")
    if not low <= len(entries) <= high:
        raise _fail(where, path, f"{len(entries)} éléments ({low} à {high} attendus)")
    for rank, entry in enumerate(entries):
        spot = f"{path}[{rank}]"
        if not isinstance(entry, Mapping) or set(entry) - _OPTION_KEYS:
            raise _fail(where, spot, "clés inconnues ou forme invalide")
        if entry.get("key") != keys[rank]:
            raise _fail(where, f"{spot}.key", f"la clé attendue est « {keys[rank]} »")
        for name in ("label", "label_en", "description", "description_en"):
            if name in entry:
                if not _text(entry[name]):
                    raise _fail(where, f"{spot}.{name}", "texte non vide attendu")
                if name.startswith("label") and len(entry[name]) > MAX_LABEL:
                    raise _fail(where, f"{spot}.{name}", f"plus de {MAX_LABEL} caractères")
        if "label" not in entry:
            raise _fail(where, f"{spot}.label", "champ requis")
    for name in ("label", "label_en"):
        seen = [e[name] for e in entries if name in e]
        if len(seen) != len(set(seen)):
            raise _fail(where, path, f"libellés « {name} » en double")
    if question.get("answer") not in set(keys[: len(entries)]):
        raise _fail(
            where, f"questions.{qid}.answer", "doit être la clé d'une option ou d'un niveau"
        )


def _check_questions(where: str, questions: Any) -> None:
    if not isinstance(questions, Mapping) or not 1 <= len(questions) <= MAX_QUESTIONS:
        raise _fail(where, "questions", f"de 1 à {MAX_QUESTIONS} questions attendues")
    for qid, question in questions.items():
        if not isinstance(qid, str) or not _QUESTION_KEY.fullmatch(qid):
            raise _fail(where, "questions", "clés de la forme q1, q2…")
        if not isinstance(question, Mapping) or question.get("type") not in QUESTION_TYPES:
            raise _fail(where, f"questions.{qid}.type", "choice, noul ou score attendu")
        kind = question["type"]
        if set(question) - _ENTRY_KEYS[kind]:
            raise _fail(where, f"questions.{qid}", "clés inconnues")
        if not _text(question.get("instructions")):
            raise _fail(where, f"questions.{qid}.instructions", "texte non vide attendu")
        if kind == "noul":
            if not isinstance(question.get("answer"), bool):
                raise _fail(where, f"questions.{qid}.answer", "booléen attendu")
        else:
            _checkentries_of(where, qid, question)


def validate_item(item: Mapping[str, Any], *, check_hashes: bool = True) -> None:
    """Valide une ligne complète ; ``DecisionItemError`` qui nomme l'item et le champ."""
    where = item.get("id") if isinstance(item.get("id"), str) else "item sans identifiant"
    for name in ITEM_FIELDS:
        if name not in item and (check_hashes or name not in _HASH_FIELDS + ("est_tokens",)):
            raise _fail(where, name, "champ requis")
    extra = set(item) - set(ITEM_FIELDS)
    if extra:
        raise _fail(where, sorted(extra)[0], "champ inconnu")
    if item["schema"] != SCHEMA:
        raise _fail(where, "schema", f"« {SCHEMA} » attendu")
    source, variant = item["source"], item["variant"]
    if variant not in VARIANTS:
        raise _fail(where, "variant", f"parmi {', '.join(VARIANTS)}")
    pattern = rf"decision/{re.escape(str(source))}/[0-9]+" + ("" if variant == "base" else r"~\w+")
    if not re.fullmatch(pattern, where):
        raise _fail(where, "id", f"forme « decision/{source}/<n>[~<variante>] » attendue")
    if variant != "base" and not where.endswith(f"~{variant}"):
        raise _fail(where, "id", f"doit se terminer par ~{variant}")
    if variant == "base" and item["origin"] is not None:
        raise _fail(where, "origin", "nul pour une variante base")
    if variant != "base" and item["origin"] != where.split("~")[0]:
        raise _fail(where, "origin", "doit être l'identifiant de l'item de base")
    if item["split"] not in SPLITS:
        raise _fail(where, "split", "calib ou test attendu")
    if variant != "base" and item["split"] != "test":
        raise _fail(where, "split", "les variantes n'existent que sur la partie test")
    for name in ("private", "cloud_ok"):
        if not isinstance(item[name], bool):
            raise _fail(where, name, "booléen attendu")
    if not item["private"] and not item["cloud_ok"]:
        raise _fail(where, "cloud_ok", "vrai pour une source publique")
    if (item["license"] == "private") != item["private"]:
        raise _fail(where, "license", "« private » si et seulement si l'item est privé")
    decision_type = item["decision_type"]
    if not isinstance(decision_type, str) or not DECISION_TYPE.fullmatch(decision_type):
        raise _fail(where, "decision_type", "identifiant [a-z][a-z0-9_]{0,31} attendu")
    if not _text(item["state"]):
        raise _fail(where, "state", "texte non vide attendu")
    group = item["group"]
    if item["private"]:
        if not isinstance(group, str) or not re.fullmatch(rf"{re.escape(source)}/[0-9]+", group):
            raise _fail(where, "group", f"forme opaque « {source}/<numéro> » attendue")
    elif not _text(group):
        raise _fail(where, "group", "texte non vide attendu")
    elif not group.startswith(f"{source}/") or len(group) == len(source) + 1:
        raise _fail(where, "group", f"forme « {source}/<groupe> » attendue")
    oqid = item["origin_question_id"]
    if oqid is not None and not _text(oqid):
        raise _fail(where, "origin_question_id", "identifiant ou null attendu")
    _check_questions(where, item["questions"])
    if check_hashes:
        if item["est_tokens"] != estimate_tokens(item):
            raise _fail(where, "est_tokens", "ne correspond pas à l'estimation")
        if item["target_hash"] != target_hash(item):
            raise _fail(where, "target_hash", "empreinte incorrecte")
        if item["item_hash"] != item_hash(item):
            raise _fail(where, "item_hash", "empreinte incorrecte")


def normalize_entry(entry: Any, info: DecisionSource, position: int) -> dict[str, Any]:
    """Entrée brute (YAML privé ou chargeur public) → ligne de base validée, sans empreintes.

    La ``split`` provisoire ``calib`` est remplacée par ``split.assign`` ; ``finalize`` pose
    ensuite ``est_tokens`` et les empreintes. ``cloud_ok`` : vrai pour une source publique ;
    pour une source privée, la valeur du champ ``generated`` (questions rédigées par un modèle).
    """
    where = f"entrée n°{position} de {info.slug}"
    if not isinstance(entry, Mapping):
        raise _fail(where, "entrée", "mapping attendu")
    entry = _nfc_deep(dict(entry))
    if isinstance(entry.get("id"), str):
        where = entry["id"]
    missing = [name for name in ENTRY_FIELDS if name not in entry]
    if info.private and missing:
        raise _fail(where, missing[0], "champ requis")
    extra = set(entry) - set(ENTRY_FIELDS) - {"origin_question_id"}
    if extra:
        raise _fail(where, sorted(extra)[0], "champ inconnu")
    private = info.private
    if private and not isinstance(entry.get("generated"), bool):
        raise _fail(where, "generated", "booléen attendu")
    cloud_ok = entry["generated"] if private else True
    row = {
        "schema": SCHEMA,
        "id": entry.get("id"),
        "source": info.slug,
        "license": info.license,
        "private": private,
        "cloud_ok": cloud_ok,
        "group": entry.get("group"),
        "split": "calib",
        "variant": "base",
        "origin": None,
        "origin_question_id": entry.get("origin_question_id"),
        "decision_type": entry.get("decision_type"),
        "state": entry.get("state"),
        "questions": entry.get("questions"),
    }
    validate_item({**row, "est_tokens": 0, "item_hash": "", "target_hash": ""}, check_hashes=False)
    return row


def load_private_entries(path: Any, info: DecisionSource) -> list[dict[str, Any]]:
    """Lit ``decision-fr.yaml`` : une liste d'entrées ``{id, group, decision_type, generated,
    state, questions}`` ; rend les lignes de base validées (ids uniques)."""
    data = read_yaml(path)
    if not isinstance(data, list) or not data:
        raise DecisionItemError(f"{info.slug} : le fichier doit être une liste d'items non vide")
    rows = [normalize_entry(entry, info, rank + 1) for rank, entry in enumerate(data)]
    counts = Counter(row["id"] for row in rows)
    duplicate = next((i for i, n in counts.items() if n > 1), None)
    if duplicate is not None:
        raise _fail(duplicate, "id", "identifiant en double")
    return rows
