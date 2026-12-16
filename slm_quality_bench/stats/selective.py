"""Aiguillage sélectif décision -> SLM (piste décision, story 5a) : fonctions pures.

Un modèle de décision D répond quand sa confiance (probabilité de l'option choisie) atteint un
seuil ; sinon la question est renvoyée au SLM de repli S. Le seuil se règle sur ``calib`` et se
mesure sur ``test`` (les appelants le garantissent) ; ici, des listes alignées par unité.

- **seuil** : parmi les confiances distinctes de D, la plus grande couverture telle que la
  justesse de la cascade soit au moins celle de S seul, avec au moins ``MIN_ACCEPTED`` cas
  acceptés. Sinon le seuil vaut 1 (``NO_THRESHOLD``) et rien n'est accepté : ``Threshold.found``
  est faux et ``status`` dit pourquoi (``no_calib``, ``too_few``, ``no_gain``) ;
- **témoin au hasard** : à la même couverture c, espérance exacte ``c·D + (1 − c)·S`` par unité ;
- **oracle** : renvoie les seuls cas où D se trompe et S a raison (``D < S``) ;
- **écart apparié** : IC bootstrap par groupe (``paired_bootstrap_ci``) et p-value du test apparié
  groupé (``paired_difference`` puis ``paired_test``) ; les p sont corrigées par ``holm`` (module
  ``multiple``) par l'appelant.
"""

from __future__ import annotations

import math
from bisect import bisect_left
from collections.abc import Hashable, Sequence
from dataclasses import dataclass

from .bootstrap import DEFAULT_RESAMPLES, paired_bootstrap_ci
from .decision import mean
from .mcnemar import paired_difference, paired_test

NO_THRESHOLD = 1.0
MIN_ACCEPTED = 30
COVERAGE_ENOUGH = 0.95  # « la décision suffit seule »
MARGIN = 0.02  # borne basse de D − S au-dessus de −2 points
CURVE_POINTS = 50  # points au plus de la courbe publiée (``cascade_curve``)
Z95 = 1.959963984540054
_GAIN_TOL = 1e-9  # bruit flottant sur la somme des écarts D − S

VERDICT_ALONE = "la décision suffit seule"
VERDICT_ROUTING = "aiguillage utile"
VERDICT_SLM = "le SLM seul"
VERDICT_INCONCLUSIVE = "non concluant"

STATUS_FOUND = "found"
STATUS_NO_CALIB = "no_calib"
STATUS_TOO_FEW = "too_few"
STATUS_NO_GAIN = "no_gain"


@dataclass(frozen=True)
class Threshold:
    value: float
    status: str

    @property
    def found(self) -> bool:
        return self.status == STATUS_FOUND


@dataclass(frozen=True)
class PairedGap:
    """Écart apparié ``a − b`` : moyenne, IC bootstrap par groupe, p du test apparié."""

    n: int
    diff: float
    low: float
    high: float
    p: float


def coverage_curve(
    confidences: Sequence[float], credits: Sequence[float]
) -> list[tuple[float, float, float]]:
    """(seuil, couverture, justesse des cas acceptés) pour chaque confiance distincte, par seuil
    croissant ; accepté = confiance ≥ seuil."""
    if len(confidences) != len(credits):
        raise ValueError("confidences et credits de longueurs différentes")
    n = len(confidences)
    curve = []
    for threshold in sorted(set(confidences)):
        accepted = [c for conf, c in zip(confidences, credits, strict=True) if conf >= threshold]
        curve.append((threshold, len(accepted) / n, mean(accepted)))
    return curve


def cascade_curve(
    candidates: Sequence[float],
    confidences: Sequence[float],
    decider: Sequence[float],
    slm: Sequence[float],
    *,
    points: int = CURVE_POINTS,
) -> list[tuple[float, float]]:
    """(couverture, justesse de la cascade) sur ces unités (``test``) pour les seuils candidats
    (confiances distinctes de ``calib``), par couverture croissante. Au-delà de ``points`` seuils,
    échantillonnage déterministe à pas régulier dans l'ordre des seuils (extrêmes gardés).
    O(n log n) : sommes cumulées de D − S par confiance croissante, puis une recherche par seuil."""
    if not len(confidences) == len(decider) == len(slm):
        raise ValueError("confidences, decider et slm de longueurs différentes")
    if points < 2:
        raise ValueError("points doit valoir au moins 2")
    levels = sorted(set(candidates))
    n = len(confidences)
    if not n or not levels:
        return []
    if len(levels) > points:
        last = len(levels) - 1
        levels = [levels[round(i * last / (points - 1))] for i in range(points)]
    order = sorted(range(n), key=lambda i: confidences[i])
    ascending = [confidences[i] for i in order]
    suffix = [0.0] * (n + 1)  # somme de D − S des unités de rang ≥ position
    for position in range(n - 1, -1, -1):
        index = order[position]
        suffix[position] = suffix[position + 1] + decider[index] - slm[index]
    base = math.fsum(slm)
    curve = []
    for level in reversed(levels):
        start = bisect_left(ascending, level)
        curve.append(((n - start) / n, (base + suffix[start]) / n))
    return curve


def accepted_mask(confidences: Sequence[float], threshold: Threshold) -> list[bool]:
    """Cas acceptés par D ; aucun si le seuil n'a pas été trouvé (tout est renvoyé)."""
    if not threshold.found:
        return [False] * len(confidences)
    return [conf >= threshold.value for conf in confidences]


def tune_threshold(
    confidences: Sequence[float],
    decider: Sequence[float],
    slm: Sequence[float],
    *,
    min_accepted: int = MIN_ACCEPTED,
) -> Threshold:
    """Seuil de plus grande couverture tel que la cascade égale au moins S seul sur ces unités
    (``calib``), avec au moins ``min_accepted`` cas acceptés ; sinon seuil 1."""
    if not len(confidences) == len(decider) == len(slm):
        raise ValueError("confidences, decider et slm de longueurs différentes")
    if not confidences:
        return Threshold(NO_THRESHOLD, STATUS_NO_CALIB)
    order = sorted(range(len(confidences)), key=lambda i: -confidences[i])
    accepted = 0
    gain = 0.0  # somme de D − S sur les cas acceptés
    best: float | None = None
    enough = False
    position = 0
    while position < len(order):
        level = confidences[order[position]]
        while position < len(order) and confidences[order[position]] == level:
            index = order[position]
            gain += decider[index] - slm[index]
            accepted += 1
            position += 1
        if accepted < min_accepted:
            continue
        enough = True
        if gain >= -_GAIN_TOL:
            best = level  # seuil plus bas : couverture plus grande
    if best is not None:
        return Threshold(best, STATUS_FOUND)
    return Threshold(NO_THRESHOLD, STATUS_NO_GAIN if enough else STATUS_TOO_FEW)


def cascade_credits(
    confidences: Sequence[float],
    decider: Sequence[float],
    slm: Sequence[float],
    threshold: Threshold,
) -> tuple[list[float], float]:
    """(justesse par unité de la cascade, couverture) : D si accepté, S sinon."""
    if not len(confidences) == len(decider) == len(slm):
        raise ValueError("confidences, decider et slm de longueurs différentes")
    mask = accepted_mask(confidences, threshold)
    credits = [d if take else s for take, d, s in zip(mask, decider, slm, strict=True)]
    return credits, (sum(mask) / len(mask) if mask else math.nan)


def random_credits(decider: Sequence[float], slm: Sequence[float], coverage: float) -> list[float]:
    """Témoin au hasard, espérance exacte par unité : ``c·D + (1 − c)·S``."""
    if len(decider) != len(slm):
        raise ValueError("decider et slm de longueurs différentes")
    return [coverage * d + (1.0 - coverage) * s for d, s in zip(decider, slm, strict=True)]


def oracle_credits(decider: Sequence[float], slm: Sequence[float]) -> tuple[list[float], float]:
    """(justesse par unité, couverture) de l'oracle : renvoi des seuls cas où D < S."""
    if len(decider) != len(slm):
        raise ValueError("decider et slm de longueurs différentes")
    sent = [d < s for d, s in zip(decider, slm, strict=True)]
    credits = [s if flag else d for flag, d, s in zip(sent, decider, slm, strict=True)]
    return credits, (1.0 - sum(sent) / len(sent) if sent else math.nan)


def paired_gap(
    a: Sequence[float],
    b: Sequence[float],
    groups: Sequence[Hashable],
    *,
    seed: int,
    resamples: int = DEFAULT_RESAMPLES,
) -> PairedGap:
    """Écart apparié ``a − b`` : IC bootstrap rééchantillonné par groupe, p du test groupé."""
    low, high = paired_bootstrap_ci(a, b, groups, seed=seed, resamples=resamples)
    difference = paired_difference(a, b, groups, Z95)
    p, _ = paired_test(
        difference.diff,
        difference.se,
        [float(x) - float(y) for x, y in zip(a, b, strict=True)],
        groups,
    )
    return PairedGap(difference.n, difference.diff, low, high, p)


def verdict(
    threshold: Threshold,
    *,
    accepted: int,
    coverage: float,
    decider_minus_slm: PairedGap,
    beats_random: bool,
    worse_than_slm: bool,
) -> str:
    """Verdict d'une paire pour un type (``beats_random`` et ``worse_than_slm`` : significatifs
    après Holm)."""
    if threshold.status in (STATUS_NO_CALIB, STATUS_TOO_FEW):
        return VERDICT_INCONCLUSIVE
    if not threshold.found:
        return VERDICT_SLM
    if accepted < MIN_ACCEPTED:
        return VERDICT_INCONCLUSIVE
    if coverage >= COVERAGE_ENOUGH and decider_minus_slm.low > -MARGIN:
        return VERDICT_ALONE
    if beats_random and not worse_than_slm:
        return VERDICT_ROUTING
    return VERDICT_SLM
