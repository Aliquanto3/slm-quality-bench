"""Texte-01 : extraire les champs d'un courriel vers JSON."""

from pathlib import Path

from slm_quality_bench.agents.schema import VerifierResult
from slm_quality_bench.agents.verifiers import compare_json, inputs_intact

EXPECTED = {
    "expediteur_nom": "Camille Roussel",
    "expediteur_adresse": "camille.roussel@exemple.fr",
    "date": "2026-03-14",
    "objet": "Demande de devis chaises de bureau",
    "reference": "DV-2026-031",
}


def verify(workdir: Path, task_dir: Path) -> VerifierResult:
    problem = inputs_intact(workdir, task_dir / "fixture")
    if problem:
        return VerifierResult.failure(problem)
    result = workdir / "courriel.json"
    if not result.is_file():
        return VerifierResult.failure("courriel.json absent")
    return compare_json(result.read_bytes(), EXPECTED, exact_case=("objet",))
