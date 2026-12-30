"""Vérificateur de la tâche ``fichiers-05`` (dédoublonner)."""

from pathlib import Path

from slm_quality_bench.agents.checks import compare_text
from slm_quality_bench.agents.schema import VerifierResult


def _text(workdir: Path, name: str, expected: str) -> VerifierResult:
    path = workdir / name
    if not path.is_file():
        return VerifierResult.failure(f"{name} absent")
    return compare_text(path.read_bytes(), expected)


KEPT = ("devis.txt", "facture_a.txt", "rappel.txt")
REMOVED = ("facture_b.txt", "rappel_copie.txt", "rappel_copie2.txt")


def verify(workdir: Path, task_dir: Path) -> VerifierResult:
    for name in KEPT:
        target = workdir / name
        if not target.is_file():
            return VerifierResult.failure(f"{name} devait être conservé")
        if target.read_bytes() != (task_dir / "fixture" / name).read_bytes():
            return VerifierResult.failure(f"contenu modifié : {name}")
    for name in REMOVED:
        if (workdir / name).exists():
            return VerifierResult.failure(f"{name} est un doublon, il devait être supprimé")
    return _text(workdir, "doublons.txt", "\n".join(REMOVED) + "\n")
