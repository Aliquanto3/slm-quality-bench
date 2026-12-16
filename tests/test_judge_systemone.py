"""Contrat réel ``POST /v1/systemone`` du juge ``systemone`` : requête, découpage, réponse."""

from __future__ import annotations

import dataclasses

import httpx2
import pytest

from slm_quality_bench.common import paths
from slm_quality_bench.common.config import load_judges
from slm_quality_bench.judge.base import JudgeLaunchError, TransientError, UnitError
from slm_quality_bench.judge.prompt import SYSTEMONE_CRITERIA, SYSTEMONE_SYSTEM
from slm_quality_bench.judge.systemone import MAX_QUESTIONS, SystemOneJudge
from slm_quality_bench.judge.units import Unit


def _units(n: int, generation: str = "g1") -> list[Unit]:
    return [
        Unit(
            key=f"{generation}|c{i}",
            generation_key=generation,
            criterion=f"c{i}",
            criterion_question=f"Question {i} ?",
            question_id="q1",
            private=False,
            instruction="Écris un poème.",
            answer="Un vers.",
        )
        for i in range(1, n + 1)
    ]


def _judge(handler) -> SystemOneJudge:
    config = load_judges(paths.judges_config_path())["winnow"]
    return SystemOneJudge(config, lambda seconds: None, transport=httpx2.MockTransport(handler))


def _ok(request: httpx2.Request) -> httpx2.Response:
    import json

    body = json.loads(request.content)
    return httpx2.Response(
        200,
        json={
            "model": body["model"],
            "answers": {name: {"type": "noul", "noul": 0.75} for name in body["questions"]},
            "usage": {"input_tokens": 10, "output_tokens": 0},
        },
    )


def test_body_follows_the_real_contract():
    judge = _judge(_ok)
    body = judge.body(_units(3))
    assert set(body) == {"model", "state", "questions"}
    assert body["state"] == (
        f"{SYSTEMONE_SYSTEM}\n\n## Consigne\n\nÉcris un poème.\n\n## Réponse à évaluer\n\nUn vers."
    )
    assert body["questions"] == {
        f"c{i}": {
            "type": "noul",
            "instructions": f"Question {i} ?",
            "criteria": {
                "true": "La réponse satisfait ce critère.",
                "false": "La réponse ne satisfait pas ce critère.",
            },
        }
        for i in (1, 2, 3)
    }
    assert SYSTEMONE_CRITERIA["true"] == "La réponse satisfait ce critère."


def test_duplicate_criterion_id_and_size_bounds_raise():
    judge = _judge(_ok)
    twin = _units(2)
    twin[1] = Unit(**{**twin[1].__dict__, "criterion": "c1"})
    with pytest.raises(ValueError, match="en double"):
        judge.body(twin)
    with pytest.raises(ValueError, match="1 à 64"):
        judge.body([])
    with pytest.raises(ValueError, match="1 à 64"):
        judge.body(_units(65))


def test_groups_split_a_generation_in_packets_of_64():
    assert MAX_QUESTIONS == 64
    judge = _judge(_ok)
    groups = judge.groups(_units(130, "g1") + _units(2, "g2"))
    assert [len(g) for g in groups] == [64, 64, 2, 2]
    assert [u.criterion for u in groups[2]] == ["c129", "c130"]
    assert {u.generation_key for u in groups[1]} == {"g1"}


def test_attempt_reads_indexed_answers_and_input_output_usage():
    judge = _judge(_ok)
    verdicts = judge.attempt(_units(3))
    assert [v.key for v in verdicts] == ["g1|c1", "g1|c2", "g1|c3"]
    assert [v.verdict for v in verdicts] == [True] * 3
    assert sum(v.tokens[0] for v in verdicts) == 10
    assert sum(v.tokens[1] for v in verdicts) == 0


def test_estimate_counts_state_instructions_and_criteria():
    judge = _judge(_ok)
    judge.config = dataclasses.replace(
        judge.config, prices={"input_per_mtok": 1_000_000, "output_per_mtok": 0}
    )
    judge.config.options["chars_per_token"] = 1.0
    items = _units(2)
    state = len(SYSTEMONE_SYSTEM) + 2 + len("## Consigne\n\nÉcris un poème.\n\n")
    state += len("## Réponse à évaluer\n\nUn vers.")
    criteria = len("La réponse satisfait ce critère.") + len(
        "La réponse ne satisfait pas ce critère."
    )
    assert judge.estimate(items) == state + len("Question 1 ?") + len("Question 2 ?") + 2 * criteria


@pytest.mark.parametrize(
    ("status", "hint"), [(402, "crédit"), (501, "métadonnée de décision"), (401, "clé")]
)
def test_launch_error_message_names_the_cause(status, hint):
    judge = _judge(lambda request: httpx2.Response(status, json={"error": "x"}))
    with pytest.raises(JudgeLaunchError, match=hint):
        judge.attempt(_units(1))


@pytest.mark.parametrize("status", [408, 429, 500, 503])
def test_timeout_and_server_errors_are_transient(status):
    judge = _judge(lambda request: httpx2.Response(status, json={"error": "x"}))
    with pytest.raises(TransientError, match=f"statut {status}"):
        judge.attempt(_units(1))


@pytest.mark.parametrize("status", [401, 402, 403, 404, 501])
def test_launch_statuses(status):
    judge = _judge(lambda request: httpx2.Response(status, json={"error": "x"}))
    with pytest.raises(JudgeLaunchError):
        judge.attempt(_units(1))


@pytest.mark.parametrize("status", [400, 413, 422])
def test_refused_request_is_a_unit_error(status):
    judge = _judge(lambda request: httpx2.Response(status, json={"error": "x"}))
    with pytest.raises(UnitError, match=f"statut {status}"):
        judge.attempt(_units(1))


def test_old_contract_would_fail_against_the_new_one():
    """L'ancienne réponse (liste, prompt_tokens) n'est plus acceptée."""
    judge = _judge(
        lambda request: httpx2.Response(
            200,
            json={
                "answers": [{"id": "c1", "type": "noul", "noul": 0.9}],
                "usage": {"prompt_tokens": 5, "completion_tokens": 1},
            },
        )
    )
    with pytest.raises(UnitError, match="réponse illisible"):
        judge.attempt(_units(1))


# --- Dialecte api: gemini (API Decisions de Google) -----------------------------------------


def _gemini(handler) -> SystemOneJudge:
    config = load_judges(paths.judges_config_path())["gemini-decision"]
    return SystemOneJudge(
        config,
        lambda seconds: None,
        api_key="cle-de-test",
        transport=httpx2.MockTransport(handler),
    )


def _gemini_ok(usage=None):
    import json

    def handler(request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        return httpx2.Response(
            200,
            json={
                "answers": {
                    name: {"type": "noul", "noul": 0.99, "confidence": 0.99}
                    for name in body["questions"]
                },
                "usage": usage
                or {"total_input_tokens": 100, "total_output_tokens": 0, "total_tokens": 100},
            },
        )

    return handler


def test_gemini_request_follows_the_google_contract():
    seen = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return _gemini_ok()(request)

    judge = _gemini(handler)
    verdicts = judge.attempt(_units(3))
    import json

    (request,) = seen
    assert request.method == "POST"
    assert str(request.url) == "https://generativelanguage.googleapis.com/v1beta/decisions"
    assert request.headers["x-goog-api-key"] == "cle-de-test"
    assert "authorization" not in request.headers
    body = json.loads(request.content)
    assert set(body) == {"model", "input", "questions"}
    assert body["model"] == "gemini-decision-2"
    assert body["input"] == (
        f"{SYSTEMONE_SYSTEM}\n\n## Consigne\n\nÉcris un poème.\n\n## Réponse à évaluer\n\nUn vers."
    )
    assert body["questions"]["c2"] == {
        "type": "noul",
        "instructions": "Question 2 ?",
        "criteria": {
            "true_description": "La réponse satisfait ce critère.",
            "false_description": "La réponse ne satisfait pas ce critère.",
        },
    }
    assert [v.key for v in verdicts] == ["g1|c1", "g1|c2", "g1|c3"]
    assert [v.verdict for v in verdicts] == [True] * 3
    assert [v.probability for v in verdicts] == [0.99] * 3
    assert sum(v.tokens[0] for v in verdicts) == 100
    assert sum(v.tokens[1] for v in verdicts) == 0
    assert sum(v.cost_usd for v in verdicts) == pytest.approx(100 * 0.10 / 1_000_000)


def test_gemini_cost_of_1000_input_tokens_is_split_over_the_lines():
    judge = _gemini(_gemini_ok({"total_input_tokens": 1000, "total_output_tokens": 0}))
    verdicts = judge.attempt(_units(4))
    assert sum(v.cost_usd for v in verdicts) == pytest.approx(0.0001)
    assert [v.cost_usd for v in verdicts] == [pytest.approx(0.000025)] * 4
    assert sorted(v.tokens[0] for v in verdicts) == [250] * 4


def test_gemini_ignores_typesafe_usage_names_and_estimates_the_cost(caplog):
    judge = _gemini(_gemini_ok({"input_tokens": 1000, "output_tokens": 5}))
    judge.config = dataclasses.replace(
        judge.config, prices={"input_per_mtok": 1_000_000, "output_per_mtok": 0}
    )
    judge.config.options["chars_per_token"] = 1.0
    with caplog.at_level("WARNING"):
        verdicts = judge.attempt(_units(1))
    assert verdicts[0].tokens == (0, 0)
    # Coût estimé (1 $ par caractère) : jamais 0 pour un juge hébergé sans « usage ».
    state = len(SYSTEMONE_SYSTEM) + 2 + len("## Consigne\n\nÉcris un poème.\n\n")
    state += len("## Réponse à évaluer\n\nUn vers.")
    criteria = len("La réponse satisfait ce critère.") + len(
        "La réponse ne satisfait pas ce critère."
    )
    assert verdicts[0].cost_usd == state + len("Question 1 ?") + criteria
    assert "usage.total_input_tokens" in caplog.text and "coût estimé" in caplog.text


@pytest.mark.parametrize(
    "usage", [None, "x", {"total_input_tokens": -1}, {"total_input_tokens": 1.5}]
)
def test_gemini_missing_usage_gives_a_positive_estimated_cost(usage):
    def handler(request: httpx2.Request) -> httpx2.Response:
        payload = {"answers": {"c1": {"type": "noul", "noul": 0.9}}}
        if usage is not None:
            payload["usage"] = usage
        return httpx2.Response(200, json=payload)

    verdicts = _gemini(handler).attempt(_units(1))
    assert verdicts[0].cost_usd > 0


def test_local_typesafe_judge_without_usage_stays_free():
    judge = _judge(
        lambda request: httpx2.Response(200, json={"answers": {"c1": {"type": "noul", "noul": 1}}})
    )
    assert judge.attempt(_units(1))[0].cost_usd == 0


def test_gemini_positional_keys_for_ids_outside_the_google_pattern():
    import json

    seen = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(json.loads(request.content))
        body = seen[-1]
        # Google rend les clés de la requête : le verdict de q1 est faux, celui de q0 vrai.
        answers = {
            name: {"type": "noul", "noul": 0.9 if name == "q0" else 0.1}
            for name in body["questions"]
        }
        return httpx2.Response(200, json={"answers": answers, "usage": {"total_input_tokens": 10}})

    judge = _gemini(handler)
    units = _units(2)
    units[0] = Unit(**{**units[0].__dict__, "criterion": "a.b", "key": "g1|a.b"})
    verdicts = judge.attempt(units)
    assert list(seen[0]["questions"]) == ["q0", "q1"]
    assert seen[0]["questions"]["q0"]["instructions"] == "Question 1 ?"
    assert [(v.key, v.verdict) for v in verdicts] == [("g1|a.b", True), ("g1|c2", False)]


def test_gemini_keeps_valid_ids_and_wrong_answer_keys_are_refused():
    judge = _gemini(_gemini_ok())
    assert list(judge.body(_units(2))["questions"]) == ["c1", "c2"]
    long_id = Unit(**{**_units(1)[0].__dict__, "criterion": "x" * 65})
    assert list(judge.body([long_id])["questions"]) == ["q0"]
    wrong = _gemini(
        lambda request: httpx2.Response(
            200, json={"answers": {"zz": {"type": "noul", "noul": 1}}, "usage": {}}
        )
    )
    with pytest.raises(UnitError, match="identifiants de réponse"):
        wrong.attempt(_units(1))


@pytest.mark.parametrize(
    "code", ["safety", "prohibited_content", "blocklist", "image_safety", "content_blocked"]
)
def test_gemini_safety_400_is_a_unit_error_with_the_reason(code):
    judge = _gemini(
        lambda request: httpx2.Response(400, json={"error": {"code": code, "message": "m"}})
    )
    with pytest.raises(UnitError) as raised:
        judge.attempt(_units(2))
    assert str(raised.value) == f"bloqué par le filtre de sécurité de Google : {code}"


@pytest.mark.parametrize(
    "error, code",
    [
        ({"code": 400, "status": "SAFETY", "message": "m"}, "safety"),
        (
            {
                "code": 400,
                "status": "INVALID_ARGUMENT",
                "details": [{"@type": "x", "reason": "PROHIBITED_CONTENT"}],
            },
            "prohibited_content",
        ),
    ],
)
def test_gemini_safety_in_the_standard_google_error_format(error, code):
    judge = _gemini(lambda request: httpx2.Response(400, json={"error": error}))
    with pytest.raises(UnitError) as raised:
        judge.attempt(_units(1))
    assert str(raised.value) == f"bloqué par le filtre de sécurité de Google : {code}"


@pytest.mark.parametrize(
    "error",
    [
        {
            "code": 400,
            "message": "API key not valid. Please pass a valid API key.",
            "status": "INVALID_ARGUMENT",
            "details": [
                {
                    "@type": "type.googleapis.com/google.rpc.ErrorInfo",
                    "reason": "API_KEY_INVALID",
                    "domain": "googleapis.com",
                }
            ],
        },
        {"code": 400, "message": "API key expired. Please renew the API key."},
    ],
)
def test_gemini_invalid_key_400_stops_the_launch(error):
    judge = _gemini(lambda request: httpx2.Response(400, json={"error": error}))
    with pytest.raises(JudgeLaunchError, match="clé d'API refusée par Google"):
        judge.attempt(_units(1))


def test_gemini_other_400_keeps_the_generic_message():
    judge = _gemini(
        lambda request: httpx2.Response(400, json={"error": {"code": "invalid_argument"}})
    )
    with pytest.raises(UnitError, match="requête refusée \\(statut 400\\)"):
        judge.attempt(_units(1))
    judge = _gemini(lambda request: httpx2.Response(400, text="pas du json"))
    with pytest.raises(UnitError, match="statut 400"):
        judge.attempt(_units(1))


def test_typesafe_judge_does_not_read_the_google_safety_code():
    judge = _judge(lambda request: httpx2.Response(400, json={"error": {"code": "safety"}}))
    with pytest.raises(UnitError, match="requête refusée \\(statut 400\\)"):
        judge.attempt(_units(1))


@pytest.mark.parametrize("status", [429, 500, 503])
def test_gemini_quota_and_server_errors_are_retried(status):
    judge = _gemini(lambda request: httpx2.Response(status, json={"error": {"code": "x"}}))
    with pytest.raises(TransientError, match=f"statut {status}"):
        judge.attempt(_units(1))


@pytest.mark.parametrize("status", [401, 403, 404])
def test_gemini_auth_and_path_errors_stop_the_launch(status):
    judge = _gemini(lambda request: httpx2.Response(status, json={"error": {"code": "x"}}))
    with pytest.raises(JudgeLaunchError):
        judge.attempt(_units(1))


def test_gemini_estimate_counts_the_input_and_google_criteria():
    judge = _gemini(_gemini_ok())
    judge.config = dataclasses.replace(
        judge.config, prices={"input_per_mtok": 1_000_000, "output_per_mtok": 0}
    )
    judge.config.options["chars_per_token"] = 1.0
    state = len(SYSTEMONE_SYSTEM) + 2 + len("## Consigne\n\nÉcris un poème.\n\n")
    state += len("## Réponse à évaluer\n\nUn vers.")
    criteria = len("La réponse satisfait ce critère.") + len(
        "La réponse ne satisfait pas ce critère."
    )
    assert (
        judge.estimate(_units(2))
        == state + len("Question 1 ?") + len("Question 2 ?") + 2 * criteria
    )


def test_gemini_client_requires_https_and_never_sends_bearer():
    config = load_judges(paths.judges_config_path())["gemini-decision"]
    insecure = dataclasses.replace(config, endpoint="http://generativelanguage.googleapis.com")
    with pytest.raises(ValueError, match="https"):
        SystemOneJudge(insecure, lambda seconds: None, api_key="k")
