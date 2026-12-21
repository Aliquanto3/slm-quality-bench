"""Vérificateur commun des tâches de code (11.10, fiche § 5 « Code », contrat § 2).

Chaque ``verify.py`` de ``agents/tasks/code/<id>/`` appelle ``verify_code_task``. Le dossier de
travail du harnais n'est jamais modifié : il est copié dans un dossier temporaire neuf, puis
les fichiers protégés y sont remis depuis le dossier de la tâche :

- les tests existants et la configuration de ``fixture/`` (fichiers ``test_*.py`` et
  ``conftest.py``, tout fichier d'un dossier ``tests/``, ``pyproject.toml``, ``pytest.ini``…) :
  un test supprimé, affaibli ou « corrigé » par le harnais est rejoué tel que fourni ;
- les tests cachés de ``hidden/`` (version du commit), qui l'emportent sur ceux de ``fixture/``.

Un ``conftest.py``, un fichier de configuration de pytest ou un ``sitecustomize.py`` ajouté
par le harnais est retiré de la copie : il pourrait sauter ou maquiller les tests. Puis pytest
est joué avec l'interpréteur de l'environnement partagé (``$QUALITY_BENCH_CODE_PYTHON``, défaut
``C:\\tools\\harnais\\code-env\\Scripts\\python.exe``, ``docs/LANCER-TACHES-CODE.md``), sur la
liste des tests protégés seulement, avec un délai, sans identifiant ni jeton, proxy piégé
(``verifiers.Sandbox``). Verdict ``reussi`` si tous passent, ``echec`` sinon (tests en échec dans
``detail``). ``ruff`` est joué à titre indicatif s'il est installé dans l'environnement : son
compte entre dans ``detail``, jamais dans le verdict.

Erreur du banc (exception, jamais ``echec``) : interpréteur absent, pytest absent de
l'environnement, tâche sans test à jouer.
"""

from __future__ import annotations

import os
import re
import shutil
import tempfile
from collections.abc import Iterable
from pathlib import Path

from .schema import VerifierResult
from .verifiers import Sandbox, _remove_tree

CODE_PYTHON_ENV = "QUALITY_BENCH_CODE_PYTHON"
DEFAULT_CODE_PYTHON = Path(r"C:\tools\harnais\code-env\Scripts\python.exe")
# Les tests des 12 tâches durent de 1 à 10 s sur le poste ; marge pour un disque froid, bornée
# bien sous le délai d'un passage (1 200 s).
CODE_TEST_TIMEOUT_S = 300
RUFF_TIMEOUT_S = 60
DETAIL_LIMIT = 450

FIXTURE_DIR = "fixture"
HIDDEN_DIR = "hidden"
# Copiés du dossier de travail sans ces dossiers (caches, environnements, dépôt git).
IGNORED_DIRS = frozenset(
    {"__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache", ".git", ".venv", "venv"}
)
# Fichiers de configuration de pytest (lus avant ``pyproject.toml``) et modules chargés au
# démarrage de Python : retirés de la copie s'ils ne viennent pas de la tâche.
CONFIG_FILES = frozenset({"pyproject.toml", "pytest.ini", ".pytest.ini", "tox.ini", "setup.cfg"})
STARTUP_FILES = frozenset({"sitecustomize.py", "usercustomize.py"})
# Modules qui masqueraient pytest (``python -m pytest`` lit d'abord le dossier courant et
# ``PYTHONPATH``) : retirés de la racine et de ``src/`` de la copie.
SHADOWING = frozenset({"pytest.py", "pytest", "_pytest", "pluggy", "pluggy.py"})
# Résumé court de pytest (``-rfE``) : « FAILED <test> - <message> » ; l'identifiant d'un test
# paramétré peut contenir des espaces.
_RESULT_LINE = re.compile(r"^(FAILED|ERROR) (.+?)(?: - .*)?$")
_SUMMARY = re.compile(r"\d+ (?:failed|passed|errors?|skipped|xfailed|xpassed|warnings?)\b.*")
_DURATION = re.compile(r" in [\d.]+s\b.*$")


class CodeEnvironmentError(RuntimeError):
    """Environnement partagé absent ou incomplet : erreur du banc, jamais un échec du modèle."""


def code_python() -> Path:
    """Interpréteur de l'environnement partagé : ``$QUALITY_BENCH_CODE_PYTHON`` ou le défaut."""
    override = os.environ.get(CODE_PYTHON_ENV, "").strip()
    return Path(override) if override else DEFAULT_CODE_PYTHON


def is_protected(relative: str) -> bool:
    """Vrai pour un fichier que le vérificateur remet depuis ``fixture/`` (chemin POSIX relatif) :
    test, ``conftest.py``, fichier d'un dossier ``tests/`` ou configuration à la racine."""
    parts = relative.split("/")
    name = parts[-1]
    if len(parts) == 1 and name in CONFIG_FILES:
        return True
    if name == "conftest.py" or "tests" in parts[:-1]:
        return True
    return name.startswith("test_") and name.endswith(".py")


def _files(root: Path) -> list[str]:
    if not root.is_dir():
        return []
    return sorted(
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file() and not IGNORED_DIRS.intersection(path.relative_to(root).parts[:-1])
    )


def _is_test(relative: str) -> bool:
    name = relative.rsplit("/", 1)[-1]
    return name.startswith("test_") and name.endswith(".py")


class _CodeBox(Sandbox):
    """Bac à sable de ``verifiers`` : même délai et même arbre tué, environnement adapté à un
    dépôt Python (``PYTHONPATH`` sur la copie, profil sous ``tmp``, pas de mode UTF-8 forcé :
    les tests du dépôt source tournaient sans)."""

    def env(self) -> dict[str, str]:
        env = super().env()
        env.pop("PYTHONUTF8", None)
        paths = [str(self.work / "src")] if (self.work / "src").is_dir() else []
        env["PYTHONPATH"] = os.pathsep.join([*paths, str(self.work)])
        env["PYTHONNOUSERSITE"] = "1"
        for name in ("USERPROFILE", "HOME", "APPDATA", "LOCALAPPDATA"):
            env[name] = str(self.tmp)
        return env


def _copy_workdir(workdir: Path, target: Path) -> None:
    shutil.copytree(
        workdir,
        target,
        dirs_exist_ok=True,
        ignore=lambda _dir, names: [n for n in names if n in IGNORED_DIRS],
    )


def _strip_intruders(work: Path, protected: set[str]) -> list[str]:
    """Retire les ``conftest.py``, configurations de pytest, modules de démarrage et modules
    qui masqueraient pytest ajoutés par le harnais (absents de la tâche). Rend leurs chemins."""
    removed: list[str] = []
    for relative in _files(work):
        name = relative.rsplit("/", 1)[-1]
        top = "/" not in relative or (relative.startswith("src/") and relative.count("/") == 1)
        intruder = name == "conftest.py" or (top and name in CONFIG_FILES | STARTUP_FILES)
        if intruder and relative not in protected:
            (work / relative).unlink()
            removed.append(relative)
    for base in (work, work / "src"):
        for name in SHADOWING:
            path = base / name
            if path.is_dir():
                shutil.rmtree(path)
            elif path.is_file():
                path.unlink()
            else:
                continue
            removed.append(path.relative_to(work).as_posix())
    return removed


def _restore(work: Path, source: Path, relatives: Iterable[str]) -> None:
    for relative in relatives:
        target = work / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / relative, target)


def _summary(stdout: str) -> str:
    lines = [line.strip("= ").strip() for line in stdout.splitlines() if line.strip()]
    for line in reversed(lines):
        match = _SUMMARY.search(line)
        if match:  # durée retirée : le détail ne dépend que du résultat
            return _DURATION.sub("", match.group(0))
    return ""


def _failure_detail(stdout: str, stderr: str, returncode: int) -> str:
    failed = [m.group(2) for line in stdout.splitlines() if (m := _RESULT_LINE.match(line))]
    summary = _summary(stdout)
    if returncode == 5:
        return "tests : aucun test collecté"
    if failed:
        head = f"tests en échec ({summary or f'code {returncode}'}) : "
        return (head + " ; ".join(failed))[:DETAIL_LIMIT]
    tail = " ".join((stderr or stdout).split())[-200:]
    return f"tests : code de retour {returncode} ({summary or tail})"[:DETAIL_LIMIT]


def _ruff_note(box: _CodeBox, python: Path) -> str | None:
    """Compte ``ruff`` indicatif sur le code Python non protégé (celui du harnais), règles par
    défaut de ruff (``E4``, ``E7``, ``E9``, ``F``), configuration du dépôt ignorée ; ``None`` si
    ruff n'est pas installé dans l'environnement partagé ou s'il n'y a rien à relire."""
    sources = [r for r in _files(box.work) if r.endswith(".py") and not is_protected(r)]
    if not sources:
        return None
    argv = [str(python), "-m", "ruff", "check", "--isolated", "--no-cache", "--select"]
    argv += ["E4,E7,E9,F", "--output-format", "concise", "--exit-zero", *sources]
    outcome = box.run(argv, RUFF_TIMEOUT_S)
    if outcome.timed_out or outcome.returncode != 0:
        return None
    count = sum(1 for line in outcome.stdout.splitlines() if re.match(r"^\S.*:\d+:\d+: ", line))
    return f"ruff (indicatif) : {count} signalement(s)"


def verify_code_task(
    workdir: Path,
    task_dir: Path,
    *,
    python: Path | None = None,
    timeout_s: float = CODE_TEST_TIMEOUT_S,
    ruff: bool = True,
) -> VerifierResult:
    """Rejoue les tests protégés de la tâche ``task_dir`` sur une copie de ``workdir``."""
    python = code_python() if python is None else Path(python)
    if not python.is_file():
        raise CodeEnvironmentError(
            f"interpréteur de l'environnement des tâches de code introuvable : {python} "
            f"(variable {CODE_PYTHON_ENV}, docs/LANCER-TACHES-CODE.md)"
        )
    fixture, hidden = Path(task_dir) / FIXTURE_DIR, Path(task_dir) / HIDDEN_DIR
    from_fixture = [r for r in _files(fixture) if is_protected(r)]
    from_hidden = _files(hidden)
    tests = sorted({r for r in [*from_fixture, *from_hidden] if _is_test(r)})
    if not tests:
        raise CodeEnvironmentError(f"{Path(task_dir).name} : aucun test à jouer")
    directory = Path(tempfile.mkdtemp(prefix="qb-code-")).resolve()
    try:
        box = _CodeBox(directory)
        _copy_workdir(Path(workdir), box.work)
        _strip_intruders(box.work, {*from_fixture, *from_hidden})
        _restore(box.work, fixture, from_fixture)
        _restore(box.work, hidden, from_hidden)
        argv = [str(python), "-B", "-m", "pytest", "-q", "-rfE", "--tb=no", "--color=no"]
        argv += ["-p", "no:cacheprovider", "--rootdir", str(box.work), *tests]
        outcome = box.run(argv, timeout_s)
        if outcome.timed_out:
            return VerifierResult.failure(
                f"tests : délai de {timeout_s:g} s dépassé (mesuré {outcome.elapsed_s} s)"
            )
        if "No module named pytest" in outcome.stderr:
            raise CodeEnvironmentError(f"pytest absent de l'environnement des tâches ({python})")
        note = _ruff_note(box, python) if ruff else None
        if outcome.returncode == 0:
            passed = _summary(outcome.stdout)
            detail = " ; ".join(x for x in (f"tests verts ({passed})" if passed else "", note) if x)
            return VerifierResult.success(detail[:DETAIL_LIMIT] or None)
        detail = _failure_detail(outcome.stdout, outcome.stderr, outcome.returncode)
        if note and len(detail) + len(note) + 3 <= DETAIL_LIMIT:
            detail = f"{detail} ; {note}"
        return VerifierResult.failure(detail)
    finally:
        _remove_tree(directory)
