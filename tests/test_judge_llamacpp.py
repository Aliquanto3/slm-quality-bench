"""Juge local ``systemone`` servi par ``llama-server`` lancé par le banc (``server: llamacpp``,
piste décision story F) : configuration, empreintes des juges Ollama, lancement, contrôles,
manifeste, 501 et arrêt du serveur. Processus et transport simulés, aucun serveur réel."""

from __future__ import annotations

import contextlib
import json

import httpx2
import pytest

from slm_quality_bench.common import paths
from slm_quality_bench.common.config import ConfigError, load_judges
from slm_quality_bench.common.jsonl import read_jsonl
from slm_quality_bench.common.schemas import validate
from slm_quality_bench.judge import commands

from .judge_fakes import CAMPAIGN, FakeServer, build_campaign
from .llamacpp_fake import FakeLlamaServer

JUDGE_ID = "dec"
GGUF_BYTES = b"gguf-de-test"
GGUF_SHA = "53325882b8c481bd2a54c28d6d54731aaebdd4aa2cd95cd76bc194011edf4164"
PORT = 8123

# Empreintes des juges Ollama de judges.yaml relevées avant l'ajout de ``server`` (story F).
OLLAMA_HASHES = {
    "winnow": "e0f39e2899d09bee65c3cd16d612e5220add3844b4c0596c1344e2b4f14a6e0f",
    "laya-ml": "73f1d92546fcca5903cfe91a8c3a79378da5f06dd7a4982c9f8164f6fbc65d1a",
    "d1-omni": "faa90b5eab4408b1b97a88ef03b79d3ebec315fa961c842a6af50508f7e10242",
    "kev-08b": "8f6de0cd953fa5ac9348eee335f806dd178c5ee5b97395079b9cebc516490903",
}


def _yaml(tmp_path, *, sha=GGUF_SHA, extra="", ngl=99, binary="llama-server.exe"):
    gguf = tmp_path / "decision.gguf"
    gguf.write_bytes(GGUF_BYTES)
    if not (tmp_path / binary).exists():
        (tmp_path / binary).write_bytes(b"")  # binaire simulé : seule sa présence est contrôlée
    lines = [
        "judges:",
        f"  {JUDGE_ID}:",
        "    kind: systemone",
        "    local: true",
        "    model: dec-model",
        "    server: llamacpp",
        f"    binary: {json.dumps(str(tmp_path / binary))}",
        "    build: b13097",
        f"    gguf: {json.dumps(str(gguf))}",
        f"    ngl: {ngl}",
    ]
    if sha is not None:
        lines.append(f'    weights_sha256: "{sha}"')
    lines.append(extra)
    return "\n".join(lines) + "\n", gguf


def _load(tmp_path, **kwargs):
    text, _ = _yaml(tmp_path, **kwargs)
    path = tmp_path / "judges.yaml"
    path.write_text(text, encoding="utf-8")
    return load_judges(path)


# --- Configuration -----------------------------------------------------------------------


def test_llamacpp_judge_defaults_and_settings(tmp_path):
    judge = _load(tmp_path)[JUDGE_ID]
    assert judge.server == "llamacpp"
    assert judge.endpoint is None
    assert judge.options["ctx"] == 8192
    assert judge.options["wait_s"] == 600.0
    assert judge.settings == {
        "local": True,
        "threshold": 0.5,
        "server": "llamacpp",
        "build": "b13097",
        "ngl": 99,
        "ctx": 8192,
        "max_attempts": 3,
    }
    assert "ollama_url" not in judge.options and "unload_after" not in judge.options


@pytest.mark.parametrize(
    ("extra", "key"),
    [
        ("    ollama_url: http://127.0.0.1:11434", "ollama_url"),
        ("    endpoint: http://127.0.0.1:8080", "endpoint"),
        ("    unload_after: false", "unload_after"),
    ],
)
def test_llamacpp_judge_refuses_ollama_keys(tmp_path, extra, key):
    with pytest.raises(ConfigError, match=key):
        _load(tmp_path, extra=extra)


def test_llamacpp_judge_requires_weights_sha256(tmp_path):
    with pytest.raises(ConfigError, match="weights_sha256"):
        _load(tmp_path, sha=None)


def test_llamacpp_judge_accepts_null_endpoint(tmp_path):
    assert _load(tmp_path, extra="    endpoint: null")[JUDGE_ID].endpoint is None


@pytest.mark.parametrize(
    ("extra", "key"),
    [
        ("    ctx: 0", "ctx"),
        ("    wait_s: -1", "wait_s"),
    ],
)
def test_llamacpp_judge_refuses_invalid_values(tmp_path, extra, key):
    with pytest.raises(ConfigError, match=key):
        _load(tmp_path, extra=extra)


def test_judge_refuses_unknown_server(tmp_path):
    text, _ = _yaml(tmp_path)
    path = tmp_path / "judges.yaml"
    path.write_text(text.replace("server: llamacpp", "server: vllm"), encoding="utf-8")
    with pytest.raises(ConfigError, match=r"server : une valeur de \['ollama', 'llamacpp'\]"):
        load_judges(path)


def test_llamacpp_judge_refuses_negative_ngl_and_relative_paths(tmp_path):
    with pytest.raises(ConfigError, match="ngl"):
        _load(tmp_path, ngl=-1)
    text, _ = _yaml(tmp_path)
    path = tmp_path / "judges.yaml"
    path.write_text(
        text.replace(json.dumps(str(tmp_path / "llama-server.exe")), '"llama-server"'),
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="binary : chemin absolu"):
        load_judges(path)


def test_ollama_judge_refuses_llamacpp_keys(tmp_path):
    path = tmp_path / "judges.yaml"
    path.write_text(
        "judges:\n  o:\n    kind: systemone\n    local: true\n"
        "    endpoint: http://127.0.0.1:11434\n    model: m\n    ngl: 0\n",
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="ngl"):
        load_judges(path)


def test_hash_follows_server_build_ngl_ctx_but_not_binary_or_wait(tmp_path):
    base = _load(tmp_path)[JUDGE_ID].config_hash
    assert _load(tmp_path, binary="autre.exe")[JUDGE_ID].config_hash == base
    assert _load(tmp_path, extra="    wait_s: 30")[JUDGE_ID].config_hash == base
    assert _load(tmp_path, ngl=0)[JUDGE_ID].config_hash != base
    assert _load(tmp_path, extra="    ctx: 4096")[JUDGE_ID].config_hash != base


def test_existing_ollama_judges_keep_their_config_hash():
    judges = load_judges(paths.judges_config_path())
    assert {name: judges[name].config_hash for name in OLLAMA_HASHES} == OLLAMA_HASHES
    for name in OLLAMA_HASHES:
        assert judges[name].server == "ollama"
        assert "server" not in judges[name].settings


def test_resolve_judge_accepts_llamacpp_without_endpoint(tmp_path, monkeypatch):
    text, _ = _yaml(tmp_path)
    path = tmp_path / "judges.yaml"
    path.write_text(text, encoding="utf-8")
    monkeypatch.setattr(paths, "judges_config_path", lambda: path)
    assert commands.resolve_judge(JUDGE_ID).server == "llamacpp"


# --- Commande judge ----------------------------------------------------------------------


class Combined:
    """Transport unique du banc : ``/health`` et ``/props`` vont à llama-server, le reste au
    faux service du juge (``/v1/systemone``, ``/api/*`` d'Ollama). La sonde (question
    ``probe``) est gardée dans ``probes`` et reçoit ``probe_status`` (200 : une réponse valide)."""

    def __init__(self, llama: FakeLlamaServer, judge: FakeServer) -> None:
        self.llama, self.judge = llama, judge
        self.hosts: list[tuple[str, str]] = []
        self.probes: list[dict] = []
        self.probe_status = 200

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.hosts.append((request.url.path, request.url.netloc.decode()))
        if request.url.path in ("/health", "/props"):
            return self.llama(request)
        if request.url.path == "/v1/systemone":
            body = json.loads(request.content)
            if list(body["questions"]) == ["probe"]:
                self.probes.append(body)
                if self.probe_status != 200:
                    return httpx2.Response(self.probe_status, json={"error": "x"})
                return httpx2.Response(
                    200, json={"answers": {"probe": {"type": "noul", "noul": 1.0}}}
                )
        return self.judge(request)


class Bench:
    def __init__(self, llama, judge, combined, setup) -> None:
        self.llama, self.judge, self.combined, self.setup = llama, judge, combined, setup


@pytest.fixture
def bench(tmp_path, monkeypatch):
    llama, judge = FakeLlamaServer(), FakeServer()
    combined = Combined(llama, judge)
    monkeypatch.setattr(commands, "make_transport", lambda: httpx2.MockTransport(combined))
    monkeypatch.setattr(commands, "make_server_process_factory", lambda: llama.process_factory)
    monkeypatch.setattr(commands, "make_server_port", lambda: PORT)
    monkeypatch.setattr(commands, "SLEEP", lambda seconds: None)
    setup = lambda **kw: _setup(tmp_path, monkeypatch, **kw)  # noqa: E731
    yield Bench(llama, judge, combined, setup)
    from slm_quality_bench.common.logs import setup_logging

    setup_logging("test", None)


def _setup(tmp_path, monkeypatch, **kwargs):
    text, gguf = _yaml(tmp_path, **kwargs)
    path = tmp_path / "judges.yaml"
    path.write_text(text, encoding="utf-8")
    monkeypatch.setattr(paths, "judges_config_path", lambda: path)
    return gguf


def _run():
    from slm_quality_bench.__main__ import main

    return main(["judge", "--campaign", CAMPAIGN, "--judge", JUDGE_ID])


def _lines():
    return read_jsonl(paths.judgment_path(CAMPAIGN, JUDGE_ID))


def test_judge_launches_server_judges_everything_and_stops_it(bench, tmp_path, monkeypatch):
    llama, judge, combined = bench.llama, bench.judge, bench.combined
    gguf = bench.setup()
    campaign = build_campaign()
    assert _run() == 0
    assert llama.processes[0].argv == [
        str(tmp_path / "llama-server.exe"),
        "-m",
        str(gguf),
        "-c",
        "8192",
        "-ngl",
        "99",
        "--parallel",
        "1",
        "--host",
        "127.0.0.1",
        "--port",
        str(PORT),
    ]
    assert sorted(line["key"] for line in _lines()) == campaign["expected_keys"]
    assert llama.processes[0].terminated
    assert not (paths.campaign_dir(CAMPAIGN) / "llamacpp.pid").exists()
    systemone_hosts = {host for path, host in combined.hosts if path == "/v1/systemone"}
    assert systemone_hosts == {f"127.0.0.1:{PORT}"}
    manifest = json.loads(
        paths.judgment_manifest_path(CAMPAIGN, JUDGE_ID).read_text(encoding="utf-8")
    )
    validate(manifest)
    blocking = manifest["blocking"]["judge"]
    assert blocking["server_version"] == "llamacpp-b13097-99cb21352"
    assert blocking["weights_sha256"] == GGUF_SHA
    assert blocking["endpoint"] == "llama-server://127.0.0.1"  # sans port, stable
    assert blocking["settings"]["server"] == "llamacpp"
    assert judge.unloads == []  # Ollama n'est pas touché


def test_ngl_zero_runs_on_cpu(bench):
    llama = bench.llama
    bench.setup(ngl=0)
    build_campaign(writing=1)
    assert _run() == 0
    argv = llama.processes[0].argv
    assert argv[argv.index("-ngl") : argv.index("-ngl") + 2] == ["-ngl", "0"]
    assert argv[-2:] == ["--device", "none"]


def test_sha256_mismatch_refuses_without_launching(bench, capsys):
    llama = bench.llama
    bench.setup(sha="0" * 64)
    build_campaign(writing=1)
    with contextlib.nullcontext():
        assert _run() == 2
    assert llama.processes == []
    assert "sha256 du GGUF" in capsys.readouterr().err
    assert not paths.judgment_path(CAMPAIGN, JUDGE_ID).exists()


def test_status_501_stops_with_code_2_and_stops_server(bench, capsys):
    llama, judge = bench.llama, bench.judge
    bench.setup()
    build_campaign(writing=1)
    bench.combined.probe_status = 501
    with contextlib.nullcontext():
        assert _run() == 2
    assert "decision.type" in capsys.readouterr().err
    assert not paths.judgment_path(CAMPAIGN, JUDGE_ID).exists()
    # Sonde avant le manifeste : rien d'écrit, une seule requête, sans donnée de campagne.
    assert not paths.judgment_manifest_path(CAMPAIGN, JUDGE_ID).exists()
    assert judge.systemone_bodies() == []
    (body,) = bench.combined.probes
    assert body["state"] == "Réponse à évaluer : Paris est la capitale de la France."
    assert list(body["questions"]) == ["probe"]
    assert llama.processes[0].terminated


def test_gguf_replaced_after_501_resumes(bench):
    llama, judge = bench.llama, bench.judge
    bench.setup()
    build_campaign(writing=1)
    bench.combined.probe_status = 501
    assert _run() == 2
    # Nouveau GGUF (autre sha256, écrit en dur) : aucun manifeste antérieur ne bloque la reprise.
    gguf = bench.setup(sha="e996f291499ef4190e47d296e2d958987f3dbc7be497f56aabb63c3a629cdab6")
    gguf.write_bytes(b"autre")
    bench.combined.probe_status = 200
    assert _run() == 0
    assert len(judge.systemone_bodies()) == 1
    assert len(llama.processes) == 2


def test_missing_binary_is_refused_with_code_2(bench, tmp_path, capsys):
    llama = bench.llama
    bench.setup()
    (tmp_path / "llama-server.exe").unlink()
    build_campaign(writing=1)
    assert _run() == 2
    assert "binary introuvable" in capsys.readouterr().err
    assert llama.processes == []


def test_launch_oserror_is_a_clean_launch_error(bench, monkeypatch, capsys):
    bench.setup()
    build_campaign(writing=1)

    def refuse(argv, log_path):
        raise PermissionError("accès refusé")

    monkeypatch.setattr(commands, "make_server_process_factory", lambda: refuse)
    assert _run() == 1
    assert "llama-server inutilisable (accès refusé)" in capsys.readouterr().err


class _Stubborn:
    """Processus qui ne meurt pas : ``wait`` dépasse toujours son délai."""

    pid = 4321
    terminated = False

    def poll(self):
        return None

    def terminate(self):
        self.terminated = True

    def kill(self):
        pass

    def wait(self, timeout=None):
        import subprocess

        raise subprocess.TimeoutExpired("llama-server", timeout)


def test_unstoppable_server_does_not_mask_the_original_error(bench, monkeypatch, capsys):
    llama, judge = bench.llama, bench.judge
    bench.setup()
    build_campaign(writing=1)
    stubborn = _Stubborn()

    def factory(argv, log_path):
        llama.process_factory(argv, log_path)
        return stubborn

    monkeypatch.setattr(commands, "make_server_process_factory", lambda: factory)

    def fail(body, fake):
        raise RuntimeError("panne")

    judge.responder = fail
    with pytest.raises(RuntimeError, match="panne"):
        commands.judge_campaign(CAMPAIGN, JUDGE_ID)
    assert stubborn.terminated
    assert "ne s'arrête pas" in capsys.readouterr().err  # journalisé, pas levé


def test_unstoppable_server_after_success_is_a_launch_error(bench, monkeypatch, capsys):
    llama = bench.llama
    bench.setup()
    build_campaign(writing=1)
    stubborn = _Stubborn()

    def factory(argv, log_path):
        llama.process_factory(argv, log_path)
        return stubborn

    monkeypatch.setattr(commands, "make_server_process_factory", lambda: factory)
    assert _run() == 1
    assert "ne s'arrête pas" in capsys.readouterr().err


@pytest.mark.parametrize("failure", [RuntimeError("panne"), KeyboardInterrupt()])
def test_server_is_stopped_on_error_and_interrupt(bench, failure):
    llama, judge = bench.llama, bench.judge
    bench.setup()
    build_campaign(writing=1)

    def fail(body, fake):
        raise failure  # la sonde passe (Combined), le jugement échoue

    judge.responder = fail
    with pytest.raises(type(failure)):
        commands.judge_campaign(CAMPAIGN, JUDGE_ID)
    assert llama.processes[0].terminated


def test_model_loaded_in_ollama_refuses_before_launch(bench):
    llama, judge = bench.llama, bench.judge
    bench.setup()
    build_campaign(writing=1)
    judge.loaded = ["autre:latest"]
    assert _run() == 1
    assert llama.processes == []


def test_server_dying_at_launch_is_a_launch_error(bench, capsys):
    llama = bench.llama
    bench.setup()
    build_campaign(writing=1)
    llama.exit_on_launch = True
    with contextlib.nullcontext():
        assert _run() == 1
    assert "au lancement (code 3)" in capsys.readouterr().err
    assert not (paths.campaign_dir(CAMPAIGN) / "llamacpp.pid").exists()


def test_other_build_is_refused_and_server_stopped(bench, capsys):
    llama = bench.llama
    bench.setup()
    build_campaign(writing=1)
    llama.build_info = "b9999-abcdef"
    with contextlib.nullcontext():
        assert _run() == 1
    assert "b9999-abcdef" in capsys.readouterr().err
    assert llama.processes[0].terminated
