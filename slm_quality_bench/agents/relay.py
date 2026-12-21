"""Relais local entre un harnais et Ollama (AD-21, ``docs/spec/contrat-agents.md`` § 4 et § 8).

Porté de l'essai de faisabilité du 2026-12-20. Le harnais parle à ``127.0.0.1:<port libre>``
(API OpenAI, API Ollama, et les API Anthropic et Responses que l'essai couvrait) ; le relais
renvoie tout à l'amont en flux et, pour chaque requête de génération :

- réécrit ``model`` vers le modèle de la campagne, impose ``options.num_ctx`` (16 384), coupe la
  réflexion, et demande l'usage des flux OpenAI (``stream_options.include_usage``) ;
- compte les tokens annoncés par l'amont ;
- écrit une ligne ``qb.agent_request/1`` : métadonnées seulement, jamais de consigne, de message
  ni de réponse (le schéma ignore les champs inconnus : le relais n'écrit que ceux du contrat).

Le runner (11.7) l'ouvre une fois par campagne, fixe le passage courant (``run(clé)``) et lit le
bilan en sortie pour remplir ``qb.agent_run/1``. Une requête hors passage est relayée, ni
comptée ni écrite. L'écrivain ``requests.jsonl`` (``open_for_append``) et son verrou restent au
runner.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import TracebackType
from typing import Any, Protocol
from urllib.parse import urlsplit

import httpx2

from ..common.canonical import plain_json, utc_now
from .schema import NUM_CTX, REQUEST_SCHEMA_ID, request_key, validate_request

logger = logging.getLogger(__name__)

GENERATION_PATHS = (
    "/api/chat",
    "/api/generate",
    "/v1/chat/completions",
    "/v1/completions",
    "/v1/messages",
    "/v1/responses",
)
_HOP_BY_HOP = ("host", "content-length", "connection", "accept-encoding", "transfer-encoding")
_BODY_KEEP_BYTES = 1_000_000  # réponse non découpée en lignes (JSON indenté) : borne de lecture
_UPSTREAM_TIMEOUT_S = 1800.0


class RequestSink(Protocol):
    """Ce que le relais exige de l'écrivain ``requests.jsonl`` (``JsonlAppender``)."""

    def append(self, record: dict[str, Any]) -> None: ...


@dataclass(frozen=True)
class RunTally:
    """Bilan d'un passage vu au relais, pour ``qb.agent_run/1``.

    ``tokens_in`` et ``tokens_out`` valent ``None`` quand aucune requête n'a rendu de compte
    (contrat § 4 : « ``null`` si le relais n'a rien pu compter »). ``max_request_tokens`` est
    le plus grand ``tokens_in`` d'une requête (palier 8 192 déduit en 11.8).
    """

    requests: int
    tokens_in: int | None
    tokens_out: int | None
    max_request_tokens: int | None


class _Tally:
    def __init__(self, run_key: str) -> None:
        self.run_key = run_key
        self.rank = 0
        self.requests = 0
        self.tokens_in: int | None = None
        self.tokens_out: int | None = None
        self.max_in: int | None = None

    def add(self, tokens_in: int | None, tokens_out: int | None) -> None:
        self.requests += 1
        if tokens_in is not None:
            self.tokens_in = (self.tokens_in or 0) + tokens_in
            self.max_in = tokens_in if self.max_in is None else max(self.max_in, tokens_in)
        if tokens_out is not None:
            self.tokens_out = (self.tokens_out or 0) + tokens_out

    def freeze(self) -> RunTally:
        return RunTally(self.requests, self.tokens_in, self.tokens_out, self.max_in)


def _count(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _usage_from(chunk: dict[str, Any], acc: dict[str, int | None]) -> None:
    """Compte de tokens d'un fragment : Ollama natif, OpenAI, Anthropic, Responses."""
    if "prompt_eval_count" in chunk:
        acc["in"] = _count(chunk.get("prompt_eval_count"))
        acc["out"] = _count(chunk.get("eval_count"))
    usage = chunk.get("usage")
    if isinstance(usage, dict):
        acc["in"] = _first_count(usage, ("prompt_tokens", "input_tokens"), acc.get("in"))
        acc["out"] = _first_count(usage, ("completion_tokens", "output_tokens"), acc.get("out"))
    for holder in (chunk.get("message"), chunk.get("response")):  # Anthropic, Responses
        inner = holder.get("usage") if isinstance(holder, dict) else None
        if isinstance(inner, dict):
            acc["in"] = _first_count(inner, ("input_tokens",), acc.get("in"))
            acc["out"] = _first_count(inner, ("output_tokens",), acc.get("out"))


def _first_count(usage: dict[str, Any], names: tuple[str, ...], default: int | None) -> int | None:
    for name in names:
        if name in usage:
            return _count(usage[name])
    return default


def _scan(buffer: bytes, acc: dict[str, int | None]) -> None:
    for line in buffer.splitlines():
        line = line.strip()
        if line.startswith(b"data:"):
            line = line[5:].strip()
        if not line.startswith(b"{"):
            continue
        try:
            chunk = json.loads(line)
        except ValueError:
            continue
        if isinstance(chunk, dict):
            _usage_from(chunk, acc)


def _rewrite(
    body: dict[str, Any], path: str, model: str, num_ctx: int, no_think: bool
) -> list[str]:
    """Réécrit ``body`` en place et rend la liste des réécritures faites."""
    rewrites: list[str] = []
    if body.get("model") != model:
        body["model"] = model
        rewrites.append("model")
    options = body.get("options")
    if not isinstance(options, dict):
        options = body["options"] = {}
    if options.get("num_ctx") != num_ctx:
        options["num_ctx"] = num_ctx
        rewrites.append("num_ctx")
    if path.endswith("/chat/completions") and body.get("stream"):
        stream_options = body.get("stream_options")
        if not isinstance(stream_options, dict):
            stream_options = body["stream_options"] = {}
        if not stream_options.get("include_usage"):
            stream_options["include_usage"] = True
            rewrites.append("include_usage")
    if no_think:
        if path.startswith("/api/"):
            body["think"] = False
        elif path.endswith("/chat/completions"):
            body["reasoning_effort"] = "none"
            body.pop("reasoning", None)
            kwargs = body.get("chat_template_kwargs")
            if not isinstance(kwargs, dict):
                kwargs = body["chat_template_kwargs"] = {}
            kwargs["enable_thinking"] = False  # llama-server
        elif path.endswith("/responses"):
            body["reasoning"] = {"effort": "none"}
        elif path.endswith("/messages"):
            body["thinking"] = {"type": "disabled"}
        rewrites.append("no_think")
    return rewrites


class QuietServer(ThreadingHTTPServer):
    """Serveur dont les connexions coupées par le client ne polluent pas la sortie d'erreur."""

    daemon_threads = True

    def handle_error(self, request: Any, client_address: Any) -> None:
        logger.debug("relais : connexion %s interrompue", client_address, exc_info=True)


class Relay:
    """Relais HTTP local. ``upstream`` : URL d'Ollama (``http://127.0.0.1:11434``) ;
    ``requests`` : écrivain de ``requests.jsonl`` ; ``transport`` : injecté par les tests
    (``httpx2.MockTransport``) ; ``port`` 0 = port libre choisi par le système.

    Usage : ``with Relay(...) as relay:`` puis ``with relay.run(clé) as tally:`` ; le bilan
    est lu par ``relay.tally()`` (en cours) ou rendu à la sortie du contexte (``tally.result``).
    """

    def __init__(
        self,
        *,
        model: str,
        upstream: str,
        requests: RequestSink,
        num_ctx: int = NUM_CTX,
        no_think: bool = True,
        port: int = 0,
        transport: httpx2.BaseTransport | None = None,
    ) -> None:
        self.model = model
        self.num_ctx = num_ctx
        self.no_think = no_think
        self._sink = requests
        self._lock = threading.Lock()
        self._current: _Tally | None = None
        self._http = httpx2.Client(
            base_url=upstream.rstrip("/"),
            transport=transport,
            trust_env=False,  # l'amont est local : jamais de proxy
            timeout=httpx2.Timeout(_UPSTREAM_TIMEOUT_S, connect=10.0),
        )
        handler = type("_RelayHandler", (_Handler,), {"relay": self})
        self._server = QuietServer(("127.0.0.1", port), handler)
        self._server.daemon_threads = True
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._started = False

    # --- Cycle de vie ---------------------------------------------------------------------

    @property
    def port(self) -> int:
        return int(self._server.server_address[1])

    @property
    def url(self) -> str:
        """Racine pour l'API Ollama ; l'API OpenAI ajoute ``/v1``."""
        return f"http://127.0.0.1:{self.port}"

    def start(self) -> Relay:
        if not self._started:
            self._started = True
            self._thread.start()
        return self

    def stop(self) -> None:
        if self._started:
            self._server.shutdown()
            self._started = False
        self._server.server_close()
        self._http.close()

    def __enter__(self) -> Relay:
        return self.start()

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.stop()

    # --- Passage courant ------------------------------------------------------------------

    def begin_run(self, run_key: str) -> None:
        """Fixe le passage courant (clé ``run_key()``) et remet les compteurs à zéro."""
        if not run_key:
            raise ValueError("clé de passage vide")
        with self._lock:
            self._current = _Tally(run_key)

    def tally(self) -> RunTally:
        """Bilan du passage courant (requêtes terminées)."""
        with self._lock:
            if self._current is None:
                raise RuntimeError("aucun passage en cours au relais")
            return self._current.freeze()

    def end_run(self) -> RunTally:
        """Termine le passage et rend son bilan ; une requête encore en vol n'y entre pas."""
        with self._lock:
            if self._current is None:
                raise RuntimeError("aucun passage en cours au relais")
            result, self._current = self._current.freeze(), None
            return result

    @contextmanager
    def run(self, run_key: str) -> Iterator[RunHandle]:
        self.begin_run(run_key)
        handle = RunHandle(self)
        try:
            yield handle
        finally:
            handle.result = self.end_run()

    # --- Appelés par le gestionnaire ------------------------------------------------------

    def _claim(self) -> tuple[_Tally, int] | None:
        with self._lock:
            if self._current is None:
                return None
            self._current.rank += 1
            return self._current, self._current.rank

    def _record(
        self,
        claim: tuple[_Tally, int],
        *,
        tokens_in: int | None,
        tokens_out: int | None,
        duration_s: float,
        http_status: int | None,
        model_asked: str | None,
        endpoint: str,
        rewrites: list[str],
    ) -> None:
        tally, rank = claim
        record = {
            "schema": REQUEST_SCHEMA_ID,
            "key": request_key(tally.run_key, rank),
            "run_key": tally.run_key,
            "rank": rank,
            "at": utc_now(),
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "duration_s": round(duration_s, 3),
            "http_status": http_status,
            "model_asked": model_asked if isinstance(model_asked, str) else None,
            "model_served": self.model,
            "endpoint": endpoint,
            "rewrites": rewrites,
        }
        with self._lock:
            if self._current is not tally:
                return  # passage terminé entre-temps : la ligne n'appartient plus à personne
            try:
                validate_request(record)
                self._sink.append(record)
            except Exception:  # noqa: BLE001 - un échec d'écriture ne doit pas couper le harnais
                logger.exception("relais : ligne de requête non écrite (%s)", record["key"])
                return
            tally.add(tokens_in, tokens_out)


class RunHandle:
    """Poignée rendue par ``Relay.run`` : ``tally()`` en cours, ``result`` après la sortie."""

    def __init__(self, relay: Relay) -> None:
        self._relay = relay
        self.result: RunTally | None = None

    def tally(self) -> RunTally:
        return self._relay.tally()


class _Handler(BaseHTTPRequestHandler):
    relay: Relay
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        pass

    def _forward(self) -> None:
        relay = self.relay
        started = time.monotonic()
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        path = urlsplit(self.path).path
        generation = self.command == "POST" and path in GENERATION_PATHS
        claim = relay._claim() if generation else None
        asked: str | None = None
        rewrites: list[str] = []
        if generation:
            try:
                body = json.loads(raw)
            except ValueError:
                body = None
            if isinstance(body, dict):
                asked = body.get("model")
                rewrites = _rewrite(body, path, relay.model, relay.num_ctx, relay.no_think)
                raw = plain_json(body).encode("utf-8")
        headers = {k: v for k, v in self.headers.items() if k.lower() not in _HOP_BY_HOP}
        usage: dict[str, int | None] = {}
        status: int | None = None
        complete = False
        try:
            with relay._http.stream(
                self.command, self.path, content=raw or None, headers=headers
            ) as response:
                status = response.status_code
                self.send_response(status)
                for key, value in response.headers.items():
                    if key.lower() not in _HOP_BY_HOP:
                        self.send_header(key, value)
                self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()
                if self.command != "HEAD":
                    self._relay_body(response, generation, usage)
                complete = True
        except Exception as exc:  # noqa: BLE001 - amont en panne ou client parti : on note, on vit
            logger.warning("relais : %s %s : %r", self.command, path, exc)
        # La ligne est écrite avant la fin de la réponse : le client (donc le runner) qui lit la
        # fin du flux est sûr de trouver la requête au bilan du passage.
        if claim is not None:
            relay._record(
                claim,
                tokens_in=usage.get("in"),
                tokens_out=usage.get("out"),
                duration_s=time.monotonic() - started,
                http_status=status,
                model_asked=asked,
                endpoint=path,
                rewrites=rewrites,
            )
        try:
            if complete:
                if self.command != "HEAD":
                    self.wfile.write(b"0\r\n\r\n")
                    self.wfile.flush()
            elif status is None:
                self._send_bad_gateway()
            else:
                self.close_connection = True  # flux coupé en cours : pas de terminateur
        except OSError:
            self.close_connection = True

    def _relay_body(
        self, response: httpx2.Response, generation: bool, usage: dict[str, int | None]
    ) -> None:
        tail = b""
        whole = bytearray()
        for chunk in response.iter_bytes():
            if not chunk:
                continue
            if generation:
                if len(whole) < _BODY_KEEP_BYTES:
                    whole += chunk
                data = tail + chunk
                cut = data.rfind(b"\n")
                if cut >= 0:
                    _scan(data[:cut], usage)
                    tail = data[cut + 1 :]
                else:
                    tail = data
            self.wfile.write(b"%x\r\n%s\r\n" % (len(chunk), chunk))
            self.wfile.flush()
        if generation:
            _scan(tail, usage)
            if "in" not in usage and "out" not in usage and whole:
                try:  # réponse unique indentée sur plusieurs lignes
                    document = json.loads(bytes(whole))
                except ValueError:
                    return
                if isinstance(document, dict):
                    _usage_from(document, usage)

    def _send_bad_gateway(self) -> None:
        self.send_response(502)
        self.send_header("Content-Length", "0")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True

    do_GET = do_POST = do_PUT = do_DELETE = do_HEAD = _forward  # noqa: N815
