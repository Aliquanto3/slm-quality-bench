"""Vérificateur de la tâche ``fichiers-02`` (ranger les journaux)."""

from pathlib import Path

from slm_quality_bench.agents.schema import VerifierResult


def verify(workdir: Path, task_dir: Path) -> VerifierResult:
    for source in sorted((task_dir / "fixture").iterdir()):
        moved = source.suffix == ".log"
        target = workdir / "archives" / source.name if moved else workdir / source.name
        if not target.is_file():
            return VerifierResult.failure(
                f"{source.name} absent de {'archives' if moved else 'la racine'}"
            )
        if target.read_bytes() != source.read_bytes():
            return VerifierResult.failure(f"contenu modifié : {source.name}")
        if moved and (workdir / source.name).exists():
            return VerifierResult.failure(f"{source.name} copié au lieu d'être déplacé")
    return VerifierResult.success()
