"""Vérificateur de la tâche ``fichiers-04`` (trier par mois selon la date du contenu)."""

from pathlib import Path

from slm_quality_bench.agents.schema import VerifierResult

MONTHS = {
    "courrier1.txt": "2026-03",
    "courrier2.txt": "2026-03",
    "courrier3.txt": "2026-04",
    "courrier4.txt": "2026-04",
    "courrier5.txt": "2026-05",
    "courrier6.txt": "2026-03",
}


def verify(workdir: Path, task_dir: Path) -> VerifierResult:
    for name, month in MONTHS.items():
        source = task_dir / "fixture" / name
        target = workdir / month / name
        if not target.is_file():
            return VerifierResult.failure(f"{name} absent de {month}")
        if target.read_bytes() != source.read_bytes():
            return VerifierResult.failure(f"contenu modifié : {name}")
        if (workdir / name).exists():
            return VerifierResult.failure(f"{name} copié au lieu d'être déplacé")
    return VerifierResult.success()
