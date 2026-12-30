"""Avancement d'une campagne d'agents (``status --campaign <c>`` sur un YAML ``kind: agents``,
story 11.7) : passages faits sur passages prévus, par modèle, verdicts et plafond.

Strictement en lecture seule : ni verrou pris (``agents-run.lock`` seulement sondé), ni
écriture, ni réseau. N'importe pas ``agents/`` (contrat-agents.md § 1 : seul ``__main__`` le
fait) : les chemins et les champs lus sont ceux du contrat (§ 4, 5, 7). Passages prévus :
``informative.runs_expected`` du manifeste écrit par ``agents-run`` (``null`` avant le premier
lancement). Un ``runs.jsonl`` en cours d'écriture est toléré (fragment final et ligne illisible
ignorés). Aucune sortie de harnais n'est lue : seulement ``model``, ``harness``, ``verdict``,
``invalid_reason`` et ``wall_s``.

Sortie ``--json`` : ``{"schema": "qb.agent_status/1", "campaign", "kind": "agents", "state"
(not_started | running | complete), "runs_done", "runs_expected", "percent", "verdicts",
"invalid_reasons", "model_cap_h", "models": [{id, runs_done, runs_expected, percent, wall_h,
projected_h, over_cap, verdicts}], "runner": {"lock_held", "stop_requested"}}``.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from ..common import paths
from ..common.config import ConfigError, read_yaml
from .status import lock_held

SCHEMA_ID = "qb.agent_status/1"
KIND = "agents"
# Chemins du contrat § 7 (``agents/schema.py``), recopiés : ``monitor/`` n'importe pas ``agents/``.
CAMPAIGNS_DIRNAME = "agent-campaigns"
LOCK_NAME = "agents-run.lock"
STOP_NAME = "STOP"


def is_agent_campaign(campaign: str) -> bool:
    """Vrai si le YAML de la campagne existe et porte ``kind: agents`` (lecture seule)."""
    path = paths.campaign_config_path(campaign)
    if not path.exists():
        return False
    try:
        data = read_yaml(path)
    except ConfigError:
        return False
    return isinstance(data, Mapping) and data.get("kind") == KIND


def campaign_dir(campaign: str) -> Path:
    return paths.data_root() / CAMPAIGNS_DIRNAME / paths.check_id(campaign, "campagne")


def _records(path: Path) -> list[dict[str, Any]]:
    try:
        data = path.read_bytes()
    except OSError:
        return []
    records = []
    for raw in data[: data.rfind(b"\n") + 1].splitlines():
        try:
            record = json.loads(raw)
        except ValueError:
            continue
        if isinstance(record, dict):
            records.append(record)
    return records


def _manifest(path: Path) -> dict[str, Any] | None:
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None
    return manifest if isinstance(manifest, dict) else None


def _percent(done: int, expected: int | None) -> float | None:
    if not expected:
        return None
    return round(min(done / expected, 1.0) * 100, 2)


def agent_status(campaign: str) -> dict[str, Any]:
    folder = campaign_dir(campaign)
    manifest = _manifest(folder / "manifest.json")
    expected: dict[str, int] = {}
    cap_h: float | None = None
    if manifest is not None:
        raw = (manifest.get("informative") or {}).get("runs_expected") or {}
        if isinstance(raw, Mapping):
            expected = {str(k): int(v) for k, v in raw.items() if isinstance(v, int)}
        cap = (manifest.get("blocking") or {}).get("model_cap_h")
        cap_h = float(cap) if isinstance(cap, int | float) else None
    keys: set[str] = set()
    done: Counter[str] = Counter()
    wall: Counter[str] = Counter()
    verdicts: Counter[str] = Counter()
    reasons: Counter[str] = Counter()
    by_model: dict[str, Counter[str]] = {}
    for record in _records(folder / "runs.jsonl"):
        key, model = record.get("key"), record.get("model")
        if not isinstance(key, str) or key in keys or not isinstance(model, str):
            continue
        keys.add(key)
        done[model] += 1
        wall_s = record.get("wall_s")
        if isinstance(wall_s, int | float):
            wall[model] += float(wall_s)
        verdict = str(record.get("verdict"))
        verdicts[verdict] += 1
        by_model.setdefault(model, Counter())[verdict] += 1
        if record.get("invalid_reason"):
            reasons[str(record["invalid_reason"])] += 1
    models = []
    for model in [*expected, *sorted(m for m in done if m not in expected)]:
        n_done, n_expected = done[model], expected.get(model)
        wall_h = wall[model] / 3600
        projected = wall_h / n_done * n_expected if n_done and n_expected else None
        models.append(
            {
                "id": model,
                "runs_done": n_done,
                "runs_expected": n_expected,
                "percent": _percent(n_done, n_expected),
                "wall_h": round(wall_h, 2),
                "projected_h": round(projected, 2) if projected is not None else None,
                "over_cap": bool(cap_h is not None and projected is not None and projected > cap_h),
                "verdicts": dict(sorted(by_model.get(model, Counter()).items())),
            }
        )
    total_done = sum(done.values())
    total_expected = sum(expected.values()) if expected else None
    if total_done == 0:
        state = "not_started"
    elif total_expected is not None and total_done >= total_expected:
        state = "complete"
    else:
        state = "running"
    return {
        "schema": SCHEMA_ID,
        "campaign": campaign,
        "kind": KIND,
        "state": state,
        "runs_done": total_done,
        "runs_expected": total_expected,
        "percent": _percent(total_done, total_expected),
        "verdicts": dict(sorted(verdicts.items())),
        "invalid_reasons": dict(sorted(reasons.items())),
        "model_cap_h": cap_h,
        "models": models,
        "runner": {
            "lock_held": lock_held(folder / LOCK_NAME),
            "stop_requested": (folder / STOP_NAME).exists(),
        },
    }


def _fmt_expected(value: int | None) -> str:
    return "?" if value is None else str(value)


def render_agent_text(status: Mapping[str, Any]) -> str:
    """Tableau lisible : une ligne par modèle (faits/prévus, %, heures, projection)."""
    runner = status["runner"]
    lines = [
        f"Campagne d'agents {status['campaign']} : {status['state']}, "
        f"{status['runs_done']}/{_fmt_expected(status['runs_expected'])} passages"
        + (f" ({status['percent']:.1f} %)" if status["percent"] is not None else ""),
        f"Runner : {'actif' if runner['lock_held'] else 'arrêté'}"
        + (" ; STOP demandé" if runner["stop_requested"] else ""),
    ]
    if status["verdicts"]:
        lines.append("Verdicts : " + ", ".join(f"{k} {v}" for k, v in status["verdicts"].items()))
    if status["invalid_reasons"]:
        lines.append(
            "Invalides : " + ", ".join(f"{k} {v}" for k, v in status["invalid_reasons"].items())
        )
    cap = status["model_cap_h"]
    for model in status["models"]:
        projected = model["projected_h"]
        lines.append(
            f"  {model['id']} : {model['runs_done']}/{_fmt_expected(model['runs_expected'])}"
            + (f" ({model['percent']:.1f} %)" if model["percent"] is not None else "")
            + f", {model['wall_h']:.2f} h"
            + (f", projection {projected:.2f} h" if projected is not None else "")
            + (f" > plafond {cap:g} h" if model["over_cap"] else "")
        )
    return "\n".join(lines)
