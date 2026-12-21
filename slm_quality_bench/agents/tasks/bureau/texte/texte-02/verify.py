"""Texte-02 : extraire les champs d'une facture vers JSON."""

from pathlib import Path

from slm_quality_bench.agents.schema import VerifierResult
from slm_quality_bench.agents.verifiers import compare_json, inputs_intact

EXPECTED = {
    "numero": "F-2026-0417",
    "date": "2026-04-02",
    "client": "Boulangerie Delmas",
    "total_ht": 118.0,
    "tva": 6.49,
    "total_ttc": 124.49,
}


def verify(workdir: Path, task_dir: Path) -> VerifierResult:
    problem = inputs_intact(workdir, task_dir / "fixture")
    if problem:
        return VerifierResult.failure(problem)
    result = workdir / "facture.json"
    if not result.is_file():
        return VerifierResult.failure("facture.json absent")
    return compare_json(result.read_bytes(), EXPECTED)
