"""Synchronisation des résultats d'une campagne d'agents vers le dépôt privé de résultats
(story 11.7, fiche-banc-harnais.md « Synchronisation en ligne »).

``agents-sync --campaign <c>`` copie les fichiers de premier niveau ``*.json``, ``*.jsonl`` et
``*.md`` de ``$QUALITY_BENCH_DATA/agent-campaigns/<c>/`` (manifeste, ``runs.jsonl``,
``requests.jsonl``, scores et résumé de 11.8) vers ``<dépôt>/agent-campaigns/<c>/`` du clone du
dépôt **privé** de résultats, puis commit et push sur ``main``, sans PR. Jamais les dossiers de
travail (hors de ce dossier), ni les journaux (``*.log``), ni les verrous.

- Dépôt : ``$QUALITY_BENCH_RESULTS_REPO``, défaut ``slm-quality-bench-resultats`` à côté du
  dépôt du banc. Refusé s'il n'est pas un clone git, s'il est le dépôt du banc lui-même, si
  l'adresse de push de ``origin`` ne nomme pas ``slm-quality-bench-resultats`` (un clone ou un
  worktree du dépôt public), ou si la branche courante n'est pas ``main``.
- Un JSONL en cours d'écriture est copié jusqu'à sa dernière ligne complète.
- Code de sortie : 0 (synchronisé, ou **push en échec : avertissement journalisé**, le commit
  local part au push suivant) ; 1 (commit impossible, synchro déjà en cours) ; 2 (campagne ou
  dépôt introuvable, branche autre que ``main``). Le runner l'appelle en fin de campagne et
  n'échoue jamais pour elle ; la synchro horaire est une tâche planifiée (11.9).
"""

from __future__ import annotations

import argparse
import logging
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from ..common import paths
from ..common.canonical import utc_now
from ..common.locks import FileLock, LockBusyError
from ..common.logs import setup_logging
from . import schema

logger = logging.getLogger(__name__)

COMMAND = "agents-sync"
RESULTS_REPO_ENV = "QUALITY_BENCH_RESULTS_REPO"
RESULTS_REPO_NAME = "slm-quality-bench-resultats"  # dépôt privé Aliquanto3/<nom>
DEFAULT_RESULTS_REPO = paths.REPO_ROOT.parent / RESULTS_REPO_NAME
BRANCH = "main"
REMOTE = "origin"
SYNC_SUFFIXES = (".json", ".jsonl", ".md")
GIT_TIMEOUT_S = 300
LOCK_NAME = "qb-agents-sync.lock"


class SyncError(RuntimeError):
    """Synchronisation refusée (campagne, dépôt ou branche) : code 2."""


class SyncFailedError(RuntimeError):
    """Commit local impossible ou synchro concurrente : code 1."""


@dataclass
class SyncResult:
    copied: list[str] = field(default_factory=list)
    committed: bool = False
    pushed: bool = False
    warning: str | None = None


def results_repo() -> Path:
    override = os.environ.get(RESULTS_REPO_ENV, "").strip()
    return Path(override) if override else DEFAULT_RESULTS_REPO


def _git(repo: Path, *args: str, timeout: float = GIT_TIMEOUT_S) -> subprocess.CompletedProcess:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
        env=env,
        stdin=subprocess.DEVNULL,
    )


def remote_repo_name(url: str) -> str:
    """Nom du dépôt d'une adresse git (HTTPS, SSH ``git@hôte:compte/nom.git`` ou chemin local),
    sans ``.git`` final, en minuscules."""
    name = re.split(r"[/\\:]", url.strip().rstrip("/\\"))[-1].lower()
    return name.removesuffix(".git")


def _complete_bytes(path: Path) -> bytes:
    data = path.read_bytes()
    if path.suffix == ".jsonl":
        return data[: data.rfind(b"\n") + 1]
    return data


def _check_repo(repo: Path) -> Path:
    if not repo.is_dir():
        raise SyncError(f"dépôt de résultats introuvable : {repo} (régler {RESULTS_REPO_ENV})")
    top = _git(repo, "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        raise SyncError(f"{repo} n'est pas un dépôt git")
    root = Path(top.stdout.strip()).resolve()
    if root == paths.REPO_ROOT.resolve():
        raise SyncError("dépôt de résultats = dépôt public du banc : refusé")
    # Un autre clone ou un worktree du dépôt public passerait le contrôle ci-dessus : c'est
    # l'adresse de push de ``origin`` qui doit nommer le dépôt privé de résultats. Toutes les
    # adresses : ``git push`` pousse vers chaque ``pushurl``, ``get-url --push`` seul ne rend
    # que la première.
    urls = _git(repo, "remote", "get-url", "--push", "--all", REMOTE).stdout
    urls = [url.strip() for url in urls.splitlines() if url.strip()]
    others = [url for url in urls if remote_repo_name(url) != RESULTS_REPO_NAME]
    if not urls or others:
        raise SyncError(
            f"{root} : {REMOTE} pousse vers {', '.join(others) or '(aucune adresse)'}, dépôt "
            f"{RESULTS_REPO_NAME} attendu (jamais le dépôt public du banc)"
        )
    branch = _git(repo, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    if branch != BRANCH:
        raise SyncError(f"{root} est sur la branche {branch!r}, {BRANCH!r} attendue")
    return root


def sync_campaign(campaign: str, repo: Path | None = None) -> SyncResult:
    """Copie, commit et push ; un push en échec rend ``warning`` sans lever."""
    source = schema.agent_campaign_dir(campaign)
    if not source.is_dir():
        raise SyncError(f"campagne d'agents introuvable : {source}")
    root = _check_repo(results_repo() if repo is None else Path(repo))
    git_dir = Path(_git(root, "rev-parse", "--absolute-git-dir").stdout.strip())
    result = SyncResult()
    try:
        with FileLock(git_dir / LOCK_NAME):
            target = root / schema.AGENT_CAMPAIGNS_DIRNAME / campaign
            target.mkdir(parents=True, exist_ok=True)
            for path in sorted(source.iterdir()):
                if not path.is_file() or path.suffix not in SYNC_SUFFIXES:
                    continue
                data = _complete_bytes(path)
                destination = target / path.name
                if not destination.exists() or destination.read_bytes() != data:
                    destination.write_bytes(data)
                    result.copied.append(path.name)
            relative = target.relative_to(root).as_posix()
            added = _git(root, "add", "-A", "--", relative)
            if added.returncode != 0:
                raise SyncFailedError(f"git add en échec : {added.stderr.strip()[:300]}")
            staged = _git(root, "diff", "--cached", "--quiet", "--", relative)
            if staged.returncode == 1:
                message = f"Synchro : {campaign} ({utc_now()})"
                done = _git(root, "commit", "-m", message, "--", relative)
                if done.returncode != 0:
                    raise SyncFailedError(f"git commit en échec : {done.stderr.strip()[:300]}")
                result.committed = True
            pushed = _git(root, "push", REMOTE, f"HEAD:{BRANCH}")
            if pushed.returncode == 0:
                result.pushed = True
            else:
                result.warning = f"push en échec : {pushed.stderr.strip()[:300]}"
                logger.warning(
                    "Synchronisation de %s : %s ; commit local gardé, poussé à la prochaine "
                    "synchro",
                    campaign,
                    result.warning,
                )
    except LockBusyError as exc:
        raise SyncFailedError(f"synchronisation déjà en cours ({exc})") from None
    except subprocess.TimeoutExpired as exc:
        result.warning = f"git hors délai ({exc.timeout} s)"
        logger.warning("Synchronisation de %s : %s", campaign, result.warning)
    if result.pushed:
        logger.info(
            "Synchronisation de %s : %d fichier(s) copié(s), %s, poussé sur %s",
            campaign,
            len(result.copied),
            "commit" if result.committed else "rien de neuf",
            BRANCH,
        )
    return result


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--campaign", required=True, help="identifiant de la campagne d'agents")
    parser.add_argument(
        "--repo",
        default=None,
        help=f"clone du dépôt privé de résultats (défaut : ${RESULTS_REPO_ENV}, sinon "
        f"{DEFAULT_RESULTS_REPO.name} à côté du dépôt du banc)",
    )


def _run(args: argparse.Namespace) -> int:
    setup_logging(COMMAND, None)
    try:
        paths.check_id(args.campaign, "campagne")
        sync_campaign(args.campaign, Path(args.repo) if args.repo else None)
    except (SyncError, ValueError) as exc:
        logger.error("Synchronisation refusée : %s", exc)
        return 2
    except SyncFailedError as exc:
        logger.error("Synchronisation impossible : %s", exc)
        return 1
    return 0


AGENTS_SYNC = (
    COMMAND,
    "Copie manifeste, runs.jsonl, requests.jsonl et scores d'une campagne d'agents vers le "
    "dépôt privé de résultats, commit et push sur main (push en échec : avertissement, code 0)",
    _configure,
    _run,
)
