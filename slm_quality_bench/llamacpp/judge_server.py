"""``llama-server`` lancé par le banc pour un juge local ``systemone`` (``server: llamacpp``).

Un seul serveur, un seul modèle, le temps du jugement : lancement (processus enfant non détaché,
Job Object sous Windows, pid dans ``llamacpp.pid``, journal ``llamacpp-<n>.log`` de la campagne),
attente de ``/health``, contrôle de ``/props`` (``model_path`` et premier segment de
``build_info``), arrêt à la sortie du bloc ``with`` dans tous les cas. Réutilise les primitives de
``llamacpp/client.py`` ; n'importe que ``common/``. Toute panne est une ``BackendError`` (erreur
du banc, jamais un échec du modèle).
"""

from __future__ import annotations

import logging
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2

from slm_quality_bench.common.backend import (
    BackendGoneError,
    BackendUnavailableError,
    BackendVersionChangedError,
)
from slm_quality_bench.llamacpp.client import (
    HEALTH_POLL_S,
    PID_FILE,
    STOP_TIMEOUT_S,
    ProcessFactory,
    ServerProcess,
    _same_path,
    free_port,
    popen_process_factory,
    reserve_log_path,
    terminate_process,
)

HOST = "127.0.0.1"

logger = logging.getLogger(__name__)


def server_argv(binary: str, gguf: str, *, ctx: int, ngl: int, port: int) -> list[str]:
    """Arguments de ``llama-server`` du juge ; ``ngl: 0`` = processeur seul (``--device none``)."""
    argv = [
        binary,
        "-m",
        gguf,
        "-c",
        str(ctx),
        "-ngl",
        str(ngl),
        "--parallel",
        "1",
        "--host",
        HOST,
        "--port",
        str(port),
    ]
    if ngl == 0:
        argv += ["--device", "none"]
    return argv


class JudgeLlamaServer:
    """Contexte du serveur d'un juge : ``with JudgeLlamaServer(...) as server`` puis
    ``server.base_url`` et ``server.version``. ``process_factory``, ``transport``,
    ``port_factory``, ``sleep`` et ``clock`` sont les frontières injectées par les tests."""

    def __init__(
        self,
        *,
        campaign_dir: Path,
        binary: str,
        gguf: str,
        build: str,
        ngl: int,
        ctx: int,
        wait_s: float = 600.0,
        process_factory: ProcessFactory = popen_process_factory,
        transport: httpx2.BaseTransport | None = None,
        port_factory: Callable[[], int] | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.campaign_dir = Path(campaign_dir)
        self._binary, self._gguf, self._build = binary, gguf, build
        self._ngl, self._ctx, self._wait_s = ngl, ctx, wait_s
        self._factory = process_factory
        self._port_factory = port_factory or (lambda: free_port(HOST))
        self._sleep, self._clock = sleep, clock
        self._http = httpx2.Client(
            transport=transport,
            trust_env=False,  # aucun proxy : la requête reste locale
            timeout=httpx2.Timeout(connect=10.0, read=30.0, write=30.0, pool=30.0),
        )
        self._proc: ServerProcess | None = None
        self.base_url = ""
        self.version = ""
        self.argv: list[str] = []
        self.log_path: Path | None = None

    def __enter__(self) -> JudgeLlamaServer:
        try:
            self.start()
        except BaseException:
            self._close_quietly()
            raise
        return self

    def __exit__(self, exc_type: object, *exc_info: object) -> None:
        if exc_type is None:
            self.close()
        else:
            self._close_quietly()

    def _close_quietly(self) -> None:
        """Arrêt pendant une autre exception : un serveur qui ne meurt pas est journalisé, sans
        masquer l'exception d'origine."""
        try:
            self.close()
        except BackendGoneError as exc:
            logger.error("%s", exc)

    @property
    def _pid_path(self) -> Path:
        return self.campaign_dir / PID_FILE

    def start(self) -> None:
        port = self._port_factory()
        self.campaign_dir.mkdir(parents=True, exist_ok=True)
        self.log_path = reserve_log_path(self.campaign_dir)
        self.argv = server_argv(self._binary, self._gguf, ctx=self._ctx, ngl=self._ngl, port=port)
        self.base_url = f"http://{HOST}:{port}"
        started = self._clock()
        self._proc = self._factory(self.argv, self.log_path)
        self._pid_path.write_text(f"{self._proc.pid}\n", encoding="utf-8")
        self._wait_ready(started)
        props = self._get_props()
        served = props.get("model_path")
        if not isinstance(served, str) or not _same_path(served, self._gguf):
            raise BackendGoneError(
                f"/props annonce model_path={served!r}, attendu {self._gguf!r} "
                "(un autre serveur occupe le port ?)"
            )
        info = props.get("build_info")
        info = info if isinstance(info, str) else ""
        if info.split("-", 1)[0] != self._build:
            raise BackendVersionChangedError(
                f"llama-server en version {info!r}, build {self._build!r} attendu"
            )
        self.version = f"llamacpp-{info}"

    def _wait_ready(self, started: float) -> None:
        while True:
            if self._proc is None or self._proc.poll() is not None:
                code = None if self._proc is None else self._proc.poll()
                raise BackendUnavailableError(f"llama-server arrêté au lancement (code {code})")
            try:
                if self._http.get(f"{self.base_url}/health").status_code == 200:
                    return
                # 503 « Loading model » : chargement en cours, pas une panne.
            except httpx2.TransportError:
                pass  # le serveur n'écoute pas encore
            if self._clock() - started >= self._wait_s:
                raise BackendUnavailableError(f"llama-server pas prêt après {self._wait_s:g} s")
            self._sleep(HEALTH_POLL_S)

    def _get_props(self) -> dict[str, Any]:
        try:
            response = self._http.get(f"{self.base_url}/props")
        except httpx2.TransportError as exc:
            raise BackendUnavailableError(f"/props : serveur injoignable ({exc})") from exc
        if response.status_code >= 400:
            raise BackendUnavailableError(f"/props : HTTP {response.status_code}")
        try:
            payload = response.json()
        except ValueError as exc:
            raise BackendUnavailableError(f"/props : réponse illisible ({exc})") from exc
        if not isinstance(payload, dict):
            raise BackendUnavailableError("/props : objet attendu")
        return payload

    def close(self) -> None:
        """Arrête le serveur (idempotent) ; ``BackendGoneError`` s'il ne meurt pas, pid gardé."""
        proc, self._proc = self._proc, None
        try:
            if proc is not None:
                try:
                    terminate_process(proc)
                except subprocess.TimeoutExpired as exc:
                    self._proc = proc
                    raise BackendGoneError(
                        f"llama-server (pid {proc.pid}) ne s'arrête pas en "
                        f"{STOP_TIMEOUT_S:g} s : {PID_FILE} gardé pour le prochain lancement"
                    ) from exc
                self._pid_path.unlink(missing_ok=True)
        finally:
            self._http.close()
