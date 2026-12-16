"""Avancement d'une campagne de décision (``status --campaign <c>`` sur un YAML
``kind: decision``) : lignes faites sur lignes prévues, par modèle.

Strictement en lecture seule : ni verrou pris (``decide.lock`` seulement sondé), ni écriture, ni
réseau. Lignes prévues : ``informative.lines_expected`` du manifeste écrit par ``decide`` (le
plan n'est pas recalculé : il exige les items, contenu privé). Un ``decisions.jsonl`` en cours
d'écriture est toléré (fragment final et ligne illisible ignorés). Aucun texte d'item ni de
réponse n'est lu : seulement ``model`` et ``status``.

Sortie ``--json`` : ``{"schema": "qb.decision_status/1", "campaign", "kind": "decision",
"state" (not_started | running | complete), "lines_done", "lines_expected" (null sans
manifeste), "percent", "statuses", "models": [{id, lines_done, lines_expected, percent}],
"runner": {"lock_held", "stop_requested"}}``.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from ..decision import campaign as dc
from .status import lock_held

SCHEMA_ID = "qb.decision_status/1"


def _records(path: Path) -> list[dict[str, Any]]:
    try:
        data = path.read_bytes()
    except OSError:
        return []
    end = data.rfind(b"\n")
    records = []
    for raw in data[: end + 1].splitlines():
        try:
            record = json.loads(raw)
        except ValueError:
            continue
        if isinstance(record, dict):
            records.append(record)
    return records


def _base_model(name: str) -> str:
    for suffix in dc.REPLAY_SUFFIXES:
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return name


def _manifest_expected(path: Path) -> dict[str, int] | None:
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
        expected = manifest["informative"]["lines_expected"]
    except OSError, ValueError, KeyError, TypeError:
        return None
    if not isinstance(expected, Mapping):
        return None
    return {str(k): int(v) for k, v in expected.items() if isinstance(v, int)}


def _percent(done: int, expected: int | None) -> float | None:
    if not expected:
        return None
    return round(min(done / expected, 1.0) * 100, 2)


def decision_status(campaign: str) -> dict[str, Any]:
    cfg = dc.load_decision_campaign(campaign)
    records = _records(dc.decisions_path(campaign))
    keys: set[str] = set()
    done: Counter[str] = Counter()
    statuses: Counter[str] = Counter()
    for record in records:
        key = record.get("key")
        if not isinstance(key, str) or key in keys:
            continue
        keys.add(key)
        done[_base_model(str(record.get("model", "")))] += 1
        statuses[str(record.get("status", ""))] += 1
    expected = _manifest_expected(dc.manifest_path(campaign))
    total_done = len(keys)
    total_expected = None if expected is None else sum(expected.values())
    if total_done == 0:
        state = "not_started"
    elif total_expected is not None and total_done >= total_expected:
        state = "complete"
    else:
        state = "running"
    models = []
    for model in cfg.models:
        n_expected = None if expected is None else expected.get(model.id)
        models.append(
            {
                "id": model.id,
                "lines_done": done[model.id],
                "lines_expected": n_expected,
                "percent": _percent(done[model.id], n_expected),
            }
        )
    return {
        "schema": SCHEMA_ID,
        "campaign": campaign,
        "kind": dc.KIND,
        "state": state,
        "lines_done": total_done,
        "lines_expected": total_expected,
        "percent": _percent(total_done, total_expected),
        "statuses": dict(sorted(statuses.items())),
        "models": models,
        "runner": {
            "lock_held": lock_held(dc.lock_path(campaign)),
            "stop_requested": dc.stop_path(campaign).exists(),
        },
    }


def render_decision_text(status: Mapping[str, Any]) -> str:
    def amount(done: int, expected: int | None, percent: float | None) -> str:
        if expected is None:
            return f"{done} / ? lignes"
        return f"{done} / {expected} lignes ({percent:.1f} %)"

    lines = [
        f"Campagne de décision {status['campaign']} : "
        + amount(status["lines_done"], status["lines_expected"], status["percent"]),
        f"État : {status['state']}"
        + (" ; decide en cours" if status["runner"]["lock_held"] else "")
        + (" ; arrêt demandé (STOP)" if status["runner"]["stop_requested"] else ""),
    ]
    if status["statuses"]:
        lines.append(
            "Statuts : " + ", ".join(f"{name} {n}" for name, n in status["statuses"].items())
        )
    for model in status["models"]:
        lines.append(
            f"  {model['id']} : "
            + amount(model["lines_done"], model["lines_expected"], model["percent"])
        )
    return "\n".join(lines)
