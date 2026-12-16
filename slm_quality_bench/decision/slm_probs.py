"""Moteur ``slm_probs`` de la piste décision (story 3b, contrat § 3) : un SLM répond en un seul
jeton, et on lit la probabilité de chaque option au lieu d'échantillonner du texte.

Aucune requête n'est envoyée ici : ``ollama/client.py`` et ``llamacpp/client.py`` rendent les
``top_logprobs`` du premier jeton (``option_logprobs``).

**Prompt** (``prompts/slm_fr.txt``, haché dans le manifeste : ``slm_prompt_hash``) : un seul message
``user`` en deux parties, séparées par la ligne ``=== QUESTION ===``.
- *préfixe* : consigne commune et état (``{state}``) ; identique octet pour octet pour toutes les
  questions d'un item, afin que le cache de préfixe du serveur joue (mode ``all``) ;
- *question* : ``{instructions}``, puis les options (``A) libellé``, plus `` — description`` si
  l'option en porte une), puis « Réponds par la seule lettre de l'option. ».
Une question ``noul`` a deux options, ``A) Oui`` (``true``) et ``B) Non`` (``false``). Une
question ``score`` prend les lettres dans l'ordre des niveaux (du plus bas au plus haut).

**Lecture** : chaque jeton est normalisé (marques d'espace ``▁`` et ``Ġ``, espaces de tête et de
queue retirés) ; s'il vaut la lettre majuscule d'une option, sa probabilité (``exp(logprob)``)
s'ajoute à la lettre (``" A"``, ``"A"`` et ``"▁A"`` se somment). Les autres jetons sont ignorés,
minuscules comprises : le prompt affiche et demande la lettre majuscule, et « a » est un mot
français (revue 3b).
- ``label_mass`` : la masse brute sur les lettres valides, avant répartition (au plus 1) ;
- la masse manquante (``1 - label_mass``) est partagée à parts égales entre les lettres absentes
  des ``top_logprobs`` (contrat § 3) ; toutes les lettres présentes : rien à répartir ;
- puis renormalisation sur les clés de la question (somme 1).
Aucune lettre dans les ``top_logprobs`` (modèle qui répond par un mot) : parts égales et ligne
``ok`` ; ``label_mass`` à 0 en est le seul signal, à filtrer à l'analyse (voulu : le modèle a
répondu, c'est sa réponse qui ne porte aucune option).
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from ..common.canonical import sha256_bytes
from .items import entries_of

PROMPT_PATH = Path(__file__).parent / "prompts" / "slm_fr.txt"
SEPARATOR = "=== QUESTION ===\n"
LETTERS = "ABCDEFGHIJKLMNOPQRST"
SPACE_MARKS = ("▁", "Ġ")  # ▁ (SentencePiece) et Ġ (BPE d'octets)
NOUL_OPTIONS = (("A", "true", "Oui"), ("B", "false", "Non"))
_SLOT = re.compile(r"\{(state|instructions|options)\}")

# Item inventé de la sonde ``decide --probe`` (aucune donnée réelle ni privée).
PROBE_ITEM: dict[str, Any] = {
    "id": "probe/fixe",
    "state": (
        "Un client écrit : « Je n'ai jamais reçu la facture de mars. Pouvez-vous me la renvoyer "
        "avant vendredi ? »"
    ),
    "questions": {
        "q1": {
            "type": "choice",
            "instructions": "Dans quelle catégorie classer ce message ?",
            "options": [
                {"key": "A", "label": "Demande de facture"},
                {"key": "B", "label": "Relance de paiement"},
                {"key": "C", "label": "Autre"},
            ],
            "answer": "A",
        }
    },
}

TopLogprobs = Sequence[tuple[str, float]]
OptionCall = Callable[[list[dict[str, str]]], TopLogprobs]


def _read_template() -> tuple[str, str]:
    raw = PROMPT_PATH.read_bytes().decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    prefix, found, question = raw.partition(SEPARATOR)
    if not found:
        raise ValueError(f"{PROMPT_PATH.name} : séparateur « {SEPARATOR.strip()} » absent")
    return prefix, question.rstrip("\n")


def prompt_hash() -> str:
    """Empreinte du prompt versionné (fins de ligne normalisées), au manifeste."""
    content = PROMPT_PATH.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return sha256_bytes(content)


def _fill(template: str, values: Mapping[str, str]) -> str:
    # Une seule passe : un texte d'état ou de consigne qui contient « {options} » reste intact.
    return _SLOT.sub(lambda match: values[match.group(1)], template)


def option_rows(question: Mapping[str, Any]) -> list[tuple[str, str, str]]:
    """Options de la question, ``[(lettre, clé de la réponse, ligne affichée)]`` ; la lettre est
    prise par rang (``A``…), la clé est celle de l'item (``true``/``false`` pour ``noul``)."""
    if question["type"] == "noul":
        return [(letter, key, f"{letter}) {label}") for letter, key, label in NOUL_OPTIONS]
    rows = []
    for letter, entry in zip(LETTERS, entries_of(question), strict=False):
        text = f"{letter}) {entry['label']}"
        if entry.get("description"):
            text += f" — {entry['description']}"
        rows.append((letter, entry["key"], text))
    return rows


def prefix_text(item: Mapping[str, Any]) -> str:
    """Début du message, commun à toutes les questions de l'item."""
    prefix, _ = _read_template()
    return _fill(prefix, {"state": item["state"], "instructions": "", "options": ""})


def build_messages(item: Mapping[str, Any], qid: str) -> list[dict[str, str]]:
    """Messages d'une question : ``prefix_text(item)`` puis la consigne et les options."""
    question = item["questions"][qid]
    _, template = _read_template()
    options = "\n".join(text for _, _, text in option_rows(question))
    body = _fill(
        template,
        {"state": "", "instructions": question["instructions"], "options": options},
    )
    return [{"role": "user", "content": prefix_text(item) + body}]


def normalize_token(token: str) -> str:
    """Jeton → candidat de lettre : ``" A"``, ``"▁A"``, ``"ĠA"`` et ``"A"`` donnent ``"A"`` ;
    la casse est gardée (``"a"`` n'est pas une lettre d'option)."""
    for mark in SPACE_MARKS:
        token = token.replace(mark, " ")
    return token.strip()


def read_probabilities(
    question: Mapping[str, Any], top_logprobs: TopLogprobs
) -> tuple[dict[str, float], float]:
    """``(probabilities, label_mass)`` d'une question (voir la docstring du module)."""
    rows = option_rows(question)
    masses = {letter: 0.0 for letter, _, _ in rows}
    present: set[str] = set()
    for token, logprob in top_logprobs:
        letter = normalize_token(token)
        if letter in masses:
            masses[letter] += min(1.0, math.exp(logprob))
            present.add(letter)
    label_mass = min(1.0, sum(masses.values()))
    absent = [letter for letter in masses if letter not in present]
    for letter in absent:
        masses[letter] = max(0.0, 1.0 - label_mass) / len(absent)
    total = sum(masses.values())
    if total <= 0:  # toutes les probabilités lues sont nulles : aucune information
        masses = dict.fromkeys(masses, 1.0)
        total = float(len(masses))
    return {key: masses[letter] / total for letter, key, _ in rows}, label_mass


def answer_question(
    call: OptionCall, item: Mapping[str, Any], qid: str
) -> dict[str, dict[str, Any]]:
    """Un appel pour la question ``qid`` ; rend ``{"probabilities", "label_mass"}``."""
    probabilities, label_mass = read_probabilities(
        item["questions"][qid], call(build_messages(item, qid))
    )
    return {"probabilities": probabilities, "label_mass": label_mass}
