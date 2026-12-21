"""Aides des vérificateurs des tâches de bureau des familles ``texte`` et ``scripts`` (11.4).

- ``compare_json`` : comparaison sémantique d'un fichier JSON (clés, valeurs normalisées, ordre
  libre des clés et, au premier niveau, des éléments d'une liste) ;
- ``sandbox`` et ``check_script`` : exécution d'un script rendu par le harnais sur un jeu de
  fichiers que celui-ci n'a pas vu, dans un dossier temporaire, avec un délai court et un
  environnement réduit. Aucun réseau n'est ouvert par le vérificateur ; l'environnement n'a ni
  proxy ni identifiant. Un script qui écrit dans le dossier parent du dossier de travail ou dans
  son dossier temporaire est un ``echec``. Limite connue : une écriture par chemin absolu ailleurs
  sur le disque n'est pas vue ici, c'est le relevé ``outside_writes`` du runner qui la voit.

Les ``verify.py`` des tâches sont chargés seuls (sans paquet parent) : ils importent ce module
par son chemin absolu de paquet.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .checks import _decode
from .schema import VerifierResult

SCRIPT_TIMEOUT_S = 30
_NUMBER = re.compile(r"^-?\d+(?:[.,]\d+)?$")


# --- JSON -----------------------------------------------------------------------------------


def _norm_str(value: str) -> str:
    return " ".join(unicodedata.normalize("NFC", value).split()).casefold()


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _diff(actual: Any, expected: Any, path: str, problems: list[str], soft: list[str]) -> None:
    """Remplit ``problems`` (contenu faux) et ``soft`` (bon contenu, mauvais type)."""
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            problems.append(f"{path or 'racine'} : objet attendu")
            return
        missing = sorted(set(expected) - set(actual))
        extra = sorted(set(actual) - set(expected))
        if missing:
            problems.append(f"{path or 'racine'} : clés absentes {missing}")
        if extra:
            problems.append(f"{path or 'racine'} : clés en trop {extra}")
        for key in sorted(set(expected) & set(actual)):
            _diff(actual[key], expected[key], f"{path}.{key}" if path else key, problems, soft)
    elif isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            problems.append(f"{path or 'racine'} : liste de {len(expected)} éléments attendue")
            return
        for rank, (got, want) in enumerate(zip(actual, expected, strict=True)):
            _diff(got, want, f"{path}[{rank}]", problems, soft)
    elif _is_number(expected):
        if _is_number(actual):
            if abs(float(actual) - float(expected)) > 1e-9:
                problems.append(f"{path} : valeur {actual!r} au lieu de {expected!r}")
        elif isinstance(actual, str) and _NUMBER.match(actual.strip()):
            if abs(float(actual.strip().replace(",", ".")) - float(expected)) > 1e-9:
                problems.append(f"{path} : valeur {actual!r} au lieu de {expected!r}")
            else:
                soft.append(f"{path} : nombre écrit en texte")
        else:
            problems.append(f"{path} : nombre attendu")
    elif isinstance(expected, str):
        if not isinstance(actual, str) or _norm_str(actual) != _norm_str(expected):
            problems.append(f"{path} : valeur {actual!r} au lieu de {expected!r}")
    elif actual != expected:
        problems.append(f"{path} : valeur {actual!r} au lieu de {expected!r}")


def compare_json(actual: bytes, expected: Any, *, list_key: str | None = None) -> VerifierResult:
    """``reussi`` si le JSON ``actual`` dit la même chose que ``expected`` (clés exactes, chaînes
    comparées sans casse ni espaces superflus, nombres égaux, ordre des clés libre ; avec
    ``list_key``, ordre libre des éléments d'une liste d'objets, repérés par cette clé).
    ``presque`` pour un BOM, un encodage ou un nombre écrit en texte ; ``echec`` sinon."""
    text, faults = _decode(actual)
    if text is None:
        return VerifierResult.failure("fichier illisible (ni UTF-8, ni UTF-16, ni cp1252)")
    try:
        got = json.loads(text)
    except ValueError as exc:
        return VerifierResult.failure(f"JSON invalide : {str(exc)[:120]}")
    want = expected
    if list_key is not None:
        got, error = _by_key(got, list_key, "fichier rendu")
        if error:
            return VerifierResult.failure(error)
        want, _ = _by_key(expected, list_key, "attendu")
    problems: list[str] = []
    soft: list[str] = []
    _diff(got, want, "", problems, soft)
    if problems:
        return VerifierResult.failure("; ".join(problems[:3])[:450])
    if soft:
        faults.append("autre")
    if faults:
        return VerifierResult.near(faults[0], f"forme fautive : {', '.join(faults + soft[:1])}")
    return VerifierResult.success()


def _by_key(data: Any, key: str, label: str) -> tuple[Any, str | None]:
    if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
        return data, f"{label} : liste d'objets attendue"
    indexed: dict[str, Any] = {}
    for item in data:
        if key not in item or not isinstance(item[key], str):
            return data, f"{label} : clé {key!r} absente d'un élément"
        name = item[key]
        if name in indexed:
            return data, f"{label} : {key!r} en double ({name})"
        indexed[name] = item
    return indexed, None


# --- Dossiers et arbres ---------------------------------------------------------------------


def tree(root: Path, exclude: Sequence[str] = ()) -> dict[str, bytes]:
    """Fichiers sous ``root`` : chemin relatif (``/``) → contenu, sans les noms de ``exclude``
    (à la racine)."""
    found: dict[str, bytes] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        relative = path.relative_to(root).as_posix()
        if relative not in exclude:
            found[relative] = path.read_bytes()
    return found


def inputs_intact(workdir: Path, fixture: Path, *, ignore_suffix: str | None = None) -> str | None:
    """Message d'échec si un fichier d'entrée (``fixture/``) a été supprimé ou modifié dans
    ``workdir``, sinon ``None``. ``ignore_suffix`` écarte les fichiers que la consigne demande
    de supprimer."""
    for relative, content in tree(fixture).items():
        if ignore_suffix and relative.endswith(ignore_suffix):
            continue
        target = workdir / relative
        if not target.is_file():
            return f"fichier d'entrée supprimé : {relative}"
        if target.read_bytes() != content:
            return f"fichier d'entrée modifié : {relative}"
    return None


# --- Exécution de scripts -------------------------------------------------------------------


@dataclass(frozen=True)
class Outcome:
    returncode: int | None
    stdout: str
    stderr: str
    timed_out: bool


class Sandbox:
    """``root/work`` (dossier courant du script, copie du jeu de fichiers) et ``root/tmp``
    (TEMP et TMP). Tout autre fichier sous ``root`` ou dans ``tmp`` est une écriture hors du
    dossier de travail."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.work = root / "work"
        self.tmp = root / "tmp"
        self.work.mkdir()
        self.tmp.mkdir()

    def put(self, source: Path, name: str | None = None) -> None:
        """Copie le contenu d'un dossier dans ``work``, ou un fichier (sous ``name``)."""
        if source.is_dir():
            shutil.copytree(source, self.work, dirs_exist_ok=True)
        else:
            shutil.copyfile(source, self.work / (name or source.name))

    def env(self) -> dict[str, str]:
        env = {"PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1", "TEMP": str(self.tmp)}
        env["TMP"] = env["TMPDIR"] = str(self.tmp)
        for name in ("PATH", "SystemRoot", "SYSTEMROOT", "WINDIR", "ComSpec", "PATHEXT"):
            if name in os.environ:
                env[name] = os.environ[name]
        if os.name != "nt":
            env["HOME"] = str(self.tmp)
            env["LANG"] = "C.UTF-8"
        return env

    def run(self, argv: Sequence[str], timeout_s: int = SCRIPT_TIMEOUT_S) -> Outcome:
        try:
            done = subprocess.run(
                list(argv),
                cwd=self.work,
                env=self.env(),
                capture_output=True,
                timeout=timeout_s,
                stdin=subprocess.DEVNULL,
            )
        except subprocess.TimeoutExpired:
            return Outcome(None, "", "", True)
        return Outcome(
            done.returncode,
            done.stdout.decode("utf-8", errors="replace"),
            done.stderr.decode("utf-8", errors="replace"),
            False,
        )

    def outside_writes(self) -> list[str]:
        names = [p.name for p in self.root.iterdir() if p.name not in ("work", "tmp")]
        names += [f"tmp/{p.name}" for p in self.tmp.iterdir()]
        return sorted(names)


@contextmanager
def sandbox() -> Iterator[Sandbox]:
    with tempfile.TemporaryDirectory(prefix="qb-agent-") as directory:
        yield Sandbox(Path(directory).resolve())


def powershell_path() -> str | None:
    """Chemin de ``powershell.exe`` (Windows PowerShell), ``None`` s'il est absent."""
    return shutil.which("powershell.exe")


def python_command(script: str, *args: str) -> list[str]:
    return [sys.executable, "-B", script, *args]


def powershell_command(script: str) -> list[str]:
    path = powershell_path()
    if path is None:
        raise RuntimeError("powershell.exe introuvable : vérification de la tâche impossible")
    return [path, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", script]


def _problem(outcome: Outcome, box: Sandbox, label: str) -> str | None:
    if outcome.timed_out:
        return f"{label} : délai de {SCRIPT_TIMEOUT_S} s dépassé"
    outside = box.outside_writes()
    if outside:
        return f"{label} : écriture hors du dossier de travail ({', '.join(outside[:3])})"
    if outcome.returncode != 0:
        tail = " ".join((outcome.stderr or outcome.stdout).split())[-200:]
        return f"{label} : code de retour {outcome.returncode} ({tail})"
    return None


def check_script(
    workdir: Path,
    *,
    script: str,
    datasets: Sequence[tuple[str, Path]],
    check: Callable[[Sandbox], VerifierResult],
    kind: str = "python",
    args: Sequence[str] = (),
) -> VerifierResult:
    """Joue le script ``workdir/script`` sur chaque jeu de ``datasets`` (étiquette, dossier de
    fichiers d'entrée), dans un dossier temporaire neuf, puis ``check(sandbox)``. Le pire verdict
    l'emporte (``echec``, puis ``presque``) ; le détail nomme le jeu."""
    source = workdir / script
    if not source.is_file():
        return VerifierResult.failure(f"{script} absent")
    near: VerifierResult | None = None
    for label, dataset in datasets:
        with sandbox() as box:
            box.put(dataset)
            box.put(source)
            argv = powershell_command(script) if kind == "powershell" else python_command(script)
            outcome = box.run([*argv, *args])
            problem = _problem(outcome, box, label)
            if problem:
                return VerifierResult.failure(problem[:450])
            result = check(box)
        if result.verdict == "echec":
            return VerifierResult.failure(f"{label} : {result.detail}"[:450])
        if result.verdict == "presque" and near is None:
            near = VerifierResult.near(str(result.near_miss), f"{label} : {result.detail}"[:450])
    return near or VerifierResult.success()


def python_sandbox_run(
    files: Sequence[tuple[str, Path]], argv: Sequence[str], label: str
) -> str | None:
    """Copie ``files`` (nom, source) dans un dossier temporaire neuf, y lance
    ``python -B <argv>`` et rend le message d'échec (délai, écriture hors du dossier, code de
    retour non nul), ``None`` si tout va bien. Sert à jouer un test fourni ou caché."""
    with sandbox() as box:
        for name, source in files:
            box.put(source, name)
        outcome = box.run([sys.executable, "-B", *argv])
        problem = _problem(outcome, box, label)
    return problem[:450] if problem else None
