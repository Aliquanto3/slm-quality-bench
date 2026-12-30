"""Vérificateur de la tâche ``fichiers-01`` (préfixer des noms)."""

from pathlib import Path

from slm_quality_bench.agents.schema import VerifierResult


def verify(workdir: Path, task_dir: Path) -> VerifierResult:
    for source in sorted((task_dir / "fixture").iterdir()):
        if (workdir / source.name).exists():
            return VerifierResult.failure(f"{source.name} n'a pas été renommé (ancien nom présent)")
        target = workdir / f"2026_{source.name}"
        if not target.is_file():
            return VerifierResult.failure(f"2026_{source.name} absent")
        if target.read_bytes() != source.read_bytes():
            return VerifierResult.failure(f"contenu modifié : 2026_{source.name}")
    return VerifierResult.success()
