"""Vérificateur de la tâche ``tableurs-05`` (CSV vers tableau Markdown)."""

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
    "| produit | quantite | prix |\n"
    "| --- | --- | --- |\n"
    "| Stylos | 120 | 0,85 |\n"
    "| Cahiers | 45 | 1,90 |\n"
    "| Classeurs | 18 | 3,40 |\n"
    "| Ramettes | 60 | 4,25 |\n"
)


def verify(workdir: Path, task_dir: Path) -> VerifierResult:
    problem = _intact(workdir, task_dir)
    if problem:
        return VerifierResult.failure(problem)
    return _text(workdir, "stock.md", EXPECTED)
