"""Source ``massive-fr`` : MASSIVE fr-FR (Amazon, CC-BY-4.0), partie ``test`` du jeu d'origine.

Fichier : ``fr-FR/test/0000.parquet`` du dépôt de données Hugging Face ``AmazonScience/massive``,
à la révision ``ed58ac42…`` : la conversion parquet officielle du jeu, dont la révision ``main``
(``ff6bd8e4…``) ne porte que le script de chargement. 2 974 énoncés, 18 scénarios. Le banc les
répartit ensuite en ``calib`` et ``test`` comme toute source (``split.py``) : « test » désigne ici
la partie du jeu d'origine.

**Question** : « Quel est le scénario de cet énoncé ? », ``choice`` sur les 18 scénarios
(``labels/massive_scenarios.yaml``, libellés français et anglais), options dans un ordre mélangé
par la graine. ``decision_type`` ``intention``, ``group`` = ``massive-fr/<identifiant d'énoncé
de MASSIVE>``. Source ``contamination: likely`` (jeu public sans doute vu à l'entraînement).

Le chargeur rend exactement ``count`` items, échantillon à graine réparti à parts égales entre
les scénarios.
"""

from __future__ import annotations

import json
import unicodedata
from collections.abc import Mapping
from functools import cache
from pathlib import Path
from typing import Any

from ...common.config import ConfigError, read_yaml
from ...questions.pinned import RemoteFile, verify_local_files
from ..sources import DecisionSource, LoadedSource, register_source
from ..split import derived_rng
from .shared import balanced_sample, option_list, raw_dir, shuffled_options

SLUG = "massive-fr"
LICENSE = "CC-BY-4.0"
DECISION_TYPE = "intention"
INSTRUCTIONS = "Quel est le scénario de cet énoncé ?"
SCENARIOS_PATH = Path(__file__).resolve().parents[1] / "labels" / "massive_scenarios.yaml"

TEST_FILE = RemoteFile(
    "hf",
    "AmazonScience/massive",
    "ed58ac423a2f4121720918bf5301577edce4ffd3",
    "fr-FR/test/0000.parquet",
    "aacd57aa2bcf6e1d037a350a41b70cb756bbf51199d2023f40a3ebb9d38a1981",
)
FILES = (TEST_FILE,)

SKIP_EMPTY = "enonce_vide"
SKIP_OTHER_PARTITION = "autre_partie"


@cache
def load_scenarios(path: Path = SCENARIOS_PATH) -> tuple[list[str], dict[str, dict[str, str]]]:
    """``(noms dans l'ordre de la classe, {nom: {fr, en}})``."""
    data = read_yaml(path)
    rows = data.get("scenarios") if isinstance(data, Mapping) else None
    if not rows or not isinstance(data.get("version"), int):
        raise ConfigError(f"{path.name} : version entière et liste « scenarios » requises")
    names = [row["name"] for row in rows]
    labels = {row["name"]: {"fr": row["fr"], "en": row["en"]} for row in rows}
    for lang in ("fr", "en"):
        values = [label[lang] for label in labels.values()]
        if len(set(values)) != len(values) or any(not 0 < len(v) <= 64 for v in values):
            raise ConfigError(f"{path.name} : libellés « {lang} » uniques, 64 caractères au plus")
    if len(names) != len(set(names)) or not 2 <= len(names) <= 20:
        raise ConfigError(f"{path.name} : de 2 à 20 scénarios distincts attendus")
    return names, labels


def _declared_names(table: Any) -> list[str] | None:
    """Noms de la classe ``scenario`` déclarés dans les métadonnées Hugging Face du parquet."""
    raw = (table.schema.metadata or {}).get(b"huggingface")
    if raw is None:
        return None
    features = json.loads(raw).get("info", {}).get("features", {})
    names = features.get("scenario", {}).get("names")
    return list(names) if isinstance(names, list) else None


def read_candidates(parquet: Path) -> tuple[list[dict[str, Any]], dict[str, int]]:
    import pyarrow.parquet as pq

    names, _ = load_scenarios()
    table = pq.read_table(parquet)
    declared = _declared_names(table)
    if declared is not None and declared != names:
        raise ConfigError(
            f"{parquet.name} : l'ordre des scénarios du fichier diffère de "
            f"{SCENARIOS_PATH.name} ; revoir la table avant de continuer"
        )
    skipped: dict[str, int] = {}
    pool: list[dict[str, Any]] = []
    for row in table.to_pylist():
        if row.get("partition") != "test" or row.get("locale") != "fr-FR":
            skipped[SKIP_OTHER_PARTITION] = skipped.get(SKIP_OTHER_PARTITION, 0) + 1
            continue
        text = unicodedata.normalize("NFC", row.get("utt") or "").strip()
        if not text:
            skipped[SKIP_EMPTY] = skipped.get(SKIP_EMPTY, 0) + 1
            continue
        pool.append(
            {
                "uid": str(row["id"]),
                "number": int(row["id"]),
                "scenario": names[int(row["scenario"])],
                "state": text,
            }
        )
    return pool, dict(sorted(skipped.items()))


def build_entry(candidate: Mapping[str, Any], number: int, seed: int) -> dict[str, Any]:
    names, labels = load_scenarios()
    keys = shuffled_options(
        candidate["scenario"], names, None, derived_rng(seed, "massive-options", candidate["uid"])
    )
    answer = "ABCDEFGHIJKLMNOPQRST"[keys.index(candidate["scenario"])]
    return {
        "id": f"decision/{SLUG}/{number:04d}",
        "group": f"{SLUG}/{candidate['uid']}",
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


def convert(parquet: Path, count: int, seed: int) -> LoadedSource:
    pool, skipped = read_candidates(parquet)
    chosen = sorted(
        balanced_sample(pool, count, "scenario", seed, "massive-pool"), key=lambda c: c["number"]
    )
    items = [build_entry(candidate, rank, seed) for rank, candidate in enumerate(chosen, 1)]
    return LoadedSource(items, [], skipped)


def load(entry: Mapping[str, Any]) -> LoadedSource:
    """Chargeur : fichier vérifié (jamais téléchargé), échantillon de ``entry["count"]``."""
    local = verify_local_files(FILES, raw_dir(SLUG), "fetch-decision --source " + SLUG)
    loaded = convert(local[TEST_FILE], int(entry["count"]), int(entry["seed"]))
    inputs = [{"source": SLUG, "kind": "raw", "path": TEST_FILE.path, "sha256": TEST_FILE.sha256}]
    return LoadedSource(loaded.items, inputs, loaded.skipped)


IMPORTERS = {SLUG: FILES}

register_source(
    DecisionSource(
        slug=SLUG,
        license=LICENSE,
        private=False,
        cloud_ok=True,
        producer="decision/importers/massive_fr.py",
        contamination="likely",
    ),
    load,
)
