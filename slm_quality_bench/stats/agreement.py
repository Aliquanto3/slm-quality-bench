"""Mesures d'accord (calibration du juge, story 11.4) : fonctions pures, sans scipy ni numpy.

Ce module n'importe rien du paquet (REVIEW.md, sens des imports). Chaque fonction rend ``None``
quand la mesure n'est pas définie, jamais une exception ni ``nan``.

- ``wilson`` : intervalle de Wilson (z = 1,959963984540054, soit 95 %).
- ``confusion`` : matrice (classe positive = humain vrai), TPR, TNR, accord, π de Scott.
- ``newcombe_diff`` : différence de deux proportions, intervalle hybride de Newcombe (1998,
  méthode 10) bâti sur les bornes de Wilson.
- ``krippendorff_alpha_nominal`` : α de Krippendorff, matrice de coïncidence.
- ``bootstrap_ci`` et ``bootstrap_strata`` : percentiles 2,5 et 97,5 (interpolation linéaire)
  d'un rééchantillonnage avec remise, ``random.Random(seed)``, tirages sans valeur écartés.
- ``stratified_rates`` : accord, TPR et TNR pondérés par strate (post-stratification).
- ``effective_wilson`` : intervalle de Wilson d'une proportion pondérée à effectif efficace
  ``n_eff = p(1 − p) / Var`` (Korn et Graubard, 1998), borné à ``n``.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any

Z_95 = 1.959963984540054
BOOTSTRAP_RESAMPLES = 1000
LOW_PERCENTILE = 2.5
HIGH_PERCENTILE = 97.5


def _ratio(part: float, whole: float) -> float | None:
    return None if not whole else part / whole


def wilson(k: float, n: float, z: float = Z_95) -> tuple[float | None, float | None]:
    """Intervalle de Wilson de ``k / n`` ; ``(None, None)`` si ``n <= 0`` ou ``k`` hors de
    ``[0, n]``. ``k`` et ``n`` peuvent être non entiers (effectif efficace)."""
    if n <= 0 or k < 0 or k > n:
        return None, None
    p = k / n
    denominator = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denominator
    half = z * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n)) / denominator
    return max(0.0, center - half), min(1.0, center + half)


def scott_pi(tp: int, fn: int, fp: int, tn: int) -> float | None:
    """π de Scott de deux évaluateurs binaires : ``po = (tp + tn) / n`` ; marge commune
    ``p = (2 tp + fn + fp) / (2 n)`` ; ``pe = p² + (1 − p)²`` ; ``π = (po − pe) / (1 − pe)``.
    ``None`` si ``n = 0`` ou ``pe = 1``."""
    n = tp + fn + fp + tn
    if n == 0:
        return None
    po = (tp + tn) / n
    p = (2 * tp + fn + fp) / (2 * n)
    pe = p * p + (1 - p) * (1 - p)
    if pe >= 1.0:
        return None
    return (po - pe) / (1 - pe)


def confusion(pairs: Iterable[tuple[bool, bool]]) -> dict[str, Any]:
    """Matrice de confusion de paires (humain, juge) ; classe positive : humain vrai.

    ``tpr = tp / (tp + fn)``, ``tnr = tn / (tn + fp)``, ``accuracy = (tp + tn) / n``, chacun avec
    son intervalle de Wilson (``*_ci_low``, ``*_ci_high``) ; ``scott_pi``."""
    tp = fn = fp = tn = 0
    for human, judge in pairs:
        if human and judge:
            tp += 1
        elif human:
            fn += 1
        elif judge:
            fp += 1
        else:
            tn += 1
    n = tp + fn + fp + tn
    result: dict[str, Any] = {"tp": tp, "fn": fn, "fp": fp, "tn": tn, "n": n}
    for name, hits, total in (
        ("tpr", tp, tp + fn),
        ("tnr", tn, tn + fp),
        ("accuracy", tp + tn, n),
    ):
        low, high = wilson(hits, total)
        result[name] = _ratio(hits, total)
        result[f"{name}_ci_low"] = low
        result[f"{name}_ci_high"] = high
    result["scott_pi"] = scott_pi(tp, fn, fp, tn)
    return result


def newcombe_diff(
    k1: int, n1: int, k2: int, n2: int
) -> tuple[float | None, float | None, float | None]:
    """``(d, bas, haut)`` : ``d = p1 − p2`` et son intervalle hybride de Newcombe (méthode 10) :
    ``L = d − √((p1 − l1)² + (u2 − p2)²)``, ``U = d + √((u1 − p1)² + (p2 − l2)²)``, ``l`` et ``u``
    étant les bornes de Wilson. ``(None, None, None)`` si un effectif est nul."""
    l1, u1 = wilson(k1, n1)
    l2, u2 = wilson(k2, n2)
    if l1 is None or u1 is None or l2 is None or u2 is None:
        return None, None, None
    p1, p2 = k1 / n1, k2 / n2
    diff = p1 - p2
    low = diff - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2)
    high = diff + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)
    return diff, low, high


def krippendorff_alpha_nominal(units: Iterable[Sequence[Any]]) -> float | None:
    """α nominal : une liste par unité, une valeur par annotateur présent (manquants omis).

    Matrice de coïncidence : chaque couple ordonné de valeurs d'une unité de ``m ≥ 2`` valeurs
    ajoute ``1 / (m − 1)`` ; une unité de moins de deux valeurs est ignorée.
    ``α = 1 − (n − 1) Σ_{c≠k} o_ck / Σ_{c≠k} n_c n_k``. ``None`` si le désaccord attendu est
    nul (aucune paire, ou une seule valeur observée)."""
    coincidence: dict[tuple[Any, Any], float] = {}
    for values in units:
        m = len(values)
        if m < 2:
            continue
        for i, first in enumerate(values):
            for j, second in enumerate(values):
                if i != j:
                    coincidence[(first, second)] = coincidence.get((first, second), 0.0) + 1 / (
                        m - 1
                    )
    marginals: dict[Any, float] = {}
    for (first, _), weight in coincidence.items():
        marginals[first] = marginals.get(first, 0.0) + weight
    total = math.fsum(marginals.values())
    observed = math.fsum(w for (c, k), w in coincidence.items() if c != k)
    expected = math.fsum(
        marginals[c] * marginals[k] for c in marginals for k in marginals if c != k
    )
    if total <= 1 or expected <= 0:
        return None
    return 1.0 - (total - 1) * observed / expected


def _percentile(sorted_values: Sequence[float], percent: float) -> float:
    """Percentile par interpolation linéaire entre rangs voisins (``(n − 1) × q``)."""
    position = (len(sorted_values) - 1) * percent / 100.0
    below = math.floor(position)
    above = min(below + 1, len(sorted_values) - 1)
    return sorted_values[below] + (sorted_values[above] - sorted_values[below]) * (position - below)


def _interval(draws: Sequence[float | None]) -> tuple[float | None, float | None]:
    kept = sorted(value for value in draws if value is not None and math.isfinite(value))
    if not kept:
        return None, None
    return _percentile(kept, LOW_PERCENTILE), _percentile(kept, HIGH_PERCENTILE)


def bootstrap_ci[T](
    units: Sequence[T],
    statistic: Callable[[list[T]], float | None],
    n_resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = 0,
) -> tuple[float | None, float | None]:
    """Percentiles 2,5 et 97,5 de ``statistic`` sur ``n_resamples`` rééchantillons des unités
    avec remise (``random.Random(seed)``). Les tirages sans valeur sont écartés ; aucun tirage
    utilisable, ou aucune unité : ``(None, None)``."""
    if not units or n_resamples < 1:
        return None, None
    rng = random.Random(seed)
    draws = [statistic(rng.choices(units, k=len(units))) for _ in range(n_resamples)]
    return _interval(draws)


def percentile_interval(draws: Sequence[float | None]) -> tuple[float | None, float | None]:
    """Percentiles 2,5 et 97,5 des tirages finis ; ``(None, None)`` sans tirage utilisable."""
    return _interval(draws)


def bootstrap_variance(draws: Sequence[float | None]) -> float | None:
    """Variance (dénominateur ``B − 1``) des tirages finis ; ``None`` sous deux tirages."""
    kept = [value for value in draws if value is not None and math.isfinite(value)]
    if len(kept) < 2:
        return None
    mean = math.fsum(kept) / len(kept)
    return math.fsum((value - mean) ** 2 for value in kept) / (len(kept) - 1)


def effective_wilson(
    p: float | None, variance: float | None, n: int
) -> tuple[float | None, float | None, float | None]:
    """``(n_eff, bas, haut)`` : Wilson de ``p`` sur l'effectif efficace
    ``n_eff = p(1 − p) / variance``, borné à ``n`` (unités étiquetées qui entrent dans la mesure) ;
    ``n_eff = n`` si la variance est nulle ou absente, ou si ``p`` vaut 0 ou 1 (une strate unanime
    ne donne donc jamais un intervalle de largeur nulle). ``(None, None, None)`` si ``p`` est
    absent ou ``n <= 0``."""
    if p is None or n <= 0:
        return None, None, None
    p = min(1.0, max(0.0, p))
    if variance is None or variance <= 0 or p <= 0.0 or p >= 1.0:
        n_eff = float(n)
    else:
        n_eff = min(float(n), p * (1.0 - p) / variance)
    low, high = wilson(p * n_eff, n_eff)
    return n_eff, low, high


def bootstrap_strata_draws[T](
    groups: Mapping[str, Sequence[T]],
    statistic: Callable[[Mapping[str, list[T]]], Sequence[float | None]],
    n_resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = 0,
) -> list[list[float | None]]:
    """Tirages du bootstrap stratifié, une colonne par composante de ``statistic`` : chaque strate
    (ordre alphabétique des noms) est rééchantillonnée avec remise à sa taille. Un vecteur de
    longueur différente d'un tirage à l'autre lève ``ValueError`` (erreur de programmation)."""
    names = sorted(groups)
    rng = random.Random(seed)
    columns: list[list[float | None]] | None = None
    for _ in range(n_resamples):
        sample = {name: rng.choices(groups[name], k=len(groups[name])) for name in names}
        values = list(statistic(sample))
        if columns is None:
            columns = [[] for _ in values]
        if len(values) != len(columns):
            raise ValueError(
                f"bootstrap_strata : vecteur de {len(values)} composantes, {len(columns)} attendues"
            )
        for column, value in zip(columns, values, strict=True):
            column.append(value)
    return [] if columns is None else columns


def bootstrap_strata[T](
    groups: Mapping[str, Sequence[T]],
    statistic: Callable[[Mapping[str, list[T]]], Sequence[float | None]],
    n_resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = 0,
) -> list[tuple[float | None, float | None]]:
    """Percentiles du bootstrap stratifié (``bootstrap_strata_draws``), un intervalle par
    composante, les tirages sans valeur étant écartés composante par composante."""
    columns = bootstrap_strata_draws(groups, statistic, n_resamples, seed)
    return [_interval(column) for column in columns]


def stratified_rates(
    pairs: Mapping[str, Sequence[tuple[bool, bool]]], weights: Mapping[str, float]
) -> tuple[float | None, float | None, float | None]:
    """Accord, TPR et TNR pondérés par strate, à partir des paires (humain, juge) de chaque
    strate : ``acc_w = Σ W_s acc_s`` ; ``TPR_w = Σ W_s P_s(H=V, J=V) / Σ W_s P_s(H=V)`` ;
    ``TNR_w`` symétrique. Une strate de poids non nul sans paire rend ``(None, None, None)``
    (non estimable) ; un dénominateur nul rend ``None`` pour la seule mesure concernée."""
    accuracy = tpr_num = tpr_den = tnr_num = tnr_den = 0.0
    for name in sorted(weights):
        weight = weights[name]
        if weight <= 0:
            continue
        rows = pairs.get(name, ())
        n = len(rows)
        if n == 0:
            return None, None, None
        tp = sum(1 for h, j in rows if h and j)
        tn = sum(1 for h, j in rows if not h and not j)
        positives = sum(1 for h, _ in rows if h)
        accuracy += weight * (tp + tn) / n
        tpr_num += weight * tp / n
        tpr_den += weight * positives / n
        tnr_num += weight * tn / n
        tnr_den += weight * (n - positives) / n
    return accuracy, _ratio(tpr_num, tpr_den), _ratio(tnr_num, tnr_den)
