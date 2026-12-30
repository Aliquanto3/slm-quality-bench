"""Vérificateur de la tâche ``tableurs-04`` (jointure et agrégation de deux CSV)."""

from pathlib import Path

from slm_quality_bench.agents.checks import compare_text
from slm_quality_bench.agents.schema import VerifierResult


def _intact(workdir: Path, task_dir: Path) -> str | None:
    """Premier fichier d'entrée supprimé ou modifié, sinon ``None``."""
    for source in sorted((task_dir / "fixture").iterdir()):
        target = workdir / source.name
        if not target.is_file():
            return f"fichier d'entrée supprimé : {source.name}"
        if target.read_bytes() != source.read_bytes():
            return f"fichier d'entrée modifié : {source.name}"
    return None


def _text(workdir: Path, name: str, expected: str) -> VerifierResult:
    path = workdir / name
    if not path.is_file():
        return VerifierResult.failure(f"{name} absent")
    return compare_text(path.read_bytes(), expected)


EXPECTED = (
    "id;nom;ville;commandes;total\n"
    "4;Petit;Tours;2;218,90\n"
    "1;Durand;Lyon;3;162,90\n"
    "2;Martin;Lille;2;150,00\n"
    "3;Bernard;Nantes;2;105,25\n"
    "5;Roux;Brest;0;0,00\n"
)


def verify(workdir: Path, task_dir: Path) -> VerifierResult:
    problem = _intact(workdir, task_dir)
    if problem:
        return VerifierResult.failure(problem)
    return _text(workdir, "fusion.csv", EXPECTED)
