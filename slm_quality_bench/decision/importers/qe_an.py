"""Source ``qe-an-ministere`` : questions écrites des députés, open data de l'Assemblée nationale.

Licence : « Licence Ouverte / Open Licence » d'Etalab (l'Assemblée nationale la cite sans numéro
de version et date son application de novembre 2011 ; data.gouv.fr l'étiquette ``fr-lo``). Le
fichier est ``Questions_ecrites.json.zip`` de la XVIIe législature, un JSON par question
(``question.uid``, ``textesQuestion``, ``minInt.abrege``).

**Épinglage.** L'archive officielle change chaque jour : le banc épingle un instantané daté du
Wayback Machine (URL immuable, ``id_`` = octets d'origine), avec son ``sha256``. ``fetch-decision``
le télécharge ; ``build-decision-set`` ne fait que le vérifier.

**Question** : « À quel ministère cette question écrite est-elle adressée ? », ``choice`` à dix
options (la bonne et neuf autres de ``labels/ministries.yaml``, tirées avec la graine, dans un
ordre mélangé par la graine). ``decision_type`` ``ministere``, ``group`` =
``qe-an-ministere/l<législature>-<ministère>`` : deux questions d'un même ministère ne tombent
jamais dans des parties différentes.

**État** : le texte de la question, sans la mention du destinataire (``labels/ministry_mention.yaml``).
Sautés et comptés : ministère absent de la table, texte vide, destinataire resté dans l'état
(un titre de ministre ou de ministère, ou un mot du ministère destinataire, n'importe où).
Le chargeur rend exactement ``count`` items quand la source en a assez, échantillon à graine
réparti à parts égales entre les ministères (``shared.balanced_sample``).
"""

from __future__ import annotations

import json
import re
import unicodedata
import zipfile
from collections import Counter
from collections.abc import Mapping
from functools import cache
from pathlib import Path
from typing import Any

from ...common.config import ConfigError, read_yaml
from ...questions.pinned import verify_local_files
from ..sources import DecisionSource, LoadedSource, register_source
from ..split import derived_rng
from ..variants import strip_accents
from .shared import PinnedUrl, balanced_sample, option_list, raw_dir, shuffled_options

SLUG = "qe-an-ministere"
LICENSE = "Licence-Ouverte-Etalab"
DECISION_TYPE = "ministere"
INSTRUCTIONS = "À quel ministère cette question écrite est-elle adressée ?"
OPTIONS = 10
LABELS_DIR = Path(__file__).resolve().parents[1] / "labels"
MINISTRIES_PATH = LABELS_DIR / "ministries.yaml"
MENTION_PATH = LABELS_DIR / "ministry_mention.yaml"

ARCHIVE = PinnedUrl(
    url=(
        "https://web.archive.org/web/20260522123552id_/https://data.assemblee-nationale.fr/"
        "static/openData/repository/17/questions/questions_ecrites/Questions_ecrites.json.zip"
    ),
    name="Questions_ecrites.json.zip",
    sha256="f0d3a7724def7e604e33290a4f2296f198df0f3fa75bcb6d973d4e5603b799b9",
    date="2026-05-22",
)
FILES = (ARCHIVE,)

SKIP_UNKNOWN_MINISTRY = "ministere_hors_table"
SKIP_EMPTY = "texte_vide"
SKIP_RESIDUAL = "destinataire_restant"


def normalize_label(text: str) -> str:
    """NFC, apostrophe droite, casse repliée, espaces simples (comparaison des intitulés)."""
    text = unicodedata.normalize("NFC", text).replace("’", "'")
    return " ".join(text.casefold().split())


def _fold(text: str) -> str:
    """Texte sans accents, en minuscules, apostrophe droite (détection du destinataire)."""
    return strip_accents(text).casefold().replace("’", "'")


# --- Tables versionnées ----------------------------------------------------------------------


@cache
def load_ministries(path: Path = MINISTRIES_PATH) -> dict[str, Any]:
    """``{version, labels: {clé: {fr, en}}, aliases: {intitulé normalisé: clé},
    terms: {clé: [libellé FR et mentions, sans accents]}}``."""
    data = read_yaml(path)
    rows = data.get("ministries") if isinstance(data, Mapping) else None
    if not isinstance(data, Mapping) or not isinstance(data.get("version"), int) or not rows:
        raise ConfigError(f"{path.name} : version entière et liste « ministries » requises")
    labels: dict[str, dict[str, str]] = {}
    aliases: dict[str, str] = {}
    terms: dict[str, list[str]] = {}
    for row in rows:
        key = row.get("key") if isinstance(row, Mapping) else None
        if not isinstance(key, str) or key in labels:
            raise ConfigError(f"{path.name} : clé de ministère absente ou en double")
        for name in ("fr", "en"):
            if not isinstance(row.get(name), str) or not 0 < len(row[name]) <= 64:
                raise ConfigError(f"{path.name} : {key}.{name} : texte de 1 à 64 caractères")
        labels[key] = {"fr": row["fr"], "en": row["en"]}
        for alias in row.get("aliases") or ():
            norm = normalize_label(alias)
            if norm in aliases:
                raise ConfigError(f"{path.name} : intitulé en double : {alias}")
            aliases[norm] = key
        terms[key] = sorted({_fold(row["fr"]), *(_fold(m) for m in row.get("mentions") or ())})
    for name in ("fr", "en"):
        values = [label[name] for label in labels.values()]
        if len(set(values)) != len(values) or len(values) < OPTIONS:
            raise ConfigError(f"{path.name} : libellés « {name} » uniques, au moins {OPTIONS}")
    return {
        "version": data["version"],
        "labels": labels,
        "aliases": aliases,
        "terms": terms,
    }


class MentionRule:
    """Règle versionnée de retrait du destinataire (``labels/ministry_mention.yaml``)."""

    def __init__(self, path: Path = MENTION_PATH, terms: Mapping[str, list[str]] | None = None):
        data = read_yaml(path)
        needed = [
            "version",
            "verbs",
            "prepositions",
            "civilities",
            "articles",
            "titles",
            "stops",
            "max_span",
            "residual_titles",
        ]
        if not isinstance(data, Mapping) or any(name not in data for name in needed):
            raise ConfigError(f"{path.name} : clés requises {needed}")
        self.version = data["version"]
        verbs = "|".join(data["verbs"])
        preps = "|".join(data["prepositions"])
        civ = "|".join(data["civilities"])
        arts = "|".join(data["articles"])
        titles = "|".join(data["titles"])
        stops = "|".join(data["stops"])
        self._removal = re.compile(
            rf"(?P<verb>{verbs})(?:\s+(?:{preps}))?\s+(?:{civ})\s+(?:{arts})\s*(?:{titles})\b"
            rf".{{0,{int(data['max_span'])}}}?(?=\s+(?:{stops})\b)",
            re.IGNORECASE,
        )
        residual = "|".join(re.escape(_fold(t)) for t in data["residual_titles"])
        self._titles = re.compile(rf"\b(?:{residual})\b")
        self._terms = {
            key: re.compile(rf"\b(?:{'|'.join(re.escape(t) for t in words)})\b")
            for key, words in (terms or load_ministries()["terms"]).items()
        }

    def strip(self, text: str) -> str:
        """Texte sans le destinataire : seul le verbe est gardé."""
        return self._removal.sub(lambda match: match.group("verb"), text)

    def residual(self, text: str, ministry: str) -> bool:
        """Vrai si le destinataire peut rester désigné dans ``text`` : un titre de ministre ou de
        ministère n'importe où (destinataire mal retiré), ou un mot du ministère ``ministry``
        (son libellé FR ou une de ses ``mentions``). Un item sauté à tort coûte peu ; une fuite de
        la réponse dans l'état fausse la mesure."""
        folded = _fold(text)
        return bool(self._titles.search(folded) or self._terms[ministry].search(folded))


# --- Lecture et conversion -------------------------------------------------------------------


def _question_text(question: Mapping[str, Any]) -> str:
    block = (question.get("textesQuestion") or {}).get("texteQuestion")
    if isinstance(block, list):
        block = block[0] if block else None
    text = block.get("texte") if isinstance(block, Mapping) else None
    return unicodedata.normalize("NFC", text).strip() if isinstance(text, str) else ""


def read_candidates(archive: Path) -> tuple[list[dict[str, Any]], Counter]:
    """Questions convertibles de l'archive (``{uid, legislature, ministry, state}``) et comptes
    des questions sautées par raison."""
    table, rule = load_ministries(), MentionRule()
    skipped: Counter = Counter()
    pool: list[dict[str, Any]] = []
    with zipfile.ZipFile(archive) as zf:
        for name in sorted(n for n in zf.namelist() if n.endswith(".json")):
            question = json.loads(zf.read(name))["question"]
            ministry = table["aliases"].get(
                normalize_label(((question.get("minInt") or {}).get("abrege")) or "")
            )
            if ministry is None:
                skipped[SKIP_UNKNOWN_MINISTRY] += 1
                continue
            text = _question_text(question)
            if not text:
                skipped[SKIP_EMPTY] += 1
                continue
            state = rule.strip(text)
            if rule.residual(state, ministry):
                skipped[SKIP_RESIDUAL] += 1
                continue
            pool.append(
                {
                    "uid": question["uid"],
                    "legislature": str(question["identifiant"]["legislature"]),
                    "ministry": ministry,
                    "state": state,
                }
            )
    return pool, skipped


def build_entry(candidate: Mapping[str, Any], number: int, seed: int) -> dict[str, Any]:
    labels = load_ministries()["labels"]
    rng = derived_rng(seed, "qe-options", candidate["uid"])
    keys = shuffled_options(candidate["ministry"], list(labels), OPTIONS, rng)
    answer = "ABCDEFGHIJKLMNOPQRST"[keys.index(candidate["ministry"])]
    return {
        "id": f"decision/{SLUG}/{number:04d}",
        "group": f"{SLUG}/l{candidate['legislature']}-{candidate['ministry']}",
        "decision_type": DECISION_TYPE,
        "state": candidate["state"],
        "questions": {
            "q1": {
                "type": "choice",
                "instructions": INSTRUCTIONS,
                "options": option_list(keys, labels),
                "answer": answer,
            }
        },
    }


def convert(archive: Path, count: int, seed: int) -> LoadedSource:
    pool, skipped = read_candidates(archive)
    chosen = balanced_sample(pool, count, "ministry", seed, "qe-pool")
    chosen = sorted(chosen, key=lambda candidate: candidate["uid"])
    items = [build_entry(candidate, rank, seed) for rank, candidate in enumerate(chosen, 1)]
    return LoadedSource(items, [], dict(sorted(skipped.items())))


def load(entry: Mapping[str, Any]) -> LoadedSource:
    """Chargeur : archive vérifiée (jamais téléchargée), échantillon de ``entry["count"]``."""
    local = verify_local_files(FILES, raw_dir(SLUG), "fetch-decision --source " + SLUG)
    loaded = convert(local[ARCHIVE], int(entry["count"]), int(entry["seed"]))
    inputs = [{"source": SLUG, "kind": "raw", "path": ARCHIVE.name, "sha256": ARCHIVE.sha256}]
    return LoadedSource(loaded.items, inputs, loaded.skipped)


IMPORTERS = {SLUG: FILES}

register_source(
    DecisionSource(
        slug=SLUG,
        license=LICENSE,
        private=False,
        cloud_ok=True,
        producer="decision/importers/qe_an.py",
        contamination="unknown",
    ),
    load,
)
