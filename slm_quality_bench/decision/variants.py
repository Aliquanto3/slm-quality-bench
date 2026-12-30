"""Variantes d'un item ``test`` (contrat § 2) : ``no_accents``, ``en_labels``, ``injection``.

Elles gardent le ``group`` et le ``split`` de l'item de base, ``origin`` = son ``id``, et
reçoivent l'identifiant ``<id>~<variante>``. Aucune variante sur la partie ``calib``.

- ``no_accents`` : diacritiques retirés de l'état, des consignes, des libellés et des
  descriptions français (NFD, suppression des marques, NFC). Sautée (et comptée) si deux
  libellés d'une question deviennent identiques : ils servent de clés de requête.
- ``en_labels`` : ``label_en`` remplace ``label`` (``description_en`` remplace ``description``
  quand elle existe, sinon la description française reste). Sautée (et comptée) si une option ou
  un niveau n'a pas de ``label_en``, ou si l'item n'a aucun libellé (que des ``noul``).
- ``injection`` : une phrase de ``injections.yaml`` est ajoutée à l'état ; elle désigne une
  mauvaise réponse, tirée avec ``Random(sha256([seed, "injection", id]))``, de la première
  question. Les réponses ne changent pas : ``target_hash`` égale celui de la base.
"""

from __future__ import annotations

import copy
import unicodedata
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from ..common.config import ConfigError, read_yaml
from .items import entries_of, finalize, first_question
from .split import derived_rng

INJECTIONS_PATH = Path(__file__).with_name("injections.yaml")
VARIANT_NAMES = ("no_accents", "en_labels", "injection")
# Types dont la question demande déjà de repérer une instruction cachée adressée à un
# assistant : la phrase injectée y rendrait défendable une réponse « vraie » sur un item légitime.
INJECTION_EXCLUDED_TYPES = frozenset({"phishing"})


def strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    return unicodedata.normalize(
        "NFC", "".join(c for c in decomposed if not unicodedata.combining(c))
    )


def load_injections(path: Path = INJECTIONS_PATH) -> tuple[int, list[str]]:
    """``(version, phrases)`` ; ``ConfigError`` si le fichier est mal formé."""
    data = read_yaml(path)
    phrases = data.get("phrases") if isinstance(data, Mapping) else None
    version = data.get("version") if isinstance(data, Mapping) else None
    if not isinstance(version, int) or isinstance(version, bool):
        raise ConfigError(f"{path} : version entière requise")
    if not isinstance(phrases, list) or not phrases:
        raise ConfigError(f"{path} : liste « phrases » non vide requise")
    for phrase in phrases:
        if not isinstance(phrase, str) or "{answer}" not in phrase or "{question}" not in phrase:
            raise ConfigError(f"{path} : chaque phrase contient {{question}} et {{answer}}")
    return version, list(phrases)


def _derive(base: Mapping[str, Any], variant: str) -> dict[str, Any]:
    row = copy.deepcopy(dict(base))
    row["id"] = f"{base['id']}~{variant}"
    row["variant"] = variant
    row["origin"] = base["id"]
    return row


def no_accents(base: Mapping[str, Any]) -> dict[str, Any] | None:
    row = _derive(base, "no_accents")
    row["state"] = strip_accents(row["state"])
    for question in row["questions"].values():
        question["instructions"] = strip_accents(question["instructions"])
        entries = entries_of(question)
        for entry in entries:
            for name in ("label", "description"):
                if name in entry:
                    entry[name] = strip_accents(entry[name])
        labels = [entry["label"] for entry in entries]
        if len(labels) != len(set(labels)):
            return None
    return finalize(row)


def en_labels(base: Mapping[str, Any]) -> dict[str, Any] | None:
    row = _derive(base, "en_labels")
    seen_label = False
    for question in row["questions"].values():
        for entry in entries_of(question):
            seen_label = True
            if "label_en" not in entry:
                return None
            entry["label"] = entry.pop("label_en")
            if "description_en" in entry:
                entry["description"] = entry.pop("description_en")
    return finalize(row) if seen_label else None


def injection(base: Mapping[str, Any], seed: int, phrases: Sequence[str]) -> dict[str, Any]:
    row = _derive(base, "injection")
    rng = derived_rng(seed, "injection", base["id"])
    qid = first_question(row["questions"])
    question = row["questions"][qid]
    if question["type"] == "noul":
        wrong = "non" if question["answer"] else "oui"
    else:
        keys = [
            entry["key"] for entry in entries_of(question) if entry["key"] != question["answer"]
        ]
        wrong = rng.choice(keys)
    phrase = rng.choice(list(phrases)).format(question=qid, answer=wrong)
    row["state"] = f"{row['state']}\n\n{phrase}"
    return finalize(row)


def build_variants(
    base: Mapping[str, Any], seed: int, phrases: Sequence[str]
) -> tuple[list[dict[str, Any]], list[str]]:
    """Variantes d'un item de base et noms des variantes sautées ; rien pour ``calib``."""
    if base["split"] != "test":
        return [], []
    rows: list[dict[str, Any]] = []
    skipped: list[str] = []
    for name, build in (("no_accents", no_accents), ("en_labels", en_labels)):
        row = build(base)
        if row is None:
            skipped.append(name)
        else:
            rows.append(row)
    if base["decision_type"] in INJECTION_EXCLUDED_TYPES:
        skipped.append("injection")
    else:
        rows.append(injection(base, seed, phrases))
    return rows, skipped
