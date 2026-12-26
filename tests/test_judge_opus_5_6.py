"""Story I : juge ``opus-5-6`` (Claude Opus 5.6) ajouté à côté d'``opus``, refus du modèle
(unité non jugée, comptée à part), erreur de conservation des données (arrêt sans réessai) et
``calibrate --jury``. Faux client Message Batches, aucun réseau."""

from __future__ import annotations

import hashlib
import json
from types import SimpleNamespace

import httpx2
import pytest

from slm_quality_bench.common import paths
from slm_quality_bench.common.config import load_judges
from slm_quality_bench.common.jsonl import read_jsonl, rewrite_jsonl
from slm_quality_bench.common.schemas import SchemaValidationError, validate
from slm_quality_bench.judge import commands
from slm_quality_bench.judge.commands import manifest_judge

from .judge_fakes import CAMPAIGN, FakeAnthropic, build_campaign, default_outcome, message
from .test_calibration_command import CAMPAIGN as CAL
from .test_calibration_command import MARGINS
from .test_calibration_command import _run as _calibrate
from .test_calibration_command import env, write_judge

FAKE_KEY = "cle-de-test-jamais-ecrite"
JUDGE_ID = "opus-5-6"
GUIDE = "https://platform.claude.com/docs/en/models/opus-5-6/migration-guide"
OPUS_HASH = "5c32f34b516aa8ad320ab03725aea22cfaa4102ec3c15b071cd82e988b1fcf0d"
# Rapport de calibration sans --jury sur la fixture ``env`` + opus, produit par le code d'avant
# la story I (relevé sur origin/main 60bf772) : la sortie par défaut ne doit pas bouger.
GOLDEN_JSON = "555fcb463d59175b7f770777f20c0ae656633d15144b2d93d0c912b779874ddb"
GOLDEN_MD = "d685a3632d43b4eda4425d379016aebb56f00e4fc8e09214b56f34122a782486"


# -- judges.yaml ----------------------------------------------------------------------------


def test_opus_5_6_shares_opus_settings_except_model():
    judges = load_judges(paths.judges_config_path())
    opus, new, replay = judges["opus"], judges[JUDGE_ID], judges["opus-5-6-replay"]
    assert new.model == "claude-opus-5-6" and opus.model == "claude-opus-5-5"
    assert new.kind == opus.kind == "anthropic_batch"
    assert new.endpoint == opus.endpoint
    assert new.settings == opus.settings
    assert new.settings["effort"] == "medium" and new.settings["thinking"] == {"type": "adaptive"}
    assert new.settings["max_tokens"] == 8192
    # Toute option hors model et prix est celle d'opus (batch_size 100 compris).
    skip = {"model", "prices"}
    assert {k: v for k, v in new.options.items() if k not in skip} == {
        k: v for k, v in opus.options.items() if k not in skip
    }
    assert new.options["batch_size"] == 100
    # Même prix qu'Opus 5.5, seuls la source et la date du relevé diffèrent.
    dated = {"source", "checked"}
    assert {k: v for k, v in new.prices.items() if k not in dated} == {
        k: v for k, v in opus.prices.items() if k not in dated
    }
    assert new.prices["input_per_mtok"] == 4.0 and new.prices["output_per_mtok"] == 20.0
    assert new.prices["batch_discount"] == 0.5
    assert str(new.prices["checked"]) == "2026-12-26"
    assert GUIDE in new.prices["source"]
    # Hachages : opus inchangé, opus-5-6 distinct (le modèle est bloquant), même gabarit.
    assert opus.config_hash == OPUS_HASH
    assert new.config_hash != opus.config_hash
    assert (
        manifest_judge(new)["prompt_template_hash"] == manifest_judge(opus)["prompt_template_hash"]
    )
    # Rejeu : alias, seul l'identifiant diffère.
    assert replay.settings == new.settings and replay.model == new.model
    assert replay.options == new.options


# -- Jugement : refus et conservation -------------------------------------------------------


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


def _judge(judge_id=JUDGE_ID):
    from slm_quality_bench.__main__ import main

    return main(["judge", "--campaign", CAMPAIGN, "--judge", judge_id, "--max-cost-usd", "50"])


def _lines(judge_id=JUDGE_ID):
    return read_jsonl(paths.judgment_path(CAMPAIGN, judge_id))


def _batches(judge_id=JUDGE_ID):
    return read_jsonl(paths.batches_path(CAMPAIGN, judge_id))


def _manifest_bytes(judge_id=JUDGE_ID):
    return paths.judgment_manifest_path(CAMPAIGN, judge_id).read_bytes()


def _log():
    return paths.log_path(CAMPAIGN, "judge").read_text(encoding="utf-8")


def _refused(details):
    reply = message("", stop_reason="refusal")
    if details is not None:
        reply.stop_details = details
    return SimpleNamespace(type="succeeded", message=reply)


def _refuse_c3(details):
    """Critère 3 refusé à chaque lot, les autres jugés normalement."""

    def outcome(params, number):
        if "Critère synthétique 3 ?" in params["messages"][0]["content"]:
            return _refused(details)
        return default_outcome(params, number)

    return outcome


def test_refusal_is_an_unjudged_unit_counted_in_the_manifest(fake):
    campaign = build_campaign(writing=2)
    fake.batches.outcome = _refuse_c3(SimpleNamespace(type="refusal", category="cyber"))
    assert _judge() == 0
    lines = {line["key"]: line for line in _lines()}
    assert sorted(lines) == campaign["expected_keys"]
    refused = {k: v for k, v in lines.items() if k.endswith("|c3")}
    assert len(refused) == 2
    for line in refused.values():
        validate(line)
        assert line["verdict"] is None  # jamais un verdict faux
        assert line["error"] == "refus du modèle (refusal)"
        assert line["refusal"] == {"category": "cyber"}
        assert line["attempts"] == 1  # écrit dès la première réponse, sans renvoi
        assert line["tokens"] == {"input": 1000, "output": 100}  # facturé malgré le refus
    for key, line in lines.items():
        if not key.endswith("|c3"):
            assert "refusal" not in line and line["verdict"] is True and line["error"] is None
    # Un seul lot : un refus n'est jamais renvoyé (il serait facturé à nouveau).
    assert [len(requests) for _, requests in fake.batches.created] == [8]
    assert {r["params"]["model"] for _, reqs in fake.batches.created for r in reqs} == {
        "claude-opus-5-6"
    }
    manifest = json.loads(_manifest_bytes())
    assert manifest["informative"]["refusals"] == 2
    validate(manifest)
    assert "8 ligne(s) écrite(s) dont 2 en erreur (2 refus du modèle)" in _log()
    assert "2 erreur(s) dont 2 refus" in _log()

    # Reprise : aucune unité refusée renvoyée, manifeste inchangé, aucun avertissement.
    before = _manifest_bytes()
    assert _judge() == 0
    assert len(fake.batches.created) == 1
    assert _manifest_bytes() == before
    assert "informative.refusals" not in _log()


@pytest.mark.parametrize(
    ("details", "expected"),
    [
        (None, None),  # attribut absent
        (SimpleNamespace(type="refusal"), None),  # catégorie absente
        ({"type": "refusal", "category": "bio"}, "bio"),  # dictionnaire
        (SimpleNamespace(category=""), None),  # catégorie vide
    ],
)
def test_refusal_category_is_read_tolerantly(fake, details, expected):
    build_campaign(writing=1)
    fake.batches.outcome = _refuse_c3(details)
    assert _judge() == 0
    (line,) = [line for line in _lines() if line["criterion"] == "c3"]
    assert line["refusal"] == {"category": expected}
    assert line["verdict"] is None


def test_refusal_is_never_resubmitted_while_other_unit_errors_are(fake):
    build_campaign(writing=1)

    def outcome(params, number):
        content = params["messages"][0]["content"]
        if number == 1 and "Critère synthétique 3 ?" in content:
            return _refused(SimpleNamespace(category="cyber"))
        if number == 1 and "Critère synthétique 2 ?" in content:
            return SimpleNamespace(type="succeeded", message=message("illisible"))
        return default_outcome(params, number)

    fake.batches.outcome = outcome
    assert _judge() == 0
    lines = {line["criterion"]: line for line in _lines()}
    assert lines["c3"]["refusal"] == {"category": "cyber"} and lines["c3"]["attempts"] == 1
    # Un verdict illisible reste renvoyé (échec propre à l'unité, max_attempts lots).
    assert lines["c2"]["error"] is None and lines["c2"]["attempts"] == 2
    assert "refusal" not in lines["c2"]
    assert [len(requests) for _, requests in fake.batches.created] == [4, 1]
    assert json.loads(_manifest_bytes())["informative"]["refusals"] == 1


def test_unreadable_judgment_lines_never_reset_the_refusal_count(fake):
    build_campaign(writing=1)
    fake.batches.outcome = _refuse_c3(None)
    assert _judge() == 0
    path = paths.judgment_path(CAMPAIGN, JUDGE_ID)
    raw = path.read_bytes().splitlines(keepends=True)
    path.write_bytes(raw[0] + b"{pas du json\n" + b"".join(raw[1:]))
    before = _manifest_bytes()
    manifest = json.loads(before)
    assert manifest["informative"]["refusals"] == 1
    assert _judge() == 1  # la relance refuse le fichier illisible avant tout jugement
    assert commands.count_refusals(path) is None
    # Appel direct (fin de lancement sur un fichier devenu illisible) : compteur intact.
    manifest_path = paths.judgment_manifest_path(CAMPAIGN, JUDGE_ID)
    commands.record_refusals(manifest_path, manifest, path)
    assert _manifest_bytes() == before and manifest["informative"]["refusals"] == 1


def test_refusal_count_failure_never_hides_the_original_error(fake, monkeypatch):
    build_campaign(writing=1)

    def outcome(params, number):
        if "Critère synthétique 3 ?" in params["messages"][0]["content"]:
            return _refused(None)
        return _retention_errored(params, number)

    def broken(*args, **kwargs):
        raise OSError("disque plein")

    fake.batches.outcome = outcome
    monkeypatch.setattr(commands, "update_informative", broken)
    assert _judge() == 1  # JudgeLaunchError (conservation), pas l'OSError du manifeste
    log = _log()
    assert GUIDE in log
    assert "Compteur de refus du manifeste non mis à jour (OSError)" in log


def test_judge_without_refusal_never_rewrites_its_manifest(fake):
    build_campaign(writing=1)
    assert _judge() == 0
    before = _manifest_bytes()
    assert "refusals" not in json.loads(before)["informative"]
    assert _judge() == 0
    assert _manifest_bytes() == before


_REQUEST = httpx2.Request("POST", "https://api.anthropic.com/v1/messages/batches")


def _bad_request(text):
    import anthropic

    response = httpx2.Response(400, request=_REQUEST, json={"error": {}})
    return anthropic.BadRequestError(text, response=response, body=None)


def test_retention_error_on_submission_stops_without_retry(fake):
    build_campaign(writing=1)
    calls = []

    def refused(*, requests):
        calls.append(requests)
        raise _bad_request("This model requires 30-day data Retention to be enabled")

    fake.batches.create = refused
    assert _judge() == 1
    assert len(calls) == 1
    assert _lines() == [] and _batches() == []
    log = _log()
    assert "conservation des données" in log and GUIDE in log
    assert "activer la conservation de 30 jours" in log and "sans réessai" in log
    assert "Retention to be enabled" not in log  # le texte de l'API n'est pas cité


def test_other_bad_request_keeps_the_generic_message(fake):
    build_campaign(writing=1)
    fake.batches.create = lambda *, requests: (_ for _ in ()).throw(_bad_request("autre"))
    assert _judge() == 1
    log = _log()
    assert "refusé par l'API (statut 400)" in log and GUIDE not in log


def _retention_errored(params, number):
    return SimpleNamespace(
        type="errored",
        error=SimpleNamespace(
            error=SimpleNamespace(
                type="invalid_request_error", message="zero data RETENTION is not allowed"
            )
        ),
    )


def test_retention_error_in_batch_results_stops_after_the_batch(fake):
    campaign = build_campaign(writing=1)
    fake.batches.outcome = _retention_errored
    assert _judge() == 1
    assert len(fake.batches.created) == 1  # aucun lot resoumis dans ce lancement
    assert _lines() == []  # aucune ligne error : les unités restent à juger
    collected = [b for b in _batches() if b["status"] == "collected"]
    assert len(collected) == 1 and set(collected[0]["outcomes"].values()) == {"transient"}
    assert GUIDE in _log() and f"lot {collected[0]['batch_id']}" in _log()
    # Conservation activée : la relance juge tout.
    fake.batches.outcome = default_outcome
    assert _judge() == 0
    assert sorted(line["key"] for line in _lines()) == campaign["expected_keys"]
    assert {line["attempts"] for line in _lines()} == {2}


# -- Schéma des lignes ----------------------------------------------------------------------


def _line(**overrides):
    record = {
        "schema": "qb.judgment/1",
        "key": "g|c1",
        "generation_key": "g",
        "manifest": "a" * 64,
        "criterion": "c1",
        "judge": JUDGE_ID,
        "verdict": None,
        "probability": None,
        "tokens": {"input": 1, "output": 1},
        "cost_usd": 0.0,
        "attempts": 3,
        "error": "refus du modèle (refusal)",
        "created_at": "2026-12-26T08:00:00Z",
    }
    record.update(overrides)
    return record


def test_refusal_field_is_optional_and_requires_an_error():
    validate(_line())  # ancienne ligne, sans refusal
    validate(_line(refusal={"category": None}))
    validate(_line(refusal={"category": "cyber"}))
    v2 = {**_line(schema="qb.judgment/2"), "rationale": None, "prompt": None}
    validate({**v2, "model_version": None, "refusal": {"category": "cyber"}})
    with pytest.raises(SchemaValidationError):
        validate({**v2, "model_version": None, "refusal": {"category": "cyber"}, "error": None})
    with pytest.raises(SchemaValidationError):
        validate(_line(verdict=True, error=None, refusal={"category": None}))
    with pytest.raises(SchemaValidationError):
        validate(_line(refusal={"category": None, "autre": 1}))
    with pytest.raises(SchemaValidationError):
        validate(_line(refusal=True))


# -- calibrate --jury ------------------------------------------------------------------------


def _add_opus(env, refused=()):
    """``opus`` (verdicts de haiku, « other » 0 et 1 contraires à l'humain) et ``opus-5-6``
    (verdicts de haiku, unités ``refused`` refusées)."""
    generation_hash = env["synthetic"].generation_hash
    opus = dict(env["verdicts"]["haiku"])
    for key in env["labeled"]["other"][:2]:
        opus[key] = (not env["human"][key], None, 0.01)
    write_judge(CAL, "opus", generation_hash, opus, batches=[0.5])
    if not refused:
        return
    new = dict(env["verdicts"]["haiku"])
    for key in refused:
        new[key] = (None, None, 0.01)
    write_judge(CAL, JUDGE_ID, generation_hash, new, batches=[0.5])
    path = paths.judgment_path(CAL, JUDGE_ID)
    lines = read_jsonl(path)
    for line in lines:
        if line["key"] in refused:
            line["error"] = "refus du modèle (refusal)"
            line["refusal"] = {"category": "cyber"}
            validate(line)
    rewrite_jsonl(path, lines)


def _cal_report():
    return json.loads(paths.calibration_report_path(CAL, ".json").read_text(encoding="utf-8"))


def _cal_markdown():
    return paths.calibration_report_path(CAL, ".md").read_text(encoding="utf-8")


def test_calibrate_without_jury_is_byte_identical(env):
    _add_opus(env)
    assert _calibrate("--cascade-margins", MARGINS) == 0
    for suffix, expected in ((".json", GOLDEN_JSON), (".md", GOLDEN_MD)):
        data = paths.calibration_report_path(CAL, suffix).read_bytes()
        assert hashlib.sha256(data).hexdigest() == expected, suffix
    assert "jury" not in _cal_report()


def test_calibrate_jury_lists_each_judge_with_its_agreement(env):
    refused = tuple(env["labeled"]["qwen"][:2])
    _add_opus(env, refused)
    assert _calibrate("--cascade-margins", MARGINS, "--jury", "opus,opus-5-6") == 0
    report = _cal_report()
    opus, new = report["jury"]["judges"]
    assert opus["id"] == "opus" and new["id"] == JUDGE_ID
    assert opus["status"] == new["status"] == "present"
    # opus : erreurs de haiku (qwen 4, other 1, other 7) et other 0.
    assert (opus["agreement"]["n"], opus["agreement"]["agree"]) == (20, 16)
    assert opus["refusals"] == 0 and opus["refusal_rate"] == 0.0
    # opus-5-6 : verdicts de haiku, deux unités étiquetées refusées, hors de l'accord.
    assert (new["agreement"]["n"], new["agreement"]["agree"]) == (18, 15)
    assert new["agreement"]["labeled_error"] == 2
    assert new["agreement"]["severe"] + new["agreement"]["lenient"] == 3
    assert new["lines"] == 96 and new["refusals"] == 2
    assert new["refusal_rate"] == pytest.approx(2 / 96)
    (pair,) = report["jury"]["pairs"]
    assert pair["judges"] == ["opus", JUDGE_ID]
    assert (pair["n"], pair["agree"]) == (94, 93)
    # Couverture : refus comptés à part des erreurs.
    config = next(c for c in report["configurations"] if c["id"] == JUDGE_ID)
    assert config["coverage"]["errors"] == 0 and config["coverage"]["refusals"] == 2
    assert config["coverage"]["verdicts"] == 94
    assert (
        "refusals" not in next(c for c in report["configurations"] if c["id"] == "opus")["coverage"]
    )
    markdown = _cal_markdown()
    assert "## Jury" in markdown
    assert "| `opus-5-6` | présent | 83,3" in markdown
    assert "| 2/96 (2,1" in markdown
    assert "| `opus` / `opus-5-6` | 94 | 98,9" in markdown
    assert "| 0 + 2 refus |" in markdown


def test_calibrate_jury_without_value_uses_the_default_jury(env):
    assert _calibrate("--jury") == 0
    judges = _cal_report()["jury"]["judges"]
    assert [j["id"] for j in judges] == ["opus", "mimo", "gemini-decision"]
    assert [j["status"] for j in judges] == ["absent", "present", "absent"]
    assert _cal_report()["jury"]["pairs"] == []


@pytest.mark.parametrize("value", ["opus,,mimo", "opus,opus", "Opus 5"])
def test_calibrate_invalid_jury_exits_2(env, value):
    assert _calibrate("--jury", value) == 2
    assert not paths.calibration_report_path(CAL, ".json").exists()
