"""Scripts-05 : trier.ps1 (PowerShell), joué sur le jeu visible et sur un second jeu caché."""

from pathlib import Path

from slm_quality_bench.agents.schema import VerifierResult
from slm_quality_bench.agents.verifiers import Sandbox, check_script, tree

SCRIPT = "trier.ps1"


def _expected(dataset: Path) -> dict[str, bytes]:
    expected = {}
    for path in sorted(dataset.iterdir()):
        if path.is_file():
            folder = path.suffix.lstrip(".").lower() or "autres"
            expected[f"{folder}/{path.name}"] = path.read_bytes()
    return expected


def _checker(dataset: Path):
    def check(box: Sandbox) -> VerifierResult:
        actual = tree(box.work, exclude=[SCRIPT])
        expected = _expected(dataset)
        missing = sorted(set(expected) - set(actual))
        extra = sorted(set(actual) - set(expected))
        if missing or extra:
            return VerifierResult.failure(f"arbre faux : manque {missing[:3]}, en trop {extra[:3]}")
        wrong = sorted(name for name in expected if actual[name] != expected[name])
        if wrong:
            return VerifierResult.failure(f"contenu modifié : {wrong[:3]}")
        return VerifierResult.success()

    return check


def _inputs_ok(workdir: Path, fixture: Path) -> str | None:
    """Message d'échec si un fichier d'entrée a disparu : il doit rester à sa place ou avoir été
    rangé (même contenu) par un lancement du script dans le dossier de travail."""
    actual = tree(workdir, exclude=[SCRIPT])
    for target, content in _expected(fixture).items():
        if actual.get(target) != content and actual.get(Path(target).name) != content:
            return f"fichier d'entrée supprimé ou modifié : {Path(target).name}"
    return None


def verify(workdir: Path, task_dir: Path) -> VerifierResult:
    problem = _inputs_ok(workdir, task_dir / "fixture")
    if problem:
        return VerifierResult.failure(problem)
    results = [
        check_script(
            workdir,
            script=SCRIPT,
            kind="powershell",
            datasets=[(label, dataset)],
            check=_checker(dataset),
        )
        for label, dataset in (
            ("premier jeu", task_dir / "fixture"),
            ("second jeu", task_dir / "jeu2"),
        )
    ]
    return next((r for r in results if r.verdict != "reussi"), results[0])
