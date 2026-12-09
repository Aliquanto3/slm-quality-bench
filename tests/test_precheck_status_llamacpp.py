"""``precheck`` et ``status`` sous llama.cpp (story 3.4, AD-19) : capacités, ``context_length``,
couches sur le GPU (fixture de journal écrite à la main), débit, durée projetée et « STOP » ;
contrôle de rejeu du moteur ; numérotation des journaux de serveur ; ``backend``,
``backend_version`` et serveur actif de ``status --json``. Faux serveur, aucun binaire ni GPU."""

from __future__ import annotations

import json
import logging

import pytest
import yaml

from slm_quality_bench.__main__ import main
from slm_quality_bench.common import memory, paths
from slm_quality_bench.grading import nlp
from slm_quality_bench.llamacpp import serverlog
from slm_quality_bench.precheck import projected_hours, run_checks

from .llamacpp_fake import SERVER_LOG, TIMINGS, FakeLlamaServer, make_backend, sse
from .test_generate_llamacpp import (  # noqa: F401
    CAMPAIGN,
    TAG,
    _pid_file,
    _reset_logging,
    env,
)

URL = "http://127.0.0.1:11434"


@pytest.fixture
def ready(env, monkeypatch):  # noqa: F811
    monkeypatch.setattr(nlp, "missing_resources", lambda: [])
    monkeypatch.setattr(memory, "read_ram_available", lambda: (32768, 9000))
    monkeypatch.setenv(paths.OLD_BENCH_ENV, str(env["gguf"]))
    monkeypatch.setenv(paths.CATALOG_ENV, str(env["gguf"]))
    env["server"].log_text = SERVER_LOG
    env["server"].chats.append(sse(content=["1"]))  # appel de mesure du débit
    return env


def _messages(caplog):
    return [record.getMessage() for record in caplog.records]


def test_precheck_reports_capabilities_layers_throughput_and_projection(ready, caplog):
    caplog.set_level(logging.INFO)
    assert run_checks(CAMPAIGN, None, URL) == []
    text = "\n".join(_messages(caplog))
    assert f"{TAG} : capacités completion,thinking,tools, context_length 262144" in text
    assert f"{TAG} : 37/37 couches sur le GPU" in text
    # 8 tokens décodés en 250,25 ms
    assert f"{TAG} : débit 32.0 tok/s, durée projetée " in text
    assert "STOP" not in text
    # la mesure n'a laissé aucun serveur vivant
    assert all(process.terminated for process in ready["server"].processes)


def test_precheck_signals_stop_beyond_twenty_hours(ready, caplog):
    slow = dict(TIMINGS, predicted_n=8, predicted_ms=1_000_000.0)  # 0,008 tok/s
    ready["server"].chats[:] = [sse(content=["1"], timings=slow)]
    caplog.set_level(logging.INFO)
    assert run_checks(CAMPAIGN, None, URL) == []  # avertissement, pas un refus
    stops = [r for r in caplog.records if "STOP" in r.getMessage()]
    assert len(stops) == 1 and stops[0].levelno == logging.WARNING
    assert f"STOP {TAG} : débit 0.0 tok/s" in stops[0].getMessage()
    assert "au-delà de 20 h" in stops[0].getMessage()


def test_precheck_warns_when_layers_are_unreadable_or_partial(ready, caplog):
    ready["server"].log_text = "main: server is listening\n"  # sans -lv 4
    caplog.set_level(logging.INFO)
    assert run_checks(CAMPAIGN, None, URL) == []
    assert (
        "couches sur le GPU non lisibles (journal llamacpp-1.log ; lancer llama-server avec -lv 4"
        in "\n".join(_messages(caplog))
    )
    caplog.clear()
    ready["server"].log_text = SERVER_LOG.replace("37/37", "30/37")
    ready["server"].chats.append(sse(content=["1"]))
    assert run_checks(CAMPAIGN, None, URL) == []
    partial = [r for r in caplog.records if "30/37 couches sur le GPU" in r.getMessage()]
    assert len(partial) == 1 and partial[0].levelno == logging.WARNING


def test_precheck_refuses_when_the_throughput_probe_fails(ready):
    ready["server"].chats[:] = [FakeLlamaServer.die_now]
    failures = run_checks(CAMPAIGN, None, URL)
    assert len(failures) == 1
    assert failures[0].startswith("capacités, couches GPU, débit et durée projetée (llama.cpp) : ")


def test_projected_hours_sums_the_caps_of_the_model_tracks():
    generation = {
        "caps": {"think_off": {"default": 1000, "rag": 500}, "think_on": {"default": 2000}}
    }
    plan = {
        "think_off": [{"usage": "rag"}, {"usage": "reasoning"}],
        "think_on": [{"usage": "reasoning"}],
    }
    assert projected_hours(generation, plan, ["think_off"], 1.0) == 1500 / 3600
    assert projected_hours(generation, plan, ["think_off", "think_on"], 2.0) == 1750 / 3600


def _replay(env, **changes):
    path = paths.campaign_config_path(CAMPAIGN)
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    for key, value in changes.items():
        if key == "backend":
            doc["generation"].pop("llamacpp")
            doc["generation"]["backend"] = value
            doc["ollama_version"] = "0.40.2"
            for model in doc["generation"]["models"]:
                model.pop("gguf"), model.pop("gguf_sha256")
        else:
            doc["generation"]["llamacpp"][key] = value
    replay = path.with_name(f"{CAMPAIGN}-replay.yaml")
    replay.write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return f"{CAMPAIGN}-replay"


def test_replay_is_compared_on_backend_version_under_llamacpp(ready):
    same = _replay(ready)
    assert run_checks(CAMPAIGN, same, URL) == []
    ready["server"].chats.append(sse(content=["1"]))
    other = _replay(ready, build="b13100")
    failures = run_checks(CAMPAIGN, other, URL)
    assert failures == [
        "rejeu à la même version de llama.cpp : backend_version mainline-b13097 et mainline-b13100"
    ]


def test_replay_on_another_engine_is_refused(ready):
    other = _replay(ready, backend="ollama")
    failures = run_checks(CAMPAIGN, other, URL)
    assert failures == ["rejeu sur le même moteur : moteurs llamacpp et ollama"]


def test_server_logs_are_never_overwritten_by_a_later_process(tmp_path):
    folder = tmp_path / "campaign"
    folder.mkdir()
    (folder / "llamacpp-1.log").write_text("première exécution", encoding="utf-8")
    (folder / "llamacpp-9.log").write_text("autre", encoding="utf-8")
    gguf = tmp_path / "m.gguf"
    gguf.write_bytes(b"GGUF")
    server = FakeLlamaServer()
    server.log_text = SERVER_LOG
    backend = make_backend(tmp_path, server, [{"tag": "m", "gguf": str(gguf)}])
    backend.campaign_dir = folder
    backend._launch("m", 2048)
    backend.close()
    assert (folder / "llamacpp-1.log").read_text(encoding="utf-8") == "première exécution"
    assert (folder / "llamacpp-9.log").read_text(encoding="utf-8") == "autre"
    assert (folder / "llamacpp-10.log").read_text(encoding="utf-8") == SERVER_LOG
    assert backend.launch_logs == [("m", 2048, folder / "llamacpp-10.log")]
    assert serverlog.next_log_number(folder) == 11


def test_serverlog_reads_layers_and_served_pair(tmp_path):
    log = tmp_path / "llamacpp-1.log"
    log.write_text(SERVER_LOG, encoding="utf-8")
    assert serverlog.gpu_layers(log) == (37, 37)
    assert serverlog.served_pair(log) == ("C:/models/olala.gguf", 2048)
    windows = tmp_path / "llamacpp-2.log"
    windows.write_text(SERVER_LOG.replace("C:/models/", "D:\\Modèles\\gguf\\"), encoding="utf-8")
    assert serverlog.served_pair(windows) == (r"D:\Modèles\gguf\olala.gguf", 2048)
    assert serverlog.gpu_layers(tmp_path / "absent.log") is None
    assert serverlog.served_pair(tmp_path / "absent.log") == (None, None)
    assert serverlog.list_logs(tmp_path / "absent") == []


def _status_json(capsys):
    assert main(["status", "--campaign", CAMPAIGN, "--json"]) == 0
    return json.loads(capsys.readouterr().out)


def test_status_json_gives_backend_version_and_the_active_server(env, capsys):  # noqa: F811
    folder = paths.campaign_dir(CAMPAIGN)
    folder.mkdir(parents=True, exist_ok=True)
    _pid_file().write_text("4242\n", encoding="utf-8")
    env["system"].alive[4242] = "llama-server.exe"
    old = SERVER_LOG.replace("= 2048", "= 4096")
    (folder / "llamacpp-2.log").write_text(old, encoding="utf-8")
    # Chemin Windows à antislashes, tel que llama-server l'écrit quand -m en reçoit un.
    new = SERVER_LOG.replace("C:/models/olala.gguf", r"C:\models\sub\olala.gguf").replace(
        "= 2048", "= 8192"
    )
    (folder / "llamacpp-10.log").write_text(new, encoding="utf-8")
    doc = _status_json(capsys)
    assert doc["backend"] == "llamacpp"
    assert doc["backend_version"] == "mainline-b13097"
    assert doc["server"] == {
        "pid": 4242,
        "alive": True,
        "model": TAG,
        "num_ctx": 8192,
        "log": "llamacpp-10.log",
    }


def test_status_server_is_absent_without_pid_file_and_dead_pid_is_reported(
    env, capsys
):  # noqa: F811
    paths.campaign_dir(CAMPAIGN).mkdir(parents=True, exist_ok=True)
    assert _status_json(capsys)["server"] is None
    _pid_file().write_text("4243\n", encoding="utf-8")
    server = _status_json(capsys)["server"]
    assert (server["pid"], server["alive"], server["model"], server["num_ctx"]) == (
        4243,
        False,
        None,
        None,
    )


def test_status_text_shows_engine_and_server(env, capsys):  # noqa: F811
    folder = paths.campaign_dir(CAMPAIGN)
    folder.mkdir(parents=True, exist_ok=True)
    _pid_file().write_text("4242\n", encoding="utf-8")
    env["system"].alive[4242] = "llama-server.exe"
    (folder / "llamacpp-1.log").write_text(SERVER_LOG, encoding="utf-8")
    assert main(["status", "--campaign", CAMPAIGN]) == 0
    out = capsys.readouterr().out
    assert (
        f"Moteur        llamacpp mainline-b13097 · serveur actif (pid 4242, {TAG}, num_ctx 2048)"
        in out
    )
