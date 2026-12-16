"""Mesures de décision par question (piste décision, story 5a) : fonctions pures sur des
probabilités par option, sans I/O.

Une question a une liste ordonnée de clés (``keys``, du plus bas au plus haut niveau pour un
``score``), un dictionnaire de probabilités et la clé de la bonne réponse. Une clé absente du
dictionnaire vaut 0.

- **justesse** (``credit``) : l'option de plus forte probabilité ; en cas d'ex æquo (à
  ``TIE_TOL`` près), chaque option à égalité compte pour 1/(nombre d'ex æquo) : un modèle uniforme
  sur k options vaut exactement 1/k ;
- **justesse corrigée du hasard** : ``(s − r)/(1 − r)`` avec ``r = 1/k`` de la question, moyennée
  ensuite ;
- **justesse équilibrée** (``noul``) : moyenne des rappels des classes vrai et faux présentes ;
- **score** : erreur absolue sur les rangs (ex æquo moyennés) ;
- **Brier multiclasse** ``Σ (p − 1[bonne option])²`` et **probabilité de la bonne option**.

Une valeur indéfinie (aucune unité) est rendue en ``nan``.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

import numpy as np

TIE_TOL = 1e-12


def _probability(probs: Mapping[str, float], key: str) -> float:
    return float(probs.get(key, 0.0))


def top_options(probs: Mapping[str, float], keys: Sequence[str]) -> list[str]:
    """Options de plus forte probabilité (ex æquo à ``TIE_TOL`` près), dans l'ordre de ``keys``."""
    best = max(_probability(probs, key) for key in keys)
    return [key for key in keys if _probability(probs, key) >= best - TIE_TOL]


def confidence(probs: Mapping[str, float], keys: Sequence[str]) -> float:
    """Confiance = probabilité de l'option choisie (la plus forte)."""
    return max(_probability(probs, key) for key in keys)


def credit(probs: Mapping[str, float], keys: Sequence[str], answer: str) -> float:
    """Justesse d'une question : 1/(nombre d'ex æquo) si la bonne option est en tête, sinon 0."""
    top = top_options(probs, keys)
    return 1.0 / len(top) if answer in top else 0.0


def chance_rate(option_count: int) -> float:
    """Justesse d'un modèle uniforme : 1/k."""
    if option_count < 2:
        raise ValueError("une question a au moins deux options")
    return 1.0 / option_count


def chance_corrected(value: float, option_count: int) -> float:
    """``(s − r)/(1 − r)`` avec ``r = 1/k`` : 0 pour le hasard, 1 pour un modèle parfait."""
    rate = chance_rate(option_count)
    return (value - rate) / (1.0 - rate)


def mean(values: Sequence[float]) -> float:
    """Moyenne ; ``nan`` sans valeur."""
    return math.fsum(values) / len(values) if values else math.nan


def mean_chance_corrected(credits: Sequence[float], option_counts: Sequence[int]) -> float:
    """Justesse corrigée moyenne, ``r`` étant celui de chaque question."""
    if len(credits) != len(option_counts):
        raise ValueError("credits et option_counts de longueurs différentes")
    return mean([chance_corrected(c, k) for c, k in zip(credits, option_counts, strict=True)])


def balanced_accuracy(credits: Sequence[float], truths: Sequence[bool]) -> float:
    """Justesse équilibrée d'un ``noul`` : moyenne des rappels des classes présentes."""
    if len(credits) != len(truths):
        raise ValueError("credits et truths de longueurs différentes")
    recalls = [
        mean([c for c, t in zip(credits, truths, strict=True) if t is label])
        for label in (True, False)
        if any(t is label for t in truths)
    ]
    return mean(recalls)


def rank_abs_error(probs: Mapping[str, float], keys: Sequence[str], answer: str) -> float:
    """Erreur absolue sur les rangs d'un ``score`` ; ex æquo en tête : moyenne des erreurs."""
    truth = keys.index(answer)
    top = top_options(probs, keys)
    return mean([abs(keys.index(key) - truth) for key in top])


def brier(probs: Mapping[str, float], keys: Sequence[str], answer: str) -> float:
    """Brier multiclasse : somme sur les options de ``(p − 1[option = bonne réponse])²``."""
    return math.fsum(
        (_probability(probs, key) - (1.0 if key == answer else 0.0)) ** 2 for key in keys
    )


def true_probability(probs: Mapping[str, float], answer: str) -> float:
    """Probabilité donnée à la bonne option."""
    return _probability(probs, answer)


def percentile(values: Sequence[float], q: float) -> float:
    """Centile ``q`` (0 à 100) par interpolation linéaire (``numpy.percentile``) ; ``nan`` sans
    valeur."""
    if not values:
        return math.nan
    return float(np.percentile(np.asarray(values, dtype=float), q, method="linear"))
