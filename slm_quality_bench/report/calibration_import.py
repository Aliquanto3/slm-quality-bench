"""Sous-commande ``calibrate-import`` (story 11.2) : remplit le ``labels-todo-<c>-<nom>-<A>.jsonl``
d'un annotateur depuis l'export de sa page d'étiquetage (``labels-export-<c>-<nom>-<A>.jsonl``).

``calibrate-import --campaign <c> --name <nom> --annotator <A> --file <export.jsonl>``. Première
ligne de l'export : l'en-tête ``{"annotator", "campaign", "keys_sha256", "name"}`` écrit par la
page, comparé au jeu visé (``keys_sha256`` = ``export_fingerprint`` des clés du ``.jsonl``, dans
son ordre) : un export d'un autre annotateur, d'un autre échantillon ou d'un jeu retiré est
refusé. Lignes suivantes : ``{"item": n, "label": true|false|"undecidable", "labeled_at":
"AAAA-MM-JJ" ou "AAAA-MM-JJTHH:MM:SSZ", "note": texte|null}``, ``n`` = rang de la ligne dans le
``.jsonl`` de l'annotateur. Les items non exportés restent tels quels ; ``author`` garde le
pseudonyme. Import répétable : l'export de la page est cumulatif ; un item déjà rempli doit y
revenir à l'identique (sinon refus), les autres sont complétés.

Écriture atomique de ce seul ``.jsonl``. Jamais d'écriture de ``labels.jsonl`` (AD-2 : Anaël en
reste l'unique écrivain) : le journal rappelle de les y ajouter à la fin. Lecture seule ailleurs,
sans réseau ni verrou.

Codes de sortie : 0 ; 1 si l'export est invalide (BOM, ligne qui n'est pas du JSON ou dernière
ligne sans fin de ligne, champ inconnu ou manquant, numéro d'item inexistant ou en double, valeur
ou date impossible, export vide, en-tête absent ou d'un autre jeu), si le ``.jsonl`` de
l'annotateur est absent, porte un autre auteur, ou si un item déjà rempli change : rien n'est
écrit ; 2 si un réglage est invalide (pseudonyme, nom, identifiant de campagne).
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path
from typing import Any

from ..common import config, paths
from ..common.canonical import canonical_bytes
from .calibration import (
    ANNOTATOR_RE,
    SAMPLE_NAME_RE,
    _check_hand_edited,
    _check_labeled_at,
    _execute,
    export_fingerprint,
)
from .inputs import ReportError
from .pilot_commands import _lines, _validated, _write_atomic

logger = logging.getLogger(__name__)

IMPORT_COMMAND = "calibrate-import"
_EXPORT_FIELDS = {"item", "label", "labeled_at", "note"}
_HEADER_FIELDS = ("annotator", "campaign", "keys_sha256", "name")


def _read_export(path: Path, expected: dict[str, str], count: int) -> list[dict[str, Any]]:
    """Lignes d'items de l'export, validées. ``expected`` : en-tête attendu ; ``count`` = nombre
    d'items du jeu de l'annotateur."""
    if not path.is_file():
        raise ReportError(f"export absent : {path}")
    _check_hand_edited(path)
    lines = _lines(path, path.name)
    if not lines:
        raise ReportError(f"{path.name} : export vide")
    header = lines[0]
    if not isinstance(header, dict) or set(header) != set(_HEADER_FIELDS):
        raise ReportError(
            f"{path.name} ligne 1 : en-tête annotator, campaign, keys_sha256 et name attendu "
            "(export d'une page de calibrate-sample --annotators)"
        )
    for field in _HEADER_FIELDS:
        if header[field] != expected[field]:
            raise ReportError(
                f"{path.name} : export d'un autre jeu ({field} {header[field]!r}, attendu "
                f"{expected[field]!r})"
            )
    records = lines[1:]
    if not records:
        raise ReportError(f"{path.name} : export vide (aucun item)")
    seen: set[int] = set()
    for line_no, record in enumerate(records, start=2):
        where = f"{path.name} ligne {line_no}"
        if not isinstance(record, dict) or set(record) != _EXPORT_FIELDS:
            raise ReportError(f"{where} : champs item, label, labeled_at et note exigés")
        item, label, labeled_at, note = (record[f] for f in ("item", "label", "labeled_at", "note"))
        if not isinstance(item, int) or isinstance(item, bool) or not 1 <= item <= count:
            raise ReportError(f"{where} : item {item!r} inexistant (1 à {count})")
        if item in seen:
            raise ReportError(f"{where} : item {item} en double")
        seen.add(item)
        if not (label is True or label is False or label == "undecidable"):
            raise ReportError(f"{where} : label {label!r} invalide (true, false, undecidable)")
        if not isinstance(labeled_at, str):
            raise ReportError(f"{where} : labeled_at absent ou invalide")
        if note is not None and not isinstance(note, str):
            raise ReportError(f"{where} : note invalide (texte ou null)")
    return records


def calibrate_import(campaign: str, *, name: str, annotator: str, file: Path) -> Path:
    """Remplit le ``.jsonl`` de l'annotateur ; rend son chemin.

    ``config.ConfigError`` (code 2) ; ``ReportError`` (code 1) : rien n'est écrit."""
    if not SAMPLE_NAME_RE.fullmatch(name):
        raise config.ConfigError(f"--name : motif ^[a-z0-9][a-z0-9-]{{0,31}}$ attendu ({name!r})")
    if not ANNOTATOR_RE.fullmatch(annotator):
        raise config.ConfigError(
            f"--annotator : motif ^[A-Za-z0-9][A-Za-z0-9_-]{{0,31}}$ attendu ({annotator!r})"
        )
    todo = paths.labels_todo_path(campaign, ".jsonl", name, annotator)
    if not todo.is_file():
        raise ReportError(f"{todo.name} absent : lancer calibrate-sample --annotators avant")
    _check_hand_edited(todo)
    todo_lines = _lines(todo, todo.name)
    for line_no, record in enumerate(todo_lines, start=1):
        where = f"{todo.name} ligne {line_no}"
        _validated(record, "qb.label/1", where)
        if record["author"] != annotator:
            raise ReportError(f"{where} : auteur {record['author']!r} au lieu de {annotator!r}")
    expected = {
        "annotator": annotator,
        "campaign": campaign,
        "keys_sha256": export_fingerprint([record["key"] for record in todo_lines]),
        "name": name,
    }
    exported = _read_export(file, expected, len(todo_lines))
    # Date réelle, puis ligne complète au schéma ; les erreurs citent la ligne de l'export. Un
    # item déjà rempli (import précédent) doit revenir à l'identique.
    new = []
    for line_no, record in enumerate(exported, start=2):
        where = f"{file.name} ligne {line_no}"
        current = todo_lines[record["item"] - 1]
        if any(current[field] is not None for field in ("label", "labeled_at", "note")):
            if _label_fields(current) != _label_fields(record):
                raise ReportError(
                    f"{where} : item {record['item']} déjà importé avec une autre valeur "
                    f"({_label_fields(current)}) ; rien n'est remplacé"
                )
            continue
        merged = {**current, **_label_fields(record)}
        _validated(merged, "qb.label/1", where)
        _check_labeled_at(record["labeled_at"], where)
        new.append(record)
    for record in new:
        todo_lines[record["item"] - 1].update(_label_fields(record))
    if new:
        _write_atomic({todo: b"".join(canonical_bytes(line) + b"\n" for line in todo_lines)})
    logger.info(
        "Export de %s importé dans %s : %d nouveaux items étiquetés (%d vrais, %d faux, "
        "%d indécidables), %d déjà importés à l'identique ; %d sur %d remplis",
        annotator,
        todo,
        len(new),
        sum(1 for r in new if r["label"] is True),
        sum(1 for r in new if r["label"] is False),
        sum(1 for r in new if r["label"] == "undecidable"),
        len(exported) - len(new),
        sum(1 for line in todo_lines if line["label"] is not None),
        len(todo_lines),
    )
    logger.info(
        "labels.jsonl n'est pas modifié : en dernier, ajouter les lignes de %s à la fin de %s, "
        "sans le remplacer",
        todo.name,
        paths.labels_path(),
    )
    return todo


def _label_fields(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "label": record["label"],
        "labeled_at": record["labeled_at"],
        "note": record["note"],
    }


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--campaign", required=True, help="identifiant de la campagne")
    parser.add_argument("--name", required=True, metavar="NOM", help="nom de l'échantillon")
    parser.add_argument(
        "--annotator", required=True, metavar="A", help="pseudonyme de l'annotateur"
    )
    parser.add_argument(
        "--file",
        required=True,
        type=Path,
        metavar="EXPORT",
        help="export de la page d'étiquetage (labels-export-<c>-<nom>-<A>.jsonl)",
    )


def _run(args: argparse.Namespace) -> int:
    return _execute(
        IMPORT_COMMAND,
        args.campaign,
        lambda: calibrate_import(
            args.campaign, name=args.name, annotator=args.annotator, file=args.file
        ),
        "Import refusé",
    )


CALIBRATE_IMPORT = (
    IMPORT_COMMAND,
    "Importe l'export de la page d'étiquetage d'un annotateur dans son "
    "calibration/labels-todo-<c>-<nom>-<A>.jsonl (n'écrit jamais labels.jsonl ; lecture seule "
    "ailleurs, sans réseau ni verrou)",
    _configure,
    _run,
)
