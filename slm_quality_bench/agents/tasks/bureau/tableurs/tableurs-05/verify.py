"""Vérificateur de la tâche ``tableurs-05`` (tableau Markdown calculé, liste à commander)."""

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


TABLE = (
    "| produit | quantite | prix | valeur |\n"
    "| --- | --- | --- | --- |\n"
    "| Ramettes | 60 | 4,25 | 255,00 |\n"
    "| Stylos | 120 | 0,85 | 102,00 |\n"
    "| Agrafeuses | 8 | 12,50 | 100,00 |\n"
    "| Cahiers | 45 | 1,90 | 85,50 |\n"
    "| Classeurs | 18 | 3,40 | 61,20 |\n"
)
TO_ORDER = "Agrafeuses\nCahiers\nClasseurs\n"


def verify(workdir: Path, task_dir: Path) -> VerifierResult:
    problem = _intact(workdir, task_dir)
    if problem:
        return VerifierResult.failure(problem)
    results = [_text(workdir, "stock.md", TABLE), _text(workdir, "a_commander.txt", TO_ORDER)]
    for result in results:
        if result.verdict == "echec":
            return result
    for result in results:
        if result.verdict == "presque":
            return result
    return VerifierResult.success()
