"""Scores d'une campagne d'agents (11.8) : lignes synthétiques, valeurs calculées à la main.

Aucun Ollama, GPU ni modèle : ``runs.jsonl`` et manifeste écrits sous ``$QUALITY_BENCH_DATA``
(redirigé sur ``tmp_path`` par ``conftest``).
"""

from __future__ import annotations

import json
import math
from typing import Any

import pytest

from slm_quality_bench import __main__ as cli
from slm_quality_bench.agents import schema, scoring
from slm_quality_bench.common.canonical import pretty_bytes
from slm_quality_bench.common.jsonl import read_jsonl
from tests.factories import HASH_A, HASH_B

CAMPAIGN = "agents-score-test"
QWEN = "qwen3:4b"
GEMMA = "gemma3:4b"
SECRETS = ("SECRET-TAIL", "SECRET-DETAIL", "SECRET-BENCH", "exemple.invalid", "secret/chemin")

FAMILY = {"fichiers": ("fichiers", 1), "tableurs": ("tableurs", 2)}


def run(harness: str, model: str, task: str, pass_no: int, verdict: str, **changes: Any) -> dict:
    """Une ligne ``qb.agent_run/1`` valide ; ``verdict`` peut être un motif d'``invalide``."""
    family, level = FAMILY[task.rsplit("-", 1)[0]]
    record: dict[str, Any] = {
        "schema": "qb.agent_run/1",
        "key": f"{harness}|{model}|{task}|{pass_no}",
        "manifest": HASH_A,
        "campaign": CAMPAIGN,
        "harness": harness,
        "harness_version": "1.0",
        "model": model,
        "model_digest": "d" * 12,
        "task_id": task,
        "task_hash": HASH_B,
        "family": family,
        "level": level,
        "pass_no": pass_no,
        "started_at": "2026-12-22T08:00:00Z",
        "ended_at": "2026-12-22T08:01:00Z",
        "wall_s": 10.0,
        "exit_code": 0,
        "verdict": verdict,
        "near_miss": None,
        "invalid_reason": None,
        "detail": "SECRET-DETAIL",
        "bench_error": None,
        "requests": 4,
        "tokens_in": 1000,
        "tokens_out": 100,
        "max_request_tokens": 5000,
        "egress": [],
        "outside_writes": [],
        "output_tail": "SECRET-TAIL",
    }
    if verdict == "presque":
        record["near_miss"] = "guillemets"
    if verdict in ("egress", "outside_write", "bench_error"):
        record.update(verdict="invalide", invalid_reason=verdict)
    if verdict == "egress":
        record["egress"] = ["exemple.invalid:443"]
    if verdict == "outside_write":
        record["outside_writes"] = ["secret/chemin"]
    if verdict == "bench_error":
        record["bench_error"] = "Ollama en erreur : 2 requête(s) en 5xx SECRET-BENCH"
    record.update(changes)
    return record


def synthetic_runs() -> list[dict]:
    pi_qwen = [
        run("pi", QWEN, "fichiers-01", 1, "reussi", wall_s=30.0),
        run("pi", QWEN, "fichiers-01", 2, "reussi", max_request_tokens=12000, wall_s=20.0),
        run("pi", QWEN, "fichiers-02", 1, "presque", max_request_tokens=5000),
        run(
            "pi",
            QWEN,
            "fichiers-02",
            2,
            "echec",
            max_request_tokens=None,
            tokens_in=None,
            tokens_out=None,
        ),
        run("pi", QWEN, "tableurs-01", 1, "egress", max_request_tokens=6000),
        run("pi", QWEN, "tableurs-01", 2, "bench_error"),
    ]
    temoin_qwen = [
        run("temoin", QWEN, "fichiers-01", 1, "reussi"),
        run("temoin", QWEN, "fichiers-01", 2, "echec"),
        run("temoin", QWEN, "fichiers-02", 1, "reussi"),
        run("temoin", QWEN, "fichiers-02", 2, "hors_delai"),
        run("temoin", QWEN, "tableurs-01", 1, "outside_write"),
        run("temoin", QWEN, "tableurs-01", 2, "reussi"),
    ]
    units = [("fichiers-01", 1), ("fichiers-01", 2), ("fichiers-02", 1), ("fichiers-02", 2)]
    gemma = []
    for harness, outcomes in (
        ("pi", ["reussi"] * 4),
        ("temoin", ["echec"] * 4),
        ("goose", ["reussi", "reussi", "reussi", "echec"]),
    ):
        for (task, pass_no), verdict in zip(units, outcomes, strict=True):
            gemma.append(run(harness, GEMMA, task, pass_no, verdict))
    return pi_qwen + temoin_qwen + gemma


def write_campaign(runs: list[dict], *, kind: str = "bureau", expected: dict | None = None) -> None:
    harnesses = {r["harness"]: "1.0" for r in runs}
    models = [{"id": m, "digest": "d" * 12} for m in sorted({r["model"] for r in runs})]
    manifest = schema.build_manifest(
        campaign=CAMPAIGN,
        kind=kind,
        harnesses=harnesses,
        ollama_version="0.40.2",
        models=models,
        tasks_hash=HASH_A,
        machine="tour",
        informative={"runs_expected": expected} if expected is not None else {},
        code_hash=HASH_B,
    )
    folder = schema.agent_campaign_dir(CAMPAIGN)
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_bytes(pretty_bytes(manifest))
    with open(folder / "runs.jsonl", "w", encoding="utf-8") as handle:
        for record in runs:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def score(**kw: Any) -> tuple[dict, list[dict], str]:
    scoring.score_campaign(CAMPAIGN, **kw)
    folder = schema.agent_campaign_dir(CAMPAIGN)
    summary = json.loads((folder / scoring.SUMMARY_FILE).read_text(encoding="utf-8"))
    lines = list(read_jsonl(folder / scoring.SCORES_FILE))
    report = (folder / scoring.REPORT_FILE).read_text(encoding="utf-8")
    return summary, lines, report


def line(lines: list[dict], harness: str, model: str, scope="all", value="*") -> dict:
    (found,) = [
        x
        for x in lines
        if (x["harness"], x["model"], x["scope"], x["value"]) == (harness, model, scope, value)
    ]
    return found


@pytest.fixture
def campaign():
    write_campaign(synthetic_runs(), expected={QWEN: 12, GEMMA: 12})


# --- Score principal ------------------------------------------------------------------------


def test_rates_intervals_and_counts_of_a_couple(campaign):
    _, lines, _ = score()
    pi = line(lines, "pi", QWEN)
    # 6 passages dont 1 erreur du banc : dénominateur 5, 2 réussis, 1 presque, 1 échec, 1 egress.
    assert (pi["runs"], pi["n"], pi["reussi"], pi["presque"], pi["echec"]) == (6, 5, 2, 1, 1)
    assert (pi["egress"], pi["outside_write"], pi["hors_delai"], pi["bench_error"]) == (1, 0, 0, 1)
    assert pi["rate"] == pytest.approx(0.4)
    # Wilson 95 % de 2 sur 5, calculé à la main
    assert (pi["ci_low"], pi["ci_high"]) == pytest.approx((0.117621, 0.769276), abs=1e-5)
    assert pi["near"]["rate"] == pytest.approx(0.6)  # réussi + presque = 3 sur 5
    assert pi["near_reasons"] == {"guillemets": 1}
    assert (pi["bench_error_ollama"],) == (1,)

    temoin = line(lines, "temoin", QWEN)
    # 6 passages : 3 réussis, 1 échec, 1 hors délai, 1 écriture hors zone ; pas d'erreur du banc.
    assert (temoin["n"], temoin["reussi"], temoin["echec"]) == (6, 3, 1)
    assert (temoin["hors_delai"], temoin["outside_write"], temoin["egress"]) == (1, 1, 0)
    assert temoin["rate"] == pytest.approx(0.5)
    assert temoin["near"]["rate"] == pytest.approx(0.5)

    assert line(lines, "pi", GEMMA)["rate"] == pytest.approx(1.0)
    assert line(lines, "goose", GEMMA)["rate"] == pytest.approx(0.75)


def test_measures_per_couple(campaign):
    _, lines, _ = score()
    pi = line(lines, "pi", QWEN)
    # cinq passages notés : durées 30, 20, 10, 10, 10 ; un seul jeu de tokens absent
    assert pi["wall_s_median"] == pytest.approx(10.0)
    assert (pi["requests_total"], pi["requests_median"]) == (20, 4)
    assert (pi["tokens_in_total"], pi["tokens_out_total"]) == (4000, 400)
    assert pi["max_request_tokens"] == 12000


def test_breakdown_by_family_and_level(campaign):
    _, lines, _ = score()
    fichiers = line(lines, "pi", QWEN, "family", "fichiers")
    assert (fichiers["n"], fichiers["reussi"]) == (4, 2)
    tableurs = line(lines, "pi", QWEN, "family", "tableurs")
    assert (tableurs["n"], tableurs["reussi"], tableurs["bench_error"]) == (1, 0, 1)
    assert line(lines, "pi", QWEN, "level", "1")["n"] == 4
    assert line(lines, "pi", QWEN, "level", "2")["egress"] == 1


def test_code_levels_and_campaign_kind():
    runs = []
    for task, verdict in (
        ("code-n1-01", "reussi"),
        ("code-n2-01", "echec"),
        ("code-n3-01", "reussi"),
    ):
        level = task.split("-")[1].upper()
        record = run("pi", QWEN, "fichiers-01", 1, verdict)
        record.update(task_id=task, family="code", level=level, key=f"pi|{QWEN}|{task}|1")
        runs.append(record)
    write_campaign(runs, kind="code")
    summary, lines, _ = score()
    assert summary["kind"] == "code"
    assert {x["kind"] for x in lines} == {"code"}
    by_level = {x["value"]: x for x in lines if x["scope"] == "level"}
    assert sorted(by_level) == ["N1", "N2", "N3"]
    assert [by_level[v]["reussi"] for v in ("N1", "N2", "N3")] == [1, 0, 1]
    assert line(lines, "pi", QWEN, "family", "code")["n"] == 3


def test_model_health_reports_the_ollama_share(campaign):
    summary, _, _ = score()
    health = {h["model"]: h for h in summary["model_health"]}
    assert (health[QWEN]["runs"], health[QWEN]["bench_error"]) == (12, 1)
    assert health[QWEN]["bench_error_ollama"] == 1
    assert health[QWEN]["ollama_error_share"] == pytest.approx(1 / 12, abs=1e-6)
    assert health[GEMMA]["bench_error"] == 0


# --- Palier 8 192 ---------------------------------------------------------------------------


def test_small_tier_is_deduced_from_the_longest_request():
    runs = [
        run("pi", QWEN, "fichiers-01", 1, "reussi", max_request_tokens=5000),
        run("pi", QWEN, "fichiers-01", 2, "reussi", max_request_tokens=12000),
        run("pi", QWEN, "fichiers-02", 1, "reussi", max_request_tokens=None),
        run("pi", QWEN, "fichiers-02", 2, "reussi", max_request_tokens=8191),
        run("pi", QWEN, "fichiers-03", 1, "reussi", max_request_tokens=8192),
        run("pi", QWEN, "fichiers-03", 2, "reussi", max_request_tokens=0),
    ]
    write_campaign(runs)
    _, lines, _ = score()
    pi = line(lines, "pi", QWEN)
    small, full = pi["tier_8192"], pi["tier_16384"]
    # 5 000 et 8 191 : réussis ; 12 000 et 8 192 (plus de place pour la réponse) : échecs ;
    # null et 0 (mesure absente, cache de préfixe) : exclus et comptés à part
    assert (small["n"], small["reussi"], small["too_long"], small["excluded_unmeasured"]) == (
        4,
        2,
        2,
        2,
    )
    assert small["rate"] == pytest.approx(0.5)
    # Wilson 95 % de 2 sur 4, calculé à la main : 0,5 ± 0,349961
    assert (small["ci_low"], small["ci_high"]) == pytest.approx((0.150039, 0.849961), abs=1e-5)
    # palier 16 384 : verdicts tels quels, tous les passages notés
    assert (full["n"], full["reussi"], full["rate"]) == (6, 6, 1.0)
    # 0 n'est pas une mesure : la plus longue requête relevée reste 12 000
    assert pi["max_request_tokens"] == 12000


def test_zero_tokens_is_excluded_even_when_failing():
    runs = [
        run("pi", QWEN, "fichiers-01", 1, "echec", max_request_tokens=0),
        run("pi", QWEN, "fichiers-01", 2, "reussi", max_request_tokens=0),
    ]
    write_campaign(runs)
    _, lines, _ = score()
    pi = line(lines, "pi", QWEN)
    small = pi["tier_8192"]
    assert (small["n"], small["excluded_unmeasured"], small["too_long"]) == (0, 2, 0)
    assert (small["rate"], small["ci_low"], small["ci_high"]) == (None, None, None)
    assert pi["max_request_tokens"] is None


def test_small_tier_ignores_bench_errors_and_counts_failures():
    runs = [
        run("pi", QWEN, "fichiers-01", 1, "echec", max_request_tokens=100),
        run("pi", QWEN, "fichiers-01", 2, "bench_error", max_request_tokens=20000),
        run("pi", QWEN, "fichiers-02", 1, "presque", max_request_tokens=9000),
    ]
    write_campaign(runs)
    _, lines, _ = score()
    small = line(lines, "pi", QWEN)["tier_8192"]
    assert (small["n"], small["reussi"], small["presque"], small["too_long"]) == (2, 0, 0, 1)


def test_validation_flag_and_warning_in_the_report(campaign):
    summary, _, report = score()
    assert summary["max_request_tokens_validated"] is False
    assert "Mesure non validée" in report and "cache de préfixe" in report
    summary, _, report = score(cache_validated=True)
    assert summary["max_request_tokens_validated"] is True
    assert "Mesure non validée" not in report
    assert "validée sur un vrai Ollama" in report


# --- Taille du prompt estimée (correctif 11.9) ---------------------------------------------


def write_requests(run_key: str, pairs: list[tuple[int | None, int | None]]) -> None:
    """Lignes ``qb.agent_request/1`` d'un passage : (tokens_in, prompt_chars) par requête."""
    path = schema.agent_requests_path(CAMPAIGN)
    with open(path, "a", encoding="utf-8") as handle:
        for rank, (tokens, chars) in enumerate(pairs, start=1):
            record = {
                "schema": "qb.agent_request/1",
                "key": f"{run_key}|{rank}",
                "run_key": run_key,
                "rank": rank,
                "at": "2026-12-22T08:00:00Z",
                "tokens_in": tokens,
                "tokens_out": 10,
                "duration_s": 1.0,
                "http_status": 200,
                "model_asked": None,
                "model_served": QWEN,
                "prompt_chars": chars,
            }
            handle.write(json.dumps(record) + "\n")


def calibrated_qwen(count: int, **first: Any) -> list[dict]:
    """``count`` passages de qwen, chacun : une requête réévaluée en entier (1000 tokens pour
    4000 caractères, r = 0,25 ; 1200 pour le premier, 0,30), une servie par le cache (100 pour
    8000) et une trop petite pour le calibrage (1000 caractères). ``first`` : champs du 1er."""
    runs = [
        run("pi", QWEN, f"fichiers-{k:02d}", 1, "reussi", prompt_chars=13000, max_prompt_chars=8000)
        for k in range(1, count + 1)
    ]
    runs[0].update(first)
    write_campaign(runs)
    for k, r in enumerate(runs):
        write_requests(r["key"], [(1200 if k == 0 else 1000, 4000), (100, 8000), (50, 1000)])
    return runs


def test_cache_drop_is_caught_by_the_estimated_context():
    calibrated_qwen(20, max_request_tokens=4000, max_prompt_chars=36000)
    old = run("pi", GEMMA, "fichiers-01", 1, "reussi", max_request_tokens=5000)
    with open(schema.agent_runs_path(CAMPAIGN), "a", encoding="utf-8") as handle:
        handle.write(json.dumps(old) + "\n")
    summary, lines, report = score()
    # 40 requêtes d'au moins 2000 car. ; bande >= 0,7 x 0,30 = 0,21 : 19 x 0,25 et 0,30
    assert summary["prompt_ratio"] == {QWEN: {"r": 0.25, "n": 40, "n_band": 20}}
    assert summary["prompt_ratio_method"] == {"min_chars": 2000, "band": 0.7, "min_band": 20}
    pi = line(lines, "pi", QWEN)
    small = pi["tier_8192"]
    # 1er passage : 36000 x 0,25 = 9000 >= 8192, trop long malgré 4000 mesurés ; autres : 2000
    assert (small["n"], small["reussi"], small["too_long"]) == (20, 19, 1)
    assert pi["max_context_estimated"] == 9000
    assert pi["tokens_in_estimated_total"] == 65000  # 20 x 13000 x 0,25
    assert pi["max_request_tokens"] == 5000  # mesure d'Ollama gardée telle quelle
    # modèle sans r (ancienne ligne) : comportement d'avant, 5000 < 8192
    g = line(lines, "pi", GEMMA)
    assert g["tier_8192"]["reussi"] == 1 and g["tokens_in_estimated_total"] is None
    assert summary["tier_unestimated_runs"] == 1
    assert "Mesure non validée" in report  # un passage n'est pas estimé : mise en garde gardée
    assert "| qwen3:4b | 0,250 | 40 | 20 |" in report
    assert "Tokens lus (estimés)" in report


def test_too_few_requests_in_the_band_give_no_ratio():
    calibrated_qwen(19, max_request_tokens=4000, max_prompt_chars=36000)
    summary, lines, report = score()
    assert summary["prompt_ratio"] == {QWEN: {"r": None, "n": 38, "n_band": 19}}
    pi = line(lines, "pi", QWEN)
    # pas d'estimation : palier jugé sur la mesure d'Ollama (4000 et 5000, tous sous 8192)
    assert (pi["tier_8192"]["reussi"], pi["tier_8192"]["too_long"]) == (19, 0)
    assert pi["max_context_estimated"] is None and pi["tokens_in_estimated_total"] is None
    assert summary["tier_unestimated_runs"] == 19
    assert "Mesure non validée" in report and "| qwen3:4b | — | 38 | 19 |" in report


def test_ratio_survives_a_prefix_cache_serving_most_requests():
    """Simulation réaliste : par passage, une requête réévaluée en entier (r vrai 0,25 à ±10 %
    près, plus un gabarit de chat de 40 tokens) et neuf servies par le cache (seuls les ~3000
    caractères ajoutés sont réévalués). Un p90 sur toutes les requêtes donnerait ~0,03."""
    import random

    rng = random.Random(11)
    runs = [
        run(
            "pi",
            QWEN,
            f"fichiers-{k:02d}",
            1,
            "reussi",
            max_request_tokens=1900,
            max_prompt_chars=33000,
        )
        for k in range(1, 31)
    ]
    write_campaign(runs)
    for r in runs:
        pairs = []
        for j in range(10):
            chars = 6000 + 3000 * j
            if j == 0:
                tokens = round(chars * 0.25 * rng.uniform(0.9, 1.1)) + 40
            else:
                tokens = round(3000 * 0.25 * rng.uniform(0.9, 1.1)) + 40
            pairs.append((tokens, chars))
        write_requests(r["key"], pairs)
    summary, lines, _ = score()
    calib = summary["prompt_ratio"][QWEN]
    assert (calib["n"], calib["n_band"]) == (300, 30)
    assert 0.2125 <= calib["r"] <= 0.2875  # vrai r à ±15 %
    # 33000 caractères : au moins 7012 tokens estimés à r >= 0,2125, donc au-delà de 8192 dès
    # r >= 0,2483 ; la mesure d'Ollama (1900, cache) ne suffit plus à juger le palier
    pi = line(lines, "pi", QWEN)
    assert pi["max_context_estimated"] == math.ceil(33000 * calib["r"])
    assert pi["max_request_tokens"] == 1900


def test_fully_estimated_campaign_keeps_a_light_warning():
    calibrated_qwen(20)
    summary, _, report = score()
    assert summary["tier_unestimated_runs"] == 0
    assert "Mesure non validée" not in report
    assert "Palier estimé" in report and "| qwen3:4b | 0,250 | 40 | 20 |" in report


def test_corrupt_requests_file_falls_back_to_the_measure(campaign, caplog):
    with open(schema.agent_requests_path(CAMPAIGN), "w", encoding="utf-8") as handle:
        handle.write("{pas du json\n")
    with caplog.at_level("WARNING"):
        summary, lines, report = score()
    assert summary["prompt_ratio"] == {}
    assert line(lines, "pi", QWEN)["tier_8192"]["too_long"] == 1  # 12 000 mesurés
    assert "Mesure non validée" in report
    assert "Calibrage de r impossible" in caplog.text


def test_old_lines_without_prompt_chars_keep_the_current_behaviour(campaign):
    summary, lines, report = score()
    assert summary["prompt_ratio"] == {}
    assert line(lines, "pi", QWEN)["tokens_in_estimated_total"] is None
    assert line(lines, "pi", QWEN)["tier_8192"]["too_long"] == 1  # 12 000 mesurés
    assert "Mesure non validée" in report
    assert "Tokens lus (estimés)" not in report  # pas de colonne vide


# --- Comparaisons appariées -----------------------------------------------------------------


def comparison(summary: dict, model: str, a: str, b: str) -> dict:
    (found,) = [
        c
        for c in summary["comparisons"]
        if (c["model"], c["harness_a"], c["harness_b"]) == (model, a, b)
    ]
    return found


def test_paired_comparison_uses_complete_pairs_only(campaign):
    summary, _, _ = score()
    pair = comparison(summary, QWEN, "pi", "temoin")
    # tableurs-01 passage 2 : erreur du banc de pi, donc 5 paires complètes sur 6 passages
    assert (pair["pairs"], pair["incomplete"]) == (5, 1)
    # pi seul : fichiers-01 p2 ; temoin seul : fichiers-02 p1 ; discordants 1 contre 1
    assert (pair["only_a"], pair["only_b"], pair["both_reussi"]) == (1, 1, 1)
    assert (pair["rate_a"], pair["rate_b"]) == (pytest.approx(0.4), pytest.approx(0.4))
    assert pair["p"] == pytest.approx(1.0) and pair["p_holm"] == pytest.approx(1.0)
    assert pair["significant"] is False


def test_holm_corrects_the_three_pairs_of_a_model(campaign):
    summary, _, _ = score()
    gemma = [c for c in summary["comparisons"] if c["model"] == GEMMA]
    assert len(gemma) == 3 and all(c["pairs"] == 4 for c in gemma)
    # pi contre temoin : 4 contre 0, p = 2 × 0,5⁴ = 0,125 ; goose contre pi : 0 contre 1, p = 1 ;
    # goose contre temoin : 3 contre 0, p = 2 × 0,5³ = 0,25. Holm : 0,125×3 ; max(0,25×2, ·) ; 1.
    assert comparison(summary, GEMMA, "pi", "temoin")["p"] == pytest.approx(0.125)
    assert comparison(summary, GEMMA, "goose", "pi")["p"] == pytest.approx(1.0)
    assert comparison(summary, GEMMA, "goose", "temoin")["p"] == pytest.approx(0.25)
    assert comparison(summary, GEMMA, "pi", "temoin")["p_holm"] == pytest.approx(0.375)
    assert comparison(summary, GEMMA, "goose", "temoin")["p_holm"] == pytest.approx(0.5)
    assert comparison(summary, GEMMA, "goose", "pi")["p_holm"] == pytest.approx(1.0)
    assert not any(c["significant"] for c in gemma)


def test_a_significant_pair_is_flagged():
    units = [(f"fichiers-{i:02d}", 1) for i in range(1, 11)]
    runs = [run("pi", QWEN, task, p, "reussi") for task, p in units]
    runs += [run("temoin", QWEN, task, p, "echec") for task, p in units]
    write_campaign(runs)
    summary, _, report = score()
    (pair,) = summary["comparisons"]
    assert (pair["pairs"], pair["only_a"], pair["only_b"]) == (10, 10, 0)
    assert pair["p"] == pytest.approx(2 * 0.5**10, abs=1e-6)
    assert pair["significant"] is True
    assert "pi contre temoin" in report and "10" in report


# --- Campagne partielle ---------------------------------------------------------------------


def test_partial_campaign_is_flagged_with_done_over_expected():
    write_campaign(synthetic_runs(), expected={QWEN: 20, GEMMA: 12})
    summary, lines, report = score()
    assert summary["progress"]["done"] == 24
    assert (summary["progress"]["expected"], summary["progress"]["partial"]) == (32, True)
    assert summary["progress"]["by_model"][QWEN] == {"done": 12, "expected": 20}
    assert "Campagne partielle" in report and "24 passages faits sur 32 prévus" in report
    assert lines  # les scores sont produits quand même


def test_complete_campaign_is_not_flagged(campaign):
    summary, _, report = score()
    assert summary["progress"]["partial"] is False
    assert "Campagne partielle" not in report
    assert "Campagne complète : 24 passages sur 24 prévus" in report


def test_unknown_expectation_is_said():
    write_campaign(synthetic_runs())
    summary, _, report = score()
    assert summary["progress"]["partial"] is None
    assert "nombre prévu inconnu" in report


# --- Confidentialité, déterminisme, commande ------------------------------------------------


def test_no_model_content_in_any_output(campaign):
    score()
    folder = schema.agent_campaign_dir(CAMPAIGN)
    for name in (scoring.REPORT_FILE, scoring.SUMMARY_FILE, scoring.SCORES_FILE):
        text = (folder / name).read_text(encoding="utf-8")
        for secret in SECRETS:
            assert secret not in text, (name, secret)
        assert "output_tail" not in text and "detail" not in text


def test_outputs_are_deterministic_and_no_nan(campaign):
    score()
    folder = schema.agent_campaign_dir(CAMPAIGN)
    first = {n: (folder / n).read_bytes() for n in (scoring.SUMMARY_FILE, scoring.REPORT_FILE)}
    score()
    assert first == {n: (folder / n).read_bytes() for n in first}
    text = (folder / scoring.SUMMARY_FILE).read_text(encoding="utf-8")
    assert "NaN" not in text
    assert not any(
        isinstance(v, float) and math.isnan(v)
        for x in read_jsonl(folder / scoring.SCORES_FILE)
        for v in x.values()
    )


def test_report_sections(campaign):
    _, _, report = score()
    for title in (
        "## Score principal",
        "### Palier 8 192 (déduit)",
        "### Palier 16 384 (mesuré)",
        "## Par famille",
        "## Par niveau",
        "## Mesures",
        "## Comparaisons appariées entre harnais",
        "## Erreurs du banc",
    ):
        assert title in report
    assert "40,0 %" in report and "[11,8 ; 76,9]" in report


def test_only_synced_suffixes_are_written(campaign):
    score()
    names = {p.name for p in schema.agent_campaign_dir(CAMPAIGN).iterdir()}
    assert {scoring.SCORES_FILE, scoring.SUMMARY_FILE, scoring.REPORT_FILE} <= names
    assert all(n.endswith((".json", ".jsonl", ".md")) for n in names)


def test_duplicate_keys_count_once():
    runs = synthetic_runs()
    write_campaign(runs + [dict(runs[0])])
    _, lines, _ = score()
    assert line(lines, "pi", QWEN)["runs"] == 6


def test_command_exit_codes(campaign, capsys):
    assert cli.main(["agents-score", "--campaign", CAMPAIGN]) == 0
    assert (schema.agent_campaign_dir(CAMPAIGN) / scoring.SUMMARY_FILE).is_file()
    assert cli.main(["agents-score", "--campaign", CAMPAIGN, "--prefix-cache-validated"]) == 0
    summary = json.loads(
        (schema.agent_campaign_dir(CAMPAIGN) / scoring.SUMMARY_FILE).read_text(encoding="utf-8")
    )
    assert summary["max_request_tokens_validated"] is True
    assert cli.main(["agents-score", "--campaign", "inconnue"]) == 1
    assert cli.main(["agents-score", "--campaign", "../x"]) == 2
