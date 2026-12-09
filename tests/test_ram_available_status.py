"""RAM disponible à la pointe dans ``status`` (story 2.1)."""

from __future__ import annotations

from slm_quality_bench.common.jsonl import rewrite_jsonl
from slm_quality_bench.monitor.status import render_text

from .test_monitor import CAMPAIGN, A, _scenario, _status, _write, env  # noqa: F401


def _memory_lines(env, *minimums):
    base = {"manifest": "a" * 64, "campaign": CAMPAIGN, "model": A}
    lines = [
        {**base, "schema": "qb.memory/2", "key": f"k{i}", "ram_available_min_mib": value}
        for i, value in enumerate(minimums)
    ]
    rewrite_jsonl(env["dir"] / "memory.jsonl", lines)


def test_status_without_memory_has_no_ram_alert(env):  # noqa: F811
    _write(env, _scenario())
    status = _status(env)
    assert status["memory"] == {"ram_available_min_mib": None, "ram_available_low": False}
    assert "ram_available_low" not in {a["code"] for a in status["alerts"]}


def test_status_ram_available_below_2_gio_warns_and_is_shown(env):  # noqa: F811
    _write(env, _scenario())
    _memory_lines(env, 5000, 1900, None)
    status = _status(env)
    assert status["memory"] == {"ram_available_min_mib": 1900, "ram_available_low": True}
    alerts = {a["code"]: a["message"] for a in status["alerts"]}
    assert alerts["ram_available_low"] == "RAM disponible < 2 Gio à la pointe (1900 Mio)"
    assert "RAM disponible < 2 Gio à la pointe" in render_text(status)


def test_status_ram_available_at_2048_does_not_warn(env):  # noqa: F811
    _write(env, _scenario())
    _memory_lines(env, 2048)
    status = _status(env)
    assert status["memory"] == {"ram_available_min_mib": 2048, "ram_available_low": False}
    assert "ram_available_low" not in {a["code"] for a in status["alerts"]}


def test_status_ignores_an_unreadable_memory_file(env):  # noqa: F811
    _write(env, _scenario())
    (env["dir"] / "memory.jsonl").write_text("pas du json\n", encoding="utf-8")
    assert _status(env)["memory"]["ram_available_min_mib"] is None
