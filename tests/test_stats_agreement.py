"""Fonctions pures de ``stats/agreement.py`` (story 11.4) : valeurs écrites en dur."""

from __future__ import annotations

import ast
import math
from pathlib import Path

import pytest

from slm_quality_bench.stats import agreement
from slm_quality_bench.stats.agreement import (
    bootstrap_ci,
    bootstrap_strata,
    bootstrap_variance,
    confusion,
    effective_wilson,
    krippendorff_alpha_nominal,
    newcombe_diff,
    scott_pi,
    stratified_rates,
    wilson,
)

# Exemple canonique de Krippendorff (2011) : 4 observateurs, 12 unités, « . » = manquant.
KRIPPENDORFF = {
    "A": "1 2 3 3 2 1 4 1 2 . . .",
    "B": "1 2 3 3 2 2 4 1 2 5 . 3",
    "C": ". 3 3 3 2 3 4 2 2 5 1 .",
    "D": "1 2 3 3 2 4 4 1 2 5 1 .",
}


def _krippendorff_units():
    rows = [line.split() for line in KRIPPENDORFF.values()]
    return [[row[i] for row in rows if row[i] != "."] for i in range(12)]


def _pairs(tp, fn, fp, tn):
    return [(True, True)] * tp + [(True, False)] * fn + [(False, True)] * fp + [(False, False)] * tn


def test_module_imports_nothing_from_the_package():
    tree = ast.parse(Path(agreement.__file__).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            assert node.level == 0 and not (node.module or "").startswith("slm_quality_bench")
        if isinstance(node, ast.Import):
            assert not any(a.name.startswith("slm_quality_bench") for a in node.names)


def test_wilson_matches_the_known_interval_and_edges():
    low, high = wilson(12, 12)
    assert (round(low, 4), high) == (0.7575, 1.0)
    low, high = wilson(0, 10)
    assert (low, round(high, 4)) == (0.0, 0.2775)
    assert wilson(0, 0) == (None, None)
    assert wilson(5, 3) == (None, None)


def test_confusion_8_2_3_7():
    result = confusion(_pairs(8, 2, 3, 7))
    assert (result["tp"], result["fn"], result["fp"], result["tn"], result["n"]) == (8, 2, 3, 7, 20)
    assert result["tpr"] == pytest.approx(0.8)
    assert result["tnr"] == pytest.approx(0.7)
    assert result["accuracy"] == pytest.approx(0.75)
    p = (16 + 2 + 3) / 40
    pe = p * p + (1 - p) ** 2
    assert result["scott_pi"] == pytest.approx((0.75 - pe) / (1 - pe))
    assert result["scott_pi"] == pytest.approx(0.4987, abs=1e-4)
    assert (round(result["tpr_ci_low"], 4), round(result["tpr_ci_high"], 4)) == (0.4902, 0.9433)
    assert (round(result["tnr_ci_low"], 4), round(result["tnr_ci_high"], 4)) == (0.3968, 0.8922)


def test_confusion_without_a_class_gives_none_not_nan():
    result = confusion(_pairs(0, 0, 3, 7))
    assert result["tpr"] is None and result["tpr_ci_low"] is None and result["tpr_ci_high"] is None
    assert result["tnr"] == pytest.approx(0.7)
    empty = confusion([])
    assert empty["n"] == 0
    assert all(empty[k] is None for k in ("tpr", "tnr", "accuracy", "scott_pi"))


def test_scott_pi_none_when_chance_agreement_is_one():
    assert scott_pi(10, 0, 0, 0) is None
    assert scott_pi(0, 0, 0, 10) is None
    assert scott_pi(0, 0, 0, 0) is None
    assert scott_pi(5, 0, 0, 5) == pytest.approx(1.0)
    assert scott_pi(0, 5, 5, 0) == pytest.approx(-1.0)


def test_newcombe_reference_56_70_against_48_80():
    diff, low, high = newcombe_diff(56, 70, 48, 80)
    assert diff == pytest.approx(0.2, abs=1e-4)
    assert low == pytest.approx(0.0524, abs=1e-4)
    assert high == pytest.approx(0.3339, abs=1e-4)


def test_newcombe_undefined_without_data():
    assert newcombe_diff(0, 0, 3, 5) == (None, None, None)
    assert newcombe_diff(3, 5, 0, 0) == (None, None, None)


def test_krippendorff_canonical_example():
    assert krippendorff_alpha_nominal(_krippendorff_units()) == pytest.approx(0.743, abs=1e-3)


def test_krippendorff_perfect_agreement_and_undefined_cases():
    assert krippendorff_alpha_nominal([[True, True], [False, False], [True, True]]) == 1.0
    assert krippendorff_alpha_nominal([[True, True], [True, True, True]]) is None  # une valeur
    assert krippendorff_alpha_nominal([[True], [False]]) is None  # aucune paire
    assert krippendorff_alpha_nominal([]) is None


def test_krippendorff_ignores_single_value_units_and_is_below_zero_for_systematic_disagreement():
    assert krippendorff_alpha_nominal([[True, False], [False, True], [True]]) == pytest.approx(-0.5)


def test_bootstrap_ci_is_deterministic_and_bounded():
    units = [1, 0, 1, 1, 0, 1, 1, 1, 0, 1]

    def mean(sample):
        return sum(sample) / len(sample)

    first = bootstrap_ci(units, mean, n_resamples=200, seed=3)
    assert first == bootstrap_ci(units, mean, n_resamples=200, seed=3)
    assert first != bootstrap_ci(units, mean, n_resamples=200, seed=4)
    assert 0.3 <= first[0] < 0.7 < first[1] <= 1.0
    assert bootstrap_ci([], mean) == (None, None)


def test_bootstrap_ci_drops_undefined_draws():
    def only_first(sample):
        return 1.0 if sample[0] == 1 else None

    low, high = bootstrap_ci([1, 2], only_first, n_resamples=50, seed=0)
    assert (low, high) == (1.0, 1.0)
    assert bootstrap_ci([2], only_first, n_resamples=5) == (None, None)


def test_bootstrap_percentile_interpolates_linearly():
    assert agreement._percentile([1.0, 2.0, 3.0, 4.0], 50) == 2.5
    assert agreement._percentile([1.0, 2.0, 3.0, 4.0], 2.5) == pytest.approx(1.075)
    assert agreement._percentile([1.0, 2.0, 3.0, 4.0], 97.5) == pytest.approx(3.925)
    assert agreement._percentile([5.0], 97.5) == 5.0


def test_bootstrap_strata_keeps_stratum_sizes():
    sizes = []

    def statistic(sample):
        sizes.append((len(sample["a"]), len(sample["b"])))
        return (float(len(sample["a"])), None)

    first, second = bootstrap_strata({"b": [1, 2, 3], "a": [4, 5]}, statistic, n_resamples=20)
    assert set(sizes) == {(2, 3)}
    assert first == (2.0, 2.0)
    assert second == (None, None)


def test_effective_wilson_bounds_and_degenerate_cases():
    # Variance nulle et p = 1 : n_eff = n ; Wilson(10, 10) = [0,7225 ; 1].
    n_eff, low, high = effective_wilson(1.0, 0.0, 10)
    assert n_eff == 10.0
    assert (low, high) == pytest.approx((0.722467, 1.0), abs=1e-6)
    # p = 0, variance absente : Wilson(0, 4), borne haute z² / (4 + z²).
    assert effective_wilson(0.0, None, 4) == pytest.approx((4.0, 0.0, 0.489891), abs=1e-6)
    # n_eff = 0,25 / 0,01 = 25 < 100 : Wilson(12,5 ; 25) = [0,3175 ; 0,6825].
    assert effective_wilson(0.5, 0.01, 100) == pytest.approx((25.0, 0.317522, 0.682478), abs=1e-6)
    # n_eff = 250 borné à n = 100 : Wilson(50, 100) = [0,4038 ; 0,5962].
    assert effective_wilson(0.5, 0.001, 100) == pytest.approx((100.0, 0.403832, 0.596168), abs=1e-6)
    assert effective_wilson(None, 0.01, 10) == (None, None, None)
    assert effective_wilson(0.5, 0.01, 0) == (None, None, None)


def test_wilson_accepts_a_non_integer_size():
    assert wilson(12.5, 25) == pytest.approx((0.317522, 0.682478), abs=1e-6)


def test_bootstrap_variance_uses_b_minus_one():
    assert bootstrap_variance([1.0, 2.0, 3.0, None]) == pytest.approx(1.0)
    assert bootstrap_variance([1.0, None]) is None


def test_bootstrap_strata_refuses_vectors_of_varying_length():
    lengths = iter([2, 3])

    def statistic(sample):
        return [0.5] * next(lengths)

    with pytest.raises(ValueError, match="3 composantes, 2 attendues"):
        bootstrap_strata({"a": [1, 2]}, statistic, n_resamples=2)


def test_stratified_rates_weights_each_stratum():
    pairs = {
        "false": [(False, False)] * 3 + [(True, False)],  # acc 0,75 ; P(H=V, J=V) 0
        "true": [(True, True)] * 3 + [(False, True)],  # acc 0,75 ; P(H=V, J=V) 0,75
    }
    acc, tpr, tnr = stratified_rates(pairs, {"false": 0.1, "true": 0.9})
    assert acc == pytest.approx(0.75)
    assert tpr == pytest.approx((0.9 * 0.75) / (0.1 * 0.25 + 0.9 * 0.75))
    assert tnr == pytest.approx((0.1 * 0.75) / (0.1 * 0.75 + 0.9 * 0.25))


def test_stratified_rates_empty_weighted_stratum_is_not_estimable():
    pairs = {"true": [(True, True)]}
    assert stratified_rates(pairs, {"false": 0.5, "true": 0.5}) == (None, None, None)
    # Une strate de poids nul n'est pas exigée.
    assert stratified_rates(pairs, {"false": 0.0, "true": 1.0}) == (1.0, 1.0, None)


def test_no_nan_anywhere():
    values = [wilson(0, 1), newcombe_diff(0, 1, 1, 1), stratified_rates({}, {"a": 1.0})]
    for value in values:
        assert not any(isinstance(v, float) and math.isnan(v) for v in value)
