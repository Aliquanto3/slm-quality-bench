"""Briques communes des importeurs de décision : épinglage d'une URL, dossier brut, échantillon
stratifié à graine, tirage des options.

``PinnedUrl`` joue, pour une archive qui n'est pas un dépôt Git ou Hugging Face, le rôle de
``RemoteFile`` (``questions/pinned.py``) : mêmes attributs lus par ``fetch_files`` et
``verify_local_files`` (``url``, ``sha256``, ``local_path``). Rien ici ne touche le réseau.
"""

from __future__ import annotations

import random
import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ...common import paths
from ..split import derived_rng

_SHA256 = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class PinnedUrl:
    """Archive à URL immuable (instantané daté), avec son empreinte ``sha256``.

    ``host = "github"`` : le téléchargeur de ``questions/importers/remote.py`` (seule porte réseau
    des importeurs, AD-15) lit alors ``url`` tel quel par ``urllib`` ; c'est le cas d'une URL
    quelconque, pas seulement d'un dépôt GitHub.
    """

    url: str
    name: str  # nom du fichier local
    sha256: str
    date: str  # date de l'instantané, AAAA-MM-JJ

    def __post_init__(self) -> None:
        if not _SHA256.fullmatch(self.sha256):
            raise ValueError(f"empreinte sha256 attendue : {self.sha256!r}")
        if not self.url.startswith("https://") or "/" in self.name or not self.name:
            raise ValueError(f"URL https et nom de fichier simple attendus : {self.url!r}")

    @property
    def host(self) -> str:
        return "github"

    @property
    def path(self) -> str:
        return self.name

    @property
    def revision(self) -> str:
        return self.date

    def local_path(self, raw_dir: Path) -> Path:
        """``raw/url/<12 premiers hex du sha256>/<nom>`` : changer d'empreinte change de chemin."""
        return raw_dir / "url" / self.sha256[:12] / self.name


def raw_dir(slug: str) -> Path:
    """Fichiers bruts d'une source de décision : ``$QUALITY_BENCH_DATA/decision-sources/<slug>/raw``."""
    return paths.data_root() / "decision-sources" / paths.check_id(slug, "source") / "raw"


def log_path(command: str) -> Path:
    return paths.data_root() / "decision-sources" / f"log-{paths.check_id(command, 'commande')}.log"


def balanced_sample(
    pool: Sequence[Mapping[str, Any]], count: int, strata_key: str, seed: int, label: str
) -> list[Mapping[str, Any]]:
    """``count`` éléments de ``pool``, répartis à parts égales entre les strates (``strata_key``).

    Déterministe : les strates sont mélangées par ``Random(sha256([seed, label, "strata"]))``, les
    éléments de chaque strate par ``Random(sha256([seed, label, strate]))``, puis on prend un
    élément par strate à tour de rôle jusqu'à ``count``. Moins d'éléments que demandé : tout le
    pool (l'appelant constate le manque).
    """
    strata: dict[Any, list[Mapping[str, Any]]] = defaultdict(list)
    for item in pool:
        strata[item[strata_key]].append(item)
    order = sorted(strata)
    derived_rng(seed, label, "strata").shuffle(order)
    queues = {}
    for stratum in order:
        members = sorted(strata[stratum], key=lambda item: str(item["uid"]))
        derived_rng(seed, label, str(stratum)).shuffle(members)
        queues[stratum] = members
    chosen: list[Mapping[str, Any]] = []
    while len(chosen) < count and any(queues.values()):
        for stratum in order:
            if queues[stratum] and len(chosen) < count:
                chosen.append(queues[stratum].pop())
    return chosen


def shuffled_options(
    correct: str,
    universe: Sequence[str],
    size: int | None,
    rng: random.Random,
) -> list[str]:
    """Clés d'options dans un ordre tiré par ``rng`` : ``correct`` plus ``size - 1`` autres
    tirées parmi ``universe`` (toutes si ``size`` est nul), en ordre mélangé."""
    others = sorted(key for key in universe if key != correct)
    if size is not None:
        if size - 1 > len(others):
            raise ValueError(f"{size} options demandées pour {len(others) + 1} possibles")
        others = rng.sample(others, size - 1)
    keys = [correct, *others]
    rng.shuffle(keys)
    return keys


def option_list(keys: Sequence[str], labels: Mapping[str, Mapping[str, str]]) -> list[dict]:
    """Options ``{key A.., label, label_en}`` de ``keys``, dans cet ordre."""
    letters = "ABCDEFGHIJKLMNOPQRST"
    return [
        {"key": letters[rank], "label": labels[key]["fr"], "label_en": labels[key]["en"]}
        for rank, key in enumerate(keys)
    ]
