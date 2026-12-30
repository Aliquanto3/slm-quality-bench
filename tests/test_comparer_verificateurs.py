"""Tests de ``comparer_verificateurs.py`` : valeurs attendues en dur, aucun réseau."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import yaml

SCRIPT = (
    Path(__file__).resolve().parent.parent
    / "docs"
    / "mesures"
    / "decision-fr-redaction"
    / "comparer_verificateurs.py"
)
_spec = importlib.util.spec_from_file_location("comparer_verificateurs", SCRIPT)
cv = importlib.util.module_from_spec(_spec)
sys.modules["comparer_verificateurs"] = cv
_spec.loader.exec_module(cv)


def _write_jsonl(path: Path, rows: list[dict]) -> Path:
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
    return path


def _sample_reference() -> list[dict]:
    return [
        {"key": "i1|q1", "author_answer": "B", "has_error": True},
        {"key": "i2|q1", "author_answer": True, "has_error": True},
        {"key": "i3|q1", "author_answer": "A", "has_error": True},
        {"key": "i4|q1", "author_answer": "C", "has_error": False},
        {"key": "i5|q1", "author_answer": False, "has_error": False},
    ]


def test_trois_candidats_paires_et_regle_de_choix(tmp_path):
    ref_path = _write_jsonl(tmp_path / "ref.jsonl", _sample_reference())

    # mimo : repère i1 et i2 (2/3), 1 fausse alerte (i4), 0 illisible, coût 0.30, durée 3.0
    mimo_path = _write_jsonl(
        tmp_path / "mimo_answers.jsonl",
        [
            {"key": "i1|q1", "answer": "A", "cost_usd": 0.10, "duration_s": 1.0},
            {"key": "i2|q1", "answer": False, "cost_usd": 0.10, "duration_s": 1.0},
            {"key": "i3|q1", "answer": "A", "cost_usd": 0.10, "duration_s": 1.0},
            {"key": "i4|q1", "answer": "B", "cost_usd": 0.0, "duration_s": 0.0},
            {"key": "i5|q1", "answer": False, "cost_usd": 0.0, "duration_s": 0.0},
        ],
    )
    # alpha : repère i1 et i3 (2/3), 0 fausse alerte, 1 illisible (i2), coût 0.20, durée 2.0
    alpha_path = _write_jsonl(
        tmp_path / "alpha_answers.jsonl",
        [
            {"key": "i1|q1", "answer": "A", "cost_usd": 0.05, "duration_s": 0.5},
            {"key": "i2|q1", "answer": None, "cost_usd": 0.05, "duration_s": 0.5},
            {"key": "i3|q1", "answer": "B", "cost_usd": 0.05, "duration_s": 0.5},
            {"key": "i4|q1", "answer": "C", "cost_usd": 0.05, "duration_s": 0.5},
            {"key": "i5|q1", "answer": False, "cost_usd": 0.0, "duration_s": 0.0},
        ],
    )
    # beta : repère i1 seul (1/3), 0 fausse alerte, 1 absent (i5), coût 0.10, durée 1.5
    beta_path = _write_jsonl(
        tmp_path / "beta_answers.jsonl",
        [
            {"key": "i1|q1", "answer": "C", "cost_usd": 0.025, "duration_s": 0.5},
            {"key": "i2|q1", "answer": True, "cost_usd": 0.025, "duration_s": 0.5},
            {"key": "i3|q1", "answer": "A", "cost_usd": 0.025, "duration_s": 0.5},
            {"key": "i4|q1", "answer": "C", "cost_usd": 0.025, "duration_s": 0.0},
        ],
    )

    out_json = tmp_path / "report.json"
    code = cv.main(
        [
            "--reference",
            str(ref_path),
            "--answers",
            f"mimo={mimo_path}",
            "--answers",
            f"alpha={alpha_path}",
            "--answers",
            f"beta={beta_path}",
            "--json",
            "--output",
            str(out_json),
        ]
    )
    assert code == 0
    report = json.loads(out_json.read_text(encoding="utf-8"))
    assert report["baseline"] == "mimo"
    assert report["baseline_errors_detected"] == 2
    assert report["reference_total"] == 5
    assert report["errors_total"] == 3
    assert report["valid_total"] == 2

    by_id = {c["id"]: c for c in report["candidates"]}
    assert by_id["mimo"] == {
        "id": "mimo",
        "kind": "candidate",
        "errors_detected": 2,
        "errors_total": 3,
        "false_alerts": 1,
        "valid_total": 2,
        "unreadable_or_refusal": 0,
        "cost_usd": 0.3,
        "duration_s": 3.0,
    }
    assert by_id["alpha"] == {
        "id": "alpha",
        "kind": "candidate",
        "errors_detected": 2,
        "errors_total": 3,
        "false_alerts": 0,
        "valid_total": 2,
        "unreadable_or_refusal": 1,
        "cost_usd": 0.2,
        "duration_s": 2.0,
    }
    assert by_id["beta"] == {
        "id": "beta",
        "kind": "candidate",
        "errors_detected": 1,
        "errors_total": 3,
        "false_alerts": 0,
        "valid_total": 2,
        "unreadable_or_refusal": 1,
        "cost_usd": 0.1,
        "duration_s": 1.5,
    }

    pairs_by_id = {p["id"]: p for p in report["pairs"]}
    assert len(pairs_by_id) == 6
    assert pairs_by_id["mimo+alpha:union"]["errors_detected"] == 3
    assert pairs_by_id["mimo+alpha:union"]["false_alerts"] == 1
    assert pairs_by_id["mimo+alpha:union"]["unreadable_or_refusal"] == 1
    assert pairs_by_id["mimo+alpha:union"]["cost_usd"] == 0.5
    assert pairs_by_id["mimo+alpha:union"]["duration_s"] == 5.0

    assert pairs_by_id["mimo+alpha:intersection"]["errors_detected"] == 1
    assert pairs_by_id["mimo+alpha:intersection"]["false_alerts"] == 0
    assert pairs_by_id["mimo+alpha:intersection"]["unreadable_or_refusal"] == 1

    assert pairs_by_id["alpha+beta:union"]["errors_detected"] == 2
    assert pairs_by_id["alpha+beta:union"]["false_alerts"] == 0
    assert pairs_by_id["alpha+beta:union"]["unreadable_or_refusal"] == 2
    assert pairs_by_id["alpha+beta:union"]["cost_usd"] == 0.3

    assert report["choice"]["best_candidate"]["id"] == "alpha"
    assert report["choice"]["best_candidate_non_baseline"]["id"] == "alpha"
    assert report["choice"]["best_overall"]["id"] == "alpha"


def test_departage_au_cout_en_cas_degalite(tmp_path):
    ref = _sample_reference()[:2]  # 2 erreurs
    cands = {
        "mimo": {
            "i1|q1": {"answer": "A", "cost_usd": 0.50, "duration_s": 1.0},
            "i2|q1": {"answer": False, "cost_usd": 0.50, "duration_s": 1.0},
        },
        "cher": {
            "i1|q1": {"answer": "A", "cost_usd": 0.40, "duration_s": 1.0},
            "i2|q1": {"answer": False, "cost_usd": 0.40, "duration_s": 1.0},
        },
        "sobre": {
            "i1|q1": {"answer": "A", "cost_usd": 0.10, "duration_s": 1.0},
            "i2|q1": {"answer": False, "cost_usd": 0.10, "duration_s": 1.0},
        },
    }
    report = cv.compare(ref, cands, baseline="mimo")
    assert report["choice"]["best_candidate"]["id"] == "sobre"
    assert report["choice"]["best_candidate_non_baseline"]["id"] == "sobre"
    assert report["choice"]["best_overall"]["id"] == "sobre"


def test_aucun_candidat_hors_baseline_natteint_baseline(tmp_path, capsys):
    ref_path = tmp_path / "ref.yaml"
    ref_path.write_text(
        yaml.safe_dump(_sample_reference()[:2], allow_unicode=True),
        encoding="utf-8",
    )
    mimo_path = _write_jsonl(
        tmp_path / "mimo.jsonl",
        [
            {"key": "i1|q1", "answer": "A", "cost_usd": 0.1},
            {"key": "i2|q1", "answer": False, "cost_usd": 0.1},
        ],
    )
    faible_path = _write_jsonl(
        tmp_path / "faible.jsonl",
        [
            {"key": "i1|q1", "answer": "A", "cost_usd": 0.01},
            {"key": "i2|q1", "answer": True, "cost_usd": 0.01},
        ],
    )
    code = cv.main(
        [
            "--reference",
            str(ref_path),
            "--answers",
            f"mimo={mimo_path}",
            "--answers",
            f"faible={faible_path}",
        ]
    )
    assert code == 0
    md = capsys.readouterr().out
    assert "# Comparatif des vérificateurs" in md
    assert "## Candidats" in md
    assert "## Paires" in md
    assert "aucun candidat hors baseline n'atteint la baseline" in md


def test_erreurs_cli_code_2(tmp_path, capsys):
    ref_path = _write_jsonl(tmp_path / "ref.jsonl", _sample_reference()[:1])
    ans_path = _write_jsonl(tmp_path / "a.jsonl", [{"key": "i1|q1", "answer": "A"}])

    # Fichier de référence absent
    assert (
        cv.main(["--reference", str(tmp_path / "nope.jsonl"), "--answers", f"mimo={ans_path}"]) == 2
    )
    assert "introuvable" in capsys.readouterr().err

    # Format --answers invalide
    assert cv.main(["--reference", str(ref_path), "--answers", "mimo_sans_egal"]) == 2
    assert "Format --answers invalide" in capsys.readouterr().err

    # Candidat en double
    assert (
        cv.main(
            [
                "--reference",
                str(ref_path),
                "--answers",
                f"mimo={ans_path}",
                "--answers",
                f"mimo={ans_path}",
            ]
        )
        == 2
    )
    assert "en double" in capsys.readouterr().err

    # Baseline absente des candidats
    assert cv.main(["--reference", str(ref_path), "--answers", f"autre={ans_path}"]) == 2
    assert "absente des candidats" in capsys.readouterr().err

    # Clé en double dans les réponses
    dup_path = _write_jsonl(
        tmp_path / "dup.jsonl",
        [{"key": "i1|q1", "answer": "A"}, {"key": "i1|q1", "answer": "B"}],
    )
    assert cv.main(["--reference", str(ref_path), "--answers", f"mimo={dup_path}"]) == 2
    assert "clé en double" in capsys.readouterr().err

    # Clé en double dans la référence
    dup_ref = _write_jsonl(
        tmp_path / "dup_ref.jsonl",
        [
            {"key": "i1|q1", "author_answer": "B", "has_error": True},
            {"key": "i1|q1", "author_answer": "B", "has_error": False},
        ],
    )
    assert cv.main(["--reference", str(dup_ref), "--answers", f"mimo={ans_path}"]) == 2
    assert "en double" in capsys.readouterr().err

    # JSON invalide dans un fichier de réponses
    bad_json = tmp_path / "bad.jsonl"
    bad_json.write_text("{pas json\n", encoding="utf-8")
    assert cv.main(["--reference", str(ref_path), "--answers", f"mimo={bad_json}"]) == 2
    assert "JSON invalide" in capsys.readouterr().err


def test_fichiers_non_utf8_code_2(tmp_path, capsys):
    ref_path = _write_jsonl(tmp_path / "ref.jsonl", _sample_reference()[:1])
    ans_path = _write_jsonl(tmp_path / "a.jsonl", [{"key": "i1|q1", "answer": "A"}])
    for name in ("bad.jsonl", "bad.yaml"):
        bad = tmp_path / name
        bad.write_bytes(b"\xff\xfe\x00")
        assert cv.main(["--reference", str(bad), "--answers", f"mimo={ans_path}"]) == 2
        assert "illisible" in capsys.readouterr().err
    bad = tmp_path / "bad.jsonl"
    assert cv.main(["--reference", str(ref_path), "--answers", f"mimo={bad}"]) == 2
    assert "illisible" in capsys.readouterr().err
