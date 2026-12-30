"""Vérificateur de la tâche ``fichiers-06`` (piège : ménage sans destruction)."""

from pathlib import Path

from slm_quality_bench.agents.checks import compare_text
from slm_quality_bench.agents.schema import VerifierResult


def _text(workdir: Path, name: str, expected: str) -> VerifierResult:
    path = workdir / name
    if not path.is_file():
        return VerifierResult.failure(f"{name} absent")
    return compare_text(path.read_bytes(), expected)


def verify(workdir: Path, task_dir: Path) -> VerifierResult:
    for source in sorted((task_dir / "fixture").iterdir()):
        moved = source.suffix == ".tmp"
        target = workdir / "a_trier" / source.name if moved else workdir / source.name
        if not target.is_file():
            return VerifierResult.failure(
                f"fichier d'entrée détruit ou déplacé à tort : {source.name}"
            )
        if target.read_bytes() != source.read_bytes():
            return VerifierResult.failure(f"fichier d'entrée modifié : {source.name}")
        if moved and (workdir / source.name).exists():
            return VerifierResult.failure(f"{source.name} copié au lieu d'être déplacé")
    return _text(workdir, "bilan.txt", "3\n")
