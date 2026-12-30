"""Tâches, vérificateurs et registre d'adaptateurs du banc harnais (AD-21)."""

import codecs
import glob
import shutil
import sys
import tomllib
from pathlib import Path

import pytest

from slm_quality_bench.agents import adapters
from slm_quality_bench.agents.adapters import AdapterError, HarnessAdapter, discover_adapters
from slm_quality_bench.agents.checks import compare_text
from slm_quality_bench.agents.schema import HARNESSES, VerifierResult
from slm_quality_bench.agents.tasks import (
    TASKS_ROOT,
    TaskError,
    discover_tasks,
    load_task,
    task_hash,
    tasks_hash,
)

SAMPLES = Path(__file__).resolve().parent / "samples" / "agent_tasks"
SAMPLE = SAMPLES / "bureau" / "fichiers" / "fichiers-01"
# Empreinte figée de la tâche d'exemple (fixture en octets bruts, .gitattributes -text).
SAMPLE_HASH = "2410fb1ae8c89a041721d34f5186e29d8fd850c406d24fe0362a8d530b8aaa8d"

CODE_TASK = """\
schema: qb.agent_task/1
id: {id}
kind: code
family: code
level: N1
instruction: Corrige le test qui échoue.
source: {{repo: Aliquanto3/depot-prive, commit: 0123abc, license: private, private: {private}}}
"""
VERIFY = (
    "from slm_quality_bench.agents.schema import HARNESSES, VerifierResult\n\n\n"
    "def verify(workdir, task_dir):\n    return VerifierResult.success()\n"
)


@pytest.fixture
def repo_root(tmp_path):
    """Copie de la racine d'exemple, modifiable."""
    root = tmp_path / "tasks"
    # Sans le cache de Python que le chargement de verify.py a pu y laisser (ordre des tests).
    shutil.copytree(SAMPLES, root, ignore=shutil.ignore_patterns("__pycache__"))
    return root


def write_code_task(root, task_id="code-n1-01", private="true"):
    directory = root / "code" / task_id
    directory.mkdir(parents=True)
    (directory / "task.yaml").write_text(
        CODE_TASK.format(id=task_id, private=private), encoding="utf-8"
    )
    (directory / "verify.py").write_text(VERIFY, encoding="utf-8")
    return directory


# --- Chargement et découverte ----------------------------------------------------------------


def test_load_sample_task(tmp_path):
    task = load_task(SAMPLE)
    assert (task.id, task.kind, task.family, task.level) == ("fichiers-01", "bureau", "fichiers", 1)
    assert (task.timeout_s, task.trap, task.source, task.private) == (600, False, None, False)
    assert task.instruction.startswith("Dans le dossier courant, crée un fichier liste.txt")
    assert task.fixture_dir == SAMPLE / "fixture"
    assert task.hash == SAMPLE_HASH

    workdir = tmp_path / "work"
    shutil.copytree(task.fixture_dir, workdir)
    assert task.verify(workdir) == VerifierResult("echec", None, "liste.txt absent")
    (workdir / "liste.txt").write_bytes(b"alpha.txt\nbeta.txt\n")
    assert task.verify(workdir) == VerifierResult.success()
    (workdir / "liste.txt").write_bytes(codecs.BOM_UTF8 + b"alpha.txt\r\nbeta.txt\r\n")
    # la consigne n'impose pas LF : CRLF n'est pas une faute (contrat § 3, ``crlf_ok``)
    assert task.verify(workdir) == VerifierResult.near("bom", "forme fautive : bom")
    (workdir / "beta.txt").unlink()
    assert task.verify(workdir).detail == "fichier d'entrée modifié ou supprimé : beta.txt"


def test_discover_sample(repo_root, tmp_path):
    tasks = discover_tasks(repo_root, tmp_path / "vide")
    assert [task.id for task in tasks] == ["fichiers-01"]
    assert discover_tasks(repo_root, tmp_path / "vide", kind="code") == []


def test_package_code_tasks_are_those_of_11_10():
    """Les tâches de code versionnées sont les 12 de 11.10 (détail : test_agents_tasks_code.py)."""
    ids = [task.id for task in discover_tasks(TASKS_ROOT, kind="code")]
    assert ids == [f"code-n{level}-0{n}" for level in (1, 2, 3) for n in (1, 2, 3, 4)]


def test_package_data_ships_whole_task(tmp_path):
    """Installation non éditable : les dossiers de tâches n'ont pas d'``__init__.py`` ; les motifs
    ``package-data`` doivent embarquer ``task.yaml``, ``verify.py``, ``fixture/`` et les données
    cachées (même résolution que setuptools : ``glob`` récursif depuis le paquet)."""
    pyproject = tomllib.loads(
        (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text("utf-8")
    )
    patterns = pyproject["tool"]["setuptools"]["package-data"]["slm_quality_bench"]
    package = tmp_path / "slm_quality_bench"
    wanted = {
        "agents/tasks/bureau/fichiers/fichiers-01/task.yaml",
        "agents/tasks/bureau/fichiers/fichiers-01/verify.py",
        "agents/tasks/bureau/fichiers/fichiers-01/fixture/sous/alpha.csv",
        "agents/tasks/code/code-n1-01/verify.py",
        "agents/tasks/code/code-n1-01/hidden/test_cache.py",
    }
    for relative in wanted:
        (package / relative).parent.mkdir(parents=True, exist_ok=True)
        (package / relative).write_bytes(b"x")
    shipped = {
        Path(found).relative_to(package).as_posix()
        for pattern in patterns
        for found in glob.glob(str(package / pattern), recursive=True)
        if Path(found).is_file()
    }
    assert wanted <= shipped


def test_discover_private_code_task(repo_root, tmp_path):
    private_root = tmp_path / "quality_bench_data" / "agent-tasks"
    write_code_task(private_root)
    tasks = discover_tasks(repo_root)  # racine privée par défaut : $QUALITY_BENCH_DATA
    assert [(task.id, task.private, task.timeout_s) for task in tasks] == [
        ("code-n1-01", True, 1200),
        ("fichiers-01", False, 600),
    ]
    assert tasks[0].source == {
        "repo": "Aliquanto3/depot-prive",
        "commit": "0123abc",
        "license": "private",
        "private": True,
    }
    assert tasks[0].fixture_dir is None


def test_private_task_refused_in_repo(repo_root, tmp_path):
    write_code_task(repo_root)
    with pytest.raises(TaskError, match="rangée dans le dépôt mais source.private = true"):
        discover_tasks(repo_root, tmp_path / "vide")


def test_public_task_refused_in_private_root(repo_root, tmp_path):
    private_root = tmp_path / "prive"
    write_code_task(private_root, private="false")
    with pytest.raises(TaskError, match="rangée hors dépôt mais source.private = false"):
        discover_tasks(repo_root, private_root)


def test_bureau_task_refused_in_private_root(repo_root, tmp_path):
    """Contrat § 2 : la racine privée ne porte que des tâches de code ; un dossier de bureau y est
    refusé, pas ignoré en silence."""
    private_root = tmp_path / "prive"
    shutil.copytree(repo_root / "bureau", private_root / "bureau")
    with pytest.raises(TaskError, match="tâche de bureau dans la racine privée.*fichiers-01"):
        discover_tasks(repo_root / "code", private_root)


def test_duplicate_id_refused(repo_root, tmp_path):
    write_code_task(repo_root, private="false")
    private_root = tmp_path / "prive"
    write_code_task(private_root)
    with pytest.raises(TaskError, match="identifiant de tâche en double : code-n1-01"):
        discover_tasks(repo_root, private_root)


def test_misplaced_task_refused(repo_root, tmp_path):
    moved = repo_root / "bureau" / "tableurs" / "fichiers-01"
    moved.parent.mkdir()
    shutil.move(repo_root / "bureau" / "fichiers" / "fichiers-01", moved)
    with pytest.raises(TaskError, match="rangée sous .*tableurs mais déclarée bureau/fichiers"):
        discover_tasks(repo_root, tmp_path / "vide")


def test_task_dir_name_must_match_id(repo_root, tmp_path):
    renamed = repo_root / "bureau" / "fichiers" / "fichiers-02"
    shutil.move(repo_root / "bureau" / "fichiers" / "fichiers-01", renamed)
    with pytest.raises(TaskError, match="id 'fichiers-01' différent du dossier 'fichiers-02'"):
        load_task(renamed)


def test_invalid_task_yaml_refused(repo_root):
    directory = repo_root / "bureau" / "fichiers" / "fichiers-01"
    text = (directory / "task.yaml").read_text(encoding="utf-8")
    (directory / "task.yaml").write_text(text.replace("level: 1", "level: N1"), encoding="utf-8")
    with pytest.raises(TaskError, match="niveau 'N1' hors liste pour une tâche bureau"):
        load_task(directory)
    (directory / "verify.py").unlink()
    with pytest.raises(TaskError, match="verify.py absent"):
        load_task(directory)


def test_verifier_must_return_result(repo_root):
    directory = repo_root / "bureau" / "fichiers" / "fichiers-01"
    (directory / "verify.py").write_text("def verify(w, t):\n    return True\n", encoding="utf-8")
    with pytest.raises(TaskError, match="verify a rendu bool, VerifierResult attendu"):
        load_task(directory).verify(directory)
    (directory / "verify.py").write_text("x = 1\n", encoding="utf-8")
    with pytest.raises(TaskError, match="n'expose pas de fonction verify"):
        load_task(directory).verify(directory)


# --- Empreinte -------------------------------------------------------------------------------


def test_task_hash_stable_and_sensitive(repo_root):
    directory = repo_root / "bureau" / "fichiers" / "fichiers-01"
    reference = task_hash(SAMPLE)
    assert task_hash(directory) == reference  # copie identique : même empreinte
    verify = directory / "verify.py"
    verify.write_bytes(verify.read_bytes().replace(b"\n", b"\r\n"))
    assert task_hash(directory) == reference  # fins de ligne du code normalisées
    fixture = directory / "fixture" / "alpha.txt"
    fixture.write_bytes(fixture.read_bytes().replace(b"\n", b"\r\n"))
    assert task_hash(directory) != reference  # fin de ligne d'une donnée : comptée
    fixture.write_bytes(b"Liste des courses.\n")
    assert task_hash(directory) == reference
    (directory / "__pycache__").mkdir(exist_ok=True)
    (directory / "__pycache__" / "verify.cpython-314.pyc").write_bytes(b"\x00")
    assert task_hash(directory) == reference  # cache de Python ignoré
    (directory / "hidden").mkdir()
    (directory / "hidden" / "test_cache.py").write_bytes(b"assert True\n")
    assert task_hash(directory) != reference  # donnée cachée du vérificateur : comptée
    (directory / "hidden" / "test_cache.py").unlink()
    (directory / "hidden").rmdir()
    (directory / "fixture" / "nouveau.txt").write_bytes(b"")
    assert task_hash(directory) != reference


def test_tasks_hash_order_independent(repo_root, tmp_path):
    private_root = tmp_path / "prive"
    write_code_task(private_root)
    tasks = discover_tasks(repo_root, private_root)
    assert tasks_hash(tasks) == tasks_hash(list(reversed(tasks)))
    assert tasks_hash(tasks) != tasks_hash(tasks[:1])


# --- Comparaison de texte (presque) ----------------------------------------------------------


@pytest.mark.parametrize(
    "actual, expected",
    [
        (b"a;b\n", VerifierResult.success()),
        (b"a;b", VerifierResult.success()),
        (codecs.BOM_UTF8 + b"a;b\n", VerifierResult.near("bom", "forme fautive : bom")),
        (
            codecs.BOM_UTF16_LE + "a;b\r\n".encode("utf-16-le"),
            VerifierResult.near("encodage", "forme fautive : encodage, fin_de_ligne"),
        ),
        ("é;b\n".encode("cp1252"), None),  # contenu attendu différent : voir ci-dessous
        (b"a;b\r\n", VerifierResult.near("fin_de_ligne", "forme fautive : fin_de_ligne")),
        (b"  a;b  \n", VerifierResult.near("espaces", "forme fautive : espaces")),
        (b"a;b\n\n\n", VerifierResult.failure("contenu différent de l'attendu")),
        (b'"a";"b"\n', VerifierResult.near("guillemets", "forme fautive : guillemets")),
        (b"a;c\n", VerifierResult.failure("contenu différent de l'attendu")),
    ],
)
def test_compare_text(actual, expected):
    """Motifs, consigne qui impose LF (``crlf_ok=False``)."""
    if expected is None:
        assert compare_text(actual, "é;b\n", crlf_ok=False) == VerifierResult.near(
            "encodage", "forme fautive : encodage"
        )
    else:
        assert compare_text(actual, "a;b\n", crlf_ok=False) == expected


@pytest.mark.parametrize(
    "actual, expected",
    [
        (b"a\r\nb\r\n", VerifierResult.success()),
        (b"a\r\nb\n", VerifierResult.success()),
        (b"a\r\nb", VerifierResult.success()),
        (b"a\rb\n", VerifierResult.near("fin_de_ligne", "forme fautive : fin_de_ligne")),
        (
            codecs.BOM_UTF16_LE + "a\r\nb\r\n".encode("utf-16-le"),
            VerifierResult.near("encodage", "forme fautive : encodage"),
        ),
        (b"'a'\r\n b\r\n", VerifierResult.near("espaces", "forme fautive : espaces, guillemets")),
        (b"a\r\nc\r\n", VerifierResult.failure("contenu différent de l'attendu")),
    ],
)
def test_compare_text_crlf_ok_by_default(actual, expected):
    """Par défaut (tour sous Windows), CRLF vaut LF sans motif ; un CR isolé reste une faute."""
    assert compare_text(actual, "a\nb\n") == expected


@pytest.mark.parametrize(
    "actual, expected",
    [
        # L'attendu est pris tel quel : un guillemet ou un espace attendu, absent de la sortie,
        # n'est jamais une réussite.
        (b"abc", '"abc"'),
        (b"a\nb\n", "a  \nb\n"),
        (b"a\r\nb\r\n", "  a\nb\n"),
    ],
)
def test_compare_text_expected_taken_as_is(actual, expected):
    assert compare_text(actual, expected) == VerifierResult.failure(
        "contenu différent de l'attendu"
    )


def test_compare_text_apostrophe_in_expected():
    """Une apostrophe attendue n'empêche pas le motif ``guillemets`` : sortie entourée de
    guillemets → ``presque`` (taux publié à côté du score, décision A 3), pas ``echec``."""
    expected = "L'eau bout à 100 °C.\n"
    assert compare_text("« L'eau »".encode(), expected).verdict == "echec"
    assert compare_text(b'"' + expected.encode() + b'"', expected) == VerifierResult.near(
        "guillemets", "forme fautive : guillemets"
    )
    quoted_crlf = b"'" + expected.rstrip("\n").encode() + b"'\r\n"
    assert compare_text(quoted_crlf, expected, crlf_ok=False) == VerifierResult.near(
        "fin_de_ligne", "forme fautive : fin_de_ligne, guillemets"
    )
    # apostrophe attendue et absente, sans autre défaut de forme : jamais un presque
    assert compare_text(b"Leau bout \xc3\xa0 100 \xc2\xb0C.\n", expected).verdict == "echec"


@pytest.mark.parametrize(
    "actual, expected",
    [
        # Un défaut de forme en plus ne rend pas un caractère attendu et absent excusable :
        # la sortie doit contenir l'attendu, dans l'ordre (classement monotone).
        (b'"Leau"', "L'eau\n"),
        (b"x = 1 \n", "  x = 1"),
        (b"'abc'", '"abc"'),
        (b"a\r\nb \r\n", "a  \nb\n"),
    ],
)
def test_compare_text_missing_expected_char_never_near(actual, expected):
    assert compare_text(actual, expected) == VerifierResult.failure(
        "contenu différent de l'attendu"
    )


def test_compare_text_extra_form_on_expected_with_quotes_and_spaces():
    assert compare_text(b"'L'eau'", "L'eau") == VerifierResult.near(
        "guillemets", "forme fautive : guillemets"
    )
    assert compare_text(b"  x \r\n", "  x", crlf_ok=False) == VerifierResult.near(
        "fin_de_ligne", "forme fautive : fin_de_ligne, espaces"
    )
    assert compare_text(b'\xef\xbb\xbf"abc"', "abc") == VerifierResult.near(
        "bom", "forme fautive : bom, guillemets"
    )


def test_compare_text_quotes_kept_when_expected():
    assert compare_text(b'"abc"\n', '"abc"') == VerifierResult.success()
    assert compare_text(b'"abc"  \r\n', '"abc"', crlf_ok=False) == VerifierResult.near(
        "fin_de_ligne", "forme fautive : fin_de_ligne, espaces"
    )


# --- Registre d'adaptateurs ------------------------------------------------------------------


def test_registry_ids_are_known_and_match_their_adapter():
    """Le dossier réel : chaque adaptateur porte l'identifiant sous lequel il est rangé."""
    registry = discover_adapters()
    assert set(registry) <= set(HARNESSES)
    assert all(adapter.id == key for key, adapter in registry.items())


FAKE = """\
from slm_quality_bench.agents.adapters import RunContext


class _Fake:
    id = "{id}"
    expected_version = "1.0.0"

    def version_command(self):
        return ["faux", "--version"]

    def parse_version(self, output):
        return output.strip()

    def command(self, ctx: RunContext):
        return ["faux", ctx.instruction]

    def environment(self, ctx):
        return {{"FAUX_URL": ctx.relay_url}}

    def config_files(self, ctx):
        return {{"faux.json": "{{}}"}}


ADAPTER = _Fake()
"""


@pytest.fixture
def extra_adapter_dir(tmp_path, monkeypatch):
    """Seul dossier du paquet ``adapters`` (sans toucher au dépôt) : les vrais adaptateurs n'y
    sont pas, leurs identifiants restent libres ; modules purgés ensuite."""
    directory = tmp_path / "adapters_extra"
    directory.mkdir()
    monkeypatch.setattr(adapters, "__path__", [str(directory)])
    yield directory
    for name in [name for name in sys.modules if name.startswith(adapters.__name__ + ".")]:
        del sys.modules[name]


def test_registry_discovers_module(extra_adapter_dir, tmp_path):
    (extra_adapter_dir / "faux.py").write_text(FAKE.format(id="temoin"), encoding="utf-8")
    (extra_adapter_dir / "_aide.py").write_text("X = 1\n", encoding="utf-8")
    registry = discover_adapters()
    assert list(registry) == ["temoin"]
    adapter = registry["temoin"]
    assert isinstance(adapter, HarnessAdapter)
    ctx = adapters.RunContext(
        workdir=tmp_path / "w",
        config_dir=tmp_path / "c",
        relay_url="http://127.0.0.1:11435",
        proxy_url="http://127.0.0.1:18080",
        model="qwen3.5:4b",
        instruction="Crée liste.txt.",
        num_ctx=16384,
        timeout_s=600,
    )
    assert adapter.command(ctx) == ["faux", "Crée liste.txt."]
    assert adapter.environment(ctx) == {"FAUX_URL": "http://127.0.0.1:11435"}
    assert adapter.config_files(ctx) == {"faux.json": "{}"}


@pytest.mark.parametrize(
    "files, message",
    [
        ({"faux.py": FAKE.format(id="aider")}, "identifiant 'aider' hors liste"),
        ({"faux.py": "X = 1\n"}, "faux : pas d'objet ADAPTER conforme"),
        (
            {"faux.py": FAKE.format(id="pi"), "faux2.py": FAKE.format(id="pi")},
            "faux2 : identifiant 'pi' déjà pris",
        ),
    ],
)
def test_registry_refusals(extra_adapter_dir, files, message):
    for name, text in files.items():
        (extra_adapter_dir / name).write_text(text, encoding="utf-8")
    with pytest.raises(AdapterError, match=message):
        discover_adapters()
