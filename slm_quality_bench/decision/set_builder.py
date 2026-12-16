"""Construction du jeu de décision : ``build-decision-set --set <set>`` (AD-2, AD-4, AD-20).

Flux : lecture des sources du YAML de jeu (``sets/<set>.yaml`` : ``set``, ``seed``, ``sources:
[{source, count, per_type?, file?}]``) → échantillon par groupes entiers (graine
``[seed, "select", source]``) → tirage calib/test par groupe (``split.py``) → variantes des
items ``test`` (``variants.py``).

Écritures (le jeu se réécrit à l'identique : mêmes entrées et même graine, mêmes octets) :

- ``$QUALITY_BENCH_DATA/decision-sets/<set>/items.jsonl`` (bases et variantes, contenu privé) et
  ``build.log`` (empreintes ``sha256`` des fichiers privés lus : seul endroit où elles vont) ;
- ``benchmarks/quality/decision-sets/<set>/index.jsonl`` (liste blanche ``INDEX_FIELDS``) et
  ``manifest.json`` (``qb.decision_set_manifest/1``) : graine, empreinte du jeu, comptes, variantes
  sautées, items sautés par source et par raison (``items_skipped`` : import ou conversion),
  fichiers d'entrée **publics** avec leur sha256. Rien de privé.

Ordre des lignes : sources dans l'ordre du YAML, items par numéro, chaque base suivie de ses
variantes. Empreinte du jeu (AD-4) : ``{items: [[id, item_hash] triés par id]}``.
"""

from __future__ import annotations

import argparse
import logging
import os
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..common import paths
from ..common.canonical import pretty_bytes, sha256_bytes, sha256_hex
from ..common.config import ConfigError, read_yaml
from ..common.jsonl import rewrite_jsonl
from ..common.locks import FileLock, LockBusyError
from ..common.logs import setup_logging
from ..questions.pinned import SourceIntegrityError
from . import importers  # noqa: F401  (enregistre les sources publiques et les conversions)
from .items import DecisionItemError, finalize, load_private_entries, normalize_entry, validate_item
from .sources import LOADERS, SOURCES, SourceFilesMissingError
from .split import assign_splits, derived_rng
from .variants import INJECTIONS_PATH, VARIANT_NAMES, build_variants, load_injections

logger = logging.getLogger(__name__)

SET_MANIFEST_SCHEMA = "qb.decision_set_manifest/1"
INDEX_FIELDS = (
    "id",
    "source",
    "license",
    "private",
    "cloud_ok",
    "group",
    "split",
    "variant",
    "decision_type",
    "item_hash",
)
_ENTRY_KEYS = {"source", "count", "per_type", "file"}


class DecisionSetError(RuntimeError):
    """Jeu impossible à construire (fichier privé absent, effectif inatteignable)."""


class DecisionSourceMissingError(DecisionSetError):
    """Fichier d'une source privée absent (code de sortie 1, comme ``build-set``)."""


@dataclass(frozen=True)
class SourceEntry:
    source: str
    count: int
    per_type: dict[str, int] | None
    file: str | None


@dataclass(frozen=True)
class DecisionSetConfig:
    set_id: str
    seed: int
    sources: list[SourceEntry]


@dataclass(frozen=True)
class BuiltDecisionSet:
    config: DecisionSetConfig
    rows: list[dict[str, Any]]
    manifest_base: dict[str, Any]  # manifeste sans ``index_sha256``
    private_files: dict[str, str]  # source → sha256 du fichier privé lu


# --- Chemins --------------------------------------------------------------------------------


def data_dir(set_id: str) -> Path:
    return paths.data_root() / "decision-sets" / paths.check_id(set_id, "jeu")


def index_dir(set_id: str) -> Path:
    return paths.exports_root() / "decision-sets" / paths.check_id(set_id, "jeu")


# --- Configuration --------------------------------------------------------------------------


def _config_entry(raw: Any, where: str) -> SourceEntry:
    if not isinstance(raw, Mapping) or set(raw) - _ENTRY_KEYS:
        raise ConfigError(f"{where} : mapping {{source, count, per_type?, file?}} attendu")
    source, count = raw.get("source"), raw.get("count")
    if source not in SOURCES:
        raise ConfigError(f"{where} : source de décision inconnue ({sorted(SOURCES)} connues)")
    if not isinstance(count, int) or isinstance(count, bool) or count < 1:
        raise ConfigError(f"{where} : count entier ≥ 1 attendu")
    per_type = raw.get("per_type")
    if per_type is not None:
        valid = isinstance(per_type, Mapping) and per_type
        if valid:
            valid = all(
                isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool) and v >= 1
                for k, v in per_type.items()
            )
        if not valid or sum(per_type.values()) != count:
            raise ConfigError(f"{where} : per_type = effectifs entiers ≥ 1 dont la somme est count")
        per_type = dict(per_type)
    file = raw.get("file")
    if file is not None:
        if not SOURCES[source].private:
            raise ConfigError(f"{where} : file ne vaut que pour une source privée")
        if not isinstance(file, str) or not file.strip():
            raise ConfigError(f"{where} : file est un chemin relatif à $QUALITY_BENCH_DATA")
        parts = Path(file).parts
        if Path(file).is_absolute() or ".." in parts or ":" in file:
            raise ConfigError(f"{where} : file relatif à $QUALITY_BENCH_DATA, sans « .. »")
    return SourceEntry(source, count, per_type, file)


def read_config(set_id: str) -> DecisionSetConfig:
    path = paths.set_config_path(set_id)
    if not path.is_file():
        raise ConfigError(f"YAML de jeu absent : {path}")
    data = read_yaml(path)
    if not isinstance(data, Mapping) or set(data) - {"set", "seed", "sources"}:
        raise ConfigError(f"{path.name} : clés attendues set, seed, sources")
    if data.get("set") != set_id:
        raise ConfigError(f"{path.name} : set doit valoir {set_id!r}")
    seed = data.get("seed")
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise ConfigError(f"{path.name} : seed entier requis")
    raw = data.get("sources")
    if not isinstance(raw, list) or not raw:
        raise ConfigError(f"{path.name} : liste sources non vide requise")
    entries = [_config_entry(item, f"{path.name} : sources[{n}]") for n, item in enumerate(raw)]
    slugs = [e.source for e in entries]
    if len(slugs) != len(set(slugs)):
        raise ConfigError(f"{path.name} : source en double")
    return DecisionSetConfig(set_id, seed, entries)


# --- Cœur -----------------------------------------------------------------------------------


def _number(row: Mapping[str, Any]) -> int:
    return int(row["id"].rsplit("/", 1)[1])


def select_rows(
    rows: Sequence[dict[str, Any]], entry: SourceEntry, seed: int
) -> list[dict[str, Any]]:
    """Échantillon de ``entry.count`` items par groupes entiers (et ``per_type`` si donné)."""
    available = len(rows)
    if entry.count > available:
        raise DecisionSetError(
            f"{entry.source} : {entry.count} items demandés, {available} disponibles"
        )
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        groups[row["group"]].append(row)
    order = sorted(groups)
    derived_rng(seed, "select", entry.source).shuffle(order)
    remaining = dict(entry.per_type) if entry.per_type else None
    left, chosen = entry.count, []
    for group in order:
        members = groups[group]
        if len(members) > left:
            continue
        if remaining is not None:
            need = Counter(m["decision_type"] for m in members)
            if any(need[t] > remaining.get(t, 0) for t in need):
                continue
            for kind, n in need.items():
                remaining[kind] -= n
        chosen.extend(members)
        left -= len(members)
    if left:
        raise DecisionSetError(
            f"{entry.source} : effectif {entry.count} inatteignable par groupes entiers"
            + (" et par type" if entry.per_type else "")
        )
    return sorted(chosen, key=_number)


def index_rows(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    return [{name: row[name] for name in INDEX_FIELDS} for row in rows]


def set_hash(rows: Sequence[Mapping[str, Any]]) -> str:
    return sha256_hex({"items": sorted([row["id"], row["item_hash"]] for row in rows)})


def _lf_sha256(path: Path) -> str:
    return sha256_bytes(path.read_bytes().replace(b"\r\n", b"\n"))


def _counts(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    base = [row for row in rows if row["variant"] == "base"]

    def tally(items: Sequence[Mapping[str, Any]], key: str) -> dict[str, int]:
        return dict(sorted(Counter(item[key] for item in items).items()))

    return {
        "base": len(base),
        "rows": len(rows),
        "cloud_ok": sum(1 for row in rows if row["cloud_ok"]),
        "by_source": tally(base, "source"),
        "by_decision_type": tally(base, "decision_type"),
        "by_split": tally(base, "split"),
        "by_variant": tally(rows, "variant"),
        "groups": {
            split: len({row["group"] for row in base if row["split"] == split})
            for split in ("calib", "test")
        },
    }


def _private_path(entry: SourceEntry) -> Path:
    return paths.data_root() / (entry.file or f"private/{entry.source}.yaml")


def assemble(
    config: DecisionSetConfig,
    bases_by_source: Mapping[str, list[dict[str, Any]]],
    public_inputs: Sequence[Mapping[str, str]] = (),
    config_path: Path | None = None,
    items_skipped: Mapping[str, Mapping[str, int]] | None = None,
) -> BuiltDecisionSet:
    """Cœur pur : sélection, tirage des parties, variantes, manifeste (sans fichier privé lu)."""
    selected: list[dict[str, Any]] = []
    for entry in config.sources:
        selected.extend(select_rows(bases_by_source[entry.source], entry, config.seed))
    duplicate = next((i for i, n in Counter(r["id"] for r in selected).items() if n > 1), None)
    if duplicate is not None:
        raise DecisionItemError(f"{duplicate} : id : identifiant en double dans le jeu")
    split_of = assign_splits(selected, config.seed)
    version, phrases = load_injections()
    rows: list[dict[str, Any]] = []
    # « injection » n'apparaît que si un type exclu (INJECTION_EXCLUDED_TYPES) l'a fait sauter.
    skipped = {name: 0 for name in VARIANT_NAMES if name != "injection"}
    for base in selected:
        row = finalize({**base, "split": split_of[base["group"]]})
        validate_item(row)
        variants, missed = build_variants(row, config.seed, phrases)
        for variant in variants:
            validate_item(variant)
        for name in missed:
            skipped[name] = skipped.get(name, 0) + 1
        rows.append(row)
        rows.extend(variants)
    inputs = [dict(item) for item in public_inputs]
    config_path = config_path or paths.set_config_path(config.set_id)
    inputs.append(_input("config", config_path))
    inputs.append(_input("injections", INJECTIONS_PATH))
    manifest = {
        "schema": SET_MANIFEST_SCHEMA,
        "set": config.set_id,
        "set_hash": set_hash(rows),
        "seed": config.seed,
        "counts": _counts(rows),
        "variants_skipped": skipped,
        "items_skipped": {
            source: dict(sorted(reasons.items()))
            for source, reasons in sorted((items_skipped or {}).items())
            if reasons
        },
        "injections_version": version,
        "inputs": sorted(inputs, key=lambda i: (i["kind"], i["path"])),
    }
    return BuiltDecisionSet(config, rows, manifest, {})


def _input(kind: str, path: Path) -> dict[str, str]:
    relative = path.resolve().relative_to(paths.PACKAGE_DIR.parent.resolve())
    return {"kind": kind, "path": relative.as_posix(), "sha256": _lf_sha256(path)}


# --- Coquille -------------------------------------------------------------------------------


def load_sources(
    config: DecisionSetConfig,
) -> tuple[dict[str, list[dict[str, Any]]], list, dict, dict]:
    """``(bases, fichiers d'entrée publics, empreintes privées, items sautés)``."""
    bases: dict[str, list[dict[str, Any]]] = {}
    public_inputs: list[dict[str, str]] = []
    private_files: dict[str, str] = {}
    items_skipped: dict[str, dict[str, int]] = {}
    for entry in config.sources:
        info = SOURCES[entry.source]
        loader = LOADERS.get(entry.source)
        if loader is None:
            if not info.private:
                raise DecisionSetError(f"{entry.source} : aucun chargeur enregistré")
            path = _private_path(entry)
            if not path.is_file():
                raise DecisionSourceMissingError(
                    f"fichier de la source {entry.source} absent : {path} "
                    "(questions privées hors dépôt, à restaurer depuis leur sauvegarde)"
                )
            private_files[entry.source] = sha256_bytes(path.read_bytes())
            bases[entry.source] = load_private_entries(path, info)
            continue
        request = {k: v for k, v in vars(entry).items() if v is not None}
        try:
            loaded = loader({**request, "seed": config.seed})
        except (SourceFilesMissingError, SourceIntegrityError) as error:
            raise DecisionSourceMissingError(f"{entry.source} : {error}") from error
        bases[entry.source] = [
            normalize_entry(item, info, rank + 1) for rank, item in enumerate(loaded.items)
        ]
        public_inputs.extend(loaded.public_inputs)
        items_skipped[entry.source] = dict(loaded.skipped)
        for name, digest in loaded.private_files.items():
            private_files[f"{entry.source}:{name}"] = digest
    return bases, public_inputs, private_files, items_skipped


def prepare_decision_set(set_id: str, config: DecisionSetConfig | None = None) -> BuiltDecisionSet:
    config = config or read_config(set_id)
    bases, public_inputs, private_files, items_skipped = load_sources(config)
    built = assemble(config, bases, public_inputs, items_skipped=items_skipped)
    return BuiltDecisionSet(built.config, built.rows, built.manifest_base, private_files)


def _write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.tmp")
    try:
        with open(tmp, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def _build_log(built: BuiltDecisionSet, digests: Mapping[str, str]) -> str:
    lines = [f"jeu {built.config.set_id}", f"empreinte du jeu {built.manifest_base['set_hash']}"]
    lines += [
        f"fichier privé {src} sha256 {sha}" for src, sha in sorted(built.private_files.items())
    ]
    lines += [f"{name} sha256 {sha}" for name, sha in sorted(digests.items())]
    return "\n".join(lines) + "\n"


def write_decision_set(built: BuiltDecisionSet) -> dict[str, str]:
    """Écrit les quatre fichiers ; rend leurs empreintes. Les écritures sont atomiques une à une."""
    set_id = built.config.set_id
    data, index = data_dir(set_id), index_dir(set_id)
    rewrite_jsonl(data / "items.jsonl", built.rows)
    rewrite_jsonl(index / "index.jsonl", index_rows(built.rows))
    index_digest = sha256_bytes((index / "index.jsonl").read_bytes())
    manifest = {**built.manifest_base, "index_sha256": index_digest}
    _write_bytes(index / "manifest.json", pretty_bytes(manifest))
    digests = {
        "items.jsonl": sha256_bytes((data / "items.jsonl").read_bytes()),
        "index.jsonl": index_digest,
        "manifest.json": sha256_bytes((index / "manifest.json").read_bytes()),
    }
    _write_bytes(data / "build.log", _build_log(built, digests).encode("utf-8"))
    return digests


def build_decision_set(set_id: str, config: DecisionSetConfig | None = None) -> BuiltDecisionSet:
    built = prepare_decision_set(set_id, config)
    digests = write_decision_set(built)
    counts = built.manifest_base["counts"]
    logger.info(
        "Jeu de décision %s écrit : %d items de base, %d lignes ; empreinte du jeu %s",
        set_id,
        counts["base"],
        counts["rows"],
        built.manifest_base["set_hash"],
    )
    for name, digest in digests.items():
        logger.info("%s : sha256 %s", name, digest)
    for source, digest in sorted(built.private_files.items()):
        logger.info("%s : fichier privé lu, sha256 %s", source, digest)
    return built


# --- Commande build-decision-set -------------------------------------------------------------


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--set", required=True, metavar="<set>", dest="set_id", help="jeu")


def _run(args: argparse.Namespace) -> int:
    setup_logging("build-decision-set", paths.sets_log_path("build-decision-set"))
    try:
        config = read_config(args.set_id)
    except (ConfigError, ValueError) as error:
        logger.error("YAML de jeu invalide : %s", error)
        return 2
    try:
        with FileLock(paths.machine_lock_path()):
            build_decision_set(args.set_id, config)
            return 0
    except LockBusyError as error:
        logger.error("%s : machine occupée (génération, jugement ou téléchargement)", error)
        return 1
    except (ConfigError, DecisionItemError) as error:
        logger.error("build-decision-set %s refusé, rien n'est écrit : %s", args.set_id, error)
        return 2
    except DecisionSetError as error:
        logger.error("build-decision-set %s refusé, rien n'est écrit : %s", args.set_id, error)
        return 1 if isinstance(error, DecisionSourceMissingError) else 2
    except Exception:  # erreur inattendue : journalisée avec sa pile, code 1
        logger.exception("build-decision-set %s interrompu", args.set_id)
        return 1


BUILD_DECISION_SET = (
    "build-decision-set",
    "Construit le jeu de décision --set <s> (sets/<s>.yaml) : items.jsonl et build.log sous "
    "$QUALITY_BENCH_DATA/decision-sets/<s>/, index et manifeste versionnés "
    "benchmarks/quality/decision-sets/<s>/{index.jsonl,manifest.json} ; réécrit à l'identique, "
    "sans réseau, sous machine.lock.",
    _configure,
    _run,
)

__all__ = [
    "BUILD_DECISION_SET",
    "BuiltDecisionSet",
    "DecisionSetConfig",
    "DecisionSetError",
    "INDEX_FIELDS",
    "assemble",
    "build_decision_set",
    "index_rows",
    "read_config",
    "select_rows",
    "set_hash",
]
