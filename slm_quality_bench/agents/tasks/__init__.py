"""Tâches du banc harnais (AD-21, contrat § 2) : découverte, chargement, empreinte.

Disposition :

- versionnées : ``agents/tasks/bureau/<famille>/<id>/`` et ``agents/tasks/code/<id>/`` ;
- privées, hors dépôt : ``$QUALITY_BENCH_DATA/agent-tasks/code/<id>/`` (tâches de code tirées
  d'un dépôt privé, ``source.private: true``).

Chaque dossier contient ``task.yaml`` (``qb.agent_task/1``), ``verify.py`` (fonction
``verify(workdir: Path, task_dir: Path) -> VerifierResult``) et, s'il y a des fichiers d'entrée,
``fixture/``, copié tel quel dans le dossier de travail.
"""

from __future__ import annotations

import importlib.util
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ...common.canonical import sha256_bytes, sha256_hex
from ...common.config import ConfigError, read_yaml
from ..schema import (
    DEFAULT_TIMEOUT_S,
    AgentSchemaError,
    VerifierResult,
    private_tasks_root,
    validate_task,
)

TASKS_ROOT = Path(__file__).resolve().parent
TASK_FILE = "task.yaml"
VERIFY_FILE = "verify.py"
FIXTURE_DIR = "fixture"


class TaskError(ValueError):
    """Tâche introuvable, mal rangée, en double ou vérificateur mal formé (erreur du banc)."""


@dataclass(frozen=True)
class Task:
    id: str
    kind: str
    family: str
    level: int | str
    instruction: str
    timeout_s: int
    trap: bool
    source: dict[str, Any] | None
    directory: Path
    hash: str
    private: bool = field(default=False)

    @property
    def fixture_dir(self) -> Path | None:
        """Dossier ``fixture/`` à copier dans le dossier de travail, ou ``None``."""
        path = self.directory / FIXTURE_DIR
        return path if path.is_dir() else None

    def verifier(self) -> Callable[[Path, Path], VerifierResult]:
        """Fonction ``verify`` de ``verify.py``, chargée depuis le dossier de la tâche."""
        path = self.directory / VERIFY_FILE
        name = f"_qb_agent_verify_{self.id.replace('-', '_')}"
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            raise TaskError(f"{self.id} : {VERIFY_FILE} illisible")
        module = importlib.util.module_from_spec(spec)
        sys.modules.pop(name, None)
        spec.loader.exec_module(module)
        verify = getattr(module, "verify", None)
        if not callable(verify):
            raise TaskError(f"{self.id} : {VERIFY_FILE} n'expose pas de fonction verify")
        return verify

    def verify(self, workdir: Path) -> VerifierResult:
        """Joue le vérificateur sur ``workdir``. Une exception du vérificateur remonte telle
        quelle : c'est une erreur du banc, jamais un échec du modèle."""
        result = self.verifier()(Path(workdir), self.directory)
        if not isinstance(result, VerifierResult):
            raise TaskError(
                f"{self.id} : verify a rendu {type(result).__name__}, VerifierResult attendu"
            )
        return result


def _normalized(path: Path) -> bytes:
    return path.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def task_hash(directory: Path) -> str:
    """Empreinte d'une tâche : tous les fichiers de son dossier (hors ``__pycache__``), triés par
    chemin relatif. Ceux de ``fixture/`` comptent octet pour octet (une fin de ligne ou un BOM y
    est une donnée) ; les autres (``task.yaml``, ``verify.py``, données cachées du vérificateur)
    avec leurs fins de ligne normalisées en ``\\n``."""
    directory = Path(directory)
    files: list[list[str]] = []
    for path in directory.rglob("*"):
        if not path.is_file() or "__pycache__" in path.parts or path.suffix == ".pyc":
            continue
        relative = path.relative_to(directory)
        raw = relative.parts[0] == FIXTURE_DIR
        content = path.read_bytes() if raw else _normalized(path)
        files.append([relative.as_posix(), sha256_bytes(content)])
    files.sort()
    return sha256_hex(files)


def tasks_hash(tasks: Iterable[Task]) -> str:
    """Empreinte d'un jeu de tâches (manifeste) : paires ``[id, empreinte]`` triées."""
    return sha256_hex(sorted([task.id, task.hash] for task in tasks))


def load_task(directory: Path, *, private: bool = False) -> Task:
    """Charge et valide la tâche du dossier ``directory`` (nom du dossier = ``id``)."""
    directory = Path(directory)
    task_file = directory / TASK_FILE
    if not task_file.is_file():
        raise TaskError(f"{directory} : {TASK_FILE} absent")
    if not (directory / VERIFY_FILE).is_file():
        raise TaskError(f"{directory} : {VERIFY_FILE} absent")
    try:
        raw = read_yaml(task_file)
        validate_task(raw, str(task_file))
    except (ConfigError, AgentSchemaError) as exc:
        raise TaskError(str(exc)) from None
    if raw["id"] != directory.name:
        raise TaskError(f"{task_file} : id {raw['id']!r} différent du dossier {directory.name!r}")
    source = raw.get("source")
    source_private = bool(source and source["private"])
    if source_private != private:
        where = "hors dépôt" if private else "dans le dépôt"
        raise TaskError(
            f"{raw['id']} : rangée {where} mais source.private = {str(source_private).lower()} "
            "(une tâche privée vit sous agent-tasks/ des données, jamais dans le dépôt)"
        )
    return Task(
        id=raw["id"],
        kind=raw["kind"],
        family=raw["family"],
        level=raw["level"],
        instruction=raw["instruction"],
        timeout_s=raw.get("timeout_s", DEFAULT_TIMEOUT_S[raw["kind"]]),
        trap=raw.get("trap", False),
        source=dict(source) if source else None,
        directory=directory,
        hash=task_hash(directory),
        private=private,
    )


def _task_dirs(root: Path) -> list[tuple[Path, str, str | None]]:
    """Dossiers de tâches sous ``root`` : ``(dossier, kind, famille attendue)``."""
    found: list[tuple[Path, str, str | None]] = []
    bureau, code = root / "bureau", root / "code"
    if bureau.is_dir():
        for family_dir in sorted(p for p in bureau.iterdir() if p.is_dir()):
            if family_dir.name == "__pycache__":
                continue
            for task_dir in sorted(p for p in family_dir.iterdir() if p.is_dir()):
                if task_dir.name != "__pycache__":
                    found.append((task_dir, "bureau", family_dir.name))
    if code.is_dir():
        for task_dir in sorted(p for p in code.iterdir() if p.is_dir()):
            if task_dir.name != "__pycache__":
                found.append((task_dir, "code", None))
    return found


def discover_tasks(
    root: Path | None = None,
    private_root: Path | None = None,
    *,
    kind: str | None = None,
) -> list[Task]:
    """Toutes les tâches, triées par ``id`` : celles du dépôt (``root``, défaut
    ``agents/tasks``) et les tâches de code privées (``private_root``, défaut
    ``$QUALITY_BENCH_DATA/agent-tasks``, sous-dossier ``code`` seul). Un ``id`` en double, une
    tâche rangée sous une autre famille ou un autre type, une tâche de bureau dans la racine
    privée est refusé (``TaskError``)."""
    root = TASKS_ROOT if root is None else Path(root)
    private_root = private_tasks_root() if private_root is None else Path(private_root)
    entries = [(*entry, False) for entry in _task_dirs(root)]
    private_entries = _task_dirs(private_root)
    stray = [str(entry[0]) for entry in private_entries if entry[1] != "code"]
    if stray:
        raise TaskError(
            f"tâche de bureau dans la racine privée, refusée (le bureau est synthétique et "
            f"versionné, seul code/ y est lu) : {', '.join(stray)}"
        )
    entries += [(*entry, True) for entry in private_entries]
    seen: dict[str, Path] = {}
    tasks: list[Task] = []
    for directory, expected_kind, expected_family, private in entries:
        task = load_task(directory, private=private)
        if task.kind != expected_kind or (expected_family and task.family != expected_family):
            raise TaskError(
                f"{task.id} : rangée sous {directory.parent} mais déclarée {task.kind}/"
                f"{task.family}"
            )
        if task.id in seen:
            raise TaskError(
                f"identifiant de tâche en double : {task.id} ({seen[task.id]}, {directory})"
            )
        seen[task.id] = directory
        if kind is None or task.kind == kind:
            tasks.append(task)
    return sorted(tasks, key=lambda task: task.id)
