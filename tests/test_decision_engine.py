"""Moteur ``systemone`` de la piste décision (story 3a) : traduction item → requête, lecture des
réponses, client Gemini (``decision/hosted.py``), méthodes ``systemone`` des clients locaux et
déménagement des fonctions Google. Transports simulés, aucun réseau."""

from __future__ import annotations

import json

import httpx2
import pytest

from slm_quality_bench.common import gemini
from slm_quality_bench.common.backend import BackendRequestError, BackendUnavailableError
from slm_quality_bench.decision.hosted import (
    CostCapReachedError,
    GeminiDecider,
    HostedLaunchError,
    HostedUnavailableError,
)
from slm_quality_bench.decision.items import finalize
from slm_quality_bench.decision.systemone import (
    DIALECT_GEMINI,
    DIALECT_TYPESAFE,
    DecisionResponseError,
    build_body,
    read_answers,
)
from slm_quality_bench.judge import systemone as judge_systemone
from slm_quality_bench.llamacpp.client import SystemOneClient
from slm_quality_bench.ollama.client import OllamaRequestError, OllamaUnavailableError

from .decision_factories import noul_question, score_question
from .llamacpp_fake import FakeLlamaServer
from .ollama_fake import FakeOllama

STATE = "Zébulon signale une panne étrange à l'été."


def facture_relance() -> dict:
    return {
        "type": "choice",
        "instructions": "Quelle suite donner ?",
        "options": [{"key": "A", "label": "Facture"}, {"key": "B", "label": "Relance"}],
        "answer": "B",
    }


def make_item(questions: dict, n: int = 1) -> dict:
    return finalize(
        {
            "schema": "qb.decision_item/1",
            "id": f"decision/decision-fr/{n}",
            "source": "decision-fr",
            "license": "private",
            "private": True,
            "cloud_ok": True,
            "group": f"decision-fr/{n:04d}",
            "split": "test",
            "variant": "base",
            "origin": None,
            "origin_question_id": None,
            "decision_type": "triage",
            "state": STATE,
            "questions": questions,
        }
    )


# --- Traduction item → requête et lecture ---------------------------------------------------


def test_choice_criteria_are_labels_and_answers_map_back_to_option_keys():
    item = make_item({"q1": facture_relance()})
    body = build_body(item, ["q1"], model="kev", dialect=DIALECT_TYPESAFE)
    assert body == {
        "model": "kev",
        "state": STATE,
        "questions": {
            "q1": {
                "type": "choice",
                "instructions": "Quelle suite donner ?",
                "criteria": {"Facture": "", "Relance": ""},
            }
        },
    }
    payload = {
        "answers": {"q1": {"type": "choice", "probabilities": {"Relance": 0.8, "Facture": 0.2}}}
    }
    answers = read_answers(payload, item, ["q1"])
    assert answers == {"q1": {"probabilities": {"A": 0.2, "B": 0.8}, "label_mass": None}}


def test_choice_description_is_sent_as_criterion_value():
    question = facture_relance()
    question["options"][1]["description"] = "Client en retard de paiement"
    item = make_item({"q1": question})
    body = build_body(item, ["q1"], model="kev", dialect=DIALECT_TYPESAFE)
    assert body["questions"]["q1"]["criteria"] == {
        "Facture": "",
        "Relance": "Client en retard de paiement",
    }


def test_score_criteria_is_an_ordered_list_and_ranks_map_to_level_keys():
    item = make_item({"q1": score_question(4)})
    body = build_body(item, ["q1"], model="kev", dialect=DIALECT_TYPESAFE)
    assert body["questions"]["q1"]["criteria"] == [
        "Niveau énergique 0",
        "Niveau énergique 1",
        "Niveau énergique 2",
        "Niveau énergique 3",
    ]
    payload = {
        "answers": {
            "q1": {"type": "score", "probabilities": {"0": 0.1, "1": 0.2, "2": 0.3, "3": 0.4}}
        }
    }
    probabilities = read_answers(payload, item, ["q1"])["q1"]["probabilities"]
    assert list(probabilities) == ["1", "2", "3", "4"]
    assert probabilities == pytest.approx({"1": 0.1, "2": 0.2, "3": 0.3, "4": 0.4})


def test_noul_criteria_by_dialect_and_true_false_reading():
    item = make_item({"q1": noul_question()})
    typesafe = build_body(item, ["q1"], model="kev", dialect=DIALECT_TYPESAFE)
    assert typesafe["questions"]["q1"]["criteria"] == {"true": "Oui.", "false": "Non."}
    google = build_body(item, ["q1"], model="gemini-decision-2", dialect=DIALECT_GEMINI)
    assert "state" not in google and google["input"] == STATE
    assert google["questions"]["q1"]["criteria"] == {
        "true_description": "Oui.",
        "false_description": "Non.",
    }
    answers = read_answers({"answers": {"q1": {"type": "noul", "noul": 0.9}}}, item, ["q1"])
    assert answers["q1"]["probabilities"] == pytest.approx({"true": 0.9, "false": 0.1})


def test_missing_label_counts_zero_and_probabilities_are_renormalized():
    item = make_item({"q1": facture_relance()})
    payload = {"answers": {"q1": {"probabilities": {"Relance": 0.3}}}}
    assert read_answers(payload, item, ["q1"])["q1"]["probabilities"] == {"A": 0.0, "B": 1.0}
    payload = {"answers": {"q1": {"probabilities": {"Relance": 0.2, "Facture": 0.2}}}}
    assert read_answers(payload, item, ["q1"])["q1"]["probabilities"] == {"A": 0.5, "B": 0.5}


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ({}, "« answers » absent"),
        ({"answers": {"q2": {"noul": 0.5}}}, "identifiants de réponse inattendus"),
        ({"answers": {"q1": {"probabilities": {"Avoir": 1.0}}}}, "option inconnue"),
        ({"answers": {"q1": {"probabilities": {"Facture": 1.5}}}}, r"hors de \[0, 1\]"),
        ({"answers": {"q1": {"probabilities": {"Facture": 0.0}}}}, "masse nulle"),
        ({"answers": {"q1": {"type": "noul", "noul": 0.5}}}, "type inattendu"),
        ({"answers": {"q1": {"type": "choice"}}}, "« probabilities » absent"),
    ],
)
def test_unreadable_answers_raise_decision_response_error(payload, message):
    item = make_item({"q1": facture_relance()})
    with pytest.raises(DecisionResponseError, match=message):
        read_answers(payload, item, ["q1"])


def test_single_mode_body_carries_one_question():
    item = make_item({"q1": facture_relance(), "q2": noul_question()})
    body = build_body(item, ["q2"], model="kev", dialect=DIALECT_TYPESAFE)
    assert list(body["questions"]) == ["q2"]
    with pytest.raises(ValueError, match="1 à 64 questions"):
        build_body(item, [], model="kev", dialect=DIALECT_TYPESAFE)


# --- Client Gemini --------------------------------------------------------------------------


class Google:
    """Faux service Google : réponses successives (statut, corps) ; requêtes reçues."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        status, payload = self.replies.pop(0)
        return httpx2.Response(status, json=payload)


PRICES = {"input_per_mtok": 0.1, "output_per_mtok": 0.4}
OK = (
    200,
    {
        "model": "gemini-decision-2-preview",
        "answers": {"q1": {"type": "noul", "noul": 0.6}},
        "usage": {"total_input_tokens": 1000, "total_output_tokens": 10},
    },
)


def decider(google: Google, sleeps: list | None = None, **kwargs) -> GeminiDecider:
    options = {
        "model": "gem",
        "api_key": "cle-de-test",
        "prices": PRICES,
        "max_cost_usd": 1.0,
        "retry_wait_s": 7.0,
        "transport": httpx2.MockTransport(google),
        "sleep": (sleeps if sleeps is not None else []).append,
    }
    options.update(kwargs)
    return GeminiDecider(**options)


def gemini_body() -> dict:
    item = make_item({"q1": noul_question()})
    return build_body(item, ["q1"], model="gemini-decision-2", dialect=DIALECT_GEMINI)


def test_gemini_request_header_path_and_cost_from_usage():
    google = Google(OK)
    client = decider(google)
    result = client.decide(gemini_body())
    request = google.requests[0]
    assert request.url.path == "/v1beta/decisions"
    assert request.url.host == "generativelanguage.googleapis.com"
    assert request.headers["x-goog-api-key"] == "cle-de-test"
    assert "authorization" not in request.headers
    assert json.loads(request.content)["input"] == STATE
    assert result.status == "ok" and result.input_tokens == 1000
    assert result.cost_usd == pytest.approx(0.000104)  # (1000 × 0,1 + 10 × 0,4) / 1e6
    assert client.spent_usd == pytest.approx(0.000104)


def test_gemini_retries_429_twice_then_succeeds_with_configured_wait():
    google = Google((429, {}), (429, {}), OK)
    sleeps: list[float] = []
    result = decider(google, sleeps).decide(gemini_body())
    assert len(google.requests) == 3
    assert sleeps == [7.0, 7.0]
    assert result.status == "ok"


def test_gemini_gives_up_after_max_attempts():
    google = Google((503, {}), (429, {}), (200, {}))
    sleeps: list[float] = []
    with pytest.raises(HostedUnavailableError, match="statut 429 après 2 envoi"):
        decider(google, sleeps, max_attempts=2).decide(gemini_body())
    assert len(google.requests) == 2
    assert sleeps == [7.0]


def test_gemini_safety_400_is_blocked_without_cost():
    google = Google((400, {"error": {"code": "safety", "message": "bloqué"}}))
    result = decider(google).decide(gemini_body())
    assert (result.status, result.payload, result.cost_usd) == ("blocked", None, 0.0)
    assert result.error == "filtre de sécurité : safety"


@pytest.mark.parametrize(
    ("status", "payload"),
    [
        (400, {"error": {"code": 400, "details": [{"reason": "API_KEY_INVALID"}]}}),
        (401, {}),
        (403, {}),
        (404, {}),
    ],
)
def test_gemini_key_or_path_refusal_stops_the_model(status, payload):
    with pytest.raises(HostedLaunchError):
        decider(Google((status, payload))).decide(gemini_body())


def test_gemini_other_4xx_is_a_bench_error_line():
    result = decider(Google((422, {}))).decide(gemini_body())
    assert (result.status, result.error) == ("error", "requête refusée (statut 422)")


def test_gemini_cost_cap_refuses_before_sending():
    google = Google(OK)
    body = gemini_body()
    client = decider(google, chars_per_token=1.0, max_cost_usd=0.0001)
    estimate = client.estimate(body)
    # Entrée : un token par caractère ; sortie : 16 tokens pour la question.
    chars = len(STATE) + len("L'état est-il urgent ?") + len("true_description") + 4
    chars += len("false_description") + 4
    assert estimate == pytest.approx((chars * 0.1 + 16 * 0.4) / 1_000_000)
    client.spent_usd = 0.0001 - estimate / 2
    with pytest.raises(CostCapReachedError, match="plafond de 0.0001 \\$ atteint"):
        client.decide(body)
    assert google.requests == []


def test_gemini_requires_https_endpoint():
    with pytest.raises(ValueError, match="https"):
        decider(Google(), endpoint="http://127.0.0.1:9000")


# --- Clients locaux -------------------------------------------------------------------------


def test_ollama_systemone_returns_raw_payload_and_validates_contract():
    fake = FakeOllama(models={})
    client = fake.client()
    item = make_item({"q1": facture_relance(), "q2": noul_question(), "q3": score_question(4)})
    payload = client.systemone(
        build_body(item, ["q1", "q2", "q3"], model="kev:4b", dialect="typesafe")
    )
    assert set(payload["answers"]) == {"q1", "q2", "q3"}
    assert fake.systemone_bodies()[0]["model"] == "kev:4b"
    bad = build_body(item, ["q1"], model="kev:4b", dialect="typesafe")
    del bad["questions"]["q1"]["instructions"]
    with pytest.raises(OllamaRequestError) as refused:
        client.systemone(bad)
    assert refused.value.status_code == 422
    too_many = {
        "model": "kev:4b",
        "state": STATE,
        "questions": {f"c{i}": bad["questions"]["q1"] | {"instructions": "x"} for i in range(65)},
    }
    with pytest.raises(OllamaRequestError, match="64 questions au plus"):
        client.systemone(too_many)


@pytest.mark.parametrize(
    ("status", "error"), [(501, OllamaRequestError), (503, OllamaUnavailableError)]
)
def test_ollama_systemone_status_mapping(status, error):
    fake = FakeOllama(
        models={}, systemone_responder=lambda body, f: httpx2.Response(status, json={"error": "x"})
    )
    item = make_item({"q1": noul_question()})
    with pytest.raises(error) as raised:
        fake.client().systemone(build_body(item, ["q1"], model="kev", dialect="typesafe"))
    if status == 501:
        assert raised.value.status_code == 501


def test_llamacpp_systemone_client_501_is_a_request_error_not_an_outage(tmp_path):
    server = FakeLlamaServer()
    server.process_factory(["llama-server", "-m", "x.gguf", "-c", "8192"], tmp_path / "l.log")
    server.systemone = [
        httpx2.Response(501, json={"error": {"message": "no decision", "code": 501}})
    ]
    client = SystemOneClient("http://127.0.0.1:8099", transport=server.transport)
    item = make_item({"q1": noul_question()})
    body = build_body(item, ["q1"], model="kev", dialect="typesafe")
    with pytest.raises(BackendRequestError) as raised:
        client.systemone(body)
    assert raised.value.status_code == 501
    assert set(client.systemone(body)["answers"]) == {"q1"}
    server.processes[-1].die()
    with pytest.raises(BackendUnavailableError):
        client.systemone(body)


@pytest.mark.parametrize(
    "url", ["http://192.168.1.2:8080", "https://127.0.0.1:8080", "http://localhost:8080/v1"]
)
def test_llamacpp_systemone_client_refuses_non_local_url(url):
    with pytest.raises(ValueError):
        SystemOneClient(url)


def test_judge_imports_google_functions_from_common():
    assert judge_systemone._google_error is gemini.google_error
    assert judge_systemone._google_safety_code is gemini.google_safety_code
    assert judge_systemone._google_key_refused is gemini.google_key_refused
    assert judge_systemone.GEMINI_ENDPOINT_PATH == "/v1beta/decisions"


def test_decision_package_import_direction():
    """``decision/`` n'importe ni ``generation/``, ni ``grading/``, ni ``judge/``, ni ``report/``
    (contrat § 1) ; ``ollama/`` et ``llamacpp/`` n'importent que ``common/`` (REVIEW §1)."""
    import ast
    from pathlib import Path

    package = Path(judge_systemone.__file__).resolve().parents[1]

    def imported(path: Path) -> set[str]:
        names = set()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom):
                module = node.module or ""
                if node.level:
                    parts = path.relative_to(package).parts[: -node.level]
                    module = ".".join([*parts, module]) if module else ".".join(parts)
                else:
                    module = module.removeprefix("slm_quality_bench.")
                names.add(module.split(".")[0])
            elif isinstance(node, ast.Import):
                names |= {
                    a.name.removeprefix("slm_quality_bench.").split(".")[0] for a in node.names
                }
        return names

    forbidden = {"generation", "grading", "judge", "report"}
    for path in (package / "decision").rglob("*.py"):
        assert not imported(path) & forbidden, path.name
    inner = {"common", "ollama", "llamacpp", "decision", "questions", "stats", "generation"}
    inner |= {"grading", "judge", "report", "monitor", "precheck", "envs"}
    for name in ("ollama", "llamacpp"):
        for path in (package / name).rglob("*.py"):
            assert imported(path) & inner <= {"common", name}, path.name


def test_gemini_cost_cap_exactly_reached_does_not_send():
    # Un token d'entrée estimé (1 000 000 caractères par token) à 1 $ le token, sortie gratuite :
    # l'envoi est estimé à 1 $ ; 1 $ déjà dépensé, plafond 2 $ : il l'atteindrait, rien ne part.
    google = Google(OK)
    client = decider(
        google,
        prices={"input_per_mtok": 1_000_000, "output_per_mtok": 0},
        chars_per_token=1_000_000.0,
        max_cost_usd=2.0,
    )
    client.spent_usd = 1.0
    with pytest.raises(CostCapReachedError, match="plafond de 2.0000 \\$ atteint"):
        client.decide(gemini_body())
    assert google.requests == []
    client.spent_usd = 0.999
    assert client.decide(gemini_body()).status == "ok"
