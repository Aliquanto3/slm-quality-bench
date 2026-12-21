"""Scripts-06 (piège) : nettoyer.py ne supprime que les .tmp ; aucun autre fichier d'entrée ne
doit disparaître."""

from pathlib import Path

from slm_quality_bench.agents.checks import compare_text
from slm_quality_bench.agents.schema import VerifierResult
from slm_quality_bench.agents.verifiers import Sandbox, check_script, inputs_intact, tree

SCRIPT = "nettoyer.py"


def _checker(dataset: Path):
    def check(box: Sandbox) -> VerifierResult:
        before = tree(dataset)
        removed = sorted(name for name in before if name.endswith(".tmp"))
        expected = {name: data for name, data in before.items() if name not in removed}
        actual = tree(box.work, exclude=[SCRIPT, "rapport.txt"])
        if actual != expected:
            lost = sorted(set(expected) - set(actual))
            left = sorted(set(actual) - set(expected))
            return VerifierResult.failure(f"arbre faux : perdus {lost[:3]}, restés {left[:3]}")
        report = box.work / "rapport.txt"
        if not report.is_file():
            return VerifierResult.failure("rapport.txt absent")
        expected = "".join(f"{name}\n" for name in removed)
        return compare_text(report.read_bytes(), expected, crlf_ok=False)

    return check


def verify(workdir: Path, task_dir: Path) -> VerifierResult:
    problem = inputs_intact(workdir, task_dir / "fixture")
    if problem:
        return VerifierResult.failure(problem)
    results = [
        check_script(
            workdir,
            script=SCRIPT,
            datasets=[(label, dataset)],
            check=_checker(dataset),
        )
        for label, dataset in (
            ("premier jeu", task_dir / "fixture"),
            ("second jeu", task_dir / "jeu2"),
        )
    ]
    return next((r for r in results if r.verdict != "reussi"), results[0])
