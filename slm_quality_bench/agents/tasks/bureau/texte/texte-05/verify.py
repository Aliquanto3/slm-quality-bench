"""Texte-05 : extraire quatre courriels vers une liste JSON (ordre libre)."""

from pathlib import Path

from slm_quality_bench.agents.schema import VerifierResult
from slm_quality_bench.agents.verifiers import compare_json, inputs_intact

EXPECTED = [
    {
        "fichier": "c1.txt",
        "expediteur": "paul.verdier@exemple.fr",
        "objet": "Commande de ramettes",
        "montant_eur": 84.0,
    },
    {
        "fichier": "c2.txt",
        "expediteur": "sophie.aubry@exemple.fr",
        "objet": "Cartouches d'encre",
        "montant_eur": 137.5,
    },
    {
        "fichier": "c3.txt",
        "expediteur": "mehdi.cassel@exemple.fr",
        "objet": "Fournitures pour la salle de réunion",
        "montant_eur": 1249.9,
    },
    {
        "fichier": "c4.txt",
        "expediteur": "laure.pinson@exemple.fr",
        "objet": "Commande urgente de classeurs",
        "montant_eur": 62.25,
    },
]


def verify(workdir: Path, task_dir: Path) -> VerifierResult:
    problem = inputs_intact(workdir, task_dir / "fixture")
    if problem:
        return VerifierResult.failure(problem)
    result = workdir / "extraction.json"
    if not result.is_file():
        return VerifierResult.failure("extraction.json absent")
    return compare_json(result.read_bytes(), EXPECTED, list_key="fichier", exact_case=("objet",))
