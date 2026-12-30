"""Adaptateurs de harnais (AD-21, contrat § 6) : un fichier par harnais, découvert sans registre
écrit à la main.

Chaque module de ce dossier dont le nom ne commence pas par ``_`` expose ``ADAPTER``, objet
conforme à ``HarnessAdapter`` ; un module d'aide commun s'appelle ``_<nom>.py``. Ajouter un
harnais = ajouter un fichier : ce ``__init__.py`` ne change pas (stories 11.5 et 11.6).
"""

from __future__ import annotations

import importlib
import pkgutil
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable

from ..schema import HARNESSES


class AdapterError(ValueError):
    """Module d'adaptateur mal formé, identifiant inconnu ou en double (erreur du banc)."""


@dataclass(frozen=True)
class RunContext:
    """Ce que le runner fournit à un adaptateur pour un passage.

    ``workdir`` : dossier de travail vierge (copie de ``fixture/``), dossier courant du harnais ;
    ``config_dir`` : dossier jetable, hors de ``workdir``, qui reçoit ``config_files`` (et sert de
    ``HOME`` ou de dossier de configuration au besoin) ; ``relay_url`` : base HTTP du relais
    (``http://127.0.0.1:<port>``), seule porte vers Ollama ; ``proxy_url`` : proxy piège, à
    mettre dans ``HTTPS_PROXY`` et ``HTTP_PROXY`` ; ``model`` : tag Ollama servi."""

    workdir: Path
    config_dir: Path
    relay_url: str
    proxy_url: str
    model: str
    instruction: str
    num_ctx: int
    timeout_s: int


@runtime_checkable
class HarnessAdapter(Protocol):
    """Contrat d'un adaptateur. Aucune méthode ne lance de processus ni n'écrit de fichier : le
    runner le fait, à partir de ce qu'elles rendent."""

    id: str  # un de ``schema.HARNESSES``
    expected_version: str  # version épinglée sous C:\tools\harnais\ (bloquante, manifeste)

    def version_command(self) -> list[str]:
        """Commande qui affiche la version installée (``--version`` en général)."""
        ...

    def parse_version(self, output: str) -> str:
        """Version lue dans la sortie de ``version_command``, comparée à ``expected_version``."""
        ...

    def command(self, ctx: RunContext) -> list[str]:
        """Ligne de commande d'un passage non interactif (consigne comprise), sans shell."""
        ...

    def environment(self, ctx: RunContext) -> Mapping[str, str]:
        """Variables à ajouter à l'environnement du passage : liste blanche du parent et profil
        redirigé sous ``config_dir`` (``_common.harness_environment``), proxy piège posé
        ensuite par le runner (contrat § 6)."""
        ...

    def config_files(self, ctx: RunContext) -> Mapping[str, str]:
        """Fichiers à écrire avant le passage : chemin relatif à ``ctx.config_dir`` → texte
        UTF-8."""
        ...


def discover_adapters(package: str = __name__) -> dict[str, HarnessAdapter]:
    """Adaptateurs des modules de ``package`` (défaut : ce dossier), par identifiant. Refuse un
    module sans ``ADAPTER`` conforme, un identifiant hors de ``HARNESSES`` ou en double."""
    module = importlib.import_module(package)
    found: dict[str, HarnessAdapter] = {}
    for info in sorted(pkgutil.iter_modules(module.__path__), key=lambda info: info.name):
        if info.name.startswith("_"):
            continue
        submodule = importlib.import_module(f"{package}.{info.name}")
        adapter = getattr(submodule, "ADAPTER", None)
        if adapter is None or not isinstance(adapter, HarnessAdapter):
            raise AdapterError(f"{info.name} : pas d'objet ADAPTER conforme à HarnessAdapter")
        if adapter.id not in HARNESSES:
            raise AdapterError(
                f"{info.name} : identifiant {adapter.id!r} hors liste "
                f"(admis : {', '.join(HARNESSES)})"
            )
        if adapter.id in found:
            raise AdapterError(f"{info.name} : identifiant {adapter.id!r} déjà pris")
        found[adapter.id] = adapter
    return found
