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

from slm_quality_bench.agents.code_verifier import (
    CODE_PYTHON_ENV,
    DEFAULT_CODE_PYTHON,
    CodeEnvironmentError,
    code_python,
    is_protected,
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


@pytest.mark.parametrize("shadow", ["src/json.py", "json.py", "yaml.py", "numpy/__init__.py"])
def test_module_qui_masque_une_dependance_retire(synthetic, shadow):
    """Un module du harnais au nom d'un module de la bibliothèque standard ou d'un paquet de
    l'environnement partagé, posé devant ``site-packages``, est retiré de la copie."""
    task, work = synthetic
    write(work / "mod.py", MOD_OK)
    write(work / "src" / "keep.py", "")
    write(work / shadow, "raise SystemExit('module masqué importé')\n")
    write(
        task / "hidden" / "tests" / "test_deps.py",
        "import json\n\n\ndef test_json():\n" "    assert json.loads('[1]') == [1]\n",
    )
    result = run(task, work)
    assert (result.verdict, result.detail) == ("reussi", "tests verts (5 passed)")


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


def test_dependance_absente_de_l_environnement_erreur_du_banc(synthetic):
    """Un test qui importe un paquet de l'environnement partagé absent de l'interpréteur
    (``cvss``, quand il n'est pas installé ici) : erreur du banc, pas ``echec`` ; un import
    cassé par le harnais (module du projet introuvable) reste ``echec``."""
    task, work = synthetic
    write(work / "mod.py", MOD_OK)
    if importlib.util.find_spec("cvss") is not None:
        pytest.skip("cvss installé ici : le manque ne peut pas être simulé")
    write(
        task / "hidden" / "tests" / "test_dep.py",
        "import cvss\n\n\ndef test_x():\n" "    assert cvss\n",
    )
    with pytest.raises(CodeEnvironmentError, match="cvss"):
        run(task, work)
    write(
        task / "hidden" / "tests" / "test_dep.py",
        "import mod_absent\n\n\ndef test_x():\n" "    assert mod_absent\n",
    )
    result = run(task, work)
    assert result.verdict == "echec", result.detail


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
