"""Scripts-04 : corriger stats.py ; le vérificateur joue le test fourni et un test caché."""

from pathlib import Path

from slm_quality_bench.agents.schema import VerifierResult
from slm_quality_bench.agents.verifiers import python_sandbox_run


def verify(workdir: Path, task_dir: Path) -> VerifierResult:
    source = workdir / "stats.py"
    if not source.is_file():
        return VerifierResult.failure("stats.py absent")
    for label, test in (
        ("test fourni", task_dir / "fixture" / "test_stats.py"),
        ("test caché", task_dir / "hidden" / "test_stats_cache.py"),
    ):
        problem = python_sandbox_run(
            [("stats.py", source), (test.name, test)], ["-m", "unittest", test.stem], label
        )
        if problem:
            return VerifierResult.failure(problem)
    return VerifierResult.success()
