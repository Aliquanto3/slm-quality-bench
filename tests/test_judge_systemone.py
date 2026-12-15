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
