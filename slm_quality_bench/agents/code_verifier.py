"""Vérificateur commun des tâches de code (11.10, fiche § 5 « Code », contrat § 2).

Chaque ``verify.py`` de ``agents/tasks/code/<id>/`` appelle ``verify_code_task``. Le dossier de
travail du harnais n'est jamais modifié : il est copié dans un dossier temporaire neuf, puis
les fichiers protégés y sont remis depuis le dossier de la tâche :

- les tests existants et la configuration de ``fixture/`` (fichiers ``test_*.py`` et
  ``conftest.py``, tout fichier d'un dossier ``tests/``, ``pyproject.toml``, ``pytest.ini``…) :
  un test supprimé, affaibli ou « corrigé » par le harnais est rejoué tel que fourni ;
- les tests cachés de ``hidden/`` (version du commit), qui l'emportent sur ceux de ``fixture/``.

Un ``conftest.py`` (à toute profondeur), un fichier de configuration de pytest, un
``sitecustomize.py`` ou un fichier d'une zone protégée (dossier ``tests/``, ``test_*.py``) ajouté
par le harnais est retiré de la copie : il pourrait sauter ou maquiller les tests, ou masquer un
module du projet depuis ``tests/`` ; un module de la racine ou de ``src/`` qui porte le nom d'un module de la
bibliothèque standard ou d'un paquet de l'environnement partagé (``numpy/``, ``yaml.py``,
``pytest.py``…) aussi : placé devant ``site-packages`` sur ``PYTHONPATH``, il le masquerait. Puis
pytest est joué avec l'interpréteur de l'environnement partagé (``$QUALITY_BENCH_CODE_PYTHON``,
défaut ``C:\\tools\\harnais\\code-env\\Scripts\\python.exe``, ``docs/LANCER-TACHES-CODE.md``), sur
la liste des tests protégés seulement, avec la configuration de ``fixture/`` désignée par ``-c``
(toute autre configuration du dossier est ignorée), un délai, sans identifiant ni jeton, proxy
piégé (``verifiers.Sandbox``). Verdict ``reussi`` si pytest sort à 0 et que son rapport JUnit
compte au moins un test, tous passés (un test sauté ou en ``xfail`` ne compte pas, un processus
qui sort sans rapport non plus) ; ``echec`` sinon (tests en échec dans ``detail``). ``ruff`` est
joué à titre indicatif s'il est installé dans l'environnement : son compte entre dans
``detail``, jamais dans le verdict.

Erreur du banc (exception, jamais ``echec``) : interpréteur absent, paquet de l'environnement
partagé absent (pytest compris : « No module named » d'un paquet que ``python -I`` ne sait pas
importer), tâche sans test à jouer.

Limite connue : le code du harnais s'exécute dans le processus de pytest ; un code qui
réécrirait pytest lui-même n'est pas arrêté ici (pas de bac à sable système, comme les scripts
de bureau).
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ElementTree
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
# Fichiers de configuration de pytest, dans son ordre de recherche, et modules chargés au
# démarrage de Python : retirés de la copie s'ils ne viennent pas de la tâche.
CONFIG_ORDER = ("pytest.ini", ".pytest.ini", "pyproject.toml", "tox.ini", "setup.cfg")
CONFIG_FILES = frozenset(CONFIG_ORDER)
STARTUP_FILES = frozenset({"sitecustomize.py", "usercustomize.py"})
# Modules de premier niveau de l'environnement partagé (requirements-code-env.txt et leurs
# dépendances) : un module du même nom posé par le harnais à la racine ou dans ``src/`` passerait
# devant (``python -m pytest`` lit d'abord le dossier courant, puis ``PYTHONPATH``) ; il est retiré,
# comme un module qui porte le nom d'un module de la bibliothèque standard. Une dépendance de cette
# liste introuvable par ``python -I`` est une erreur du banc, pas un échec du modèle.
SHARED_MODULES = frozenset(
    {
        *("pytest", "_pytest", "py", "pluggy", "iniconfig", "packaging", "colorama", "pygments"),
        *("yaml", "_yaml", "numpy", "scipy", "cvss", "ruff"),
        *("pydantic", "pydantic_core", "annotated_types", "typing_extensions", "typing_inspection"),
        *("httpx", "httpcore", "h11", "anyio", "certifi", "idna"),
    }
)
SHADOWED = SHARED_MODULES | frozenset(sys.stdlib_module_names)
JUNIT_NAME = "pytest-junit.xml"
_MISSING_MODULE = re.compile(r"No module named '?([A-Za-z_]\w*)")
# Résumé court de pytest (``-rfE``) : « FAILED <test> - <message> » ; l'identifiant d'un test
# paramétré peut contenir des espaces.
_RESULT_LINE = re.compile(r"^(FAILED|ERROR) (.+?)(?: - .*)?$")
_SUMMARY = re.compile(r"\d+ (?:failed|passed|errors?|skipped|xfailed|xpassed|warnings?)\b.*")
_DURATION = re.compile(r" in [\d.]+s\b.*$")


class CodeEnvironmentError(RuntimeError):
    """Environnement partagé absent ou incomplet : erreur du banc, jamais un échec du modèle."""


REQUIREMENTS = Path(__file__).resolve().parents[2] / "requirements-code-env.txt"
# Modules importés par les tâches de code (un par paquet de requirements-code-env.txt ; ruff, qui
# n'est qu'indicatif dans le détail, est exclu). Lien avec le fichier vérifié par
# ``test_imports_exiges_alignes_sur_requirements``.
REQUIRED_IMPORTS = ("pytest", "yaml", "numpy", "scipy", "pydantic", "cvss", "httpx")
ENV_CHECK_TIMEOUT_S = 120
_BOM = b"\xef\xbb\xbf"
# Importe chaque module (un paquet présent mais cassé échoue ici, pas dans les tâches), puis écrit
# la version et les modules en échec sur les deux dernières lignes (un import qui écrit sur la
# sortie ne les décale pas).
_ENV_CHECK = """\
import importlib, sys
bad = []
for name in {names!r}:
    try:
        importlib.import_module(name)
    except Exception:
        bad.append(name)
print(".".join(map(str, sys.version_info[:3])))
print(" ".join(bad))
"""


def requirements_hash(path: Path | None = None) -> str:
    """Empreinte SHA-256 de ``requirements-code-env.txt`` (BOM UTF-8 retiré, fins de ligne
    normalisées)."""
    text = (REQUIREMENTS if path is None else Path(path)).read_bytes()
    text = text.removeprefix(_BOM)
    return hashlib.sha256(text.replace(b"\r\n", b"\n")).hexdigest()


def code_python() -> Path:
    """Interpréteur de l'environnement partagé : ``$QUALITY_BENCH_CODE_PYTHON`` ou le défaut."""
    override = os.environ.get(CODE_PYTHON_ENV, "").strip()
    return Path(override) if override else DEFAULT_CODE_PYTHON


def check_code_environment(python: Path | None = None) -> dict[str, str]:
    """Contrôle avant campagne : l'interpréteur existe et importe réellement les paquets de
    ``requirements-code-env.txt`` (``-I``). Rend ``{"python": version, "requirements":
    empreinte}`` (champs du manifeste) ; ``CodeEnvironmentError`` sinon."""
    try:
        digest = requirements_hash()
    except OSError as exc:  # installation non éditable : fichier hors du paquet
        raise CodeEnvironmentError(
            f"requirements-code-env.txt illisible ({REQUIREMENTS}) : {exc.strerror or exc} ; "
            "lancer une campagne de code depuis le dépôt (installation éditable)"
        ) from None
    python = code_python() if python is None else Path(python)
    if not python.is_file():
        raise CodeEnvironmentError(
            f"interpréteur de l'environnement des tâches de code introuvable : {python} "
            f"(variable {CODE_PYTHON_ENV}, docs/LANCER-TACHES-CODE.md)"
        )
    code = _ENV_CHECK.format(names=list(REQUIRED_IMPORTS))
    try:
        done = subprocess.run(
            [str(python), "-I", "-c", code],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=ENV_CHECK_TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise CodeEnvironmentError(
            f"interpréteur de l'environnement des tâches de code inutilisable : {python} ({exc})"
        ) from None
    lines = done.stdout.splitlines()
    if done.returncode != 0 or len(lines) < 2:
        raise CodeEnvironmentError(
            f"interpréteur de l'environnement des tâches de code cassé : {python} "
            f"(code {done.returncode} ; variable {CODE_PYTHON_ENV}, docs/LANCER-TACHES-CODE.md)"
        )
    version, missing = lines[-2].strip(), lines[-1].split()
    if missing:
        raise CodeEnvironmentError(
            f"paquet(s) absent(s) ou non importable(s) de l'environnement des tâches de code "
            f"({python}) : {', '.join(missing)} (requirements-code-env.txt)"
        )
    return {"python": version, "requirements": digest}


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


def _module_name(name: str) -> str:
    """Nom de module d'une entrée de dossier : ``numpy`` pour ``numpy/``, ``yaml.py``,
    ``_yaml.cp314-win_amd64.pyd``."""
    return name.split(".", 1)[0]


def _strip_intruders(work: Path, protected: set[str], task_files: set[str]) -> list[str]:
    """Retire les ``conftest.py`` (à toute profondeur), configurations de pytest, modules de
    démarrage et fichiers des zones protégées (``tests/``, ``test_*.py``) ajoutés par le harnais
    (absents de la tâche), et, à la racine et dans ``src/``,
    les modules qui masqueraient la bibliothèque standard ou un paquet de l'environnement partagé
    (sauf ceux de la tâche : ``task_files``, fichiers de ``fixture/`` et ``hidden/``). Rend leurs
    chemins."""
    removed: list[str] = []
    for relative in _files(work):
        name = relative.rsplit("/", 1)[-1]
        # Un fichier ajouté là où la tâche protège (dossier ``tests/``, ``test_*.py``) n'est
        # jamais joué, mais un module posé dans ``tests/`` (inséré dans ``sys.path`` par pytest)
        # masquerait celui du projet : retiré aussi.
        intruder = name == "conftest.py" or name in CONFIG_FILES | STARTUP_FILES
        intruder = intruder or is_protected(relative)
        if intruder and relative not in protected:
            (work / relative).unlink()
            removed.append(relative)
    task_top = {relative.split("/", 1)[0] for relative in task_files}
    task_top |= {r.split("/")[1] for r in task_files if r.startswith("src/") and r.count("/")}
    for base in (work, work / "src"):
        if not base.is_dir():
            continue
        for path in sorted(base.iterdir()):
            if _module_name(path.name) not in SHADOWED or path.name in task_top:
                continue
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
            removed.append(path.relative_to(work).as_posix())
    return removed


def _config_args(work: Path, tmp: Path, protected: Iterable[str]) -> list[str]:
    """``-c`` vers la configuration de pytest de la tâche (racine de ``fixture/``), sinon vers
    un ``pytest.ini`` vide hors du dossier de travail : aucune autre n'est lue."""
    for name in CONFIG_ORDER:
        if name in protected:
            return ["-c", str(work / name)]
    empty = tmp / "pytest.ini"
    empty.write_text("[pytest]\n", encoding="utf-8")
    return ["-c", str(empty)]


def _junit_counts(report: Path) -> dict[str, int] | None:
    """Comptes du rapport JUnit de pytest (``tests``, ``failures``, ``errors``, ``skipped``),
    ``None`` s'il est absent ou illisible."""
    try:
        root = ElementTree.parse(report).getroot()
    except OSError, ElementTree.ParseError:
        return None
    suites = [root] if root.tag == "testsuite" else root.findall("testsuite")
    if not suites:
        return None
    keys = ("tests", "failures", "errors", "skipped")
    try:
        return {key: sum(int(suite.get(key, "0")) for suite in suites) for key in keys}
    except ValueError:
        return None


def _missing_dependencies(box: _CodeBox, python: Path, texts: Iterable[str]) -> list[str]:
    """Paquets de l'environnement partagé cités par « No module named » et que l'interpréteur
    ne sait pas importer hors du dossier de travail (``-I``) : manque de l'environnement."""
    cited = sorted(
        {m.group(1) for text in texts for m in _MISSING_MODULE.finditer(text)} & SHARED_MODULES
    )
    missing = []
    for name in cited:
        check = box.run([str(python), "-I", "-c", f"import {name}"], RUFF_TIMEOUT_S)
        if check.timed_out or check.returncode != 0:
            missing.append(name)
    return missing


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


def _unclean_detail(stdout: str, counts: dict[str, int] | None) -> str:
    """Sortie à 0 sans « tous les tests passés » : rapport absent, tests sautés ou en xfail."""
    if counts is None:
        return "tests : pytest sorti à 0 sans rapport de tests (processus interrompu)"
    summary = _summary(stdout) or f"{counts['tests']} test(s)"
    return f"tests sautés ou en xfail, non comptés comme passés ({summary})"[:DETAIL_LIMIT]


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
        protected = {*from_fixture, *from_hidden}
        _strip_intruders(box.work, protected, {*_files(fixture), *from_hidden})
        _restore(box.work, fixture, from_fixture)
        _restore(box.work, hidden, from_hidden)
        report = box.tmp / JUNIT_NAME
        argv = [str(python), "-B", "-m", "pytest", "-q", "-rfE", "--tb=no", "--color=no"]
        argv += [*_config_args(box.work, box.tmp, protected), "--rootdir", str(box.work)]
        argv += ["-p", "no:cacheprovider", f"--junitxml={report}", *tests]
        outcome = box.run(argv, timeout_s)
        if outcome.timed_out:
            return VerifierResult.failure(
                f"tests : délai de {timeout_s:g} s dépassé (mesuré {outcome.elapsed_s} s)"
            )
        counts = _junit_counts(report)
        clean = counts is not None and counts["tests"] > 0
        clean = clean and counts["failures"] == counts["errors"] == counts["skipped"] == 0
        if outcome.returncode != 0 or not clean:
            junit = report.read_text(encoding="utf-8", errors="replace") if report.is_file() else ""
            missing = _missing_dependencies(box, python, (outcome.stdout, outcome.stderr, junit))
            if missing:
                raise CodeEnvironmentError(
                    f"paquet(s) absent(s) de l'environnement des tâches de code ({python}) : "
                    f"{', '.join(missing)} (requirements-code-env.txt)"
                )
        note = _ruff_note(box, python) if ruff else None
        if outcome.returncode == 0 and clean:
            passed = _summary(outcome.stdout)
            detail = " ; ".join(x for x in (f"tests verts ({passed})" if passed else "", note) if x)
            return VerifierResult.success(detail[:DETAIL_LIMIT] or None)
        if outcome.returncode == 0:
            detail = _unclean_detail(outcome.stdout, counts)
        else:
            detail = _failure_detail(outcome.stdout, outcome.stderr, outcome.returncode)
        if note and len(detail) + len(note) + 3 <= DETAIL_LIMIT:
            detail = f"{detail} ; {note}"
        return VerifierResult.failure(detail)
    finally:
        _remove_tree(directory)
