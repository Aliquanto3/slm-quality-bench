"""code-n3-02 : tests cachés et tests existants rejoués par le vérificateur commun
(``agents/code_verifier.py``, fiche § 5 « Code »)."""

from pathlib import Path

from slm_quality_bench.agents.code_verifier import verify_code_task
from slm_quality_bench.agents.schema import VerifierResult


def verify(workdir: Path, task_dir: Path) -> VerifierResult:
    return verify_code_task(workdir, task_dir)
