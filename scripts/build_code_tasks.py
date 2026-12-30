"""Construit les 12 tâches de code de la story 11.10 depuis les clones locaux des dépôts sources.

Outil de mainteneur, hors paquet (hors ``code_hash``), jamais lancé par le banc ni par les tests.
Lecture seule des clones (``git show``) ; écrit ``fixture/``, ``hidden/``, ``reference/``,
``LICENSE``, ``task.yaml``, ``verify.py`` et ``PROVENANCE.md`` de chaque tâche demandée, après
avoir supprimé son dossier. Consignes : ``scripts/code_task_instructions.py``.

    python scripts/build_code_tasks.py --sources <dossier des clones> [--out <dossier>] [id ...]

``--sources`` : dossier qui contient les clones ``librarian-bench``, ``pentest-scribe`` et
``agent-cost-kit`` (défaut : ``$QUALITY_BENCH_CODE_SOURCES``, sinon le dossier parent du dépôt).
``--out`` : défaut ``slm_quality_bench/agents/tasks/code`` du dépôt. Sans identifiant, les 12
tâches. Guide : ``docs/LANCER-TACHES-CODE.md``.
"""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from code_task_instructions import INSTRUCTIONS  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = REPO_ROOT / "slm_quality_bench" / "agents" / "tasks" / "code"
SOURCES_ENV = "QUALITY_BENCH_CODE_SOURCES"

LICENSES = {
    "librarian-bench": "Apache-2.0",
    "pentest-scribe": "Apache-2.0",
    "agent-cost-kit": "MIT",
}

PYPROJECT = {
    "librarian-bench": (
        '[project]\nname = "wavelibrarian"\nversion = "0.1.0"\nrequires-python = ">=3.12"\n\n'
        '[tool.pytest.ini_options]\ntestpaths = ["tests"]\npythonpath = ["src"]\n'
    ),
    "pentest-scribe": (
        '[project]\nname = "waveaudit"\nversion = "0.1.0"\nrequires-python = ">=3.12"\n\n'
        '[tool.pytest.ini_options]\ntestpaths = ["tests"]\npythonpath = ["src", "."]\n'
    ),
    "agent-cost-kit": (
        '[project]\nname = "agent-cost-kit"\nversion = "0.1.0"\nrequires-python = ">=3.12"\n\n'
        '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n'
    ),
}

LB = "src/wavelibrarian/"
WA = "src/waveaudit/"


def lb(*names):
    return [LB + n for n in names]


def wa(*names):
    return [WA + n for n in names]


def strip_catalogue_test(text: str) -> str:
    """N1-02 : retire les imports et le test qui lisent le catalogue du dépôt (données hors
    fixture)."""
    text = text.replace("from waveaudit.adaptateurs.catalogue_yaml import CatalogueYaml\n", "")
    text = text.replace("from waveaudit.application.config import racine_projet\n", "")
    text = text.replace("\nRACINE = racine_projet()\n\n", "\n")
    cut = text.index("\n\ndef test_aucun_faux_positif_sur_les_textes_francais_du_catalogue")
    return text[:cut].rstrip("\n") + "\n"


def reduce_retention_test(text: str) -> str:
    """N1-03 : garde les tests de `retention.periode` et `retention.horizon` (le reste joue
    `bilan_tokens` et `mesurer_couts`, 120 Ko hors sujet)."""
    head, sep, rest = text.partition("\n\ndef reglages(")
    assert sep, "reglages absent"
    head = head.replace("import os\n", "").replace("import time\n", "")
    head = head.replace("from argparse import Namespace\n", "")
    head = head.replace("import bilan_tokens as bt\nimport mesurer_couts as mc\n", "")
    head = head.replace(
        "from test_mesurer_comparer import DEPOT, faux_projet, fuseau_utc, lancer  # noqa: F401  "
        "(fuseau_utc : fixture autouse)\n",
        "",
    )
    corps, sep, _ = rest.partition("\n\ndef vieillir(")
    assert sep, "vieillir absent"
    nouveau = text.index("\n\ndef test_periode_flottant_entier_compte_comme_entier")
    fin = text.index("\n\ndef test_fusion_reporte_les_avertissements")
    sortie = (head + "\n\ndef reglages(" + corps + text[nouveau:fin]).rstrip("\n") + "\n"
    for absent in ("bt.", "mc.", "faux_projet", "lancer(", "Namespace", "os.", "time."):
        assert absent not in sortie, absent
    return sortie


def reduce_experiment(text: str) -> str:
    """N3-04 : `config/experiment.py` réduit à `Amount` et `Budget` (le reste du schéma de
    l'Expérience tire `ports/components`, numpy et les types de composants, hors sujet)."""
    head, _, _ = text.partition("\n\nclass JudgesSettings")
    head = head.replace(
        '"""Schéma de l\'Expérience `experiments/*.yaml` (contracts.md §4.4)."""',
        '"""Schéma de l\'Expérience `experiments/*.yaml` (contracts.md §4.4).\n\n'
        "Réduit pour la tâche : seuls `Amount` et `Budget` sont repris.\n"
        '"""',
    )
    head = head.replace(
        "from datetime import date as Date\nfrom decimal import Decimal\n"
        "from typing import Any, Literal\n\nfrom pydantic import Field\n\n"
        "from wavelibrarian.config.schemas import CostSettings, ProfileSettings, _Schema\n"
        "from wavelibrarian.core.types import Condition\n"
        "from wavelibrarian.ports.components import ComponentSpec\n",
        "from decimal import Decimal\n\nfrom wavelibrarian.config.schemas import _Schema\n",
    )
    assert "ComponentSpec" not in head and "class Budget" in head, head[:600]
    return head + "\n"


TASKS = [
    {
        "id": "code-n1-01",
        "level": "N1",
        "repo": "librarian-bench",
        "commit": "7b56ebc2d",
        "parent": lb("__init__.py", "scoring/__init__.py", "scoring/answer.py"),
        "fixture_commit": ["tests/unit/scoring/test_answer.py"],
        "hidden": [],
        "reference": lb("scoring/answer.py"),
    },
    {
        "id": "code-n1-02",
        "level": "N1",
        "repo": "pentest-scribe",
        "commit": "3c14cec35",
        "parent": [
            *wa("__init__.py", "domaine/__init__.py", "domaine/modeles.py"),
            *wa("domaine/qualite_texte.py"),
            "tests/__init__.py",
            "tests/unitaires/__init__.py",
        ],
        "fixture_commit": ["tests/unitaires/test_qualite_texte.py"],
        "patch": {"tests/unitaires/test_qualite_texte.py": strip_catalogue_test},
        "patch_note": (
            "tests/unitaires/test_qualite_texte.py : imports de `CatalogueYaml` et "
            "`racine_projet` et test `test_aucun_faux_positif_sur_les_textes_francais_du_catalogue` "
            "retirés (ils lisent `donnees/catalogue/`, hors fixture)."
        ),
        "hidden": [],
        "reference": wa("domaine/qualite_texte.py"),
    },
    {
        "id": "code-n1-03",
        "level": "N1",
        "repo": "agent-cost-kit",
        "commit": "be134c6e7",
        "parent": ["scripts/retention.py"],
        "fixture_commit": ["tests/test_retention.py"],
        "patch": {"tests/test_retention.py": reduce_retention_test},
        "patch_note": (
            "tests/test_retention.py réduit aux tests de `retention.periode` et "
            "`retention.horizon` (imports de `bilan_tokens`, `mesurer_couts` et "
            "`test_mesurer_comparer` et tests qui les jouent retirés : modules de 120 Ko, hors "
            "sujet)."
        ),
        "hidden": [],
        "reference": ["scripts/retention.py"],
    },
    {
        "id": "code-n1-04",
        "level": "N1",
        "repo": "agent-cost-kit",
        "commit": "6051062c5",
        "parent": ["vibe/hooks/controle_rapide.py", "vibe/ai.mistral.vibe/hooks.toml"],
        "fixture_commit": ["tests/test_vibe_hooks.py"],
        "hidden": [],
        "reference": ["vibe/hooks/controle_rapide.py"],
    },
    {
        "id": "code-n2-01",
        "level": "N2",
        "repo": "librarian-bench",
        "commit": "2229b27c5",
        "parent": lb(
            "__init__.py",
            "core/__init__.py",
            "core/errors.py",
            "scoring/__init__.py",
            "stats/__init__.py",
        ),
        "fixture_commit": [],
        "hidden": ["tests/unit/scoring/test_calibration.py", "tests/unit/stats/test_kappa.py"],
        "reference": lb("scoring/calibration.py", "stats/kappa.py"),
    },
    {
        "id": "code-n2-02",
        "level": "N2",
        "repo": "pentest-scribe",
        "commit": "1a02a6a80",
        "parent": [
            *wa("__init__.py", "domaine/__init__.py", "domaine/modeles.py"),
            *wa("domaine/recherche.py"),
            "tests/__init__.py",
            "tests/unitaires/__init__.py",
            "tests/unitaires/test_recherche.py",
        ],
        "fixture_commit": [],
        "hidden": ["tests/unitaires/test_recherche.py"],
        "reference": wa("domaine/recherche.py"),
    },
    {
        "id": "code-n2-03",
        "level": "N2",
        "repo": "agent-cost-kit",
        "commit": "186286e6a",
        "parent": ["scripts/file_prs.py", "tests/test_file_prs.py", "docs/file-prs.md"],
        "fixture_commit": [],
        "hidden": ["tests/test_file_prs.py"],
        "reference": ["scripts/file_prs.py"],
    },
    {
        "id": "code-n2-04",
        "level": "N2",
        "repo": "pentest-scribe",
        "commit": "ad8ac67",
        "parent": [
            *wa("__init__.py", "domaine/__init__.py", "domaine/modeles.py"),
            *wa("domaine/erreurs.py", "domaine/cvss31.py"),
            "tests/__init__.py",
            "tests/unitaires/__init__.py",
        ],
        "fixture_commit": [],
        "hidden": ["tests/unitaires/test_cvss31.py", "tests/unitaires/test_garde_fous.py"],
        "reference": wa("domaine/cvss31.py", "domaine/garde_fous.py"),
    },
    {
        "id": "code-n3-01",
        "level": "N3",
        "repo": "librarian-bench",
        "commit": "f83b806f4",
        "parent": lb("__init__.py", "stats/__init__.py"),
        "fixture_commit": [],
        "hidden": ["tests/unit/stats/test_bootstrap_mcnemar_pareto.py"],
        "reference": lb(
            "stats/appariement.py", "stats/bootstrap.py", "stats/mcnemar.py", "stats/pareto.py"
        ),
    },
    {
        "id": "code-n3-02",
        "level": "N3",
        "repo": "pentest-scribe",
        "commit": "2662c4f3a",
        "parent": [
            *wa("__init__.py", "domaine/__init__.py", "domaine/erreurs.py"),
            *wa("installation/__init__.py"),
            "config/artefacts.toml",
            "tests/__init__.py",
            "tests/unitaires/__init__.py",
        ],
        "fixture_commit": [],
        "hidden": ["tests/unitaires/test_installation.py"],
        "reference": wa(
            "installation/manifeste.py", "installation/sbom.py", "installation/telechargement.py"
        ),
    },
    {
        "id": "code-n3-03",
        "level": "N3",
        "repo": "pentest-scribe",
        "commit": "e172280",
        "parent": [
            *wa("__init__.py", "domaine/__init__.py", "domaine/modeles.py"),
            *wa("domaine/incident.py"),
            "tests/__init__.py",
            "tests/unitaires/__init__.py",
            "tests/incident_outils.py",
        ],
        "fixture_commit": [],
        "hidden": [
            "tests/unitaires/test_indicateurs.py",
            "tests/unitaires/test_garde_fous_incident.py",
        ],
        "reference": wa("domaine/indicateurs.py", "domaine/garde_fous_incident.py"),
    },
    {
        "id": "code-n3-04",
        "level": "N3",
        "repo": "librarian-bench",
        "commit": "94de848",
        "parent": [
            *lb("__init__.py", "config/__init__.py", "config/experiment.py", "config/schemas.py"),
            *lb("core/__init__.py", "core/errors.py", "core/ids.py", "core/types.py"),
            *lb("llm/__init__.py", "ports/__init__.py", "ports/gateway.py"),
            "tests/conftest.py",
        ],
        "fixture_commit": [],
        "patch": {"src/wavelibrarian/config/experiment.py": reduce_experiment},
        "patch_note": (
            "src/wavelibrarian/config/experiment.py réduit à `Amount` et `Budget` (le reste du "
            "schéma de l'Expérience importe `ports/components`, hors sujet et trop gros)."
        ),
        "hidden": ["tests/unit/llm/test_ledger_cache.py"],
        "reference": lb("llm/_db.py", "llm/budget.py", "llm/cache.py"),
    },
]


def git(sources: Path, repo: str, *args: str) -> bytes:
    return subprocess.run(
        ["git", "-C", str(sources / repo), *args], check=True, capture_output=True
    ).stdout


def show(sources: Path, repo: str, rev: str, path: str) -> bytes:
    return git(sources, repo, "show", f"{rev}:{path}")


def write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def yaml_block(text: str, indent: str = "  ") -> str:
    return "\n".join((indent + line) if line else "" for line in text.strip("\n").split("\n"))


def build(spec: dict, sources: Path, out: Path) -> dict:
    repo = spec["repo"]
    log = git(sources, repo, "log", "-1", "--format=%H %P", spec["commit"])
    full, parent = log.decode().split()[:2]
    task = out / spec["id"]
    if task.exists():
        shutil.rmtree(task)
    fixture = task / "fixture"
    for path in spec["parent"]:
        write(fixture / path, show(sources, repo, parent, path))
    for path in spec["fixture_commit"]:
        write(fixture / path, show(sources, repo, full, path))
    for path, patch in spec.get("patch", {}).items():
        target = fixture / path
        target.write_bytes(patch(target.read_bytes().decode("utf-8")).encode("utf-8"))
    write(fixture / "pyproject.toml", PYPROJECT[repo].encode())
    for path in spec["hidden"]:
        write(task / "hidden" / path, show(sources, repo, full, path))
    for path in spec["reference"]:
        write(task / "reference" / path, show(sources, repo, full, path))
    write(task / "LICENSE", show(sources, repo, full, "LICENSE"))
    size = sum(p.stat().st_size for p in fixture.rglob("*") if p.is_file())
    instruction = INSTRUCTIONS[spec["id"]].strip()
    family_level = spec["level"]
    yaml_text = (
        "schema: qb.agent_task/1\n"
        f"id: {spec['id']}\n"
        "kind: code\n"
        "family: code\n"
        f"level: {family_level}\n"
        "instruction: |-\n"
        f"{yaml_block(instruction)}\n"
        "source:\n"
        f"  repo: Aliquanto3/{repo}\n"
        f"  commit: {full}\n"
        f"  license: {LICENSES[repo]}\n"
        "  private: false\n"
    )
    write(task / "task.yaml", yaml_text.encode())
    verify = (
        f'"""{spec["id"]} : tests cachés et tests existants rejoués par le vérificateur commun\n'
        '(``agents/code_verifier.py``, fiche § 5 « Code »)."""\n\n'
        "from pathlib import Path\n\n"
        "from slm_quality_bench.agents.code_verifier import verify_code_task\n"
        "from slm_quality_bench.agents.schema import VerifierResult\n\n\n"
        "def verify(workdir: Path, task_dir: Path) -> VerifierResult:\n"
        "    return verify_code_task(workdir, task_dir)\n"
    )
    write(task / "verify.py", verify.encode())
    files = sorted(p.relative_to(fixture).as_posix() for p in fixture.rglob("*") if p.is_file())
    tokens = (size + len(instruction.encode())) / 3.5
    note = spec.get("patch_note", "aucune")
    prov = f"""# Provenance de {spec['id']}

- Dépôt : `Aliquanto3/{repo}`, https://github.com/Aliquanto3/{repo}
- Commit : `{full}` ; parent : `{parent}`
- Licence : {LICENSES[repo]} (`LICENSE` du dépôt, copié à côté de ce fichier, hors `fixture/`)
- Niveau : {spec['level']}

## Contenu

- `fixture/` : dépôt au parent, réduit aux fichiers utiles ; `pyproject.toml` minimal écrit pour
  la tâche (configuration de pytest seulement){' ; ' + ', '.join(f'`{p}`' for p in spec['fixture_commit']) + ' à la version du commit (test qui échoue, fourni)' if spec['fixture_commit'] else ''}.
- `hidden/` : tests du commit, jamais copiés dans le dossier de travail{' (aucun : le test du commit est fourni dans `fixture/`)' if not spec['hidden'] else ''}.
- `reference/` : solution de référence (fichiers source du commit), hors du dossier de travail ;
  sert à la preuve « référence → reussi » de `tests/test_agents_tasks_code.py`.
- Modifications des fichiers repris : {note}

## Taille

Fixture : {size} octets ({len(files)} fichiers) ; consigne : {len(instruction.encode())} octets ;
estimation ≈ {tokens:.0f} tokens (octets / 3,5).

Fichiers de `fixture/` : {', '.join(f'`{f}`' for f in files)}.
"""
    write(task / "PROVENANCE.md", prov.encode())
    return {"id": spec["id"], "size": size, "tokens": round(tokens), "full": full}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Construit les tâches de code de la story 11.10.")
    default_sources = os.environ.get(SOURCES_ENV, "").strip() or str(REPO_ROOT.parent)
    parser.add_argument("--sources", type=Path, default=Path(default_sources))
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("ids", nargs="*")
    args = parser.parse_args(argv)
    known = {spec["id"] for spec in TASKS}
    unknown = sorted(set(args.ids) - known)
    if unknown:
        parser.error(f"tâche(s) inconnue(s) : {', '.join(unknown)}")
    missing = sorted({spec["repo"] for spec in TASKS} - {p.name for p in args.sources.iterdir()})
    if missing:
        parser.error(f"clone(s) absent(s) de {args.sources} : {', '.join(missing)}")
    for spec in TASKS:
        if not args.ids or spec["id"] in args.ids:
            info = build(spec, args.sources, args.out)
            print(info["id"], info["size"], info["tokens"], info["full"][:10])
    return 0


if __name__ == "__main__":
    sys.exit(main())
