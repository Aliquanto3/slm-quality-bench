"""Contrat du banc harnais (AD-21) : schémas ``qb.agent_*``, verdicts, manifeste bloquant."""

import json

import pytest

from slm_quality_bench.agents import schema
from slm_quality_bench.agents.schema import (
    AgentSchemaError,
    VerifierResult,
    build_manifest,
    ensure_manifest,
    is_success,
    output_tail,
    read_requests,
    read_runs,
    run_key,
    validate_manifest,
    validate_request,
    validate_run,
    validate_task,
)
from slm_quality_bench.common.manifest import ManifestMismatchError
from tests.factories import HASH_A, HASH_B

KEY = "pi|qwen3.5:4b|fichiers-01|2"


def run(**changes):
    record = {
        "schema": "qb.agent_run/1",
        "key": KEY,
        "manifest": HASH_A,
        "campaign": "agents-bureau-20261222",
        "harness": "pi",
        "harness_version": "0.71.0",
        "model": "qwen3.5:4b",
        "model_digest": "2a5d0e2b1c3f",
        "task_id": "fichiers-01",
        "task_hash": HASH_B,
        "family": "fichiers",
        "level": 1,
        "pass_no": 2,
        "started_at": "2026-12-22T08:00:00Z",
        "ended_at": "2026-12-22T08:01:30Z",
        "wall_s": 90.2,
        "exit_code": 0,
        "verdict": "reussi",
        "near_miss": None,
        "invalid_reason": None,
        "detail": None,
        "bench_error": None,
        "requests": 4,
        "tokens_in": 12000,
        "tokens_out": 300,
        "max_request_tokens": 5100,
        "egress": [],
        "outside_writes": [],
        "output_tail": "fini",
    }
    record.update(changes)
    return record


def request(**changes):
    record = {
        "schema": "qb.agent_request/1",
        "key": f"{KEY}|1",
        "run_key": KEY,
        "rank": 1,
        "at": "2026-12-22T08:00:05Z",
        "tokens_in": 5100,
        "tokens_out": 80,
        "duration_s": 3.4,
        "http_status": 200,
        "model_asked": "pi-model",
        "model_served": "qwen3.5:4b",
    }
    record.update(changes)
    return record


def task(**changes):
    record = {
        "schema": "qb.agent_task/1",
        "id": "fichiers-01",
        "kind": "bureau",
        "family": "fichiers",
        "level": 1,
        "instruction": "Crée liste.txt.",
    }
    record.update(changes)
    return {key: value for key, value in record.items() if value is not None}


SOURCE = {"repo": "Aliquanto3/slm-quality-bench", "commit": "5beb9c7", "license": "Apache-2.0"}


def manifest(**changes):
    args = {
        "campaign": "agents-bureau-20261222",
        "kind": "bureau",
        "harnesses": {"pi": "0.71.0", "temoin": "1"},
        "ollama_version": "0.40.2",
        "models": [{"id": "qwen3.5:4b", "digest": "2a5d0e2b1c3f"}],
        "tasks_hash": HASH_A,
        "machine": "tour-rtx3050",
        "informative": {},
        "code_hash": HASH_B,
    }
    args.update(changes)
    return build_manifest(**args)


# --- Constantes ------------------------------------------------------------------------------


def test_shared_constants():
    assert schema.HARNESSES == (
        "temoin",
        "pi",
        "mini_swe_agent",
        "codeaf",
        "copilot",
        "goose",
        "codex",
        "opencode",
        "vibe",
        "claude_code",
    )
    assert schema.VERDICTS == ("reussi", "presque", "echec", "hors_delai", "invalide")
    assert schema.DEFAULT_TIMEOUT_S == {"bureau": 600, "code": 1200}
    assert (schema.NUM_CTX, schema.PASSES, schema.MODEL_CAP_H) == (16384, 3, 24)


def test_success_counts_only_reussi():
    assert [is_success(v) for v in schema.VERDICTS] == [True, False, False, False, False]
    with pytest.raises(AgentSchemaError, match="verdict 'ok' hors liste"):
        is_success("ok")


def test_paths(monkeypatch, tmp_path):
    assert (
        schema.agent_runs_path("c1")
        == tmp_path / "quality_bench_data/agent-campaigns/c1/runs.jsonl"
    )
    assert schema.agent_requests_path("c1").name == "requests.jsonl"
    assert schema.agent_manifest_path("c1").name == "manifest.json"
    assert schema.private_tasks_root() == tmp_path / "quality_bench_data/agent-tasks"
    monkeypatch.delenv("QUALITY_BENCH_AGENT_RUNS", raising=False)
    assert str(schema.agent_runs_root()) == r"C:\tools\harnais\runs"
    monkeypatch.setenv("QUALITY_BENCH_AGENT_RUNS", str(tmp_path / "runs"))
    assert schema.agent_runs_root() == tmp_path / "runs"
    with pytest.raises(ValueError, match="identifiant de campagne invalide"):
        schema.agent_runs_path("../x")


# --- Tâche -----------------------------------------------------------------------------------


def test_task_valid_bureau_and_code():
    validate_task(task())
    validate_task(task(level=2, trap=True, timeout_s=300))
    validate_task(
        task(
            id="code-n2-03",
            kind="code",
            family="code",
            level="N2",
            source=SOURCE | {"private": False},
        )
    )


@pytest.mark.parametrize(
    "changes, message",
    [
        (
            {"schema": "qb.agent_task/2"},
            "schéma inconnu de cette version du banc : 'qb.agent_task/2'",
        ),
        ({"kind": "bureautique"}, "kind : valeur 'bureautique' hors liste"),
        ({"family": "code"}, "famille 'code' hors liste pour une tâche bureau"),
        ({"level": "N1"}, "niveau 'N1' hors liste pour une tâche bureau"),
        ({"level": 3}, "level : valeur 3 hors liste"),
        ({"id": "tableurs-01"}, "identifiant 'tableurs-01' : forme attendue fichiers-nn"),
        ({"id": "fichiers-1"}, "id : valeur 'fichiers-1' hors du motif"),
        ({"instruction": None}, "champ requis absent : instruction"),
        ({"extra": 1}, "champ inconnu : extra"),
        ({"source": SOURCE | {"private": False}}, "tâche de bureau avec « source »"),
    ],
)
def test_task_refused(changes, message):
    with pytest.raises(AgentSchemaError, match=message):
        validate_task(task(**changes))


def test_code_task_needs_source_and_matching_id():
    code = task(id="code-n2-03", kind="code", family="code", level="N2")
    with pytest.raises(AgentSchemaError, match="tâche de code sans « source »"):
        validate_task(code)
    with pytest.raises(AgentSchemaError, match="forme attendue code-n1-nn"):
        validate_task(code | {"level": "N1", "source": SOURCE | {"private": True}})


# --- Ligne de passage ------------------------------------------------------------------------


def test_run_roundtrip(tmp_path):
    rows = [
        run(),
        run(
            key="pi|qwen3.5:4b|fichiers-01|3",
            pass_no=3,
            verdict="presque",
            near_miss="bom",
            detail="forme fautive : bom",
        ),
        run(
            key="pi|qwen3.5:4b|fichiers-01|1",
            pass_no=1,
            verdict="invalide",
            invalid_reason="egress",
            egress=["api.example.org:443"],
            exit_code=None,
        ),
        run(
            key="codex|qwen3.5:4b|fichiers-01|1",
            harness="codex",
            pass_no=1,
            verdict="invalide",
            invalid_reason="bench_error",
            bench_error="relais arrêté",
            requests=None,
            tokens_in=None,
            tokens_out=None,
            max_request_tokens=None,
        ),
    ]
    path = tmp_path / "runs.jsonl"
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), "utf-8")
    assert read_runs(path) == rows
    assert read_runs(tmp_path / "absent.jsonl") == []


@pytest.mark.parametrize(
    "changes, message",
    [
        (
            {"schema": "qb.agent_run/2"},
            "schéma inconnu de cette version du banc : 'qb.agent_run/2'",
        ),
        ({"verdict": "ok"}, r"verdict : valeur 'ok' hors liste \(admises : reussi, presque"),
        ({"harness": "aider"}, "harness : valeur 'aider' hors liste"),
        ({"pass_no": 4}, "pass_no : valeur 4 hors bornes"),
        ({"pass_no": True}, "pass_no : type bool au lieu de integer"),
        ({"started_at": "2026-12-22 08:00:00"}, "started_at : valeur .* hors du motif"),
        ({"key": "pi|qwen3.5:4b|fichiers-01|1"}, "clé 'pi|qwen3.5:4b|fichiers-01|1' au lieu de"),
        ({"verdict": "presque"}, "« near_miss » renseigné si et seulement si presque"),
        ({"near_miss": "bom"}, "« near_miss » renseigné si et seulement si presque"),
        ({"verdict": "presque", "near_miss": "casse"}, "near_miss : valeur 'casse' hors liste"),
        ({"verdict": "invalide"}, "« invalid_reason » renseigné si et seulement si invalide"),
        (
            {"verdict": "invalide", "invalid_reason": "bench_error"},
            "« bench_error » renseigné si et seulement si invalid_reason = bench_error",
        ),
        ({"egress": ["1.2.3.4:443"]}, "verdict invalide, motif egress attendu"),
        (
            {"verdict": "invalide", "invalid_reason": "egress", "outside_writes": ["C:/x"]},
            "motif outside_write attendu",
        ),
        ({"outside_writes": ["C:/x"]}, "motif outside_write attendu"),
        (
            {"verdict": "invalide", "invalid_reason": "outside_write"},
            "motif outside_write sans relevé",
        ),
        ({"output_tail": "é" * 2049}, "« output_tail » dépasse 4096 octets"),
        ({"detail": "x" * 501}, "detail : longueur hors bornes"),
        # Famille, niveau et identifiant recoupés comme dans task.yaml (code : niveau N1 à N3).
        ({"family": "code"}, "niveau 1 hors liste pour une tâche code"),
        ({"level": "N1"}, "niveau 'N1' hors liste pour une tâche bureau"),
        ({"family": "tableurs"}, "identifiant 'fichiers-01' : forme attendue tableurs-nn"),
        # Saut de ligne final refusé par les motifs (``$`` de Python l'accepterait).
        ({"task_hash": HASH_B + "\n"}, "task_hash : valeur .* hors du motif"),
        ({"started_at": "2026-12-22T08:00:00Z\n"}, "started_at : valeur .* hors du motif"),
    ],
)
def test_run_refused(changes, message):
    with pytest.raises(AgentSchemaError, match=message):
        validate_run(run(**changes))


def test_run_code_task_identity():
    code = {"task_id": "code-n2-01", "family": "code", "level": "N2"}
    validate_run(run(key="pi|qwen3.5:4b|code-n2-01|2", **code))
    with pytest.raises(AgentSchemaError, match="forme attendue code-n3-nn"):
        validate_run(run(key="pi|qwen3.5:4b|code-n2-01|2", **(code | {"level": "N3"})))


def test_unknown_optional_fields_ignored(tmp_path):
    """REVIEW §1 : un champ facultatif ajouté n'incrémente pas la version ; un ancien lecteur
    l'ignore (lignes et manifeste). ``task.yaml`` reste fermé (faute de frappe)."""
    validate_run(run(gpu_temp_c=71))
    validate_request(request(cache_hit=True))
    built = manifest()
    built["blocking"]["relay_version"] = "2"
    built["blocking"]["models"][0]["quant"] = "Q4_K_M"
    built["extra"] = {"note": "x"}
    validate_manifest(built)
    with pytest.raises(AgentSchemaError, match="champ inconnu : timout_s"):
        validate_task(task(timout_s=300))


def test_run_reader_names_line(tmp_path):
    path = tmp_path / "runs.jsonl"
    lines = [json.dumps(run()), json.dumps(run(schema="qb.agent_run/2"))]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(AgentSchemaError, match="runs.jsonl ligne 2 : schéma inconnu"):
        read_runs(path)


def test_run_key():
    assert run_key("pi", "hf.co/unsloth/Bolt-E4B-GGUF:UD-Q4_K_XL", "code-n1-01", 3) == (
        "pi|hf.co/unsloth/Bolt-E4B-GGUF:UD-Q4_K_XL|code-n1-01|3"
    )
    with pytest.raises(AgentSchemaError, match="élément de clé invalide"):
        run_key("pi", "a|b", "fichiers-01", 1)


def test_output_tail_bounded():
    assert output_tail(b"abc") == "abc"
    tail = output_tail(b"x" * 10 + "é".encode() * 3000)
    assert len(tail.encode("utf-8")) <= 4096
    assert tail == "é" * 2048
    # coupure au milieu d'un caractère : remplacé, puis retiré pour tenir dans la borne
    cut = output_tail(b"x" + "é".encode() * 2048)
    assert len(cut.encode("utf-8")) <= 4096 and cut.endswith("é")
    # octets invalides : U+FFFD (3 octets chacun), recoupé à la borne sans caractère tronqué
    assert output_tail(b"\xff" * 5000) == "\ufffd" * 1365


# --- Verdict du vérificateur -----------------------------------------------------------------


def test_verifier_result_rules():
    assert VerifierResult.success() == VerifierResult("reussi")
    assert VerifierResult.near("bom", "BOM") == VerifierResult("presque", "bom", "BOM")
    assert VerifierResult.failure("absent").detail == "absent"
    with pytest.raises(AgentSchemaError, match="hors_delai et invalide : runner seul"):
        VerifierResult("hors_delai")
    with pytest.raises(AgentSchemaError, match="verdict de vérificateur 'ok' hors liste"):
        VerifierResult("ok")
    with pytest.raises(AgentSchemaError, match="motif « near_miss » requis pour presque"):
        VerifierResult("presque")
    with pytest.raises(AgentSchemaError, match="motif « near_miss » requis"):
        VerifierResult("echec", "bom")
    with pytest.raises(AgentSchemaError, match="motif 'casse' hors liste"):
        VerifierResult.near("casse")
    with pytest.raises(AgentSchemaError, match="détail de plus de 500 caractères"):
        VerifierResult.failure("x" * 501)


# --- Requête au relais -----------------------------------------------------------------------


def test_request_roundtrip(tmp_path):
    rows = [
        request(),
        request(
            key=f"{KEY}|2",
            rank=2,
            http_status=None,
            tokens_in=None,
            tokens_out=None,
            model_asked=None,
            model_served=None,
            endpoint="/v1/chat/completions",
            rewrites=["model", "no_think"],
        ),
    ]
    path = tmp_path / "requests.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    assert read_requests(path) == rows


@pytest.mark.parametrize(
    "changes, message",
    [
        ({"schema": "qb.agent_request/2"}, "schéma inconnu de cette version du banc"),
        ({"key": f"{KEY}|9"}, r"clé .* au lieu de 'pi\|qwen3.5:4b\|fichiers-01\|2\|1'"),
        ({"rank": 0}, "rank : valeur 0 hors bornes"),
        ({"http_status": 42}, "http_status : valeur 42 hors bornes"),
        ({"at": "2026-12-22T08:00:05Z\n"}, "at : valeur .* hors du motif"),
    ],
)
def test_request_refused(changes, message):
    with pytest.raises(AgentSchemaError, match=message):
        validate_request(request(**changes))


# --- Manifeste -------------------------------------------------------------------------------


def test_manifest_built_with_defaults():
    built = manifest()
    blocking = built["blocking"]
    assert built["schema"] == "qb.agent_manifest/1"
    assert blocking["harnesses"] == [
        {"id": "pi", "version": "0.71.0"},
        {"id": "temoin", "version": "1"},
    ]
    assert (blocking["num_ctx"], blocking["passes"], blocking["timeout_s"]) == (16384, 3, 600)
    assert (blocking["model_cap_h"], blocking["kind"]) == (24, "bureau")
    assert manifest(kind="code")["blocking"]["timeout_s"] == 1200


def test_manifest_models_sorted(tmp_path):
    """L'ordre des modèles rendu par Ollama ne refuse pas une reprise."""
    models = [{"id": "qwen3.5:4b", "digest": "1"}, {"id": "gemma3:4b", "digest": "2"}]
    built = manifest(models=models)
    assert [model["id"] for model in built["blocking"]["models"]] == ["gemma3:4b", "qwen3.5:4b"]
    path = tmp_path / "manifest.json"
    ensure_manifest(path, built)
    assert ensure_manifest(path, manifest(models=list(reversed(models))))["blocking"] == (
        built["blocking"]
    )


@pytest.mark.parametrize("orphan", ["runs.jsonl", "requests.jsonl"])
def test_manifest_missing_with_lines_refused(tmp_path, orphan):
    path = tmp_path / "c" / "manifest.json"
    path.parent.mkdir()
    (path.parent / orphan).write_text("", encoding="utf-8")
    with pytest.raises(ManifestMismatchError, match=f"Reprise refusée : {orphan} présent"):
        ensure_manifest(path, manifest())
    assert not path.exists()


def test_manifest_roundtrip_and_resume(tmp_path):
    path = tmp_path / "c" / "manifest.json"
    first = manifest()
    assert ensure_manifest(path, first) == first
    assert json.loads(path.read_text(encoding="utf-8")) == first
    again = manifest(informative={"python": "3.14.2"})  # partie informative : non bloquante
    assert ensure_manifest(path, again) == first


@pytest.mark.parametrize(
    "changes, field",
    [
        ({"harnesses": {"pi": "0.72.0", "temoin": "1"}}, "blocking.harnesses[0].version"),
        (
            {"models": [{"id": "qwen3.5:4b", "digest": "ffffffffffff"}]},
            "blocking.models[0].digest",
        ),
        ({"ollama_version": "0.40.3"}, "blocking.ollama_version"),
        ({"tasks_hash": HASH_B}, "blocking.tasks_hash"),
        ({"code_hash": HASH_A}, "blocking.code_hash"),
        ({"passes": 1}, "blocking.passes"),
    ],
)
def test_manifest_resume_refused(tmp_path, changes, field):
    path = tmp_path / "manifest.json"
    ensure_manifest(path, manifest())
    with pytest.raises(ManifestMismatchError, match="Reprise refusée") as caught:
        ensure_manifest(path, manifest(**changes))
    assert caught.value.path == field


def test_manifest_refused_values():
    with pytest.raises(AgentSchemaError, match="harnesses/0/id : valeur 'aider' hors liste"):
        manifest(harnesses={"aider": "1"})
    with pytest.raises(AgentSchemaError, match="identifiant en double dans models"):
        manifest(models=[{"id": "m", "digest": "1"}, {"id": "m", "digest": "2"}])
    bad = manifest()
    bad["schema"] = "qb.agent_manifest/2"
    with pytest.raises(AgentSchemaError, match="schéma inconnu"):
        validate_manifest(bad)


def test_check_harness_versions():
    built = manifest()
    schema.check_harness_versions(built, {"pi": "0.71.0", "temoin": "1"})
    with pytest.raises(ManifestMismatchError, match=r"harnesses\[pi\]\.version"):
        schema.check_harness_versions(built, {"pi": "0.70.0", "temoin": "1"})


def test_code_hash_ignores_task_data(tmp_path):
    package = tmp_path / "pkg"
    for relative in ("common/a.py", "agents/schema.py", "agents/tasks/__init__.py"):
        (package / relative).parent.mkdir(parents=True, exist_ok=True)
        (package / relative).write_text("x = 1\n", encoding="utf-8")
    before = schema.agents_code_hash(package)
    task_file = package / "agents/tasks/bureau/fichiers/fichiers-01/task.yaml"
    task_file.parent.mkdir(parents=True)
    task_file.write_text("id: fichiers-01\n", encoding="utf-8")
    assert schema.agents_code_hash(package) == before
    (package / "agents/schema.py").write_text("x = 2\n", encoding="utf-8")
    assert schema.agents_code_hash(package) != before
    (package / "agents/schema.py").write_bytes(b"x = 1\r\n")  # CRLF : même empreinte
    assert schema.agents_code_hash(package) == before


def test_run_egress_startup_is_optional_typed_and_bounded():
    """Correctif 11.9 : ``egress_startup`` facultatif, liste de textes, 50 au plus."""
    validate_run(run())
    validate_run(run(egress_startup=["models.dev:443"]))
    with pytest.raises(AgentSchemaError, match="egress_startup"):
        validate_run(run(egress_startup="models.dev:443"))
    with pytest.raises(AgentSchemaError, match="egress_startup"):
        validate_run(run(egress_startup=[f"h{i}:443" for i in range(51)]))


def test_prompt_chars_fields_are_optional_typed_and_bounded():
    """Correctif 11.9 : ``prompt_chars`` (requête, passage) et ``max_prompt_chars`` (passage)
    facultatifs, entiers positifs ou nuls, ``null`` accepté."""
    validate_run(run(prompt_chars=120, max_prompt_chars=80))
    validate_run(run(prompt_chars=None, max_prompt_chars=None))
    validate_request(request(prompt_chars=0))
    validate_request(request(prompt_chars=None))
    for bad in (-1, "12", 1.5):
        with pytest.raises(AgentSchemaError, match="prompt_chars"):
            validate_run(run(prompt_chars=bad))
        with pytest.raises(AgentSchemaError, match="prompt_chars"):
            validate_run(run(max_prompt_chars=bad))
        with pytest.raises(AgentSchemaError, match="prompt_chars"):
            validate_request(request(prompt_chars=bad))
