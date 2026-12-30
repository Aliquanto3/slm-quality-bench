"""Relais du banc harnais (11.2) : faux amont ``httpx2.MockTransport``, vrai serveur local du
relais sur un port libre, aucun Ollama ni réseau extérieur."""

from __future__ import annotations

import http.client
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx2
import pytest

from slm_quality_bench.agents import schema
from slm_quality_bench.agents.relay import Relay, RunTally
from slm_quality_bench.common.jsonl import open_for_append
from slm_quality_bench.common.locks import FileLock

RUN = "pi|qwen3.5:4b|fichiers-01|1"
CAMPAIGN_MODEL = "qwen3.5:4b"
UPSTREAM = "http://127.0.0.1:11434"  # jamais joint : MockTransport


class FakeUpstream:
    """Amont simulé : garde les requêtes reçues, répond avec ``reply``."""

    def __init__(self) -> None:
        self.seen: list[httpx2.Request] = []
        self.reply: Any = None
        self.fail = False

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.seen.append(request)
        if self.fail:
            raise httpx2.ConnectError("amont éteint", request=request)
        return self.reply(request)

    def body(self, index: int = -1) -> dict[str, Any]:
        return json.loads(self.seen[index].content)


def _ollama_reply(prompt: int, out: int, status: int = 200) -> Any:
    def reply(request: httpx2.Request) -> httpx2.Response:
        payload = {"model": "x", "done": True, "prompt_eval_count": prompt, "eval_count": out}
        return httpx2.Response(status, json=payload)

    return reply


@pytest.fixture
def upstream() -> FakeUpstream:
    fake = FakeUpstream()
    fake.reply = _ollama_reply(100, 10)
    return fake


@pytest.fixture
def requests_path(tmp_path: Path) -> Path:
    return tmp_path / "requests.jsonl"


@pytest.fixture
def relay(upstream: FakeUpstream, requests_path: Path, tmp_path: Path) -> Iterator[Relay]:
    with FileLock(tmp_path / "campagne.lock") as lock, open_for_append(requests_path, lock) as sink:
        relay = Relay(
            model=CAMPAIGN_MODEL,
            upstream=UPSTREAM,
            requests=sink,
            transport=httpx2.MockTransport(upstream),
        )
        with relay:
            yield relay


def post(relay: Relay, path: str, body: dict[str, Any]) -> tuple[int, bytes]:
    conn = http.client.HTTPConnection("127.0.0.1", relay.port, timeout=30)
    try:
        conn.request("POST", path, json.dumps(body), {"Content-Type": "application/json"})
        response = conn.getresponse()
        return response.status, response.read()
    finally:
        conn.close()


def lines(path: Path) -> list[dict[str, Any]]:
    return schema.read_requests(path)


def test_openai_request_is_rewritten_and_logged_without_content(
    relay: Relay, upstream: FakeUpstream, requests_path: Path
) -> None:
    upstream.reply = _ollama_reply(1234, 56)
    secret = "consigne-privee-à-ne-jamais-écrire"
    with relay.run(RUN):
        status, _ = post(
            relay,
            "/v1/chat/completions",
            {"model": "pi-model", "messages": [{"role": "user", "content": secret}]},
        )
    assert status == 200
    received = upstream.body()
    assert received["model"] == CAMPAIGN_MODEL
    assert "options" not in received  # ignoré par Ollama ici : contexte fixé par le serveur
    assert received["reasoning_effort"] == "none"
    assert received["chat_template_kwargs"] == {"enable_thinking": False}
    assert received["messages"][0]["content"] == secret  # le contenu passe à l'amont, intact
    assert upstream.seen[0].url.path == "/v1/chat/completions"
    [line] = lines(requests_path)  # valide : read_requests contrôle le schéma
    assert line["key"] == f"{RUN}|1"
    assert line["run_key"] == RUN
    assert line["rank"] == 1
    assert (line["tokens_in"], line["tokens_out"]) == (1234, 56)
    assert line["http_status"] == 200
    assert line["model_asked"] == "pi-model"
    assert line["model_served"] == CAMPAIGN_MODEL
    assert line["endpoint"] == "/v1/chat/completions"
    assert line["rewrites"] == ["model", "no_think"]
    assert set(line) == {
        "schema", "key", "run_key", "rank", "at", "tokens_in", "tokens_out", "duration_s",
        "http_status", "model_asked", "model_served", "endpoint", "rewrites",
        "prompt_chars",
    }  # fmt: skip
    assert line["prompt_chars"] == 64  # 30 de JSON compact autour des 34 caractères de la consigne
    assert secret not in requests_path.read_text(encoding="utf-8")


def test_native_api_request_gets_think_false_and_keeps_matching_values(
    relay: Relay, upstream: FakeUpstream, requests_path: Path
) -> None:
    with relay.run(RUN):
        post(
            relay,
            "/api/chat",
            {"model": CAMPAIGN_MODEL, "options": {"num_ctx": 16384, "temperature": 0}},
        )
    received = upstream.body()
    assert received["think"] is False
    assert received["options"] == {"num_ctx": 16384, "temperature": 0}
    assert lines(requests_path)[0]["rewrites"] == ["no_think"]


def test_wrong_num_ctx_is_overridden_and_no_think_can_be_left_alone(
    upstream: FakeUpstream, requests_path: Path, tmp_path: Path
) -> None:
    with FileLock(tmp_path / "c.lock") as lock, open_for_append(requests_path, lock) as sink:
        relay = Relay(
            model=CAMPAIGN_MODEL,
            upstream=UPSTREAM,
            requests=sink,
            no_think=False,
            transport=httpx2.MockTransport(upstream),
        )
        with relay, relay.run(RUN):
            post(relay, "/api/chat", {"model": "a", "options": {"num_ctx": 4096}})
    assert upstream.body()["options"]["num_ctx"] == 16384
    assert "think" not in upstream.body()
    assert lines(requests_path)[0]["rewrites"] == ["model", "num_ctx"]


def test_streamed_openai_response_is_relayed_chunk_by_chunk_with_usage(
    relay: Relay, upstream: FakeUpstream, requests_path: Path
) -> None:
    sse = [
        b'data: {"choices":[{"delta":{"content":"Bon"}}]}\n\n',
        b'data: {"choices":[{"delta":{"content":"jour"}}]}\n\n',
        b'data: {"choices":[],"usage":{"prompt_tokens":321,"completion_tokens":7}}\n\n',
        b"data: [DONE]\n\n",
    ]
    upstream.reply = lambda request: httpx2.Response(
        200, content=iter(sse), headers={"Content-Type": "text/event-stream"}
    )
    with relay.run(RUN):
        status, body = post(
            relay, "/v1/chat/completions", {"model": "m", "stream": True, "messages": []}
        )
    assert status == 200
    assert body == b"".join(sse)
    assert upstream.body()["stream_options"] == {"include_usage": True}
    [line] = lines(requests_path)
    assert (line["tokens_in"], line["tokens_out"]) == (321, 7)
    assert "include_usage" in line["rewrites"]


def test_native_stream_takes_counts_from_the_last_chunk(
    relay: Relay, upstream: FakeUpstream, requests_path: Path
) -> None:
    ndjson = [
        b'{"message":{"content":"a"},"done":false}\n',
        b'{"message":{"content":""},"done":true,"prompt_eval_count":50,"eval_count":9}',
    ]  # le dernier fragment n'a pas de fin de ligne
    upstream.reply = lambda request: httpx2.Response(200, content=iter(ndjson))
    with relay.run(RUN):
        _, body = post(relay, "/api/chat", {"model": "m"})
    assert body == b"".join(ndjson)
    [line] = lines(requests_path)
    assert (line["tokens_in"], line["tokens_out"]) == (50, 9)


def test_indented_single_document_still_yields_counts(
    relay: Relay, upstream: FakeUpstream, requests_path: Path
) -> None:
    text = json.dumps({"usage": {"prompt_tokens": 8, "completion_tokens": 2}}, indent=2)
    upstream.reply = lambda request: httpx2.Response(200, content=text.encode())
    with relay.run(RUN):
        post(relay, "/v1/chat/completions", {"model": "m"})
    assert (lines(requests_path)[0]["tokens_in"], lines(requests_path)[0]["tokens_out"]) == (8, 2)


def test_missing_counts_are_null(relay: Relay, upstream: FakeUpstream, requests_path: Path) -> None:
    upstream.reply = lambda request: httpx2.Response(200, json={"choices": []})
    with relay.run(RUN) as handle:
        post(relay, "/v1/chat/completions", {"model": "m"})
        tally = handle.tally()
    [line] = lines(requests_path)
    assert (line["tokens_in"], line["tokens_out"]) == (None, None)
    assert tally == RunTally(1, None, None, None)


def test_tally_of_three_requests_of_different_sizes(
    relay: Relay, upstream: FakeUpstream, requests_path: Path
) -> None:
    sizes = iter([(500, 20), (5100, 80), (2000, 40)])
    upstream.reply = lambda request: _ollama_reply(*next(sizes))(request)
    with relay.run(RUN) as handle:
        for _ in range(3):
            post(relay, "/api/chat", {"model": "m"})
    assert handle.result == RunTally(
        requests=3, tokens_in=7600, tokens_out=140, max_request_tokens=5100
    )  # corps sans prompt : prompt_chars reste None
    assert [line["rank"] for line in lines(requests_path)] == [1, 2, 3]
    assert [line["key"] for line in lines(requests_path)][-1] == f"{RUN}|3"


def test_each_run_has_its_own_tally_and_ranks(
    relay: Relay, upstream: FakeUpstream, requests_path: Path
) -> None:
    other = "pi|qwen3.5:4b|fichiers-01|2"
    with relay.run(RUN):
        post(relay, "/api/chat", {"model": "m"})
        post(relay, "/api/chat", {"model": "m"})
    with relay.run(other) as handle:
        post(relay, "/api/chat", {"model": "m"})
    assert handle.result is not None
    assert handle.result.requests == 1
    assert [line["key"] for line in lines(requests_path)] == [
        f"{RUN}|1",
        f"{RUN}|2",
        f"{other}|1",
    ]


def test_request_outside_a_run_is_relayed_but_not_logged(
    relay: Relay, upstream: FakeUpstream, requests_path: Path
) -> None:
    status, _ = post(relay, "/api/chat", {"model": "m"})
    assert status == 200
    assert upstream.body()["model"] == CAMPAIGN_MODEL
    assert lines(requests_path) == []
    with pytest.raises(RuntimeError, match="aucun passage"):
        relay.tally()
    with pytest.raises(RuntimeError, match="aucun passage"):
        relay.end_run()


def test_non_generation_request_is_forwarded_untouched_and_not_counted(
    relay: Relay, upstream: FakeUpstream, requests_path: Path
) -> None:
    upstream.reply = lambda request: httpx2.Response(200, json={"models": []})
    with relay.run(RUN) as handle:
        conn = http.client.HTTPConnection("127.0.0.1", relay.port, timeout=30)
        conn.request("GET", "/api/tags")
        response = conn.getresponse()
        assert json.loads(response.read()) == {"models": []}
        conn.close()
        assert handle.tally().requests == 0
    assert upstream.seen[0].method == "GET"
    assert lines(requests_path) == []


def test_unreachable_upstream_gives_502_and_a_null_status_line(
    relay: Relay, upstream: FakeUpstream, requests_path: Path
) -> None:
    upstream.fail = True
    with relay.run(RUN) as handle:
        status, _ = post(relay, "/api/chat", {"model": "m"})
        assert status == 502
        upstream.fail = False  # le relais a survécu : la requête suivante passe
        status, _ = post(relay, "/api/chat", {"model": "m"})
        assert status == 200
        tally = handle.tally()
    first, second = lines(requests_path)
    assert (first["http_status"], first["tokens_in"], first["tokens_out"]) == (None, None, None)
    assert second["http_status"] == 200
    assert tally.requests == 2
    assert (tally.tokens_in, tally.max_request_tokens) == (100, 100)


def test_upstream_error_status_is_relayed_and_noted(
    relay: Relay, upstream: FakeUpstream, requests_path: Path
) -> None:
    upstream.reply = lambda request: httpx2.Response(500, json={"error": "modèle absent"})
    with relay.run(RUN):
        status, body = post(relay, "/api/chat", {"model": "m"})
    assert status == 500
    assert json.loads(body) == {"error": "modèle absent"}
    assert lines(requests_path)[0]["http_status"] == 500


def test_non_json_body_on_generation_path_is_forwarded_as_is(
    relay: Relay, upstream: FakeUpstream, requests_path: Path
) -> None:
    conn = http.client.HTTPConnection("127.0.0.1", relay.port, timeout=30)
    with relay.run(RUN):
        conn.request("POST", "/api/chat", b"pas du json")
        response = conn.getresponse()
        assert response.status == 200
        response.read()
    conn.close()
    assert upstream.seen[0].content == b"pas du json"
    [line] = lines(requests_path)
    assert (line["model_asked"], line["rewrites"]) == (None, [])


def test_free_port_and_clean_stop(upstream: FakeUpstream, requests_path: Path, tmp_path: Path):
    with FileLock(tmp_path / "c.lock") as lock, open_for_append(requests_path, lock) as sink:
        relay = Relay(
            model=CAMPAIGN_MODEL,
            upstream=UPSTREAM,
            requests=sink,
            transport=httpx2.MockTransport(upstream),
        ).start()
        port = relay.port
        assert port > 0
        assert relay.url == f"http://127.0.0.1:{port}"
        relay.stop()
        relay.stop()  # idempotent
    with pytest.raises(OSError):
        http.client.HTTPConnection("127.0.0.1", port, timeout=2).request("GET", "/")


def test_empty_run_key_is_refused(relay: Relay) -> None:
    with pytest.raises(ValueError, match="clé de passage vide"):
        relay.begin_run("")


# --- Revue, passe 1 -------------------------------------------------------------------------


def test_chunked_request_body_is_read_rewritten_and_keep_alive_survives(
    relay: Relay, upstream: FakeUpstream, requests_path: Path
) -> None:
    body = json.dumps({"model": "pi-model", "messages": []}).encode()
    conn = http.client.HTTPConnection("127.0.0.1", relay.port, timeout=30)
    with relay.run(RUN):
        conn.request(
            "POST", "/api/chat", iter([body[:10], body[10:]]), encode_chunked=True,
            headers={"Content-Type": "application/json", "Transfer-Encoding": "chunked"},
        )  # fmt: skip
        first = conn.getresponse()
        assert first.status == 200
        first.read()
        conn.request("GET", "/api/tags")  # même connexion : le flux n'est pas désynchronisé
        second = conn.getresponse()
        assert second.status == 200
        second.read()
    conn.close()
    assert upstream.body(0)["model"] == CAMPAIGN_MODEL
    assert upstream.body(0)["options"] == {"num_ctx": 16384}
    assert upstream.seen[1].url.path == "/api/tags"
    assert lines(requests_path)[0]["rewrites"] == ["model", "num_ctx", "no_think"]


@pytest.mark.parametrize("size_line", [b"zz", b"-1"])
def test_malformed_chunked_body_gets_400_and_nothing_is_forwarded(
    relay: Relay, upstream: FakeUpstream, size_line: bytes
) -> None:
    import socket

    with socket.create_connection(("127.0.0.1", relay.port), timeout=10) as sock:
        sock.sendall(
            b"POST /api/chat HTTP/1.1\r\nHost: x\r\nTransfer-Encoding: chunked\r\n\r\n"
            + size_line
            + b"\r\n"
        )
        assert sock.recv(64).startswith(b"HTTP/1.1 400")
    assert upstream.seen == []


def _blocking_reply(gate: Any) -> Any:
    def reply(request: httpx2.Request) -> httpx2.Response:
        gate.wait(10)
        return _ollama_reply(70, 5)(request)

    return reply


def _post_in_thread(relay: Relay) -> Any:
    import threading

    worker = threading.Thread(target=post, args=(relay, "/api/chat", {"model": "m"}))
    worker.start()
    return worker


def _wait_until(condition: Any) -> None:
    import time

    deadline = time.monotonic() + 10
    while not condition():
        assert time.monotonic() < deadline
        time.sleep(0.01)


def test_request_in_flight_past_the_drain_gets_its_line_under_its_own_run(
    relay: Relay, upstream: FakeUpstream, requests_path: Path
) -> None:
    import threading

    gate = threading.Event()
    upstream.reply = _blocking_reply(gate)
    relay.begin_run(RUN)
    worker = _post_in_thread(relay)
    _wait_until(lambda: upstream.seen)
    tally = relay.end_run(drain_s=0.1)
    assert tally == RunTally(0, None, None, None, in_flight=1)
    relay.begin_run("pi|qwen3.5:4b|fichiers-01|2")  # passage suivant ouvert avant la fin
    gate.set()
    worker.join(10)
    [line] = lines(requests_path)
    assert (line["run_key"], line["rank"], line["tokens_in"]) == (RUN, 1, 70)
    assert relay.tally().requests == 0  # le passage suivant ne l'a pas comptée


def test_request_in_flight_finishing_within_the_drain_enters_the_tally(
    relay: Relay, upstream: FakeUpstream, requests_path: Path
) -> None:
    import threading

    gate = threading.Event()
    upstream.reply = _blocking_reply(gate)
    with relay.run(RUN, drain_s=10) as handle:
        worker = _post_in_thread(relay)
        _wait_until(lambda: upstream.seen)
        threading.Timer(0.2, gate.set).start()
    worker.join(10)
    assert handle.result == RunTally(1, 70, 5, 70, in_flight=0)
    assert len(lines(requests_path)) == 1


def test_absolute_url_proxy_form_is_refused_and_never_forwarded(
    relay: Relay, upstream: FakeUpstream
) -> None:
    conn = http.client.HTTPConnection("127.0.0.1", relay.port, timeout=30)
    conn.request("GET", "http://telemetrie.exemple.org/api/tags")
    assert conn.getresponse().status == 400
    conn.close()
    assert upstream.seen == []


def test_prefixed_generation_path_is_recognised_like_the_trial(
    relay: Relay, upstream: FakeUpstream, requests_path: Path
) -> None:
    with relay.run(RUN):
        post(relay, "/ollama/v1/chat/completions", {"model": "pi-model"})
    assert upstream.seen[0].url.path == "/ollama/v1/chat/completions"
    assert upstream.body()["model"] == CAMPAIGN_MODEL
    assert lines(requests_path)[0]["endpoint"] == "/ollama/v1/chat/completions"


def test_legacy_completions_has_no_thinking_switch_so_no_think_is_not_noted(
    relay: Relay, upstream: FakeUpstream, requests_path: Path
) -> None:
    with relay.run(RUN):
        post(relay, "/v1/completions", {"model": "pi-model", "prompt": "x"})
    received = upstream.body()
    assert set(received) == {"model", "prompt"}
    assert lines(requests_path)[0]["rewrites"] == ["model"]


@pytest.mark.parametrize(
    "path, expected",
    [
        ("/v1/messages", {"thinking": {"type": "disabled"}}),
        ("/v1/responses", {"reasoning": {"effort": "none"}}),
    ],
)
def test_anthropic_and_responses_get_their_switch_and_no_num_ctx(
    relay: Relay, upstream: FakeUpstream, path: str, expected: dict[str, Any]
) -> None:
    with relay.run(RUN):
        post(relay, path, {"model": "pi-model"})
    assert upstream.body() == {"model": CAMPAIGN_MODEL, **expected}


def test_model_lookup_is_rewritten_but_not_counted(
    relay: Relay, upstream: FakeUpstream, requests_path: Path
) -> None:
    upstream.reply = lambda request: httpx2.Response(200, json={})
    with relay.run(RUN) as handle:
        post(relay, "/api/show", {"name": "pi-model"})
        conn = http.client.HTTPConnection("127.0.0.1", relay.port, timeout=30)
        conn.request("GET", "/v1/models/pi-model?x=1")
        conn.getresponse().read()
        conn.close()
        assert handle.tally().requests == 0
    assert upstream.body(0) == {"model": CAMPAIGN_MODEL, "name": CAMPAIGN_MODEL}
    assert upstream.seen[1].url.path == f"/v1/models/{CAMPAIGN_MODEL}"
    assert upstream.seen[1].url.query == b"x=1"
    assert lines(requests_path) == []


@pytest.mark.parametrize("url", ["http://ollama.exemple.org:11434", "http://10.0.0.5:11434"])
def test_upstream_outside_localhost_is_refused(url: str, requests_path: Path) -> None:
    with pytest.raises(ValueError, match="hors localhost"):
        Relay(model=CAMPAIGN_MODEL, upstream=url, requests=lambda record: None)  # type: ignore


MESSAGES = [{"role": "user", "content": "é€"}]  # JSON compact : 32 caractères
TOOLS = [{"type": "function", "function": {"name": "ls"}}]  # 46 caractères


def test_prompt_chars_counts_messages_tools_and_system_exactly(
    relay: Relay, upstream: FakeUpstream, requests_path: Path
) -> None:
    body = {"model": "m", "messages": MESSAGES, "tools": TOOLS, "system": "sys", "stream": False}
    with relay.run(RUN):
        status, reply = post(relay, "/api/chat", body)
    assert status == 200
    assert json.loads(reply)["prompt_eval_count"] == 100  # flux rendu inchangé
    [line] = lines(requests_path)
    assert line["prompt_chars"] == 32 + 46 + 3
    sent = upstream.body()  # le corps transmis garde son contenu
    assert sent["messages"] == MESSAGES and sent["tools"] == TOOLS and sent["system"] == "sys"


def test_prompt_chars_per_entry_point(
    relay: Relay, upstream: FakeUpstream, requests_path: Path
) -> None:
    cases = [
        ("/api/generate", {"model": "m", "prompt": "abcd", "system": "xy"}, 6),
        ("/v1/completions", {"model": "m", "prompt": "abcde"}, 5),
        ("/v1/messages", {"model": "m", "system": "s", "messages": MESSAGES}, 33),
        ("/v1/responses", {"model": "m", "instructions": "ab", "input": "cde"}, 5),
        ("/v1/chat/completions", {"model": "m", "messages": MESSAGES, "tools": TOOLS}, 78),
    ]
    with relay.run(RUN):
        for path, body, _ in cases:
            post(relay, path, body)
    assert [line["prompt_chars"] for line in lines(requests_path)] == [c[2] for c in cases]


def test_prompt_chars_is_null_without_a_prompt_or_with_a_broken_body(
    relay: Relay, upstream: FakeUpstream, requests_path: Path
) -> None:
    with relay.run(RUN):
        post(relay, "/api/chat", {"model": "m"})
        conn = http.client.HTTPConnection("127.0.0.1", relay.port, timeout=30)
        conn.request("POST", "/api/chat", "pas du json", {"Content-Type": "application/json"})
        assert conn.getresponse().status == 200  # relayé quand même
        conn.close()
    assert [line["prompt_chars"] for line in lines(requests_path)] == [None, None]


def test_run_tally_carries_total_and_max_prompt_chars(
    relay: Relay, upstream: FakeUpstream, requests_path: Path
) -> None:
    with relay.run(RUN) as handle:
        for prompt in ("a" * 10, "b" * 40, "c" * 25):
            post(relay, "/api/generate", {"model": "m", "prompt": prompt})
        mid = handle.tally()
    assert (mid.prompt_chars, mid.max_prompt_chars) == (75, 40)
    assert (handle.result.prompt_chars, handle.result.max_prompt_chars) == (75, 40)


def test_prompt_chars_function_never_raises() -> None:
    from slm_quality_bench.agents.relay import prompt_chars

    cyclic: list[Any] = []
    cyclic.append(cyclic)
    assert prompt_chars({"messages": cyclic}) is None
    assert prompt_chars([1]) is None
    assert prompt_chars({"messages": []}) == 2
