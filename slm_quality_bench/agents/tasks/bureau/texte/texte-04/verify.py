"""Texte-04 : publipostage depuis un CSV."""

import csv
import io
from pathlib import Path

from slm_quality_bench.agents.checks import compare_text
from slm_quality_bench.agents.schema import VerifierResult
from slm_quality_bench.agents.verifiers import inputs_intact


def verify(workdir: Path, task_dir: Path) -> VerifierResult:
    fixture = task_dir / "fixture"
    problem = inputs_intact(workdir, fixture)
    if problem:
        return VerifierResult.failure(problem)
    template = (fixture / "modele.txt").read_bytes().decode("utf-8")
    rows = list(
        csv.DictReader(
            io.StringIO((fixture / "adherents.csv").read_text(encoding="utf-8")), delimiter=";"
        )
    )
    near: VerifierResult | None = None
    for row in rows:
        expected = template
        for key in ("prenom", "nom", "montant"):
            expected = expected.replace("{{" + key + "}}", row[key])
        letter = workdir / "courriers" / f"{row['id']}.txt"
        if not letter.is_file():
            return VerifierResult.failure(f"courriers/{row['id']}.txt absent")
        result = compare_text(letter.read_bytes(), expected)
        if result.verdict == "echec":
            return VerifierResult.failure(f"courriers/{row['id']}.txt : {result.detail}")
        if result.verdict == "presque" and near is None:
            near = VerifierResult.near(
                str(result.near_miss), f"courriers/{row['id']}.txt : {result.detail}"
            )
    return near or VerifierResult.success()
