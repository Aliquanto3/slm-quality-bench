"""Trafic sortant d'un harnais (AD-21, ``docs/spec/contrat-agents.md`` § 8).

Deux sources, fusionnées dans le champ ``egress`` de ``qb.agent_run/1`` (cibles ``hôte:port``,
50 au plus, les premières vues) :

- le proxy piège : ``HTTPS_PROXY`` et ``HTTP_PROXY`` du harnais pointent vers un serveur local
  qui répond 403 et note l'hôte demandé (``TrapProxy``) ;
- le relevé des connexions directes sortantes du processus du harnais et de ses enfants pendant
  le passage (``ConnectionWatcher``), pour ce qui ignore les variables de proxy. La lecture des
  connexions passe par une fonction injectable (``snapshot``) ; la mise en oeuvre par défaut
  utilise ``psutil`` s'il est installé (essai du 2026-12-20), sinon PowerShell sous Windows ; un
  relevé impossible lève ``EgressProbeError`` et est compté (``probe_failures``), jamais pris
  pour « aucune connexion ». Les connexions vers localhost (le relais, Ollama) ne comptent pas.

Aucun contenu n'est lu : seulement l'hôte et le port.
"""

from __future__ import annotations

import ipaddress
import logging
import subprocess
import sys
import threading
from collections.abc import Callable, Iterable, Mapping
from http.server import BaseHTTPRequestHandler
from types import TracebackType
from urllib.parse import urlsplit

from .relay import QuietServer
from .schema import LIST_MAX_ITEMS

logger = logging.getLogger(__name__)

# Une connexion vue : (adresse distante, port distant).
Connection = tuple[str, int]
Snapshot = Callable[[int], Iterable[Connection]]

NO_PROXY = "127.0.0.1,localhost,::1"
_PROXY_VARS = ("HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY", "https_proxy", "http_proxy", "all_proxy")


def is_local(host: str) -> bool:
    """Vrai pour localhost et les adresses de bouclage ou non spécifiées (IPv4 ou IPv6)."""
    host = host.strip("[]").split("%")[0].lower()
    if host == "localhost":
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    if address.version == 6 and address.ipv4_mapped:
        address = address.ipv4_mapped
    return address.is_loopback or address.is_unspecified


def format_target(host: str, port: int) -> str:
    return f"[{host}]:{port}" if ":" in host else f"{host}:{port}"


def parse_target(target: str) -> str | None:
    """Cible ``hôte:port`` d'une demande de proxy : ``CONNECT hôte:port`` ou URL absolue
    (port 80 ou 443 déduit du schéma). ``None`` si illisible ou locale."""
    if "://" in target:
        parts = urlsplit(target)
        host, port = parts.hostname, parts.port or (443 if parts.scheme == "https" else 80)
    else:
        host, _, raw_port = target.rpartition(":")
        if not host or not raw_port.isdigit():
            return None
        host, port = host.strip("[]"), int(raw_port)
    if not host or is_local(host):
        return None
    return format_target(host.lower(), port)


class _Targets:
    """Cibles vues, sans doublon, dans l'ordre de première vue, au plus ``LIST_MAX_ITEMS``."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._items: list[str] = []

    def add(self, target: str) -> None:
        with self._lock:
            if target not in self._items and len(self._items) < LIST_MAX_ITEMS:
                self._items.append(target)

    def items(self) -> list[str]:
        with self._lock:
            return list(self._items)


class TrapProxy:
    """Proxy piège : répond 403 à tout et note la cible demandée. ``port`` 0 = port libre."""

    def __init__(self, port: int = 0) -> None:
        self._targets = _Targets()
        trap = self

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                pass

            def _deny(self) -> None:
                target = parse_target(self.path)
                if target is not None:
                    trap._targets.add(target)
                self.send_response(403)
                self.send_header("Content-Length", "0")
                self.send_header("Connection", "close")
                self.end_headers()

            do_CONNECT = do_GET = do_POST = do_PUT = do_HEAD = do_DELETE = _deny  # noqa: N815

        self._server = QuietServer(("127.0.0.1", port), _Handler)
        self._server.daemon_threads = True
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._started = False

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    def start(self) -> TrapProxy:
        if not self._started:
            self._started = True
            self._thread.start()
        return self

    def stop(self) -> None:
        if self._started:
            self._server.shutdown()
            self._started = False
        self._server.server_close()

    def targets(self) -> list[str]:
        """Cibles refusées depuis le démarrage, dans l'ordre de première vue."""
        return self._targets.items()

    def env(self) -> dict[str, str]:
        """Variables d'environnement à donner au harnais (proxy partout, localhost exempté)."""
        values = dict.fromkeys(_PROXY_VARS, self.url)
        values.update({"NO_PROXY": NO_PROXY, "no_proxy": NO_PROXY, "NODE_USE_ENV_PROXY": "1"})
        return values

    def __enter__(self) -> TrapProxy:
        return self.start()

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.stop()


# --- Relevé des connexions directes ------------------------------------------------------------


class EgressProbeError(RuntimeError):
    """Relevé des connexions impossible : distinct de « aucune connexion » (liste vide)."""


_POWERSHELL_OK = "qb-ok"  # dernière ligne d'un relevé complet
_POWERSHELL_SCRIPT = (
    "$ErrorActionPreference='Stop';try{"
    "$p=@{};Get-CimInstance Win32_Process|ForEach-Object{$p[[int]$_.ProcessId]=[int]$_.ParentProcessId};"
    "$ids=New-Object System.Collections.Generic.HashSet[int];[void]$ids.Add({root});"
    "do{$n=$ids.Count;foreach($k in @($p.Keys)){if($ids.Contains($p[$k])){[void]$ids.Add($k)}}}"
    "while($ids.Count -ne $n);"
    "Get-NetTCPConnection|Where-Object{$ids.Contains([int]$_.OwningProcess)-and $_.RemoteAddress}|"
    "ForEach-Object{$_.RemoteAddress+' '+$_.RemotePort};"
    f"'{_POWERSHELL_OK}'}}catch{{exit 3}}"
)
_POWERSHELL_TIMEOUT_S = 20.0
# Intervalle de sondage : psutil est léger ; PowerShell lance un processus (~0,8 s) par relevé,
# sur la machine même qui sert le modèle : on sonde moins souvent.
PSUTIL_INTERVAL_S = 0.2
POWERSHELL_INTERVAL_S = 2.0
_STOP_JOIN_S = 5.0


def parse_powershell(output: str) -> list[Connection]:
    """Lignes ``adresse port`` de ``_POWERSHELL_SCRIPT`` ; le reste est ignoré."""
    found: list[Connection] = []
    for line in output.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].isdigit():
            found.append((parts[0], int(parts[1])))
    return found


def has_psutil() -> bool:
    try:
        import psutil  # noqa: F401
    except ImportError:
        return False
    return True


def _snapshot_psutil(root_pid: int) -> list[Connection]:
    import psutil

    try:
        root = psutil.Process(root_pid)
        pids = {root.pid, *(child.pid for child in root.children(recursive=True))}
    except psutil.NoSuchProcess:
        return []  # processus déjà terminé : plus aucune connexion à lui
    except psutil.Error as exc:  # arbre illisible (droits) : repli PowerShell possible
        raise EgressProbeError(f"psutil : {exc!r}") from exc
    try:
        connections = psutil.net_connections("inet")
    except psutil.Error as exc:  # droits insuffisants, par exemple
        raise EgressProbeError(f"psutil : {exc!r}") from exc
    return [
        (conn.raddr.ip, conn.raddr.port) for conn in connections if conn.pid in pids and conn.raddr
    ]


def _snapshot_powershell(root_pid: int) -> list[Connection]:
    if sys.platform != "win32":
        raise EgressProbeError("ni psutil ni PowerShell : relevé des connexions impossible")
    script = _POWERSHELL_SCRIPT.replace("{root}", str(int(root_pid)))
    try:
        done = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            timeout=_POWERSHELL_TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise EgressProbeError(f"PowerShell : {exc!r}") from exc
    lines = done.stdout.split()
    if done.returncode != 0 or not lines or lines[-1] != _POWERSHELL_OK:
        raise EgressProbeError(f"PowerShell : relevé incomplet (code {done.returncode})")
    return parse_powershell(done.stdout)


def snapshot_connections(root_pid: int) -> list[Connection]:
    """Connexions sortantes (adresse, port) du processus ``root_pid`` et de ses enfants.
    ``psutil`` s'il est présent, sinon PowerShell sous Windows ; si ``psutil`` échoue, PowerShell
    est tenté. ``EgressProbeError`` si le relevé est impossible (jamais une liste vide)."""
    if has_psutil():
        try:
            return _snapshot_psutil(root_pid)
        except EgressProbeError:
            if sys.platform != "win32":
                raise
    return _snapshot_powershell(root_pid)


class ConnectionWatcher:
    """Relève, dans un fil, les connexions directes sortantes d'un arbre de processus.
    ``snapshot`` est injectable (``Callable[[pid], Iterable[(adresse, port)]]``) ; un relevé qui
    lève est compté dans ``failures`` (le runner marque alors le passage, contrat § 8).
    ``interval_s`` par défaut : 0,2 s avec psutil, 2 s avec PowerShell."""

    def __init__(
        self,
        root_pid: int,
        *,
        snapshot: Snapshot = snapshot_connections,
        interval_s: float | None = None,
        ignore: Iterable[str] = (),
    ) -> None:
        if interval_s is None:
            slow = snapshot is snapshot_connections and not has_psutil()
            interval_s = POWERSHELL_INTERVAL_S if slow else PSUTIL_INTERVAL_S
        self._pid = root_pid
        self._snapshot = snapshot
        self._interval = interval_s
        self._ignore = set(ignore)  # cibles ``hôte:port`` à ne pas compter
        self._targets = _Targets()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._failures = 0
        self._failures_lock = threading.Lock()

    @property
    def interval_s(self) -> float:
        return self._interval

    @property
    def failures(self) -> int:
        """Relevés en échec depuis le démarrage (0 : chaque relevé a abouti)."""
        with self._failures_lock:
            return self._failures

    def poll(self) -> None:
        """Un relevé : à appeler aussi une dernière fois à l'arrêt."""
        try:
            connections = list(self._snapshot(self._pid))
        except Exception as exc:  # noqa: BLE001 - compté, signalé au runner par ``failures``
            logger.warning("relevé des connexions impossible : %r", exc)
            with self._failures_lock:
                self._failures += 1
            return
        for host, port in connections:
            if is_local(host):
                continue
            target = format_target(host.lower(), port)
            if target not in self._ignore:
                self._targets.add(target)

    def _loop(self) -> None:
        while not self._stop.is_set():
            self.poll()
            self._stop.wait(self._interval)

    def start(self) -> ConnectionWatcher:
        self._thread.start()
        return self

    def stop(self) -> list[str]:
        """Arrête le fil (attente courte : un relevé PowerShell en cours n'est pas attendu
        jusqu'au bout), fait un dernier relevé et rend les cibles vues."""
        self._stop.set()
        self._thread.join(timeout=_STOP_JOIN_S)
        self.poll()
        return self._targets.items()


class EgressGuard:
    """Proxy piège et relevé des connexions pour un passage ; la liste rendue va dans
    ``qb.agent_run/1`` (``egress``). Ordre d'emploi côté runner : ``start()``, ``env()`` pour le
    harnais, ``watch(pid)`` une fois lancé, ``stop()`` à sa fin."""

    def __init__(
        self, *, snapshot: Snapshot = snapshot_connections, ignore: Iterable[str] = ()
    ) -> None:
        self._trap = TrapProxy()
        self._snapshot = snapshot
        self._ignore = tuple(ignore)
        self._watcher: ConnectionWatcher | None = None

    @property
    def probe_failures(self) -> int:
        """Relevés directs en échec : non nul, le passage est marqué par le runner (§ 8)."""
        return self._watcher.failures if self._watcher is not None else 0

    def start(self) -> EgressGuard:
        self._trap.start()
        return self

    def env(self, base: Mapping[str, str] | None = None) -> dict[str, str]:
        """``base`` (environnement du harnais) complétée des variables du proxy piège."""
        return {**(base or {}), **self._trap.env()}

    def watch(self, pid: int) -> None:
        self._watcher = ConnectionWatcher(pid, snapshot=self._snapshot, ignore=self._ignore).start()

    def stop(self) -> list[str]:
        """Arrête tout et rend les hôtes vus : proxy d'abord, puis connexions directes."""
        direct = self._watcher.stop() if self._watcher is not None else []
        self._trap.stop()
        merged: list[str] = []
        for target in [*self._trap.targets(), *direct]:
            if target not in merged and len(merged) < LIST_MAX_ITEMS:
                merged.append(target)
        return merged

    def __enter__(self) -> EgressGuard:
        return self.start()

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if self._watcher is not None and self._watcher._thread.is_alive():
            self._watcher.stop()
        self._trap.stop()


__all__ = [
    "ConnectionWatcher",
    "EgressGuard",
    "EgressProbeError",
    "TrapProxy",
    "format_target",
    "is_local",
    "parse_powershell",
    "parse_target",
    "snapshot_connections",
]
