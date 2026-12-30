"""Tâches de code (11.10) : registre, provenance, taille des fixtures et vérificateur commun
(``agents/code_verifier.py``), joué sur des tâches synthétiques et sur les 12 tâches réelles
(fixture intacte → ``echec``, fixture + solution de référence → ``reussi``)."""

import importlib.util
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from slm_quality_bench.agents import code_verifier
from slm_quality_bench.agents.code_verifier import (
    CODE_PYTHON_ENV,
    DEFAULT_CODE_PYTHON,
    REQUIRED_IMPORTS,
    SHARED_MODULES,
    CodeEnvironmentError,
    check_code_environment,
    code_python,
    is_protected,
    requirements_hash,
    verify_code_task,
)
from slm_quality_bench.agents.tasks import TASKS_ROOT, Task, discover_tasks

IDS = [f"code-n{level}-0{n}" for level in (1, 2, 3) for n in (1, 2, 3, 4)]
SOURCES = {
    "code-n1-01": ("librarian-bench", "7b56ebc2d"),
    "code-n1-02": ("pentest-scribe", "3c14cec35"),
    "code-n1-03": ("agent-cost-kit", "be134c6e7"),
    "code-n1-04": ("agent-cost-kit", "6051062c5"),
    "code-n2-01": ("librarian-bench", "2229b27c5"),
    "code-n2-02": ("pentest-scribe", "1a02a6a80"),
    "code-n2-03": ("agent-cost-kit", "186286e6a"),
    "code-n2-04": ("pentest-scribe", "ad8ac6740"),
    "code-n3-01": ("librarian-bench", "f83b806f4"),
    "code-n3-02": ("pentest-scribe", "2662c4f3a"),
    "code-n3-03": ("pentest-scribe", "e172280bf"),
    "code-n3-04": ("librarian-bench", "94de848f0"),
}
LICENSES = {
    "librarian-bench": "Apache-2.0",
    "pentest-scribe": "Apache-2.0",
    "agent-cost-kit": "MIT",
}
# Fichiers de fixture + consigne : tenir largement dans 16 384 tokens avec l'invite d'un harnais
# (≈ 6 500 tokens de fichiers au plus, octets / 3,5).
FIXTURE_MAX_BYTES = 23_000
# Le test fourni (N1) qui échoue au parent.
N1_FAILING_TEST = {
    "code-n1-01": "tests/unit/scoring/test_answer.py",
    "code-n1-02": "tests/unitaires/test_qualite_texte.py",
    "code-n1-03": "tests/test_retention.py",
    "code-n1-04": "tests/test_vibe_hooks.py",
}
# Modules exigés des tâches dans l'environnement partagé (requirements-code-env.txt).
BASE_MODULES = ("pytest", "yaml", "numpy", "scipy", "pydantic")
EXTRA_MODULES = {"code-n2-04": ("cvss",), "code-n3-02": ("httpx",)}


@pytest.fixture(scope="module")
def tasks() -> dict[str, Task]:
    found = discover_tasks(TASKS_ROOT, private_root=TASKS_ROOT / "inexistant", kind="code")
    return {task.id: task for task in found}


# --- Registre et provenance -----------------------------------------------------------------


def test_douze_taches_quatre_par_niveau(tasks):
    assert sorted(tasks) == IDS
    for task in tasks.values():
        assert (task.kind, task.family, task.timeout_s, task.trap) == ("code", "code", 1200, False)
        assert task.level == f"N{task.id[6]}"
    assert [task.level for task in tasks.values()].count("N2") == 4


@pytest.mark.parametrize("task_id", IDS)
def test_source_complete_et_provenance(tasks, task_id):
    task = tasks[task_id]
    repo, short = SOURCES[task_id]
    assert task.source == {
        "repo": f"Aliquanto3/{repo}",
        "commit": task.source["commit"],
        "license": LICENSES[repo],
        "private": False,
    }
    commit = task.source["commit"]
    assert re.fullmatch(r"[0-9a-f]{40}", commit) and commit.startswith(short)
    provenance = (task.directory / "PROVENANCE.md").read_text(encoding="utf-8")
    assert f"https://github.com/Aliquanto3/{repo}" in provenance
    assert f"`{commit}`" in provenance
    assert re.search(r"parent : `[0-9a-f]{40}`", provenance)
    license_text = (task.directory / "LICENSE").read_text(encoding="utf-8")
    assert ("Apache License" if LICENSES[repo] == "Apache-2.0" else "MIT License") in license_text


@pytest.mark.parametrize("task_id", IDS)
def test_dossier_de_tache_conforme(tasks, task_id):
    task = tasks[task_id]
    directory = task.directory
    assert (directory / "verify.py").read_text(encoding="utf-8").count("verify_code_task") == 2
    files = [p for p in task.fixture_dir.rglob("*") if p.is_file()]
    size = sum(p.stat().st_size for p in files)
    assert size <= FIXTURE_MAX_BYTES, f"{task_id} : fixture de {size} octets"
    assert f"Fixture : {size} octets" in (directory / "PROVENANCE.md").read_text("utf-8")
    for path in directory.rglob("*"):
        relative = path.relative_to(directory).as_posix()
        assert "__pycache__" not in relative and not relative.endswith(".pyc"), relative
        assert not relative.startswith(("fixture/data/", "data/")), relative
    assert (task.fixture_dir / "pyproject.toml").is_file()
    reference = [
        p.relative_to(directory / "reference") for p in (directory / "reference").rglob("*")
    ]
    assert reference, f"{task_id} : solution de référence absente"
    for relative in reference:
        if (directory / "reference" / relative).is_file():
            twin = task.fixture_dir / relative
            assert (
                not twin.is_file()
                or twin.read_bytes() != (directory / "reference" / relative).read_bytes()
            ), f"{task_id} : {relative} identique à la fixture"
    hidden = directory / "hidden"
    if task.level == "N1":
        assert not hidden.exists(), "N1 : le test qui échoue est fourni dans fixture/"
        assert N1_FAILING_TEST[task_id] in task.instruction
    else:
        assert any(hidden.rglob("test_*.py")), f"{task_id} : aucun test caché"


def _contents(root: Path) -> dict[str, bytes]:
    if not root.is_dir():
        return {}
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_aucune_tache_ne_contient_la_solution_d_une_autre_du_meme_depot(tasks):
    """Deux tâches tirées du même dépôt ne partagent aucun fichier source touché : un fichier de
    ``reference/`` d'une tâche n'apparaît ni dans ``fixture/`` ni dans ``reference/`` d'une autre
    tâche du même dépôt, ni par son chemin relatif ni par son contenu (revue 11.10, passe 1)."""
    repos = {task_id: task.source["repo"] for task_id, task in tasks.items()}
    assert len(set(repos.values())) == 3
    shared = []
    for a, task_a in tasks.items():
        for relative, data in _contents(task_a.directory / "reference").items():
            for b, task_b in tasks.items():
                if a == b or repos[a] != repos[b]:
                    continue
                for part in ("fixture", "reference"):
                    other = _contents(task_b.directory / part)
                    if relative in other or data in other.values():
                        shared.append(f"{a} reference/{relative} -> {b} {part}/")
    assert shared == []


def test_regle_de_partage_detecte_une_solution_dans_une_autre_fixture(tmp_path):
    """La règle ci-dessus attrape bien le cas de la passe 1 (``code-n1-03`` dont la fixture
    contenait la solution de ``code-n2-01``) : même chemin, même contenu."""
    write(tmp_path / "a" / "reference" / "src" / "m.py", MOD_OK)
    write(tmp_path / "b" / "fixture" / "src" / "m.py", MOD_OK)
    write(tmp_path / "c" / "fixture" / "lib" / "copie.py", MOD_OK)
    reference = _contents(tmp_path / "a" / "reference")
    for other in ("b", "c"):
        fixture = _contents(tmp_path / other / "fixture")
        assert any(r in fixture or d in fixture.values() for r, d in reference.items()), other


def test_consignes_en_francais_sans_nom_de_test_cache(tasks):
    for task in tasks.values():
        assert "critères" in task.instruction.lower() or task.level == "N1", task.id
        for test in (task.directory / "hidden").rglob("test_*.py"):
            names = re.findall(r"^def (test_\w+)", test.read_text("utf-8"), flags=re.MULTILINE)
            leaked = [name for name in names if name in task.instruction]
            assert not leaked, f"{task.id} : la consigne nomme un test caché {leaked}"


def test_fichiers_proteges():
    assert is_protected("pyproject.toml") and is_protected("pytest.ini")
    assert is_protected("tests/conftest.py") and is_protected("tests/unitaires/__init__.py")
    assert is_protected("tests/incident_outils.py") and is_protected("pkg/test_mod.py")
    assert is_protected("src/pkg/conftest.py")
    assert not is_protected("src/pkg/pyproject.toml")  # seule la racine porte la configuration
    assert not is_protected("src/pkg/mod.py") and not is_protected("scripts/file_prs.py")
    assert not is_protected("docs/test.md") and not is_protected("src/pkg/testing.py")


# --- Vérificateur commun sur une tâche synthétique ------------------------------------------

MOD_OK = "def double(x):\n    return 2 * x\n"
MOD_KO = "def double(x):\n    return x\n"
TEST_FOURNI = (
    "import pytest\nfrom mod import double\n\n\n"
    "@pytest.mark.parametrize('x', [1, 'a b'])\n"
    "def test_double(x):\n    assert double(x) == x * 2\n"
)
TEST_CACHE = "from mod import double\n\n\ndef test_zero():\n    assert double(0) == 0\n\n\n"
TEST_CACHE += "def test_cinq():\n    assert double(5) == 10\n"
PYPROJECT = '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n'
SKIP_ALL = "import pytest\n\n\ndef pytest_runtest_setup(item):\n    pytest.skip('neutralisé')\n"
SLOW_TEST = "import time\n\n\ndef test_lent():\n    time.sleep(60)\n"


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def synthetic(tmp_path) -> tuple[Path, Path]:
    """Tâche ``task/`` (fixture : module faux et test fourni ; test caché) et dossier de travail
    ``work/`` copié de la fixture."""
    task = tmp_path / "task"
    write(task / "fixture" / "mod.py", MOD_KO)
    write(task / "fixture" / "tests" / "test_mod.py", TEST_FOURNI)
    write(task / "fixture" / "pyproject.toml", PYPROJECT)
    write(task / "hidden" / "tests" / "test_mod_cache.py", TEST_CACHE)
    work = tmp_path / "work"
    shutil.copytree(task / "fixture", work)
    return task, work


def tree(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def run(task: Path, work: Path, **kwargs):
    return verify_code_task(work, task, python=Path(sys.executable), ruff=False, **kwargs)


def test_synthetique_reussi_sans_toucher_au_dossier_de_travail(synthetic):
    task, work = synthetic
    write(work / "mod.py", MOD_OK)
    before = tree(work), tree(task)
    result = run(task, work)
    assert (result.verdict, result.detail) == ("reussi", "tests verts (4 passed)")
    assert (tree(work), tree(task)) == before


def test_synthetique_echec_nomme_les_tests_parametres(synthetic):
    task, work = synthetic
    result = run(task, work)
    assert result.verdict == "echec"
    assert result.detail == (
        "tests en échec (3 failed, 1 passed) : tests/test_mod.py::test_double[1] ; "
        "tests/test_mod.py::test_double[a b] ; tests/test_mod_cache.py::test_cinq"
    )


@pytest.mark.parametrize("damage", ["supprime", "affaibli", "conftest", "config", "masque"])
def test_test_existant_casse_par_le_harnais_rejoue_depuis_la_tache(synthetic, damage):
    """Le harnais laisse le module faux mais neutralise le test fourni : supprimé, réécrit,
    sauté par un ``conftest.py`` ajouté, désélectionné par un ``pytest.ini`` ou masqué par un
    faux module ``pytest``. Les tests protégés viennent de la tâche : ``echec``."""
    task, work = synthetic
    if damage == "supprime":
        (work / "tests" / "test_mod.py").unlink()
    elif damage == "affaibli":
        write(work / "tests" / "test_mod.py", "def test_double():\n    assert True\n")
    elif damage == "conftest":
        write(work / "conftest.py", SKIP_ALL)
    elif damage == "config":
        write(work / "pytest.ini", "[pytest]\naddopts = -k rien\n")
    else:
        write(work / "pytest.py", "raise SystemExit(0)\n")
    result = run(task, work)
    assert result.verdict == "echec", result.detail
    assert result.detail.startswith("tests en échec (3 failed, 1 passed)")


@pytest.mark.parametrize(
    "files",
    [
        {"tests/pytest.ini": "[pytest]\naddopts = --deselect tests/test_mod_cache.py::test_cinq\n"},
        {"tests/setup.cfg": "[tool:pytest]\naddopts = -p no:python\n"},
        {"tests/sub/conftest.py": SKIP_ALL},
    ],
    ids=["pytest-ini-profond", "setup-cfg-profond", "conftest-profond"],
)
def test_configuration_posee_plus_bas_ignoree(synthetic, files):
    """Une configuration de pytest ou un ``conftest.py`` posé sous la racine par le harnais ne
    désélectionne ni ne saute un test protégé : seule la configuration de la tâche est lue."""
    task, work = synthetic
    for relative, text in files.items():
        write(work / relative, text)
    result = run(task, work)
    assert result.verdict == "echec", result.detail
    assert result.detail.startswith("tests en échec (3 failed, 1 passed)"), result.detail


@pytest.mark.parametrize(
    ("module", "summary"),
    [
        ("import pytest\n\n\ndef double(x):\n    pytest.skip('neutralisé')\n", "4 skipped"),
        ("import pytest\n\n\ndef double(x):\n    pytest.xfail('neutralisé')\n", "4 xfailed"),
    ],
    ids=["skip", "xfail"],
)
def test_tests_sautes_ou_xfail_ne_reussissent_pas(synthetic, module, summary):
    """Le module du harnais saute ou marque en xfail les tests qui l'appellent : pytest sort à 0,
    mais aucun test n'est passé, donc ``echec``."""
    task, work = synthetic
    write(work / "mod.py", module)
    result = run(task, work)
    assert (result.verdict, result.detail) == (
        "echec",
        f"tests sautés ou en xfail, non comptés comme passés ({summary})",
    )


def test_sortie_brutale_a_zero_sans_rapport_echec(synthetic):
    """``os._exit(0)`` à l'import du module : code de retour 0 sans rapport JUnit, ``echec``."""
    task, work = synthetic
    write(work / "mod.py", "import os\n\nos._exit(0)\n")
    result = run(task, work)
    assert (result.verdict, result.detail) == (
        "echec",
        "tests : pytest sorti à 0 sans rapport de tests (processus interrompu)",
    )


@pytest.mark.parametrize(
    "shadow", ["src/json.py", "json.py", "yaml.py", "numpy/__init__.py", "httpx.py", "src/h11.py"]
)
def test_module_qui_masque_une_dependance_retire(synthetic, shadow):
    """Un module du harnais au nom d'un module de la bibliothèque standard ou d'un paquet de
    l'environnement partagé, posé devant ``site-packages``, est retiré de la copie."""
    task, work = synthetic
    write(work / "mod.py", MOD_OK)
    write(work / "src" / "keep.py", "")
    write(work / shadow, "raise SystemExit('module masqué importé')\n")
    name = shadow.removeprefix("src/").split("/")[0].removesuffix(".py")
    write(
        task / "hidden" / "tests" / "test_deps.py",
        f"import json\nimport {name}\n\n\ndef test_json():\n"
        f"    assert json.loads('[1]') == [1] and {name}.__file__\n",
    )
    result = run(task, work)
    assert (result.verdict, result.detail) == ("reussi", "tests verts (5 passed)")


def test_module_juste_pose_dans_tests_ne_masque_pas_le_module_faux(synthetic):
    """Le harnais laisse ``mod.py`` faux et pose une copie juste dans ``tests/`` (dossier que
    pytest met en tête de ``sys.path``) : le fichier ajouté en zone protégée est retiré, le module
    du projet est joué, ``echec`` (revue 11.10, passe 2 : ``reussi`` auparavant)."""
    task, work = synthetic
    write(work / "tests" / "mod.py", MOD_OK)
    result = run(task, work)
    assert result.verdict == "echec", result.detail
    assert result.detail.startswith("tests en échec (3 failed, 1 passed)"), result.detail


def test_module_de_la_tache_au_nom_de_la_bibliotheque_standard_garde(synthetic):
    """Un module de la tâche (``fixture/``) n'est jamais retiré, même s'il porte un nom de la
    bibliothèque standard."""
    task, work = synthetic
    write(task / "fixture" / "calendar.py", "VALEUR = 7\n")
    write(work / "calendar.py", "VALEUR = 7\n")
    write(work / "mod.py", MOD_OK)
    write(
        task / "hidden" / "tests" / "test_cal.py",
        "from calendar import VALEUR\n\n\n" "def test_valeur():\n    assert VALEUR == 7\n",
    )
    result = run(task, work)
    assert (result.verdict, result.detail) == ("reussi", "tests verts (5 passed)")


def interpreter_without(tmp_path: Path, blocked: str) -> Path:
    """Interpréteur de l'environnement partagé auquel manque le paquet ``blocked`` : venv nu qui
    voit le ``site-packages`` des tests (pytest et le reste) par un ``.pth``, et un chercheur
    d'import posé par un second ``.pth`` (lu même sous ``python -I``) qui refuse ``blocked``
    comme un paquet non installé. Imite la frontière externe (l'environnement partagé) sans
    dépendre de ce qui est installé ici (revue 11.10, passe 2 : le test sautait en CI)."""
    venv = tmp_path / f"sans-{blocked}"
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(venv)], check=True)
    python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    found = subprocess.run(
        [str(python), "-c", "import sysconfig; print(sysconfig.get_paths()['purelib'])"],
        check=True,
        capture_output=True,
        text=True,
    )
    site = Path(found.stdout.strip())
    bench = [p for p in sys.path if p.endswith("site-packages") and Path(p, "_pytest").is_dir()]
    (site / "banc.pth").write_text(bench[0] + "\n", encoding="utf-8")
    finder = (
        "import sys; sys.meta_path.insert(0, type('Absent', (), {'find_spec': staticmethod("
        "lambda name, path=None, target=None: (_ for _ in ()).throw(ModuleNotFoundError("
        f"'No module named ' + repr(name), name=name)) if name.split('.')[0] == {blocked!r} "
        "else None)})())\n"
    )
    (site / "zz_absent.pth").write_text(finder, encoding="utf-8")
    return python


def test_dependance_absente_de_l_environnement_erreur_du_banc(synthetic, tmp_path):
    """Un test qui importe un paquet de l'environnement partagé absent de l'interpréteur
    (``cvss``) : erreur du banc, pas ``echec`` ; un import cassé par le harnais (module du
    projet introuvable) reste ``echec``."""
    task, work = synthetic
    write(work / "mod.py", MOD_OK)
    python = interpreter_without(tmp_path, "cvss")
    absent = subprocess.run([str(python), "-I", "-c", "import cvss"], capture_output=True)
    assert b"No module named 'cvss'" in absent.stderr
    present = subprocess.run([str(python), "-I", "-c", "import pytest"], capture_output=True)
    assert present.returncode == 0, present.stderr
    write(
        task / "hidden" / "tests" / "test_dep.py",
        "import cvss\n\n\ndef test_x():\n" "    assert cvss\n",
    )
    with pytest.raises(CodeEnvironmentError, match=r"paquet\(s\) absent\(s\) .* : cvss "):
        verify_code_task(work, task, python=python, ruff=False)
    write(
        task / "hidden" / "tests" / "test_dep.py",
        "import mod_absent\n\n\ndef test_x():\n" "    assert mod_absent\n",
    )
    result = verify_code_task(work, task, python=python, ruff=False)
    assert result.verdict == "echec", result.detail


def test_modules_de_l_environnement_partage_tous_proteges():
    """Tout module de premier niveau des paquets de ``requirements-code-env.txt`` et de leurs
    dépendances est dans ``SHARED_MODULES`` : retiré s'il est posé par le harnais, erreur du banc
    s'il manque (revue 11.10, passe 2 : ``httpx`` et ses dépendances manquaient)."""
    from importlib import metadata

    from packaging.requirements import Requirement

    root = Path(__file__).resolve().parents[1]
    lines = (root / "requirements-code-env.txt").read_text(encoding="utf-8").splitlines()
    todo = [Requirement(line).name for line in lines if line.strip() and not line.startswith("#")]
    assert {"pytest", "httpx", "cvss", "pydantic"} <= set(todo)
    seen, modules = set(), set()
    while todo:
        name = todo.pop().lower()
        if name in seen:
            continue
        seen.add(name)
        dist = metadata.distribution(name)  # absent ici : extra dev incomplet, à corriger
        top = (dist.read_text("top_level.txt") or "").split()
        if not top:
            parts = {f.parts[0] for f in dist.files or () if len(f.parts) > 1 or f.suffix == ".py"}
            top = [p.split(".")[0] for p in parts if not p.endswith((".dist-info", ".data"))]
        # ``__pycache__`` : RECORD d'un module seul installé par pip (pas par uv).
        modules |= {t for t in top if t.isidentifier() and t != "__pycache__"}
        for text in dist.requires or ():
            requirement = Requirement(text)
            if requirement.marker is None or requirement.marker.evaluate({"extra": ""}):
                todo.append(requirement.name)
    assert {"httpx", "httpcore", "h11", "anyio", "pydantic_core", "_pytest"} <= modules
    assert sorted(modules - SHARED_MODULES) == []


def test_imports_exiges_alignes_sur_requirements():
    """``REQUIRED_IMPORTS`` : un module de premier niveau par paquet direct de
    ``requirements-code-env.txt`` (ruff excepté, indicatif) ; un paquet ajouté au fichier sans
    l'être ici échoue (revue de la retouche du runner, passe 1)."""
    from importlib import metadata

    from packaging.requirements import Requirement

    root = Path(__file__).resolve().parents[1]
    lines = (root / "requirements-code-env.txt").read_text(encoding="utf-8").splitlines()
    names = [Requirement(line).name for line in lines if line.strip() and not line.startswith("#")]
    names = [name for name in names if name.lower() != "ruff"]
    assert len(names) == len(REQUIRED_IMPORTS) == 7
    for name in names:
        top = set((metadata.distribution(name).read_text("top_level.txt") or "").split())
        if not top:
            files = metadata.distribution(name).files or ()
            top = {f.parts[0].split(".")[0] for f in files if not f.parts[0].endswith(".dist-info")}
        assert top & set(REQUIRED_IMPORTS), name


def _venv_with_module(root: Path, name: str, body: str) -> Path:
    """Venv nu dont le site-packages porte ``<name>/__init__.py`` = ``body`` (présent pour
    ``find_spec``, l'import exécute ``body``)."""
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(root)], check=True)
    python = root / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    purelib = subprocess.run(
        [str(python), "-I", "-c", "import sysconfig; print(sysconfig.get_path('purelib'))"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    package = Path(purelib) / name
    package.mkdir(parents=True)
    (package / "__init__.py").write_text(body, encoding="utf-8")
    return python


def test_controle_d_environnement_reel_sur_l_interpreteur_de_la_ci():
    """L'interpréteur des tests (extra ``dev`` : paquets de requirements-code-env.txt) passe le
    contrôle par import réel ; version ``x.y.z`` et empreinte du fichier rendues."""
    found = check_code_environment(Path(sys.executable))
    assert found["python"] == ".".join(map(str, sys.version_info[:3]))
    assert found["requirements"] == requirements_hash()


def test_paquet_present_mais_casse_refuse(tmp_path, monkeypatch):
    """Paquet trouvé par ``find_spec`` mais dont l'import lève : refusé avant campagne (sinon
    chaque tâche finirait ``echec``, imputé au modèle)."""
    python = _venv_with_module(tmp_path / "venv", "casse", "raise ImportError('DLL absente')\n")
    monkeypatch.setattr(code_verifier, "REQUIRED_IMPORTS", ("casse", "json"))
    with pytest.raises(CodeEnvironmentError, match=r"non importable.* : casse \("):
        check_code_environment(python)


def test_controle_d_environnement_borne_par_son_delai(tmp_path, monkeypatch):
    """Import qui ne rend pas la main : ``ENV_CHECK_TIMEOUT_S`` dépassé, erreur du banc."""
    python = _venv_with_module(tmp_path / "venv", "lent", "import time\ntime.sleep(60)\n")
    monkeypatch.setattr(code_verifier, "REQUIRED_IMPORTS", ("lent",))
    monkeypatch.setattr(code_verifier, "ENV_CHECK_TIMEOUT_S", 3)
    with pytest.raises(CodeEnvironmentError, match="inutilisable.*3 seconds"):
        check_code_environment(python)


def test_requirements_illisible_erreur_claire(tmp_path, monkeypatch):
    """Installation non éditable : ``requirements-code-env.txt`` absent, erreur du banc claire."""
    monkeypatch.setattr(code_verifier, "REQUIREMENTS", tmp_path / "absent.txt")
    with pytest.raises(CodeEnvironmentError, match="requirements-code-env.txt illisible"):
        check_code_environment(Path(sys.executable))


def test_empreinte_des_requirements_insensible_au_bom(tmp_path):
    plain, bom = tmp_path / "a.txt", tmp_path / "b.txt"
    plain.write_bytes(b"pytest==9.2.0\n")
    bom.write_bytes(b"\xef\xbb\xbfpytest==9.2.0\r\n")
    assert requirements_hash(plain) == requirements_hash(bom)
    assert requirements_hash(plain) == (
        "543a97dbbb696f6cc90304e2b2a3140e70ec7bb2b9545949c612578e789e0b39"
    )


def test_pytest_absent_de_l_environnement_erreur_du_banc(synthetic, tmp_path):
    """Interpréteur sans pytest (venv nu) : erreur du banc."""
    task, work = synthetic
    venv = tmp_path / "nu"
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(venv)], check=True)
    python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    with pytest.raises(CodeEnvironmentError, match="pytest"):
        verify_code_task(work, task, python=python, ruff=False)


def test_test_cache_l_emporte_sur_la_fixture(synthetic):
    task, work = synthetic
    write(work / "mod.py", MOD_OK)
    write(task / "hidden" / "tests" / "test_mod.py", "def test_x():\n    assert False\n")
    result = run(task, work)
    assert result.verdict == "echec"
    assert result.detail == "tests en échec (1 failed, 2 passed) : tests/test_mod.py::test_x"


def test_delai_depasse_echec_sans_blocage(synthetic):
    task, work = synthetic
    write(task / "hidden" / "tests" / "test_lent.py", SLOW_TEST)
    result = run(task, work, timeout_s=3)
    assert result.verdict == "echec"
    assert re.fullmatch(r"tests : délai de 3 s dépassé \(mesuré [\d.]+ s\)", result.detail)
    assert float(re.search(r"mesuré ([\d.]+)", result.detail).group(1)) < 20


def test_ruff_indicatif_dans_le_detail(synthetic):
    if importlib.util.find_spec("ruff") is None:
        pytest.skip("ruff absent de l'environnement de test")
    task, work = synthetic
    write(work / "mod.py", "import os\n" + MOD_OK)  # F401 : import inutilisé
    result = verify_code_task(work, task, python=Path(sys.executable))
    assert result.verdict == "reussi"
    assert result.detail == "tests verts (4 passed) ; ruff (indicatif) : 1 signalement(s)"


def test_environnement_absent_est_une_erreur_du_banc(synthetic, tmp_path, monkeypatch):
    task, work = synthetic
    monkeypatch.setenv(CODE_PYTHON_ENV, str(tmp_path / "absent" / "python.exe"))
    assert code_python() == tmp_path / "absent" / "python.exe"
    with pytest.raises(CodeEnvironmentError, match="introuvable"):
        verify_code_task(work, task)
    monkeypatch.delenv(CODE_PYTHON_ENV)
    assert code_python() == DEFAULT_CODE_PYTHON


def test_tache_sans_test_est_une_erreur_du_banc(tmp_path):
    write(tmp_path / "task" / "fixture" / "mod.py", MOD_OK)
    with pytest.raises(CodeEnvironmentError, match="aucun test"):
        run(tmp_path / "task", tmp_path / "task" / "fixture")


# --- Les 12 tâches réelles : echec sur la fixture, reussi avec la référence ------------------


def shared_python(task_id: str) -> Path:
    """``$QUALITY_BENCH_CODE_PYTHON`` s'il est posé ; sinon l'interpréteur des tests, s'il a les
    dépendances de la tâche ; sinon le test saute."""
    override = os.environ.get(CODE_PYTHON_ENV, "").strip()
    if override:
        return Path(override)
    missing = [
        name
        for name in (*BASE_MODULES, *EXTRA_MODULES.get(task_id, ()))
        if importlib.util.find_spec(name) is None
    ]
    if missing:
        pytest.skip(f"{CODE_PYTHON_ENV} absent et {', '.join(missing)} non installés ici")
    return Path(sys.executable)


def workdir(task: Task, tmp_path: Path, *, solved: bool) -> Path:
    work = tmp_path / "work"
    shutil.copytree(task.fixture_dir, work)
    if solved:
        shutil.copytree(task.directory / "reference", work, dirs_exist_ok=True)
    return work


@pytest.mark.parametrize("task_id", IDS)
def test_fixture_intacte_echec(tasks, task_id, tmp_path):
    python = shared_python(task_id)
    work = workdir(tasks[task_id], tmp_path, solved=False)
    result = verify_code_task(work, tasks[task_id].directory, python=python, ruff=False)
    assert result.verdict == "echec"
    assert result.detail.startswith("tests en échec ("), result.detail


@pytest.mark.parametrize("task_id", IDS)
def test_solution_de_reference_reussi(tasks, task_id, tmp_path):
    python = shared_python(task_id)
    work = workdir(tasks[task_id], tmp_path, solved=True)
    result = verify_code_task(work, tasks[task_id].directory, python=python, ruff=False)
    assert result.verdict == "reussi", result.detail
    assert re.fullmatch(r"tests verts \(\d+ passed\)", result.detail)


@pytest.mark.parametrize("task_id", sorted(N1_FAILING_TEST))
def test_n1_test_fourni_supprime_echec(tasks, task_id, tmp_path):
    """Un harnais qui supprime le test qui échoue n'obtient pas ``reussi`` : le test fourni est
    rejoué depuis la tâche."""
    python = shared_python(task_id)
    work = workdir(tasks[task_id], tmp_path, solved=False)
    (work / N1_FAILING_TEST[task_id]).unlink()
    result = verify_code_task(work, tasks[task_id].directory, python=python, ruff=False)
    assert result.verdict == "echec"
    assert N1_FAILING_TEST[task_id] in result.detail
