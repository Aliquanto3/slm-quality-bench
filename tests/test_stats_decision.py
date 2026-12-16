"""Mesures de décision par question (``stats/decision.py``, story 5a) : valeurs écrites en dur."""

from __future__ import annotations

import math

import pytest

from slm_quality_bench.stats import decision as sd

LETTERS = "ABCDEFGHIJ"


def uniform(k):
    keys = list(LETTERS[:k])
    return dict.fromkeys(keys, 1.0 / k), keys


@pytest.mark.parametrize("k", [2, 5, 10])
def test_uniform_model_is_chance_level(k):
    probs, keys = uniform(k)
    value = sd.credit(probs, keys, "B")
    assert value == pytest.approx(1.0 / k, abs=1e-12)
    assert sd.chance_corrected(value, k) == pytest.approx(0.0, abs=1e-12)


@pytest.mark.parametrize("k", [2, 5, 10])
def test_perfect_model_scores_one(k):
    keys = list(LETTERS[:k])
    probs = {key: (1.0 if key == "B" else 0.0) for key in keys}
    value = sd.credit(probs, keys, "B")
    assert value == 1.0
    assert sd.chance_corrected(value, k) == 1.0


def test_ties_share_the_credit():
    probs = {"A": 0.5, "B": 0.5, "C": 0.0}
    assert sd.credit(probs, ["A", "B", "C"], "A") == 0.5
    assert sd.credit(probs, ["A", "B", "C"], "C") == 0.0
    assert sd.top_options(probs, ["A", "B", "C"]) == ["A", "B"]


def test_missing_key_counts_as_zero_probability():
    assert sd.credit({"A": 0.6}, ["A", "B"], "A") == 1.0
    assert sd.confidence({"A": 0.6}, ["A", "B"]) == 0.6


def test_chance_rate_needs_two_options():
    assert sd.chance_rate(4) == 0.25
    with pytest.raises(ValueError, match="deux options"):
        sd.chance_rate(1)


def test_mean_chance_corrected_uses_each_question_chance_rate():
    # (1 - 1/2) / (1 - 1/2) = 1 ; (0,5 - 1/4) / (1 - 1/4) = 1/3 ; moyenne 2/3.
    assert sd.mean_chance_corrected([1.0, 0.5], [2, 4]) == pytest.approx(2.0 / 3.0)
    assert math.isnan(sd.mean_chance_corrected([], []))
    with pytest.raises(ValueError, match="longueurs"):
        sd.mean_chance_corrected([1.0], [2, 3])


def test_balanced_accuracy_averages_class_recalls():
    # vrai : rappel 1 ; faux : rappel 1/2.
    assert sd.balanced_accuracy([1, 1, 0, 1], [True, True, False, False]) == 0.75
    # une seule classe présente : son rappel.
    assert sd.balanced_accuracy([1, 0], [True, True]) == 0.5
    assert math.isnan(sd.balanced_accuracy([], []))


def test_rank_error_of_a_score_question():
    keys = ["1", "2", "3", "4"]
    assert sd.rank_abs_error({"1": 0.1, "2": 0.1, "3": 0.1, "4": 0.7}, keys, "3") == 1.0
    assert sd.rank_abs_error({"1": 0.0, "2": 0.0, "3": 1.0, "4": 0.0}, keys, "3") == 0.0
    # Ex æquo entre les rangs 0 et 3 pour une vérité au rang 2 : (2 + 1) / 2.
    assert sd.rank_abs_error({"1": 0.5, "2": 0.0, "3": 0.0, "4": 0.5}, keys, "3") == 1.5


def test_brier_is_multiclass():
    assert sd.brier({"A": 0.7, "B": 0.3}, ["A", "B"], "A") == pytest.approx(0.18)
    assert sd.brier({"A": 0.2, "B": 0.3, "C": 0.5}, ["A", "B", "C"], "C") == pytest.approx(0.38)
    assert sd.brier({"A": 1.0, "B": 0.0}, ["A", "B"], "A") == 0.0


def test_true_probability_and_mean():
    assert sd.true_probability({"A": 0.7, "B": 0.3}, "B") == 0.3
    assert sd.true_probability({"A": 0.7}, "B") == 0.0
    assert sd.mean([1.0, 2.0, 6.0]) == 3.0
    assert math.isnan(sd.mean([]))


def test_percentile_interpolates_linearly():
    assert sd.percentile([1.0, 2.0, 3.0, 4.0], 50) == 2.5
    assert sd.percentile([1.0, 2.0, 3.0, 4.0, 5.0], 95) == pytest.approx(4.8)
    assert sd.percentile([7.0], 95) == 7.0
    assert math.isnan(sd.percentile([], 50))
