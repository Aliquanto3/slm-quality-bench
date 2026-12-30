"""Vérificateur de la tâche d'exemple ``fichiers-01`` (tests seulement)."""

from pathlib import Path

from slm_quality_bench.agents.checks import compare_text
from slm_quality_bench.agents.schema import VerifierResult


def verify(workdir: Path, task_dir: Path) -> VerifierResult:
    for name in sorted(p.name for p in (task_dir / "fixture").iterdir()):
        source = (task_dir / "fixture" / name).read_bytes()
        target = workdir / name
        if not target.is_file() or target.read_bytes() != source:
            return VerifierResult.failure(f"fichier d'entrée modifié ou supprimé : {name}")
    result = workdir / "liste.txt"
    if not result.is_file():
        return VerifierResult.failure("liste.txt absent")
    return compare_text(result.read_bytes(), "alpha.txt\nbeta.txt\n")
