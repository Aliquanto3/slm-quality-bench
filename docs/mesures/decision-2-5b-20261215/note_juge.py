"""Mesures de séparation d'un juge à probabilité sur les étiquettes humaines d'une campagne.

Complète calibrate (accord, IC, biais Qwen) : vrais acceptés, faux refusés, justesse équilibrée
au seuil 0,5 et au meilleur seuil (choisi après coup), AUC (Mann-Whitney, ex aequo à 1/2) et
Brier. N'écrit que des agrégats ; aucune clé, question ni réponse.

Usage : python -I note_juge.py --data <QUALITY_BENCH_DATA> --campaign pilot-20261017 juge…
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def read_jsonl(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def balanced(pairs: list[tuple[float, bool]], threshold: float) -> tuple[float, float, float]:
    true = [p for p, label in pairs if label]
    false = [p for p, label in pairs if not label]
    tpr = sum(p >= threshold for p in true) / len(true)
    tnr = sum(p < threshold for p in false) / len(false)
    return tpr, tnr, (tpr + tnr) / 2


def auc(pairs: list[tuple[float, bool]]) -> float:
    true = [p for p, label in pairs if label]
    false = [p for p, label in pairs if not label]
    wins = sum((t > f) + 0.5 * (t == f) for t in true for f in false)
    return wins / (len(true) * len(false))


def measure(data: Path, campaign: str, judge: str, labels: dict[str, bool]) -> dict:
    lines = read_jsonl(data / "campaigns" / campaign / f"judgment-{judge}" / "judgment.jsonl")
    probs = {r["key"]: r["probability"] for r in lines if r.get("probability") is not None}
    pairs = [(probs[k], v) for k, v in labels.items() if k in probs]
    tpr, tnr, bal = balanced(pairs, 0.5)
    best = max((balanced(pairs, t)[2], t) for t in sorted({p for p, _ in pairs} | {0.5, 1.01}))
    return {
        "judge": judge,
        "lines": len(lines),
        "errors": sum(r.get("error") is not None for r in lines),
        "labeled_with_probability": len(pairs),
        "true_accepted": round(tpr, 3),
        "false_refused": round(tnr, 3),
        "false_refused_n": f"{round(tnr * sum(not v for _, v in pairs))} / "
        f"{sum(not v for _, v in pairs)}",
        "balanced_accuracy": round(bal, 3),
        "best_balanced_accuracy": round(best[0], 3),
        "auc": round(auc(pairs), 3),
        "brier": round(sum((p - v) ** 2 for p, v in pairs) / len(pairs), 3),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--campaign", required=True)
    ap.add_argument("judges", nargs="+")
    a = ap.parse_args()
    data = Path(a.data)
    prefix = f"{a.campaign}|"
    labels = {
        r["key"]: bool(r["label"])
        for r in read_jsonl(data / "calibration" / "labels.jsonl")
        if r["key"].startswith(prefix) and r["label"] in (True, False)
    }
    print(json.dumps([measure(data, a.campaign, j, labels) for j in a.judges], ensure_ascii=False))


if __name__ == "__main__":
    main()
