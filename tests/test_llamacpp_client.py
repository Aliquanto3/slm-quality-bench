"""Client ``llama-server`` (story 3.2) : faux serveur et processus injecté, sans réseau."""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx2
import pytest

from slm_quality_bench.common.backend import (
    Backend,
    BackendContextExceededError,
    BackendGoneError,
    BackendRequestError,
    BackendUnavailableError,
    BackendVersionChangedError,
)
from slm_quality_bench.common.preflight import LaunchError
from slm_quality_bench.llamacpp.client import (
    LlamaServerBackend,
    check_local_host,
    popen_process_factory,
    render_messages,
)

from .llamacpp_fake import (
    BUILD_INFO,
    FakeLlamaServer,
    make_backend,
    sse,
    tool_fragment,
)

TAG = "llamacpp/fake:q4"
CAPS = {"completion", "tools", "thinking"}


@pytest.fixture
def gguf(tmp_path):
    path = tmp_path / "fake.gguf"
    path.write_bytes(b"GGUF-factice")
    return path


@pytest.fixture
def models(gguf):
    return [
        {
            "tag": TAG,
            "gguf": str(gguf),
            "gguf_sha256": hashlib.sha256(b"GGUF-factice").hexdigest(),
            "family": "fake",
            "tracks": ["think_off"],
            "think_off": False,
            "think_on": True,
            "num_ctx_max": 4096,
        }
    ]


def chat(backend, messages=None, *, num_ctx=2048, **kwargs):
    options = {"seed": 7, "num_predict": 64, "capabilities": CAPS, "think": False}
    options.update(kwargs)
    return backend.chat(
        TAG, messages or [{"role": "user", "content": "Bonjour"}], num_ctx=num_ctx, **options
    )


def test_satisfait_le_protocole(tmp_path, models):
    backend: Backend = make_backend(tmp_path, FakeLlamaServer(), models)
    assert backend.name == "llamacpp"
    assert backend.recover_limit == 1
    backend.close()


def test_flux_reflexion_outils_et_timings(tmp_path, models):
    server = FakeLlamaServer()
    server.chats.append(
        sse(
            thinking=["Je ", "réfléchis"],
            content=["Bon", "jour"],
            tool_fragments=[
                [tool_fragment(0, name="meteo", arguments='{"vil')],
                [tool_fragment(1, name="heure", arguments="{}")],
                [tool_fragment(0, arguments='le": "Lyon"}')],
            ],
            finish="stop",
        )
    )
    with make_backend(tmp_path, server, models) as backend:
        result = chat(backend)
    assert result.content == "Bonjour"
    assert result.thinking == "Je réfléchis"
    assert result.tool_calls == [
        {"function": {"name": "meteo", "arguments": {"ville": "Lyon"}}},
        {"function": {"name": "heure", "arguments": {}}},
    ]
    assert result.chunks == {"content": 2, "thinking": 2, "tool_calls": 3}
    assert result.done_reason == "stop"
    assert result.prompt_eval_count == 14
    assert result.prompt_eval_cached_count == 3
    assert result.eval_count == 8
    assert result.durations_ns["prompt_eval"] == 137_500_000
    assert result.durations_ns["eval"] == 250_250_000
    assert result.durations_ns["total"] == 387_750_000
    # Lancement : l'horloge à pas fixe compte un tick entre le départ et l'état prêt.
    assert result.durations_ns["load"] == 1_000_000_000


def test_load_une_seule_fois_et_length(tmp_path, models):
    server = FakeLlamaServer()
    server.chats += [sse(content=["a"], finish="length"), sse(content=["b"])]
    with make_backend(tmp_path, server, models) as backend:
        first = chat(backend)
        second = chat(backend)
    assert first.done_reason == "length"
    assert first.durations_ns["load"] > 0
    assert second.durations_ns["load"] == 0
    assert second.done_reason == "stop"
    assert len(server.processes) == 1  # un serveur par couple, pas par appel


def test_arguments_non_json_restent_une_chaine(tmp_path, models):
    server = FakeLlamaServer()
    server.chats.append(sse(tool_fragments=[[tool_fragment(0, name="f", arguments="{oups")]]))
    with make_backend(tmp_path, server, models) as backend:
        result = chat(backend)
    assert result.tool_calls == [{"function": {"name": "f", "arguments": "{oups"}}]


def test_flux_coupe_avant_done(tmp_path, models):
    server = FakeLlamaServer()
    server.chats.append(sse(content=["début"], done=False))
    with (
        make_backend(tmp_path, server, models) as backend,
        pytest.raises(BackendUnavailableError, match=r"\[DONE\]"),
    ):
        chat(backend)


@pytest.mark.parametrize(
    "stream, message",
    [
        (sse(content=["x"], timings=None), "timings"),
        (sse(content=["x"], finish=None), "finish_reason"),
        (sse(content=["x"], finish="content_filter"), "content_filter"),
        (
            b'data: {"choices": [{"delta": {}, "finish_reason": ["stop"]}]}\n\n',
            "finish_reason",
        ),
        (b'data: {"error": {"message": "boum"}}\n\n', "boum"),
        (b"data: {tronqu\n\n", "illisible"),
        (b"data: [1, 2]\n\n", "pas un objet"),
        (b'data: {"choices": {"a": 1}}\n\n', "choices"),
        (b'data: {"choices": [{"delta": "x"}]}\n\n', "delta"),
        (b'data: {"choices": [{"delta": {"content": 3}}]}\n\n', "content"),
        (b'data: {"choices": [{"delta": {"tool_calls": {"a": 1}}}]}\n\n', "tool_calls"),
        (
            b'data: {"choices": [{"delta": {"tool_calls": [{"index": null}]}}]}\n\n',
            "tool_calls",
        ),
        (
            b'data: {"choices": [{"delta": {"tool_calls": [{"function": {"arguments": {"a": 1}}}]}}]}'
            b"\n\n",
            "tool_calls",
        ),
    ],
)
def test_anomalie_du_flux_est_une_erreur_du_banc(tmp_path, models, stream, message):
    """Anomalie du serveur ou du protocole : ``BackendUnavailableError``, jamais un refus de
    l'entrée. Le runner relance un serveur muet (puis arrête sans ligne), et compte un essai à un
    serveur vivant (ligne ``error`` après ``max_attempts``, retirée des scores : AD-13)."""
    server = FakeLlamaServer()
    server.chats.append(stream)
    with (
        make_backend(tmp_path, server, models) as backend,
        pytest.raises(BackendUnavailableError, match=message) as raised,
    ):
        chat(backend)
    assert not isinstance(raised.value, BackendRequestError)


def test_finish_reason_tool_calls_vaut_stop(tmp_path, models):
    server = FakeLlamaServer()
    server.chats.append(sse(content=["x"], finish="tool_calls"))
    with make_backend(tmp_path, server, models) as backend:
        assert chat(backend).done_reason == "stop"


def test_health_503_puis_200_est_attendu(tmp_path, models):
    server = FakeLlamaServer()
    server.loading_503 = 2
    server.chats.append(sse(content=["ok"]))
    with make_backend(tmp_path, server, models) as backend:
        assert chat(backend).content == "ok"
    health = [r for r in server.requests if r[1] == "/health"]
    assert len(health) == 3


def test_health_jamais_pret_apres_wait_s(tmp_path, models):
    server = FakeLlamaServer()
    server.loading_503 = 10_000
    with (
        make_backend(tmp_path, server, models) as backend,
        pytest.raises(BackendUnavailableError, match="pas prêt après 30 s"),
    ):
        chat(backend)
    assert server.processes[0].terminated


def test_processus_sorti_au_lancement_echoue_tout_de_suite(tmp_path, models):
    server = FakeLlamaServer()
    server.exit_on_launch = True
    with (
        make_backend(tmp_path, server, models) as backend,
        pytest.raises(BackendUnavailableError, match="code 3"),
    ):
        chat(backend)
    assert [r for r in server.requests if r[1] == "/health"] == []


@pytest.mark.parametrize("field, value", [("n_ctx", 4096), ("model_path", "/autre/modele.gguf")])
def test_props_different_arrete_le_processus(tmp_path, models, field, value):
    server = FakeLlamaServer()
    setattr(server, field, value)
    with make_backend(tmp_path, server, models) as backend:
        with pytest.raises(BackendGoneError, match="props"):
            chat(backend)
        assert server.processes[0].terminated
        assert not (tmp_path / "campaign" / "llamacpp.pid").exists()


def test_version_differente_arrete_la_campagne(tmp_path, models):
    server = FakeLlamaServer(build_info="b99999-abcdef")
    with (
        make_backend(tmp_path, server, models) as backend,
        pytest.raises(BackendVersionChangedError, match="mainline-b99999-abcdef"),
    ):
        chat(backend)
    assert server.processes[0].terminated


def test_version_rend_fork_build(tmp_path, models):
    server = FakeLlamaServer()
    server.chats.append(sse(content=["x"]))
    with make_backend(tmp_path, server, models) as backend:
        with pytest.raises(BackendUnavailableError):
            backend.version()  # aucun serveur vivant
        chat(backend)
        assert backend.version() == "mainline-b13097"
    assert BUILD_INFO.startswith("b13097")


@pytest.mark.parametrize("build_info", ["b1309-abc", "b130971-abc", "xb13097-abc", "", "b1309"])
def test_version_compare_le_build_entier(tmp_path, models, build_info):
    """``b13097`` attendu : un build voisin (préfixe ou sous-chaîne) n'est pas accepté."""
    server = FakeLlamaServer(build_info=build_info)
    with (
        make_backend(tmp_path, server, models) as backend,
        pytest.raises(BackendVersionChangedError, match=f"mainline-{build_info}'"),
    ):
        chat(backend)


def test_version_sans_suffixe_de_commit(tmp_path, models):
    server = FakeLlamaServer(build_info="b13097")
    server.chats.append(sse(content=["x"]))
    with make_backend(tmp_path, server, models) as backend:
        chat(backend)
        assert backend.version() == "mainline-b13097"


@pytest.mark.parametrize(
    "response", [httpx2.Response(200, text="pas du json"), httpx2.Response(404)]
)
def test_props_illisible_est_une_erreur_du_banc(tmp_path, models, response):
    server = FakeLlamaServer()
    server.props_response = response
    with (
        make_backend(tmp_path, server, models) as backend,
        pytest.raises(BackendUnavailableError) as raised,
    ):
        chat(backend)
    assert not isinstance(raised.value, BackendRequestError)
    assert server.processes[0].terminated


def test_corps_de_requete(tmp_path, models):
    server = FakeLlamaServer()
    server.chats.append(sse(content=["ok"]))
    history = [
        {"role": "user", "content": "Météo ?"},
        {
            "role": "assistant",
            "content": "",
            "thinking": "il faut l'outil",
            "tool_calls": [
                {"function": {"name": "meteo", "arguments": {"ville": "Lyon"}}},
                {"function": {"name": "heure", "arguments": {}}},
            ],
        },
        {"role": "tool", "content": "pluie", "tool_name": "meteo"},
        {"role": "tool", "content": "midi", "tool_name": "heure"},
    ]
    tools = [{"type": "function", "function": {"name": "meteo"}}]
    with make_backend(tmp_path, server, models) as backend:
        chat(backend, history, tools=tools, think=True)
    (body,) = server.chat_bodies()
    assert body["seed"] == 7
    assert body["temperature"] == 0
    assert body["max_tokens"] == 64
    assert body["cache_prompt"] is False
    assert body["stream"] is True
    assert body["top_k"] == 20 and body["top_p"] == 0.95 and body["min_p"] == 0.0
    assert body["repeat_penalty"] == 1.0 and body["repeat_last_n"] == 64
    assert body["chat_template_kwargs"] == {"enable_thinking": True}
    assert body["tools"] == tools
    assistant, tool_a, tool_b = body["messages"][1:]
    assert assistant["reasoning_content"] == "il faut l'outil"
    assert "thinking" not in assistant
    assert assistant["tool_calls"] == [
        {
            "id": "call_1_0",
            "type": "function",
            "function": {"name": "meteo", "arguments": '{"ville": "Lyon"}'},
        },
        {
            "id": "call_1_1",
            "type": "function",
            "function": {"name": "heure", "arguments": "{}"},
        },
    ]
    assert tool_a == {"role": "tool", "content": "pluie", "tool_call_id": "call_1_0"}
    assert tool_b == {"role": "tool", "content": "midi", "tool_call_id": "call_1_1"}


def test_format_et_think_none(tmp_path, models):
    server = FakeLlamaServer()
    server.chats += [sse(content=["1"]), sse(content=["2"])]
    schema = {"type": "object", "properties": {"a": {"type": "string"}}}
    with make_backend(tmp_path, server, models) as backend:
        chat(backend, format=schema, think=None)
        chat(backend, format="json", think=None)
    first, second = server.chat_bodies()
    assert first["response_format"] == {"type": "json_schema", "json_schema": {"schema": schema}}
    assert second["response_format"] == {"type": "json_object"}
    assert "chat_template_kwargs" not in first


def test_parametres_refuses_sans_requete(tmp_path, models):
    server = FakeLlamaServer()
    with make_backend(tmp_path, server, models) as backend:
        with pytest.raises(ValueError, match="think"):
            chat(backend, think="high")
        with pytest.raises(ValueError, match="tools"):
            chat(backend, capabilities={"completion"}, tools=[{"type": "function"}])
        with pytest.raises(ValueError, match="decision"):
            chat(backend, capabilities={"completion", "decision"})
    assert server.processes == []


def test_contexte_depasse_avec_les_nombres_de_tokens(tmp_path, models):
    server = FakeLlamaServer()
    error = {
        "code": 400,
        "message": "request (2010 tokens) exceeds the available context size (512 tokens), "
        "try increasing it",
        "type": "exceed_context_size_error",
        "n_prompt_tokens": 2010,
        "n_ctx": 512,
    }
    server.chats.append(httpx2.Response(400, json={"error": error}))
    server.chats.append(
        httpx2.Response(
            400,
            json={
                "error": {
                    "message": "request (777 tokens) exceeds the available context size (256 tokens)"
                }
            },
        )
    )
    with make_backend(tmp_path, server, models) as backend:
        with pytest.raises(BackendContextExceededError) as caught:
            chat(backend)
        assert (caught.value.prompt_tokens, caught.value.context_size) == (2010, 512)
        assert caught.value.status_code == 400
        with pytest.raises(BackendContextExceededError) as fallback:  # nombres lus du message
            chat(backend)
        assert (fallback.value.prompt_tokens, fallback.value.context_size) == (777, 256)


def test_statuts_http(tmp_path, models):
    server = FakeLlamaServer()
    server.chats += [
        httpx2.Response(400, json={"error": {"message": "mauvaise requête"}}),
        httpx2.Response(500, json={"error": {"message": "boum"}}),
    ]
    with make_backend(tmp_path, server, models) as backend:
        with pytest.raises(BackendRequestError, match="mauvaise") as refused:
            chat(backend)
        assert not isinstance(refused.value, BackendContextExceededError)
        assert refused.value.status_code == 400
        with pytest.raises(BackendUnavailableError, match="HTTP 500"):
            chat(backend)


@pytest.mark.parametrize("host", ["example.com", "192.168.1.5", "http://10.0.0.1:8080", "::1"])
def test_hote_distant_refuse(tmp_path, models, host):
    with pytest.raises(ValueError, match="refusé"):
        make_backend(tmp_path, FakeLlamaServer(), models, host=host)


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "http://localhost"])
def test_hote_local_accepte(host):
    assert check_local_host(host) in {"127.0.0.1", "localhost"}


def test_arguments_de_lancement_pid_et_journal(tmp_path, models, gguf):
    server = FakeLlamaServer()
    server.chats.append(sse(content=["x"]))
    pid_path = tmp_path / "campaign" / "llamacpp.pid"
    with make_backend(tmp_path, server, models) as backend:
        chat(backend, num_ctx=3072)
        assert pid_path.read_text(encoding="utf-8").strip() == "4000"
    assert server.processes[0].argv == [
        "llama-server-fake",
        "-m",
        str(gguf),
        "--jinja",
        "-c",
        "3072",
        "-ngl",
        "99",
        "--parallel",
        "1",
        "--reasoning-format",
        "deepseek",
        "--cache-ram",
        "0",
        "--port",
        "8099",
        "--no-warmup",
    ]
    assert not pid_path.exists()  # supprimé à l'arrêt


def test_changement_de_couple_arrete_le_precedent(tmp_path, models):
    server = FakeLlamaServer()
    server.chats += [sse(content=["a"]), sse(content=["b"])]
    with make_backend(tmp_path, server, models) as backend:
        chat(backend, num_ctx=2048)
        chat(backend, num_ctx=4096)
        assert [p.terminated for p in server.processes] == [True, False]
        assert server.processes[1].argv[server.processes[1].argv.index("-c") + 1] == "4096"
    assert server.processes[1].terminated


def test_exception_dans_le_bloc_arrete_le_processus(tmp_path, models):
    server = FakeLlamaServer()
    server.chats.append(sse(content=["a"]))
    with (
        pytest.raises(RuntimeError, match="boum"),
        make_backend(tmp_path, server, models) as backend,
    ):
        chat(backend)
        raise RuntimeError("boum")
    assert server.processes[0].terminated


def test_unload_et_loaded_models(tmp_path, models, gguf):
    server = FakeLlamaServer()
    server.chats.append(sse(content=["a"]))
    used = iter([1000, 1900])
    with make_backend(tmp_path, server, models, vram_used=lambda: next(used)) as backend:
        assert backend.loaded_models() == []
        chat(backend)
        assert backend.loaded_models() == [
            {"name": TAG, "size": gguf.stat().st_size, "size_vram": 900}
        ]
        backend.unload("autre")
        assert not server.processes[0].terminated
        backend.unload(TAG)
        assert server.processes[0].terminated
        assert backend.loaded_models() == []


def test_serveur_mort_puis_recover_un_redemarrage(tmp_path, models):
    server = FakeLlamaServer()
    server.chats += [sse(content=["a"]), sse(content=["b"])]
    with make_backend(tmp_path, server, models) as backend:
        chat(backend)
        server.processes[0].die(139)
        with pytest.raises(BackendUnavailableError):
            chat(backend)
        assert backend.recover() == "mainline-b13097"
        assert len(server.processes) == 2
        result = chat(backend)
        assert result.content == "b"
        assert result.durations_ns["load"] > 0  # le relancement compte comme chargement
    assert server.processes[1].terminated


def test_recover_en_echec_leve_gone(tmp_path, models):
    server = FakeLlamaServer()
    server.chats.append(sse(content=["a"]))
    with make_backend(tmp_path, server, models) as backend:
        with pytest.raises(BackendGoneError, match="aucun serveur"):
            backend.recover()
        chat(backend)
        server.processes[0].die()
        server.exit_on_launch = True
        with pytest.raises(BackendGoneError, match="relancement"):
            backend.recover()


def test_recover_version_changee(tmp_path, models):
    server = FakeLlamaServer()
    server.chats.append(sse(content=["a"]))
    with make_backend(tmp_path, server, models) as backend:
        chat(backend)
        server.processes[0].die()
        server.build_info = "b1-zzz"
        with pytest.raises(BackendVersionChangedError):
            backend.recover()


def test_resolve_models(tmp_path, models):
    server = FakeLlamaServer()
    with make_backend(tmp_path, server, models) as backend:
        (resolved,) = backend.resolve_models(models)
    assert resolved["tag"] == TAG
    assert resolved["digest"] == "sha256:" + hashlib.sha256(b"GGUF-factice").hexdigest()
    assert resolved["capabilities"] == ["completion", "thinking", "tools"]
    assert resolved["context_length"] == 262144
    assert resolved["num_ctx_max"] == 4096
    assert server.processes[0].argv[server.processes[0].argv.index("-c") + 1] == "2048"
    assert server.processes[0].terminated  # lancement bref : arrêté


def test_resolve_models_refus(tmp_path, models):
    server = FakeLlamaServer()
    with make_backend(tmp_path, server, models) as backend:
        bad_sha = [{**models[0], "gguf_sha256": "0" * 64}]
        with pytest.raises(LaunchError, match="gguf_sha256"):
            backend.resolve_models(bad_sha)
        missing = [{**models[0], "gguf": str(tmp_path / "absent.gguf")}]
        with pytest.raises(LaunchError, match="introuvable"):
            backend.resolve_models(missing)
        server.capabilities = ["tools"]
        server.template = ""
        no_thinking = [{**models[0], "tracks": ["think_on"]}]
        with pytest.raises(LaunchError, match="think_on"):
            backend.resolve_models(no_thinking)


def test_render_messages_sans_mutation():
    history = [
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [{"function": {"name": "f", "arguments": {"a": 1}}}],
        }
    ]
    rendered = render_messages(history)
    assert rendered[0]["tool_calls"][0]["function"]["arguments"] == '{"a": 1}'
    assert history[0]["tool_calls"][0]["function"]["arguments"] == {"a": 1}


@pytest.mark.skipif(sys.platform != "win32", reason="Job Object Windows")
def test_job_object_tue_l_enfant_avec_le_banc(tmp_path):
    """Fermer le Job Object (ce que fait la mort du banc) tue le processus enfant."""
    from slm_quality_bench.llamacpp.client import _JobProcess

    process = popen_process_factory(
        [sys.executable, "-c", "import time; time.sleep(60)"], tmp_path / "enfant.log"
    )
    assert isinstance(process, _JobProcess)
    assert process._job is not None
    try:
        assert process.poll() is None
        import ctypes

        ctypes.WinDLL("kernel32").CloseHandle(ctypes.c_void_p(process._job))
        process._job = None
        deadline = time.monotonic() + 10
        while process.poll() is None and time.monotonic() < deadline:
            time.sleep(0.05)
        assert process.poll() is not None
    finally:
        if process.poll() is None:
            process.kill()
        process.wait(timeout=10)


def test_job_object_refuse_tue_l_enfant(tmp_path, monkeypatch):
    """Sous Windows, sans Job Object, le serveur survivrait au banc : il est tué, erreur du
    banc."""
    from slm_quality_bench.llamacpp import client

    monkeypatch.setattr(client.sys, "platform", "win32")
    monkeypatch.setattr(client, "_assign_kill_on_close_job", lambda popen: None)
    with pytest.raises(BackendUnavailableError, match="Job Object"):
        popen_process_factory(
            [sys.executable, "-c", "import time; time.sleep(60)"], tmp_path / "enfant.log"
        )


def test_popen_factory_ecrit_le_journal_et_s_arrete(tmp_path):
    process = popen_process_factory(
        [sys.executable, "-c", "print('bonjour journal')"], tmp_path / "logs" / "s.log"
    )
    assert process.wait(timeout=30) == 0
    assert "bonjour journal" in (tmp_path / "logs" / "s.log").read_text(encoding="utf-8")


# -- Intégration : noms de champs réels de llama-server -------------------------------------

LLAMA_EXE = os.environ.get("QUALITY_BENCH_LLAMA_SERVER", r"C:\tools\llama-b13097\llama-server.exe")
LLAMA_GGUF = os.environ.get("QUALITY_BENCH_LLAMA_GGUF", "")


@pytest.mark.integration
def test_integration_noms_de_champs_reels(tmp_path):
    """Lance le vrai ``llama-server`` (CPU, contexte minuscule) sur un petit GGUF et vérifie
    ``/props``, ``/v1/models``, le flux SSE et le 400 de contexte. Quelques secondes."""
    if not Path(LLAMA_EXE).is_file() or not LLAMA_GGUF or not Path(LLAMA_GGUF).is_file():
        pytest.skip("QUALITY_BENCH_LLAMA_SERVER / QUALITY_BENCH_LLAMA_GGUF absents")
    cfg = {
        "binary": LLAMA_EXE,
        "fork": "mainline",
        "build": os.environ.get("QUALITY_BENCH_LLAMA_BUILD", "b13097"),
        "ngl": 0,
        "extra_args": [],
        "wait_s": 120,
        "sampling": {
            "top_k": 20,
            "top_p": 0.95,
            "min_p": 0.0,
            "repeat_penalty": 1.0,
            "repeat_last_n": 64,
        },
    }
    model = {"tag": "llamacpp/reel:q", "gguf": LLAMA_GGUF, "gguf_sha256": "0" * 64}
    with LlamaServerBackend(
        campaign_dir=tmp_path / "campaign", llamacpp=cfg, models=[model]
    ) as backend:
        result = backend.chat(
            model["tag"],
            [{"role": "user", "content": "Dis bonjour."}],
            seed=1,
            num_ctx=512,
            num_predict=8,
            capabilities={"completion"},
            think=None,
        )
        assert result.eval_count > 0 and result.prompt_eval_count > 0
        assert result.durations_ns["eval"] > 0 and result.durations_ns["load"] > 0
        assert result.done_reason == "length"
        assert backend.version().startswith("mainline-")
        with pytest.raises(BackendContextExceededError) as caught:
            backend.chat(
                model["tag"],
                [{"role": "user", "content": "mot " * 2000}],
                seed=1,
                num_ctx=512,
                num_predict=8,
                capabilities={"completion"},
                think=None,
            )
        assert caught.value.context_size == 512 and caught.value.prompt_tokens > 512
        process = backend._proc
    assert process.poll() is not None  # arrêté à la sortie du bloc


def test_serveur_qui_ne_s_arrete_pas_est_une_erreur_du_banc_et_garde_le_pid(tmp_path, models):
    server = FakeLlamaServer()
    server.chats.append(sse(content=["x"]))
    pid_path = tmp_path / "campaign" / "llamacpp.pid"
    backend = make_backend(tmp_path, server, models)
    chat(backend)
    process = server.processes[0]

    def stuck(timeout=None):
        raise subprocess.TimeoutExpired("llama-server", timeout)

    process.terminate = lambda: None  # sourd à terminate comme à kill
    process.kill = lambda: None
    process.wait = stuck
    # Erreur fatale (ni essai ni relance) : changer de couple ou relancer ne pose jamais un
    # second serveur sur le premier, et le fichier pid garde le serveur sourd.
    with pytest.raises(BackendGoneError, match="pid 4000.*ne s'arrête pas en 10 s"):
        chat(backend, num_ctx=4096)
    with pytest.raises(BackendGoneError, match="pid 4000"):
        backend.recover()
    with pytest.raises(BackendGoneError, match="pid 4000.*ne s'arrête pas en 10 s"):
        backend.close()
    assert len(server.processes) == 1
    assert pid_path.read_text(encoding="utf-8").strip() == "4000"  # arrêté au prochain lancement


def test_reasoning_effort_remplace_enable_thinking(tmp_path, models):
    server = FakeLlamaServer()
    server.chats += [sse(content=["a"]), sse(content=["b"])]
    effort_models = [{**models[0], "tracks": ["think_on"], "reasoning_effort": "low"}]
    with make_backend(tmp_path, server, effort_models) as backend:
        chat(backend, think=True)
        chat(backend, think=False)
    on, off = server.chat_bodies()
    assert on["chat_template_kwargs"] == {"reasoning_effort": "low"}
    assert off["chat_template_kwargs"] == {"enable_thinking": False}


def test_sans_reasoning_effort_enable_thinking_inchange(tmp_path, models):
    server = FakeLlamaServer()
    server.chats.append(sse(content=["a"]))
    with make_backend(tmp_path, server, models) as backend:
        chat(backend, think=True)
    (body,) = server.chat_bodies()
    assert body["chat_template_kwargs"] == {"enable_thinking": True}


def test_capacite_thinking_du_gabarit_reasoning_effort(tmp_path, models):
    server = FakeLlamaServer()
    server.template = "{{ reasoning_effort }}"
    with make_backend(tmp_path, server, models) as backend:
        (without,) = backend.resolve_models([{**models[0], "think_off": None}])
        (with_effort,) = backend.resolve_models(
            [{**models[0], "tracks": ["think_on"], "reasoning_effort": "high"}]
        )
    assert without["capabilities"] == ["completion", "tools"]
    assert with_effort["capabilities"] == ["completion", "thinking", "tools"]


def test_reasoning_effort_sur_un_gabarit_enable_thinking_refuse_au_preflight(tmp_path, models):
    # Le gabarit par défaut du faux serveur lit enable_thinking, pas reasoning_effort : le niveau
    # ne serait jamais lu, la piste think_on est refusée au lieu de partir sans effet.
    server = FakeLlamaServer()
    effort = [{**models[0], "tracks": ["think_on"], "reasoning_effort": "high"}]
    with (
        make_backend(tmp_path, server, models) as backend,
        pytest.raises(LaunchError, match="sans capacité « thinking »"),
    ):
        backend.resolve_models(effort)
