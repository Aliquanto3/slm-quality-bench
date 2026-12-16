"""Client de ``llama-server`` (llama.cpp), second moteur de génération (AD-19).

Seul constructeur des requêtes vers ``llama-server`` ; n'importe que ``common/``. Satisfait le
protocole ``Backend`` (``common/backend.py``) : ``name = "llamacpp"``, ``recover_limit = 1``.

- Transport ``httpx2`` synchrone vers ``http://127.0.0.1:<port libre>`` seulement ;
  ``POST /v1/chat/completions`` en streaming SSE jusqu'à ``data: [DONE]`` ; ``GET /health``,
  ``GET /props`` et ``GET /v1/models``.
- Cycle de vie : un serveur par couple (modèle, ``num_ctx``), lancé paresseusement par ``chat`` ;
  processus enfant non détaché (fabrique injectée ; sous Windows, Job Object à arrêt automatique),
  pid dans ``llamacpp.pid``, journal ``llamacpp-<n>.log``, arrêt à ``unload``, au changement de
  couple, à ``close()`` et à la sortie du bloc ``with``.
- Une panne du serveur lève ``BackendUnavailableError`` ; ``recover()`` le relance une fois
  (relance du dernier couple) et vérifie la version. Erreur du banc ≠ échec du modèle : rien ici
  ne convertit l'une en l'autre.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Collection, Mapping, Sequence
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlsplit

import httpx2

from slm_quality_bench.common.backend import (
    BackendCapabilityError,
    BackendContextExceededError,
    BackendGoneError,
    BackendRequestError,
    BackendUnavailableError,
    BackendVersionChangedError,
    ChatResult,
    read_top_logprobs,
)
from slm_quality_bench.common.canonical import plain_json
from slm_quality_bench.common.preflight import LaunchError, resolve_model
from slm_quality_bench.llamacpp import serverlog

LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1"})
PID_FILE = "llamacpp.pid"
PREFLIGHT_NUM_CTX = 2048  # plus petit palier : lancement bref du préflight (AD-19)
HEALTH_POLL_S = 1.0
STOP_TIMEOUT_S = 10.0
SYSTEMONE_PATH = "/v1/systemone"  # décision (AD-20)
APPLY_TEMPLATE_PATH = "/apply-template"  # probabilités d'options (story 3b)
COMPLETION_PATH = "/completion"
OPTION_TOP_LOGPROBS = 20  # ``n_probs`` ; 20 options au plus par question (contrat § 2)
SAMPLING_KEYS = ("top_k", "top_p", "min_p", "repeat_penalty", "repeat_last_n")
# finish_reason de llama-server → done_reason ; toute autre valeur est une anomalie du serveur.
FINISH_REASONS = {"stop": "stop", "tool_calls": "stop", "length": "length"}
_CONTEXT_TOKENS = re.compile(r"\((\d+) tokens\) exceeds the available context size \((\d+)")


class ServerProcess(Protocol):
    """Processus enfant vu par le client (``subprocess.Popen`` ou un faux)."""

    pid: int

    def poll(self) -> int | None: ...
    def terminate(self) -> None: ...
    def kill(self) -> None: ...
    def wait(self, timeout: float | None = None) -> int: ...


ProcessFactory = Callable[[Sequence[str], Path], ServerProcess]


def check_local_host(host: str) -> str:
    """Rend l'hôte, ou lève ``ValueError`` s'il quitte la machine."""
    parts = urlsplit(host if "://" in host else f"//{host}")
    if parts.hostname not in LOCAL_HOSTS or parts.port is not None or parts.path:
        raise ValueError(
            f"hôte de llama-server refusé : {host!r} (seuls localhost et 127.0.0.1 sont permis)"
        )
    return parts.hostname


def free_port(host: str = "127.0.0.1") -> int:
    """Port TCP libre de la machine."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


# Commandes des processus du système (``tasklist``/``taskkill`` sous Windows, ``ps``/``kill``
# ailleurs) : frontière remplacée par les tests, qui simulent le processus resté vivant.
RUN: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run
SERVER_NAME = "llama-server"


def _run_system(command: list[str]) -> subprocess.CompletedProcess[str] | None:
    try:
        return RUN(  # noqa: S603 (commande fixe, sans shell)
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=STOP_TIMEOUT_S,
        )
    except OSError, subprocess.TimeoutExpired:
        return None


def process_name(pid: int) -> str | None:
    """Nom de programme du processus ``pid`` ; ``None`` s'il n'existe pas.
    ``BackendUnavailableError`` si la commande échoue : un processus peut-être vivant n'est
    jamais lu comme absent."""
    windows = sys.platform == "win32"
    command = (
        ["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"]
        if windows
        else ["ps", "-p", str(pid), "-o", "comm="]
    )
    result = _run_system(command)
    absent = (
        result is not None
        and result.returncode != 0
        and not windows
        and not result.stdout.strip()
        and not result.stderr.strip()
    )
    if absent:
        return None  # ps -p : code 1 sans sortie, aucun processus de ce pid
    if result is None or result.returncode != 0:
        detail = "" if result is None else (result.stderr or result.stdout or "").strip()
        raise BackendUnavailableError(
            f"liste des processus illisible ({command[0]}, pid {pid} : "
            f"{detail or 'échec ou délai dépassé'})"
        )
    for line in result.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        if not windows:
            return os.path.basename(line)
        fields = next(csv.reader([line]), [])
        if len(fields) >= 2 and fields[1].strip() == str(pid):
            return fields[0]
    return None


def _is_server(name: str, binary: str) -> bool:
    stem = Path(name.replace("\\", "/")).name.lower().removesuffix(".exe")
    expected = Path(str(binary).replace("\\", "/")).name.lower().removesuffix(".exe")
    return stem in {SERVER_NAME, expected}


KILL_POLL_S = 0.5


def kill_process(pid: int, binary: str, sleep: Callable[[float], None] = time.sleep) -> None:
    """Arrête le processus ``pid`` (arbre compris sous Windows), puis vérifie qu'il est parti
    (au plus ``STOP_TIMEOUT_S``) ; ``BackendUnavailableError`` s'il vit encore. Un échec de la
    commande sur un processus déjà sorti (course) n'est pas une erreur."""
    command = (
        ["taskkill", "/PID", str(pid), "/T", "/F"]
        if sys.platform == "win32"
        else ["kill", "-KILL", str(pid)]
    )
    result = _run_system(command)
    failed = result is None or result.returncode != 0
    for attempt in range(int(STOP_TIMEOUT_S / KILL_POLL_S)):
        if attempt:
            sleep(KILL_POLL_S)
        name = process_name(pid)
        if name is None or not _is_server(name, binary):
            return
        if failed:
            break
    detail = "" if result is None else (result.stderr or result.stdout or "").strip()
    if not failed:
        detail = "toujours vivant après l'arrêt"
    raise BackendUnavailableError(
        f"llama-server resté vivant (pid {pid}) : arrêt impossible ({detail or 'échec'})"
    )


def stop_stale_server(
    campaign_dir: Path, binary: str, sleep: Callable[[float], None] = time.sleep
) -> str | None:
    """Au lancement de ``generate`` ou ``precheck``, ``machine.lock`` détenu (AD-19) : arrête le
    ``llama-server`` vivant que désigne ``campaigns/<c>/llamacpp.pid`` (laissé par un banc tué
    sans ``finally``) et efface le fichier. Rend le message à journaliser, ``None`` sans
    fichier. Un pid repris par un autre programme n'est jamais arrêté. Liste des processus
    illisible ou arrêt en échec : ``BackendUnavailableError``, fichier gardé."""
    path = Path(campaign_dir) / PID_FILE
    try:
        text = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None
    try:
        pid = int(text)
    except ValueError:
        path.unlink(missing_ok=True)
        return f"fichier {PID_FILE} illisible ({text[:20]!r}) effacé, rien d'arrêté"
    name = process_name(pid)
    if name is None or not _is_server(name, binary):
        path.unlink(missing_ok=True)
        found = "aucun processus" if name is None else name
        return f"fichier {PID_FILE} périmé (pid {pid} : {found}) effacé, rien d'arrêté"
    kill_process(pid, binary, sleep)
    path.unlink(missing_ok=True)
    return f"llama-server resté vivant ({name}, pid {pid}) arrêté avant tout lancement"


class _JobProcess:
    """``Popen`` rattaché à un Job Object Windows à arrêt automatique : le serveur meurt avec le
    banc, même tué ou en veille prolongée. Hors Windows, simple enveloppe."""

    def __init__(self, popen: subprocess.Popen[bytes], log: Any, job: int | None = None) -> None:
        self._popen = popen
        self._log = log
        self.pid = popen.pid
        self._job = job

    def poll(self) -> int | None:
        return self._popen.poll()

    def terminate(self) -> None:
        self._popen.terminate()

    def kill(self) -> None:
        self._popen.kill()

    def wait(self, timeout: float | None = None) -> int:
        code = self._popen.wait(timeout)
        self.release()
        return code

    def release(self) -> None:
        """Ferme le Job Object (tue ce qui y resterait) et le journal."""
        if self._job is not None:
            import ctypes

            ctypes.WinDLL("kernel32").CloseHandle(ctypes.c_void_p(self._job))
            self._job = None
        if not self._log.closed:
            self._log.close()


def _assign_kill_on_close_job(popen: subprocess.Popen[bytes]) -> int | None:  # pragma: no cover
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel32.SetInformationJobObject.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]

    class BasicLimits(ctypes.Structure):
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

    class IoCounters(ctypes.Structure):
        _fields_ = [(name, ctypes.c_uint64) for name in ("a", "b", "c", "d", "e", "f")]

    class ExtendedLimits(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", BasicLimits),
            ("IoInfo", IoCounters),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    job = kernel32.CreateJobObjectW(None, None)
    if not job:
        return None
    info = ExtendedLimits()
    info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    ok = kernel32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
    if not ok or not kernel32.AssignProcessToJobObject(job, int(popen._handle)):  # type: ignore[attr-defined]
        kernel32.CloseHandle(job)
        return None
    return int(job)


def popen_process_factory(
    argv: Sequence[str], log_path: Path, env: Mapping[str, str] | None = None
) -> ServerProcess:
    """Fabrique de production : serveur local (``llama-server``, ou ``ollama serve`` de la passe
    processeur de ``decide``) en enfant, journal dans ``log_path`` ; ``env`` : environnement
    complet du processus (``None`` : celui du banc)."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log = open(log_path, "wb")  # noqa: SIM115 (fermé par _JobProcess.release)
    try:
        popen = subprocess.Popen(
            list(argv),
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            env=None if env is None else dict(env),
        )
    except BaseException:
        log.close()
        raise
    job = _assign_kill_on_close_job(popen) if sys.platform == "win32" else None
    if sys.platform == "win32" and job is None:
        # Sans Job Object, le serveur survivrait au banc et garderait la VRAM : on refuse.
        popen.kill()
        popen.wait()
        log.close()
        raise BackendUnavailableError(
            "llama-server arrêté : rattachement au Job Object Windows impossible"
        )
    return _JobProcess(popen, log, job)


def reserve_log_path(campaign_dir: Path) -> Path:
    """Journal ``llamacpp-<n>.log`` au numéro libre, réservé par création exclusive : une reprise
    ne réécrit pas les journaux de l'exécution précédente."""
    while True:
        log_path = campaign_dir / serverlog.log_name(serverlog.next_log_number(campaign_dir))
        try:
            log_path.open("xb").close()
            return log_path
        except FileExistsError:
            continue


def terminate_process(proc: ServerProcess) -> None:
    """Arrête le processus (``terminate`` puis ``kill``) et attend sa fin, ce qui libère le
    journal et le Job Object ; ``subprocess.TimeoutExpired`` s'il ne meurt pas."""
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=STOP_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=STOP_TIMEOUT_S)
    else:
        proc.wait(timeout=STOP_TIMEOUT_S)


def _same_path(left: str, right: str) -> bool:
    return os.path.normcase(os.path.abspath(left)) == os.path.normcase(os.path.abspath(right))


def _error_payload(response: httpx2.Response) -> tuple[str, Mapping[str, Any]]:
    try:
        payload = response.json()
    except ValueError:
        return response.text[:500], {}
    error = payload.get("error") if isinstance(payload, dict) else None
    if isinstance(error, dict):
        return str(error.get("message", error))[:500], error
    return str(error if error is not None else payload)[:500], {}


def _json_loads_arguments(raw: str) -> Any:
    """Arguments d'un appel d'outil : objet si le JSON est un objet, sinon la chaîne brute (appel
    mal formé, laissé à ``conversation.py``)."""
    try:
        value = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        return raw
    return value if isinstance(value, dict) else raw


def render_messages(messages: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Historique en forme Ollama → forme OpenAI : ``arguments`` sérialisés, ``tool_call_id``
    ``call_<tour>_<i>`` (``tour`` = rang du message assistant) appariés dans l'ordre aux messages
    ``tool`` qui suivent, ``thinking`` → ``reasoning_content``."""
    rendered: list[dict[str, Any]] = []
    pending: list[str] = []
    for turn, message in enumerate(messages):
        out = {key: value for key, value in message.items() if key not in ("thinking", "tool_name")}
        if message.get("role") == "assistant":
            if message.get("thinking"):
                out["reasoning_content"] = message["thinking"]
            pending = []
            calls = []
            for index, call in enumerate(message.get("tool_calls") or ()):
                function = call.get("function", {})
                arguments = function.get("arguments", {})
                call_id = f"call_{turn}_{index}"
                pending.append(call_id)
                calls.append(
                    {
                        "id": call_id,
                        "type": "function",
                        "function": {
                            "name": function.get("name", ""),
                            "arguments": (
                                arguments if isinstance(arguments, str) else plain_json(arguments)
                            ),
                        },
                    }
                )
            if calls:
                out["tool_calls"] = calls
        elif message.get("role") == "tool" and pending:
            out["tool_call_id"] = pending.pop(0)
        rendered.append(out)
    return rendered


class LlamaServerBackend:
    """``Backend`` de ``llama-server``.

    ``llamacpp`` : bloc ``generation.llamacpp`` résolu (``binary``, ``fork``, ``build``, ``ngl``,
    ``extra_args``, ``wait_s``, ``sampling``). ``models`` : modèles de la campagne (``tag``,
    ``gguf``, ``gguf_sha256``). ``process_factory``, ``transport``, ``port_factory``, ``sleep`` et
    ``clock`` sont les frontières injectées par les tests.
    """

    name = "llamacpp"
    recover_limit: int | None = 1

    def __init__(
        self,
        *,
        campaign_dir: Path,
        llamacpp: Mapping[str, Any],
        models: Sequence[Mapping[str, Any]],
        process_factory: ProcessFactory = popen_process_factory,
        transport: httpx2.BaseTransport | None = None,
        host: str = "127.0.0.1",
        port_factory: Callable[[], int] | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        vram_used: Callable[[], int | None] | None = None,
        connect_timeout_s: float = 10.0,
        read_timeout_s: float = 900.0,
    ) -> None:
        self.host = check_local_host(host)
        self.campaign_dir = Path(campaign_dir)
        self._cfg = dict(llamacpp)
        self.expected_version = f"{self._cfg['fork']}-{self._cfg['build']}"
        self._ggufs = {m["tag"]: Path(m["gguf"]) for m in models}
        self._sha = {m["tag"]: m.get("gguf_sha256") for m in models}
        # Niveau de raisonnement par modèle (gabarit qui lit reasoning_effort, AD-19) ; absent = enable_thinking.
        self._effort = {
            m["tag"]: m["reasoning_effort"] for m in models if m.get("reasoning_effort")
        }
        self._factory = process_factory
        self._port_factory = port_factory or (lambda: free_port(self.host))
        self._sleep = sleep
        self._clock = clock
        self._vram_used = vram_used
        self._http = httpx2.Client(
            transport=transport,
            trust_env=False,  # aucun proxy de l'environnement : la requête reste locale
            timeout=httpx2.Timeout(
                connect=connect_timeout_s, read=read_timeout_s, write=60.0, pool=60.0
            ),
        )
        self._proc: ServerProcess | None = None
        self._base = ""
        self._key: tuple[str, int] | None = None  # couple (modèle, num_ctx) servi
        self._last_key: tuple[str, int] | None = None  # pour recover()
        self._launches = 0
        # (modèle, num_ctx, journal) de chaque serveur lancé par ce processus : `precheck` y lit
        # les couches sur le GPU.
        self.launch_logs: list[tuple[str, int, Path]] = []
        self._load_ns = 0  # temps de lancement, rendu une fois par le premier appel
        self._vram_baseline = 0

    # -- Cycle de vie ------------------------------------------------------------------------

    def __enter__(self) -> LlamaServerBackend:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def close(self) -> None:
        try:
            self._stop()
        finally:
            self._http.close()

    @property
    def _pid_path(self) -> Path:
        return self.campaign_dir / PID_FILE

    def _alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def _stop(self) -> None:
        proc, self._proc, self._key = self._proc, None, None
        if proc is not None:
            try:
                terminate_process(proc)
            except subprocess.TimeoutExpired as exc:
                # Processus et fichier pid gardés : aucun serveur n'est relancé par-dessus
                # (chaque lancement retente l'arrêt) et le prochain banc l'arrêtera. Erreur
                # fatale, jamais un essai du modèle ni une relance (``recover``).
                self._proc = proc
                raise BackendGoneError(
                    f"llama-server (pid {proc.pid}) ne s'arrête pas en {STOP_TIMEOUT_S:g} s : "
                    f"arrêt du banc, {PID_FILE} gardé pour le prochain lancement"
                ) from exc
        self._pid_path.unlink(missing_ok=True)

    def unload(self, model: str) -> None:
        if self._key is not None and self._key[0] == model:
            self._stop()

    def _launch(self, model: str, num_ctx: int) -> None:
        """Lance le serveur du couple, attend ``/health`` puis contrôle ``/props`` et la version.
        Tout échec arrête le processus."""
        gguf = self._ggufs.get(model)
        if gguf is None:
            raise ValueError(f"{model} : modèle absent de la configuration")
        self._stop()
        port = self._port_factory()
        self._launches += 1
        self.campaign_dir.mkdir(parents=True, exist_ok=True)
        log_path = reserve_log_path(self.campaign_dir)
        argv = [
            str(self._cfg["binary"]),
            "-m",
            str(gguf),
            "--jinja",
            "-c",
            str(num_ctx),
            "-ngl",
            str(self._cfg["ngl"]),
            "--parallel",
            "1",
            "--reasoning-format",
            "deepseek",
            "--cache-ram",
            "0",
            "--port",
            str(port),
            *self._cfg.get("extra_args", ()),
        ]
        self._vram_baseline = (self._vram_used() if self._vram_used else None) or 0
        started = self._clock()
        self._base = f"http://{self.host}:{port}"
        self._last_key = (model, num_ctx)
        try:
            self._proc = self._factory(argv, log_path)
            self.launch_logs.append((model, num_ctx, log_path))
            self._pid_path.write_text(f"{self._proc.pid}\n", encoding="utf-8")
            self._wait_ready(started)
            props = self._get_json("/props")
            served = props.get("model_path")
            served_ctx = (props.get("default_generation_settings") or {}).get("n_ctx")
            if not isinstance(served, str) or not _same_path(served, str(gguf)):
                raise BackendGoneError(
                    f"{model} : /props annonce model_path={served!r}, attendu {str(gguf)!r} "
                    "(un autre serveur occupe le port ?)"
                )
            if served_ctx != num_ctx:
                raise BackendGoneError(
                    f"{model} : /props annonce n_ctx={served_ctx!r}, attendu {num_ctx}"
                )
            found = self._version_from(props)
            if found != self.expected_version:
                raise BackendVersionChangedError(
                    f"llama-server en version {found!r}, attendu {self.expected_version!r}"
                )
        except BaseException:
            self._stop()
            raise
        self._key = (model, num_ctx)
        self._load_ns = int((self._clock() - started) * 1e9)

    def _wait_ready(self, started: float) -> None:
        wait_s = float(self._cfg.get("wait_s", 600))
        while True:
            if self._proc is None or self._proc.poll() is not None:
                code = None if self._proc is None else self._proc.poll()
                raise BackendUnavailableError(f"llama-server arrêté au lancement (code {code})")
            try:
                response = self._http.get(f"{self._base}/health")
                if response.status_code == 200:
                    return
                # 503 « Loading model » : chargement en cours, pas une panne.
            except httpx2.TransportError:
                pass  # connexion refusée : le serveur n'écoute pas encore
            if self._clock() - started >= wait_s:
                raise BackendUnavailableError(f"llama-server pas prêt après {wait_s:g} s")
            self._sleep(HEALTH_POLL_S)

    def _version_from(self, props: Mapping[str, Any]) -> str:
        """``<fork>-<build>`` si le premier segment de ``build_info`` (ex. ``b13097`` dans
        ``b13097-99cb21352``) est le build attendu, sinon ``<fork>-<build_info>`` (écart
        visible)."""
        info = props.get("build_info")
        info = info if isinstance(info, str) else ""
        if info.split("-", 1)[0] == self._cfg["build"]:
            return self.expected_version
        return f"{self._cfg['fork']}-{info}"

    # -- Lectures ----------------------------------------------------------------------------

    def _get_json(self, path: str) -> dict[str, Any]:
        try:
            response = self._http.get(f"{self._base}{path}")
        except httpx2.TransportError as exc:
            raise BackendUnavailableError(f"{path} : serveur injoignable ({exc})") from exc
        # Une lecture (GET) ne dépend ni du modèle ni de l'entrée : toute anomalie est une erreur
        # du banc, jamais un échec du modèle.
        if response.status_code >= 400:
            raise BackendUnavailableError(f"{path} : HTTP {response.status_code}")
        try:
            payload = response.json()
        except ValueError as exc:
            raise BackendUnavailableError(f"{path} : réponse illisible ({exc})") from exc
        if not isinstance(payload, dict):
            raise BackendUnavailableError(f"{path} : objet attendu")
        return payload

    def version(self) -> str:
        if not self._alive():
            raise BackendUnavailableError("aucun llama-server vivant")
        return self._version_from(self._get_json("/props"))

    def loaded_models(self) -> list[dict[str, Any]]:
        if self._key is None or not self._alive():
            return []
        model = self._key[0]
        used = self._vram_used() if self._vram_used else None
        size = self._ggufs[model].stat().st_size if self._ggufs[model].exists() else 0
        return [
            {
                "name": model,
                "size": size,
                "size_vram": max(0, used - self._vram_baseline) if used is not None else 0,
            }
        ]

    def recover(self) -> str:
        """Un redémarrage du serveur du dernier couple ; ``BackendGoneError`` s'il échoue,
        ``BackendVersionChangedError`` si le serveur relancé annonce une autre version."""
        if self._last_key is None:
            raise BackendGoneError("aucun serveur à relancer")
        try:
            self._launch(*self._last_key)
        except (BackendUnavailableError, BackendRequestError) as exc:
            raise BackendGoneError(f"relancement de llama-server en échec : {exc}") from exc
        return self.version()

    # -- Préflight ---------------------------------------------------------------------------

    def resolve_models(self, models: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
        """``models_resolved`` : chaque modèle est lancé brièvement au plus petit palier pour
        lire ses capacités et son contexte d'entraînement (``/v1/models``, ``/props``), après
        contrôle de ``gguf_sha256`` ; mêmes refus que sous Ollama (``common/preflight.py``)."""
        resolved = []
        for model in models:
            tag, gguf = model["tag"], Path(model["gguf"])
            if not gguf.is_file():
                raise LaunchError(f"{tag} : GGUF introuvable ({gguf})")
            digest = file_sha256(gguf)
            if digest != model["gguf_sha256"]:
                raise LaunchError(
                    f"{tag} : gguf_sha256 {model['gguf_sha256']} ne correspond pas au fichier "
                    f"({digest})"
                )
            self._ggufs[tag] = gguf
            if model.get("reasoning_effort"):
                self._effort[tag] = model["reasoning_effort"]
            self._launch(tag, PREFLIGHT_NUM_CTX)
            try:
                props = self._get_json("/props")
                listing = self._get_json("/v1/models")
            finally:
                self._stop()
            show = {
                "capabilities": sorted(
                    _capabilities(props, listing, bool(model.get("reasoning_effort")))
                ),
                "model_info": {
                    "general.architecture": "llamacpp",
                    "llamacpp.context_length": _n_ctx_train(listing),
                },
            }
            tags = [{"name": tag, "digest": f"sha256:{digest}"}]
            resolved.append(resolve_model(model, show, tags))
        return resolved

    # -- Chat --------------------------------------------------------------------------------

    def build_chat_body(
        self,
        model: str,
        messages: Sequence[Mapping[str, Any]],
        *,
        seed: int,
        num_predict: int,
        capabilities: Collection[str],
        format: Mapping[str, Any] | str | None = None,  # noqa: A002 (nom du protocole)
        think: bool | str | None = None,
        tools: Sequence[Mapping[str, Any]] | None = None,
    ) -> dict[str, Any]:
        for name, value, minimum in (("seed", seed, 0), ("num_predict", num_predict, 1)):
            if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
                raise ValueError(f"{name} : entier ≥ {minimum} attendu, reçu {value!r}")
        capabilities = set(capabilities)
        if "decision" in capabilities:
            raise ValueError(f"{model} déclare la capacité « decision » : exclu du chat (AD-9)")
        if think is not None and not isinstance(think, bool):
            raise ValueError(f"think : booléen ou None attendu sous llama.cpp, reçu {think!r}")
        if format is not None and format != "json" and not isinstance(format, Mapping):
            raise ValueError("format : schéma JSON, « json » ou None attendu")
        body: dict[str, Any] = {
            "model": model,
            "messages": render_messages(messages),
            "stream": True,
            "seed": seed,
            "temperature": 0,
            "max_tokens": num_predict,
            "cache_prompt": False,
        }
        sampling = self._cfg.get("sampling") or {}
        for key in SAMPLING_KEYS:
            if key in sampling:
                body[key] = sampling[key]
        if isinstance(format, Mapping):
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"schema": dict(format)},
            }
        elif format == "json":
            body["response_format"] = {"type": "json_object"}
        if think is not None:
            effort = self._effort.get(model)
            if effort is not None and think:
                body["chat_template_kwargs"] = {"reasoning_effort": effort}
            else:
                body["chat_template_kwargs"] = {"enable_thinking": think}
        if tools is not None:
            if "tools" not in capabilities:
                raise ValueError(f"tools fourni alors que {model} ne déclare pas « tools »")
            if not tools:
                raise ValueError("tools : liste non vide ou None attendue")
            body["tools"] = [dict(tool) for tool in tools]
        return body

    def chat(
        self,
        model: str,
        messages: Sequence[Mapping[str, Any]],
        *,
        seed: int,
        num_ctx: int,
        num_predict: int,
        capabilities: Collection[str],
        format: Mapping[str, Any] | str | None = None,  # noqa: A002 (nom du protocole)
        think: bool | str | None = None,
        tools: Sequence[Mapping[str, Any]] | None = None,
    ) -> ChatResult:
        if not isinstance(num_ctx, int) or isinstance(num_ctx, bool) or num_ctx < 1:
            raise ValueError(f"num_ctx : entier ≥ 1 attendu, reçu {num_ctx!r}")
        body = self.build_chat_body(
            model,
            messages,
            seed=seed,
            num_predict=num_predict,
            capabilities=capabilities,
            format=format,
            think=think,
            tools=tools,
        )
        key = (model, num_ctx)
        if self._key != key:
            self._launch(*key)  # change de couple : arrête le précédent
        elif not self._alive():
            self._last_key = key
            self._stop()
            raise BackendUnavailableError("llama-server arrêté entre deux appels")
        load_ns, self._load_ns = self._load_ns, 0
        start = time.perf_counter()
        result = self._stream_chat(body)
        result.durations_ns["load"] = load_ns
        result.wall_s = time.perf_counter() - start
        return result

    def _stream_chat(self, body: Mapping[str, Any]) -> ChatResult:
        endpoint = "/v1/chat/completions"
        result = ChatResult()
        content: list[str] = []
        thinking: list[str] = []
        calls: dict[int, dict[str, Any]] = {}
        timings: Mapping[str, Any] | None = None
        done = False
        try:
            with self._http.stream("POST", f"{self._base}{endpoint}", json=body) as response:
                if response.status_code >= 400:
                    response.read()
                    self._raise_for_status(response, endpoint)
                for line in response.iter_lines():
                    line = line.strip()
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        done = True
                        break
                    chunk = self._parse_chunk(data, endpoint)
                    choice, delta = _choice_and_delta(chunk, endpoint)
                    if delta.get("content"):
                        content.append(delta["content"])
                        result.chunks["content"] += 1
                    if delta.get("reasoning_content"):
                        thinking.append(delta["reasoning_content"])
                        result.chunks["thinking"] += 1
                    if delta.get("tool_calls"):
                        result.chunks["tool_calls"] += 1  # fragments du flux, pas appels
                        for fragment in _tool_fragments(delta["tool_calls"], endpoint):
                            index, name, arguments = fragment
                            slot = calls.setdefault(index, {"name": "", "arguments": []})
                            slot["name"] += name
                            slot["arguments"].append(arguments)
                    reason = choice.get("finish_reason")
                    if reason is not None:
                        if not isinstance(reason, str) or reason not in FINISH_REASONS:
                            raise BackendUnavailableError(
                                f"{endpoint} : finish_reason inattendu ({reason!r})"
                            )
                        result.done_reason = FINISH_REASONS[reason]
                    if isinstance(chunk.get("timings"), dict):
                        timings = chunk["timings"]
        except httpx2.TransportError as exc:
            raise BackendUnavailableError(
                f"{endpoint} : serveur injoignable ou coupé ({exc})"
            ) from exc
        if not done:
            raise BackendUnavailableError(f"{endpoint} : flux interrompu avant [DONE]")
        if timings is None:
            raise BackendUnavailableError(f"{endpoint} : aucun « timings » dans le flux")
        if result.done_reason is None:
            raise BackendUnavailableError(f"{endpoint} : aucun « finish_reason » dans le flux")
        result.content = "".join(content)
        result.thinking = "".join(thinking)
        result.tool_calls = [
            {
                "function": {
                    "name": slot["name"],
                    "arguments": _json_loads_arguments("".join(slot["arguments"])),
                }
            }
            for _, slot in sorted(calls.items())
        ]
        _read_timings(timings, result)
        return result

    @staticmethod
    def _parse_chunk(data: str, endpoint: str) -> dict[str, Any]:
        try:
            chunk = json.loads(data)
        except json.JSONDecodeError as exc:
            raise BackendUnavailableError(
                f"{endpoint} : fragment de flux illisible ({exc})"
            ) from exc
        if not isinstance(chunk, dict):
            raise BackendUnavailableError(f"{endpoint} : fragment de flux qui n'est pas un objet")
        if "error" in chunk:
            # Le statut HTTP (200) est déjà parti : erreur du serveur, pas un refus de l'entrée.
            raise BackendUnavailableError(f"{endpoint} : erreur dans le flux ({chunk['error']})")
        return chunk

    @staticmethod
    def _raise_for_status(response: httpx2.Response, endpoint: str) -> None:
        status = response.status_code
        message, error = _error_payload(response)
        if status >= 500:
            raise BackendUnavailableError(f"{endpoint} : HTTP {status} ({message})")
        if status == 400 and "exceeds the available context size" in message:
            tokens = error.get("n_prompt_tokens")
            context = error.get("n_ctx")
            if not isinstance(tokens, int) or not isinstance(context, int):
                found = _CONTEXT_TOKENS.search(message)
                tokens, context = (int(found[1]), int(found[2])) if found else (0, 0)
            raise BackendContextExceededError(
                f"{endpoint} : {message}", status, int(tokens), int(context)
            )
        raise BackendRequestError(f"{endpoint} : HTTP {status} ({message})", status)


class SystemOneClient:
    """Client de la piste décision d'un ``llama-server`` déjà lancé (AD-20 : serveur lancé par
    ``llamacpp/judge_server.py``) : ``POST /v1/systemone`` et, pour les probabilités d'options
    (story 3b), ``POST /apply-template`` puis ``POST /completion``. URL ``127.0.0.1``/``localhost``
    seulement, sans proxy. ``transport`` : frontière injectée par les tests."""

    def __init__(
        self,
        base_url: str,
        *,
        transport: httpx2.BaseTransport | None = None,
        connect_timeout_s: float = 10.0,
        read_timeout_s: float = 900.0,
    ) -> None:
        parts = urlsplit(base_url)
        if parts.scheme != "http" or parts.path not in ("", "/"):
            raise ValueError(f"URL de llama-server refusée : {base_url!r}")
        check_local_host(parts.hostname or "")
        self.base_url = f"{parts.scheme}://{parts.netloc}"
        self._http = httpx2.Client(
            base_url=self.base_url,
            transport=transport,
            trust_env=False,  # aucun proxy de l'environnement : la requête reste locale
            timeout=httpx2.Timeout(
                connect=connect_timeout_s, read=read_timeout_s, write=60.0, pool=60.0
            ),
        )

    def close(self) -> None:
        self._http.close()

    def systemone(self, body: Mapping[str, Any]) -> dict[str, Any]:
        """Réponse brute de ``/v1/systemone``. Statut 501 (GGUF sans ``{arch}.decision.type``) :
        ``BackendRequestError`` de statut 501, jamais une panne ; 5xx et connexion refusée :
        ``BackendUnavailableError`` ; autre 4xx : ``BackendRequestError`` (refus de contexte :
        ``BackendContextExceededError``)."""
        endpoint = SYSTEMONE_PATH
        try:
            response = self._http.post(endpoint, json=body)
        except httpx2.TransportError as exc:
            raise BackendUnavailableError(f"{endpoint} : serveur injoignable ({exc})") from exc
        if response.status_code == 501:
            message, _ = _error_payload(response)
            raise BackendRequestError(f"{endpoint} : HTTP 501 ({message})", 501)
        if response.status_code >= 400:
            LlamaServerBackend._raise_for_status(response, endpoint)
        try:
            payload = response.json()
        except ValueError as exc:
            raise BackendRequestError(f"{endpoint} : réponse illisible ({exc})") from exc
        if not isinstance(payload, dict):
            raise BackendRequestError(f"{endpoint} : objet JSON attendu")
        return payload

    def _post_json(self, endpoint: str, body: Mapping[str, Any]) -> dict[str, Any]:
        try:
            response = self._http.post(endpoint, json=body)
        except httpx2.TransportError as exc:
            raise BackendUnavailableError(f"{endpoint} : serveur injoignable ({exc})") from exc
        if response.status_code >= 400:
            LlamaServerBackend._raise_for_status(response, endpoint)
        try:
            payload = response.json()
        except ValueError as exc:
            raise BackendRequestError(f"{endpoint} : réponse illisible ({exc})") from exc
        if not isinstance(payload, dict):
            raise BackendRequestError(f"{endpoint} : objet JSON attendu")
        return payload

    def option_logprobs(
        self,
        model: str,
        messages: Sequence[Mapping[str, Any]],
        top_logprobs: int = OPTION_TOP_LOGPROBS,
    ) -> list[tuple[str, float]]:
        """``top_logprobs`` du **premier** jeton produit, ``[(jeton, logprob), …]``, par
        ``/apply-template`` (gabarit du modèle, réflexion désactivée) puis ``/completion``
        (``n_predict: 1``, ``n_probs``, ``temperature: 0``, cache de préfixe permis). ``model``
        n'est pas envoyé : un ``llama-server`` ne sert qu'un modèle. Forme relevée dans le README
        du serveur (fork b13097) : ``completion_probabilities[0].top_logprobs[{token, logprob}]``.
        Réponse sans elle : ``BackendCapabilityError``."""
        if not isinstance(top_logprobs, int) or isinstance(top_logprobs, bool):
            raise ValueError(f"top_logprobs : entier attendu, reçu {top_logprobs!r}")
        if not 1 <= top_logprobs <= OPTION_TOP_LOGPROBS:
            raise ValueError(f"top_logprobs : de 1 à {OPTION_TOP_LOGPROBS} attendu")
        templated = self._post_json(
            APPLY_TEMPLATE_PATH,
            {
                "messages": [dict(message) for message in messages],
                "chat_template_kwargs": {"enable_thinking": False},
            },
        )
        prompt = templated.get("prompt")
        if not isinstance(prompt, str) or not prompt:
            raise BackendRequestError(f"{APPLY_TEMPLATE_PATH} : champ « prompt » absent")
        payload = self._post_json(
            COMPLETION_PATH,
            {
                "prompt": prompt,
                "stream": False,
                "n_predict": 1,
                "n_probs": top_logprobs,
                "temperature": 0,
                "cache_prompt": True,
            },
        )
        probabilities = payload.get("completion_probabilities")
        first = probabilities[0] if isinstance(probabilities, list) and probabilities else None
        if not isinstance(first, dict):
            raise BackendCapabilityError(
                f"{COMPLETION_PATH} : aucun champ completion_probabilities dans la réponse "
                "(logprobs non rendus)"
            )
        return read_top_logprobs(first.get("top_logprobs"), COMPLETION_PATH)


def _choice_and_delta(chunk: Mapping[str, Any], endpoint: str) -> tuple[dict, dict]:
    """Premier choix et son ``delta`` ; forme inattendue = erreur du banc."""
    choices = chunk.get("choices")
    if choices is None or choices == []:
        return {}, {}  # fragment sans choix (ex. ``timings`` seul)
    if not isinstance(choices, list) or not isinstance(choices[0], dict):
        raise BackendUnavailableError(f"{endpoint} : « choices » de forme inattendue")
    delta = choices[0].get("delta") or {}
    if not isinstance(delta, dict):
        raise BackendUnavailableError(f"{endpoint} : « delta » de forme inattendue")
    for field in ("content", "reasoning_content"):
        if delta.get(field) is not None and not isinstance(delta[field], str):
            raise BackendUnavailableError(f"{endpoint} : « {field} » de forme inattendue")
    return choices[0], delta


def _tool_fragments(fragments: Any, endpoint: str) -> list[tuple[int, str, str]]:
    """Fragments ``tool_calls`` d'un delta : ``(index, name, arguments)`` validés."""
    bad = BackendUnavailableError(f"{endpoint} : « tool_calls » de forme inattendue")
    if not isinstance(fragments, list):
        raise bad
    parsed = []
    for fragment in fragments:
        if not isinstance(fragment, dict):
            raise bad
        index = fragment.get("index", 0)
        function = fragment.get("function") or {}
        name = function.get("name") if isinstance(function, dict) else None
        arguments = function.get("arguments") if isinstance(function, dict) else None
        if (
            not isinstance(index, int)
            or isinstance(index, bool)
            or not isinstance(function, dict)
            or not isinstance(name or "", str)
            or not isinstance(arguments or "", str)
        ):
            raise bad
        parsed.append((index, name or "", arguments or ""))
    return parsed


def _int(obj: Mapping[str, Any], name: str) -> int:
    value = obj.get(name)
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _ns(milliseconds: Any) -> int:
    ok = isinstance(milliseconds, (int, float)) and not isinstance(milliseconds, bool)
    return round(milliseconds * 1_000_000) if ok else 0


def _read_timings(timings: Mapping[str, Any], result: ChatResult) -> None:
    result.prompt_eval_count = _int(timings, "prompt_n")
    result.prompt_eval_cached_count = _int(timings, "cache_n")
    result.eval_count = _int(timings, "predicted_n")
    prompt_ns, eval_ns = _ns(timings.get("prompt_ms")), _ns(timings.get("predicted_ms"))
    result.durations_ns = {
        "total": prompt_ns + eval_ns,
        "load": 0,
        "prompt_eval": prompt_ns,
        "eval": eval_ns,
    }


def _capabilities(
    props: Mapping[str, Any], listing: Mapping[str, Any], has_effort: bool = False
) -> set[str]:
    """Capacités : ``/v1/models`` (``models[0].capabilities``), plus ``tools`` si le gabarit les
    déclare (``/props``) et ``thinking`` si le gabarit lit la clé que le client enverra :
    ``reasoning_effort`` pour un modèle qui porte ce niveau (``has_effort``), ``enable_thinking``
    sinon (un niveau posé sur un gabarit qui ne le lit pas est refusé au préflight)."""
    capabilities = {"completion"}
    models = listing.get("models")
    declared = models[0].get("capabilities") if isinstance(models, list) and models else None
    if isinstance(declared, list):
        capabilities |= {c for c in declared if isinstance(c, str)}
    caps = props.get("chat_template_caps")
    if isinstance(caps, Mapping) and caps.get("supports_tools"):
        capabilities.add("tools")
    template = props.get("chat_template")
    if (
        isinstance(template, str)
        and ("reasoning_effort" if has_effort else "enable_thinking") in template
    ):
        capabilities.add("thinking")
    return capabilities


def _n_ctx_train(listing: Mapping[str, Any]) -> int | None:
    data = listing.get("data")
    meta = data[0].get("meta") if isinstance(data, list) and data else None
    value = meta.get("n_ctx_train") if isinstance(meta, Mapping) else None
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 24), b""):
            digest.update(block)
    return digest.hexdigest()
