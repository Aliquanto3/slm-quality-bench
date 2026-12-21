"""Juge à justification (story H) : clé ``rationale`` de ``judges.yaml``, gabarit, lignes
``qb.judgment/2`` (justification, prompt envoyé, version de modèle servie) ; ``opus`` inchangé.
Faux client Message Batches, aucun réseau."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from slm_quality_bench.common import paths
from slm_quality_bench.common.config import ConfigError, load_judges
from slm_quality_bench.common.jsonl import open_for_append, read_jsonl, rewrite_jsonl
from slm_quality_bench.common.locks import FileLock
from slm_quality_bench.common.schemas import SchemaValidationError, validate
from slm_quality_bench.common.stop import StopFlag
from slm_quality_bench.judge import commands
from slm_quality_bench.judge.base import (
    Session,
    UnitError,
    Verdict,
    parse_verdict_rationale,
)
from slm_quality_bench.judge.pricing import Budget
from slm_quality_bench.judge.prompt import (
    LLM_RATIONALE_SYSTEM,
    LLM_SYSTEM,
    RATIONALE_SCHEMA,
    VERDICT_SCHEMA,
    llm_rationale_user,
    llm_user,
    prompt_template_hash,
)
from slm_quality_bench.judge.units import Unit

from .factories import judgment_v2
from .judge_fakes import CAMPAIGN, FakeAnthropic, build_campaign, message
from .test_judge_config import HAIKU, _load

FAKE_KEY = "cle-de-test-jamais-ecrite"
SERVED = "claude-opus-5-5-20261001"
CRITERIA = [{"id": f"c{i}", "question": f"Critère synthétique {i} ?"} for i in (1, 2, 3)]
OPUS_HASH = "5c32f34b516aa8ad320ab03725aea22cfaa4102ec3c15b071cd82e988b1fcf0d"
BATCH_PROMPT_HASH = "a54d1b89ead09710cd9ef599c610c29c43c59cb629bf1cd99dc86548138788f6"
RATIONALE_PROMPT_HASH = "c2ebb3826eccda0a8a33a98f87f54ae6cc438022f34272a07140c1aaa6f71608"


@pytest.fixture
def _reset_logging():
    yield
    from slm_quality_bench.common.logs import setup_logging

    setup_logging("test", None)


@pytest.fixture
def fake(monkeypatch, _reset_logging):
    client = FakeAnthropic()
    monkeypatch.setenv("ANTHROPIC_API_KEY", FAKE_KEY)
    monkeypatch.setattr(commands, "make_anthropic_client", lambda judge, key: client)
    monkeypatch.setattr(commands, "SLEEP", lambda seconds: None)
    return client


def _run(judge):
    from slm_quality_bench.__main__ import main

    return main(["judge", "--campaign", CAMPAIGN, "--judge", judge, "--max-cost-usd", "1"])


def _lines(judge):
    return read_jsonl(paths.judgment_path(CAMPAIGN, judge))


def _rationale_outcome(params, number):
    text = json.dumps({"verdict": True, "rationale": "La réponse cite le point attendu."})
    return SimpleNamespace(type="succeeded", message=message(text, model=SERVED))


# --- judges.yaml : configuration et empreintes -------------------------------------------------


def test_existing_judges_keep_their_hashes_with_the_real_judges_yaml():
    judges = load_judges(paths.judges_config_path())
    assert judges["opus"].config_hash == OPUS_HASH
    assert prompt_template_hash("anthropic_batch") == BATCH_PROMPT_HASH
    assert prompt_template_hash("anthropic_batch", "typesafe", False) == BATCH_PROMPT_HASH
    for judge_id in (
        "opus",
        "opus-replay",
        "opus-replay-2",
        "opus-replay-3",
        "haiku",
        "haiku-replay",
        "mimo",
    ):
        assert "rationale" not in judges[judge_id].settings
        assert judges[judge_id].rationale is False


def test_opus_rationale_shares_opus_settings_but_not_its_hashes():
    judges = load_judges(paths.judges_config_path())
    opus, rationale = judges["opus"], judges["opus-rationale"]
    assert rationale.rationale is True and rationale.settings["rationale"] is True
    for name in ("model", "endpoint", "kind", "prices"):
        assert getattr(rationale, name) == getattr(opus, name), name
    for name in ("max_tokens", "effort", "thinking", "max_attempts"):
        assert rationale.settings[name] == opus.settings[name], name
    assert rationale.settings == {**opus.settings, "rationale": True}
    assert rationale.options["batch_size"] == 25 and opus.options["batch_size"] == 100
    assert rationale.config_hash != opus.config_hash
    assert prompt_template_hash("anthropic_batch", "typesafe", True) != BATCH_PROMPT_HASH
    assert prompt_template_hash("anthropic_batch", "typesafe", True) == RATIONALE_PROMPT_HASH


def test_rationale_false_changes_no_hash(tmp_path):
    base = _load(tmp_path, HAIKU)["haiku"]
    explicit = _load(tmp_path, HAIKU.replace("effort: low", "effort: low\n    rationale: false"))
    assert explicit["haiku"].config_hash == base.config_hash
    assert "rationale" not in explicit["haiku"].settings
    on = _load(tmp_path, HAIKU.replace("effort: low", "effort: low\n    rationale: true"))
    assert on["haiku"].settings["rationale"] is True
    assert on["haiku"].config_hash != base.config_hash


def test_rationale_must_be_a_boolean(tmp_path):
    with pytest.raises(ConfigError, match=r"rationale : booléen attendu"):
        _load(tmp_path, HAIKU.replace("effort: low", 'effort: low\n    rationale: "oui"'))


@pytest.mark.parametrize(
    "text",
    [
        "judges:\n  m:\n    kind: openai_chat\n    endpoint: https://x.test/v1\n"
        "    model: m\n    api_key_env: K\n    max_tokens: 10\n    rationale: true\n"
        "    prices: {input_per_mtok: 1, output_per_mtok: 1, source: t, checked: 2026-10-12}\n",
        "judges:\n  m:\n    kind: systemone\n    local: true\n    endpoint: http://127.0.0.1:1\n"
        "    model: m\n    rationale: true\n",
    ],
)
def test_rationale_is_refused_for_other_kinds(tmp_path, text):
    with pytest.raises(ConfigError, match=r"judges\.m : clés inconnues \['rationale'\]"):
        _load(tmp_path, text)


# --- Gabarit, schéma, lecture de la sortie ------------------------------------------------------


def test_rationale_schema_puts_the_verdict_first_and_is_closed():
    assert list(RATIONALE_SCHEMA["properties"]) == ["verdict", "rationale"]
    assert RATIONALE_SCHEMA["required"] == ["verdict", "rationale"]
    assert RATIONALE_SCHEMA["additionalProperties"] is False
    assert VERDICT_SCHEMA["required"] == ["verdict"]
    assert LLM_RATIONALE_SYSTEM != LLM_SYSTEM and "rationale" in LLM_RATIONALE_SYSTEM
    assert "$A {x}" in llm_rationale_user("I", "$A {x}", "C ?")  # texte substitué non analysé
    assert llm_rationale_user("I", "R", "C ?") != llm_user("I", "R", "C ?")


def test_parse_verdict_rationale_reads_both_fields():
    assert parse_verdict_rationale('{"verdict": false, "rationale": "Pas de date."}') == (
        False,
        "Pas de date.",
    )
    fenced = '```json\n{"verdict": true, "rationale": "Cité."}\n```'
    assert parse_verdict_rationale(fenced) == (True, "Cité.")


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ('{"verdict": true}', "justification illisible (chaîne « rationale » absente ou vide)"),
        ('{"verdict": true, "rationale": ""}', "justification illisible"),
        ('{"verdict": true, "rationale": "  "}', "justification illisible"),
        ('{"verdict": true, "rationale": 3}', "justification illisible"),
        ('{"rationale": "x"}', "verdict illisible (booléen « verdict » absent)"),
        ("pas du json", "verdict illisible (JSON invalide)"),
    ],
)
def test_parse_verdict_rationale_refuses_without_quoting(text, reason):
    with pytest.raises(UnitError) as error:
        parse_verdict_rationale(text)
    assert error.value.reason.startswith(reason)
    assert 'verdict": true' not in error.value.reason


# --- Schéma qb.judgment/2 ----------------------------------------------------------------------


def _v1(**overrides):
    record = {
        "schema": "qb.judgment/1",
        "key": "g|c1",
        "generation_key": "g",
        "manifest": "a" * 64,
        "criterion": "c1",
        "judge": "opus-rationale",
        "verdict": True,
        "probability": None,
        "tokens": {"input": 1, "output": 2},
        "cost_usd": 0.5,
        "attempts": 1,
        "error": None,
        "created_at": "2026-12-20T10:00:00Z",
    }
    record.update(overrides)
    return record


def test_judgment_v2_is_valid_and_closed():
    assert validate(judgment_v2(_v1())) == "qb.judgment/2"
    assert validate(judgment_v2(_v1(), prompt=None, rationale=None, model_version=None)) == (
        "qb.judgment/2"
    )
    with pytest.raises(SchemaValidationError):
        validate(judgment_v2(_v1(), extra=1))
    with pytest.raises(SchemaValidationError):
        validate(judgment_v2(_v1(), prompt={"system": "s"}))
    with pytest.raises(SchemaValidationError):
        validate(judgment_v2(_v1(), prompt={"system": "s", "user": "u", "x": "y"}))
    for field in ("rationale", "prompt", "model_version"):
        record = judgment_v2(_v1())
        del record[field]
        with pytest.raises(SchemaValidationError):
            validate(record)


def test_judgment_v2_error_line_has_no_rationale():
    ok_error = judgment_v2(_v1(verdict=None, error="x"), rationale=None)
    assert validate(ok_error) == "qb.judgment/2"
    with pytest.raises(SchemaValidationError):
        validate(judgment_v2(_v1(verdict=None, error="x"), rationale="non nul"))
    with pytest.raises(SchemaValidationError):
        validate(judgment_v2(_v1(verdict=None, error=None)))


# --- Session.write -----------------------------------------------------------------------------


def _unit(private):
    return Unit(
        key="g|c1",
        generation_key="g",
        criterion="c1",
        criterion_question="Q ?",
        question_id="writing/writing-fr/0001",
        private=private,
        instruction="I",
        answer="R",
    )


@pytest.mark.parametrize("private", [True, False])
def test_session_write_v2_forces_prompt_null_for_private_units(tmp_path, private):
    path = tmp_path / "judgment.jsonl"
    with FileLock(tmp_path / "judgment.lock") as lock, open_for_append(path, lock) as writer:
        session = Session(
            judge_id="opus-rationale",
            manifest_hash="a" * 64,
            writer=writer,
            stop=StopFlag(tmp_path / "STOP"),
            budget=Budget(None),
            sleep=lambda seconds: None,
            schema_version=2,
        )
        verdict = Verdict(
            "g|c1",
            True,
            None,
            (3, 4),
            0.25,
            1,
            rationale="Parce que.",
            prompt={"system": "S", "user": "U"},
            model_version=SERVED,
        )
        session.write(_unit(private), verdict)
    (line,) = read_jsonl(path)
    assert line["schema"] == "qb.judgment/2"
    assert line["prompt"] == (None if private else {"system": "S", "user": "U"})
    assert line["rationale"] == (None if private else "Parce que.")
    assert line["model_version"] == SERVED


def test_session_write_v1_has_no_extra_field(tmp_path):
    path = tmp_path / "judgment.jsonl"
    with FileLock(tmp_path / "judgment.lock") as lock, open_for_append(path, lock) as writer:
        session = Session(
            judge_id="opus",
            manifest_hash="a" * 64,
            writer=writer,
            stop=StopFlag(tmp_path / "STOP"),
            budget=Budget(None),
            sleep=lambda seconds: None,
        )
        session.write(_unit(False), Verdict("g|c1", False, None, (1, 1), 0.0, 1))
    (line,) = read_jsonl(path)
    assert line["schema"] == "qb.judgment/1"
    assert not {"rationale", "prompt", "model_version"} & set(line)


# --- Lancement complet : opus-rationale et opus ------------------------------------------------


def test_opus_rationale_writes_v2_lines_with_the_prompt_sent(fake):
    campaign = build_campaign(writing=1, criteria=CRITERIA)
    fake.batches.outcome = _rationale_outcome
    assert _run("opus-rationale") == 0
    lines = _lines("opus-rationale")
    assert sorted(line["key"] for line in lines) == campaign["expected_keys"]
    assert len(lines) == 3
    ((batch_id, requests),) = fake.batches.created
    sent = {r["custom_id"]: r["params"] for r in requests}
    batch_keys = read_jsonl(paths.batches_path(CAMPAIGN, "opus-rationale"))[0]["keys"]
    assert sorted(batch_keys) == campaign["expected_keys"]
    for index, key in enumerate(batch_keys):
        params = sent[str(index)]
        line = next(item for item in lines if item["key"] == key)
        validate(line)
        assert line["schema"] == "qb.judgment/2"
        assert line["verdict"] is True and line["error"] is None
        assert line["rationale"] == "La réponse cite le point attendu."
        assert line["model_version"] == SERVED
        assert line["prompt"] == {
            "system": params["system"],
            "user": params["messages"][0]["content"],
        }
        assert params["system"] == LLM_RATIONALE_SYSTEM
        assert params["output_config"]["format"] == {
            "type": "json_schema",
            "schema": RATIONALE_SCHEMA,
        }
        assert params["model"] == "claude-opus-5-5" and params["max_tokens"] == 8192
        assert params["output_config"]["effort"] == "medium"
        assert params["thinking"] == {"type": "adaptive"}
        assert "Critère synthétique" in line["prompt"]["user"]
    manifest = json.loads(
        paths.judgment_manifest_path(CAMPAIGN, "opus-rationale").read_text(encoding="utf-8")
    )
    judges = load_judges(paths.judges_config_path())
    assert manifest["blocking"]["judge"]["settings"]["rationale"] is True
    assert manifest["blocking"]["judge"]["prompt_template_hash"] == RATIONALE_PROMPT_HASH
    assert manifest["blocking"]["judge"]["settings"] == judges["opus-rationale"].settings


def test_opus_still_writes_v1_lines_with_the_old_request(fake):
    build_campaign(writing=1, criteria=CRITERIA)
    assert _run("opus") == 0
    for line in _lines("opus"):
        validate(line)
        assert line["schema"] == "qb.judgment/1"
        assert not {"rationale", "prompt", "model_version"} & set(line)
    ((batch_id, requests),) = fake.batches.created
    for request in requests:
        params = request["params"]
        assert params["system"] == LLM_SYSTEM
        assert params["output_config"]["format"]["schema"] == VERDICT_SCHEMA
    manifest = json.loads(
        paths.judgment_manifest_path(CAMPAIGN, "opus").read_text(encoding="utf-8")
    )
    assert manifest["blocking"]["judge"]["prompt_template_hash"] == BATCH_PROMPT_HASH


def test_missing_rationale_is_a_unit_failure_with_a_null_rationale(fake):
    build_campaign(writing=1, criteria=CRITERIA[:1])
    fake.batches.outcome = lambda params, number: SimpleNamespace(
        type="succeeded", message=message('{"verdict": true}', model=SERVED)
    )
    assert _run("opus-rationale") == 0
    (line,) = _lines("opus-rationale")
    validate(line)
    assert line["verdict"] is None and line["rationale"] is None
    assert line["error"].startswith("justification illisible")
    assert line["attempts"] == 3
    assert line["model_version"] == SERVED
    assert line["prompt"]["system"] == LLM_RATIONALE_SYSTEM


def test_private_question_is_still_refused_before_any_send(fake):
    build_campaign(private=True, criteria=CRITERIA)
    assert _run("opus-rationale") == 1
    assert fake.batches.created == []


def test_resume_is_refused_when_judgment_holds_the_other_version(fake):
    build_campaign(writing=1, criteria=CRITERIA)
    fake.batches.outcome = _rationale_outcome
    assert _run("opus-rationale") == 0
    path = paths.judgment_path(CAMPAIGN, "opus-rationale")
    original = read_jsonl(path)
    rewrite_jsonl(
        path,
        [
            {k: v for k, v in line.items() if k not in ("rationale", "prompt", "model_version")}
            | {"schema": "qb.judgment/1"}
            for line in original
        ],
    )
    assert _run("opus-rationale") == 1
    assert len(fake.batches.created) == 1  # rien n'est resoumis
    assert read_jsonl(path)[0]["schema"] == "qb.judgment/1"  # fichier non touché
    log = paths.log_path(CAMPAIGN, "judge").read_text(encoding="utf-8")
    assert "autre version que qb.judgment/2" in log


def test_resume_is_refused_when_a_v1_judge_holds_v2_lines(fake):
    build_campaign(writing=1, criteria=CRITERIA)
    assert _run("opus") == 0
    path = paths.judgment_path(CAMPAIGN, "opus")
    rewrite_jsonl(path, [judgment_v2(line) for line in read_jsonl(path)])
    assert _run("opus") == 1
    assert len(fake.batches.created) == 1


def test_stop_then_resume_of_a_pending_batch_keeps_rationale_prompt_and_version(fake):
    """Reprise après arrêt pendant l'attente d'un lot : le lot est relu, jamais resoumis, et les
    lignes portent toujours justification, prompt envoyé et version servie."""
    campaign = build_campaign(writing=1, criteria=CRITERIA)
    stop_path = paths.judgment_stop_path(CAMPAIGN, "opus-rationale")
    fake.batches.outcome = _rationale_outcome
    fake.batches.pending_polls = 2
    fake.batches.on_retrieve = lambda batch_id, polls: stop_path.touch() if polls == 1 else None
    assert _run("opus-rationale") == 0
    assert _lines("opus-rationale") == []
    fake.batches.on_retrieve = None
    assert _run("opus-rationale") == 0
    assert len(fake.batches.created) == 1  # aucun lot resoumis
    lines = _lines("opus-rationale")
    assert sorted(line["key"] for line in lines) == campaign["expected_keys"]
    for line in lines:
        validate(line)
        assert line["schema"] == "qb.judgment/2"
        assert line["rationale"] == "La réponse cite le point attendu."
        assert line["model_version"] == SERVED
        assert line["prompt"]["system"] == LLM_RATIONALE_SYSTEM


def test_batches_of_25_fit_the_cost_cap(fake):
    """27 critères : un lot de 25 (estimé ≈ 2,06 $, sorties au plafond de 8 192 tokens) puis un
    lot de 2 ; 2,00 $ refuse le premier sans rien envoyer, 2,30 $ laisse passer les deux."""
    build_campaign(writing=9, criteria=CRITERIA)
    fake.batches.outcome = _rationale_outcome
    from slm_quality_bench.__main__ import main

    args = ["judge", "--campaign", CAMPAIGN, "--judge", "opus-rationale", "--max-cost-usd"]
    assert main([*args, "2.00"]) == 3
    assert fake.batches.created == []
    assert main([*args, "2.30"]) == 0
    assert [len(requests) for _, requests in fake.batches.created] == [25, 2]
    assert len(_lines("opus-rationale")) == 27
