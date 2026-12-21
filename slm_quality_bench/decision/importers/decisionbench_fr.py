"""Source ``decisionbench-fr`` : cas ``core`` de DecisionBench, côté français (MIT).

Dépôt https://github.com/TristanShz/decision-bench, commit ``6e3d94cc…`` (11 octobre 2026), licence
MIT du dépôt entier (fichier ``LICENSE``, README sans réserve sur les données). Les cas sont les
fichiers ``src/bench/core/*.ts`` (onze thèmes ; ``pair.ts`` et ``index.ts`` sont du code), épinglés
un par un par leur URL ``raw.githubusercontent.com`` au commit et leur ``sha256`` : une URL brute
rend les octets du fichier, ce que ne garantit pas une archive régénérée par GitHub.

**Lecture sans Node** : le dépôt ne publie aucun export JSON des cas (ses rapports ne portent que
les métadonnées), les ``.ts`` sont donc lus par ``tslite.py`` (littéraux, constantes, gabarits,
``...``, accès). Un cas dont l'état, les questions ou l'attendu demandent d'**exécuter du code**
(générateurs de données à graine : ``syntheticLogs('fr')``…) est sauté et compté, jamais deviné.

**Conversion** (côté ``fr`` ; une paire = un item, une question = une question) :

- état : le texte tel quel, ou le JSON sérialisé par ``pretty_bytes`` (``indent=2``, clés triées) ;
- ``noul`` : l'attendu booléen donne la réponse ;
- ``choice`` : ``criteria`` est un objet *clé → description*. La clé est le libellé (identique en
  français et en anglais : ``label_en`` = la clé du côté ``en``), la description est la valeur,
  avec ``description_en`` du côté ``en`` ; l'attendu est une clé ;
- ``score`` : ``criteria`` est la liste des niveaux du plus bas au plus haut (clés ``1`` à ``9``,
  ``X``), ``label_en`` vient du côté ``en`` ; l'attendu est le **rang** du niveau, compté à partir
  de 0 (le banc d'origine compare ``score`` à ``[min, max]`` ± 0,5), ou le libellé du niveau ;
- une liste de réponses acceptées ou un intervalle (cas de calibration) n'a pas de réponse unique :
  la question est sautée et comptée ; un item sans question restante est sauté et compté ; plus de
  20 options, plus de 10 niveaux ou plus de 6 000 tokens estimés : sauté et compté.

``decision_type`` = ``bench`` pour tous les cas : les seize catégories d'origine donneraient des
tranches de 4 à plus de 40 cas, certaines illisibles (Routing, Sentiment : 4 cas ; calibration sautée
pour ses intervalles) ; le
``group`` (``decisionbench-fr/<id du cas>``) garde la trace du cas.

Comptes de ``skipped`` : ``question_<motif>`` compte des **questions** (celles des items gardés ou
sans question restante), les autres raisons comptent des **items** ; ``garde_sans_cote_en``
compte des items **gardés** dont le côté ``en`` est illisible (sans libellés ni descriptions
anglais).
"""

from __future__ import annotations

import unicodedata
from collections import Counter
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from ...common.canonical import pretty_bytes
from ...questions.pinned import verify_local_files
from ..items import CHOICE_KEYS, MAX_LABEL, MAX_QUESTIONS, SCORE_KEYS, estimate_tokens
from ..sources import DecisionSource, LoadedSource, register_source
from .shared import PinnedUrl, raw_dir
from .tslite import Module, TsError, TsUnsupportedError, prop

SLUG = "decisionbench-fr"
LICENSE = "MIT"
DECISION_TYPE = "bench"
COMMIT = "6e3d94cc287d70f2076a26e73307ea1bfda02e10"
COMMIT_DATE = "2026-10-11"
MAX_EST_TOKENS = 6000

# Ordre de ``src/bench/core/index.ts`` ; sha256 relevés sur les octets du commit épinglé.
_THEMES = (
    ("base", "9f2eb01c4c63447a9b1b30310d07e04ff8da74020e474d870e3ef4d8a3c7a6b8"),
    ("language", "da5811dd2b7dd0a888da5b84797c05d05056cb44aa8e039f36f6d2802684431c"),
    ("operations", "2971a9915a6f6d9f0ac811620ff62dcd32a1f55f792edb8235be738b146a8102"),
    ("rules", "87941441db31204b080d5f836ad7c4a1d45b389b9d36b4bd3738e9b0819cfd84"),
    ("numbers", "51125f2e40c600ad9485a7a55c4e88d736a41f8b0e065208fd592a7b254914b1"),
    ("documents", "58253e89412277de2b00c20caea8b1b002164e9dcd1a29c5e24156f22d1bd50c"),
    ("time", "cbd319efa37c715cea4471a73deabacfc9a264c90086c3fba1ee8486c6fb4dd7"),
    ("logic", "ae85da8a28525fa5842c2a3b306bbf8d44decafdaf244c162e4b46e4d58d875f"),
    ("abstention", "094c519a12088b9d7f8c8021039e82f7c1f498a6941719a81b4a6b3f0198c641"),
    ("robustness", "bef2722ae1f803158054dc6af478cda9c4d8a7718f6ee8230e9cd22bf79ad069"),
    ("technical", "ec5b9a89978a6981f72bc8e95493bd081bfd4bbd371e0bc60950759867837f96"),
)
FILES = tuple(
    PinnedUrl(
        url=f"https://raw.githubusercontent.com/TristanShz/decision-bench/{COMMIT}/"
        f"src/bench/core/{theme}.ts",
        name=f"{theme}.ts",
        sha256=digest,
        date=COMMIT_DATE,
    )
    for theme, digest in _THEMES
)

SKIP_CODE = "cas_a_executer"
SKIP_UNREADABLE = "cas_illisible"
SKIP_NO_QUESTION = "sans_question_restante"
SKIP_TOO_LONG = "plus_de_6000_tokens"
SKIP_NO_STATE = "etat_vide"
SKIP_PREFIX = "question_"
# Item gardé sans libellés ni descriptions anglais : côté ``en`` illisible (compté, pas sauté).
EN_UNREADABLE = "garde_sans_cote_en"


class _SkipError(Exception):
    """Question sans réponse unique ou hors des limites du contrat : sautée et comptée."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def state_text(state: Any) -> str:
    """Texte lu par le modèle : la chaîne telle quelle, sinon le JSON de ``pretty_bytes``
    (``indent=2``, clés triées, caractères non ASCII gardés ; seul ``canonical.py`` sérialise)."""
    text = state if isinstance(state, str) else pretty_bytes(state).decode("utf-8")
    return unicodedata.normalize("NFC", text).replace("\r\n", "\n").strip()


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_interval(value: Any) -> bool:
    return isinstance(value, list) and len(value) == 2 and all(_is_number(v) for v in value)


def _no_unique_answer(expected: Any) -> _SkipError:
    if _is_interval(expected):
        return _SkipError("intervalle")
    if isinstance(expected, list):
        return _SkipError("liste_de_reponses")
    return _SkipError("attendu_inattendu")


def _en_side(en_question: Any) -> Any:
    return en_question.get("criteria") if isinstance(en_question, Mapping) else None


def _convert_noul(question: Mapping[str, Any], expected: Any) -> dict[str, Any]:
    if not isinstance(expected, bool):
        raise _no_unique_answer(expected)
    return {"type": "noul", "instructions": question["instructions"], "answer": expected}


def _convert_choice(question: Mapping[str, Any], expected: Any, en: Any) -> dict[str, Any]:
    criteria = question.get("criteria")
    if not isinstance(criteria, dict) or not all(isinstance(v, str) for v in criteria.values()):
        raise _SkipError("criteres_invalides")
    if len(criteria) > len(CHOICE_KEYS):
        raise _SkipError("plus_de_20_options")
    if len(criteria) < 2:
        raise _SkipError("moins_de_2_options")
    if not isinstance(expected, str):
        raise _no_unique_answer(expected)
    if expected not in criteria:
        raise _SkipError("attendu_hors_options")
    if any(not label.strip() or len(label) > MAX_LABEL for label in criteria):
        raise _SkipError("libelle_invalide")
    english = _en_side(en)
    same_keys = isinstance(english, dict) and list(english) == list(criteria)
    options = []
    for rank, (label, description) in enumerate(criteria.items()):
        option: dict[str, Any] = {"key": CHOICE_KEYS[rank], "label": label}
        if same_keys:
            option["label_en"] = label
        if description.strip():
            option["description"] = description
            english_description = english[label] if same_keys else None
            if isinstance(english_description, str) and english_description.strip():
                option["description_en"] = english_description
        options.append(option)
    return {
        "type": "choice",
        "instructions": question["instructions"],
        "options": options,
        "answer": CHOICE_KEYS[list(criteria).index(expected)],
    }


def _convert_score(question: Mapping[str, Any], expected: Any, en: Any) -> dict[str, Any]:
    criteria = question.get("criteria")
    if not isinstance(criteria, list) or not all(isinstance(v, str) for v in criteria):
        raise _SkipError("criteres_invalides")
    if len(criteria) > len(SCORE_KEYS):
        raise _SkipError("plus_de_10_niveaux")
    if len(criteria) < 2:
        raise _SkipError("moins_de_2_niveaux")
    if any(not label.strip() or len(label) > MAX_LABEL for label in criteria):
        raise _SkipError("libelle_invalide")
    if len(set(criteria)) != len(criteria):
        raise _SkipError("libelles_en_double")
    if isinstance(expected, str):
        if expected not in criteria:
            raise _SkipError("attendu_hors_niveaux")
        rank = criteria.index(expected)
    elif _is_number(expected) and float(expected).is_integer():
        rank = int(expected)
        if not 0 <= rank < len(criteria):
            raise _SkipError("attendu_hors_niveaux")
    else:
        raise _no_unique_answer(expected)
    english = _en_side(en)
    use_en = (
        isinstance(english, list)
        and len(english) == len(criteria)
        and all(isinstance(v, str) and v.strip() != "" and len(v) <= MAX_LABEL for v in english)
        and len(set(english)) == len(english)
    )
    levels = []
    for position, label in enumerate(criteria):
        level: dict[str, Any] = {"key": SCORE_KEYS[position], "label": label}
        if use_en:
            level["label_en"] = english[position]
        levels.append(level)
    return {
        "type": "score",
        "instructions": question["instructions"],
        "levels": levels,
        "answer": SCORE_KEYS[rank],
    }


def convert_question(question: Any, expected: Any, en_question: Any) -> dict[str, Any]:
    """Question de décision, ou ``_SkipError`` (motif)."""
    if not isinstance(question, Mapping):
        raise _SkipError("question_illisible")
    instructions = question.get("instructions")
    if not isinstance(instructions, str) or not instructions.strip():
        raise _SkipError("consigne_non_texte")
    kind = question.get("type")
    if kind == "noul":
        return _convert_noul(question, expected)
    if kind == "choice":
        return _convert_choice(question, expected, en_question)
    if kind == "score":
        return _convert_score(question, expected, en_question)
    raise _SkipError("type_inconnu")


def _evaluated(module: Module, node: Any) -> Any:
    if node is None:
        raise TsError("champ absent")
    return module.evaluate(node)


def convert_pair(module: Module, node: Any, number: int, skipped: Counter) -> dict[str, Any] | None:
    """Item d'une paire (nœud d'objet), ou ``None`` : le saut est compté dans ``skipped``."""
    try:
        case_id = _evaluated(module, prop(node, "id"))
        fr = prop(node, "fr")
        state = _evaluated(module, prop(fr, "state") if fr else None)
        questions = _evaluated(module, prop(fr, "questions") if fr else None)
        expected = _evaluated(module, prop(node, "expected"))
    except TsUnsupportedError:
        skipped[SKIP_CODE] += 1
        return None
    except TsError:
        skipped[SKIP_UNREADABLE] += 1
        return None
    try:
        en = prop(node, "en")
        en_questions = _evaluated(module, prop(en, "questions") if en else None)
    except TsError:
        en_questions = None
    if not isinstance(case_id, str) or not case_id.strip() or not isinstance(questions, dict):
        skipped[SKIP_UNREADABLE] += 1
        return None
    text = state_text(state)
    if not text:
        skipped[SKIP_NO_STATE] += 1
        return None
    expected = expected if isinstance(expected, dict) else {}
    kept: dict[str, Any] = {}
    question_skips: Counter = Counter()
    for qid, question in questions.items():
        try:
            if len(kept) == MAX_QUESTIONS:
                raise _SkipError("plus_de_8_questions")
            if qid not in expected:
                raise _SkipError("sans_attendu")
            en_question = en_questions.get(qid) if isinstance(en_questions, dict) else None
            kept[f"q{len(kept) + 1}"] = convert_question(question, expected[qid], en_question)
        except _SkipError as skip:
            question_skips[SKIP_PREFIX + skip.reason] += 1
    entry = {
        "id": f"decision/{SLUG}/{number:04d}",
        "group": f"{SLUG}/{case_id.strip()}",
        "decision_type": DECISION_TYPE,
        "state": text,
        "questions": kept,
    }
    if not kept:
        skipped[SKIP_NO_QUESTION] += 1
        skipped.update(question_skips)
        return None
    if estimate_tokens(entry) > MAX_EST_TOKENS:
        skipped[SKIP_TOO_LONG] += 1
        return None
    skipped.update(question_skips)
    if not isinstance(en_questions, dict):
        skipped[EN_UNREADABLE] += 1
    return entry


def convert_sources(
    sources: Mapping[str, str], names: Mapping[str, str] | None = None
) -> LoadedSource:
    """Items de tous les thèmes : ``sources`` = {nom du thème (``base``) → texte du ``.ts``}, lus
    dans l'ordre de ``names`` (nom du thème → nom de la constante exportée, ``BASE`` par défaut).
    Tous les items admissibles sont rendus, numérotés dans l'ordre de lecture."""
    items: list[dict[str, Any]] = []
    skipped: Counter = Counter()
    for theme, text in sources.items():
        constant = (names or {}).get(theme, theme.upper())
        try:
            module = Module(text)
            nodes = module.pair_nodes(constant)
        except TsError as error:  # fichier épinglé illisible : erreur du banc, jamais un saut
            raise TsError(f"{theme}.ts : {error}") from error
        for node in nodes:
            if node[0] != "obj":
                skipped[SKIP_UNREADABLE] += 1
                continue
            entry = convert_pair(module, node, len(items) + 1, skipped)
            if entry is not None:
                items.append(entry)
    return LoadedSource(items, [], dict(sorted(skipped.items())))


def read_sources(directory: Mapping[PinnedUrl, Path]) -> dict[str, str]:
    return {
        remote.name.removesuffix(".ts"): path.read_text(encoding="utf-8")
        for remote, path in directory.items()
    }


def load(entry: Mapping[str, Any]) -> LoadedSource:
    """Chargeur : fichiers vérifiés (jamais téléchargés), tous les items admissibles."""
    del entry  # ``count`` est vérifié par le constructeur de jeu
    local = verify_local_files(FILES, raw_dir(SLUG), "fetch-decision --source " + SLUG)
    loaded = convert_sources(read_sources(local))
    inputs = [
        {"source": SLUG, "kind": "raw", "path": remote.name, "sha256": remote.sha256}
        for remote in FILES
    ]
    return LoadedSource(loaded.items, inputs, loaded.skipped)


IMPORTERS = {SLUG: FILES}

register_source(
    DecisionSource(
        slug=SLUG,
        license=LICENSE,
        private=False,
        cloud_ok=True,
        producer="decision/importers/decisionbench_fr.py",
        contamination="unknown",
    ),
    load,
)
