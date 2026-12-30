"""Sous-commandes ``calibrate`` et ``calibrate-sample`` (CAP-6, AD-3, AD-16) : calibration du
juge, en lecture seule, sans réseau ni verrou.

Seul module du banc qui lit ``judgment-<id>/judgment.jsonl``, ``batches.jsonl`` et
``calibration/labels.jsonl`` (AD-3). Entrées : ``report.inputs.load_inputs(c, partial=True)``
(configuration, manifeste, jeu, familles par ``models_resolved[].family``), puis
``generation.jsonl`` relu (lignes au manifeste concordant) : une unité jugeable par critère d'une
ligne ``usage = writing`` et ``status = ok`` (même règle que ``judge/units.py``).

- ``calibrate --campaign <c> [--min-agreement x] [--max-qwen-bias y] [--cascade-margins …]
  [--projected-judgments n] [--jury id,…]`` écrit ``campaigns/<c>/calibration-report.{md,json}`` (temporaires
  puis ``os.replace``) : accord, biais Qwen, coût, cascades Winnow → Haiku et Winnow → Opus par marge, stabilité
  au rejeu, et une proposition seulement si les deux seuils sont fournis.
- ``calibrate-sample --campaign <c> [--size 100] [--seed 0]`` écrit
  ``calibration/labels-todo-<c>.jsonl`` (lignes ``qb.label/1`` à étiqueter) et
  ``labels-todo-<c>.md`` (consigne, réponse et critère de chaque item : seul fichier qui en
  contient, sous ``data/``). Avec ``--strata --name`` : tirage stratifié ; avec ``--annotators`` :
  un jeu ``labels-todo-<c>-<nom>-<A>.{jsonl,md,html}`` à l'aveugle par annotateur (``calibrate-import``,
  ``report/calibration_import.py``, y remplit le ``.jsonl`` depuis l'export de la page).

Jamais d'écriture de ``labels.jsonl``, ``judgment.jsonl``, ``grading.jsonl`` ni sous
``benchmarks/`` ; aucun juge, ni Ollama, ni réseau, ni ``machine.lock``.

Codes de sortie : 0 ; 1 si les entrées sont incohérentes (ligne hors schéma, de jugement d'un
autre manifeste ou d'un autre juge, clé inconnue, paire (clé, auteur) en double, étiquette invalide, BOM ou
dernière ligne sans fin de ligne ou date impossible dans ``labels.jsonl``, ``judgment.jsonl``
sans ``manifest.json``, ``labels-todo-<c>.jsonl`` déjà en partie rempli, échantillon sans unité
jugeable) : rien n'est écrit ; 2 si ``campaigns/<c>.yaml`` est absent ou invalide, ou si un
réglage est hors bornes. Journaux ``log-calibrate.log`` et ``log-calibrate-sample.log`` : identifiants, comptes
et chemins, jamais de texte de question ni de réponse.
"""

from __future__ import annotations

import argparse
import codecs
import datetime
import json
import logging
import math
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from ..common import config, paths
from ..common.canonical import canonical_bytes, pretty_bytes, sha256_hex
from ..common.logs import setup_logging
from ..common.manifest import blocking_hash
from ..common.schemas import JUDGMENT_SCHEMAS, SchemaValidationError, validate
from .calibration_markdown import render_calibration, render_labels_todo
from .calibration_measures import (
    DEFAULT_MARGINS,
    DEFAULT_PROJECTED_JUDGMENTS,
    REPLAY_SUFFIX,
    JudgeData,
    Labels,
    Strata,
    Unit,
    Verdict,
    assign_strata,
    build_report,
    criterion_type,
    draw_sample,
    is_counting,
    order_items,
    order_items_for,
)
from .inputs import CampaignInputs, ReportError, _read_manifest, load_inputs
from .labeling_page import render_labeling_page
from .pilot_commands import _lines, _validated, _write_atomic

logger = logging.getLogger(__name__)

COMMAND = "calibrate"
SAMPLE_COMMAND = "calibrate-sample"
SAMPLE_SCHEMA = "qb.calibration_sample/1"
JUDGMENT_PREFIX = "judgment-"
DEFAULT_SAMPLE_SIZE = 100
DEFAULT_SEED = 0
_TODO_FIELDS = ("label", "author", "labeled_at", "note")
DEFAULT_JURY = ("opus", "mimo", "gemini-decision")
DEFAULT_FALSE_SHARE = 0.5
SAMPLE_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,31}$")
ANNOTATOR_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$")


# -- Consigne et réponse vues par le juge (reprises de judge/prompt.py, test d'égalité) -----


def render_instruction(messages: Sequence[Mapping[str, Any]]) -> str:
    """Consigne : messages de la question rendus ``rôle : contenu``."""
    return "\n\n".join(f"{message['role']} : {message['content']}" for message in messages)


def final_answer(output: Sequence[Mapping[str, Any]]) -> str:
    """Contenu verbatim du dernier message ``assistant`` (chaîne vide s'il n'y en a aucun)."""
    for message in reversed(output):
        if message.get("role") == "assistant":
            return str(message.get("content") or "")
    return ""


# -- Lecture --------------------------------------------------------------------------------


def read_units(inputs: CampaignInputs) -> tuple[list[Unit], dict[str, dict[str, Any]]]:
    """Unités jugeables (ordre des clés) et lignes de génération de rédaction ``ok`` retenues,
    par clé de génération."""
    campaign = inputs.campaign
    expected = {item.key for item in inputs.expected}
    families = {model["tag"]: model["family"] for model in inputs.models}
    units: list[Unit] = []
    records: dict[str, dict[str, Any]] = {}
    path = paths.generation_path(campaign)
    for line_no, record in enumerate(_lines(path, f"{campaign} generation.jsonl"), start=1):
        if record["manifest"] != inputs.generation_hash or record["key"] not in expected:
            continue  # écartée et comptée par load_inputs
        if record["usage"] != "writing" or record["status"] != "ok":
            continue
        question = inputs.questions[record["question_id"]]
        criteria = question.get("criteria")
        if not isinstance(criteria, list) or not criteria:
            raise ReportError(
                f"generation.jsonl ligne {line_no} : question de rédaction sans critères"
            )
        records[record["key"]] = record
        for criterion in criteria:
            if "check" in criterion:
                continue  # vérifié par le code : ni jugé, ni étiqueté, ni calibré
            units.append(
                Unit(
                    key=f"{record['key']}|{criterion['id']}",
                    generation_key=record["key"],
                    model=record["model"],
                    qwen=families.get(record["model"]) == "qwen",
                    question_id=record["question_id"],
                    track=record["track"],
                    criterion=criterion["id"],
                    counting=is_counting(criterion["question"]),
                    private=bool(question.get("private")),
                    criterion_type=criterion_type(criterion["question"]),
                )
            )
    units.sort(key=lambda unit: unit.key)
    return units, records


def judgment_ids(campaign: str) -> list[str]:
    """Identifiants des dossiers ``judgment-<id>/`` de la campagne (ordre alphabétique)."""
    directory = paths.campaign_dir(campaign)
    if not directory.is_dir():
        return []
    ids = []
    for entry in sorted(directory.iterdir()):
        if not entry.is_dir() or not entry.name.startswith(JUDGMENT_PREFIX):
            continue
        judge_id = entry.name[len(JUDGMENT_PREFIX) :]
        try:
            paths.check_id(judge_id, "juge")
        except ValueError:
            logger.warning("Dossier %s ignoré : identifiant de juge invalide", entry.name)
            continue
        ids.append(judge_id)
    return ids


def read_judge(
    campaign: str, judge_id: str, generation_hash: str, unit_keys: frozenset[str]
) -> JudgeData:
    """Dossier ``judgment-<id>/`` contrôlé comme dans ``grading/commands._load_judgments`` :
    sans manifeste, « absent » ; manifeste d'une autre génération, « discordant » (exclu, sans
    échec) ; toute autre incohérence lève ``ReportError``."""
    manifest_path = paths.judgment_manifest_path(campaign, judge_id)
    if not manifest_path.exists():
        if paths.judgment_path(campaign, judge_id).exists():
            raise ReportError(f"judgment-{judge_id} : judgment.jsonl sans manifest.json")
        return JudgeData(judge_id, "absent")
    manifest = _read_manifest(manifest_path, "judgment", f"manifeste de jugement {judge_id}")
    judge = manifest["blocking"]["judge"]
    if judge["id"] != judge_id:
        raise ReportError(f"judgment-{judge_id} : manifeste d'un autre juge ({judge['id']})")
    manifest_hash = blocking_hash(manifest)
    generation_manifest = manifest["blocking"]["generation_manifest"]
    if generation_manifest != generation_hash:
        logger.warning(
            "judgment-%s : jugement d'un autre manifeste de génération, juge exclu", judge_id
        )
        return JudgeData(
            judge_id,
            "discordant",
            manifest_hash=manifest_hash,
            judge=judge,
            generation_manifest=generation_manifest,
        )
    verdicts: dict[str, Verdict] = {}
    path = paths.judgment_path(campaign, judge_id)
    for line_no, line in enumerate(_lines(path, f"judgment-{judge_id}"), start=1):
        where = f"judgment-{judge_id}/judgment.jsonl ligne {line_no}"
        _validated(line, JUDGMENT_SCHEMAS, where)
        if line["manifest"] != manifest_hash:
            raise ReportError(f"{where} : produite par un autre manifeste")
        if line["judge"] != judge_id:
            raise ReportError(f"{where} : juge {line['judge']} au lieu de {judge_id}")
        if line["key"] != f"{line['generation_key']}|{line['criterion']}":
            raise ReportError(f"{where} : clé incohérente avec generation_key et criterion")
        if line["key"] not in unit_keys:
            raise ReportError(f"{where} : clé {line['key']} inconnue des unités jugeables")
        if line["key"] in verdicts:
            raise ReportError(f"{where} : clé en double {line['key']}")
        probability = line["probability"]
        verdicts[line["key"]] = Verdict(
            verdict=line["verdict"],
            probability=None if probability is None else float(probability),
            cost_usd=float(line["cost_usd"]),
            refused=line.get("refusal") is not None,  # champ absent des anciennes lignes
        )
    batch_costs: list[float] = []
    seen: set[str] = set()
    path = paths.batches_path(campaign, judge_id)
    for line_no, line in enumerate(_lines(path, f"judgment-{judge_id} batches"), start=1):
        where = f"judgment-{judge_id}/batches.jsonl ligne {line_no}"
        _validated(line, "qb.batch/1", where)
        if line["manifest"] != manifest_hash:
            raise ReportError(f"{where} : produite par un autre manifeste")
        if line["judge"] != judge_id:
            raise ReportError(f"{where} : juge {line['judge']} au lieu de {judge_id}")
        if line["key"] in seen:
            raise ReportError(f"{where} : clé en double {line['key']}")
        seen.add(line["key"])
        if line["status"] == "collected":
            batch_costs.append(float(line["cost_usd"]))
    return JudgeData(
        judge_id,
        "present",
        manifest_hash=manifest_hash,
        judge=judge,
        generation_manifest=generation_manifest,
        verdicts=verdicts,
        batch_costs=tuple(batch_costs),
    )


def read_judges(
    campaign: str, generation_hash: str, unit_keys: frozenset[str]
) -> dict[str, JudgeData]:
    return {
        judge_id: read_judge(campaign, judge_id, generation_hash, unit_keys)
        for judge_id in judgment_ids(campaign)
    }


def _check_labeled_at(value: str | None, where: str) -> None:
    """Date réelle : le schéma ne vérifie que la forme (``2026-13-45`` y passe)."""
    if value is None:
        return
    # strptime plutôt que fromisoformat : celui-ci accepte ``24:00:00`` depuis Python 3.11.
    layout = "%Y-%m-%dT%H:%M:%SZ" if "T" in value else "%Y-%m-%d"
    try:
        datetime.datetime.strptime(value, layout)
    except ValueError:
        raise ReportError(f"{where} : labeled_at {value} n'est pas une date réelle") from None


def _check_hand_edited(path: Path) -> None:
    """Fichier rempli à la main : BOM UTF-8 en tête ou dernière ligne sans fin de ligne refusés
    (``read_jsonl`` ignorerait la dernière ligne)."""
    name = path.name
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise ReportError(f"{name} illisible : {path} ({type(exc).__name__})") from None
    if data.startswith(codecs.BOM_UTF8):
        raise ReportError(f"{name} : BOM UTF-8 en tête ({path}) ; l'enregistrer en UTF-8 sans BOM")
    if data and not data.endswith(b"\n"):
        raise ReportError(
            f"{name} : dernière ligne sans fin de ligne ({path}) ; read_jsonl ignorerait "
            "la dernière ligne : ajouter un retour à la ligne final"
        )


def _reference_labels(
    by_key: Mapping[str, Mapping[str, bool | str]],
) -> tuple[dict[str, bool], int]:
    """Étiquette de référence par clé : majorité stricte des ``true``/``false`` des auteurs
    (``undecidable`` ne vote pas) ; une égalité retire la clé et la compte. Rend aussi ce
    compte."""
    values: dict[str, bool] = {}
    ties = 0
    for key, votes in by_key.items():
        yes = sum(1 for label in votes.values() if label is True)
        no = sum(1 for label in votes.values() if label is False)
        if yes == no:
            ties += 1 if yes else 0
        else:
            values[key] = yes > no
    return values, ties


def read_labels(campaign: str, unit_keys: frozenset[str]) -> Labels:
    """Étiquettes ``qb.label/1`` de ``calibration/labels.jsonl`` ; fichier absent : aucune.

    BOM UTF-8 en tête ou dernière ligne sans fin de ligne : refusés (``read_jsonl`` ignorerait
    la dernière étiquette). Ligne hors schéma, paire (clé, auteur) en double (une même clé chez
    deux auteurs est admise), clé de la campagne qui n'est pas une unité jugeable :
    ``ReportError`` avec le numéro de ligne. Lignes d'autres campagnes, ``null`` et
    ``undecidable`` : comptées, hors de l'accord. Référence par clé : majorité stricte des
    ``true``/``false`` des auteurs (voir ``Labels``)."""
    path = paths.labels_path()
    if not path.exists():
        return Labels(False, 0, {}, 0, 0, 0)
    _check_hand_edited(path)
    prefix = f"{campaign}|"
    seen: set[tuple[str, str | None]] = set()
    keys: set[str] = set()
    by_key: dict[str, dict[str, bool | str]] = {}
    by_author: dict[str, dict[str, bool | str]] = {}
    to_label = undecidable = other = 0
    records = _lines(path, "labels.jsonl")
    for line_no, record in enumerate(records, start=1):
        where = f"labels.jsonl ligne {line_no}"
        _validated(record, "qb.label/1", where)
        _check_labeled_at(record["labeled_at"], where)
        key, author = record["key"], record["author"]
        if (key, author) in seen:
            raise ReportError(f"{where} : paire (clé, auteur) en double ({key}, {author})")
        seen.add((key, author))
        if not key.startswith(prefix):
            other += 1
            continue
        if key not in unit_keys:
            raise ReportError(
                f"{where} : clé {key} de la campagne {campaign} qui n'est pas une unité jugeable"
            )
        keys.add(key)
        label = record["label"]
        if label is None:
            to_label += 1
            continue
        if label == "undecidable":
            undecidable += 1
        by_key.setdefault(key, {})[author] = label
        by_author.setdefault(author, {})[key] = label
    values, ties = _reference_labels(by_key)
    return Labels(
        True,
        len(records),
        values,
        to_label,
        undecidable,
        other,
        campaign_keys=frozenset(keys),
        by_author=by_author,
        multi_keys=frozenset(key for key, votes in by_key.items() if len(votes) >= 2),
        ties=ties,
    )


# -- Réglages -------------------------------------------------------------------------------


def _check_threshold(value: float | None, option: str) -> None:
    if value is not None and not 0 <= value <= 1:
        raise config.ConfigError(f"{option} hors de [0, 1] : {value}")


_MARGINS_FORMAT = " (point décimal, marges séparées par des virgules : 0,0.05,0.1)"


def parse_margins(text: str | None) -> tuple[float, ...]:
    """Marges de la cascade (``0,0.05,0.1`` : virgules entre les marges, point décimal) ;
    chacune dans [0, 0,5], deux décimales au plus (identifiant de la cascade)."""
    if text is None:
        return DEFAULT_MARGINS
    margins = set()
    for part in text.split(","):
        if not part.strip():
            continue
        try:
            value = float(part)
        except ValueError:
            raise config.ConfigError(
                f"--cascade-margins : nombre attendu, pas {part!r}{_MARGINS_FORMAT}"
            ) from None
        if not 0 <= value <= 0.5:
            raise config.ConfigError(
                f"--cascade-margins : marge hors de [0, 0.5] : {part.strip()}{_MARGINS_FORMAT}"
            )
        if abs(value * 100 - round(value * 100)) > 1e-9:
            raise config.ConfigError(
                f"--cascade-margins : deux décimales au plus (identifiant de la cascade) : "
                f"{part.strip()}{_MARGINS_FORMAT}"
            )
        margins.add(round(value, 2))
    if not margins:
        raise config.ConfigError(
            f"--cascade-margins : au moins une marge attendue{_MARGINS_FORMAT}"
        )
    return tuple(sorted(margins))


# -- calibrate ------------------------------------------------------------------------------


def calibrate_campaign(
    campaign: str,
    *,
    min_agreement: float | None = None,
    max_qwen_bias: float | None = None,
    margins: str | None = None,
    projected_judgments: int = DEFAULT_PROJECTED_JUDGMENTS,
    jury: str | Sequence[str] | None = None,
) -> Path:
    """Calcule et écrit le rapport de calibration ; rend le chemin de ``calibration-report.md``.

    ``jury`` (``--jury``, story I) : juges listés dans une section « Jury » (accord de chacun avec
    les étiquettes, refus, accord entre juges) ; ``None`` : rapport inchangé, octet pour octet.
    ``config.ConfigError`` (code 2) ; ``ReportError`` (code 1) : rien n'est écrit."""
    _check_threshold(min_agreement, "--min-agreement")
    _check_threshold(max_qwen_bias, "--max-qwen-bias")
    margin_values = parse_margins(margins)
    jury_ids = None if jury is None else _parse_jury(jury, "--jury")
    if projected_judgments < 1:
        raise config.ConfigError(
            f"--projected-judgments : entier ≥ 1 attendu ({projected_judgments})"
        )
    inputs = load_inputs(campaign, partial=True)
    units, _ = read_units(inputs)
    unit_keys = frozenset(unit.key for unit in units)
    judges = read_judges(campaign, inputs.generation_hash, unit_keys)
    labels = read_labels(campaign, unit_keys)
    strata = read_strata(campaign, units, judges)
    report = build_report(
        campaign=campaign,
        generation_manifest=inputs.generation_hash,
        units=units,
        judges=judges,
        labels=labels,
        min_agreement=min_agreement,
        max_qwen_bias=max_qwen_bias,
        margins=margin_values,
        projected_judgments=projected_judgments,
        strata=strata,
        jury=jury_ids,
    )
    target = paths.calibration_report_path(campaign, ".md")
    _write_atomic(
        {
            paths.calibration_report_path(campaign, ".json"): pretty_bytes(report),
            target: render_calibration(report).encode("utf-8"),
        }
    )
    _log_report(report, target)
    return target


def _log_report(report: Mapping[str, Any], target: Path) -> None:
    units, labels = report["units"], report["labels"]
    logger.info(
        "Unités jugeables : %d (Qwen %d, non-Qwen %d, comptage %d, privées %d)",
        units["total"],
        units["qwen"],
        units["non_qwen"],
        units["counting"],
        units["private"],
    )
    for judge in report["judges"]:
        logger.info(
            "Juge %s : %s, %d lignes, %d lots relevés",
            judge["id"],
            judge["status"],
            judge["lines"],
            judge["collected_batches"],
        )
    logger.info(
        "Étiquettes : %s, %d lignes, %d retenues, %d à étiqueter, %d indécidables, %d d'autres "
        "campagnes",
        "présentes" if labels["file_present"] else "absentes",
        labels["lines"],
        labels["used"],
        labels["to_label"],
        labels["undecidable"],
        labels["other_campaigns"],
    )
    logger.info(
        "Cascades : Haiku %s, Opus %s",
        report["cascade"]["status"],
        report["cascade_opus"]["status"],
    )
    proposal = report["proposal"]
    logger.info(
        "Proposition : %s",
        (
            "aucune (seuil non fixé)"
            if proposal is None
            else (proposal["id"] or "aucune configuration admissible")
        ),
    )
    logger.info("Rapport de calibration écrit dans %s", target.parent)


# -- calibrate-sample -----------------------------------------------------------------------


def _filled_lines(jsonl_path: Path, author: str | None = None) -> list[int]:
    """Numéros des lignes déjà saisies d'un ``labels-todo`` : toute saisie compte (``label``, mais
    aussi ``author``, ``labeled_at`` ou ``note`` posés avant le label). ``author`` : auteur
    prérempli d'un jeu d'annotateur, qui n'est pas une saisie."""
    if jsonl_path.exists():
        _check_hand_edited(jsonl_path)
    return [
        line_no
        for line_no, record in enumerate(_lines(jsonl_path, jsonl_path.name), start=1)
        if any(record.get(field) is not None for field in _TODO_FIELDS if field != "author")
        or record.get("author") not in (None, author)
    ]


def _check_unfilled(jsonl_path: Path, author: str | None = None) -> None:
    filled = _filled_lines(jsonl_path, author)
    if filled:
        raise ReportError(
            f"{jsonl_path.name} contient déjà des étiquettes (ligne {filled[0]}, "
            f"{len(filled)} au total) : l'ajouter à labels.jsonl ou le déplacer avant un "
            "nouveau tirage"
        )


def _complete_judges(judges: Mapping[str, JudgeData], public_keys: set[str]) -> list[JudgeData]:
    """Juges concordants hors rejeu qui ont une ligne pour chaque unité publique ; les autres
    (partiel : plafond de coût, arrêt) sont ignorés, avec leur couverture."""
    restricting = []
    for judge_id, data in sorted(judges.items()):
        if not data.present or judge_id.endswith(REPLAY_SUFFIX):
            continue
        verdicts = data.verdicts or {}
        covered = sum(1 for key in public_keys if key in verdicts)
        if covered < len(public_keys):
            logger.info(
                "judgment-%s partiel (%d unités publiques sur %d) : ignoré pour réduire le "
                "réservoir",
                judge_id,
                covered,
                len(public_keys),
            )
            continue
        restricting.append(data)
    return restricting


def _item_texts(
    inputs: CampaignInputs, records: Mapping[str, Any], drawn: Sequence[Unit]
) -> list[dict[str, Any]]:
    """Textes de chaque item (numéro = rang dans ``drawn``) : seuls ceux que voit l'annotateur."""
    items = []
    for number, unit in enumerate(drawn, start=1):
        question = inputs.questions[unit.question_id]
        criterion = next(c for c in question["criteria"] if c["id"] == unit.criterion)
        items.append(
            {
                "number": number,
                "question_id": unit.question_id,
                "track": unit.track,
                "criterion": unit.criterion,
                "criterion_question": criterion["question"],
                "instruction": render_instruction(question["messages"]),
                "answer": final_answer(records[unit.generation_key]["output"]),
            }
        )
    return items


def _label_bytes(drawn: Sequence[Unit], author: str | None) -> bytes:
    """Lignes ``qb.label/1`` vides, ``author`` prérempli (jeu d'un annotateur) ou nul."""
    return b"".join(
        canonical_bytes(
            {
                "schema": "qb.label/1",
                "key": unit.key,
                "label": None,
                "author": author,
                "labeled_at": None,
                "note": None,
            }
        )
        + b"\n"
        for unit in drawn
    )


def _sample_items(
    inputs: CampaignInputs, records: Mapping[str, Any], drawn: Sequence[Unit], todo_stem: str | None
) -> tuple[bytes, bytes]:
    """Octets du ``.jsonl`` (lignes ``qb.label/1`` vides) et du ``.md`` (rang = numéro d'item)."""
    items = _item_texts(inputs, records, drawn)
    markdown = render_labels_todo(inputs.campaign, items, todo_stem=todo_stem).encode("utf-8")
    return _label_bytes(drawn, None), markdown


def export_fingerprint(keys: Sequence[Unit] | Sequence[str]) -> str:
    """Empreinte de la liste ordonnée des clés d'un jeu d'annotateur, embarquée dans sa page et
    recopiée dans l'en-tête de l'export : ``calibrate-import`` refuse un export d'un autre jeu.
    Un ``sha256`` ne révèle aucune clé."""
    return sha256_hex(["calibration-export", [k if isinstance(k, str) else k.key for k in keys]])


def _parse_jury(strata: str | Sequence[str], option: str = "--strata") -> list[str]:
    ids = (
        [part.strip() for part in strata.split(",")]
        if isinstance(strata, str)
        else [str(part).strip() for part in strata]
    )
    if not ids or any(not judge_id for judge_id in ids):
        raise config.ConfigError(f"{option} : liste de juges séparés par des virgules attendue")
    for judge_id in ids:
        try:
            paths.check_id(judge_id, "juge")
        except ValueError as exc:
            raise config.ConfigError(f"{option} : {exc}") from None
    duplicates = sorted({judge_id for judge_id in ids if ids.count(judge_id) > 1})
    if duplicates:
        raise config.ConfigError(f"{option} : juge en double ({', '.join(duplicates)})")
    return ids


def _parse_annotators(annotators: str | Sequence[str]) -> list[str]:
    ids = (
        [part.strip() for part in annotators.split(",")]
        if isinstance(annotators, str)
        else [str(part).strip() for part in annotators]
    )
    for annotator in ids:
        if not ANNOTATOR_RE.fullmatch(annotator):
            raise config.ConfigError(
                f"--annotators : motif ^[A-Za-z0-9][A-Za-z0-9_-]{{0,31}}$ attendu ({annotator!r})"
            )
    if len(ids) < 2:
        raise config.ConfigError("--annotators : au moins deux pseudonymes attendus")
    # Windows ne distingue pas A1 de a1 : leurs fichiers se confondraient.
    folded = [annotator.lower() for annotator in ids]
    duplicates = sorted({a for a, f in zip(ids, folded, strict=True) if folded.count(f) > 1})
    if duplicates:
        raise config.ConfigError(f"--annotators : pseudonyme en double ({', '.join(duplicates)})")
    return ids


def _check_jury(
    jury: Sequence[str], judges: Mapping[str, JudgeData], public_keys: set[str]
) -> None:
    for judge_id in jury:
        if judge_id.endswith(REPLAY_SUFFIX):
            raise config.ConfigError(f"--strata : le juge {judge_id} est un rejeu, exclu du jury")
        data = judges.get(judge_id)
        if data is None or data.status == "absent":
            raise config.ConfigError(f"--strata : le juge {judge_id} est absent de la campagne")
        if not data.present:
            raise config.ConfigError(
                f"--strata : le juge {judge_id} est discordant (jugement d'un autre manifeste "
                "de génération)"
            )
        covered = sum(1 for key in public_keys if key in (data.verdicts or {}))
        if covered < len(public_keys):
            raise config.ConfigError(
                f"--strata : le juge {judge_id} est partiel ({covered} unités publiques "
                f"sur {len(public_keys)})"
            )


def _sample_manifests(campaign: str) -> list[dict[str, Any]]:
    """Manifestes d'échantillon de la même campagne, par nom de fichier (le motif
    ``sample-<c>-*.json`` peut attraper une autre campagne : le champ ``campaign`` tranche)."""
    documents: list[dict[str, Any]] = []
    directory = paths.calibration_dir()
    if not directory.is_dir():
        return documents
    for path in sorted(directory.glob(f"sample-{paths.check_id(campaign, 'campagne')}-*.json")):
        try:
            document = json.loads(path.read_bytes().decode("utf-8"))
            validate(document)
        except (OSError, ValueError, SchemaValidationError) as exc:
            raise ReportError(f"{path.name} : manifeste d'échantillon illisible ({exc})") from None
        if document.get("schema") != SAMPLE_SCHEMA or document["campaign"] != campaign:
            continue
        document = dict(document)
        document["_file"] = path.name
        documents.append(document)
    return documents


def _sampled_keys(campaign: str) -> set[str]:
    """Clés déjà tirées par les manifestes d'échantillon de la même campagne."""
    keys: set[str] = set()
    for document in _sample_manifests(campaign):
        for stratum in document["strata"].values():
            keys.update(stratum["keys"])
    return keys


def read_strata(
    campaign: str, units: Sequence[Unit], judges: Mapping[str, JudgeData]
) -> Strata | None:
    """Strates de la pondération : ``None`` sans manifeste d'échantillon. Jury du premier
    manifeste par nom de fichier (avertissement si les jurys diffèrent) ; strate de chaque unité
    recalculée depuis les verdicts actuels du jury, comme au tirage."""
    documents = _sample_manifests(campaign)
    if not documents:
        return None
    juries = [tuple(item["id"] for item in document["jury"]) for document in documents]
    jury = juries[0]
    if any(other != jury for other in juries):
        logger.warning(
            "Manifestes d'échantillon de jurys différents : jury du premier (%s) retenu : %s",
            documents[0]["_file"],
            ", ".join(jury),
        )
    names = tuple(document["_file"] for document in documents)
    recorded = tuple(
        (
            document["_file"],
            int(document["strata"]["false"]["population"]),
            int(document["strata"]["true"]["population"]),
            other == jury,
        )
        for document, other in zip(documents, juries, strict=True)
    )
    assignment = assign_strata(units, jury, judges)
    if assignment is None:
        logger.warning(
            "Jury %s : un juge est absent ou discordant, pondération par strate impossible",
            ", ".join(jury),
        )
        return Strata(jury, names, {}, "jury_unavailable", recorded)
    sizes = {name: sum(1 for s in assignment.values() if s == name) for name in ("false", "true")}
    for name, recorded_false, recorded_true, same_jury in recorded:
        if same_jury and (recorded_false, recorded_true) != (sizes["false"], sizes["true"]):
            logger.warning(
                "%s : tailles de strate au tirage (faux %d, vrai %d) différentes des tailles "
                "recalculées (faux %d, vrai %d) : poids de la pondération à vérifier",
                name,
                recorded_false,
                recorded_true,
                sizes["false"],
                sizes["true"],
            )
    return Strata(jury, names, assignment, recorded=recorded)


def _todo_keys(campaign: str, skip: Sequence[Path]) -> set[str]:
    """Clés de la campagne présentes dans un ``labels-todo-<c>*.jsonl``, simple ou d'annotateur,
    rempli ou non (un jeu rempli à moitié n'est pas encore dans ``labels.jsonl``). Le motif de nom
    peut attraper une autre campagne : le préfixe ``<c>|`` de la clé tranche. ``skip`` : fichiers
    que le tirage en cours va réécrire."""
    keys: set[str] = set()
    directory = paths.calibration_dir()
    if not directory.is_dir():
        return keys
    prefix = f"{campaign}|"
    for path in sorted(
        directory.glob(f"labels-todo-{paths.check_id(campaign, 'campagne')}*.jsonl")
    ):
        if path in skip:
            continue
        _check_hand_edited(path)
        for line_no, record in enumerate(_lines(path, path.name), start=1):
            _validated(record, "qb.label/1", f"{path.name} ligne {line_no}")
            if record["key"].startswith(prefix):
                keys.add(record["key"])
    return keys


def _group_counts(units: Sequence[Unit]) -> dict[str, int]:
    return {
        "qwen": sum(1 for unit in units if unit.qwen),
        "non_qwen": sum(1 for unit in units if not unit.qwen),
    }


def calibrate_sample(
    campaign: str,
    *,
    size: int = DEFAULT_SAMPLE_SIZE,
    seed: int = DEFAULT_SEED,
    strata: str | Sequence[str] | None = None,
    false_share: float | None = None,
    name: str | None = None,
    annotators: str | Sequence[str] | None = None,
) -> Path:
    """Tire l'échantillon à étiqueter et écrit ``labels-todo-<c>.{jsonl,md}`` ; rend le chemin
    du ``.md``. Avec ``strata`` (jury de juges) : tirage stratifié par consensus, fichiers
    ``labels-todo-<c>-<name>.{jsonl,md}`` et manifeste ``sample-<c>-<name>.json``. Avec
    ``annotators`` (pseudonymes, exige ``strata``) : un seul tirage, mais un jeu
    ``labels-todo-<c>-<name>-<A>.{jsonl,md,html}`` par annotateur, dans son propre ordre, à la
    place du fichier unique ; rend le ``.md`` du premier annotateur.
    ``config.ConfigError`` (code 2) ; ``ReportError`` (code 1) : rien n'est écrit."""
    if size < 1:
        raise config.ConfigError(f"--size : entier ≥ 1 attendu ({size})")
    jury: list[str] | None = None
    if strata is None:
        if name is not None or false_share is not None:
            raise config.ConfigError("--name et --false-share n'ont de sens qu'avec --strata")
        if annotators is not None:
            raise config.ConfigError("--annotators n'a de sens qu'avec --strata")
    else:
        jury = _parse_jury(strata)
        if name is None:
            raise config.ConfigError("--name est obligatoire avec --strata")
        if not SAMPLE_NAME_RE.fullmatch(name):
            raise config.ConfigError(
                f"--name : motif ^[a-z0-9][a-z0-9-]{{0,31}}$ attendu ({name!r})"
            )
        if false_share is None:
            false_share = DEFAULT_FALSE_SHARE
        if not 0 <= false_share <= 1:
            raise config.ConfigError(f"--false-share : valeur dans [0, 1] attendue ({false_share})")
    annotator_ids = _parse_annotators(annotators) if annotators is not None else None
    jsonl_path = paths.labels_todo_path(campaign, ".jsonl", name)
    target = paths.labels_todo_path(campaign, ".md", name)
    manifest_path = paths.sample_manifest_path(campaign, name) if name is not None else None
    if manifest_path is not None and manifest_path.exists():
        raise ReportError(f"{manifest_path.name} existe déjà : choisir un autre --name")
    if annotator_ids is None:
        _check_unfilled(jsonl_path)
    else:
        for annotator in annotator_ids:
            # « <nom>-<A> » peut être le nom d'un autre échantillon : ne pas réécrire ses fichiers.
            clash = paths.sample_manifest_path(campaign, f"{name}-{annotator}")
            if clash.exists():
                raise ReportError(
                    f"{clash.name} existe : les fichiers de l'annotateur {annotator} prendraient "
                    "son nom ; choisir un autre --name"
                )
            _check_unfilled(paths.labels_todo_path(campaign, ".jsonl", name, annotator), annotator)
    inputs = load_inputs(campaign, partial=True)
    units, records = read_units(inputs)
    unit_keys = frozenset(unit.key for unit in units)
    judges = read_judges(campaign, inputs.generation_hash, unit_keys)
    public = [unit for unit in units if not unit.private]
    public_keys = {unit.key for unit in public}
    if jury is not None:
        _check_jury(jury, judges, public_keys)
    # Seul un juge concordant hors rejeu qui a une ligne pour chaque unité publique restreint le
    # réservoir, aux clés où il rend un verdict booléen ; un juge partiel (plafond de coût,
    # arrêt) la ramènerait à quelques modèles : ignoré, avec sa couverture.
    restricting = _complete_judges(judges, public_keys)
    if not restricting:
        logger.warning(
            "Aucun juge complet : réservoir non réduit aux unités notées (toutes les unités "
            "publiques)"
        )
    reservoir = [
        unit
        for unit in public
        if all((data.verdicts or {})[unit.key].verdict is not None for data in restricting)
    ]
    total = len(reservoir)
    population = list(reservoir)
    labels = read_labels(campaign, unit_keys)
    already = [unit for unit in reservoir if unit.key in labels.campaign_keys]
    if already:
        reservoir = [unit for unit in reservoir if unit.key not in labels.campaign_keys]
        logger.info("%d unités déjà présentes dans labels.jsonl : écartées", len(already))
    sampled = 0
    if jury is not None:
        previous = _sampled_keys(campaign)
        rewritten = (
            [paths.labels_todo_path(campaign, ".jsonl", name)]
            if annotator_ids is None
            else [
                paths.labels_todo_path(campaign, ".jsonl", name, annotator)
                for annotator in annotator_ids
            ]
        )
        pending = _todo_keys(campaign, rewritten)
        before = len(reservoir)
        by_todo = sum(1 for unit in reservoir if unit.key in pending and unit.key not in previous)
        reservoir = [unit for unit in reservoir if unit.key not in previous | pending]
        sampled = before - len(reservoir)
        logger.info(
            "%d unités déjà tirées par un manifeste d'échantillon de la campagne ou présentes "
            "dans un labels-todo : écartées (dont %d seulement par un labels-todo)",
            sampled,
            by_todo,
        )
    logger.info(
        "Réservoir : %d unités jugeables publiques sur %d%s",
        len(reservoir),
        len(units),
        (
            " (verdicts booléens de " + ", ".join(data.id for data in restricting) + ")"
            if restricting
            else ""
        ),
    )
    if not reservoir:
        raise ReportError(
            f"aucune unité jugeable à échantillonner dans la campagne {campaign}"
            + (" (toutes déjà présentes dans labels.jsonl)" if already else "")
        )
    if jury is not None:
        assert name is not None and false_share is not None and manifest_path is not None
        return _sample_stratified(
            inputs,
            records,
            judges,
            reservoir,
            jury=jury,
            size=size,
            seed=seed,
            false_share=false_share,
            name=name,
            annotators=annotator_ids,
            population=population,
            restricting=restricting,
            counts={"total": total, "excluded_labeled": len(already), "excluded_sampled": sampled},
        )
    sample = draw_sample(reservoir, size, seed)
    for model in sorted(sample.quotas):
        if sample.drawn[model] < sample.quotas[model]:
            logger.warning(
                "Modèle %s : quota de %d non atteint, %d critères tirés (tout le modèle)",
                model,
                sample.quotas[model],
                sample.drawn[model],
            )
    jsonl_bytes, markdown = _sample_items(inputs, records, sample.items, None)
    # Un seul _write_atomic : le .jsonl et le .md (rang = numéro d'item) restent accordés.
    _write_atomic({jsonl_path: jsonl_bytes, target: markdown})
    logger.info(
        "Échantillon de %d critères (taille demandée %d, graine %d) : Qwen %d, non-Qwen %d ; "
        "par modèle : %s",
        len(sample.items),
        size,
        seed,
        sum(1 for unit in sample.items if unit.qwen),
        sum(1 for unit in sample.items if not unit.qwen),
        ", ".join(
            f"{model} {sample.drawn[model]}/{sample.quotas[model]}"
            for model in sorted(sample.quotas)
        ),
    )
    logger.info("Échantillon écrit dans %s et %s", jsonl_path, target)
    return target


def _sample_stratified(
    inputs: CampaignInputs,
    records: Mapping[str, Any],
    judges: Mapping[str, JudgeData],
    reservoir: Sequence[Unit],
    *,
    jury: Sequence[str],
    size: int,
    seed: int,
    false_share: float,
    name: str,
    annotators: Sequence[str] | None,
    population: Sequence[Unit],
    restricting: Sequence[JudgeData],
    counts: Mapping[str, int],
) -> Path:
    """Strate « false » : plus de la moitié du jury dit faux ; sinon « true » (égalité d'un jury
    pair comprise). Quotas ``floor(size × F + 0.5)`` et reste ; ``draw_sample`` par strate."""
    campaign = inputs.campaign

    def stratum_of(unit: Unit) -> str:
        false_votes = sum(
            1 for judge_id in jury if not (judges[judge_id].verdicts or {})[unit.key].verdict
        )
        return "false" if false_votes * 2 > len(jury) else "true"

    # Population : réservoir avant exclusion des clés déjà étiquetées ou tirées ; ses tailles
    # par strate servent à la pondération (N_s), le pool (après exclusion) au tirage.
    populations: dict[str, list[Unit]] = {"false": [], "true": []}
    for unit in population:
        populations[stratum_of(unit)].append(unit)
    pools: dict[str, list[Unit]] = {"false": [], "true": []}
    for unit in reservoir:
        pools[stratum_of(unit)].append(unit)
    n_false = math.floor(size * false_share + 0.5)
    quotas = {"false": n_false, "true": size - n_false}
    drawn_units: list[Unit] = []
    strata: dict[str, Any] = {}
    for stratum in ("false", "true"):
        pool, quota = pools[stratum], quotas[stratum]
        chosen = draw_sample(pool, quota, seed).items if pool and quota else []
        drawn_units.extend(chosen)
        strata[stratum] = {
            "population": len(populations[stratum]),
            "population_by_group": _group_counts(populations[stratum]),
            "pool": len(pool),
            "pool_by_group": _group_counts(pool),
            "quota": quota,
            "drawn": len(chosen),
            "drawn_by_group": _group_counts(chosen),
            "keys": sorted(unit.key for unit in chosen),
        }
        logger.info(
            "Strate %s : %d unités dans le réservoir (Qwen %d, non-Qwen %d) ; quota %d, "
            "tirées %d (Qwen %d, non-Qwen %d)",
            stratum,
            len(pool),
            strata[stratum]["pool_by_group"]["qwen"],
            strata[stratum]["pool_by_group"]["non_qwen"],
            quota,
            len(chosen),
            strata[stratum]["drawn_by_group"]["qwen"],
            strata[stratum]["drawn_by_group"]["non_qwen"],
        )
        if len(chosen) < quota:
            logger.warning(
                "Strate %s : quota de %d non atteint, %d critères tirés (pas de report sur "
                "l'autre strate)",
                stratum,
                quota,
                len(chosen),
            )
    drawn_units = order_items(drawn_units, seed)
    manifest_path = paths.sample_manifest_path(campaign, name)
    files: dict[Path, bytes] = {}
    if annotators is None:
        jsonl_path = paths.labels_todo_path(campaign, ".jsonl", name)
        target = paths.labels_todo_path(campaign, ".md", name)
        files[jsonl_path], files[target] = _sample_items(
            inputs, records, drawn_units, jsonl_path.stem
        )
    else:
        # Un seul tirage ; chaque annotateur reçoit les mêmes clés dans son propre ordre.
        for annotator in annotators:
            ordered = order_items_for(drawn_units, seed, annotator)
            jsonl_path = paths.labels_todo_path(campaign, ".jsonl", name, annotator)
            target = paths.labels_todo_path(campaign, ".md", name, annotator)
            items = _item_texts(inputs, records, ordered)
            files[jsonl_path] = _label_bytes(ordered, annotator)
            files[target] = render_labels_todo(
                campaign, items, todo_stem=jsonl_path.stem, annotator=annotator
            ).encode("utf-8")
            files[paths.labels_todo_path(campaign, ".html", name, annotator)] = (
                render_labeling_page(campaign, name, annotator, items, export_fingerprint(ordered))
            )
        target = paths.labels_todo_path(campaign, ".md", name, annotators[0])
    document = {
        "schema": SAMPLE_SCHEMA,
        "campaign": campaign,
        "name": name,
        "seed": seed,
        "size": size,
        "false_share": false_share,
        "generation_manifest": inputs.generation_hash,
        "jury": [
            {"id": judge_id, "manifest_hash": judges[judge_id].manifest_hash} for judge_id in jury
        ],
        "restricting": [
            {"id": data.id, "manifest_hash": data.manifest_hash} for data in restricting
        ],
        "reservoir": dict(counts),
        "strata": strata,
        "annotators": list(annotators) if annotators is not None else None,
    }
    validate(document)
    files[manifest_path] = canonical_bytes(document)
    _write_atomic(files)
    logger.info(
        "Échantillon stratifié de %d critères (taille demandée %d, graine %d, jury %s) écrit "
        "dans %s",
        len(drawn_units),
        size,
        seed,
        ", ".join(jury),
        ", ".join(str(path) for path in files),
    )
    if annotators is not None:
        logger.info(
            "Annotateurs %s : remettre à chacun sa seule page .html (le .md en est une copie "
            "texte, à l'aveugle) ; le .jsonl, qui porte les clés et donc les modèles, reste chez "
            "qui coordonne : calibrate-import y verse l'export de la page ; les étiquettes "
            "s'ajoutent à calibration/labels.jsonl à la fin, par Anaël seul",
            ", ".join(annotators),
        )
    return target


# -- CLI ------------------------------------------------------------------------------------


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--campaign", required=True, help="identifiant de la campagne")
    parser.add_argument(
        "--min-agreement",
        type=float,
        default=None,
        metavar="X",
        help="accord minimal dans [0, 1] (aucune valeur par défaut : « seuil non fixé »)",
    )
    parser.add_argument(
        "--max-qwen-bias",
        type=float,
        default=None,
        metavar="Y",
        help="biais Qwen maximal en valeur absolue dans [0, 1] (aucune valeur par défaut)",
    )
    parser.add_argument(
        "--cascade-margins",
        default=None,
        metavar="M1,M2,…",
        help="marges des cascades Winnow → Haiku et Winnow → Opus dans [0, 0.5], séparées par des virgules "
        "(défaut : 0,0.05,…,0.5)",
    )
    parser.add_argument(
        "--projected-judgments",
        type=int,
        default=DEFAULT_PROJECTED_JUDGMENTS,
        metavar="N",
        help=f"jugements de la projection du coût (défaut : {DEFAULT_PROJECTED_JUDGMENTS})",
    )
    parser.add_argument(
        "--jury",
        nargs="?",
        const=",".join(DEFAULT_JURY),
        default=None,
        metavar="ID,ID,…",
        help="juges à comparer dans une section « Jury » (accord de chacun avec les étiquettes, "
        f"refus, accord entre juges ; sans valeur : {','.join(DEFAULT_JURY)}) ; sans --jury, "
        "rapport inchangé",
    )


def _configure_sample(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--campaign", required=True, help="identifiant de la campagne")
    parser.add_argument(
        "--size",
        type=int,
        default=DEFAULT_SAMPLE_SIZE,
        metavar="N",
        help=f"nombre de critères à étiqueter (défaut : {DEFAULT_SAMPLE_SIZE})",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SEED,
        metavar="S",
        help=f"graine du tirage (défaut : {DEFAULT_SEED})",
    )
    parser.add_argument(
        "--strata",
        nargs="?",
        const=",".join(DEFAULT_JURY),
        default=None,
        metavar="JURY",
        help="tirage stratifié par consensus d'un jury de juges (identifiants séparés par des "
        f"virgules ; sans valeur : {','.join(DEFAULT_JURY)}) ; exige --name",
    )
    parser.add_argument(
        "--false-share",
        type=float,
        default=None,
        metavar="F",
        help=f"part de la strate « false » dans [0, 1] (défaut : {DEFAULT_FALSE_SHARE} ; avec "
        "--strata seulement)",
    )
    parser.add_argument(
        "--name",
        default=None,
        metavar="NOM",
        help="nom de l'échantillon stratifié (^[a-z0-9][a-z0-9-]{0,31}$ ; avec --strata seulement)",
    )
    parser.add_argument(
        "--annotators",
        default=None,
        metavar="A1,A2,…",
        help="pseudonymes des annotateurs (au moins deux, ^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$) : un "
        "jeu labels-todo-<c>-<nom>-<A>.{jsonl,md,html} à l'aveugle par annotateur ; avec --strata "
        "seulement",
    )


def _execute(command: str, campaign: str, action: Any, refused: str) -> int:
    try:
        log_file = paths.log_path(campaign, command)
    except ValueError as exc:
        setup_logging(command, None)
        logger.error("%s", exc)
        return 2
    setup_logging(command, log_file)
    try:
        action()
    except config.ConfigError as exc:
        logger.error("Configuration invalide : %s", exc)
        return 2
    except ReportError as exc:
        logger.error("%s, rien n'est écrit : %s", refused, exc)
        return 1
    return 0


def _run(args: argparse.Namespace) -> int:
    return _execute(
        COMMAND,
        args.campaign,
        lambda: calibrate_campaign(
            args.campaign,
            min_agreement=args.min_agreement,
            max_qwen_bias=args.max_qwen_bias,
            margins=args.cascade_margins,
            projected_judgments=args.projected_judgments,
            jury=args.jury,
        ),
        "Calibration refusée",
    )


def _run_sample(args: argparse.Namespace) -> int:
    return _execute(
        SAMPLE_COMMAND,
        args.campaign,
        lambda: calibrate_sample(
            args.campaign,
            size=args.size,
            seed=args.seed,
            strata=args.strata,
            false_share=args.false_share,
            name=args.name,
            annotators=args.annotators,
        ),
        "Échantillon refusé",
    )


CALIBRATE = (
    COMMAND,
    "Calibration du juge (accord avec les étiquettes, biais Qwen, coût, cascades Winnow → Haiku et Opus, "
    "stabilité au rejeu) : écrit campaigns/<c>/calibration-report.{md,json} (lecture seule, "
    "sans réseau ni verrou)",
    _configure,
    _run,
)

CALIBRATE_SAMPLE = (
    SAMPLE_COMMAND,
    "Échantillon de critères à étiqueter : écrit calibration/labels-todo-<c>.{jsonl,md} "
    "(avec --strata --name : labels-todo-<c>-<nom>.{jsonl,md} et sample-<c>-<nom>.json ; avec "
    "--annotators : labels-todo-<c>-<nom>-<A>.{jsonl,md,html} par annotateur, à l'aveugle) "
    "(lecture seule, sans réseau ni verrou)",
    _configure_sample,
    _run_sample,
)
