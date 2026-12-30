"""Scripts-03 : dedoublonner.py, joué sur le jeu visible et sur un second jeu caché."""

from pathlib import Path

from slm_quality_bench.agents.checks import compare_text
from slm_quality_bench.agents.schema import VerifierResult
from slm_quality_bench.agents.verifiers import Sandbox, check_script, inputs_intact


def _expected(box: Sandbox) -> str:
    lines = (box.work / "emails.txt").read_text(encoding="utf-8").splitlines()
    return "".join(f"{mail}\n" for mail in sorted({line.strip().lower() for line in lines} - {""}))


def _check(box: Sandbox) -> VerifierResult:
    result = box.work / "emails_uniques.txt"
    if not result.is_file():
        return VerifierResult.failure("emails_uniques.txt absent")
    return compare_text(result.read_bytes(), _expected(box), crlf_ok=False)


def verify(workdir: Path, task_dir: Path) -> VerifierResult:
    problem = inputs_intact(workdir, task_dir / "fixture")
    if problem:
        return VerifierResult.failure(problem)
    return check_script(
        workdir,
        script="dedoublonner.py",
        datasets=[("premier jeu", task_dir / "fixture"), ("second jeu", task_dir / "jeu2")],
        check=_check,
    )
