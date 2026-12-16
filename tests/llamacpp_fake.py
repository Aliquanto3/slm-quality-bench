"""``llama-server`` simulé : transport ``httpx2.MockTransport`` (``/health``, ``/props``,
``/v1/models``, ``/v1/chat/completions`` en SSE scénarisé, ``/v1/systemone`` de la piste décision,
``/apply-template`` et ``/completion`` des probabilités d'options de la story 3b)
et fabrique de processus factices.
Aucun réseau, aucun processus réel, aucun GPU."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import httpx2

from slm_quality_bench.llamacpp.client import LlamaServerBackend

from .systemone_fake import DEFAULT_TOP_LOGPROBS, decision_answers, decision_rejection

BUILD_INFO = "b13097-99cb21352"
LLAMACPP_CFG: dict[str, Any] = {
    "binary": "llama-server-fake",
    "fork": "mainline",
    "build": "b13097",
    "ngl": 99,
    "extra_args": ["--no-warmup"],
    "wait_s": 30,
    "sampling": {
        "top_k": 20,
        "top_p": 0.95,
        "min_p": 0.0,
        "repeat_penalty": 1.0,
        "repeat_last_n": 64,
    },
}
# Journal d'un llama-server b13097 lancé avec -lv 4 : seules les lignes lues par le banc
# (chemin du GGUF, contexte, couches sur le GPU), écrites à la main, aucun contenu de réponse.
SERVER_LOG = """\
build: 13097 (99cb21352) with MSVC 19.44 for x64
srv    load_model: loading model 'C:/models/olala.gguf'
llama_context: n_ctx         = 2048
load_tensors: offloading output layer to GPU
load_tensors: offloaded 37/37 layers to GPU
main: server is listening on http://127.0.0.1:8099
"""
TIMINGS = {
    "cache_n": 3,
    "prompt_n": 14,
    "prompt_ms": 137.5,
    "predicted_n": 8,
    "predicted_ms": 250.25,
}


class FakeProcess:
    """Processus enfant simulé : vivant jusqu'à ``terminate``/``kill`` ou ``die()``."""

    def __init__(self, argv: Sequence[str], pid: int) -> None:
        self.argv = list(argv)
        self.pid = pid
        self.returncode: int | None = None
        self.terminated = False
        self.killed = False

    def poll(self) -> int | None:
        return self.returncode

    def terminate(self) -> None:
        self.terminated = True
        self.returncode = 0

    def kill(self) -> None:
        self.killed = True
        self.returncode = -9

    def wait(self, timeout: float | None = None) -> int:
        return self.returncode if self.returncode is not None else 0

    def die(self, code: int = 1) -> None:
        self.returncode = code


def sse(
    *,
    content: Sequence[str] = (),
    thinking: Sequence[str] = (),
    tool_fragments: Sequence[Sequence[dict[str, Any]]] = (),
    finish: str | None = "stop",
    timings: dict[str, Any] | None = TIMINGS,
    done: bool = True,
) -> bytes:
    """Flux ``/v1/chat/completions`` : réflexion, contenu, fragments d'outils, fin avec
    ``timings`` (comme llama-server b13097), puis ``[DONE]`` (omis si ``done=False``)."""

    def line(delta: dict[str, Any], **extra: Any) -> str:
        choice = {"finish_reason": extra.pop("finish_reason", None), "index": 0, "delta": delta}
        return "data: " + json.dumps({"choices": [choice], **extra}) + "\n\n"

    lines = [line({"role": "assistant", "content": None})]
    lines += [line({"reasoning_content": piece}) for piece in thinking]
    lines += [line({"content": piece}) for piece in content]
    lines += [line({"tool_calls": list(fragment)}) for fragment in tool_fragments]
    final: dict[str, Any] = {"finish_reason": finish}
    if timings is not None:
        final["timings"] = timings
    lines.append(line({}, **final))
    if done:
        lines.append("data: [DONE]\n\n")
    return "".join(lines).encode()


def tool_fragment(index: int, *, name: str | None = None, arguments: str = "") -> dict[str, Any]:
    function: dict[str, Any] = {"arguments": arguments}
    if name is not None:
        function["name"] = name
    return {"index": index, "function": function}


class FakeLlamaServer:
    """Serveur et fabrique de processus : ``transport`` à passer au client, ``process_factory``
    comme fabrique injectée. ``chats`` = réponses de chat successives (``bytes`` SSE ou
    ``httpx2.Response``) ; les requêtes reçues sont dans ``requests``."""

    def __init__(self, *, build_info: str = BUILD_INFO) -> None:
        self.build_info = build_info
        self.props_response: httpx2.Response | None = None  # remplace /props si donné
        self.loading_503 = 0  # nombre de /health à répondre 503 avant le premier 200
        self.chats: list[Any] = []  # bytes SSE, httpx2.Response ou scénario appelable
        self.requests: list[tuple[str, str, Any]] = []
        self.processes: list[FakeProcess] = []
        self.model_path: str | None = None  # surcharge de /props.model_path
        self.n_ctx: int | None = None  # surcharge de /props.n_ctx
        self.capabilities = ["completion", "tools"]
        self.template = "{{ enable_thinking }}"
        self.n_ctx_train = 262144
        self.exit_on_launch = False
        self.log_text = ""  # contenu du journal de chaque serveur lancé (fixture écrite à la main)
        # /v1/systemone : réponses successives (dict, httpx2.Response ou scénario appelable) ;
        # liste vide : ``decision_answers``.
        self.systemone: list[Any] = []
        # /completion (probabilités d'options) : ``completion_probs`` faux omet le champ
        # ``completion_probabilities`` ; ``top_logprobs`` : jetons rendus (défaut de la fabrique
        # partagée), ou ``completions`` : réponses successives (dict ou httpx2.Response).
        self.completion_probs = True
        self.top_logprobs: list[tuple[str, float]] = list(DEFAULT_TOP_LOGPROBS)
        self.completions: list[Any] = []
        self._served: tuple[str, int] = ("", 0)
        self._health_calls = 0

    @property
    def transport(self) -> httpx2.MockTransport:
        return httpx2.MockTransport(self)

    def process_factory(self, argv: Sequence[str], log_path: Path) -> FakeProcess:
        process = FakeProcess(argv, pid=4000 + len(self.processes))
        self.processes.append(process)
        self._served = (argv[argv.index("-m") + 1], int(argv[argv.index("-c") + 1]))
        # Le vrai lanceur crée le journal du serveur ; ``log_text`` en est le contenu simulé.
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(self.log_text, encoding="utf-8")
        self._health_calls = 0
        if self.exit_on_launch:
            process.die(3)
        return process

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        if not self.processes or self.processes[-1].returncode is not None:
            raise httpx2.ConnectError("connexion refusée", request=request)
        path = request.url.path
        body = json.loads(request.content) if request.content else None
        self.requests.append((request.method, path, body))
        if path == "/health":
            self._health_calls += 1
            if self._health_calls <= self.loading_503:
                error = {"message": "Loading model", "type": "unavailable_error", "code": 503}
                return httpx2.Response(503, json={"error": error})
            return httpx2.Response(200, json={"status": "ok"})
        if path == "/props" and self.props_response is not None:
            return self.props_response
        if path == "/props":
            return httpx2.Response(
                200,
                json={
                    "default_generation_settings": {"n_ctx": self.n_ctx or self._served[1]},
                    "model_path": self.model_path or self._served[0],
                    "chat_template": self.template,
                    "chat_template_caps": {"supports_tools": "tools" in self.capabilities},
                    "build_info": self.build_info,
                },
            )
        if path == "/v1/models":
            return httpx2.Response(
                200,
                json={
                    "models": [{"capabilities": self.capabilities}],
                    "data": [{"meta": {"n_ctx_train": self.n_ctx_train}}],
                },
            )
        if path == "/v1/chat/completions":
            reply = self.chats.pop(0)
            if callable(reply):  # scénario (mort du serveur...) : rend la réponse ou lève
                reply = reply(self, request)
            if isinstance(reply, httpx2.Response):
                return reply
            return httpx2.Response(
                200, content=reply, headers={"content-type": "text/event-stream"}
            )
        if path == "/v1/systemone":
            reason = decision_rejection(body)
            if reason is not None:
                return httpx2.Response(422, json={"error": {"message": reason, "code": 422}})
            reply = self.systemone.pop(0) if self.systemone else decision_answers(body)
            if callable(reply):
                reply = reply(self, request)
            if isinstance(reply, httpx2.Response):
                return reply
            return httpx2.Response(200, json=reply)
        if path == "/apply-template":
            messages = body.get("messages") if isinstance(body, dict) else None
            if not isinstance(messages, list) or not messages:
                return httpx2.Response(400, json={"error": {"message": "messages", "code": 400}})
            prompt = "".join(f"<|{m['role']}|>{m['content']}" for m in messages) + "<|assistant|>"
            return httpx2.Response(200, json={"prompt": prompt})
        if path == "/completion":
            if self.completions:
                reply = self.completions.pop(0)
                return (
                    reply
                    if isinstance(reply, httpx2.Response)
                    else httpx2.Response(200, json=reply)
                )
            payload: dict[str, Any] = {
                "content": "A",
                "tokens_evaluated": 40,
                "tokens_predicted": 1,
            }
            if self.completion_probs:
                entries = [
                    {"id": 1 + rank, "token": token, "logprob": logprob, "bytes": []}
                    for rank, (token, logprob) in enumerate(self.top_logprobs)
                ]
                payload["completion_probabilities"] = [{**entries[0], "top_logprobs": entries}]
            return httpx2.Response(200, json=payload)
        return httpx2.Response(404, json={"error": {"message": "inconnu", "code": 404}})

    def systemone_bodies(self) -> list[dict[str, Any]]:
        return [body for _, path, body in self.requests if path == "/v1/systemone"]

    def apply_template_bodies(self) -> list[dict[str, Any]]:
        return [body for _, path, body in self.requests if path == "/apply-template"]

    def completion_bodies(self) -> list[dict[str, Any]]:
        return [body for _, path, body in self.requests if path == "/completion"]

    def die_after(self, reply: bytes) -> Any:
        """Réponse de chat complète, puis mort du serveur (pour l'appel suivant)."""

        def scenario(server: FakeLlamaServer, request: httpx2.Request) -> bytes:
            server.processes[-1].die()
            return reply

        return scenario

    @staticmethod
    def die_now(server: FakeLlamaServer, request: httpx2.Request) -> bytes:
        """Mort du serveur pendant la requête : connexion coupée."""
        server.processes[-1].die()
        raise httpx2.ConnectError("connexion coupée", request=request)

    def chat_bodies(self) -> list[dict[str, Any]]:
        return [body for _, path, body in self.requests if path == "/v1/chat/completions"]


def make_backend(
    tmp_path: Path, server: FakeLlamaServer, models: Sequence[dict[str, Any]], **kwargs: Any
) -> LlamaServerBackend:
    """Client branché sur le faux serveur, sans attente réelle (horloge à pas fixe)."""
    ticks = iter(range(10_000))
    options: dict[str, Any] = {
        "campaign_dir": tmp_path / "campaign",
        "llamacpp": dict(LLAMACPP_CFG),
        "models": models,
        "process_factory": server.process_factory,
        "transport": server.transport,
        "port_factory": lambda: 8099,
        "sleep": lambda seconds: None,
        "clock": lambda: float(next(ticks)),
    }
    options.update(kwargs)
    return LlamaServerBackend(**options)
