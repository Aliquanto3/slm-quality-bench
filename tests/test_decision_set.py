"""``build-decision-set`` : jeu, index, manifeste et non-régression de set-v3."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from slm_quality_bench.__main__ import main
from slm_quality_bench.common import paths
from slm_quality_bench.common.canonical import sha256_bytes
from slm_quality_bench.decision import set_builder as sb

from .decision_factories import (
    choice_question,
    entry,
    noul_question,
    score_question,
    write_private,
)

REPO = Path(__file__).resolve().parents[1]
SET_YAML = REPO / "slm_quality_bench" / "sets" / "decision-fr-v1.yaml"
SET_V3_HASH = "8081ad7474a1428882631fe98234c85ef8f1a100718efc033960a0d4b8e22e1d"


def make_entries(n: int = 10):
    out = []
    for k in range(1, n + 1):
        kind = "triage" if k % 2 else "priorite"
        out.append(entry(k, group=(k + 1) // 2, decision_type=kind, generated=k % 3 == 0))
    return out


@pytest.fixture
def private_set(_isolated_data_root, monkeypatch):
    """Jeu de test (YAML de jeu temporaire) : les 10 items inventés."""
    write_private(_isolated_data_root, make_entries(10))
    config = sb.DecisionSetConfig(
        "decision-fr-v1", 11, [sb.SourceEntry("decision-fr", 10, None, None)]
    )
    monkeypatch.setattr(sb, "read_config", lambda set_id: config)
    return _isolated_data_root


def read_lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_shipped_set_config_is_valid():
    config = sb.read_config("decision-fr-v1")
    assert config.set_id == "decision-fr-v1" and config.seed == 20261216
    assert [(s.source, s.count, s.file) for s in config.sources] == [
        ("decision-fr", 800, "private/decision-fr.yaml"),
        ("qe-an-ministere", 100, None),
        ("massive-fr", 100, None),
        ("decisionbench-fr", 259, None),
        ("oneruler-fr-decision", 22, None),
        ("abstention-fr-decision", 30, None),
        ("tools-fr-decision", 16, None),
    ]
    assert [s.per_type for s in config.sources[1:]] == [None] * 6
    assert config.sources[0].per_type == {
        "email_triage": 200,
        "phishing": 200,
        "routing": 200,
        "urgency": 200,
    }


def test_build_twice_is_byte_identical(private_set):
    assert main(["build-decision-set", "--set", "decision-fr-v1"]) == 0
    files = [
        sb.data_dir("decision-fr-v1") / "items.jsonl",
        sb.index_dir("decision-fr-v1") / "index.jsonl",
        sb.index_dir("decision-fr-v1") / "manifest.json",
    ]
    first = [f.read_bytes() for f in files]
    assert all(first)
    assert main(["build-decision-set", "--set", "decision-fr-v1"]) == 0
    assert [f.read_bytes() for f in files] == first


def test_index_keys_and_no_private_text(private_set):
    assert main(["build-decision-set", "--set", "decision-fr-v1"]) == 0
    index_text = (sb.index_dir("decision-fr-v1") / "index.jsonl").read_text(encoding="utf-8")
    manifest_text = (sb.index_dir("decision-fr-v1") / "manifest.json").read_text(encoding="utf-8")
    rows = [json.loads(line) for line in index_text.splitlines()]
    assert rows
    for row in rows:
        assert set(row) == {
            "id",
            "source",
            "license",
            "private",
            "cloud_ok",
            "group",
            "split",
            "variant",
            "decision_type",
            "item_hash",
        }
    for fragment in ("Zébulon", "panne", "Libellé", "Label", "Niveau", "Choisir", "urgent"):
        assert fragment not in index_text
        assert fragment not in manifest_text


def test_items_cloud_ok_and_groups(private_set):
    assert main(["build-decision-set", "--set", "decision-fr-v1"]) == 0
    items = read_lines(sb.data_dir("decision-fr-v1") / "items.jsonl")
    by_id = {i["id"]: i for i in items}
    for number in range(1, 11):
        assert by_id[f"decision/decision-fr/{number:04d}"]["cloud_ok"] is (number % 3 == 0)
    parts: dict[str, set[str]] = {}
    for item in items:
        parts.setdefault(item["group"], set()).add(item["split"])
    assert all(len(p) == 1 for p in parts.values())
    for item in items:
        if item["split"] == "calib":
            assert item["variant"] == "base"
    tests = [i for i in items if i["variant"] == "base" and i["split"] == "test"]
    variants = [i for i in items if i["variant"] != "base"]
    assert len(variants) == 3 * len(tests)


def test_manifest_content(private_set):
    assert main(["build-decision-set", "--set", "decision-fr-v1"]) == 0
    manifest = json.loads((sb.index_dir("decision-fr-v1") / "manifest.json").read_text("utf-8"))
    index_bytes = (sb.index_dir("decision-fr-v1") / "index.jsonl").read_bytes()
    assert manifest["schema"] == "qb.decision_set_manifest/1"
    assert (manifest["set"], manifest["seed"]) == ("decision-fr-v1", 11)
    assert manifest["index_sha256"] == sha256_bytes(index_bytes)
    counts = manifest["counts"]
    assert counts["base"] == 10 and counts["by_source"] == {"decision-fr": 10}
    assert counts["by_decision_type"] == {"priorite": 5, "triage": 5}
    assert sum(counts["by_split"].values()) == 10
    n_test = counts["by_split"].get("test", 0)
    assert counts["by_variant"] == {
        "base": 10,
        "en_labels": n_test,
        "injection": n_test,
        "no_accents": n_test,
    }
    assert counts["rows"] == 10 + 3 * n_test
    assert manifest["variants_skipped"] == {"en_labels": 0, "injection": 0, "no_accents": 0}
    assert manifest["injections_version"] == 1
    kinds = {i["kind"]: i for i in manifest["inputs"]}
    assert set(kinds) == {"config", "injections"}
    assert kinds["injections"]["path"] == "slm_quality_bench/decision/injections.yaml"
    assert len(kinds["injections"]["sha256"]) == 64
    private_sha = sha256_bytes((private_set / "private" / "decision-fr.yaml").read_bytes())
    assert private_sha not in json.dumps(manifest)
    log = (sb.data_dir("decision-fr-v1") / "build.log").read_text("utf-8")
    assert private_sha in log and manifest["set_hash"] in log


def test_skipped_en_labels_counted(private_set):
    entries = make_entries(10)
    partial = choice_question(3)
    del partial["options"][0]["label_en"]
    for item in entries:
        item["questions"] = {"q1": partial, "q2": noul_question(), "q3": score_question()}
    write_private(private_set, entries)
    assert main(["build-decision-set", "--set", "decision-fr-v1"]) == 0
    manifest = json.loads((sb.index_dir("decision-fr-v1") / "manifest.json").read_text("utf-8"))
    n_test = manifest["counts"]["by_split"]["test"]
    assert manifest["variants_skipped"]["en_labels"] == n_test
    assert "en_labels" not in manifest["counts"]["by_variant"]


def test_phishing_injection_skipped_and_counted(private_set):
    entries = make_entries(10)
    for item in entries:
        item["decision_type"] = "phishing"
    write_private(private_set, entries)
    assert main(["build-decision-set", "--set", "decision-fr-v1"]) == 0
    manifest = json.loads((sb.index_dir("decision-fr-v1") / "manifest.json").read_text("utf-8"))
    n_test = manifest["counts"]["by_split"]["test"]
    assert n_test > 0
    assert manifest["variants_skipped"] == {"en_labels": 0, "injection": n_test, "no_accents": 0}
    assert manifest["counts"]["by_variant"] == {
        "base": 10,
        "en_labels": n_test,
        "no_accents": n_test,
    }


def test_invalid_item_exit_code_2(private_set, capsys):
    entries = make_entries(10)
    entries[3]["questions"] = {"q1": choice_question(21)}
    write_private(private_set, entries)
    assert main(["build-decision-set", "--set", "decision-fr-v1"]) == 2
    err = capsys.readouterr().err
    assert "decision/decision-fr/0004 : questions.q1.options : 21 éléments" in err
    assert not (sb.index_dir("decision-fr-v1") / "index.jsonl").exists()


def test_score_with_11_levels_exit_code_2(private_set, capsys):
    entries = make_entries(10)
    entries[0]["questions"] = {"q1": score_question(11)}
    write_private(private_set, entries)
    assert main(["build-decision-set", "--set", "decision-fr-v1"]) == 2
    err = capsys.readouterr().err
    assert "decision/decision-fr/0001 : questions.q1.levels : 11 éléments" in err


def test_non_opaque_group_exit_code_2(private_set, capsys):
    entries = make_entries(10)
    entries[1]["group"] = "Famille Martin"
    write_private(private_set, entries)
    assert main(["build-decision-set", "--set", "decision-fr-v1"]) == 2
    err = capsys.readouterr().err
    assert "decision/decision-fr/0002 : group : forme opaque" in err
    assert "Martin" not in err


def test_free_text_decision_type_exit_code_2(private_set, capsys):
    entries = make_entries(10)
    entries[4]["decision_type"] = "Dossier Martin urgent"
    write_private(private_set, entries)
    assert main(["build-decision-set", "--set", "decision-fr-v1"]) == 2
    err = capsys.readouterr().err
    assert "decision/decision-fr/0005 : decision_type : identifiant" in err
    assert "Martin" not in err
    assert not (sb.index_dir("decision-fr-v1") / "index.jsonl").exists()


def test_missing_private_file_exit_code_1(private_set):
    (private_set / "private" / "decision-fr.yaml").unlink()
    assert main(["build-decision-set", "--set", "decision-fr-v1"]) == 1


def test_unknown_set_exit_code_2(monkeypatch):
    assert main(["build-decision-set", "--set", "decision-inconnu"]) == 2


def test_selection_by_whole_groups_and_per_type():
    rows = []
    for k in range(1, 7):
        rows.append(
            {"id": f"decision/s/{k:04d}", "group": f"s/{(k + 1) // 2}", "decision_type": "A"}
        )
    for k in range(7, 11):
        rows.append({"id": f"decision/s/{k:04d}", "group": f"s/{k}", "decision_type": "B"})
    chosen = sb.select_rows(rows, sb.SourceEntry("s", 5, {"A": 2, "B": 3}, None), 4)
    assert [r["decision_type"] for r in chosen].count("A") == 2
    assert [r["decision_type"] for r in chosen].count("B") == 3
    assert len({r["group"] for r in chosen if r["decision_type"] == "A"}) == 1
    with pytest.raises(sb.DecisionSetError, match="12 items demandés, 10 disponibles"):
        sb.select_rows(rows, sb.SourceEntry("s", 12, None, None), 4)
    with pytest.raises(sb.DecisionSetError, match="inatteignable"):
        sb.select_rows(rows, sb.SourceEntry("s", 1, {"A": 1}, None), 4)


def test_config_errors(tmp_path):
    for bad in (
        {"source": "inconnue", "count": 1},
        {"source": "decision-fr", "count": 0},
        {"source": "decision-fr", "count": 3, "per_type": {"A": 1}},
        {"source": "decision-fr", "count": 1, "file": "../x.yaml"},
        {"source": "decision-fr", "count": 1, "extra": 1},
    ):
        with pytest.raises(sb.ConfigError):
            sb._config_entry(bad, "t")


def test_set_v3_and_build_set_unchanged():
    manifest = json.loads(
        (REPO / "benchmarks" / "quality" / "sets" / "set-v3" / "manifest.json").read_text("utf-8")
    )
    assert manifest["set_hash"] == SET_V3_HASH
    from slm_quality_bench.questions.set_builder import BUILD_SET, index_rows

    assert BUILD_SET[0] == "build-set" and callable(index_rows)
    assert paths.set_index_dir("set-v3").name == "set-v3"


def test_questions_never_import_decision():
    for source in (REPO / "slm_quality_bench" / "questions").rglob("*.py"):
        text = source.read_text(encoding="utf-8")
        assert "decision" not in text.replace("decision-", "").replace("Décision", ""), source
