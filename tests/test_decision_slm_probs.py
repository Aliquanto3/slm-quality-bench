"""Story 3b : probabilités d'options des SLM (``engine: slm_probs``). Lecture des jetons, prompt,
clients Ollama et llama.cpp (``option_logprobs``), passes de ``decide`` et sonde ``--probe``.
Faux serveurs : aucun réseau, aucun modèle, aucun GPU."""

from __future__ import annotations

import itertools
import json
import math

import httpx2
import pytest

from slm_quality_bench.common.backend import (
    BackendCapabilityError,
    BackendError,
    BackendRequestError,
    read_top_logprobs,
)
from slm_quality_bench.common.jsonl import read_jsonl
from slm_quality_bench.decision import campaign as dc
from slm_quality_bench.decision import commands, slm_probs
from slm_quality_bench.decision.schema import validate_decision
from slm_quality_bench.llamacpp.client import SystemOneClient
from slm_quality_bench.ollama.client import OllamaUnavailableError

from .decision_factories import choice_question, noul_question, score_question
from .llamacpp_fake import FakeLlamaServer
from .ollama_fake import FakeModel, FakeOllama
from .systemone_fake import DEFAULT_TOP_LOGPROBS
from .test_decision_engine_command import (  # noqa: F401  (``bench`` : fixture partagée)
    CAMPAIGN,
    bench,
    item,
    lines,
    llama_model,
    ollama_model,
    run,
    use_llama,
    use_ollama,
)

REGISTERED_TAG = "granite4:350m"
LLAMA_TAG = "llamacpp/gemma4-e4b-it-qat:q4_0"
A, B = math.exp(-0.1), math.exp(-2.4)  # 0,9048374… et 0,0907179…
MASS = 0.995555371325372  # A + B
PREFIX = (
    "Tu aides à prendre une décision. Lis l'état ci-dessous, puis réponds à la question posée "
    "à la fin.\n\nÉtat :\n"
)
TOKENS = [(" A", -0.1), (" B", -2.4), ("Le", -3.0)]


def slm_model(**extra):
    return ollama_model(engine="slm_probs", tag=REGISTERED_TAG, **extra)


def fake_ollama(**kwargs):
    return FakeOllama(models={REGISTERED_TAG: FakeModel(capabilities=["completion"])}, **kwargs)


def slm_llama(tmp_path, **extra):
    return llama_model(tmp_path, **{"engine": "slm_probs", "tag": LLAMA_TAG, **extra})


# --- Lecture des jetons ---------------------------------------------------------------------


def test_default_fake_tokens_are_the_acceptance_example():
    assert DEFAULT_TOP_LOGPROBS == TOKENS


def test_choice_of_three_options_reads_a_and_b_and_gives_the_rest_to_c():
    probabilities, label_mass = slm_probs.read_probabilities(choice_question(3), TOKENS)
    assert label_mass == pytest.approx(0.995555371325372)
    assert probabilities == pytest.approx(
        {"A": 0.9048374180359595, "B": 0.09071795328941251, "C": 0.004444628674628026}
    )
    assert sum(probabilities.values()) == pytest.approx(1.0)


def test_noul_is_renormalised_on_the_two_options():
    probabilities, label_mass = slm_probs.read_probabilities(noul_question(), TOKENS)
    assert probabilities == pytest.approx(
        {"true": 0.9088770389851439, "false": 0.09112296101485615}
    )
    assert label_mass == pytest.approx(0.995555371325372)


def test_score_takes_letters_by_level_rank_and_shares_the_rest_between_absent_levels():
    probabilities, label_mass = slm_probs.read_probabilities(score_question(4), TOKENS)
    assert probabilities == pytest.approx(
        {
            "1": 0.9048374180359595,
            "2": 0.09071795328941251,
            "3": 0.002222314337314013,
            "4": 0.002222314337314013,
        }
    )
    assert label_mass == pytest.approx(0.995555371325372)


def test_tokens_are_normalised_and_summed_per_key():
    top = [
        (" A", math.log(0.3)),
        ("A", math.log(0.2)),
        ("▁A", math.log(0.1)),  # ▁A : SentencePiece
        ("ĠB", math.log(0.25)),  # ĠB : BPE d'octets
        ("\nC", math.log(0.05)),
    ]
    probabilities, label_mass = slm_probs.read_probabilities(choice_question(3), top)
    assert label_mass == pytest.approx(0.9)
    # Toutes les lettres sont présentes : aucune répartition, seulement la renormalisation.
    assert probabilities == pytest.approx({"A": 0.6 / 0.9, "B": 0.25 / 0.9, "C": 0.05 / 0.9})


def test_no_option_token_gives_equal_shares_and_a_null_label_mass():
    probabilities, label_mass = slm_probs.read_probabilities(
        choice_question(4), [("Le", -0.2), ("La", -1.0), ("A)", -2.0)]
    )
    assert label_mass == 0.0
    assert probabilities == pytest.approx({"A": 0.25, "B": 0.25, "C": 0.25, "D": 0.25})


def test_a_letter_beyond_the_options_is_ignored():
    probabilities, label_mass = slm_probs.read_probabilities(
        choice_question(2), [(" A", math.log(0.5)), (" Z", math.log(0.4)), (" C", math.log(0.1))]
    )
    assert label_mass == pytest.approx(0.5)
    assert probabilities == pytest.approx({"A": 0.5, "B": 0.5})  # B absent : reçoit 1 - 0,5


def test_label_mass_never_exceeds_one():
    _, label_mass = slm_probs.read_probabilities(
        choice_question(2), [(" A", 0.0), ("A", 0.0), (" B", -0.5)]
    )
    assert label_mass == 1.0


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        (None, "aucun top_logprobs"),
        ([], "aucun top_logprobs"),
        ("A", "aucun top_logprobs"),
        ([{"logprob": -1.0}], "forme inattendue"),
        ([{"token": "A", "logprob": "x"}], "forme inattendue"),
        ([{"token": "A", "logprob": True}], "forme inattendue"),
        ([{"token": "A", "logprob": float("nan")}], "forme inattendue"),
        ([{"token": "A", "logprob": 800.0}], "forme inattendue"),  # exp déborderait
        ([{"token": "A", "logprob": float("inf")}], "forme inattendue"),
        ([{"token": "A", "logprob": 0.01}], "forme inattendue"),
        (["A"], "forme inattendue"),
    ],
)
def test_malformed_top_logprobs_name_logprobs(raw, message):
    with pytest.raises(BackendCapabilityError, match=message) as caught:
        read_top_logprobs(raw, "/x")
    assert "logprobs" in str(caught.value)


def test_capability_error_is_a_bench_error_not_a_model_failure():
    assert issubclass(BackendCapabilityError, BackendError)
    assert not issubclass(BackendCapabilityError, BackendRequestError)


# --- Prompt ---------------------------------------------------------------------------------


def test_prompt_of_each_question_type_is_written_in_full():
    questions = {
        "q1": {
            "type": "choice",
            "instructions": "Quelle catégorie ?",
            "options": [
                {"key": "A", "label": "Facture"},
                {"key": "B", "label": "Relance", "description": "Rappel d'un impayé"},
            ],
            "answer": "A",
        },
        "q2": noul_question(),
        "q3": score_question(3),
    }
    state = {"state": "L'état {options} reste intact.", "questions": questions}
    prefix = PREFIX + "L'état {options} reste intact.\n"
    tail = "\n\nRéponds par la seule lettre de l'option."
    assert slm_probs.build_messages(state, "q1") == [
        {
            "role": "user",
            "content": prefix
            + "Quelle catégorie ?\n\nA) Facture\nB) Relance — Rappel d'un impayé"
            + tail,
        }
    ]
    assert slm_probs.build_messages(state, "q2")[0]["content"] == (
        prefix + "L'état est-il urgent ?\n\nA) Oui\nB) Non" + tail
    )
    assert slm_probs.build_messages(state, "q3")[0]["content"] == (
        prefix
        + "Noter l'état.\n\nA) Niveau énergique 0\nB) Niveau énergique 1\nC) Niveau énergique 2"
        + tail
    )


def test_prompt_hash_pins_the_versioned_prompt():
    assert slm_probs.prompt_hash() == (
        "8ebc0b73398ecb759c93907388eb64fb85b08632d6418f770a3b2a426eea7072"
    )


def test_prefix_is_identical_for_every_question_of_an_item():
    one = item(5)
    prefix = slm_probs.prefix_text(one)
    assert prefix == PREFIX + "État numéro 5 (base).\n"
    for qid in one["questions"]:
        assert slm_probs.build_messages(one, qid)[0]["content"].startswith(prefix)


# --- Clients --------------------------------------------------------------------------------


def test_ollama_request_body_is_one_token_without_thinking_with_logprobs():
    fake = fake_ollama()
    client = fake.client()
    top = client.option_logprobs(REGISTERED_TAG, [{"role": "user", "content": "Q ?"}])
    assert top == TOKENS
    assert fake.option_bodies() == [
        {
            "model": REGISTERED_TAG,
            "messages": [{"role": "user", "content": "Q ?"}],
            "stream": False,
            "think": False,
            "logprobs": True,
            "top_logprobs": 20,
            "options": {"seed": 0, "temperature": 0, "num_ctx": 8192, "num_predict": 1},
        }
    ]
    assert fake.chats() == [] and fake.warmups() == []


def test_ollama_without_logprobs_field_raises_a_capability_error():
    client = fake_ollama(logprobs=False).client()
    with pytest.raises(BackendCapabilityError, match="logprobs"):
        client.option_logprobs(REGISTERED_TAG, [{"role": "user", "content": "Q ?"}])


def test_ollama_logprobs_without_top_logprobs_raise_a_capability_error():
    fake = fake_ollama()
    fake.option_responder = lambda body, f: httpx2.Response(
        200, json={"logprobs": [{"token": "A", "logprob": -0.1}]}
    )
    with pytest.raises(BackendCapabilityError, match="top_logprobs"):
        fake.client().option_logprobs(REGISTERED_TAG, [{"role": "user", "content": "Q"}])


@pytest.mark.parametrize("top", [0, 21, True, 2.5])
def test_top_logprobs_out_of_range_is_refused_before_any_request(top):
    fake = fake_ollama()
    with pytest.raises(ValueError, match="top_logprobs"):
        fake.client().option_logprobs(REGISTERED_TAG, [{"role": "user", "content": "Q"}], top)
    assert fake.requests == []


def test_ollama_server_error_is_a_panne_not_a_capability_error():
    fake = fake_ollama()
    fake.option_responder = lambda body, f: httpx2.Response(500, json={"error": "boom"})
    with pytest.raises(OllamaUnavailableError):
        fake.client().option_logprobs(REGISTERED_TAG, [{"role": "user", "content": "Q"}])


def test_llamacpp_uses_apply_template_then_completion(tmp_path):
    server = FakeLlamaServer()
    server.process_factory(["llama-server", "-m", "x.gguf", "-c", "8192"], tmp_path / "log.txt")
    client = SystemOneClient("http://127.0.0.1:8099", transport=server.transport)
    messages = [{"role": "user", "content": "Q ?"}]
    assert client.option_logprobs("kev-q4", messages) == TOKENS
    assert server.apply_template_bodies() == [
        {"messages": messages, "chat_template_kwargs": {"enable_thinking": False}}
    ]
    assert server.completion_bodies() == [
        {
            "prompt": "<|user|>Q ?<|assistant|>",
            "stream": False,
            "n_predict": 1,
            "n_probs": 20,
            "temperature": 0,
            "cache_prompt": True,
        }
    ]


def test_llamacpp_without_completion_probabilities_raises_a_capability_error(tmp_path):
    server = FakeLlamaServer()
    server.completion_probs = False
    server.process_factory(["llama-server", "-m", "x.gguf", "-c", "8192"], tmp_path / "log.txt")
    client = SystemOneClient("http://127.0.0.1:8099", transport=server.transport)
    with pytest.raises(BackendCapabilityError, match="completion_probabilities"):
        client.option_logprobs("kev-q4", [{"role": "user", "content": "Q"}])


# --- Campagne et décision -------------------------------------------------------------------


def test_slm_probs_model_outside_the_registry_is_refused_with_code_2(bench, monkeypatch):
    bench.write([ollama_model(engine="slm_probs", tag="inconnu:1b")])
    fake = fake_ollama()
    use_ollama(monkeypatch, fake)
    with pytest.raises(Exception, match="absent du registre"):
        dc.load_decision_campaign(CAMPAIGN)
    assert run() == 2
    assert fake.requests == [] and not dc.decision_dir(CAMPAIGN).exists()


def test_slm_probs_needs_a_tag_and_a_local_backend(bench):
    bench.write([ollama_model(engine="slm_probs", tag=None)])
    with pytest.raises(Exception, match="tag"):
        dc.load_decision_campaign(CAMPAIGN)
    bench.write(
        [
            {
                "id": "g",
                "engine": "slm_probs",
                "backend": "gemini",
                "tag": REGISTERED_TAG,
                "model": "m",
                "api_key_env": "K",
                "prices": {"input_per_mtok": 1, "output_per_mtok": 1},
                "max_cost_usd": 1,
            }
        ]
    )
    with pytest.raises(Exception, match="modèles locaux"):
        dc.load_decision_campaign(CAMPAIGN)


def test_llamacpp_slm_probs_without_registry_tag_is_refused(bench, tmp_path):
    model = slm_llama(tmp_path)
    del model["tag"]
    bench.write([model])
    with pytest.raises(Exception, match="tag"):
        dc.load_decision_campaign(CAMPAIGN)
    bench.write([slm_llama(tmp_path, tag="llamacpp/absent:q4_0")])
    with pytest.raises(Exception, match="absent du registre"):
        dc.load_decision_campaign(CAMPAIGN)


def test_ollama_slm_campaign_writes_probability_lines_and_a_manifest(bench, monkeypatch):
    bench.write([slm_model()])
    fake = fake_ollama()
    use_ollama(monkeypatch, fake)
    assert run() == 0
    written = lines()
    assert len(written) == 6
    for line in written:
        validate_decision(line)
        assert (line["engine"], line["backend"], line["status"]) == ("slm_probs", "ollama", "ok")
        assert line["tokens"] == {"input": None} and line["model_reported"] is None
    first = written[0]["answers"]
    assert first["q1"]["probabilities"] == pytest.approx(
        {"A": 0.9048374180359595, "B": 0.09071795328941251, "C": 0.004444628674628026}
    )
    assert first["q2"]["probabilities"] == pytest.approx(
        {"true": 0.9088770389851439, "false": 0.09112296101485615}
    )
    assert first["q3"]["probabilities"] == pytest.approx(
        {"1": A, "2": B, "3": 0.002222314337314013, "4": 0.002222314337314013}
    )
    assert [a["label_mass"] for a in first.values()] == pytest.approx([MASS] * 3)
    assert set(written[1]["answers"]) == {"q1"} and written[1]["mode"] == "single"
    # chauffe (1) + 3 + 3 (single) + 3 + 3 questions : un seul jeton par appel, jamais de systemone
    assert len(fake.option_bodies()) == 13 and fake.systemone_bodies() == []
    assert fake.unloads == [REGISTERED_TAG]
    assert read_jsonl(dc.memory_path(CAMPAIGN))[0]["device"] == "gpu"
    manifest = json.loads(dc.manifest_path(CAMPAIGN).read_text(encoding="utf-8"))
    entry = manifest["blocking"]["models"][0]
    assert {k: entry[k] for k in ("id", "engine", "backend", "tag")} == {
        "id": "kev",
        "engine": "slm_probs",
        "backend": "ollama",
        "tag": REGISTERED_TAG,
    }
    assert entry["digest"] == "d" * 64
    assert manifest["blocking"]["slm_prompt_hash"] == slm_probs.prompt_hash()


def test_systemone_campaign_manifest_has_no_prompt_hash(bench, monkeypatch):
    bench.write([ollama_model()], items=[item(2, split="calib")])
    use_ollama(monkeypatch, FakeOllama(models={"kev:4b": FakeModel(capabilities=["completion"])}))
    assert run() == 0
    blocking = json.loads(dc.manifest_path(CAMPAIGN).read_text(encoding="utf-8"))["blocking"]
    assert "slm_prompt_hash" not in blocking
    assert blocking["models"][0]["tag"] == "kev:4b"


def test_mode_all_makes_one_call_per_question_with_the_same_prefix(bench, monkeypatch):
    two = {"q1": choice_question(3), "q2": noul_question()}
    bench.write([slm_model()], items=[item(2, split="calib", questions=two)])
    fake = fake_ollama()
    use_ollama(monkeypatch, fake)
    assert run() == 0
    bodies = fake.option_bodies()
    assert len(bodies) == 1 + 2  # chauffe, puis un appel par question
    first, second = (body["messages"][0]["content"] for body in bodies[1:])
    prefix = PREFIX + "État numéro 2 (base).\n"
    assert first.encode().startswith(prefix.encode())
    assert second.encode().startswith(prefix.encode())
    assert first[len(prefix) :].startswith("Choisir la meilleure réponse.\n\nA) Libellé élu 0")
    assert second[len(prefix) :].startswith("L'état est-il urgent ?\n\nA) Oui\nB) Non")
    assert [line["mode"] for line in lines()] == ["all"]


def test_all_line_duration_is_the_sum_of_its_calls(bench, monkeypatch):
    bench.write([slm_model()], items=[item(1)])
    use_ollama(monkeypatch, fake_ollama())
    ticks = itertools.count(step=0.5)
    monkeypatch.setattr(commands, "CLOCK", lambda: next(ticks))
    assert run() == 0
    by_mode = {line["key"].rsplit("|", 1)[1]: line["wall_s"] for line in lines()}
    assert by_mode == {"all": 1.5, "single:q1": 0.5, "single:q2": 0.5, "single:q3": 0.5}


def test_response_without_logprobs_stops_with_code_2_and_writes_no_line(bench, monkeypatch, capsys):
    bench.write([slm_model()])
    fake = fake_ollama(logprobs=False)
    use_ollama(monkeypatch, fake)
    assert run() == 2
    assert lines() == []
    log = dc.log_path(CAMPAIGN).read_text(encoding="utf-8")
    assert "Lancement refusé : modèle kev" in log and "logprobs" in log
    assert len(fake.option_bodies()) == 1  # la chauffe seule : pas de ligne tentée


def test_logprobs_lost_mid_pass_stops_with_code_2_without_an_ok_line(bench, monkeypatch):
    bench.write([slm_model()], items=[item(2, split="calib"), item(3, split="calib")])
    fake = fake_ollama()
    served = []

    def responder(body, f):
        served.append(body)
        if len(served) > 4:  # chauffe + 3 questions du premier item, puis plus de logprobs
            return httpx2.Response(200, json={"message": {"role": "assistant", "content": "A"}})
        return TOKENS

    fake.option_responder = responder
    use_ollama(monkeypatch, fake)
    assert run() == 2
    assert [line["item_id"] for line in lines()] == ["decision/decision-fr/2"]
    assert "logprobs" in dc.log_path(CAMPAIGN).read_text(encoding="utf-8")


def test_context_refusal_is_a_context_exceeded_line(bench, monkeypatch):
    bench.write([slm_model()], items=[item(2, split="calib")])
    fake = fake_ollama()
    refusal = (
        "request (9000 tokens) exceeds the available context size (8192 tokens), "
        "try increasing it"
    )
    answers = iter([TOKENS, httpx2.Response(400, json={"error": refusal})])
    fake.option_responder = lambda body, f: next(answers)
    use_ollama(monkeypatch, fake)
    assert run() == 0
    (line,) = lines()
    assert line["status"] == "context_exceeded" and line["answers"] == {}
    assert "9000 tokens" in line["error"]


def test_server_down_stops_the_model_with_code_1_and_no_line(bench, monkeypatch):
    bench.write([slm_model()], items=[item(2, split="calib")])
    fake = fake_ollama()
    answers = iter([TOKENS, httpx2.Response(500, json={"error": "boom"})])
    fake.option_responder = lambda body, f: next(answers)
    use_ollama(monkeypatch, fake)
    assert run() == 1
    assert lines() == []


def test_llamacpp_gpu_then_cpu_passes_read_completion_probabilities(bench, monkeypatch, tmp_path):
    bench.write([slm_llama(tmp_path)], items=[item(2, split="calib")])
    server = FakeLlamaServer()
    use_llama(monkeypatch, server)
    assert run() == 0
    assert len(server.processes) == 2
    cpu_argv = server.processes[1].argv
    assert cpu_argv[cpu_argv.index("-ngl") + 1] == "0"
    assert cpu_argv[cpu_argv.index("--device") + 1] == "none"
    assert all(process.terminated for process in server.processes)
    # par passe : chauffe + 3 questions
    assert len(server.completion_bodies()) == 8 and server.systemone_bodies() == []
    written = lines()
    assert [(line["engine"], line["backend"], line["device"]) for line in written] == [
        ("slm_probs", "llamacpp", "gpu"),
        ("slm_probs", "llamacpp", "cpu"),
    ]
    assert written[0]["answers"]["q1"]["probabilities"] == pytest.approx(
        {"A": 0.9048374180359595, "B": 0.09071795328941251, "C": 0.004444628674628026}
    )
    entry = json.loads(dc.manifest_path(CAMPAIGN).read_text(encoding="utf-8"))["blocking"][
        "models"
    ][0]
    assert {k: entry[k] for k in ("id", "engine", "backend", "tag")} == {
        "id": "kev-q4",
        "engine": "slm_probs",
        "backend": "llamacpp",
        "tag": LLAMA_TAG,
    }


def test_llamacpp_without_completion_probabilities_is_code_2_and_stops_the_server(
    bench, monkeypatch, tmp_path
):
    bench.write([slm_llama(tmp_path)], items=[item(2, split="calib")])
    server = FakeLlamaServer()
    server.completion_probs = False
    use_llama(monkeypatch, server)
    assert run() == 2
    assert lines() == []
    assert all(process.terminated for process in server.processes)
    assert "logprobs" in dc.log_path(CAMPAIGN).read_text(encoding="utf-8")


# --- Sonde ----------------------------------------------------------------------------------


def test_probe_reports_logprobs_mass_and_duration_and_writes_nothing(bench, monkeypatch, capsys):
    bench.write([slm_model()])
    fake = fake_ollama()
    use_ollama(monkeypatch, fake)
    ticks = itertools.count(step=0.25)
    monkeypatch.setattr(commands, "CLOCK", lambda: next(ticks))
    assert run("--probe", "--model", "kev") == 0
    out = capsys.readouterr().out
    assert out == (
        "Sonde slm_probs : modèle kev (ollama, gpu), ollama-0.40.2\n"
        "  logprobs : rendus (3 jetons candidats)\n"
        "  label_mass : 0.9956\n"
        "  probabilités : A 0.9048, B 0.0907, C 0.0044\n"
        "  durée : 0.250 s (second appel, modèle chargé)\n"
    )
    bodies = fake.option_bodies()
    assert len(bodies) == 2 and bodies[0] == bodies[1]
    content = bodies[0]["messages"][0]["content"]
    assert "Demande de facture" in content and "Pouvez-vous me la renvoyer" in content
    assert fake.unloads == [REGISTERED_TAG]
    assert not dc.decision_dir(CAMPAIGN).exists()


def test_probe_without_logprobs_reports_it_and_exits_with_code_2(bench, monkeypatch, capsys):
    bench.write([slm_model()])
    use_ollama(monkeypatch, fake_ollama(logprobs=False))
    assert run("--probe", "--model", "kev") == 2
    out = capsys.readouterr().out
    assert out.startswith("Sonde slm_probs : modèle kev (ollama, gpu), ollama-0.40.2\n")
    assert "logprobs : NON rendus" in out and "label_mass" not in out
    assert not dc.decisions_path(CAMPAIGN).exists()


def test_probe_works_on_a_llamacpp_model_and_stops_its_server(bench, monkeypatch, tmp_path, capsys):
    bench.write([slm_llama(tmp_path)])
    server = FakeLlamaServer()
    use_llama(monkeypatch, server)
    assert run("--probe", "--model", "kev-q4") == 0
    out = capsys.readouterr().out
    assert "(llamacpp, gpu), llamacpp-b13097-99cb21352" in out
    assert "logprobs : rendus (3 jetons candidats)" in out
    assert len(server.processes) == 1 and server.processes[0].terminated
    # Journal et pid du serveur hors du dossier de la campagne (revue 3b).
    assert not dc.decision_dir(CAMPAIGN).exists()
    assert [p.name for p in dc.probe_dir(CAMPAIGN).iterdir()] == ["llamacpp-1.log"]


def test_probe_needs_a_model_and_an_slm_probs_model(bench, monkeypatch, capsys):
    bench.write([slm_model(), ollama_model(id="syst")])
    fake = fake_ollama()
    use_ollama(monkeypatch, fake)
    assert run("--probe") == 2
    assert run("--probe", "--model", "syst") == 2
    assert run("--probe", "--model", "inconnu") == 2
    assert fake.option_bodies() == []


def test_options_read_with_zero_probability_give_equal_shares():
    probabilities, label_mass = slm_probs.read_probabilities(
        choice_question(2), [(" A", -math.inf), (" B", -math.inf)]
    )
    assert label_mass == 0.0
    assert probabilities == {"A": 0.5, "B": 0.5}


def test_lowercase_letter_is_not_an_option():
    # « a » est un mot français : seule la lettre majuscule demandée par le prompt compte.
    probabilities, label_mass = slm_probs.read_probabilities(
        choice_question(2), [(" a", math.log(0.5)), (" B", math.log(0.25))]
    )
    assert label_mass == 0.25
    assert probabilities == {"A": 0.75, "B": 0.25}


def test_warmup_refusal_of_the_logprobs_request_stops_with_code_2(bench, monkeypatch):
    bench.write([slm_model()], items=[item(2, split="calib")])
    fake = fake_ollama()
    fake.option_responder = lambda body, f: httpx2.Response(
        400, json={"error": "invalid option: logprobs"}
    )
    use_ollama(monkeypatch, fake)
    assert run() == 2
    assert lines() == []
    assert len(fake.option_bodies()) == 1  # la chauffe seule
    assert "requête logprobs refusée à la chauffe" in dc.log_path(CAMPAIGN).read_text(
        encoding="utf-8"
    )


def test_warmup_context_refusal_does_not_stop_the_model(bench, monkeypatch):
    bench.write([slm_model()], items=[item(2, split="calib")])
    fake = fake_ollama()
    refusal = (
        "request (9000 tokens) exceeds the available context size (8192 tokens), "
        "try increasing it"
    )
    answers = iter([httpx2.Response(400, json={"error": refusal})])
    fake.option_responder = lambda body, f: next(answers, TOKENS)
    use_ollama(monkeypatch, fake)
    assert run() == 0
    (line,) = lines()
    assert line["status"] == "ok"
