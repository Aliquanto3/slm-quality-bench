"""Registre des sources de décision (contrat § 2, AD-20).

Une source : slug, licence, privée ou non, ``cloud_ok`` par défaut, producteur et
``contamination`` (``likely`` pour une source publique sans doute vue à l'entraînement,
``unknown`` sinon). La story 4a n'enregistre que ``decision-fr`` ; la 4b ajoute les sources
publiques par ``register_source`` et leur chargeur (``decision/importers/``).

Un **chargeur** est une fonction ``loader(entry) -> LoadedSource`` : ``entry`` est l'entrée du
YAML de jeu (``{source, count, per_type?, file?}``), le résultat porte les items bruts (forme
d'une entrée du YAML privé, voir ``items.normalize_entry``) et les fichiers d'entrée publics
(``{source, kind, path, sha256}``) du manifeste. Une source privée n'a pas de chargeur : son
fichier est lu par ``set_builder`` sous ``$QUALITY_BENCH_DATA/private/``.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

CONTAMINATION = ("likely", "unknown")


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


Loader = Callable[[Mapping[str, Any]], LoadedSource]

SOURCES: dict[str, DecisionSource] = {}
LOADERS: dict[str, Loader] = {}


def register_source(source: DecisionSource, loader: Loader | None = None) -> None:
    """Ajoute une source (et son chargeur, absent pour une source privée). Refuse un doublon."""
    if source.slug in SOURCES:
        raise ValueError(f"source de décision déjà enregistrée : {source.slug}")
    if loader is not None and source.private:
        raise ValueError(f"{source.slug} : une source privée n'a pas de chargeur")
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
