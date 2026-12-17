"""Commande ``decide`` (story 3a) : passes Ollama, llama.cpp et Gemini, reprise, arrêts, codes de
sortie et ``status``. Serveurs, processus et service Google simulés ; aucun réseau, aucun GPU."""

from __future__ import annotations

import hashlib
import json

import httpx2
import pytest
import yaml

from slm_quality_bench.__main__ import main
from slm_quality_bench.common import memory, paths
from slm_quality_bench.common.config import ConfigError
from slm_quality_bench.common.jsonl import read_jsonl, rewrite_jsonl
from slm_quality_bench.decision import campaign as dc
from slm_quality_bench.decision import commands
from slm_quality_bench.decision.items import finalize
from slm_quality_bench.decision.schema import validate_decision
from slm_quality_bench.monitor.decision_status import decision_status

from .decision_factories import choice_question, noul_question, score_question
from .llamacpp_fake import FakeLlamaServer
from .ollama_fake import FakeModel, FakeOllama
from .systemone_fake import decision_answers

CAMPAIGN = "decision-test"
SET = "decision-fr-v1"
TAG = "kev:4b"
GGUF_BYTES = b"gguf-de-decision"
GGUF_SHA = hashlib.sha256(GGUF_BYTES).hexdigest()


def item(n, *, split="test", variant="base", cloud_ok=True, questions=None):
    base_id = f"decision/decision-fr/{n}"
    return finalize(
        {
            "schema": "qb.decision_item/1",
            "id": base_id if variant == "base" else f"{base_id}~{variant}",
            "source": "decision-fr",
            "license": "private",
            "private": True,
            "cloud_ok": cloud_ok,
            "group": f"decision-fr/{n:04d}",
            "split": split,
            "variant": variant,
            "origin": None if variant == "base" else base_id,
            "origin_question_id": None,
            "decision_type": "triage",
            "state": f"État numéro {n} ({variant}).",
            "questions": questions
            or {"q1": choice_question(), "q2": noul_question(), "q3": score_question()},
        }
    )


THREE_ITEMS = [item(1), item(2, split="calib"), item(1, variant="no_accents")]


@pytest.fixture
def bench(tmp_path, monkeypatch):
    """YAML de campagne sous ``tmp_path``, items du jeu, attente et mémoire simulées."""
    config = tmp_path / f"{CAMPAIGN}.yaml"
    real = paths.campaign_config_path
    monkeypatch.setattr(
        paths,
        "campaign_config_path",
        lambda c: config if c == CAMPAIGN else real(c),
    )
    monkeypatch.setattr(commands, "SLEEP", lambda seconds: None)
    monkeypatch.setattr(commands, "make_memory_probe", lambda: lambda: memory.Reading(ram_total=8))

    class Bench:
        sleeps: list[float] = []

        def write(self, models, items=THREE_ITEMS, **top):
            data = {
                "kind": "decision",
                "set": SET,
                "seed": 7,
                "gpu_check": {"enabled": False},
                "models": models,
                **top,
            }
            config.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
            rewrite_jsonl(dc.items_path(SET), items)

    return Bench()


def ollama_model(**extra):
    return {"id": "kev", "engine": "systemone", "backend": "ollama", "tag": TAG, **extra}


def use_ollama(monkeypatch, fake):
    monkeypatch.setattr(commands, "make_transport", lambda: httpx2.MockTransport(fake))


def lines():
    path = dc.decisions_path(CAMPAIGN)
    return read_jsonl(path) if path.exists() else []


def run(*extra):
    return main(["decide", "--campaign", CAMPAIGN, *extra])


# --- Modèles non mesurés --------------------------------------------------------------------


def test_not_measured_is_loaded_as_id_reason_pairs(bench):
    bench.write([ollama_model()])
    assert dc.load_decision_campaign(CAMPAIGN).not_measured == ()
    bench.write([ollama_model()], not_measured=[{"id": "lfm25-26b", "reason": "R"}])
    assert dc.load_decision_campaign(CAMPAIGN).not_measured == (("lfm25-26b", "R"),)
    assert dc.read_not_measured(CAMPAIGN) == (("lfm25-26b", "R"),)


@pytest.mark.parametrize(
    ("declared", "message"),
    [
        ([{"id": "x", "reason": ""}], "reason : texte non vide"),
        ([{"id": "x", "reason": "  "}], "reason : texte non vide"),
        ([{"id": "x"}], "reason : texte non vide"),
        ([{"id": "x", "reason": "R", "extra": 1}], r"clés inconnues \['extra'\]"),
        ([{"id": "x", "reason": "R"}, {"id": "x", "reason": "S"}], "identifiants en double"),
        ([{"id": "kev", "reason": "R"}], "déjà dans models"),
        ({"id": "x", "reason": "R"}, "liste de"),
    ],
)
def test_invalid_not_measured_is_refused(bench, declared, message):
    bench.write([ollama_model()], not_measured=declared)
    with pytest.raises(ConfigError, match=message):
        dc.load_decision_campaign(CAMPAIGN)


# --- Ollama ---------------------------------------------------------------------------------


def test_ollama_three_items_all_and_single_lines_memory_and_warmup(bench, monkeypatch):
    bench.write([ollama_model()])
    fake = FakeOllama(models={TAG: FakeModel(capabilities=["completion"])})
    use_ollama(monkeypatch, fake)
    assert run() == 0
    written = lines()
    keys = [line["key"] for line in written]
    prefix = f"{CAMPAIGN}|kev|gpu|"
    assert keys == [
        prefix + "decision/decision-fr/1|all",
        prefix + "decision/decision-fr/1|single:q1",
        prefix + "decision/decision-fr/1|single:q2",
        prefix + "decision/decision-fr/1|single:q3",
        prefix + "decision/decision-fr/2|all",
        prefix + "decision/decision-fr/1~no_accents|all",
    ]
    for line in written:
        validate_decision(line)
        assert line["status"] == "ok" and line["device"] == "gpu" and line["backend"] == "ollama"
        for answer in line["answers"].values():
            assert sum(answer["probabilities"].values()) == pytest.approx(1.0)
    first = written[0]["answers"]
    assert first["q1"]["probabilities"] == pytest.approx({"A": 0.6, "B": 0.2, "C": 0.2})
    assert first["q2"]["probabilities"] == pytest.approx({"true": 0.75, "false": 0.25})
    assert first["q3"]["probabilities"]["4"] == pytest.approx(0.7)
    assert set(written[1]["answers"]) == {"q1"} and written[1]["mode"] == "single"
    bodies = fake.systemone_bodies()
    assert len(bodies) == 1 + 6  # chauffe non comptée + 6 lignes
    assert [len(body["questions"]) for body in bodies] == [3, 3, 1, 1, 1, 3, 3]
    assert fake.unloads == [TAG]
    records = read_jsonl(dc.memory_path(CAMPAIGN))
    assert [(r["schema"], r["model"], r["device"]) for r in records] == [
        ("qb.decision_memory/1", "kev", "gpu")
    ]
    assert records[0]["server_version"] == "ollama-0.40.2"
    manifest = json.loads(dc.manifest_path(CAMPAIGN).read_text(encoding="utf-8"))
    assert manifest["blocking"]["models"][0]["digest"] == "d" * 64
    assert manifest["informative"]["lines_expected"] == {"kev": 6}
    status = decision_status(CAMPAIGN)
    assert (status["state"], status["lines_done"], status["lines_expected"]) == ("complete", 6, 6)
    assert status["models"] == [
        {"id": "kev", "lines_done": 6, "lines_expected": 6, "percent": 100.0}
    ]


def test_ollama_cpu_pass_launches_masked_server_and_stops_it(bench, monkeypatch):
    bench.write([ollama_model(devices=["gpu", "cpu"])], items=[item(2, split="calib")])
    system = FakeOllama(models={TAG: FakeModel(capabilities=["completion"])})
    own = FakeOllama(models={TAG: FakeModel(capabilities=["completion"])})
    launched = []

    class Proc:
        pid = 777
        code = None

        def poll(self):
            return self.code

        def terminate(self):
            self.code = 0

        def kill(self):
            self.code = -9

        def wait(self, timeout=None):
            return self.code or 0

    def factory(argv, log_path, env):
        launched.append((list(argv), env, Proc()))
        return launched[-1][2]

    def transport(request):
        return (own if request.url.port == 8555 else system)(request)

    monkeypatch.setattr(commands, "make_transport", lambda: httpx2.MockTransport(transport))
    monkeypatch.setattr(commands, "make_ollama_process_factory", lambda: factory)
    monkeypatch.setattr(commands, "make_port", lambda: 8555)
    assert run() == 0
    assert len(launched) == 1
    argv, env, proc = launched[0]
    assert argv == ["ollama", "serve"]
    assert env["CUDA_VISIBLE_DEVICES"] == "-1"
    assert env["OLLAMA_VULKAN"] == "false"
    assert env["GGML_VK_VISIBLE_DEVICES"] == "-1"
    assert env["OLLAMA_HOST"] == "127.0.0.1:8555"
    assert proc.code == 0  # arrêté en fin de passe
    assert [line["device"] for line in lines()] == ["gpu", "cpu"]
    assert len(own.systemone_bodies()) == 2 and len(system.systemone_bodies()) == 2


def test_server_501_stops_with_code_2_naming_decision_type(bench, monkeypatch):
    bench.write([ollama_model()])
    fake = FakeOllama(
        models={TAG: FakeModel(capabilities=["completion"])},
        systemone_responder=lambda body, f: httpx2.Response(501, json={"error": "no decision"}),
    )
    use_ollama(monkeypatch, fake)
    assert run() == 2
    assert lines() == []
    log = dc.log_path(CAMPAIGN).read_text(encoding="utf-8")
    assert "decision.type" in log
    assert len(fake.systemone_bodies()) == 1  # la chauffe seule


def test_interrupted_campaign_resumes_without_duplicate_keys(bench, monkeypatch):
    bench.write([ollama_model()])
    fake = FakeOllama(models={TAG: FakeModel(capabilities=["completion"])})
    stop = dc.stop_path(CAMPAIGN)

    def on_request(path, body):
        if path == "/v1/systemone" and len(fake.systemone_bodies()) == 3:
            stop.write_text("", encoding="utf-8")  # STOP pendant la 2e ligne

    fake.on_request = on_request
    use_ollama(monkeypatch, fake)
    assert run() == 0
    assert len(lines()) == 2  # la ligne en cours est écrite, puis arrêt entre deux lignes
    assert not stop.exists()
    fake.on_request = None
    assert run() == 0
    keys = [line["key"] for line in lines()]
    assert len(keys) == 6 and len(set(keys)) == 6
    assert len({line["manifest"] for line in lines()}) == 1


def test_changed_campaign_refuses_resume_before_any_line(bench, monkeypatch):
    bench.write([ollama_model()])
    fake = FakeOllama(models={TAG: FakeModel(capabilities=["completion"])})
    use_ollama(monkeypatch, fake)
    assert run() == 0
    bench.write([ollama_model()], seed=8)
    before = len(fake.systemone_bodies())
    assert run() == 1
    assert len(fake.systemone_bodies()) == before
    assert "blocking.seed" in dc.log_path(CAMPAIGN).read_text(encoding="utf-8")


def test_error_lines_above_one_percent_stop_the_model(bench, monkeypatch):
    bench.write([ollama_model()])
    fake = FakeOllama(
        models={TAG: FakeModel(capabilities=["completion"])},
        systemone_responder=lambda body, f: {"answers": {}},  # illisible
    )
    use_ollama(monkeypatch, fake)
    assert run() == 1
    written = lines()
    assert [line["status"] for line in written] == ["error"]
    assert written[0]["error"].startswith("réponse illisible")
    assert written[0]["answers"] == {}


# --- llama.cpp ------------------------------------------------------------------------------


def llama_model(tmp_path, **extra):
    gguf = tmp_path / "kev.gguf"
    gguf.write_bytes(GGUF_BYTES)
    return {
        "id": "kev-q4",
        "engine": "systemone",
        "backend": "llamacpp",
        "gguf": str(gguf),
        "weights_sha256": GGUF_SHA,
        "binary": "llama-server-fake",
        "build": "b13097",
        "devices": ["gpu", "cpu"],
        **extra,
    }


def use_llama(monkeypatch, server):
    monkeypatch.setattr(commands, "make_transport", lambda: server.transport)
    monkeypatch.setattr(commands, "make_process_factory", lambda: server.process_factory)
    monkeypatch.setattr(commands, "make_port", lambda: 8099)


def test_llamacpp_gpu_then_cpu_two_launches_second_without_gpu(bench, monkeypatch, tmp_path):
    bench.write([llama_model(tmp_path)], items=[item(2, split="calib")])
    server = FakeLlamaServer()
    use_llama(monkeypatch, server)
    assert run() == 0
    assert len(server.processes) == 2
    gpu_argv, cpu_argv = server.processes[0].argv, server.processes[1].argv
    assert gpu_argv[gpu_argv.index("-ngl") + 1] == "99" and "--device" not in gpu_argv
    assert cpu_argv[cpu_argv.index("-ngl") + 1] == "0"
    assert cpu_argv[cpu_argv.index("--device") + 1] == "none"
    assert cpu_argv[cpu_argv.index("-c") + 1] == "8192"
    assert all(process.terminated for process in server.processes)
    assert [(line["device"], line["status"]) for line in lines()] == [("gpu", "ok"), ("cpu", "ok")]
    assert not (dc.decision_dir(CAMPAIGN) / "llamacpp.pid").exists()
    memories = read_jsonl(dc.memory_path(CAMPAIGN))
    assert [(r["device"], r["server_version"]) for r in memories] == [
        ("gpu", "llamacpp-b13097-99cb21352"),
        ("cpu", "llamacpp-b13097-99cb21352"),
    ]


def test_llamacpp_server_stopped_even_when_it_dies_mid_pass(bench, monkeypatch, tmp_path):
    bench.write([llama_model(tmp_path)], items=[item(2, split="calib"), item(3, split="calib")])
    server = FakeLlamaServer()

    def scenario(srv, request):
        if "--device" in srv.processes[-1].argv and len(srv.systemone_bodies()) >= 6:
            srv.processes[-1].die()
            raise httpx2.ConnectError("connexion coupée", request=request)
        return decision_answers(json.loads(request.content))

    server.systemone = [scenario] * 20
    use_llama(monkeypatch, server)
    assert run() == 1
    assert len(server.processes) == 2
    assert all(process.poll() is not None for process in server.processes)
    assert [line["device"] for line in lines()] == ["gpu", "gpu", "cpu"]
    assert not (dc.decision_dir(CAMPAIGN) / "llamacpp.pid").exists()


def test_llamacpp_wrong_weights_refused_with_code_2_before_launch(bench, monkeypatch, tmp_path):
    bench.write([llama_model(tmp_path, weights_sha256="0" * 64)])
    server = FakeLlamaServer()
    use_llama(monkeypatch, server)
    assert run() == 2
    assert server.processes == [] and lines() == []


# --- Gemini ---------------------------------------------------------------------------------


def gemini_model(**extra):
    return {
        "id": "gem",
        "engine": "systemone",
        "backend": "gemini",
        "model": "gemini-decision-2",
        "api_key_env": "QB_TEST_GEMINI_KEY",
        "prices": {"input_per_mtok": 0.1, "output_per_mtok": 0.4},
        "max_cost_usd": 1.0,
        "retry_wait_s": 3,
        **extra,
    }


class Google:
    def __init__(self, respond=None):
        self.bodies: list[dict] = []
        self.respond = respond

    def __call__(self, request):
        body = json.loads(request.content)
        self.bodies.append(body)
        if self.respond is not None:
            outcome = self.respond(body, len(self.bodies))
            if outcome is not None:
                return outcome
        answers = decision_answers({**body, "state": body["input"]}, model="gemini-2-preview")
        answers["usage"] = {"total_input_tokens": 100, "total_output_tokens": 4}
        return httpx2.Response(200, json=answers)


def use_google(monkeypatch, google):
    monkeypatch.setenv("QB_TEST_GEMINI_KEY", "cle")
    monkeypatch.setattr(commands, "make_hosted_transport", lambda: httpx2.MockTransport(google))


def test_gemini_sends_only_cloud_ok_items_and_counts_exclusion(bench, monkeypatch):
    items = [item(1), item(2, split="calib", cloud_ok=False)]
    bench.write([gemini_model()], items=items)
    google = Google()
    use_google(monkeypatch, google)
    assert run() == 0
    assert all(body["input"] != items[1]["state"] for body in google.bodies)
    manifest = json.loads(dc.manifest_path(CAMPAIGN).read_text(encoding="utf-8"))
    assert manifest["blocking"]["cloud_filter"] == {"gem": {"items": 1, "excluded": 1}}
    models = [line["model"] for line in lines()]
    # Rejeu de début, 1 ligne all + 3 single, rejeu de fin (lignes à part).
    assert models == ["gem-replay-start", "gem", "gem", "gem", "gem", "gem-replay-end"]
    assert {line["device"] for line in lines()} == {"cloud"}
    assert all(line["model_reported"] == "gemini-2-preview" for line in lines())
    assert all(line["cost_usd"] == pytest.approx(0.0000116) for line in lines())
    assert not paths.machine_lock_path().exists()  # Gemini seul : pas de machine.lock


def test_gemini_safety_block_is_a_blocked_line_and_campaign_continues(bench, monkeypatch):
    bench.write([gemini_model()], items=[item(2, split="calib"), item(3, split="calib")])
    blocked = item(2, split="calib")["state"]

    def respond(body, n):
        if body["input"] == blocked:
            return httpx2.Response(400, json={"error": {"code": "safety"}})
        return None

    use_google(monkeypatch, Google(respond))
    assert run() == 0
    main_lines = [line for line in lines() if line["model"] == "gem"]
    assert [(line["item_id"], line["status"]) for line in main_lines] == [
        ("decision/decision-fr/2", "blocked"),
        ("decision/decision-fr/3", "ok"),
    ]
    assert main_lines[0]["answers"] == {} and main_lines[0]["error"].endswith("safety")


def test_gemini_cost_cap_stops_before_next_send_and_logs_cost(bench, monkeypatch):
    # Un token par 1 000 caractères à 1 $ le token : chaque envoi est estimé à 1 $, et l'usage
    # annonce 1 token d'entrée, soit 1 $ dépensé ; plafond 1,5 $ : le second envoi n'a pas lieu.
    model = gemini_model(
        prices={"input_per_mtok": 1_000_000, "output_per_mtok": 0},
        chars_per_token=1000,
        max_cost_usd=1.5,
    )
    bench.write(
        [model], items=[item(2, split="calib"), item(3, split="calib")], replay={"count": 0}
    )

    def respond(body, n):
        reply = decision_answers({**body, "state": body["input"]})
        reply["usage"] = {"total_input_tokens": 1, "total_output_tokens": 0}
        return httpx2.Response(200, json=reply)

    google = Google(respond)
    use_google(monkeypatch, google)
    assert run() == 1
    assert len(google.bodies) == 1
    assert [line["cost_usd"] for line in lines()] == [1.0]
    log = dc.log_path(CAMPAIGN).read_text(encoding="utf-8")
    assert "plafond de 1.5000 $ atteint" in log
    assert "coût cumulé 1.000000 $" in log


def test_gemini_429_twice_then_200_with_configured_wait(bench, monkeypatch):
    bench.write([gemini_model()], items=[item(2, split="calib")], replay={"count": 0})
    sleeps: list[float] = []
    monkeypatch.setattr(commands, "SLEEP", sleeps.append)

    def respond(body, n):
        return httpx2.Response(429, json={}) if n <= 2 else None

    google = Google(respond)
    use_google(monkeypatch, google)
    assert run() == 0
    assert len(google.bodies) == 3 and sleeps == [3, 3]
    assert [line["status"] for line in lines()] == ["ok"]


def test_gemini_exhausted_attempts_stop_with_code_1_without_error_lines(bench, monkeypatch):
    bench.write(
        [gemini_model(max_attempts=2)],
        items=[item(2, split="calib"), item(3, split="calib")],
        replay={"count": 0},
    )
    google = Google(lambda body, n: httpx2.Response(503, json={}))
    use_google(monkeypatch, google)
    assert run() == 1
    assert len(google.bodies) == 2
    assert lines() == []


def test_gemini_missing_api_key_is_code_2(bench, monkeypatch):
    bench.write([gemini_model()])
    monkeypatch.delenv("QB_TEST_GEMINI_KEY", raising=False)
    assert run() == 2
    assert not dc.decision_dir(CAMPAIGN).exists()


# --- Configuration et status ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("model", "message"),
    [
        ({"engine": "vllm"}, "engine"),
        ({"backend": "vllm"}, "backend"),
        ({"devices": ["npu"]}, "devices"),
        ({"id": "kev-replay-end"}, "suffixe réservé"),
        ({"tag": None, "gguf": "x"}, "clés inconnues"),
    ],
)
def test_invalid_campaign_is_code_2(bench, monkeypatch, model, message):
    bench.write([ollama_model(**model)])
    with pytest.raises(Exception, match=message):
        dc.load_decision_campaign(CAMPAIGN)
    assert run() == 2


def test_status_of_a_decision_campaign_not_started(bench, capsys):
    bench.write([ollama_model()])
    assert main(["status", "--campaign", CAMPAIGN, "--json"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["schema"] == "qb.decision_status/1"
    assert (status["state"], status["lines_done"], status["lines_expected"]) == (
        "not_started",
        0,
        None,
    )
    assert main(["status", "--campaign", CAMPAIGN]) == 0
    assert "Campagne de décision decision-test : 0 / ? lignes" in capsys.readouterr().out
    assert not dc.decision_dir(CAMPAIGN).exists()  # lecture seule


# --- Revue, passe 1 -------------------------------------------------------------------------


def test_missing_llama_server_binary_is_code_2_without_line(bench, monkeypatch, tmp_path):
    bench.write([llama_model(tmp_path)], items=[item(2, split="calib")])
    server = FakeLlamaServer()
    use_llama(monkeypatch, server)

    def missing(argv, log_path):
        raise FileNotFoundError(2, "Le fichier spécifié est introuvable", argv[0])

    monkeypatch.setattr(commands, "make_process_factory", lambda: missing)
    assert run() == 2
    assert lines() == []
    assert not (dc.decision_dir(CAMPAIGN) / "llamacpp.pid").exists()
    log = dc.log_path(CAMPAIGN).read_text(encoding="utf-8")
    assert "llama-server-fake introuvable ou non exécutable" in log


def test_missing_ollama_binary_for_cpu_pass_is_code_2_after_gpu_lines(bench, monkeypatch):
    bench.write([ollama_model(devices=["gpu", "cpu"])], items=[item(2, split="calib")])
    use_ollama(monkeypatch, FakeOllama(models={TAG: FakeModel(capabilities=["completion"])}))

    def missing(argv, log_path, env):
        raise FileNotFoundError(2, "Le fichier spécifié est introuvable", argv[0])

    monkeypatch.setattr(commands, "make_ollama_process_factory", lambda: missing)
    monkeypatch.setattr(commands, "make_port", lambda: 8555)
    assert run() == 2
    assert [(line["device"], line["status"]) for line in lines()] == [("gpu", "ok")]
    assert "ollama introuvable ou non exécutable" in dc.log_path(CAMPAIGN).read_text(
        encoding="utf-8"
    )


def test_ollama_cpu_server_env_drops_api_keys_and_tokens(bench, monkeypatch):
    bench.write([ollama_model(), gemini_model()])
    monkeypatch.setenv("QB_TEST_GEMINI_KEY", "cle")
    monkeypatch.setenv("HF_TOKEN", "jeton")
    monkeypatch.setenv("OPENAI_API_KEY", "cle2")
    monkeypatch.setenv("QB_ORDINAIRE", "garde")
    env = commands.child_env(dc.load_decision_campaign(CAMPAIGN))
    assert "QB_TEST_GEMINI_KEY" not in env and "HF_TOKEN" not in env
    assert "OPENAI_API_KEY" not in env
    assert env["QB_ORDINAIRE"] == "garde"


def test_gemini_alone_resumes_without_ollama_once_manifest_exists(bench, monkeypatch):
    bench.write(
        [ollama_model(), gemini_model()], items=[item(2, split="calib")], replay={"count": 0}
    )
    use_ollama(monkeypatch, FakeOllama(models={TAG: FakeModel(capabilities=["completion"])}))
    assert run("--model", "kev") == 0

    def unreachable(request):
        raise httpx2.ConnectError("Ollama arrêté", request=request)

    monkeypatch.setattr(commands, "make_transport", lambda: httpx2.MockTransport(unreachable))
    google = Google()
    use_google(monkeypatch, google)
    assert run("--model", "gem") == 0
    assert len(google.bodies) == 1
    assert [line["model"] for line in lines()] == ["kev", "gem"]


def test_gemini_alone_first_launch_still_needs_ollama_for_the_manifest(bench, monkeypatch):
    bench.write([ollama_model(), gemini_model()], items=[item(2, split="calib")])

    def unreachable(request):
        raise httpx2.ConnectError("Ollama arrêté", request=request)

    monkeypatch.setattr(commands, "make_transport", lambda: httpx2.MockTransport(unreachable))
    use_google(monkeypatch, Google())
    assert run("--model", "gem") == 1
    assert lines() == []
