"""Registre des sources de décision (contrat § 2, AD-20).

Une source : slug, licence, privée ou non, ``cloud_ok`` par défaut, producteur et
``contamination`` (``likely`` pour une source publique sans doute vue à l'entraînement,
``unknown`` sinon). Ce module n'enregistre que ``decision-fr`` ; les sources publiques et les
conversions de set-v3 (story 4b) s'enregistrent par ``register_source`` dans
``decision/importers/__init__.py``, que ``set_builder`` et ``fetch-decision`` importent.

Un **chargeur** est une fonction ``loader(entry) -> LoadedSource`` : ``entry`` est l'entrée du
YAML de jeu (``{source, count, per_type?, file?}``) plus la graine du jeu (``seed``) ; le
résultat porte les items bruts (forme d'une entrée du YAML privé, voir
``items.normalize_entry``), les fichiers d'entrée publics (``{source, kind, path, sha256}``) du
manifeste, les items sautés par raison (comptés au manifeste) et, pour une source privée
convertie, l'empreinte des fichiers privés lus (journal ``build.log`` seulement). Une source
privée **sans** chargeur (``decision-fr``) est lue par ``set_builder`` dans son fichier sous
``$QUALITY_BENCH_DATA/private/`` ; une source privée **avec** chargeur est une conversion de
questions privées de set-v3 (``decision/convert_set.py``).

``REFUSED`` : sources écartées (slug → motif), avec la même règle que ``REFUSED_SOURCES`` de
``questions/schema.py`` ; ``fetch-decision`` les refuse et le YAML de jeu aussi.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

CONTAMINATION = ("likely", "unknown")


class SourceFilesMissingError(RuntimeError):
    """Entrée d'une source absente (jeu de questions, fichier brut) : code de sortie 1."""


@dataclass(frozen=True)
class DecisionSource:
    slug: str
    license: str  # « private » pour une source privée
    private: bool
    cloud_ok: bool  # valeur par défaut ; une source privée la tire du champ ``generated``
    producer: str
    contamination: str

    def __post_init__(self) -> None:
        if self.contamination not in CONTAMINATION:
            raise ValueError(f"{self.slug} : contamination {self.contamination!r} inconnue")
        if self.private and self.license != "private":
            raise ValueError(f"{self.slug} : une source privée a la licence « private »")
        if not self.private and not self.cloud_ok:
            raise ValueError(f"{self.slug} : une source publique est toujours cloud_ok")


@dataclass(frozen=True)
class LoadedSource:
    items: list[dict[str, Any]]
    public_inputs: list[dict[str, str]] = field(default_factory=list)
    skipped: dict[str, int] = field(default_factory=dict)  # raison → nombre d'items sautés
    private_files: dict[str, str] = field(default_factory=dict)  # nom → sha256 (build.log)


Loader = Callable[[Mapping[str, Any]], LoadedSource]

SOURCES: dict[str, DecisionSource] = {}
LOADERS: dict[str, Loader] = {}
REFUSED: dict[str, str] = {
    "decisionbench-fr": (
        "DecisionBench « core-fr » : aucun dépôt avec src/bench/core/ ni jeu français trouvé le "
        "2026-12-16 ; le seul DecisionBench à corpus public (atlanai/decision-bench) est en "
        "anglais et précise que sa licence MIT couvre le code, les lignes du corpus restant "
        "sous les conditions de leurs sources : la licence des données n'est pas établie"
    ),
}


def register_source(source: DecisionSource, loader: Loader | None = None) -> None:
    """Ajoute une source et son chargeur (absent pour ``decision-fr``). Refuse un doublon ou
    une source refusée."""
    if source.slug in REFUSED:
        raise ValueError(f"source de décision refusée : {source.slug} ({REFUSED[source.slug]})")
    if source.slug in SOURCES:
        raise ValueError(f"source de décision déjà enregistrée : {source.slug}")
    SOURCES[source.slug] = source
    if loader is not None:
        LOADERS[source.slug] = loader


register_source(
    DecisionSource(
        slug="decision-fr",
        license="private",
        private=True,
        cloud_ok=False,
        producer="house",
        contamination="unknown",
    )
)
