"""``generate`` et ``precheck`` sous llama.cpp (story 3.3, AD-19) : fabrique branchée, un
serveur par couple (modèle, ``num_ctx``), chauffe et ``warmups.jsonl``, lignes
``backend: llamacpp``, panne (un seul relancement), ``STOP``, contrôle de la version et
``llama-server`` resté vivant arrêté au démarrage. Faux serveur (``tests/llamacpp_fake.py``),
processus et commandes système simulés : aucun binaire, aucun GPU, aucun réseau."""

from __future__ import annotations

import hashlib
import json
import subprocess

import pytest
import yaml

from slm_quality_bench.common import paths
from slm_quality_bench.common.canonical import pretty_bytes
from slm_quality_bench.common.jsonl import read_jsonl, rewrite_jsonl
from slm_quality_bench.common.schemas import validate
from slm_quality_bench.generation import commands
from slm_quality_bench.llamacpp import client as llamacpp_client

from .grading_factories import questions
from .llamacpp_fake import FakeLlamaServer, sse

CAMPAIGN = "olala-test"
SET_ID = "small-llamacpp"
TAG = "llamacpp/olala:q4_k_m"
MIB = 1024 * 1024
IDLE_VRAM = 600 * MIB
MODEL_VRAM = 3100 * MIB
GGUF_BYTES = b"GGUF" + bytes(4092)
WARMUP = sse(content=["."])


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class FakeSystem:
    """``tasklist``/``ps`` et ``taskkill``/``kill`` simulés : ``alive`` = pid → nom."""

    def __init__(self, alive, events):
        self.alive = dict(alive)
        self.events = events
        self.commands = []

    def __call__(self, command, **kwargs):
        self.commands.append(command)
        program = command[0]
        if program == "tasklist":
            pid = int(command[2].removeprefix("PID eq "))
            name = self.alive.get(pid)
            out = (
                f'"{name}","{pid}","Console","1","95 000 K"\n'
                if name
                else "INFO: No tasks are running which match the specified criteria.\n"
            )
            return subprocess.CompletedProcess(command, 0, out, "")
        if program == "ps":
            name = self.alive.get(int(command[2]))
            return subprocess.CompletedProcess(command, 0 if name else 1, f"{name or ''}\n", "")
        if program in ("taskkill", "kill"):
            pid = int(command[2])
            self.events.append(("kill", pid))
            self.alive.pop(pid, None)
            return subprocess.CompletedProcess(command, 0, "", "")
        raise AssertionError(command)


@pytest.fixture
def env(tmp_path, monkeypatch):
    """Jeu de 3 questions (paliers 4096 puis 8192), campagne llama.cpp et faux serveur."""
    config_dir = tmp_path / "campaigns_yaml"
    config_dir.mkdir()
    monkeypatch.setattr(paths, "campaign_config_path", lambda c: config_dir / f"{c}.yaml")
    qs = questions()
    chosen = sorted((qs[name] for name in ("piaf", "bbeh", "var_math")), key=lambda q: q["id"])
    rewrite_jsonl(paths.set_questions_path(SET_ID), chosen)
    tracks = {"think_off": [q["id"] for q in chosen], "think_on": []}
    paths.set_tracks_path(SET_ID).write_bytes(pretty_bytes(tracks))
    binary = tmp_path / "llama-b13097" / "llama-server.exe"
    binary.parent.mkdir()
    binary.write_bytes(b"")
    gguf = tmp_path / "olala.gguf"
    gguf.write_bytes(GGUF_BYTES)
    sha = hashlib.sha256(GGUF_BYTES).hexdigest()
    doc = {
        "set": SET_ID,
        "generation": {
            "backend": "llamacpp",
            "llamacpp": {
                "binary": str(binary),
                "fork": "mainline",
                "build": "b13097",
                "ngl": 99,
                "sampling": {
                    "top_k": 40,
                    "top_p": 0.9,
                    "min_p": 0.0,
                    "repeat_penalty": 1.0,
                    "repeat_last_n": 64,
                },
            },
            "models": [
                {
                    "tag": TAG,
                    "family": "olala",
                    "tracks": ["think_off"],
                    "think_off": False,
                    "num_ctx_max": 16384,
                    "gguf": str(gguf),
                    "gguf_sha256": sha,
                }
            ],
        },
        "gpu_check": {"enabled": False},
    }
    (config_dir / f"{CAMPAIGN}.yaml").write_text(
        yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    server = FakeLlamaServer()
    events = []

    def process_factory(argv, log_path):
        events.append(("launch", int(argv[argv.index("-c") + 1])))
        return server.process_factory(argv, log_path)

    def vram_used():
        alive = any(p.returncode is None for p in server.processes)
        return IDLE_VRAM + (MODEL_VRAM if alive else 0)

    monkeypatch.setattr(
        commands,
        "LLAMACPP_OPTIONS",
        {
            "process_factory": process_factory,
            "transport": server.transport,
            "port_factory": lambda: 8099,
            "vram_used": vram_used,
        },
    )
    clock = FakeClock()
    monkeypatch.setattr(commands, "SLEEP", clock.sleep)
    monkeypatch.setattr(commands, "CLOCK", clock)
    system = FakeSystem({}, events)
    monkeypatch.setattr(llamacpp_client, "RUN", system)
    return {
        "server": server,
        "events": events,
        "system": system,
        "ids": [q["id"] for q in chosen],
        "gguf": gguf,
        "sha": sha,
        "binary": binary,
    }


@pytest.fixture(autouse=True)
def _reset_logging():
    yield
    from slm_quality_bench.common.logs import setup_logging

    setup_logging("test", None)


def _run(command="generate"):
    from slm_quality_bench.__main__ import main

    return main([command, "--campaign", CAMPAIGN])


def _lines():
    path = paths.generation_path(CAMPAIGN)
    return read_jsonl(path) if path.exists() else []


def _log():
    return paths.log_path(CAMPAIGN, "generate").read_text(encoding="utf-8")


def _pid_file():
    return paths.campaign_dir(CAMPAIGN) / llamacpp_client.PID_FILE


def _answers(*replies):
    """Chauffe 4096, piaf, chauffe 8192, puis ``replies`` (bbeh, var_math...)."""
    return [WARMUP, sse(content=["Paris"]), WARMUP, *replies]


def test_three_questions_give_three_llamacpp_lines_and_stop_every_server(env):
    server = env["server"]
    server.chats += _answers(sse(content=["B"]), sse(content=["42"]))
    assert _run() == 0
    lines = _lines()
    # Ordre du plan : palier 4096 (piaf) puis 8192 (bbeh, var_math), triés par id.
    assert [line["question_id"] for line in lines] == [
        "rag/piaf/0001",
        "reasoning/bbeh-mini/0001",
        "reasoning/var-math-fr/0001",
    ]
    for line in lines:
        validate(line)
        assert line["backend"] == "llamacpp"
        assert line["ollama_version"] is None
        assert line["digest"] == f"sha256:{env['sha']}"
        assert line["status"] == "ok" and line["attempts"] == 1
    # Un serveur par couple : préflight au plus petit palier, puis 4096 et 8192.
    assert env["events"] == [("launch", 2048), ("launch", 4096), ("launch", 8192)]
    assert all(p.returncode is not None for p in server.processes)
    assert [p.terminated for p in server.processes] == [True, True, True]
    assert not _pid_file().exists()

    blocking = json.loads(paths.generation_manifest_path(CAMPAIGN).read_text(encoding="utf-8"))[
        "blocking"
    ]
    assert (blocking["backend"], blocking["backend_version"]) == ("llamacpp", "mainline-b13097")
    assert blocking["ollama_version"] is None
    assert "Lancement de generate : campagne olala-test, jeu small-llamacpp, llamacpp " in _log()


def test_warmups_record_vram_read_by_nvidia_smi_and_gguf_size(env):
    env["server"].chats += _answers(sse(content=["B"]), sse(content=["42"]))
    assert _run() == 0
    warmups = read_jsonl(paths.warmups_path(CAMPAIGN))
    assert [(w["model"], w["num_ctx"]) for w in warmups] == [(TAG, 4096), (TAG, 8192)]
    for record in warmups:
        validate(record)
        assert record["size"] == len(GGUF_BYTES)
        assert record["size_vram"] == MODEL_VRAM  # utilisée moins la référence au repos
        assert record["prompt_tokens"] == 14  # prompt_n des timings du faux serveur
        assert record["prefill_tok_s"] == round(14 / 0.1375, 3)


def test_server_dying_once_is_relaunched_and_the_question_redone(env):
    server = env["server"]
    # bbeh répond puis le serveur meurt : var_math le trouve mort.
    server.chats += _answers(server.die_after(sse(content=["B"])), WARMUP, sse(content=["42"]))
    assert _run() == 0
    lines = _lines()
    assert len(lines) == 3
    assert lines[2]["question_id"] == "reasoning/var-math-fr/0001"
    assert (lines[2]["status"], lines[2]["attempts"]) == ("ok", 1)  # essai non compté
    # Un seul relancement, au même couple (8192).
    assert env["events"] == [
        ("launch", 2048),
        ("launch", 4096),
        ("launch", 8192),
        ("launch", 8192),
    ]
    assert "reasoning/var-math-fr/0001|0 : le moteur ne répond plus, attente du service" in _log()
    assert all(p.returncode is not None for p in server.processes)
    assert server.chats == []


def test_server_dying_twice_on_the_same_question_exits_without_its_line(env, capsys):
    server = env["server"]
    server.chats += _answers(server.die_after(sse(content=["B"])), WARMUP, server.die_now)
    assert _run() == 1
    assert [line["question_id"] for line in _lines()] == [
        "rag/piaf/0001",
        "reasoning/bbeh-mini/0001",
    ]
    err = capsys.readouterr().err
    assert "service perdu de nouveau après 1 relance(s) sur la même question" in err
    assert [e for e in env["events"] if e[0] == "launch"][-1] == ("launch", 8192)
    assert len(server.processes) == 4  # préflight, 4096, 8192, un seul relancement
    assert all(p.returncode is not None for p in server.processes)
    assert not _pid_file().exists()


def test_stop_file_ends_after_the_current_question_and_stops_the_server(env):
    server = env["server"]

    def answer_then_stop(fake, request):
        paths.generation_stop_path(CAMPAIGN).write_text("", encoding="utf-8")
        return sse(content=["Paris"])

    server.chats += [WARMUP, answer_then_stop]
    assert _run() == 0
    assert [line["question_id"] for line in _lines()] == ["rag/piaf/0001"]
    assert server.processes[-1].terminated
    assert not _pid_file().exists()
    assert "arrêt propre" in _log()


def test_another_build_is_refused_at_preflight_without_lines(env, capsys):
    server = env["server"]
    server.build_info = "b13100-0abc"
    assert _run() == 1
    err = capsys.readouterr().err
    assert "llama-server en version 'mainline-b13100-0abc', attendu 'mainline-b13097'" in err
    assert _lines() == []
    assert not paths.generation_manifest_path(CAMPAIGN).exists()
    assert server.processes[0].terminated


def test_missing_binary_is_refused_with_code_2_before_any_launch(env, capsys):
    env["binary"].unlink()
    assert _run() == 2
    assert "llama-server introuvable" in capsys.readouterr().err
    assert env["events"] == []


def test_leftover_llama_server_is_stopped_and_logged_before_any_launch(env):
    _pid_file().parent.mkdir(parents=True, exist_ok=True)
    _pid_file().write_text("7777\n", encoding="utf-8")
    env["system"].alive[7777] = "llama-server.exe"
    env["server"].chats += _answers(sse(content=["B"]), sse(content=["42"]))
    assert _run() == 0
    assert env["events"][0] == ("kill", 7777)
    assert env["events"][1] == ("launch", 2048)
    assert 7777 not in env["system"].alive
    assert (
        "Avant le lancement : llama-server resté vivant (llama-server.exe, pid 7777) arrêté "
        "avant tout lancement"
    ) in _log()
    assert len(_lines()) == 3


def test_pid_reused_by_another_program_is_never_killed(env):
    _pid_file().parent.mkdir(parents=True, exist_ok=True)
    _pid_file().write_text("7777\n", encoding="utf-8")
    env["system"].alive[7777] = "notepad.exe"
    env["server"].chats += _answers(sse(content=["B"]), sse(content=["42"]))
    assert _run() == 0
    assert ("kill", 7777) not in env["events"]
    assert env["system"].alive[7777] == "notepad.exe"
    assert "fichier llamacpp.pid périmé (pid 7777 : notepad.exe) effacé, rien d'arrêté" in _log()


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("abc\n", "fichier llamacpp.pid illisible ('abc') effacé, rien d'arrêté"),
        (
            "7777\n",
            "fichier llamacpp.pid périmé (pid 7777 : aucun processus) effacé, rien d'arrêté",
        ),
    ],
)
def test_stale_pid_file_without_server_is_erased(env, content, expected):
    _pid_file().parent.mkdir(parents=True, exist_ok=True)
    _pid_file().write_text(content, encoding="utf-8")
    message = llamacpp_client.stop_stale_server(paths.campaign_dir(CAMPAIGN), str(env["binary"]))
    assert message == expected
    assert not _pid_file().exists()
    assert not [e for e in env["events"] if e[0] == "kill"]


def test_kill_failure_is_a_bench_error(env, monkeypatch):
    _pid_file().parent.mkdir(parents=True, exist_ok=True)
    _pid_file().write_text("7777\n", encoding="utf-8")
    env["system"].alive[7777] = "llama-server"
    system = env["system"]

    def refuse(command, **kwargs):
        if command[0] in ("taskkill", "kill"):
            return subprocess.CompletedProcess(command, 1, "", "Accès refusé")
        return system(command, **kwargs)

    monkeypatch.setattr(llamacpp_client, "RUN", refuse)
    assert _run() == 1
    assert env["events"] == []  # aucun lancement
    assert _pid_file().exists()  # gardé : le serveur vit encore


def test_precheck_runs_the_llamacpp_preflight_and_stops_a_leftover_server(env, monkeypatch):
    from slm_quality_bench.common import memory
    from slm_quality_bench.grading import nlp
    from slm_quality_bench.precheck import run_checks

    monkeypatch.setattr(nlp, "missing_resources", lambda: [])
    monkeypatch.setattr(memory, "read_ram_available", lambda: (32768, 9000))
    monkeypatch.setenv(paths.OLD_BENCH_ENV, str(env["gguf"]))
    monkeypatch.setenv(paths.CATALOG_ENV, str(env["gguf"]))
    _pid_file().parent.mkdir(parents=True, exist_ok=True)
    _pid_file().write_text("7777\n", encoding="utf-8")
    env["system"].alive[7777] = "llama-server.exe"
    env["server"].chats.append(sse(content=["1"]))  # appel de mesure du débit (story 3.4)
    assert run_checks(CAMPAIGN, None, "http://127.0.0.1:11434") == []
    assert env["events"] == [("kill", 7777), ("launch", 2048), ("launch", 2048)]
    assert all(process.terminated for process in env["server"].processes)


def test_precheck_refuses_while_a_generation_holds_the_machine(env):
    from slm_quality_bench.common.locks import FileLock
    from slm_quality_bench.precheck import run_checks

    with FileLock(paths.machine_lock_path()):
        failures = run_checks(CAMPAIGN, None, "http://127.0.0.1:11434")
    assert any(f.startswith("machine libre (machine.lock) : ") for f in failures)
    assert env["events"] == []


@pytest.mark.parametrize(
    ("blocking", "expected"),
    [
        ({"ollama_version": "0.40.21"}, "ollama 0.40.21"),
        (
            {"ollama_version": None, "backend": "llamacpp", "backend_version": "ovh-b13097"},
            "llamacpp ovh-b13097",
        ),
        ({"ollama_version": None, "backend": "llamacpp"}, None),
        ({"ollama_version": None}, None),
    ],
)
def test_engine_label_tolerates_a_null_ollama_version(blocking, expected):
    from slm_quality_bench.common.manifest import engine_label

    assert engine_label(blocking) == expected


@pytest.mark.parametrize(
    "listing",
    [
        subprocess.CompletedProcess(["tasklist"], 1, "", "ERREUR : service indisponible"),
        OSError("tasklist introuvable"),
        subprocess.TimeoutExpired("tasklist", 10),
    ],
)
def test_unreadable_process_list_keeps_the_pid_file_and_stops(env, monkeypatch, listing):
    _pid_file().parent.mkdir(parents=True, exist_ok=True)
    _pid_file().write_text("7777\n", encoding="utf-8")
    system = env["system"]

    def broken(command, **kwargs):
        if command[0] in ("tasklist", "ps"):
            if isinstance(listing, BaseException):
                raise listing
            return listing
        return system(command, **kwargs)

    monkeypatch.setattr(llamacpp_client, "RUN", broken)
    assert _run() == 1
    assert env["events"] == []  # ni arrêt, ni lancement
    assert _pid_file().exists()  # gardé : le serveur vit peut-être


def test_kill_race_with_a_server_already_gone_is_not_an_error(env, monkeypatch):
    _pid_file().parent.mkdir(parents=True, exist_ok=True)
    _pid_file().write_text("7777\n", encoding="utf-8")
    system = env["system"]
    system.alive[7777] = "llama-server.exe"

    def gone_meanwhile(command, **kwargs):
        if command[0] in ("taskkill", "kill"):
            system.alive.pop(7777, None)  # sorti entre la liste et l'arrêt
            return subprocess.CompletedProcess(command, 128, "", "processus introuvable")
        return system(command, **kwargs)

    monkeypatch.setattr(llamacpp_client, "RUN", gone_meanwhile)
    message = llamacpp_client.stop_stale_server(paths.campaign_dir(CAMPAIGN), str(env["binary"]))
    assert message == (
        "llama-server resté vivant (llama-server.exe, pid 7777) arrêté avant tout lancement"
    )
    assert not _pid_file().exists()


def test_server_still_alive_after_a_successful_kill_is_a_bench_error(env, monkeypatch):
    _pid_file().parent.mkdir(parents=True, exist_ok=True)
    _pid_file().write_text("7777\n", encoding="utf-8")
    system = env["system"]
    system.alive[7777] = "llama-server.exe"
    naps = []

    def deaf(command, **kwargs):
        if command[0] in ("taskkill", "kill"):
            return subprocess.CompletedProcess(command, 0, "", "")  # accepté, sans effet
        return system(command, **kwargs)

    monkeypatch.setattr(llamacpp_client, "RUN", deaf)
    with pytest.raises(
        llamacpp_client.BackendUnavailableError,
        match=r"pid 7777\) : arrêt impossible \(toujours vivant après l'arrêt\)",
    ):
        llamacpp_client.stop_stale_server(
            paths.campaign_dir(CAMPAIGN), str(env["binary"]), sleep=naps.append
        )
    assert naps == [0.5] * 19  # 10 s de vérifications au plus
    assert _pid_file().exists()
