"""Commandes ``calibrate`` et ``calibrate-sample`` (CAP-6) sur une campagne synthétique de
quatre modèles (un Qwen) jugée par winnow, haiku, mimo et haiku-replay : matrice entrées-sorties
de la story 9, valeurs calculées à la main, deux passes identiques octet pour octet, aucun texte
de question ni de sortie hors de ``labels-todo-<c>.md``."""

from __future__ import annotations

import codecs
import json
import os
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from slm_quality_bench.common import paths
from slm_quality_bench.common.canonical import canonical_bytes, pretty_bytes
from slm_quality_bench.common.jsonl import read_jsonl, rewrite_jsonl
from slm_quality_bench.common.manifest import blocking_hash
from slm_quality_bench.common.schemas import validate
from slm_quality_bench.report import calibration
from slm_quality_bench.stats.wilson import wilson_interval

from .factories import HASH_A, HASH_B, JUDGE, judgment_v2, manifest
from .report_factories import SECRET_OUTPUT, SECRET_QUESTION, make_campaign

ROOT = Path(__file__).resolve().parents[1]
CAMPAIGN = "calib-test"
FAMILIES = ["qwen", "mistral", "gemma", "llama"]
QWEN_TAG, OTHER_TAG = "model-0:4b", "model-1:4b"
HUMAN = [True] * 5 + [False] * 5
# Probabilités de Winnow sur les dix unités étiquetées de chaque groupe (verdict = p ≥ 0,5).
WINNOW_P = {
    "qwen": [0.9, 0.8, 0.6, 0.55, 0.3, 0.2, 0.1, 0.45, 0.7, 0.52],
    "other": [0.95, 0.4, 0.62, 0.9, 0.85, 0.05, 0.35, 0.6, 0.15, 0.48],
}
# Erreurs de Haiku sur les unités étiquetées : (groupe, rang) → verdict contraire à l'humain.
HAIKU_WRONG = {("qwen", 4), ("other", 1), ("other", 7)}
MARGINS = "0,0.1,0.5"


@pytest.fixture(autouse=True)
def _reset_logging():
    yield
    from slm_quality_bench.common.logs import setup_logging

    setup_logging("test", None)


# -- Fabrique -------------------------------------------------------------------------------


def _judge_block(judge_id: str, **overrides):
    block = {**JUDGE, "id": judge_id, **overrides}
    if judge_id.startswith("winnow"):
        block.update(endpoint="http://127.0.0.1:11434", model="winnow-e4b", settings={})
    if judge_id.startswith("mimo"):
        block.update(endpoint="https://api.xiaomimimo.com/v1", model="mimo-v2.6-pro")
    return block


def write_judge(campaign, judge_id, generation_hash, verdicts, *, batches=None, **block):
    """Dossier ``judgment-<id>/`` : manifeste, ``judgment.jsonl`` (clé → (verdict,
    probabilité, coût), verdict ``None`` = ligne ``error``) et ``batches.jsonl`` facultatif
    (coûts des lots relevés)."""
    judgment_manifest = manifest(campaign=campaign, phase="judgment")
    judgment_manifest["blocking"]["judge"] = _judge_block(judge_id, **block)
    judgment_manifest["blocking"]["generation_manifest"] = generation_hash
    validate(judgment_manifest)
    path = paths.judgment_manifest_path(campaign, judge_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pretty_bytes(judgment_manifest))
    manifest_hash = blocking_hash(judgment_manifest)
    lines = []
    for key in sorted(verdicts):
        verdict, probability, cost = verdicts[key]
        generation_key, criterion = key.rsplit("|", 1)
        lines.append(
            {
                "schema": "qb.judgment/1",
                "key": key,
                "generation_key": generation_key,
                "manifest": manifest_hash,
                "criterion": criterion,
                "judge": judge_id,
                "verdict": verdict,
                "probability": probability,
                "tokens": {"input": 100, "output": 1},
                "cost_usd": cost,
                "attempts": 1,
                "error": None if verdict is not None else "verdict illisible",
                "created_at": "2026-10-12T08:00:00Z",
            }
        )
    for line in lines:
        validate(line)
    rewrite_jsonl(paths.judgment_path(campaign, judge_id), lines)
    paths.batches_path(campaign, judge_id).unlink(missing_ok=True)
    if batches is not None:
        records = []
        for index, cost in enumerate(batches):
            common = {
                "schema": "qb.batch/1",
                "batch_id": f"msgbatch_{index}",
                "judge": judge_id,
                "manifest": manifest_hash,
                "created_at": "2026-10-12T08:00:00Z",
            }
            records.append(
                {
                    **common,
                    "key": f"msgbatch_{index}|submitted",
                    "status": "submitted",
                    "keys": [lines[0]["key"]],
                    "estimate_usd": 1.0,
                }
            )
            records.append(
                {
                    **common,
                    "key": f"msgbatch_{index}|collected",
                    "status": "collected",
                    "counts": {"succeeded": 1, "errored": 0, "canceled": 0, "expired": 0},
                    "tokens": {"input": 1, "output": 1},
                    "cost_usd": cost,
                    "outcomes": {},
                }
            )
        for record in records:
            validate(record)
        rewrite_jsonl(paths.batches_path(campaign, judge_id), records)
    return manifest_hash


def unit_keys(synthetic) -> list[str]:
    keys = []
    for line in synthetic.generation:
        if line["usage"] != "writing" or line["status"] != "ok":
            continue
        for criterion in synthetic.questions[line["question_id"]]["criteria"]:
            keys.append(f"{line['key']}|{criterion['id']}")
    return sorted(keys)


def labeled_keys(keys):
    """Dix premières unités du modèle Qwen et dix du premier modèle non-Qwen."""
    return {
        "qwen": [k for k in keys if k.split("|")[1] == QWEN_TAG][:10],
        "other": [k for k in keys if k.split("|")[1] == OTHER_TAG][:10],
    }


def label_line(key, label, **overrides):
    record = {
        "schema": "qb.label/1",
        "key": key,
        "label": label,
        "author": None if label is None else "Anaël",
        "labeled_at": None if label is None else "2026-10-12",
        "note": None,
    }
    record.update(overrides)
    return record


def write_labels(records, *, raw: bytes | None = None):
    path = paths.labels_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if raw is not None:
        path.write_bytes(raw)
        return
    path.write_bytes(b"".join(canonical_bytes(r) + b"\n" for r in records))


@pytest.fixture
def env(tmp_path, monkeypatch):
    synthetic = make_campaign(
        tmp_path, monkeypatch, campaign=CAMPAIGN, n_models=4, think_off_only=(), families=FAMILIES
    )
    keys = unit_keys(synthetic)
    labeled = labeled_keys(keys)
    human = {}
    for group_keys in labeled.values():
        for index, key in enumerate(group_keys):
            human[key] = HUMAN[index]
    generation_hash = synthetic.generation_hash

    winnow = dict.fromkeys(keys, (True, 0.9, 0.0))
    haiku = dict.fromkeys(keys, (True, None, 0.0001))
    mimo = dict.fromkeys(keys, (True, None, 0.0002))
    for group, group_keys in labeled.items():
        for index, key in enumerate(group_keys):
            p = WINNOW_P[group][index]
            winnow[key] = (p >= 0.5, p, 0.0)
            wrong = (group, index) in HAIKU_WRONG
            haiku[key] = (HUMAN[index] != wrong, None, 0.0001)
            if group == "qwen":
                mimo[key] = (HUMAN[index], None, 0.0002)
    mimo[labeled["qwen"][0]] = (None, None, 0.0002)  # ligne error
    del mimo[labeled["other"][9]]  # étiquetée sans ligne
    replay = dict(haiku)
    flips = [k for k in keys if k not in human][:3]
    replay[flips[0]] = (False, None, 0.0001)
    replay[flips[1]] = (False, None, 0.0001)
    haiku[flips[2]] = (False, None, 0.0001)  # faux → vrai au rejeu
    shutil.rmtree(paths.judgment_dir(CAMPAIGN, "haiku"))
    write_judge(CAMPAIGN, "winnow", generation_hash, winnow)
    write_judge(CAMPAIGN, "haiku", generation_hash, haiku, batches=[0.03, 0.018])
    write_judge(CAMPAIGN, "haiku-replay", generation_hash, replay, batches=[0.048])
    write_judge(CAMPAIGN, "mimo", generation_hash, mimo)
    write_labels([label_line(k, v) for k, v in sorted(human.items())])
    return {
        "synthetic": synthetic,
        "keys": keys,
        "labeled": labeled,
        "human": human,
        "verdicts": {"winnow": winnow, "haiku": haiku, "mimo": mimo, "haiku-replay": replay},
        "tmp_path": tmp_path,
    }


def _run(*extra):
    from slm_quality_bench.__main__ import main

    return main(["calibrate", "--campaign", CAMPAIGN, *extra])


def _sample(*extra, campaign=CAMPAIGN):
    from slm_quality_bench.__main__ import main

    return main(["calibrate-sample", "--campaign", campaign, *extra])


def _report():
    return json.loads(paths.calibration_report_path(CAMPAIGN, ".json").read_text(encoding="utf-8"))


def _markdown():
    return paths.calibration_report_path(CAMPAIGN, ".md").read_text(encoding="utf-8")


def _log(command="calibrate", campaign=CAMPAIGN):
    return paths.log_path(campaign, command).read_text(encoding="utf-8")


def _outputs_exist():
    return [paths.calibration_report_path(CAMPAIGN, s).exists() for s in (".md", ".json")]


def _config(report, config_id):
    return next(c for c in report["configurations"] if c["id"] == config_id)


def _margin(report, margin):
    return next(m for m in report["cascade"]["margins"] if m["margin"] == margin)


def _assert_refused(code, *extra):
    assert _run(*extra) == code
    assert _outputs_exist() == [False, False]


# -- Calibration complète -------------------------------------------------------------------


def test_complete_calibration_matches_hand_computed_values(env):
    assert _run("--cascade-margins", MARGINS) == 0
    report = _report()
    n_units = len(env["keys"])
    assert report["units"]["total"] == n_units == 96
    assert report["units"]["qwen"] == 24 and report["units"]["non_qwen"] == 72
    assert report["labels"] == {
        "file_present": True,
        "lines": 20,
        "used": 20,
        "true": 10,
        "false": 10,
        "undecidable": 0,
        "to_label": 0,
        "other_campaigns": 0,
        "authors": 1,
        "multi_annotated": 0,
        "ties": 0,
    }
    # haiku-replay ne sert qu'à la stabilité : ce n'est pas une configuration.
    assert [c["id"] for c in report["configurations"]] == [
        "winnow",
        "winnow-cascade-haiku",
        "winnow-cascade-opus",
        "mimo",
        "haiku",
        "opus",
    ]
    assert _config(report, "opus")["status"] == "absent"
    assert report["cascade_opus"]["status"] == "not_simulable"
    assert report["cascade_opus"]["missing"] == ["opus"]

    winnow = _config(report, "winnow")
    assert winnow["agreement"]["n"] == 20 and winnow["agreement"]["agree"] == 15
    assert winnow["agreement"]["rate"] == pytest.approx(0.75)
    low, high = wilson_interval(15, 20)
    assert winnow["agreement"]["ci_low"] == pytest.approx(low)
    assert winnow["agreement"]["ci_high"] == pytest.approx(high)
    assert winnow["agreement"]["lenient"] == 3 and winnow["agreement"]["severe"] == 2
    assert winnow["qwen_bias"]["qwen"]["rate"] == pytest.approx(0.7)
    assert winnow["qwen_bias"]["non_qwen"]["rate"] == pytest.approx(0.8)
    assert winnow["qwen_bias"]["bias"] == pytest.approx(-0.1)
    assert winnow["qwen_bias"]["qwen"]["lenient"] == 2
    assert winnow["cost"] == {
        "source": "judgments",
        "total_usd": 0.0,
        "lines": 96,
        "per_judgment_usd": 0.0,
        "projected_usd": 0.0,
    }
    assert winnow["counting"]["counting"]["n"] == 0  # critères synthétiques sans comptage

    haiku = _config(report, "haiku")
    assert haiku["agreement"]["agree"] == 17 and haiku["agreement"]["n"] == 20
    assert haiku["qwen_bias"]["bias"] == pytest.approx(0.1)
    assert haiku["cost"]["source"] == "batches"
    assert haiku["cost"]["total_usd"] == pytest.approx(0.048)
    assert haiku["cost"]["per_judgment_usd"] == pytest.approx(0.0005)
    assert haiku["cost"]["projected_usd"] == pytest.approx(5.5)

    mimo = _config(report, "mimo")
    assert mimo["coverage"] == {
        "units": 96,
        "lines": 95,
        "verdicts": 94,
        "errors": 1,
        "missing": 1,
        "share": pytest.approx(95 / 96),
    }
    assert mimo["agreement"]["n"] == 18 and mimo["agreement"]["agree"] == 14
    assert mimo["agreement"]["labeled_without_line"] == 1
    assert mimo["agreement"]["labeled_error"] == 1
    assert mimo["qwen_bias"]["bias"] == pytest.approx(1 - 5 / 9)
    assert mimo["cost"]["total_usd"] == pytest.approx(95 * 0.0002)
    assert mimo["cost"]["projected_usd"] == pytest.approx(2.2)

    # Cascade : marge 0 = Winnow seul, 0,1 = 4 escalades, 0,5 = tout à Haiku.
    zero, tenth, half = (_margin(report, m) for m in (0.0, 0.1, 0.5))
    assert zero["id"] == "winnow-cascade-haiku@0.50-0.50" and zero["escalated"] == 0
    assert zero["agreement"]["agree"] == 15 and zero["cost"]["total_usd"] == 0.0
    assert tenth["id"] == "winnow-cascade-haiku@0.40-0.60"
    assert tenth["escalated"] == 4 and tenth["escalated_share"] == pytest.approx(4 / 96)
    assert tenth["agreement"]["agree"] == 16 and tenth["qwen_bias"]["bias"] == pytest.approx(0)
    assert tenth["cost"]["total_usd"] == pytest.approx(0.002)
    assert tenth["cost"]["projected_usd"] == pytest.approx(0.002 / 96 * 11_000)
    assert half["id"] == "winnow-cascade-haiku@0.00-1.00" and half["escalated"] == 96
    assert half["agreement"]["agree"] == 17

    (stability,) = [s for s in report["stability"] if s["judge"] == "haiku"]
    assert stability["status"] == "computed"
    assert stability["n"] == 96 and stability["identical"] == 93 and stability["changed"] == 3
    assert stability["true_to_false"] == 2 and stability["false_to_true"] == 1
    statuses = {s["judge"]: s["status"] for s in report["stability"]}
    assert statuses == {"winnow": "replay_absent", "mimo": "replay_absent", "haiku": "computed"}
    assert report["proposal"] is None
    markdown = _markdown()
    for title in (
        "## Étiquettes",
        "## Configurations",
        "## Détail de l'accord",
        "## Cascade Winnow → Haiku",
        "## Stabilité au rejeu",
        "## Proposition",
    ):
        assert title in markdown
    assert "75,0" in markdown and "seuil non fixé" in markdown
    assert "−10,0" in markdown


def test_thresholds_give_admissible_configurations_and_a_proposal(env):
    assert (
        _run("--cascade-margins", MARGINS, "--min-agreement", "0.8", "--max-qwen-bias", "0.05") == 0
    )
    report = _report()
    proposal = report["proposal"]
    assert proposal["status"] == "proposed"
    assert proposal["id"] == "winnow-cascade-haiku@0.40-0.60"
    assert proposal["admissible"] == ["winnow-cascade-haiku@0.40-0.60"]
    haiku = _config(report, "haiku")
    assert haiku["admissibility"] == {"agreement": True, "qwen_bias": False, "admissible": False}
    assert "Proposition (accord maximal" in _markdown()
    assert "jamais un choix appliqué" in _markdown()


def test_one_threshold_alone_gives_no_recommendation(env):
    assert _run("--min-agreement", "0.8") == 0
    report = _report()
    assert report["proposal"] is None
    assert _config(report, "haiku")["admissibility"] == {
        "agreement": True,
        "qwen_bias": None,
        "admissible": None,
    }
    assert "seuil non fixé" in _markdown()


def test_default_margins_cover_zero_to_half(env):
    assert _run() == 0
    margins = [m["margin"] for m in _report()["cascade"]["margins"]]
    assert margins == pytest.approx([i / 100 for i in range(0, 51, 5)])
    assert _report()["settings"]["projected_judgments"] == 11_000


def test_reports_and_log_hold_no_question_text_nor_output(env):
    assert _run() == 0
    for text in (_markdown(), json.dumps(_report(), ensure_ascii=False), _log()):
        assert SECRET_QUESTION not in text
        assert SECRET_OUTPUT not in text
        assert "français" not in text  # texte des critères
    assert "created_at" not in _markdown()


def test_inputs_are_never_modified_and_nothing_is_written_elsewhere(env):
    before = {p: p.read_bytes() for p in paths.data_root().rglob("*") if p.is_file()}
    assert _run() == 0
    after = {p: p.read_bytes() for p in paths.data_root().rglob("*") if p.is_file()}
    for path, data in before.items():
        assert after[path] == data, path
    added = sorted(p.relative_to(paths.data_root()).as_posix() for p in set(after) - set(before))
    assert added == [
        f"campaigns/{CAMPAIGN}/calibration-report.json",
        f"campaigns/{CAMPAIGN}/calibration-report.md",
        f"campaigns/{CAMPAIGN}/log-calibrate.log",
    ]
    assert not paths.machine_lock_path().exists()


def test_judgment_v2_folder_is_read_like_v1(env):
    """Un dossier de juge à justification (qb.judgment/2) donne la même calibration."""
    assert _run("--cascade-margins", MARGINS) == 0
    expected = _report()
    path = paths.judgment_path(CAMPAIGN, "haiku")
    lines = read_jsonl(path)
    assert lines and all(line["schema"] == "qb.judgment/1" for line in lines)
    rewrite_jsonl(path, [judgment_v2(line) for line in lines])
    assert _run("--cascade-margins", MARGINS) == 0
    assert _report() == expected


def test_two_cli_passes_are_byte_identical(env):
    """Deux processus distincts (graine de hachage différente) : rapports identiques."""
    config_dir = env["synthetic"].config_dir
    script = textwrap.dedent(f"""
        import sys
        from pathlib import Path
        from slm_quality_bench.common import paths
        paths.campaign_config_path = lambda c: Path({str(config_dir)!r}) / f"{{c}}.yaml"
        from slm_quality_bench.__main__ import main
        sys.exit(main(["calibrate", "--campaign", {CAMPAIGN!r}, "--min-agreement", "0.8",
                       "--max-qwen-bias", "0.05"]))
        """)
    outputs = []
    for seed in ("1", "2"):
        environ = {**os.environ, "PYTHONHASHSEED": seed}
        result = subprocess.run(  # noqa: S603
            [sys.executable, "-c", script], cwd=ROOT, env=environ, capture_output=True, timeout=300
        )
        assert result.returncode == 0, result.stderr.decode("utf-8", "replace")[-2000:]
        outputs.append(
            [paths.calibration_report_path(CAMPAIGN, s).read_bytes() for s in (".md", ".json")]
        )
    assert outputs[0] == outputs[1]
    leftovers = [p.name for p in paths.campaign_dir(CAMPAIGN).iterdir() if p.name.endswith(".tmp")]
    assert leftovers == []


# -- Étiquettes -----------------------------------------------------------------------------


def test_without_labels_file_reports_cost_escalation_and_stability(env):
    paths.labels_path().unlink()
    assert _run("--min-agreement", "0.8", "--max-qwen-bias", "0.05") == 0
    report = _report()
    assert report["labels"]["file_present"] is False
    haiku = _config(report, "haiku")
    assert haiku["agreement"]["n"] == 0 and haiku["agreement"]["rate"] is None
    assert haiku["cost"]["total_usd"] == pytest.approx(0.048)
    assert report["cascade"]["status"] == "computed"
    assert report["stability"][-1]["status"] == "computed"
    assert report["proposal"]["status"] == "none_admissible"
    markdown = _markdown()
    assert "étiquettes absentes" in markdown.lower()


def test_only_null_labels_are_counted_to_label(env):
    write_labels([label_line(k, None) for k in env["keys"][:5]])
    assert _run() == 0
    labels = _report()["labels"]
    assert labels["to_label"] == 5 and labels["used"] == 0
    assert "étiquettes absentes" in _markdown()


def test_other_campaigns_and_undecidable_are_ignored_and_counted(env):
    other = "other-camp|model-9:4b|think_off|writing/writing-fr/0000|0|c1"
    records = [label_line(k, v) for k, v in sorted(env["human"].items())]
    records.append(label_line(other, True))
    records.append(label_line(env["keys"][-1], "undecidable"))
    records.append(label_line(env["keys"][-2], True, labeled_at="2026-10-12T09:30:00Z"))
    write_labels(records)
    assert _run() == 0
    labels = _report()["labels"]
    assert labels["other_campaigns"] == 1 and labels["undecidable"] == 1
    assert labels["used"] == 21


@pytest.mark.parametrize(
    ("case", "message"),
    [
        ("bom", "BOM"),
        ("no_newline", "sans fin de ligne"),
        ("schema", "labels.jsonl ligne 2 : hors schéma"),
        ("no_author", "labels.jsonl ligne 2 : hors schéma"),
        ("duplicate", "labels.jsonl ligne 2 : paire (clé, auteur) en double"),
        ("unknown", "labels.jsonl ligne 2 : clé"),
        ("garbage", "ligne 2 illisible"),
    ],
)
def test_invalid_labels_are_refused_with_the_line(env, case, message):
    keys = env["keys"]
    good = canonical_bytes(label_line(keys[0], True)) + b"\n"
    second = {
        "schema": label_line(keys[1], True, extra=1),
        "no_author": label_line(keys[1], True, author=None),
        "duplicate": label_line(keys[0], False),
        "unknown": label_line(
            f"{CAMPAIGN}|model-0:4b|think_off|writing/writing-fr/9999|0|c1", True
        ),
    }
    if case == "bom":
        raw = codecs.BOM_UTF8 + good
    elif case == "no_newline":
        raw = good + canonical_bytes(label_line(keys[1], True))
    elif case == "garbage":
        raw = good + b"{pas du json\n"
    else:
        raw = good + canonical_bytes(second[case]) + b"\n"
    write_labels([], raw=raw)
    _assert_refused(1)
    assert message in _log()


def test_copied_labels_todo_is_accepted_as_to_label(env):
    """Acceptation : ``calibrate-sample`` puis copie de ``labels-todo-<c>.jsonl`` sans rien
    remplir (``labels.jsonl`` encore absent) : code 0, tout est « à étiqueter »."""
    paths.labels_path().unlink()
    assert _sample("--size", "40", "--seed", "3") == 0
    shutil.copyfile(paths.labels_todo_path(CAMPAIGN, ".jsonl"), paths.labels_path())
    assert _run() == 0
    labels = _report()["labels"]
    assert labels["to_label"] == 40 and labels["used"] == 0


def test_labels_todo_appended_to_existing_labels_has_no_duplicate(env):
    """Le tirage écarte les clés déjà présentes dans ``labels.jsonl`` : ajout sans doublon ;
    un second tirage écarte aussi les clés « à étiqueter » déjà ajoutées."""
    assert _sample("--size", "40", "--seed", "3") == 0
    todo = paths.labels_todo_path(CAMPAIGN, ".jsonl").read_bytes()
    with open(paths.labels_path(), "ab") as handle:
        handle.write(todo)
    drawn = {r["key"] for r in read_jsonl(paths.labels_todo_path(CAMPAIGN, ".jsonl"))}
    assert not drawn & set(env["human"])  # clés déjà étiquetées écartées
    assert _run() == 0
    labels = _report()["labels"]
    assert labels["to_label"] == len(drawn) and labels["used"] == 20
    assert _sample("--size", "40", "--seed", "3") == 0
    second = {r["key"] for r in read_jsonl(paths.labels_todo_path(CAMPAIGN, ".jsonl"))}
    assert second and not second & {r["key"] for r in read_jsonl(paths.labels_path())}
    assert "déjà présentes dans labels.jsonl" in _log("calibrate-sample")


def test_impossible_labeled_at_is_refused_with_the_line(env):
    keys = env["keys"]
    write_labels([label_line(keys[0], True), label_line(keys[1], False, labeled_at="2026-13-45")])
    _assert_refused(1)
    assert "labels.jsonl ligne 2 : labeled_at 2026-13-45" in _log()
    write_labels([label_line(keys[0], True, labeled_at="2026-10-12T25:00:00Z")])
    _assert_refused(1)
    assert "labels.jsonl ligne 1 : labeled_at" in _log()


# -- Juges ----------------------------------------------------------------------------------


def test_absent_winnow_makes_the_cascade_not_simulable(env):
    shutil.rmtree(paths.judgment_dir(CAMPAIGN, "winnow"))
    assert _run() == 0
    report = _report()
    assert _config(report, "winnow")["status"] == "absent"
    assert report["cascade"]["status"] == "not_simulable"
    assert report["cascade"]["missing"] == ["winnow"]
    assert "Cascade non simulable" in _markdown()


def test_directory_without_manifest_is_absent(env):
    paths.judgment_manifest_path(CAMPAIGN, "mimo").unlink()
    paths.judgment_path(CAMPAIGN, "mimo").unlink()
    assert _run() == 0
    assert _config(_report(), "mimo")["status"] == "absent"


def test_judgment_lines_without_manifest_are_refused(env):
    paths.judgment_manifest_path(CAMPAIGN, "mimo").unlink()
    _assert_refused(1)
    assert "judgment-mimo : judgment.jsonl sans manifest.json" in _log()


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("manifest", HASH_A, "produite par un autre manifeste"),
        ("judge", "mimo", "juge mimo au lieu de haiku"),
        ("key", "msgbatch_0|submitted", "clé en double"),
    ],
)
def test_incoherent_batch_line_is_refused(env, field, value, message):
    path = paths.batches_path(CAMPAIGN, "haiku")
    lines = read_jsonl(path)
    lines[2][field] = value
    rewrite_jsonl(path, lines)
    _assert_refused(1)
    assert "judgment-haiku/batches.jsonl ligne 3" in _log()
    assert message in _log()


def test_discordant_judge_is_excluded_and_reported(env):
    path = paths.judgment_manifest_path(CAMPAIGN, "mimo")
    document = json.loads(path.read_text(encoding="utf-8"))
    document["blocking"]["generation_manifest"] = HASH_B
    path.write_bytes(pretty_bytes(document))
    assert _run() == 0
    report = _report()
    assert _config(report, "mimo")["status"] == "discordant"
    assert "agreement" not in _config(report, "mimo")
    assert "discordant" in _markdown()
    assert "autre manifeste de génération" in _log()


def test_other_judges_follow_in_alphabetical_order(env):
    generation_hash = env["synthetic"].generation_hash
    some = {env["keys"][0]: (True, None, 0.0)}
    write_judge(CAMPAIGN, "zeta", generation_hash, some)
    write_judge(CAMPAIGN, "decider", generation_hash, some)
    assert _run() == 0
    order = [c["id"] for c in _report()["configurations"]]
    assert order == [
        "winnow",
        "winnow-cascade-haiku",
        "winnow-cascade-opus",
        "mimo",
        "haiku",
        "opus",
        "decider",
        "zeta",
    ]


def test_opus_is_a_configuration_and_has_its_own_cascade_and_replay(env):
    """Opus seul, la cascade Winnow → Opus (mêmes marges que Haiku) et la stabilité de
    ``opus`` / ``opus-replay``."""
    generation_hash = env["synthetic"].generation_hash
    opus = dict(env["verdicts"]["haiku"])
    for key in env["labeled"]["other"][:2]:
        opus[key] = (not env["human"][key], None, 0.01)  # deux erreurs d'Opus
    write_judge(CAMPAIGN, "opus", generation_hash, opus, batches=[0.5])
    write_judge(CAMPAIGN, "opus-replay", generation_hash, opus, batches=[0.5])
    assert _run("--cascade-margins", MARGINS) == 0
    report = _report()
    ids = [c["id"] for c in report["configurations"]]
    assert ids == [
        "winnow",
        "winnow-cascade-haiku",
        "winnow-cascade-opus",
        "mimo",
        "haiku",
        "opus",
    ]
    assert _config(report, "opus")["agreement"]["n"] == 20
    assert report["cascade_opus"]["status"] == "computed"
    haiku_cascade = report["cascade"]["margins"]
    opus_cascade = report["cascade_opus"]["margins"]
    assert [m["margin"] for m in opus_cascade] == [m["margin"] for m in haiku_cascade]
    assert opus_cascade[0]["id"] == "winnow-cascade-opus@0.50-0.50"
    assert all(m["id"].startswith("winnow-cascade-opus@") for m in opus_cascade)
    # Mêmes escalades (même Winnow, mêmes marges), repli et accord propres à Opus.
    assert [m["escalated"] for m in opus_cascade] == [m["escalated"] for m in haiku_cascade]
    assert opus_cascade[-1]["escalated_without_fallback"] == 0
    assert "## Cascade Winnow → Opus" in _markdown()
    (stability,) = [s for s in report["stability"] if s["judge"] == "opus"]
    assert stability["status"] == "computed"


def test_replay_with_other_settings_is_not_comparable(env):
    generation_hash = env["synthetic"].generation_hash
    write_judge(
        CAMPAIGN,
        "haiku-replay",
        generation_hash,
        env["verdicts"]["haiku-replay"],
        settings={"effort": "medium"},
    )
    assert _run() == 0
    (stability,) = [s for s in _report()["stability"] if s["judge"] == "haiku"]
    assert stability["status"] == "not_comparable"
    assert stability["field"] == "settings.effort"
    assert "rejeu non comparable (champ `settings.effort`)" in _markdown()


def test_replay_with_other_template_is_not_comparable(env):
    write_judge(
        CAMPAIGN,
        "haiku-replay",
        env["synthetic"].generation_hash,
        env["verdicts"]["haiku-replay"],
        prompt_template_hash=HASH_A,
    )
    assert _run() == 0
    (stability,) = [s for s in _report()["stability"] if s["judge"] == "haiku"]
    assert stability["field"] == "prompt_template_hash"


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("manifest", HASH_A, "produite par un autre manifeste"),
        ("judge", "mimo", "juge mimo au lieu de haiku"),
        ("key", "unknown", "clé incohérente"),
    ],
)
def test_incoherent_judgment_line_is_refused(env, field, value, message):
    path = paths.judgment_path(CAMPAIGN, "haiku")
    lines = read_jsonl(path)
    lines[2][field] = value
    rewrite_jsonl(path, lines)
    _assert_refused(1)
    assert "judgment-haiku/judgment.jsonl ligne 3" in _log()
    assert message in _log()


def test_judgment_of_an_unknown_unit_is_refused(env):
    path = paths.judgment_path(CAMPAIGN, "haiku")
    lines = read_jsonl(path)
    key = f"{CAMPAIGN}|model-0:4b|think_off|writing/writing-fr/0000|0|c9"
    lines[0].update(key=key, criterion="c9")
    rewrite_jsonl(path, lines)
    _assert_refused(1)
    assert "inconnue des unités jugeables" in _log()


def test_duplicate_judgment_key_is_refused(env):
    path = paths.judgment_path(CAMPAIGN, "haiku")
    lines = read_jsonl(path)
    rewrite_jsonl(path, [*lines, lines[0]])
    _assert_refused(1)
    assert "clé en double" in _log()


def test_judgment_manifest_of_another_judge_is_refused(env):
    path = paths.judgment_manifest_path(CAMPAIGN, "mimo")
    document = json.loads(path.read_text(encoding="utf-8"))
    document["blocking"]["judge"]["id"] = "haiku"
    path.write_bytes(pretty_bytes(document))
    _assert_refused(1)
    assert "manifeste d'un autre juge" in _log()


# -- Configuration --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "extra",
    [
        ("--min-agreement", "1.5"),
        ("--max-qwen-bias", "-0.1"),
        ("--cascade-margins", "0,0.6"),
        ("--cascade-margins", "0.125"),
        ("--cascade-margins", "x"),
        ("--projected-judgments", "0"),
    ],
)
def test_out_of_bounds_settings_exit_2(env, extra):
    _assert_refused(2, *extra)


def test_missing_campaign_configuration_exits_2(env):
    (env["synthetic"].config_dir / f"{CAMPAIGN}.yaml").unlink()
    _assert_refused(2)
    assert "configuration de campagne absente" in _log()


# -- Échantillon ----------------------------------------------------------------------------


@pytest.fixture
def sample_env(tmp_path, monkeypatch):
    """Quatre modèles dont un Qwen, cinq seeds : 60 réponses de rédaction par modèle."""
    return make_campaign(
        tmp_path,
        monkeypatch,
        campaign="sample-test",
        n_models=4,
        think_off_only=(),
        k=5,
        families=FAMILIES,
    )


def _todo(campaign="sample-test"):
    return (
        paths.labels_todo_path(campaign, ".jsonl").read_bytes(),
        paths.labels_todo_path(campaign, ".md").read_bytes(),
    )


def test_sample_splits_half_qwen_one_criterion_per_response(sample_env):
    assert _sample("--size", "100", "--seed", "9", campaign="sample-test") == 0
    lines = read_jsonl(paths.labels_todo_path("sample-test", ".jsonl"))
    assert len(lines) == 100
    for line in lines:
        assert validate(line) == "qb.label/1"
        assert line["label"] is None and line["author"] is None and line["note"] is None
    models = [line["key"].split("|")[1] for line in lines]
    assert models.count("model-0:4b") == 50
    assert [models.count(f"model-{i}:4b") for i in (1, 2, 3)] == [17, 17, 16]
    responses = [line["key"].rsplit("|", 1)[0] for line in lines]
    assert len(set(responses)) == 100  # au plus un critère par réponse
    first = _todo()
    assert _sample("--size", "100", "--seed", "9", campaign="sample-test") == 0
    assert _todo() == first
    assert _sample("--size", "100", "--seed", "10", campaign="sample-test") == 0
    assert _todo() != first


def test_sample_markdown_holds_texts_without_model_or_key(sample_env):
    assert _sample("--size", "12", "--seed", "1", campaign="sample-test") == 0
    jsonl, markdown_bytes = _todo()
    markdown = markdown_bytes.decode("utf-8")
    lines = read_jsonl(paths.labels_todo_path("sample-test", ".jsonl"))
    assert markdown.count("\n## Item ") == len(lines) == 12
    assert SECRET_QUESTION in markdown and SECRET_OUTPUT in markdown
    assert "model-" not in markdown and "sample-test|" not in markdown
    first = lines[0]["key"].split("|")
    assert f"## Item 1\n\n- Question : `{first[3]}`" in markdown
    log = _log("calibrate-sample", "sample-test")
    assert SECRET_QUESTION not in log and SECRET_OUTPUT not in log
    assert SECRET_QUESTION.encode("utf-8") not in jsonl
    report_dir = paths.campaign_dir("sample-test")
    assert not (report_dir / "calibration-report.md").exists()


def test_sample_with_too_few_units_takes_the_whole_model_and_warns(sample_env):
    assert _sample("--size", "400", "--seed", "2", campaign="sample-test") == 0
    lines = read_jsonl(paths.labels_todo_path("sample-test", ".jsonl"))
    models = [line["key"].split("|")[1] for line in lines]
    assert models.count("model-0:4b") == 120  # quota 200, tout le modèle
    assert "quota de 200 non atteint" in _log("calibrate-sample", "sample-test")


def test_sample_is_reduced_to_keys_with_a_verdict_of_every_complete_judge(sample_env):
    keys = unit_keys(sample_env)
    some = dict.fromkeys(keys[::3], (True, 0.9, 0.0))
    winnow = {**dict.fromkeys(keys, (None, None, 0.0)), **some}  # error hors de some
    write_judge("sample-test", "winnow", sample_env.generation_hash, winnow)
    write_judge(
        "sample-test", "haiku-replay", sample_env.generation_hash, {keys[1]: (True, None, 0)}
    )
    assert _sample("--size", "30", "--seed", "4", campaign="sample-test") == 0
    lines = read_jsonl(paths.labels_todo_path("sample-test", ".jsonl"))
    assert {line["key"] for line in lines} <= set(some)


def test_sample_without_judgeable_unit_exits_1(tmp_path, monkeypatch):
    synthetic = make_campaign(tmp_path, monkeypatch, campaign="empty-test", n_models=1)
    for line in synthetic.generation:
        if line["usage"] == "writing":
            line["status"] = "error"
    synthetic.write_generation()
    assert _sample(campaign="empty-test") == 1
    assert not paths.labels_todo_path("empty-test", ".jsonl").exists()
    assert not paths.labels_todo_path("empty-test", ".md").exists()
    assert "aucune unité jugeable" in _log("calibrate-sample", "empty-test")


def test_sample_size_below_one_exits_2(sample_env):
    assert _sample("--size", "0", campaign="sample-test") == 2
    assert not paths.labels_todo_path("sample-test", ".jsonl").exists()


# -- Reprise des règles du juge -------------------------------------------------------------


def test_units_and_texts_match_the_judge_phase(env):
    """``judge/units.py`` et ``judge/prompt.py`` ne sont pas importables depuis ``report/`` :
    mêmes unités, même consigne, même réponse."""
    from slm_quality_bench.judge import prompt, units
    from slm_quality_bench.report.inputs import load_inputs

    judged = units.load_inputs(CAMPAIGN)
    inputs = load_inputs(CAMPAIGN, partial=True)
    ours, records = calibration.read_units(inputs)
    assert [u.key for u in ours] == [u.key for u in judged.units]
    for unit in judged.units:
        question = inputs.questions[unit.question_id]
        assert calibration.render_instruction(question["messages"]) == unit.instruction
        output = records[unit.generation_key]["output"]
        assert calibration.final_answer(output) == unit.answer
    for output in (
        [],
        [{"role": "user", "content": "x"}],
        [{"role": "assistant", "content": None}, {"role": "tool", "content": "y"}],
        [{"role": "assistant", "content": "a"}, {"role": "assistant", "content": "b"}],
    ):
        assert calibration.final_answer(output) == prompt.final_answer(output)
    messages = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]
    assert calibration.render_instruction(messages) == prompt.render_instruction(messages)


def test_criteria_checked_by_code_are_not_calibration_units(env):
    """Un critère à ``check`` est vérifié par le code : ni jugé, ni étiqueté, ni calibré."""
    from slm_quality_bench.report.inputs import load_inputs

    inputs = load_inputs(CAMPAIGN, partial=True)
    before, _ = calibration.read_units(inputs)
    assert any(unit.criterion == "c1" for unit in before)
    check = {"count": "words", "op": ">=", "n": 1}
    for question in inputs.questions.values():
        if question["criteria"]:
            question["criteria"][0] = {**question["criteria"][0], "check": check}
    after, _ = calibration.read_units(inputs)
    assert after and not any(unit.criterion == "c1" for unit in after)
    assert len(after) < len(before)


# -- Échantillon : tirages successifs et juges partiels -------------------------------------


def test_filled_labels_todo_blocks_a_new_draw(sample_env):
    assert _sample("--size", "10", "--seed", "1", campaign="sample-test") == 0
    path = paths.labels_todo_path("sample-test", ".jsonl")
    lines = read_jsonl(path)
    lines[3].update(label=True, author="Anaël", labeled_at="2026-10-12")
    rewrite_jsonl(path, lines)
    before = _todo()
    assert _sample("--size", "10", "--seed", "2", campaign="sample-test") == 1
    assert _todo() == before
    assert "contient déjà des étiquettes (ligne 4" in _log("calibrate-sample", "sample-test")


def test_todo_labeled_on_last_line_without_newline_blocks_a_new_draw(sample_env):
    assert _sample("--size", "10", "--seed", "1", campaign="sample-test") == 0
    path = paths.labels_todo_path("sample-test", ".jsonl")
    lines = read_jsonl(path)
    lines[-1].update(label=False, author="Anaël", labeled_at="2026-10-12")
    raw = b"\n".join(canonical_bytes(line) for line in lines)  # éditeur sans fin de ligne finale
    path.write_bytes(raw)
    assert _sample("--size", "10", "--seed", "2", campaign="sample-test") == 1
    assert path.read_bytes() == raw
    assert "sans fin de ligne" in _log("calibrate-sample", "sample-test")


def test_todo_with_author_but_no_label_blocks_a_new_draw(sample_env):
    assert _sample("--size", "10", "--seed", "1", campaign="sample-test") == 0
    path = paths.labels_todo_path("sample-test", ".jsonl")
    lines = read_jsonl(path)
    lines[1].update(note="à revoir")
    rewrite_jsonl(path, lines)
    assert _sample("--size", "10", "--seed", "2", campaign="sample-test") == 1
    assert "contient déjà des étiquettes (ligne 2" in _log("calibrate-sample", "sample-test")


def test_all_units_already_labeled_says_so(sample_env):
    write_labels([label_line(k, True) for k in unit_keys(sample_env)])
    assert _sample("--size", "10", "--seed", "1", campaign="sample-test") == 1
    assert "toutes déjà présentes dans labels.jsonl" in _log("calibrate-sample", "sample-test")


@pytest.mark.parametrize("value", ["2026-10-12T24:00:00Z", "2026-02-30", "2026-10-12T23:59:60Z"])
def test_unreal_labeled_at_is_refused_on_every_python(value):
    with pytest.raises(calibration.ReportError, match="pas une date réelle"):
        calibration._check_labeled_at(value, "ligne 1")
    calibration._check_labeled_at("2026-10-12T23:59:59Z", "ligne 1")


def test_partial_judge_is_ignored_and_error_keys_are_excluded(sample_env):
    keys = unit_keys(sample_env)
    qwen_keys = [k for k in keys if k.split("|")[1] == "model-0:4b"]
    winnow = dict.fromkeys(keys, (True, 0.9, 0.0))
    errored = qwen_keys[5]
    winnow[errored] = (None, None, 0.0)
    write_judge("sample-test", "winnow", sample_env.generation_hash, winnow)
    # MiMo arrêté par son plafond, dans l'ordre des clés : seul le premier modèle est jugé.
    mimo = dict.fromkeys(qwen_keys, (True, None, 0.0))
    write_judge("sample-test", "mimo", sample_env.generation_hash, mimo)
    assert _sample("--size", "400", "--seed", "4", campaign="sample-test") == 0
    drawn = [r["key"] for r in read_jsonl(paths.labels_todo_path("sample-test", ".jsonl"))]
    assert errored not in drawn
    assert sum(1 for k in drawn if k.split("|")[1] == "model-0:4b") == 119
    assert sum(1 for k in drawn if k.split("|")[1] != "model-0:4b") == 200
    log = _log("calibrate-sample", "sample-test")
    assert "judgment-mimo partiel (120 unités publiques sur 480)" in log


# -- Question privée et critère de comptage, de bout en bout --------------------------------

PRIVATE_TEXT = "Consigne privée témoin 51e0"
COUNTING = "Le texte compte-t-il exactement trois paragraphes ?"


@pytest.fixture
def mixed_env(tmp_path, monkeypatch):
    """Rédaction 0001 privée ; 0000 avec un critère de comptage (c1)."""
    return make_campaign(
        tmp_path,
        monkeypatch,
        campaign="mixed-test",
        n_models=4,
        think_off_only=(),
        families=FAMILIES,
        question_overrides={
            "writing/writing-fr/0001": {
                "private": True,
                "license": "private",
                "messages": [{"role": "user", "content": PRIVATE_TEXT}],
            },
            "writing/writing-fr/0000": {
                "criteria": [
                    {"id": "c1", "question": COUNTING},
                    {"id": "c2", "question": "Le texte reste-t-il en français ?"},
                ]
            },
        },
    )


def _mixed_report():
    from slm_quality_bench.__main__ import main

    assert main(["calibrate", "--campaign", "mixed-test"]) == 0
    path = paths.calibration_report_path("mixed-test", ".json")
    return json.loads(path.read_text(encoding="utf-8"))


def test_private_question_is_never_sampled_but_counted(mixed_env):
    assert _sample("--size", "400", "--seed", "1", campaign="mixed-test") == 0
    drawn = [r["key"] for r in read_jsonl(paths.labels_todo_path("mixed-test", ".jsonl"))]
    assert drawn and not any("|writing/writing-fr/0001|" in k for k in drawn)
    markdown = paths.labels_todo_path("mixed-test", ".md").read_text(encoding="utf-8")
    assert PRIVATE_TEXT not in markdown
    # 0001 en think_off et think_on : 4 modèles × 2 pistes × 2 critères.
    assert _mixed_report()["units"]["private"] == 16


def test_counting_criteria_agreement_end_to_end(mixed_env):
    keys = unit_keys(mixed_env)
    counting = [k for k in keys if "|writing/writing-fr/0000|" in k and k.endswith("|c1")]
    assert len(counting) == 8
    shutil.rmtree(paths.judgment_dir("mixed-test", "haiku"))
    haiku = dict.fromkeys(keys, (True, None, 0.0))
    haiku[counting[0]] = (False, None, 0.0)
    write_judge("mixed-test", "haiku", mixed_env.generation_hash, haiku)
    write_labels([label_line(k, True) for k in counting])
    report = _mixed_report()
    assert report["units"]["counting"] == 8
    block = _config(report, "haiku")["counting"]
    assert block["counting"]["n"] == 8 and block["counting"]["agree"] == 7
    assert block["other"]["n"] == 0


# -- Tirage stratifié par consensus d'un jury (story 11.1) ----------------------------------

CAL = "sample-test"
JURY = "opus,mimo,gemini-decision"


def _write_jury(env, false_by_judge):
    """Jury de trois juges complets : ``false_by_judge`` donne, par juge, les clés jugées fausses
    (les autres sont jugées vraies)."""
    keys = unit_keys(env)
    for judge_id in ("opus", "mimo", "gemini-decision"):
        falses = false_by_judge.get(judge_id, set())
        verdicts = {key: (key not in falses, None, 0.0) for key in keys}
        write_judge(CAL, judge_id, env.generation_hash, verdicts)
    return keys


@pytest.fixture
def jury_env(sample_env):
    """480 unités publiques ; faux pour les trois juges sur les 10 premières clés, pour deux
    sur 4 de plus (strate « false » : 14), pour un seul sur 6 de plus (strate « true »)."""
    keys = unit_keys(sample_env)
    f_all, f_two, f_one = keys[:10], keys[10:14], keys[14:20]
    _write_jury(
        sample_env,
        {
            "opus": set(f_all) | set(f_one),
            "mimo": set(f_all) | set(f_two),
            "gemini-decision": set(f_all) | set(f_two),
        },
    )
    sample_env.false_keys = set(keys[:14])
    return sample_env


def _manifest(name):
    return json.loads(paths.sample_manifest_path(CAL, name).read_text(encoding="utf-8"))


def _stratified(*extra):
    return _sample("--strata", JURY, *extra, campaign=CAL)


def _written():
    directory = paths.calibration_dir()
    return sorted(p.name for p in directory.iterdir()) if directory.is_dir() else []


def test_stratified_sample_draws_each_stratum_and_writes_a_valid_manifest(jury_env):
    assert _stratified("--size", "8", "--false-share", "0.5", "--name", "t", "--seed", "3") == 0
    lines = read_jsonl(paths.labels_todo_path(CAL, ".jsonl", "t"))
    keys = [line["key"] for line in lines]
    assert len(keys) == 8
    assert [k in jury_env.false_keys for k in keys].count(True) == 4
    manifest_doc = _manifest("t")
    assert validate(manifest_doc) == "qb.calibration_sample/1"
    strata = manifest_doc["strata"]
    assert sorted(strata["false"]["keys"] + strata["true"]["keys"]) == sorted(keys)
    assert set(strata["false"]["keys"]) <= jury_env.false_keys
    assert not set(strata["true"]["keys"]) & jury_env.false_keys
    assert (strata["false"]["quota"], strata["false"]["drawn"]) == (4, 4)
    assert (strata["true"]["quota"], strata["true"]["drawn"]) == (4, 4)
    assert strata["false"]["pool"] == 14 and strata["true"]["pool"] == 466
    for stratum in strata.values():
        assert sum(stratum["pool_by_group"].values()) == stratum["pool"]
        assert sum(stratum["drawn_by_group"].values()) == stratum["drawn"]
        assert stratum["keys"] == sorted(stratum["keys"])
    assert strata["true"]["drawn_by_group"] == {"qwen": 2, "non_qwen": 2}
    assert manifest_doc["campaign"] == CAL and manifest_doc["name"] == "t"
    assert (manifest_doc["seed"], manifest_doc["size"], manifest_doc["false_share"]) == (3, 8, 0.5)
    assert manifest_doc["generation_manifest"] == jury_env.generation_hash
    assert [j["id"] for j in manifest_doc["jury"]] == ["opus", "mimo", "gemini-decision"]
    assert all(len(j["manifest_hash"]) == 64 for j in manifest_doc["jury"])
    assert manifest_doc["reservoir"] == {"total": 480, "excluded_labeled": 0, "excluded_sampled": 0}
    assert [j["id"] for j in manifest_doc["restricting"]] == ["gemini-decision", "mimo", "opus"]
    assert (strata["false"]["population"], strata["true"]["population"]) == (14, 466)
    assert strata["false"]["population_by_group"] == strata["false"]["pool_by_group"]
    # JSON canonique : octets = canonical_bytes du document relu.
    assert paths.sample_manifest_path(CAL, "t").read_bytes() == canonical_bytes(manifest_doc)
    log = _log("calibrate-sample", CAL)
    assert "Strate false : 14 unités dans le réservoir" in log
    assert "Strate true : 466 unités dans le réservoir" in log
    assert "quota 4, tirées 4" in log


def test_stratified_markdown_is_blind(jury_env):
    assert _stratified("--size", "8", "--name", "t") == 0
    markdown = paths.labels_todo_path(CAL, ".md", "t").read_text(encoding="utf-8")
    assert markdown.count("\n## Item ") == 8
    for forbidden in ("opus", "mimo", "gemini", "strate", "Strate", "model-", "sample-test|"):
        assert forbidden not in markdown
    assert "`labels-todo-sample-test-t.jsonl`" in markdown
    assert SECRET_QUESTION in markdown and SECRET_OUTPUT in markdown


def test_stratified_same_seed_same_bytes_in_empty_folders(jury_env):
    assert _stratified("--size", "10", "--name", "t", "--seed", "5") == 0
    names = [
        "labels-todo-sample-test-t.jsonl",
        "labels-todo-sample-test-t.md",
        "sample-sample-test-t.json",
    ]
    first = [(paths.calibration_dir() / n).read_bytes() for n in names]
    assert sorted(_written()) == sorted(names)
    for n in names:
        (paths.calibration_dir() / n).unlink()
    assert _stratified("--size", "10", "--name", "t", "--seed", "5") == 0
    assert [(paths.calibration_dir() / n).read_bytes() for n in names] == first
    for n in names:
        (paths.calibration_dir() / n).unlink()
    assert _stratified("--size", "10", "--name", "t", "--seed", "6") == 0
    assert (paths.calibration_dir() / names[0]).read_bytes() != first[0]


def test_stratified_short_stratum_takes_it_all_and_warns(sample_env):
    keys = unit_keys(sample_env)
    falses = set(keys[:2])
    _write_jury(sample_env, dict.fromkeys(("opus", "mimo", "gemini-decision"), falses))
    assert _stratified("--size", "8", "--name", "t") == 0
    strata = _manifest("t")["strata"]
    assert (strata["false"]["pool"], strata["false"]["quota"], strata["false"]["drawn"]) == (
        2,
        4,
        2,
    )
    assert (strata["true"]["quota"], strata["true"]["drawn"]) == (4, 4)  # pas de report
    assert len(read_jsonl(paths.labels_todo_path(CAL, ".jsonl", "t"))) == 6
    assert "Strate false : quota de 4 non atteint, 2 critères tirés" in _log(
        "calibrate-sample", CAL
    )


@pytest.mark.parametrize(
    ("size", "share", "expected_false"),
    [(5, "0.5", 3), (10, "0.25", 3), (10, "0", 0), (10, "1", 10), (4, "0.3", 1)],
)
def test_stratified_quotas_round_half_up(jury_env, size, share, expected_false):
    assert _stratified("--size", str(size), "--false-share", share, "--name", "t") == 0
    strata = _manifest("t")["strata"]
    assert strata["false"]["quota"] == expected_false
    assert strata["true"]["quota"] == size - expected_false


def test_stratified_even_jury_tie_goes_to_true(sample_env):
    keys = unit_keys(sample_env)
    _write_jury(sample_env, {"opus": set(keys[:3]), "mimo": set(keys[:2])})
    assert _sample("--strata", "opus,mimo", "--size", "10", "--name", "t", campaign=CAL) == 0
    strata = _manifest("t")["strata"]
    assert strata["false"]["pool"] == 2 and strata["true"]["pool"] == 478
    assert set(strata["false"]["keys"]) <= set(keys[:2])
    assert keys[2] not in strata["false"]["keys"]


def test_stratified_default_jury_without_value(jury_env):
    assert _sample("--strata", "--name", "t", "--size", "6", campaign=CAL) == 0
    assert [j["id"] for j in _manifest("t")["jury"]] == ["opus", "mimo", "gemini-decision"]


def test_stratified_jury_order_is_kept_in_the_manifest(jury_env):
    assert _sample("--strata", "mimo,opus", "--name", "t", "--size", "6", campaign=CAL) == 0
    assert [j["id"] for j in _manifest("t")["jury"]] == ["mimo", "opus"]


@pytest.mark.parametrize(
    ("jury", "fragment"),
    [
        ("opus,mimo,nope", "le juge nope est absent"),
        ("opus,opus,mimo", "juge en double (opus)"),
        ("opus,haiku-replay", "le juge haiku-replay est un rejeu"),
        ("opus,mimo,", "liste de juges"),
    ],
)
def test_stratified_bad_jury_exits_2_and_writes_nothing(jury_env, jury, fragment):
    write_judge(
        CAL, "haiku-replay", jury_env.generation_hash, {unit_keys(jury_env)[0]: (True, None, 0)}
    )
    assert _sample("--strata", jury, "--name", "t", campaign=CAL) == 2
    assert not any(n.startswith(("sample-", "labels-todo")) for n in _written())
    assert fragment in _log("calibrate-sample", CAL)


def test_stratified_partial_judge_exits_2_and_names_it(jury_env):
    keys = unit_keys(jury_env)
    write_judge(CAL, "mimo", jury_env.generation_hash, dict.fromkeys(keys[:100], (True, None, 0)))
    assert _stratified("--name", "t") == 2
    assert "le juge mimo est partiel (100 unités publiques sur 480)" in _log(
        "calibrate-sample", CAL
    )
    assert not any(n.startswith(("sample-", "labels-todo")) for n in _written())


def test_stratified_mismatched_judge_exits_2(jury_env):
    other = "f" * 64
    write_judge(CAL, "mimo", other, dict.fromkeys(unit_keys(jury_env), (True, None, 0)))
    assert _stratified("--name", "t") == 2
    assert "le juge mimo est discordant" in _log("calibrate-sample", CAL)


@pytest.mark.parametrize(
    "args",
    [
        ["--name", "t"],
        ["--false-share", "0.5"],
        ["--strata", "opus,mimo"],
        ["--strata", "opus,mimo", "--name", "Bad_Name"],
        ["--strata", "opus,mimo", "--name=-t"],
        ["--strata", "opus,mimo", "--name", "a" * 33],
        ["--strata", "opus,mimo", "--name", "t", "--false-share", "1.5"],
        ["--strata", "opus,mimo", "--name", "t", "--false-share", "-0.1"],
    ],
)
def test_stratified_option_misuse_exits_2(jury_env, args):
    assert _sample(*args, campaign=CAL) == 2
    assert not any(n.startswith(("sample-", "labels-todo")) for n in _written())


def test_stratified_name_of_32_characters_is_accepted(jury_env):
    assert _stratified("--size", "4", "--name", "a" * 32) == 0


def test_stratified_existing_manifest_is_never_overwritten(jury_env):
    assert _stratified("--size", "8", "--name", "t") == 0
    before = {n: (paths.calibration_dir() / n).read_bytes() for n in _written()}
    assert _stratified("--size", "8", "--name", "t", "--seed", "9") == 1
    assert {n: (paths.calibration_dir() / n).read_bytes() for n in _written()} == before
    assert "sample-sample-test-t.json existe déjà" in _log("calibrate-sample", CAL)


def test_stratified_second_name_excludes_keys_already_drawn(jury_env):
    assert _stratified("--size", "8", "--name", "t") == 0
    first = _manifest("t")
    drawn_t = set(first["strata"]["false"]["keys"]) | set(first["strata"]["true"]["keys"])
    assert _stratified("--size", "8", "--name", "u") == 0
    second = _manifest("u")
    drawn_u = set(second["strata"]["false"]["keys"]) | set(second["strata"]["true"]["keys"])
    assert not drawn_t & drawn_u
    assert second["reservoir"] == {"total": 480, "excluded_labeled": 0, "excluded_sampled": 8}
    assert second["strata"]["false"]["pool"] == 14 - 4
    # Population avant exclusion inchangée d'un tirage à l'autre : N_s de la pondération.
    assert (second["strata"]["false"]["population"], second["strata"]["true"]["population"]) == (
        14,
        466,
    )
    assert (
        second["strata"]["false"]["population_by_group"]
        == first["strata"]["false"]["population_by_group"]
    )
    assert _manifest("t") == first
    assert "8 unités déjà tirées par un manifeste d'échantillon" in _log("calibrate-sample", CAL)


def test_stratified_ignores_manifests_of_another_campaign_with_a_longer_name(jury_env, tmp_path):
    other = {**_manifest_stub(jury_env), "campaign": "sample-test-x"}
    path = paths.calibration_dir() / "sample-sample-test-x-t.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical_bytes(other))
    assert _stratified("--size", "8", "--name", "u") == 0
    assert _manifest("u")["reservoir"]["excluded_sampled"] == 0


def _manifest_stub(env):
    keys = unit_keys(env)
    stratum = {
        "population": 1,
        "population_by_group": {"qwen": 1, "non_qwen": 0},
        "pool": 1,
        "pool_by_group": {"qwen": 1, "non_qwen": 0},
        "quota": 1,
        "drawn": 1,
        "drawn_by_group": {"qwen": 1, "non_qwen": 0},
        "keys": [keys[0]],
    }
    return {
        "schema": "qb.calibration_sample/1",
        "campaign": CAL,
        "name": "t",
        "seed": 0,
        "size": 2,
        "false_share": 0.5,
        "generation_manifest": "a" * 64,
        "jury": [{"id": "opus", "manifest_hash": "b" * 64}],
        "restricting": [{"id": "opus", "manifest_hash": "b" * 64}],
        "reservoir": {"total": 1, "excluded_labeled": 0, "excluded_sampled": 0},
        "strata": {"false": stratum, "true": {**stratum, "keys": [keys[1]]}},
    }


def test_stratified_unreadable_manifest_of_the_campaign_exits_1(jury_env):
    path = paths.calibration_dir() / "sample-sample-test-old.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"{}")
    assert _stratified("--size", "8", "--name", "u") == 1
    assert "sample-sample-test-old.json : manifeste d'échantillon illisible" in _log(
        "calibrate-sample", CAL
    )


def test_stratified_excludes_labeled_keys_and_counts_them(jury_env):
    keys = unit_keys(jury_env)
    write_labels([label_line(k, True) for k in keys[:3]])
    assert _stratified("--size", "8", "--name", "t") == 0
    doc = _manifest("t")
    assert doc["reservoir"] == {"total": 480, "excluded_labeled": 3, "excluded_sampled": 0}
    assert doc["strata"]["false"]["pool"] == 11
    assert doc["strata"]["false"]["population"] == 14
    assert not set(keys[:3]) & (
        set(doc["strata"]["false"]["keys"]) | set(doc["strata"]["true"]["keys"])
    )


def test_stratified_filled_named_todo_blocks_a_new_draw(jury_env):
    assert _stratified("--size", "8", "--name", "t") == 0
    paths.sample_manifest_path(CAL, "t").unlink()
    path = paths.labels_todo_path(CAL, ".jsonl", "t")
    lines = read_jsonl(path)
    lines[2].update(label=True, author="A", labeled_at="2026-12-20")
    rewrite_jsonl(path, lines)
    before = path.read_bytes()
    assert _stratified("--size", "8", "--name", "t") == 1
    assert path.read_bytes() == before
    assert "contient déjà des étiquettes (ligne 3" in _log("calibrate-sample", CAL)


def test_unstratified_paths_are_unchanged():
    assert paths.labels_todo_path("c1", ".md").name == "labels-todo-c1.md"
    assert paths.labels_todo_path("c1", ".jsonl", "t").name == "labels-todo-c1-t.jsonl"
    assert paths.sample_manifest_path("c1", "t").name == "sample-c1-t.json"


# -- Plusieurs annotateurs à l'aveugle, page d'étiquetage et import (story 11.2) --------------

ANN = ("A1", "A2", "A3")


def _annotated(*extra):
    return _stratified("--annotators", ",".join(ANN), *extra)


def _ann_path(annotator, suffix, name="t"):
    return paths.labels_todo_path(CAL, suffix, name, annotator)


def _ann_files(name="t"):
    return {
        _ann_path(a, suffix, name).name: _ann_path(a, suffix, name).read_bytes()
        for a in ANN
        for suffix in (".jsonl", ".md", ".html")
    }


def test_annotators_get_the_same_keys_in_their_own_order(jury_env):
    assert _annotated("--size", "8", "--name", "t", "--seed", "3") == 0
    orders = {}
    for annotator in ANN:
        lines = read_jsonl(_ann_path(annotator, ".jsonl"))
        assert [validate(line) for line in lines] == ["qb.label/1"] * 8
        assert {line["author"] for line in lines} == {annotator}
        assert all(
            line["label"] is None and line["labeled_at"] is None and line["note"] is None
            for line in lines
        )
        orders[annotator] = [line["key"] for line in lines]
    assert len(set(orders["A1"])) == 8
    assert set(orders["A1"]) == set(orders["A2"]) == set(orders["A3"])
    assert len({tuple(order) for order in orders.values()}) >= 2
    doc = _manifest("t")
    assert validate(doc) == "qb.calibration_sample/1"
    assert doc["annotators"] == ["A1", "A2", "A3"]
    assert sorted(orders["A1"]) == sorted(
        doc["strata"]["false"]["keys"] + doc["strata"]["true"]["keys"]
    )
    # Pas de fichier unique à la place des jeux d'annotateur.
    assert not paths.labels_todo_path(CAL, ".jsonl", "t").exists()
    assert len(_written()) == 10  # 3 × (jsonl, md, html) + manifeste


def test_annotator_order_follows_the_annotator_fingerprint(jury_env):
    from slm_quality_bench.common.canonical import sha256_hex

    assert _annotated("--size", "8", "--name", "t", "--seed", "3") == 0
    for annotator in ANN:
        keys = [line["key"] for line in read_jsonl(_ann_path(annotator, ".jsonl"))]
        expected = sorted(
            keys, key=lambda k: (sha256_hex([3, "calibration-order", annotator, k]), k)
        )
        assert keys == expected


def test_same_draw_twice_gives_the_same_bytes_for_every_file(jury_env):
    assert _annotated("--size", "8", "--name", "t", "--seed", "3") == 0
    first = _ann_files()
    manifest_bytes = paths.sample_manifest_path(CAL, "t").read_bytes()
    for path in paths.calibration_dir().iterdir():
        path.unlink()
    assert _annotated("--size", "8", "--name", "t", "--seed", "3") == 0
    assert _ann_files() == first
    assert paths.sample_manifest_path(CAL, "t").read_bytes() == manifest_bytes


def test_annotator_files_are_blind(jury_env):
    assert _annotated("--size", "8", "--name", "t", "--seed", "3") == 0
    all_keys = [line["key"] for line in read_jsonl(_ann_path("A1", ".jsonl"))]
    for annotator in ANN:
        others = [a for a in ANN if a != annotator]
        for suffix in (".md", ".html"):
            text = _ann_path(annotator, suffix).read_text(encoding="utf-8")
            for key in all_keys:
                assert key not in text
                assert key.split("|")[1] not in text  # nom de modèle
            for forbidden in (
                "opus",
                "mimo",
                "gemini",
                "strate",
                "Strate",
                "model-",
                "sample-test|",
            ):
                assert forbidden not in text
            for other in others:
                assert other not in text
            assert text.count("Item ") >= 8
            assert SECRET_QUESTION in text and SECRET_OUTPUT in text
        # Le .jsonl porte les clés : il reste chez qui coordonne, rien ne dit de le remettre.
        assert ".jsonl" not in _ann_path(annotator, ".md").read_text(encoding="utf-8")
        assert f"labels-todo-sample-test-t-{annotator}.html" in _ann_path(
            annotator, ".md"
        ).read_text(encoding="utf-8")
        jsonl = _ann_path(annotator, ".jsonl").read_text(encoding="utf-8")
        for other in others:
            assert other not in jsonl
    log = _log("calibrate-sample", CAL)
    assert "remettre à chacun sa seule page .html" in log and "reste chez qui coordonne" in log


def test_html_page_is_standalone_and_names_its_storage_and_export(jury_env):
    assert _annotated("--size", "8", "--name", "t", "--seed", "3") == 0
    page = _ann_path("A2", ".html").read_text(encoding="utf-8")
    assert page.startswith("<!DOCTYPE html>")
    assert page.count("<article") == 8
    for external in ("http://", "https://", " src=", "@import", "fetch(", "XMLHttpRequest"):
        assert external not in page
    assert "prefers-color-scheme:dark" in page
    assert '"storage_key":"qb-labels:sample-test:t:A2"' in page
    assert '"export_name":"labels-export-sample-test-t-A2.jsonl"' in page
    assert f'"keys_sha256":"{_header()["keys_sha256"]}"' in page
    assert "keys_sha256: cfg.keys_sha256" in page  # en-tête de l'export
    for word in ("Vrai", "Faux", "Indécidable", "Exporter", "<progress"):
        assert word in page
    assert "labels-todo-sample-test-t-A2.md" not in page


def test_labeling_page_escapes_texts_and_protects_the_embedded_json():
    from slm_quality_bench.report.labeling_page import render_labeling_page

    item = {
        "number": 1,
        "criterion_question": "La réponse contient-elle <b>x</b> ?",
        "instruction": "Écrire </script><script>alert(1)</script> & plus",
        "answer": '"citation" <!-- piège -->',
    }
    page = render_labeling_page("c1", "t", "A1", [item], "f" * 64).decode("utf-8")
    assert "<b>x</b>" not in page and "&lt;b&gt;x&lt;/b&gt;" in page
    assert "alert(1)</script>" not in page
    assert "&lt;/script&gt;&lt;script&gt;alert(1)" in page
    assert "&amp; plus" in page and "&lt;!-- piège --&gt;" in page
    config_block = page.split('id="qb-config">')[1].split("</script>")[0]
    assert "<" not in config_block and '"campaign":"c1"' in config_block
    assert page.count("</script>") == 2  # le bloc JSON et le script, rien d'autre


@pytest.mark.parametrize(
    ("args", "fragment"),
    [
        (["--annotators", "A1,A2"], "--annotators n'a de sens qu'avec --strata"),
        (["--annotators", "A1"], "au moins deux"),
        (["--annotators", "A1,A1"], "pseudonyme en double (A1"),
        (["--annotators", "A1,a1"], "pseudonyme en double"),
        (["--annotators", "A1,A 2"], "motif"),
        (["--annotators", "A1,_x"], "motif"),
        (["--annotators", "A1," + "x" * 33], "motif"),
        (["--annotators", "A1,"], "motif"),
    ],
)
def test_annotators_misuse_exits_2_and_writes_nothing(jury_env, args, fragment):
    strata = [] if args[1] == "A1,A2" else ["--strata", JURY, "--name", "t"]
    assert _sample("--size", "8", *strata, *args, campaign=CAL) == 2
    assert fragment in _log("calibrate-sample", CAL)
    assert _written() == []


def test_annotators_pseudonym_of_32_characters_is_accepted(jury_env):
    long = "A" + "b" * 31
    assert _stratified("--size", "8", "--name", "t", "--annotators", f"A1,{long}") == 0
    assert paths.labels_todo_path(CAL, ".html", "t", long).exists()
    assert _manifest("t")["annotators"] == ["A1", long]


def test_stratified_without_annotators_writes_the_single_file_and_a_null_field(jury_env):
    assert _stratified("--size", "8", "--name", "t") == 0
    assert _manifest("t")["annotators"] is None
    assert sorted(_written()) == [
        "labels-todo-sample-test-t.jsonl",
        "labels-todo-sample-test-t.md",
        "sample-sample-test-t.json",
    ]
    lines = read_jsonl(paths.labels_todo_path(CAL, ".jsonl", "t"))
    assert {line["author"] for line in lines} == {None}


def test_annotated_draw_has_the_same_keys_as_the_plain_one(jury_env):
    assert _stratified("--size", "8", "--name", "t", "--seed", "3") == 0
    plain = _manifest("t")["strata"]
    for path in paths.calibration_dir().iterdir():
        path.unlink()
    assert _annotated("--size", "8", "--name", "t", "--seed", "3") == 0
    assert _manifest("t")["strata"] == plain


def test_filled_annotator_file_blocks_a_new_draw(jury_env):
    assert _annotated("--size", "8", "--name", "t") == 0
    paths.sample_manifest_path(CAL, "t").unlink()
    path = _ann_path("A2", ".jsonl")
    lines = read_jsonl(path)
    lines[4].update(label=False, labeled_at="2026-12-20")
    rewrite_jsonl(path, lines)
    before = {p.name: p.read_bytes() for p in paths.calibration_dir().iterdir()}
    assert _annotated("--size", "8", "--name", "t") == 1
    assert "labels-todo-sample-test-t-A2.jsonl contient déjà des étiquettes (ligne 5" in _log(
        "calibrate-sample", CAL
    )
    assert {p.name: p.read_bytes() for p in paths.calibration_dir().iterdir()} == before


def test_unfilled_annotator_files_do_not_block_a_redraw(jury_env):
    """``author`` prérempli n'est pas une saisie."""
    assert _annotated("--size", "8", "--name", "t") == 0
    paths.sample_manifest_path(CAL, "t").unlink()
    assert _annotated("--size", "8", "--name", "t") == 0


def test_stratified_skips_keys_of_an_unfilled_simple_todo(jury_env):
    assert _sample("--size", "40", "--seed", "1", campaign=CAL) == 0
    simple = {line["key"] for line in read_jsonl(paths.labels_todo_path(CAL, ".jsonl"))}
    assert len(simple) == 40
    assert _stratified("--size", "8", "--name", "t") == 0
    doc = _manifest("t")
    drawn = set(doc["strata"]["false"]["keys"]) | set(doc["strata"]["true"]["keys"])
    assert drawn and not drawn & simple
    removed = len(simple & set(unit_keys(jury_env)))
    assert doc["reservoir"] == {"total": 480, "excluded_labeled": 0, "excluded_sampled": removed}
    assert doc["strata"]["false"]["population"] + doc["strata"]["true"]["population"] == 480
    assert f"{removed} unités déjà tirées" in _log("calibrate-sample", CAL)
    assert f"dont {removed} seulement par un labels-todo" in _log("calibrate-sample", CAL)


def test_stratified_skips_keys_of_unfilled_annotator_todos(jury_env):
    assert _annotated("--size", "8", "--name", "t") == 0
    first = {line["key"] for line in read_jsonl(_ann_path("A1", ".jsonl"))}
    paths.sample_manifest_path(CAL, "t").unlink()  # seul le fichier non rempli reste la trace
    assert _stratified("--size", "8", "--name", "u") == 0
    doc = _manifest("u")
    assert not first & (set(doc["strata"]["false"]["keys"]) | set(doc["strata"]["true"]["keys"]))
    assert doc["reservoir"]["excluded_sampled"] == 8


def test_stratified_skips_keys_of_a_half_filled_annotator_todo(jury_env):
    """Un jeu rempli à moitié n'est pas encore dans labels.jsonl : ses clés restent écartées."""
    assert _annotated("--size", "8", "--name", "t") == 0
    path = _ann_path("A2", ".jsonl")
    lines = read_jsonl(path)
    lines[0].update(label=True, labeled_at="2026-12-20")
    rewrite_jsonl(path, lines)
    first = {line["key"] for line in lines}
    paths.sample_manifest_path(CAL, "t").unlink()
    assert _stratified("--size", "8", "--name", "u") == 0
    doc = _manifest("u")
    assert not first & (set(doc["strata"]["false"]["keys"]) | set(doc["strata"]["true"]["keys"]))
    assert doc["reservoir"]["excluded_sampled"] == 8


def test_annotator_files_never_overwrite_a_sample_named_name_dash_annotator(jury_env):
    assert _stratified("--size", "8", "--name", "t-a2") == 0
    before = {p.name: p.read_bytes() for p in paths.calibration_dir().iterdir()}
    assert _stratified("--size", "8", "--name", "t", "--annotators", "A1,a2") == 1
    assert "sample-sample-test-t-a2.json existe" in _log("calibrate-sample", CAL)
    assert {p.name: p.read_bytes() for p in paths.calibration_dir().iterdir()} == before


def test_todos_of_other_campaigns_are_ignored(jury_env):
    other = paths.labels_todo_path("sample-test-2", ".jsonl")
    other.parent.mkdir(parents=True, exist_ok=True)
    keys = unit_keys(jury_env)
    foreign = [label_line(k.replace("sample-test|", "sample-test-2|", 1), None) for k in keys[:5]]
    other.write_bytes(b"".join(canonical_bytes(r) + b"\n" for r in foreign))
    assert _stratified("--size", "8", "--name", "t") == 0
    assert _manifest("t")["reservoir"]["excluded_sampled"] == 0


def _header(annotator="A2", name="t", **overrides):
    """En-tête qu'écrit la page de ce jeu : empreinte recalculée à la main (sha256 du JSON
    canonique), pas par ``export_fingerprint``."""
    import hashlib

    todo = _ann_path(annotator, ".jsonl", name)
    keys = [line["key"] for line in read_jsonl(todo)] if todo.exists() else []
    digest = hashlib.sha256(canonical_bytes(["calibration-export", keys])).hexdigest()
    header = {"annotator": annotator, "campaign": CAL, "keys_sha256": digest, "name": name}
    return {**header, **overrides}


def _export(records, name="export.jsonl", header=None):
    path = paths.calibration_dir().parent / name
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [_header() if header is None else header, *records]
    path.write_bytes(
        b"".join(json.dumps(r, ensure_ascii=False).encode("utf-8") + b"\n" for r in lines)
    )
    return path


def _import(file, annotator="A2", name="t"):
    from slm_quality_bench.__main__ import main

    return main(
        [
            "calibrate-import",
            "--campaign",
            CAL,
            "--name",
            name,
            "--annotator",
            annotator,
            "--file",
            str(file),
        ]
    )


GOOD_EXPORT = [
    {"item": 3, "label": True, "labeled_at": "2026-12-21T08:30:00Z", "note": None},
    {"item": 1, "label": "undecidable", "labeled_at": "2026-12-21", "note": "ambigu"},
    {"item": 8, "label": False, "labeled_at": "2026-12-21T09:00:00Z", "note": "é"},
]


def test_import_fills_the_annotator_file_and_never_touches_labels(jury_env):
    assert _annotated("--size", "8", "--name", "t", "--seed", "3") == 0
    other_files = {p: p.read_bytes() for p in paths.calibration_dir().iterdir()}
    labels_before = paths.labels_path().exists()
    assert not labels_before
    assert _import(_export(GOOD_EXPORT)) == 0
    lines = read_jsonl(_ann_path("A2", ".jsonl"))
    original = [line["key"] for line in lines]
    assert [validate(line) for line in lines] == ["qb.label/1"] * 8
    assert {line["author"] for line in lines} == {"A2"}
    assert (lines[2]["label"], lines[2]["labeled_at"], lines[2]["note"]) == (
        True,
        "2026-12-21T08:30:00Z",
        None,
    )
    assert (lines[0]["label"], lines[0]["labeled_at"], lines[0]["note"]) == (
        "undecidable",
        "2026-12-21",
        "ambigu",
    )
    assert (lines[7]["label"], lines[7]["note"]) == (False, "é")
    assert [line["label"] for i, line in enumerate(lines) if i not in (0, 2, 7)] == [None] * 5
    assert all(
        line["labeled_at"] is None and line["note"] is None
        for i, line in enumerate(lines)
        if i not in (0, 2, 7)
    )
    assert [line["key"] for line in lines] == original  # ordre et clés inchangés
    # Rien d'autre n'a bougé, labels.jsonl n'existe toujours pas.
    for path, data in other_files.items():
        if path != _ann_path("A2", ".jsonl"):
            assert path.read_bytes() == data
    assert not paths.labels_path().exists()
    log = _log("calibrate-import", CAL)
    assert "3 nouveaux items étiquetés (1 vrais, 1 faux, 1 indécidables)" in log
    assert "0 déjà importés à l'identique ; 3 sur 8 remplis" in log
    assert "labels.jsonl n'est pas modifié" in log


def test_same_export_imported_twice_changes_nothing(jury_env):
    assert _annotated("--size", "8", "--name", "t") == 0
    export = _export(GOOD_EXPORT)
    assert _import(export) == 0
    before = _ann_path("A2", ".jsonl").read_bytes()
    assert _import(export) == 0
    assert "0 nouveaux items étiquetés" in _log("calibrate-import", CAL)
    assert "3 déjà importés à l'identique ; 3 sur 8 remplis" in _log("calibrate-import", CAL)
    assert _ann_path("A2", ".jsonl").read_bytes() == before


def test_cumulative_export_completes_a_partial_import(jury_env):
    assert _annotated("--size", "8", "--name", "t") == 0
    assert _import(_export(GOOD_EXPORT[:1])) == 0
    extra = {"item": 5, "label": False, "labeled_at": "2026-12-22", "note": None}
    assert _import(_export([*GOOD_EXPORT, extra])) == 0
    lines = read_jsonl(_ann_path("A2", ".jsonl"))
    assert [line["label"] for line in lines] == [
        "undecidable",
        None,
        True,
        None,
        False,
        None,
        None,
        False,
    ]
    assert "3 nouveaux items étiquetés (0 vrais, 2 faux, 1 indécidables), 1 déjà importés" in (
        _log("calibrate-import", CAL)
    )


@pytest.mark.parametrize(
    "change",
    [{"label": False}, {"labeled_at": "2026-12-22T08:30:00Z"}, {"note": "revu"}],
)
def test_changed_value_of_an_imported_item_exits_1_and_changes_nothing(jury_env, change):
    assert _annotated("--size", "8", "--name", "t") == 0
    assert _import(_export(GOOD_EXPORT)) == 0
    before = _ann_path("A2", ".jsonl").read_bytes()
    changed = [{**GOOD_EXPORT[0], **change}, *GOOD_EXPORT[1:]]
    assert _import(_export(changed)) == 1
    assert "ligne 2 : item 3 déjà importé avec une autre valeur" in _log("calibrate-import", CAL)
    assert _ann_path("A2", ".jsonl").read_bytes() == before


@pytest.mark.parametrize(
    ("header", "fragment"),
    [
        ({"annotator": "A1"}, "export d'un autre jeu (annotator 'A1', attendu 'A2')"),
        ({"name": "u"}, "export d'un autre jeu (name 'u', attendu 't')"),
        ({"campaign": "autre"}, "export d'un autre jeu (campaign 'autre'"),
        ({"keys_sha256": "0" * 64}, "export d'un autre jeu (keys_sha256"),
    ],
)
def test_export_of_another_set_exits_1_and_writes_nothing(jury_env, header, fragment):
    assert _annotated("--size", "8", "--name", "t") == 0
    before = {p: p.read_bytes() for p in paths.calibration_dir().iterdir()}
    assert _import(_export(GOOD_EXPORT, header={**_header(), **header})) == 1
    assert fragment in _log("calibrate-import", CAL)
    assert {p: p.read_bytes() for p in paths.calibration_dir().iterdir()} == before


def test_export_of_annotator_a1_cannot_be_imported_as_a2(jury_env):
    """Même tirage, mêmes clés, autre ordre : l'empreinte d'A1 ne passe pas chez A2."""
    assert _annotated("--size", "8", "--name", "t") == 0
    a1 = _header(annotator="A1")
    assert _import(_export(GOOD_EXPORT, header={**a1, "annotator": "A2"})) == 1
    assert "export d'un autre jeu (keys_sha256" in _log("calibrate-import", CAL)
    assert _import(_export(GOOD_EXPORT, header=a1), annotator="A1") == 0


def test_export_without_header_exits_1(jury_env):
    assert _annotated("--size", "8", "--name", "t") == 0
    assert _import(_export(GOOD_EXPORT[1:], header=GOOD_EXPORT[0])) == 1
    assert "ligne 1 : en-tête annotator, campaign, keys_sha256 et name attendu" in _log(
        "calibrate-import", CAL
    )
    assert _import(_export([])) == 1
    assert "export vide (aucun item)" in _log("calibrate-import", CAL)


def _bad(**overrides):
    return [{**GOOD_EXPORT[0], **overrides}]


@pytest.mark.parametrize(
    ("records", "raw", "fragment"),
    [
        (None, b"", "export vide"),
        (None, codecs.BOM_UTF8 + b'{"item": 1}\n', "BOM"),
        (None, b"{pas du json\n", "ligne 1 illisible"),
        (None, canonical_bytes(GOOD_EXPORT[0]), "sans fin de ligne"),
        (_bad(item=0), None, "ligne 2 : item 0 inexistant (1 à 8)"),
        (_bad(item=9), None, "item 9 inexistant (1 à 8)"),
        (_bad(item="3"), None, "item '3' inexistant"),
        (_bad(item=True), None, "item True inexistant"),
        (_bad(label=None), None, "label None invalide"),
        (_bad(label=1), None, "label 1 invalide"),
        (_bad(label="vrai"), None, "label 'vrai' invalide"),
        (_bad(labeled_at=None), None, "labeled_at absent ou invalide"),
        (_bad(labeled_at="2026-13-45"), None, "n'est pas une date réelle"),
        (_bad(labeled_at="20/12/2026"), None, "hors schéma"),
        (_bad(note=3), None, "note invalide"),
        ([{k: v for k, v in GOOD_EXPORT[0].items() if k != "note"}], None, "champs item"),
        ([{**GOOD_EXPORT[0], "extra": 1}], None, "champs item"),
        ([GOOD_EXPORT[0], {**GOOD_EXPORT[1], "item": 3}], None, "ligne 3 : item 3 en double"),
    ],
)
def test_invalid_export_exits_1_and_writes_nothing(jury_env, records, raw, fragment):
    assert _annotated("--size", "8", "--name", "t") == 0
    before = {p: p.read_bytes() for p in paths.calibration_dir().iterdir()}
    if raw is not None:
        export = paths.calibration_dir().parent / "export.jsonl"
        export.write_bytes(raw)
    else:
        export = _export(records)
    assert _import(export) == 1
    assert fragment in _log("calibrate-import", CAL)
    assert {p: p.read_bytes() for p in paths.calibration_dir().iterdir()} == before
    assert not paths.labels_path().exists()


def test_import_without_todo_or_export_exits_1(jury_env):
    assert _import(_export(GOOD_EXPORT)) == 1  # tirage jamais fait
    assert "absent : lancer calibrate-sample --annotators" in _log("calibrate-import", CAL)
    assert _annotated("--size", "8", "--name", "t") == 0
    assert _import(paths.calibration_dir() / "absent.jsonl") == 1
    assert "export absent" in _log("calibrate-import", CAL)


def test_import_refuses_a_todo_whose_author_was_changed(jury_env):
    assert _annotated("--size", "8", "--name", "t") == 0
    assert _import(_export(GOOD_EXPORT), annotator="A9") == 1  # fichier absent
    path = _ann_path("A2", ".jsonl")
    lines = read_jsonl(path)
    lines[3]["author"] = "A1"
    rewrite_jsonl(path, lines)
    assert _import(_export(GOOD_EXPORT)) == 1
    assert "ligne 4 : auteur 'A1' au lieu de 'A2'" in _log("calibrate-import", CAL)


@pytest.mark.parametrize(
    ("extra", "fragment"),
    [
        (["--annotator", "a b"], "--annotator : motif"),
        (["--name", "Bad"], "--name : motif"),
    ],
)
def test_import_option_misuse_exits_2(jury_env, extra, fragment):
    from slm_quality_bench.__main__ import main

    base = ["--campaign", CAL, "--name", "t", "--annotator", "A1", "--file", "x.jsonl"]
    argv = ["calibrate-import", *base]
    for flag, value in zip(extra[::2], extra[1::2], strict=True):
        argv[argv.index(flag) + 1] = value
    assert main(argv) == 2
    assert fragment in _log("calibrate-import", CAL)


def test_import_never_writes_labels_even_when_the_file_exists(jury_env):
    write_labels([label_line(unit_keys(jury_env)[0], True)])
    before = paths.labels_path().read_bytes()
    assert _annotated("--size", "8", "--name", "t") == 0
    assert _import(_export(GOOD_EXPORT)) == 0
    assert paths.labels_path().read_bytes() == before


# Lecture par paire (clé, auteur) et référence par majorité.


def _author_line(key, label, author, **overrides):
    return label_line(key, label, author=author, **overrides)


def test_majority_of_humans_is_the_reference_label(env):
    k = env["keys"]
    write_labels(
        [
            _author_line(k[0], True, "A1"),
            _author_line(k[0], True, "A2"),
            _author_line(k[0], False, "A3"),
            _author_line(k[1], True, "A1"),
            _author_line(k[1], False, "A2"),
            _author_line(k[1], "undecidable", "A3"),
            _author_line(k[2], False, "A1"),
            _author_line(k[3], "undecidable", "A1"),
            _author_line(k[3], "undecidable", "A2"),
            _author_line(k[4], True, "A1"),
            _author_line(k[4], None, "A2"),
            _author_line(k[5], True, "A1"),
            _author_line(k[5], True, "A2"),
            _author_line(k[5], False, "A3"),
            _author_line(k[5], False, "A4"),
        ]
    )
    assert _run() == 0
    labels = _report()["labels"]
    # k0 vrai (2 contre 1) ; k1 égalité ; k2 faux (un auteur) ; k3 sans vote ; k4 vrai ; k5 égalité.
    assert labels["used"] == 3 and (labels["true"], labels["false"]) == (2, 1)
    assert labels["ties"] == 2
    assert labels["authors"] == 4
    assert labels["multi_annotated"] == 4  # k0, k1, k3 (deux indécidables) et k5
    assert labels["lines"] == 15 and labels["to_label"] == 1 and labels["undecidable"] == 3


def test_labels_reader_exposes_authors_multi_keys_and_ties(env):
    from slm_quality_bench.report.calibration import read_labels

    k = env["keys"]
    write_labels(
        [
            _author_line(k[0], True, "A1"),
            _author_line(k[0], False, "A2"),
            _author_line(k[1], "undecidable", "A1"),
            _author_line(k[2], False, "A2"),
            _author_line(k[3], None, "A3"),
        ]
    )
    labels = read_labels(CAMPAIGN, frozenset(k))
    assert labels.by_author == {
        "A1": {k[0]: True, k[1]: "undecidable"},
        "A2": {k[0]: False, k[2]: False},
    }
    assert labels.multi_keys == frozenset({k[0]})
    assert labels.ties == 1 and dict(labels.values) == {k[2]: False}
    assert labels.campaign_keys == frozenset(k[:4])


def test_same_key_with_different_authors_is_accepted_and_same_pair_is_refused(env):
    k = env["keys"]
    write_labels([_author_line(k[0], True, "A1"), _author_line(k[0], True, "A2")])
    assert _run() == 0
    for suffix in (".md", ".json"):
        paths.calibration_report_path(CAMPAIGN, suffix).unlink()
    write_labels(
        [
            _author_line(k[0], True, "A1"),
            _author_line(k[1], True, "A1"),
            _author_line(k[0], False, "A1"),
        ]
    )
    _assert_refused(1)
    assert "labels.jsonl ligne 3 : paire (clé, auteur) en double" in _log()


def test_report_markdown_gives_authors_multi_keys_and_ties(env):
    k = env["keys"]
    write_labels(
        [
            _author_line(k[0], True, "A1"),
            _author_line(k[0], False, "A2"),
            _author_line(k[1], True, "A1"),
        ]
    )
    assert _run() == 0
    assert (
        "Auteurs : 2 ; clés étiquetées par au moins deux auteurs : 1 ; égalités sans étiquette de référence : 1."
        in _markdown()
    )


# -- Rapport enrichi (story 11.4) -----------------------------------------------------------

FORBIDDEN_IN_REPORT = ("seuil recommandé", "nouveau seuil", "seuil conseillé")


def _calibrate_cal(*extra):
    from slm_quality_bench.__main__ import main

    return main(["calibrate", "--campaign", CAL, *extra])


def _cal_report():
    return json.loads(paths.calibration_report_path(CAL, ".json").read_text(encoding="utf-8"))


def _cal_markdown():
    return paths.calibration_report_path(CAL, ".md").read_text(encoding="utf-8")


def test_classes_pi_and_newcombe_of_a_configuration(env):
    assert _run("--cascade-margins", MARGINS) == 0
    winnow = _config(_report(), "winnow")
    classes = winnow["classes"]
    assert (classes["tp"], classes["fn"], classes["fp"], classes["tn"], classes["n"]) == (
        8,
        2,
        3,
        7,
        20,
    )
    assert classes["tpr"] == pytest.approx(0.8) and classes["tnr"] == pytest.approx(0.7)
    assert classes["accuracy"] == pytest.approx(0.75)
    assert classes["scott_pi"] == pytest.approx(0.49875, abs=1e-5)
    assert classes["tpr_ci_low"] == pytest.approx(wilson_interval(8, 10)[0])
    assert classes["tnr_ci_high"] == pytest.approx(wilson_interval(7, 10)[1])
    # Le biais existant ne change pas ; son intervalle de Newcombe (7/10 contre 8/10) s'ajoute.
    bias = winnow["qwen_bias"]
    assert bias["bias"] == pytest.approx(-0.1)
    assert bias["diff_ci"]["low"] == pytest.approx(-0.43539, abs=1e-4)
    assert bias["diff_ci"]["high"] == pytest.approx(0.26461, abs=1e-4)
    # Haiku : 17 accords sur 20, mêmes étiquettes.
    haiku = _config(_report(), "haiku")["classes"]
    assert (haiku["tp"] + haiku["tn"], haiku["n"]) == (17, 20)
    # Les marges de cascade portent aussi les classes.
    assert _margin(_report(), 0.0)["classes"]["tp"] == 8


def test_criterion_types_are_listed_with_their_counts(env):
    assert _run("--cascade-margins", MARGINS) == 0
    by_type = _config(_report(), "winnow")["by_criterion_type"]
    assert sorted(by_type) == ["comptage", "contenu", "forme", "interdit", "registre"]
    assert by_type["contenu"]["n"] == 20 and by_type["contenu"]["tp"] == 8
    for name in ("comptage", "interdit", "forme", "registre"):
        assert by_type[name]["n"] == 0
        assert by_type[name]["tpr"] is None and by_type[name]["scott_pi"] is None
    markdown = _markdown()
    for title in (
        "## Classes et accord corrigé du hasard",
        "## Biais Qwen avec intervalle de Newcombe",
        "## Par type de critère",
        "## Mesures pondérées par strate",
        "## Accord entre humains",
    ):
        assert title in markdown
    assert "ne dépendent pas de la part de vrais" in markdown
    assert "Un seul annotateur" in markdown
    assert "Aucun tirage stratifié" in markdown
    assert _report()["stratified"] is None
    assert _report()["humans"] == {"status": "single_annotator", "ties": 0}
    assert "[−43,5 pts ; +26,5 pts]" in markdown.replace("\u202f", " ").replace("\xa0", " ")


def test_flip_rate_of_a_judge_and_its_replay(env):
    assert _run() == 0
    (stability,) = [s for s in _report()["stability"] if s["judge"] == "haiku"]
    assert stability["flip_rate"] == pytest.approx(3 / 96)
    assert stability["flip_ci_low"] == pytest.approx(0.010684, abs=1e-5)
    assert stability["flip_ci_high"] == pytest.approx(0.087887, abs=1e-5)
    markdown = _markdown()
    assert "Taux de verdicts inversés" in markdown
    assert "vrai → faux 2, faux → vrai 1" in markdown.replace("\u202f", "")
    other = [s for s in _report()["stability"] if s["judge"] == "winnow"][0]
    assert other["flip_rate"] is None and other["flip_ci_low"] is None


def test_thresholds_and_proposal_are_unchanged_and_no_new_threshold_appears(env):
    assert (
        _run("--cascade-margins", MARGINS, "--min-agreement", "0.95", "--max-qwen-bias", "0.05")
        == 0
    )
    report = _report()
    assert report["proposal"]["status"] == "none_admissible"
    assert _config(report, "haiku")["admissibility"] == {
        "agreement": False,
        "qwen_bias": False,
        "admissible": False,
    }
    assert report["settings"]["min_agreement"] == 0.95
    markdown = _markdown()
    for text in FORBIDDEN_IN_REPORT:
        assert text not in markdown
    assert "95,0" in markdown and "5,0" in markdown


def _human_label(key, label, author):
    return label_line(key, label, author=author)


def test_human_agreement_between_three_annotators(env):
    k = env["labeled"]["qwen"][:5]
    write_labels(
        [
            _human_label(k[0], True, "A1"),
            _human_label(k[0], True, "A2"),
            _human_label(k[0], True, "A3"),
        ]
        + [_human_label(k[1], False, a) for a in ("A1", "A2", "A3")]
        + [_human_label(k[2], True, "A1"), _human_label(k[2], True, "A2")]
        + [_human_label(k[2], False, "A3")]
        + [_human_label(k[3], False, "A1"), _human_label(k[3], False, "A2")]
        + [_human_label(k[3], "undecidable", "A3")]
        + [_human_label(k[4], True, "A1"), _human_label(k[4], False, "A2")]
    )
    assert _run() == 0
    report = _report()
    humans = report["humans"]
    assert humans["status"] == "computed"
    assert (humans["units"], humans["annotators"], humans["ties"]) == (5, 3, 1)
    assert humans["authors"] == ["A1", "A2", "A3"]
    assert humans["alpha"] == pytest.approx(0.42857, abs=1e-5)
    assert humans["alpha_ci_low"] is not None and humans["alpha_ci_low"] <= humans["alpha"]
    assert humans["alpha_ci_high"] is not None and humans["alpha_ci_high"] >= humans["alpha"]
    assert humans["bootstrap"] == {"resamples": 1000, "seed": 0}
    pairs = {(p["a"], p["b"]): (p["n"], p["agree"]) for p in humans["pairs"]}
    assert pairs == {("A1", "A2"): (5, 4), ("A1", "A3"): (3, 2), ("A2", "A3"): (3, 2)}
    # Référence par majorité : la clé à égalité (k4) est retirée.
    assert report["labels"]["used"] == 4 and report["labels"]["ties"] == 1
    markdown = _markdown()
    assert "`A1` / `A2`" in markdown and "α de Krippendorff" in markdown
    assert "égalités sans étiquette de référence : 1" in markdown
    # Déterminisme : deux passes, mêmes octets.
    first = paths.calibration_report_path(CAMPAIGN, ".json").read_bytes()
    assert _run() == 0
    assert paths.calibration_report_path(CAMPAIGN, ".json").read_bytes() == first


def _label_stratum(keys, human_values):
    return [label_line(k, v) for k, v in zip(keys, human_values, strict=False)]


def test_stratified_weights_and_raw_measures_are_both_published(jury_env):
    assert _stratified("--size", "8", "--name", "t", "--seed", "3") == 0
    strata = _manifest("t")["strata"]
    false_keys, true_keys = strata["false"]["keys"], strata["true"]["keys"]
    # mimo suit le jury : faux dans la strate « false », vrai dans la strate « true ».
    write_labels(
        _label_stratum(false_keys, [False, False, False, True])
        + _label_stratum(true_keys, [True, True, True, False])
    )
    assert _calibrate_cal() == 0
    report = _cal_report()
    block = report["stratified"]
    assert block["status"] == "computed"
    assert block["jury"] == ["opus", "mimo", "gemini-decision"]
    assert block["manifests"] == ["sample-sample-test-t.json"]
    assert block["population"] == 480
    assert block["strata"]["false"] == {
        "population": 14,
        "weight": pytest.approx(14 / 480),
        "labeled": 4,
        "labeled_true": 1,
        "labeled_false": 3,
    }
    assert block["strata"]["true"]["population"] == 466
    assert block["strata"]["true"]["labeled"] == 4
    assert block["bootstrap"] == {"resamples": 1000, "seed": 0}
    assert block["recorded_sizes"] == [
        {
            "manifest": "sample-sample-test-t.json",
            "false": 14,
            "true": 466,
            "same_jury": True,
            "matches": True,
        }
    ]
    assert block["sizes_match"] is True
    mimo = next(c for c in block["configurations"] if c["id"] == "mimo")
    assert mimo["status"] == "estimable" and mimo["n"] == {"false": 4, "true": 4}
    assert mimo["accuracy"]["value"] == pytest.approx(0.75)
    assert mimo["tpr"]["value"] == pytest.approx(0.990085, abs=1e-6)
    assert mimo["tnr"]["value"] == pytest.approx(0.082677, abs=1e-6)
    for name in ("accuracy", "tpr", "tnr"):
        assert mimo[name]["ci_low"] <= mimo[name]["value"] <= mimo[name]["ci_high"]
    # Mesures brutes à côté : TPR et TNR bruts de 3/4 chacun.
    raw = next(c for c in report["configurations"] if c["id"] == "mimo")["classes"]
    assert raw["tpr"] == pytest.approx(0.75) and raw["tnr"] == pytest.approx(0.75)
    markdown = _cal_markdown()
    assert "## Mesures pondérées par strate" in markdown
    assert "la mesure brute flatte le TNR des juges du jury" in markdown
    assert "99,0" in markdown and "8,3" in markdown


def test_strata_sizes_changed_since_the_draw_are_flagged(jury_env):
    # Tailles consignées au tirage différentes des tailles recalculées (juge du jury relancé
    # depuis, par exemple) : les poids restent ceux d'aujourd'hui, l'écart est publié.
    assert _stratified("--size", "8", "--name", "t", "--seed", "3") == 0
    path = paths.sample_manifest_path(CAL, "t")
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["strata"]["false"]["population"] = 20
    manifest["strata"]["true"]["population"] = 460
    path.write_text(json.dumps(manifest), encoding="utf-8")
    write_labels(_label_stratum(manifest["strata"]["true"]["keys"], [True, True, True, False]))
    assert _calibrate_cal() == 0
    block = _cal_report()["stratified"]
    assert block["strata"]["false"]["population"] == 14
    assert block["sizes_match"] is False
    assert block["recorded_sizes"][0]["matches"] is False
    assert (block["recorded_sizes"][0]["false"], block["recorded_sizes"][0]["true"]) == (20, 460)
    markdown = _cal_markdown()
    assert "les tailles de strate ont changé depuis le tirage" in markdown
    assert "`sample-sample-test-t.json` comptait 20 unités « faux » et 460 « vrai »" in markdown
    assert "tailles de strate au tirage (faux 20, vrai 460)" in _log("calibrate", CAL)


def test_manifest_of_another_jury_is_not_compared(jury_env):
    assert _stratified("--size", "6", "--name", "t") == 0
    assert _sample("--strata", "opus,mimo", "--size", "4", "--name", "u", campaign=CAL) == 0
    assert _calibrate_cal() == 0
    block = _cal_report()["stratified"]
    other = block["recorded_sizes"][1]
    assert other["same_jury"] is False and other["matches"] is None
    assert block["sizes_match"] is True
    assert "ont changé depuis le tirage" not in _cal_markdown()


def test_stratum_without_labels_is_not_estimable(jury_env):
    assert _stratified("--size", "8", "--name", "t", "--seed", "3") == 0
    false_keys = _manifest("t")["strata"]["false"]["keys"]
    write_labels(_label_stratum(false_keys, [False, False, True, True]))
    assert _calibrate_cal() == 0
    block = _cal_report()["stratified"]
    mimo = next(c for c in block["configurations"] if c["id"] == "mimo")
    assert mimo["status"] == "not_estimable" and mimo["n"] == {"false": 4, "true": 0}
    for name in ("accuracy", "tpr", "tnr"):
        assert mimo[name]["value"] is None and mimo[name]["n_eff"] is None
        assert (mimo[name]["ci_low"], mimo[name]["ci_high"]) == (None, None)
        assert (mimo[name]["bootstrap_ci_low"], mimo[name]["bootstrap_ci_high"]) == (None, None)
    assert "non estimable" in _cal_markdown()
    # Les mesures brutes restent publiées.
    raw = next(c for c in _cal_report()["configurations"] if c["id"] == "mimo")["classes"]
    assert raw["n"] == 4


def test_manifests_with_other_juries_keep_the_first_by_name_and_warn(jury_env):
    assert _stratified("--size", "6", "--name", "t") == 0
    assert _sample("--strata", "opus,mimo", "--size", "4", "--name", "u", campaign=CAL) == 0
    assert _calibrate_cal() == 0
    block = _cal_report()["stratified"]
    assert block["manifests"] == ["sample-sample-test-t.json", "sample-sample-test-u.json"]
    assert block["jury"] == ["opus", "mimo", "gemini-decision"]
    assert "jury du premier (sample-sample-test-t.json) retenu" in _log("calibrate", CAL)


def test_stratified_jury_judge_absent_says_so_without_failing(jury_env):
    assert _stratified("--size", "6", "--name", "t") == 0
    shutil.rmtree(paths.judgment_dir(CAL, "gemini-decision"))
    assert _calibrate_cal() == 0
    assert _cal_report()["stratified"]["status"] == "jury_unavailable"
    assert "indisponible" in _cal_markdown()
