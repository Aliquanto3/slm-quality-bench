"""Conversion des questions fermées de set-v3 en items de décision (questions inventées)."""

from __future__ import annotations

import json
import logging

import pytest

from slm_quality_bench.__main__ import main
from slm_quality_bench.common import paths
from slm_quality_bench.common.canonical import sha256_bytes
from slm_quality_bench.common.jsonl import rewrite_jsonl
from slm_quality_bench.decision import convert_set as cs
from slm_quality_bench.decision import items as di
from slm_quality_bench.decision import set_builder as sb
from slm_quality_bench.decision import sources as ds

NOUL_INSTRUCTIONS = "La réponse à la question figure-t-elle dans le texte ?"  # 54 caractères


def question(source: str, number: int, content: str = "Texte inventé.", **extra) -> dict:
    usage = {
        "oneruler-fr-niah": "rag",
        "oneruler-fr-none": "abstention",
        "abstention-fr": "abstention",
        "tools-fr": "tools",
    }.get(source, source)
    base = {
        "id": f"{usage}/{source}/{number:04d}",
        "source": source,
        "messages": [{"role": "user", "content": content}],
        "tools": None,
        "target": None,
    }
    return {**base, **extra}


def tool(name: str, description: str = "") -> dict:
    return {"type": "function", "function": {"name": name, "description": description}}


def tools_question(number: int, names: list[str], called: str, **extra) -> dict:
    return question(
        "tools-fr",
        number,
        "Quelle météo à Lyon ?",
        tools=[tool(name, f"Outil {name}.") for name in names],
        target=[{called: {"ville": ["Lyon"]}}],
        **extra,
    )


def convert(slug: str, questions: list[dict]):
    conversion = next(c for c in cs.CONVERSIONS if c.slug == slug)
    return cs.convert_questions(conversion, questions)


def build(slug: str, entries: list[dict]) -> list[dict]:
    info = ds.SOURCES[slug]
    return [
        di.finalize({**di.normalize_entry(entry, info, rank + 1), "split": "calib"})
        for rank, entry in enumerate(entries)
    ]


def test_registry_of_conversions():
    assert {c.slug for c in cs.CONVERSIONS} == {
        "oneruler-fr-decision",
        "abstention-fr-decision",
        "tools-fr-decision",
    }
    one, abstention, tools = (ds.SOURCES[c.slug] for c in cs.CONVERSIONS)
    assert (one.license, one.private, one.cloud_ok) == ("MIT", False, True)
    assert (abstention.license, abstention.private, abstention.cloud_ok) == ("private", True, False)
    assert (tools.license, tools.private, tools.cloud_ok) == ("private", True, False)
    assert {s.slug: s.producer for s in (one, abstention, tools)} == {
        "oneruler-fr-decision": "decision/convert_set.py",
        "abstention-fr-decision": "decision/convert_set.py",
        "tools-fr-decision": "decision/convert_set.py",
    }
    assert set(ds.LOADERS) >= {c.slug for c in cs.CONVERSIONS}


def test_oneruler_becomes_a_public_noul():
    entries, skipped = convert(
        "oneruler-fr-decision",
        [
            question("oneruler-fr-none", 1, "Texte A sans l'aiguille."),
            question("oneruler-fr-niah", 1, "Texte B avec l'aiguille."),
            question("oneruler-fr-niah", 2, "Texte C avec l'aiguille."),
            question("piaf", 1),  # autre source : ignorée
        ],
    )
    assert skipped == {}
    # tri par identifiant : « abstention/oneruler-fr-none/0001 » avant « rag/oneruler-fr-niah/… »
    assert [e["origin_question_id"] for e in entries] == [
        "abstention/oneruler-fr-none/0001",
        "rag/oneruler-fr-niah/0001",
        "rag/oneruler-fr-niah/0002",
    ]
    assert [e["questions"]["q1"]["answer"] for e in entries] == [False, True, True]
    assert {e["questions"]["q1"]["instructions"] for e in entries} == {NOUL_INSTRUCTIONS}
    assert entries[0]["state"] == "Texte A sans l'aiguille."
    rows = build("oneruler-fr-decision", entries)
    for row in rows:
        di.validate_item(row)
        assert (row["license"], row["private"], row["cloud_ok"]) == ("MIT", False, True)
        assert row["decision_type"] == "abstention"
    assert rows[1]["id"] == "decision/oneruler-fr-decision/0002"
    assert rows[1]["group"] == "oneruler-fr-decision/0002"
    assert rows[1]["origin_question_id"] == "rag/oneruler-fr-niah/0001"


def test_abstention_fr_is_private_not_cloud_and_all_false():
    logger = logging.getLogger("slm_quality_bench.decision.convert_set")
    records: list[logging.LogRecord] = []

    class Capture(logging.Handler):
        def emit(self, record):
            records.append(record)

    handler = Capture(level=logging.INFO)
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    try:
        entries, skipped = convert(
            "abstention-fr-decision", [question("abstention-fr", n) for n in (1, 2, 3)]
        )
        cs._report(
            next(c for c in cs.CONVERSIONS if c.slug == "abstention-fr-decision"), entries, {}
        )
    finally:
        logger.removeHandler(handler)
    assert skipped == {}
    rows = build("abstention-fr-decision", entries)
    for row in rows:
        di.validate_item(row)
        assert (row["license"], row["private"], row["cloud_ok"]) == ("private", True, False)
        assert row["questions"]["q1"] == {
            "type": "noul",
            "instructions": "Le texte fourni permet-il de répondre ?",
            "answer": False,
        }
        assert row["origin_question_id"].startswith("abstention/abstention-fr/")
        assert row["group"] == f"abstention-fr-decision/{row['id'][-4:]}"
    warnings = [r.getMessage() for r in records if r.levelno == logging.WARNING]
    assert warnings == [
        "abstention-fr-decision : toutes les réponses (3) tombent du même côté (non) ; la source "
        "ne mesure pas l'abstention, seulement la reconnaissance d'un seul cas"
    ]


def test_mixed_answers_are_not_flagged():
    entries, _ = convert(
        "oneruler-fr-decision",
        [question("oneruler-fr-none", 1), question("oneruler-fr-niah", 1)],
    )
    records: list[logging.LogRecord] = []
    logger = logging.getLogger("slm_quality_bench.decision.convert_set")

    class Capture(logging.Handler):
        def emit(self, record):
            records.append(record)

    handler = Capture(level=logging.INFO)
    logger.addHandler(handler)
    try:
        cs._report(next(c for c in cs.CONVERSIONS if c.slug == "oneruler-fr-decision"), entries, {})
    finally:
        logger.removeHandler(handler)
    assert [r for r in records if r.levelno == logging.WARNING] == []


def test_tools_fr_becomes_a_private_choice_with_its_origin_id():
    entries, skipped = convert(
        "tools-fr-decision",
        [tools_question(7, ["get_weather", "send_mail", "get_time"], "send_mail")],
    )
    assert skipped == {}
    (row,) = build("tools-fr-decision", entries)
    di.validate_item(row)
    assert row["origin_question_id"] == "tools/tools-fr/0007"
    assert (row["private"], row["cloud_ok"], row["license"]) == (True, False, "private")
    assert row["decision_type"] == "tool_choice"
    assert row["group"] == "tools-fr-decision/0001" and row["state"] == "Quelle météo à Lyon ?"
    q1 = row["questions"]["q1"]
    assert q1["type"] == "choice" and q1["instructions"] == "Quel outil appeler en premier ?"
    assert q1["options"] == [
        {"key": "A", "label": "get_weather", "description": "Outil get_weather."},
        {"key": "B", "label": "send_mail", "description": "Outil send_mail."},
        {"key": "C", "label": "get_time", "description": "Outil get_time."},
    ]
    assert q1["answer"] == "B"


def test_tools_first_called_and_dotted_names():
    parallel = tools_question(1, ["a_b", "c"], "c")
    parallel["target"] = [{"c": {}}, {"a_b": {}}]  # le premier appel fait foi
    dotted = tools_question(2, ["a_b", "c"], "a.b")  # BFCL écrit « a.b », l'outil « a_b »
    no_description = question(
        "tools-fr", 3, "x", tools=[tool("p"), {"name": "q"}], target=[{"q": {}}]
    )
    entries, skipped = convert("tools-fr-decision", [parallel, dotted, no_description])
    assert skipped == {}
    assert [e["questions"]["q1"]["answer"] for e in entries] == ["B", "A", "B"]
    assert entries[2]["questions"]["q1"]["options"] == [
        {"key": "A", "label": "p"},
        {"key": "B", "label": "q"},
    ]


def test_tools_skips_are_counted_by_reason():
    names21 = [f"fn_{n}" for n in range(21)]
    names20 = [f"fn_{n}" for n in range(20)]
    long_name = "x" * 65
    questions = [
        tools_question(1, names21, "fn_0"),
        tools_question(2, ["only"], "only"),
        tools_question(3, ["a", "b"], "z"),
        tools_question(4, ["a", long_name], "a"),
        tools_question(5, ["a", "a"], "a"),
        tools_question(6, names20, "fn_19"),
        question(
            "tools-fr",
            7,
            "x",
            tools=[{"function": {"description": "sans nom"}}] * 2,
            target=[{"a": {}}],
        ),
        question("tools-fr", 8, "  ", tools=[tool("a"), tool("b")], target=[{"a": {}}]),
    ]
    entries, skipped = convert("tools-fr-decision", questions)
    assert skipped == {
        "libelle_trop_long": 1,
        "libelles_doubles": 1,
        "moins_de_2_outils": 1,
        "outil_illisible": 1,
        "plus_de_20_outils": 1,
        "reponse_hors_outils": 1,
        "sans_message": 1,
    }
    assert len(entries) == 1 and len(entries[0]["questions"]["q1"]["options"]) == 20
    assert entries[0]["questions"]["q1"]["answer"] == "T"
    assert entries[0]["id"] == "decision/tools-fr-decision/0006"  # numéro de la question d'origine
    di.validate_item(build("tools-fr-decision", entries)[0])


@pytest.mark.parametrize("chars,kept", [(24000 - 54, True), (24001 - 54, False)])
def test_items_over_6000_estimated_tokens_are_skipped(chars, kept):
    """6 000 tokens = 24 000 caractères (état + consigne) : la borne est incluse."""
    entries, skipped = convert(
        "oneruler-fr-decision", [question("oneruler-fr-niah", 1, "x" * chars)]
    )
    if kept:
        assert skipped == {} and len(entries) == 1
        assert di.estimate_tokens({**entries[0]}) == 6000
    else:
        assert entries == [] and skipped == {"plus_de_6000_tokens": 1}


def test_skipped_item_does_not_shift_the_numbers():
    entries, skipped = convert(
        "oneruler-fr-decision",
        [
            question("oneruler-fr-niah", 1, "x" * 30000),
            question("oneruler-fr-niah", 2, "court"),
        ],
    )
    assert skipped == {"plus_de_6000_tokens": 1}
    assert [e["id"] for e in entries] == ["decision/oneruler-fr-decision/0002"]


# --- jeu complet : chargeurs, manifeste, journal --------------------------------------------


@pytest.fixture
def set_v3(_isolated_data_root):
    """set-v3 inventé sous la racine de données isolée (jamais le vrai)."""
    questions = [
        question("oneruler-fr-niah", 1, "Texte long. " * 3000),  # > 6 000 tokens
        question("oneruler-fr-niah", 2, "Court texte A."),
        question("oneruler-fr-none", 1, "Court texte B."),
        question("abstention-fr", 1, "Texte privé 1."),
        question("abstention-fr", 2, "Texte privé 2."),
        tools_question(1, ["a", "b"], "b"),
        tools_question(2, ["solo"], "solo"),
    ]
    path = paths.set_questions_path("set-v3")
    rewrite_jsonl(path, questions)
    return path


def converted_config(count_one: int = 2):
    entries = [
        sb.SourceEntry("oneruler-fr-decision", count_one, None, None),
        sb.SourceEntry("abstention-fr-decision", 2, None, None),
        sb.SourceEntry("tools-fr-decision", 1, None, None),
    ]
    return sb.DecisionSetConfig("decision-fr-v1", 5, entries)


def test_skipped_items_are_counted_in_the_manifest_and_private_digest_stays_out(set_v3):
    built = sb.prepare_decision_set("decision-fr-v1", converted_config())
    manifest = built.manifest_base
    assert manifest["items_skipped"] == {
        "oneruler-fr-decision": {"plus_de_6000_tokens": 1},
        "tools-fr-decision": {"moins_de_2_outils": 1},
    }
    assert manifest["counts"]["by_source"] == {
        "abstention-fr-decision": 2,
        "oneruler-fr-decision": 2,
        "tools-fr-decision": 1,
    }
    digest = sha256_bytes(set_v3.read_bytes())
    assert built.private_files == {
        "abstention-fr-decision:set-v3/questions.jsonl": digest,
        "tools-fr-decision:set-v3/questions.jsonl": digest,
    }
    assert digest not in json.dumps(manifest)
    rows = {row["source"]: row for row in built.rows if row["variant"] == "base"}
    assert rows["tools-fr-decision"]["cloud_ok"] is False
    assert rows["oneruler-fr-decision"]["cloud_ok"] is True


def test_build_writes_digests_to_the_log_only_and_is_reproducible(set_v3, monkeypatch):
    monkeypatch.setattr(sb, "read_config", lambda set_id: converted_config())
    assert main(["build-decision-set", "--set", "decision-fr-v1"]) == 0
    files = [
        sb.data_dir("decision-fr-v1") / "items.jsonl",
        sb.index_dir("decision-fr-v1") / "index.jsonl",
        sb.index_dir("decision-fr-v1") / "manifest.json",
    ]
    first = [f.read_bytes() for f in files]
    assert main(["build-decision-set", "--set", "decision-fr-v1"]) == 0
    assert [f.read_bytes() for f in files] == first
    digest = sha256_bytes(set_v3.read_bytes())
    log = (sb.data_dir("decision-fr-v1") / "build.log").read_text("utf-8")
    assert f"fichier privé tools-fr-decision:set-v3/questions.jsonl sha256 {digest}" in log
    assert digest not in files[1].read_text("utf-8") + files[2].read_text("utf-8")
    index = [json.loads(line) for line in files[1].read_text("utf-8").splitlines()]
    assert all("origin_question_id" not in line and "state" not in line for line in index)
    manifest = json.loads(files[2].read_text("utf-8"))
    assert manifest["items_skipped"]["oneruler-fr-decision"] == {"plus_de_6000_tokens": 1}


def test_public_conversion_cites_the_set_manifest_when_present(set_v3):
    manifest_path = paths.set_manifest_path("set-v3")
    manifest_path.parent.mkdir(parents=True)
    manifest_path.write_bytes(b'{"set": "set-v3"}\r\n')
    built = sb.prepare_decision_set("decision-fr-v1", converted_config())
    inputs = [i for i in built.manifest_base["inputs"] if i.get("source")]
    assert inputs == [
        {
            "source": "oneruler-fr-decision",
            "kind": "set_manifest",
            "path": "benchmarks/quality/sets/set-v3/manifest.json",
            "sha256": sha256_bytes(b'{"set": "set-v3"}\n'),
        }
    ]


def test_missing_set_v3_is_a_missing_source_not_a_crash(_isolated_data_root, monkeypatch, capsys):
    monkeypatch.setattr(sb, "read_config", lambda set_id: converted_config())
    assert main(["build-decision-set", "--set", "decision-fr-v1"]) == 1
    err = capsys.readouterr().err
    assert "oneruler-fr-decision : jeu set-v3 absent" in err and "rien n'est écrit" in err
    assert not sb.index_dir("decision-fr-v1").exists()
