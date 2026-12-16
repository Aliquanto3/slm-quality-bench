"""Aiguillage sélectif (``stats/selective.py``, story 5a) : seuil, cascade, témoin, oracle,
écarts appariés et verdicts. Valeurs attendues écrites en dur."""

from __future__ import annotations

import math

import pytest

from slm_quality_bench.stats import selective as ss


def synthetic(n=100):
    """D a raison pour les 60 premiers cas (confiance 0,81 à 0,99) et tort pour les 40 autres
    (confiance 0,50 à 0,79) ; S a raison à 70 % (i % 10 < 7)."""
    confidences, decider, slm = [], [], []
    for i in range(n):
        if i < 60:
            confidences.append(0.81 + 0.18 * i / 60)
            decider.append(1.0)
        else:
            confidences.append(0.5 + 0.29 * (i - 60) / 40)
            decider.append(0.0)
        slm.append(1.0 if i % 10 < 7 else 0.0)
    return confidences, decider, slm


def test_coverage_curve():
    curve = ss.coverage_curve([0.9, 0.6, 0.6, 0.3], [1.0, 1.0, 0.0, 0.0])
    assert [(t, c) for t, c, _ in curve] == [(0.3, 1.0), (0.6, 0.75), (0.9, 0.25)]
    assert [round(a, 6) for _, _, a in curve] == [0.5, 0.666667, 1.0]
    with pytest.raises(ValueError, match="longueurs"):
        ss.coverage_curve([0.5], [1.0, 0.0])


def test_threshold_is_the_largest_coverage_not_worse_than_the_slm():
    confidences, decider, slm = synthetic()
    threshold = ss.tune_threshold(confidences, decider, slm)
    # 60 cas justes (gain 18 sur S) puis 27 cas faux dont 18 où S a raison : somme nulle.
    assert threshold.status == ss.STATUS_FOUND
    assert threshold.value == pytest.approx(0.59425)
    assert threshold.value <= 0.8
    credits, coverage = ss.cascade_credits(confidences, decider, slm, threshold)
    assert coverage == 0.87
    assert sum(credits) == pytest.approx(70.0)  # autant que S seul


def test_decider_as_good_as_slm_everywhere_covers_everything():
    confidences = [0.5 + 0.005 * i for i in range(100)]
    credits = [1.0 if i % 2 else 0.0 for i in range(100)]
    threshold = ss.tune_threshold(confidences, credits, list(credits))
    assert threshold.found
    assert threshold.value == 0.5
    assert ss.accepted_mask(confidences, threshold) == [True] * 100


def test_fewer_than_thirty_cases_never_gives_a_threshold():
    confidences, decider, slm = synthetic(29)
    threshold = ss.tune_threshold(confidences, decider, slm)
    assert threshold == ss.Threshold(1.0, ss.STATUS_TOO_FEW)
    assert not threshold.found
    assert ss.accepted_mask(confidences, threshold) == [False] * 29
    credits, coverage = ss.cascade_credits(confidences, decider, slm, threshold)
    assert coverage == 0.0
    assert credits == slm  # tout est renvoyé


def test_exactly_thirty_cases_are_enough():
    confidences = [0.6] * 30
    threshold = ss.tune_threshold(confidences, [1.0] * 30, [0.0] * 30)
    assert threshold == ss.Threshold(0.6, ss.STATUS_FOUND)


def test_no_calibration_cases():
    assert ss.tune_threshold([], [], []) == ss.Threshold(1.0, ss.STATUS_NO_CALIB)


def test_decider_worse_than_slm_at_every_threshold_has_no_gain():
    confidences = [0.5 + 0.005 * i for i in range(60)]
    threshold = ss.tune_threshold(confidences, [0.0] * 60, [1.0] * 60)
    assert threshold == ss.Threshold(1.0, ss.STATUS_NO_GAIN)


def test_tune_rejects_misaligned_inputs():
    with pytest.raises(ValueError, match="longueurs"):
        ss.tune_threshold([0.5], [1.0, 0.0], [1.0])


def test_random_baseline_is_the_exact_expectation():
    assert ss.random_credits([1.0, 0.0], [0.0, 1.0], 0.75) == [0.75, 0.25]
    assert ss.random_credits([1.0], [0.5], 0.0) == [0.5]
    with pytest.raises(ValueError, match="longueurs"):
        ss.random_credits([1.0], [1.0, 0.0], 0.5)


def test_oracle_sends_only_the_cases_where_the_decider_is_wrong_and_the_slm_right():
    credits, coverage = ss.oracle_credits([1.0, 0.0, 0.0, 1.0], [0.0, 1.0, 0.0, 1.0])
    assert credits == [1.0, 1.0, 0.0, 1.0]
    assert coverage == 0.75
    assert math.isnan(ss.oracle_credits([], [])[1])


def test_cascade_beats_the_random_baseline_with_a_significant_gap():
    confidences, decider, slm = synthetic()
    threshold = ss.tune_threshold(confidences, decider, slm)
    # Test : le même motif trois fois, deux cas par groupe.
    conf, d, s = confidences * 3, decider * 3, slm * 3
    groups = [i // 2 for i in range(300)]
    cascade, coverage = ss.cascade_credits(conf, d, s, threshold)
    chance = ss.random_credits(d, s, coverage)
    assert sum(cascade) / 300 == pytest.approx(0.7)
    assert sum(chance) / 300 == pytest.approx(0.613)
    gap = ss.paired_gap(cascade, chance, groups, seed=1)
    assert gap.n == 300
    assert gap.diff == pytest.approx(0.087)
    assert gap.low > 0.04 and gap.high < 0.14
    assert gap.p < 1e-3
    same = ss.paired_gap(cascade, chance, groups, seed=1)
    assert same == gap  # même graine, même résultat
    versus_slm = ss.paired_gap(cascade, s, groups, seed=1)
    assert versus_slm.diff == pytest.approx(0.0)
    assert versus_slm.p == 1.0


def test_paired_gap_without_units_is_undefined():
    gap = ss.paired_gap([], [], [], seed=1)
    assert gap.n == 0
    assert math.isnan(gap.diff) and math.isnan(gap.low) and math.isnan(gap.p)


def gap(low=0.0):
    return ss.PairedGap(100, 0.0, low, 0.1, 1.0)


FOUND = ss.Threshold(0.5, ss.STATUS_FOUND)


@pytest.mark.parametrize(
    ("threshold", "accepted", "coverage", "low", "beats", "worse", "expected"),
    [
        (ss.Threshold(1.0, ss.STATUS_TOO_FEW), 0, 0.0, 0.0, False, False, ss.VERDICT_INCONCLUSIVE),
        (ss.Threshold(1.0, ss.STATUS_NO_CALIB), 0, 0.0, 0.0, False, False, ss.VERDICT_INCONCLUSIVE),
        (ss.Threshold(1.0, ss.STATUS_NO_GAIN), 0, 0.0, 0.0, False, False, ss.VERDICT_SLM),
        (FOUND, 29, 0.97, 0.0, True, False, ss.VERDICT_INCONCLUSIVE),
        (FOUND, 100, 0.95, -0.019, False, False, ss.VERDICT_ALONE),
        (FOUND, 100, 0.95, -0.02, True, False, ss.VERDICT_ROUTING),
        (FOUND, 100, 0.94, 0.0, False, False, ss.VERDICT_SLM),
        (FOUND, 100, 0.60, -0.1, True, False, ss.VERDICT_ROUTING),
        (FOUND, 100, 0.60, -0.1, True, True, ss.VERDICT_SLM),
    ],
)
def test_verdicts(threshold, accepted, coverage, low, beats, worse, expected):
    result = ss.verdict(
        threshold,
        accepted=accepted,
        coverage=coverage,
        decider_minus_slm=gap(low),
        beats_random=beats,
        worse_than_slm=worse,
    )
    assert result == expected


# --- Courbe publiée (champ facultatif ``test.curve``) ----------------------------------------


def test_cascade_curve_gives_the_test_points_at_each_candidate_threshold():
    # Seuil 0,9 : seul le 1er cas va à D (juste) ; 0,7 : les deux premiers ; 0,5 : trois, dont
    # le 3e où D se trompe et S avait raison.
    curve = ss.cascade_curve([0.9, 0.7, 0.5], [0.95, 0.8, 0.6, 0.4], [1, 1, 0, 0], [0, 1, 1, 1])
    assert curve == [(0.25, 1.0), (0.5, 1.0), (0.75, 0.75)]


def test_cascade_curve_samples_at_most_the_given_number_of_thresholds():
    assert ss.cascade_curve([1, 2, 3, 4, 5], [1, 2, 3, 4, 5], [1] * 5, [0] * 5, points=3) == [
        (0.2, 0.2),
        (0.6, 0.6),
        (1.0, 1.0),
    ]
    assert len(ss.cascade_curve([i / 100 for i in range(100)], [0.5], [1], [0])) == 50
    assert ss.CURVE_POINTS == 50


def test_cascade_curve_without_candidates_or_units_is_empty_and_checks_lengths():
    assert ss.cascade_curve([], [0.5], [1], [0]) == []
    assert ss.cascade_curve([0.5], [], [], []) == []
    with pytest.raises(ValueError, match="longueurs différentes"):
        ss.cascade_curve([0.5], [0.5], [1], [])
    with pytest.raises(ValueError, match="au moins 2"):
        ss.cascade_curve([0.5], [0.5], [1], [0], points=1)
