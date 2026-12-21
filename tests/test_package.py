"""Paquet : CLI, isolement des imports (AD-1, AD-9) et propriétaires uniques."""

import ast
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "slm_quality_bench"
VENDORED = (PACKAGE / "grading" / "vendored", PACKAGE / "envs" / "vendored")
# Code tiers des tâches de code du banc harnais (11.10), tel que publié : hors des règles du paquet.
CODE_TASKS = PACKAGE / "agents" / "tasks" / "code"
CODE_TASK_THIRD_PARTY = ("fixture", "hidden", "reference")


def _code_task_third_party(path: Path) -> bool:
    if CODE_TASKS not in path.parents:
        return False
    parts = path.relative_to(CODE_TASKS).parts
    return len(parts) > 2 and parts[1] in CODE_TASK_THIRD_PARTY


def _package_modules():
    return sorted(
        path
        for path in PACKAGE.rglob("*.py")
        if "__pycache__" not in path.parts
        and not any(vendored in path.parents for vendored in VENDORED)
        and not _code_task_third_party(path)
    )


def _absolute_imports(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            yield node.module
            # « from urllib import request » : aussi « urllib.request ».
            for alias in node.names:
                yield f"{node.module}.{alias.name}"


def _rel(path: Path) -> str:
    return path.relative_to(PACKAGE).as_posix()


def test_package_has_modules():
    names = {_rel(path) for path in _package_modules()}
    assert {"__init__.py", "__main__.py", "common/jsonl.py", "ollama/client.py"} <= names


@pytest.mark.parametrize("path", _package_modules(), ids=_rel)
def test_forbidden_imports(path):
    """Ni le banc de vitesse de Frugal AI Workbench (``scripts``, ``benchmark_slm``) ni l'app (``src``),
    ni la bibliothèque ``ollama``, ni ``httpx`` (seulement ``httpx2``)."""
    for module in _absolute_imports(path):
        root = module.split(".")[0]
        assert root not in ("ollama", "httpx"), f"{_rel(path)} importe {module}"
        assert root not in ("scripts", "src"), f"{_rel(path)} importe {module}"
        assert module != "benchmark_slm", f"{_rel(path)} importe {module}"


STATS_MODULES = {
    f"stats/{name}.py"
    for name in (
        "__init__",
        "units",
        "wilson",
        "clustered",
        "mcnemar",
        "multiple",
        "bootstrap",
        "groups",
        "spearman",
        "describe",
        "decision",
        "selective",
    )
}


@pytest.mark.parametrize(
    "library, owners",
    [
        # Ollama : ollama/client.py seul (AD-9) ; contrat /v1/systemone du juge, local ou
        # hébergé (AD-16) : judge/systemone.py.
        # llamacpp/judge_server.py : /health et /props du llama-server du juge, aucune requête de modèle.
        # decision/hosted.py : requête hébergée de décision (Gemini), exception d'AD-20.
        (
            "httpx2",
            {
                "ollama/client.py",
                "llamacpp/client.py",
                "llamacpp/judge_server.py",
                "judge/systemone.py",
                "decision/hosted.py",
                "agents/temoin_harness.py",  # harnais témoin : client du relais local (AD-21)
                "agents/relay.py",  # relais local du banc harnais (AD-21) : amont Ollama
            },
        ),
        # SDK des juges cloud (AD-15) : judge/ seulement.
        ("anthropic", {"judge/haiku.py"}),
        ("openai", {"judge/mimo.py"}),
        ("yaml", {"common/config.py"}),
        # decision/schema.py : qb.decision/1 et qb.decision_manifest/1 (exception d'AD-20) ;
        # agents/schema.py : qb.agent_*/1 (exception d'AD-21).
        ("jsonschema", {"common/schemas.py", "decision/schema.py", "agents/schema.py"}),
        # Réseau des importeurs (AD-15) : un seul module télécharge les jeux publics.
        ("huggingface_hub", {"questions/importers/remote.py"}),
        ("datasets", {"questions/importers/remote.py"}),
        ("urllib.request", {"questions/importers/remote.py"}),
        ("nltk", {"questions/importers/nltk_data.py", "grading/nlp.py"}),
        ("langdetect", {"grading/registry.py"}),
        ("mpmath", set()),  # code emprunté seulement (envs/vendored/bfcl/math_api.py)
        ("pyarrow", {"questions/importers/jsonschemabench.py", "decision/importers/massive_fr.py"}),
        # Statistiques (AD-17) : stats/ seulement.
        ("numpy", STATS_MODULES),
        ("scipy", STATS_MODULES),
        ("statsmodels", STATS_MODULES),
    ],
)
def test_single_owner_of_each_library(library, owners):
    importers = {
        _rel(path)
        for path in _package_modules()
        if any(
            module == library or module.startswith(library + ".")
            for module in _absolute_imports(path)
        )
    }
    assert importers <= owners, f"{library} importé hors de {owners} : {importers - owners}"


def test_json_dumps_only_in_canonical():
    """Seul ``common/canonical.py`` sérialise du JSON (AD-4)."""
    offenders = []
    for path in _package_modules():
        if _rel(path) == "common/canonical.py":
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in ("dumps", "dump")
                and getattr(node.func.value, "id", None) == "json"
            ):
                offenders.append(f"{_rel(path)}:{node.lineno}")
    assert not offenders


def test_text_open_calls_pass_utf8_encoding():
    """Tout ``open()``, ``.open()``, ``.read_text()`` ou ``.write_text()`` texte passe
    ``encoding="utf-8"`` (convention « Encodage ») ; le mode binaire et ``os.open`` (descripteur
    brut) sont exceptés."""
    offenders = []
    for path in _package_modules():
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if isinstance(func, ast.Name) and func.id == "open":
                mode_index = 1  # open(fichier, mode)
            elif isinstance(func, ast.Attribute) and func.attr == "open":
                if getattr(func.value, "id", None) == "os":
                    continue
                mode_index = 0  # Path.open(mode)
            elif isinstance(func, ast.Attribute) and func.attr in ("read_text", "write_text"):
                mode_index = None
            else:
                continue
            mode = None
            if mode_index is not None and len(node.args) > mode_index:
                mode = node.args[mode_index]
            mode = next((kw.value for kw in node.keywords if kw.arg == "mode"), mode)
            if isinstance(mode, ast.Constant) and "b" in str(mode.value):
                continue
            encoding = next((kw.value for kw in node.keywords if kw.arg == "encoding"), None)
            if not (isinstance(encoding, ast.Constant) and encoding.value == "utf-8"):
                offenders.append(f"{_rel(path)}:{node.lineno}")
    assert not offenders


def test_main_calls_disable_telemetry_before_package_imports():
    tree = ast.parse((PACKAGE / "__main__.py").read_text(encoding="utf-8"))
    call_line = next(
        node.lineno
        for node in tree.body
        if isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Call)
        and getattr(node.value.func, "id", None) == "disable_telemetry"
    )
    package_imports = [
        node.lineno
        for node in tree.body
        if isinstance(node, ast.ImportFrom)
        and (node.level > 0 or (node.module or "").startswith("slm_quality_bench"))
        and node.module != "slm_quality_bench.common.telemetry"
    ]
    assert all(line > call_line for line in package_imports)


def test_cli_help_exits_zero():
    env = {k: v for k, v in os.environ.items() if k != "PYTHONIOENCODING"}
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "slm_quality_bench", "--help"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")[-2000:]
    assert "qualité" in result.stdout.decode("utf-8")


def test_cli_without_command_prints_help_and_fails():
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "slm_quality_bench"],
        cwd=ROOT,
        capture_output=True,
        timeout=120,
    )
    assert result.returncode == 2
    assert b"usage" in result.stdout


def test_package_is_regular_and_top_level():
    """Le paquet ``slm_quality_bench`` est à la racine du dépôt, avec son ``__init__.py``."""
    assert PACKAGE.parent == ROOT
    assert (PACKAGE / "__init__.py").exists()


NETWORK_FREE = (
    "questions/build.py",
    "questions/pinned.py",
    "questions/house.py",
    "questions/multi_turn.py",
    "questions/set_builder.py",
    "questions/review.py",
    "questions/generators/__init__.py",
    "questions/generators/oneruler_fr.py",
    "questions/generators/var_math.py",
)


def _relative_imports(path: Path):
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.level > 0:
            yield node.module or ""


@pytest.mark.parametrize("name", NETWORK_FREE)
def test_story3_modules_never_reach_importers(name):
    """Générateurs, questions maison et construction du jeu : aucun import des importeurs
    (qui chargent ``huggingface_hub``), ni d'une bibliothèque réseau (AD-15)."""
    path = PACKAGE / name
    for module in _relative_imports(path):
        assert "importers" not in module.split("."), f"{name} importe {module}"
    for module in _absolute_imports(path):
        root = module.split(".")[0]
        assert root not in ("huggingface_hub", "datasets", "urllib", "httpx2", "stanza")


def test_only_the_bfcl_importer_of_questions_reaches_envs():
    """Spine, sens des dépendances : ``questions/`` n'importe ``envs/`` que par
    ``multi_turn.py`` (rejeu de la cible pour l'estimation du contexte, AD-5)."""
    importers = {
        _rel(path)
        for path in _package_modules()
        if _rel(path).startswith("questions/")
        and any(
            module == "envs" or module.startswith("envs.") or module.split(".")[-1] == "envs"
            for module in _relative_imports(path)
        )
    }
    assert importers <= {"questions/multi_turn.py"}, importers


def test_var_math_never_calls_eval_or_exec():
    tree = ast.parse((PACKAGE / "questions/generators/var_math.py").read_text(encoding="utf-8"))
    calls = {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert not calls & {"eval", "exec", "compile", "__import__"}
