"""Tirage calibration/test par groupe entier, stratifié par ``decision_type`` (contrat § 2).

Un groupe (``group``) tombe en entier dans une seule partie. Strate d'un groupe : le plus petit
``decision_type`` de ses items (un groupe ne mêle en pratique qu'un type). Dans chaque strate,
les groupes sont triés, mélangés par ``Random(sha256([seed, "split", strate]))`` (AD-4), et les
``floor(0,4 × n + 0,5)`` premiers vont en ``calib`` : 40 % à moins d'un groupe près, le reste en
``test`` (60 %).
"""

from __future__ import annotations

import random
from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Any

from ..common.canonical import sha256_hex

CALIB_SHARE = 0.4


def derived_rng(*parts: Any) -> random.Random:
    """Générateur dérivé d'une étape : ``Random(int(sha256_hex([...]), 16))`` (AD-4)."""
    return random.Random(int(sha256_hex(list(parts)), 16))


def assign_splits(items: Sequence[Mapping[str, Any]], seed: int) -> dict[str, str]:
    """Partie de chaque groupe : ``{group: "calib" | "test"}``."""
    types_by_group: dict[str, set[str]] = defaultdict(set)
    for item in items:
        types_by_group[item["group"]].add(item["decision_type"])
    strata: dict[str, list[str]] = defaultdict(list)
    for group, types in types_by_group.items():
        strata[min(types)].append(group)
    result: dict[str, str] = {}
    for stratum in sorted(strata):
        groups = sorted(strata[stratum])
        derived_rng(seed, "split", stratum).shuffle(groups)
        n_calib = int(CALIB_SHARE * len(groups) + 0.5)
        for rank, group in enumerate(groups):
            result[group] = "calib" if rank < n_calib else "test"
    return result
