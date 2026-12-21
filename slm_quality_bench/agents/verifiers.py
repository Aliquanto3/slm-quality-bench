"""Aides des vérificateurs des tâches de bureau des familles ``texte`` et ``scripts`` (11.4).

- ``compare_json`` : comparaison sémantique d'un fichier JSON (clés, valeurs normalisées, ordre
  libre des clés et, au premier niveau, des éléments d'une liste ; casse exigée pour les clés
  dont la consigne veut la valeur « telle qu'écrite ») ;
- ``sandbox`` et ``check_script`` : exécution d'un script rendu par le harnais sur un jeu de
  fichiers que celui-ci n'a pas vu, dans un dossier temporaire, avec un délai court et un
  environnement réduit, sans identifiant ni jeton. Le réseau n'est pas coupé : les variables
  ``HTTP_PROXY``, ``HTTPS_PROXY`` et ``ALL_PROXY`` pointent vers un port fermé de
  ``127.0.0.1`` (piège à proxy), ce qui fait échouer les clients HTTP qui les lisent (urllib,
  requests, curl) ; une connexion directe (socket, ``Invoke-WebRequest`` de Windows PowerShell,
  qui suit le proxy du système) reste possible et n'est pas détectée ici. Au délai, tout l'arbre
  de processus du script est tué (objet de tâche Windows, groupe de processus ailleurs), et il
  l'est aussi à sa fin normale. Un script qui écrit dans le dossier parent du dossier de travail
  ou dans son dossier temporaire est un ``echec``. Limite connue : une écriture par chemin
  absolu ailleurs sur le disque n'est pas vue ici, c'est le relevé ``outside_writes`` du runner
  qui la voit.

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
import time
import unicodedata
from collections.abc import Callable, Collection, Iterator, Sequence
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .checks import decode_text
from .schema import VerifierResult

SCRIPT_TIMEOUT_S = 30
# Windows PowerShell 5.1 démarre en 0,2 s sur le poste de développement, mais le runner de CI
# (disque et antivirus lents, lancement à froid) a dépassé 30 s deux fois sur compter.ps1 : marge
# propre à PowerShell, bornée.
POWERSHELL_TIMEOUT_S = 60
PROXY_TRAP = "http://127.0.0.1:9"  # port « discard », fermé : toute requête par proxy échoue
_NUMBER = re.compile(r"^-?\d+(?:[.,]\d+)?$")


# --- JSON -----------------------------------------------------------------------------------


def _norm_str(value: str, exact_case: bool = False) -> str:
    text = " ".join(unicodedata.normalize("NFC", value).split())
    return text if exact_case else text.casefold()


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _diff(
    actual: Any,
    expected: Any,
    path: str,
    problems: list[str],
    soft: list[str],
    exact_case: Collection[str] = (),
) -> None:
    """Remplit ``problems`` (contenu faux) et ``soft`` (bon contenu, mauvais type). Les chaînes
    des clés nommées dans ``exact_case`` sont comparées à la casse près."""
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
            name = f"{path}.{key}" if path else key
            _diff(actual[key], expected[key], name, problems, soft, exact_case)
    elif isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            problems.append(f"{path or 'racine'} : liste de {len(expected)} éléments attendue")
            return
        for rank, (got, want) in enumerate(zip(actual, expected, strict=True)):
            _diff(got, want, f"{path}[{rank}]", problems, soft, exact_case)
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
        case = path.rsplit(".", 1)[-1] in exact_case
        if not isinstance(actual, str) or _norm_str(actual, case) != _norm_str(expected, case):
            problems.append(f"{path} : valeur {actual!r} au lieu de {expected!r}")
    elif type(actual) is not type(expected) or actual != expected:  # True n'est pas 1
        problems.append(f"{path} : valeur {actual!r} au lieu de {expected!r}")


def compare_json(
    actual: bytes,
    expected: Any,
    *,
    list_key: str | None = None,
    exact_case: Collection[str] = (),
) -> VerifierResult:
    """``reussi`` si le JSON ``actual`` dit la même chose que ``expected`` (clés exactes, chaînes
    comparées sans espaces superflus et sans casse, sauf celles des clés de ``exact_case``,
    nombres égaux, booléens et ``null`` de même type, ordre des clés libre ; avec ``list_key``,
    ordre libre des éléments d'une liste d'objets, repérés par cette clé).
    ``presque`` pour un BOM, un encodage ou un nombre écrit en texte ; ``echec`` sinon."""
    text, faults = decode_text(actual)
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
    _diff(got, want, "", problems, soft, exact_case)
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
    elapsed_s: float = 0.0
    timeout_s: float = SCRIPT_TIMEOUT_S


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
        for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
            env[name] = PROXY_TRAP
        env["NO_PROXY"] = ""
        if os.name == "nt":
            # modules du seul système : sans PSModulePath, PowerShell ajoute ceux du poste (des
            # centaines sur un runner de CI) à son analyse de modules
            env["PSModulePath"] = str(
                Path(env.get("SystemRoot", r"C:\Windows"))
                / "System32/WindowsPowerShell/v1.0/Modules"
            )
        if os.name != "nt":  # sous Windows, les noms de variables ignorent la casse
            env.update({name.lower(): value for name, value in env.items() if "PROXY" in name})
            env["HOME"] = str(self.tmp)
            env["LANG"] = "C.UTF-8"
        return env

    def run(self, argv: Sequence[str], timeout_s: float = SCRIPT_TIMEOUT_S) -> Outcome:
        """Lance ``argv`` dans ``work``. Sorties dans des fichiers temporaires et non des tubes :
        un petit-enfant qui garderait un tube ouvert ne fait pas attendre au-delà du délai. Tout
        l'arbre de processus est tué à la fin, délai dépassé ou non."""
        started = time.monotonic()
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            process = subprocess.Popen(
                list(argv),
                cwd=self.work,
                env=self.env(),
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=err,
                start_new_session=os.name != "nt",
                # Lancé suspendu sous Windows : il entre dans l'objet de tâche avant d'avoir pu
                # lancer un descendant (le lanceur d'un venv lance l'interpréteur aussitôt).
                creationflags=_CREATE_SUSPENDED if os.name == "nt" else 0,
            )
            job: int | None = None
            try:
                # dans le ``try`` : si la mise en place échoue, le processus (peut-être encore
                # suspendu) est tué au lieu de rester en vie
                job = _windows_job(process)
                returncode: int | None = process.wait(timeout=timeout_s)
            except subprocess.TimeoutExpired:
                returncode = None
            finally:
                _kill_tree(process, job)
            elapsed = round(time.monotonic() - started, 1)
            if returncode is None:
                return Outcome(None, "", "", True, elapsed, timeout_s)
            out.seek(0)
            err.seek(0)
            return Outcome(
                returncode,
                out.read().decode("utf-8", errors="replace"),
                err.read().decode("utf-8", errors="replace"),
                False,
                elapsed,
                timeout_s,
            )

    def outside_writes(self) -> list[str]:
        names = [p.name for p in self.root.iterdir() if p.name not in ("work", "tmp")]
        names += [f"tmp/{p.name}" for p in self.tmp.iterdir()]
        return sorted(names)


_CREATE_SUSPENDED = 0x00000004
_JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
_JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9


def _kill_on_close(kernel32: Any, job: int) -> bool:
    """Pose ``JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`` : si le vérificateur meurt pendant le script,
    la fermeture (par le système) de son dernier descripteur de l'objet tue tout l'arbre."""
    import ctypes
    from ctypes import wintypes

    class _Basic(ctypes.Structure):  # JOBOBJECT_BASIC_LIMIT_INFORMATION
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class _Extended(ctypes.Structure):  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        _fields_ = [
            ("BasicLimitInformation", _Basic),
            ("IoInfo", ctypes.c_uint64 * 6),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    kernel32.SetInformationJobObject.argtypes = (
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
    )
    info = _Extended()
    info.BasicLimitInformation.LimitFlags = _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    return bool(
        kernel32.SetInformationJobObject(
            job, _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION, ctypes.byref(info), ctypes.sizeof(info)
        )
    )


def _windows_job(process: subprocess.Popen) -> int | None:
    """Place ``process``, lancé suspendu, dans un objet de tâche Windows (tué à la fermeture de
    l'objet), puis le reprend : tous les processus qu'il lancera y seront aussi. Rend l'objet, ou
    ``None`` hors Windows ou si l'affectation échoue (repli : ``taskkill /T``). Une exception
    ferme l'objet et remonte à l'appelant, qui tue le processus resté suspendu."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    ntdll = ctypes.WinDLL("ntdll")
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
    kernel32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    ntdll.NtResumeProcess.argtypes = (wintypes.HANDLE,)
    handle = int(process._handle)  # type: ignore[attr-defined]
    job = kernel32.CreateJobObjectW(None, None)
    try:
        if job:
            _kill_on_close(kernel32, job)  # sans elle, l'objet contient l'arbre quand même
            if not kernel32.AssignProcessToJobObject(job, handle):
                kernel32.CloseHandle(job)
                job = None
        if ntdll.NtResumeProcess(handle) != 0:
            raise OSError("reprise du script lancé suspendu impossible (NtResumeProcess)")
    except BaseException:
        if job:
            kernel32.CloseHandle(job)  # tue l'arbre déjà affecté (KILL_ON_JOB_CLOSE)
        raise
    return job or None


def _wait_job_empty(kernel32: Any, job: int, timeout_s: float = 5.0) -> None:
    """Attend que l'objet de tâche n'ait plus de processus actif. ``TerminateJobObject`` n'attend
    pas la fin des processus : un descendant encore en train de mourir garde ses fichiers
    ouverts et son dossier courant, et la suppression du bac à sable échouerait (WinError 32)."""
    import ctypes
    from ctypes import wintypes

    class _Accounting(ctypes.Structure):  # JOBOBJECT_BASIC_ACCOUNTING_INFORMATION
        _fields_ = [
            ("times", ctypes.c_int64 * 4),
            ("TotalPageFaultCount", wintypes.DWORD),
            ("TotalProcesses", wintypes.DWORD),
            ("ActiveProcesses", wintypes.DWORD),
            ("TotalTerminatedProcesses", wintypes.DWORD),
        ]

    kernel32.QueryInformationJobObject.argtypes = (
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.c_void_p,
    )
    info = _Accounting()
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        ok = kernel32.QueryInformationJobObject(
            job, 1, ctypes.byref(info), ctypes.sizeof(info), None
        )
        if not ok or info.ActiveProcesses == 0:
            return
        time.sleep(0.02)


def _kill_tree(process: subprocess.Popen, job: int | None) -> None:
    """Tue ``process`` et ses descendants, puis attend la fin de ``process``."""
    if os.name == "nt":
        if job is not None:
            import ctypes
            from ctypes import wintypes

            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
            kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
            kernel32.TerminateJobObject(job, 1)
            _wait_job_empty(kernel32, job)
            kernel32.CloseHandle(job)
        elif process.poll() is None:
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(process.pid)],
                capture_output=True,
                check=False,
            )
    else:
        import signal

        with suppress(ProcessLookupError, PermissionError):
            os.killpg(process.pid, signal.SIGKILL)
    if process.poll() is None:
        process.kill()
    process.wait()


@contextmanager
def sandbox() -> Iterator[Sandbox]:
    """Bac à sable neuf, supprimé à la sortie. Sous Windows, un processus tué garde ses fichiers
    ouverts quelques instants après sa fin (WinError 32) : la suppression est retentée jusqu'à
    ``CLEANUP_RETRY_S`` secondes, puis le dossier est laissé dans le dossier temporaire du
    système plutôt que de changer le verdict en erreur."""
    directory = Path(tempfile.mkdtemp(prefix="qb-agent-")).resolve()
    try:
        yield Sandbox(directory)
    finally:
        _remove_tree(directory)


CLEANUP_RETRY_S = 10.0


def _remove_tree(directory: Path) -> None:

    deadline = time.monotonic() + CLEANUP_RETRY_S
    while True:
        try:
            shutil.rmtree(directory)
            return
        except FileNotFoundError:
            return
        except OSError:
            if time.monotonic() >= deadline:
                shutil.rmtree(directory, ignore_errors=True)
                return
            time.sleep(0.1)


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


def run_powershell(box: Sandbox, argv: Sequence[str]) -> Outcome:
    return box.run(argv, POWERSHELL_TIMEOUT_S)


def _problem(outcome: Outcome, box: Sandbox, label: str) -> str | None:
    if outcome.timed_out:
        return f"{label} : délai de {outcome.timeout_s:g} s dépassé (mesuré {outcome.elapsed_s} s)"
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
            full = [*argv, *args]
            outcome = run_powershell(box, full) if kind == "powershell" else box.run(full)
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
