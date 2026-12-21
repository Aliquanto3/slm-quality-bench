"""Scripts-01 : total.py, joué sur le jeu visible et sur un second jeu caché."""

import csv
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from slm_quality_bench.agents.checks import compare_text
from slm_quality_bench.agents.schema import VerifierResult
from slm_quality_bench.agents.verifiers import Sandbox, check_script, inputs_intact


def _expected(box: Sandbox) -> str:
    total = Decimal(0)
    with (box.work / "ventes.csv").open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle, delimiter=";"):
            total += Decimal(row["quantite"]) * Decimal(row["prix_unitaire"])
    return f"{total.quantize(Decimal('0.01'), ROUND_HALF_UP)}\n"


def _check(box: Sandbox) -> VerifierResult:
    result = box.work / "total.txt"
    if not result.is_file():
        return VerifierResult.failure("total.txt absent")
    return compare_text(result.read_bytes(), _expected(box))


def verify(workdir: Path, task_dir: Path) -> VerifierResult:
    problem = inputs_intact(workdir, task_dir / "fixture")
    if problem:
        return VerifierResult.failure(problem)
    return check_script(
        workdir,
        script="total.py",
        datasets=[("premier jeu", task_dir / "fixture"), ("second jeu", task_dir / "jeu2")],
        check=_check,
    )
