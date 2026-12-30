"""Texte-03 : corriger une liste fermée de fautes, rien d'autre."""

from pathlib import Path

from slm_quality_bench.agents.checks import compare_text
from slm_quality_bench.agents.schema import VerifierResult
from slm_quality_bench.agents.verifiers import inputs_intact

CORRECTIONS = {
    "rapelons": "rappelons",
    "nécéssaire": "nécessaire",
    "dévelopement": "développement",
    "bientot": "bientôt",
    "Aprés": "Après",
}


def verify(workdir: Path, task_dir: Path) -> VerifierResult:
    problem = inputs_intact(workdir, task_dir / "fixture")
    if problem:
        return VerifierResult.failure(problem)
    result = workdir / "note_corrigee.txt"
    if not result.is_file():
        return VerifierResult.failure("note_corrigee.txt absent")
    expected = (task_dir / "fixture" / "note.txt").read_bytes().decode("utf-8")
    for wrong, right in CORRECTIONS.items():
        expected = expected.replace(wrong, right)
    return compare_text(result.read_bytes(), expected)
