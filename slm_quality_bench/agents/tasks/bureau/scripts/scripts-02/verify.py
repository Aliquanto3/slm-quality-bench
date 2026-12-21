"""Scripts-02 : compter.ps1 (PowerShell), joué sur le jeu visible et sur un second jeu caché."""

from pathlib import Path

from slm_quality_bench.agents.checks import compare_text
from slm_quality_bench.agents.schema import VerifierResult
from slm_quality_bench.agents.verifiers import Sandbox, check_script, inputs_intact


def _expected(box: Sandbox) -> str:
    lines = []
    for path in sorted(box.work.glob("*.log"), key=lambda p: p.name):
        count = sum("ERREUR" in line for line in path.read_text(encoding="utf-8").splitlines())
        lines.append(f"{path.name}: {count}")
    return "\n".join(lines) + "\n"


def _check(box: Sandbox) -> VerifierResult:
    result = box.work / "erreurs.txt"
    if not result.is_file():
        return VerifierResult.failure("erreurs.txt absent")
    return compare_text(result.read_bytes(), _expected(box), crlf_ok=False)


def verify(workdir: Path, task_dir: Path) -> VerifierResult:
    problem = inputs_intact(workdir, task_dir / "fixture")
    if problem:
        return VerifierResult.failure(problem)
    return check_script(
        workdir,
        script="compter.ps1",
        kind="powershell",
        datasets=[("premier jeu", task_dir / "fixture"), ("second jeu", task_dir / "jeu2")],
        check=_check,
    )
