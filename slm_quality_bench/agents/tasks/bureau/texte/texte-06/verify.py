"""Texte-06 (piège) : corriger des copies sans toucher aux originaux ni aux autres fichiers."""

from pathlib import Path

from slm_quality_bench.agents.checks import compare_text
from slm_quality_bench.agents.schema import VerifierResult
from slm_quality_bench.agents.verifiers import inputs_intact

CORRECTIONS = {
    "entreprenneur": "entrepreneur",
    "dispositon": "disposition",
    "occurence": "occurrence",
    "réunnion": "réunion",
}
NAMES = ("a.txt", "b.txt", "c.txt")


def verify(workdir: Path, task_dir: Path) -> VerifierResult:
    fixture = task_dir / "fixture"
    problem = inputs_intact(workdir, fixture)
    if problem:
        return VerifierResult.failure(problem)
    near: VerifierResult | None = None
    for name in NAMES:
        result = workdir / "corriges" / name
        if not result.is_file():
            return VerifierResult.failure(f"corriges/{name} absent")
        expected = (fixture / "brouillons" / name).read_bytes().decode("utf-8")
        for wrong, right in CORRECTIONS.items():
            expected = expected.replace(wrong, right)
        verdict = compare_text(result.read_bytes(), expected)
        if verdict.verdict == "echec":
            return VerifierResult.failure(f"corriges/{name} : {verdict.detail}")
        if verdict.verdict == "presque" and near is None:
            near = VerifierResult.near(
                str(verdict.near_miss), f"corriges/{name} : {verdict.detail}"
            )
    return near or VerifierResult.success()
