"""Sous-commande ``fetch-decision --source <slug> | --all`` : fichiers bruts des sources publiques.

Elle télécharge chaque fichier épinglé (révision et ``sha256`` versionnés dans l'importeur) sous
``$QUALITY_BENCH_DATA/decision-sources/<slug>/raw/`` par ``fetch_files`` de
``questions/importers/remote.py`` (``questions/`` ne change pas), sans écrire de candidats : la
conversion se fait dans ``build-decision-set``, qui ne fait que vérifier ces fichiers. Un fichier
déjà présent avec la bonne empreinte n'est pas retéléchargé ; une empreinte inattendue supprime le
fichier et rend le code 1. Elle prend ``machine.lock`` (aucun téléchargement pendant une
génération). Le module de téléchargement (``huggingface_hub``) n'est importé qu'à l'exécution.

Codes de sortie : 0 ; 1 si la machine est occupée, si une empreinte est inattendue ou si le réseau
échoue ; 2 pour une source refusée, inconnue ou sans fichier à télécharger (conversion de set-v3).
"""

from __future__ import annotations

import argparse
import logging
from collections.abc import Callable
from pathlib import Path

from ...common import paths
from ...common.locks import FileLock, LockBusyError
from ...common.logs import setup_logging
from ..sources import REFUSED, SOURCES
from . import decisionbench_fr, massive_fr, qe_an  # noqa: F401  (enregistrent leurs sources)
from .shared import log_path, raw_dir

logger = logging.getLogger(__name__)

# slug → fichiers épinglés ; les conversions de set-v3 n'ont rien à télécharger.
FILES = {**qe_an.IMPORTERS, **massive_fr.IMPORTERS, **decisionbench_fr.IMPORTERS}

Downloader = Callable[[object, Path], None]


class UnknownDecisionSourceError(ValueError):
    """Source refusée, inconnue ou sans fichier à télécharger."""


def check_slug(slug: str) -> None:
    if slug in REFUSED:
        raise UnknownDecisionSourceError(f"Source refusée « {slug} » : {REFUSED[slug]}")
    if slug not in FILES:
        reason = (
            "conversion de set-v3 : rien à télécharger" if slug in SOURCES else "source inconnue"
        )
        raise UnknownDecisionSourceError(
            f"{reason} : {slug!r} (sources à télécharger : {', '.join(sorted(FILES))})"
        )


def default_downloader(remote: object, target: Path) -> None:
    """Télécharge ``remote`` dans ``target`` (réseau), par le téléchargeur de
    ``questions/importers/remote.py`` : dépôt Hugging Face, dépôt GitHub ou URL épinglée
    (``PinnedUrl``, hôte « github » : l'URL est lue telle quelle)."""
    from ...questions.importers.remote import default_downloader as questions_downloader

    questions_downloader(remote, target)  # type: ignore[arg-type]


def fetch_decision_source(slug: str, downloader: Downloader | None = None) -> int:
    """Rend présents et vérifiés les fichiers bruts de ``slug`` ; rend leur nombre."""
    from ...questions.importers.remote import fetch_files

    check_slug(slug)
    files = FILES[slug]
    local = fetch_files(files, raw_dir(slug), downloader or default_downloader)  # type: ignore[arg-type]
    for remote, path in local.items():
        logger.info(
            "%s : %s révision %s sha256 %s (%s)",
            slug,
            remote.path,
            remote.revision,
            remote.sha256,
            path,
        )
    return len(local)


def _configure(parser: argparse.ArgumentParser) -> None:
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--source",
        action="append",
        metavar="<slug>",
        help="source de décision à télécharger (qe-an-ministere, massive-fr, decisionbench-fr) ; répétable",
    )
    group.add_argument("--all", action="store_true", help="toutes les sources à télécharger")


def _run(args: argparse.Namespace) -> int:
    slugs = sorted(FILES) if args.all else list(dict.fromkeys(args.source))
    for slug in slugs:
        try:
            check_slug(slug)
        except UnknownDecisionSourceError as error:
            setup_logging("fetch-decision", log_path("fetch-decision"))
            logger.error("%s", error)
            return 2
    setup_logging("fetch-decision", log_path("fetch-decision"))
    try:
        with FileLock(paths.machine_lock_path()):
            failed = []
            for slug in slugs:
                try:
                    fetch_decision_source(slug)
                except Exception:  # empreinte, réseau : journalisé, sources suivantes
                    logger.exception("%s : téléchargement échoué", slug)
                    failed.append(slug)
            if failed:
                logger.error(
                    "Sources en échec (%d/%d) : %s", len(failed), len(slugs), ", ".join(failed)
                )
                return 1
            return 0
    except LockBusyError as error:
        logger.error("%s : machine occupée (génération, jugement ou téléchargement)", error)
        return 1


FETCH_DECISION = (
    "fetch-decision",
    "Télécharge les fichiers bruts des sources publiques de décision (révision et empreintes "
    "épinglées) sous $QUALITY_BENCH_DATA/decision-sources/ ; prend machine.lock.",
    _configure,
    _run,
)

__all__ = ["FETCH_DECISION", "FILES", "check_slug", "fetch_decision_source"]
