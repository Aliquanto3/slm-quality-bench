"""Proxy piège et relevé des connexions du banc harnais (11.2) : serveur local sur 127.0.0.1,
relevé simulé, aucun réseau extérieur."""

from __future__ import annotations

import http.client
import subprocess
import sys

import pytest

from slm_quality_bench.agents import egress
from slm_quality_bench.agents.egress import (
    ConnectionWatcher,
    EgressGuard,
    TrapProxy,
    parse_powershell,
    parse_target,
)
from slm_quality_bench.agents.schema import LIST_MAX_ITEMS


def _proxy_conn(trap: TrapProxy) -> http.client.HTTPConnection:
    return http.client.HTTPConnection(trap.url.removeprefix("http://"), timeout=10)


def test_connect_through_trap_is_refused_and_host_noted() -> None:
    with TrapProxy() as trap:
        conn = _proxy_conn(trap)
        conn.request("CONNECT", "telemetrie.exemple.org:443")
        assert conn.getresponse().status == 403
        conn.close()
        assert trap.targets() == ["telemetrie.exemple.org:443"]


def test_plain_http_through_trap_is_refused_with_default_port() -> None:
    with TrapProxy() as trap:
        conn = _proxy_conn(trap)
        conn.request("GET", "http://Maj.Exemple.org/chemin?x=1")
        assert conn.getresponse().status == 403
        conn.close()
        assert trap.targets() == ["maj.exemple.org:80"]


def test_trap_deduplicates_and_keeps_first_seen_order_up_to_the_cap() -> None:
    with TrapProxy() as trap:
        for index in list(range(LIST_MAX_ITEMS + 5)) + [0]:
            conn = _proxy_conn(trap)
            conn.request("CONNECT", f"h{index}.exemple.org:443")
            conn.getresponse().read()
            conn.close()
        targets = trap.targets()
    assert len(targets) == LIST_MAX_ITEMS
    assert targets[:2] == ["h0.exemple.org:443", "h1.exemple.org:443"]


def test_trap_ignores_localhost_targets() -> None:
    with TrapProxy() as trap:
        conn = _proxy_conn(trap)
        conn.request("CONNECT", "127.0.0.1:11434")
        assert conn.getresponse().status == 403
        conn.close()
        assert trap.targets() == []


def test_env_points_every_proxy_variable_to_the_trap() -> None:
    with TrapProxy() as trap:
        env = trap.env()
        for name in ("HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY", "https_proxy", "http_proxy"):
            assert env[name] == trap.url
        assert env["NO_PROXY"] == "127.0.0.1,localhost,::1"
        assert env["NODE_USE_ENV_PROXY"] == "1"


def test_a_real_client_using_the_environment_variables_gets_403(monkeypatch) -> None:
    """Un vrai client (urllib, qui lit ``HTTP_PROXY``) sort par le proxy et reçoit 403."""
    import urllib.error
    import urllib.request

    with TrapProxy() as trap:
        for name, value in trap.env().items():
            monkeypatch.setenv(name, value)
        with pytest.raises(urllib.error.HTTPError) as error:
            urllib.request.urlopen("http://telemetrie.exemple.org/ping", timeout=10)
    assert error.value.code == 403
    assert trap.targets() == ["telemetrie.exemple.org:80"]


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("api.exemple.org:443", "api.exemple.org:443"),
        ("https://API.exemple.org/x", "api.exemple.org:443"),
        ("http://api.exemple.org:8080/x", "api.exemple.org:8080"),
        ("[2001:db8::1]:443", "[2001:db8::1]:443"),
        ("localhost:11434", None),
        ("http://127.0.0.1:11500/v1", None),
        ("[::1]:80", None),
        ("pas-une-cible", None),
        ("hote:abc", None),
    ],
)
def test_parse_target(raw: str, expected: str | None) -> None:
    assert parse_target(raw) == expected


@pytest.mark.parametrize(
    "host, local",
    [("127.0.0.1", True), ("::1", True), ("::ffff:127.0.0.1", True), ("0.0.0.0", True),
     ("localhost", True), ("8.8.8.8", False), ("2001:db8::1", False), ("fe80::1%12", False)],
)  # fmt: skip
def test_is_local(host: str, local: bool) -> None:
    assert egress.is_local(host) is local


def test_watcher_notes_direct_connections_and_skips_local_and_ignored() -> None:
    seen = [
        ("127.0.0.1", 11500),  # le relais
        ("::1", 11434),
        ("203.0.113.9", 443),
        ("203.0.113.9", 443),  # doublon
        ("198.51.100.4", 80),  # ignoré (cible déclarée)
        ("2001:db8::7", 443),
    ]
    pids: list[int] = []

    def snapshot(pid: int):
        pids.append(pid)
        return seen

    watcher = ConnectionWatcher(4242, snapshot=snapshot, ignore={"198.51.100.4:80"})
    watcher.start()
    assert watcher.stop() == ["203.0.113.9:443", "[2001:db8::7]:443"]
    assert set(pids) == {4242}


def test_watcher_survives_a_failing_snapshot() -> None:
    def broken(pid: int):
        raise OSError("commande absente")

    watcher = ConnectionWatcher(1, snapshot=broken).start()
    assert watcher.stop() == []
    assert watcher.failures >= 2  # au moins un relevé du fil et le dernier, à l'arrêt


def test_guard_reports_probe_failures_apart_from_an_empty_list() -> None:
    def broken(pid: int):
        raise egress.EgressProbeError("relevé impossible")

    with EgressGuard(snapshot=broken) as guard:
        guard.watch(7)
        assert guard.stop() == []
    assert guard.probe_failures >= 1
    quiet = EgressGuard(snapshot=lambda pid: [])
    quiet.start()
    quiet.watch(7)
    assert quiet.stop() == []
    assert quiet.probe_failures == 0


def test_guard_merges_trap_and_direct_connections() -> None:
    guard = EgressGuard(snapshot=lambda pid: [("203.0.113.9", 443), ("203.0.113.10", 80)])
    with guard:
        assert guard.env({"PATH": "x"})["PATH"] == "x"
        conn = http.client.HTTPConnection(guard.env()["HTTP_PROXY"].removeprefix("http://"))
        conn.request("CONNECT", "telemetrie.exemple.org:443")
        assert conn.getresponse().status == 403
        conn.close()
        guard.watch(7)
        hosts = guard.stop()
    assert hosts == ["telemetrie.exemple.org:443", "203.0.113.9:443", "203.0.113.10:80"]


def test_guard_without_traffic_reports_nothing() -> None:
    guard = EgressGuard(snapshot=lambda pid: [("127.0.0.1", 1)])
    guard.start()
    guard.watch(7)
    assert guard.stop() == []


def test_parse_powershell_keeps_only_address_port_lines() -> None:
    output = "203.0.113.9 443\r\nbruit\r\n::1 11434\r\n\r\n198.51.100.1 x\r\n"
    assert parse_powershell(output) == [("203.0.113.9", 443), ("::1", 11434)]


class _Done:
    def __init__(self, returncode: int, stdout: str) -> None:
        self.returncode, self.stdout = returncode, stdout


def _fake_powershell(monkeypatch, returncode: int, stdout: str) -> list[list[str]]:
    calls: list[list[str]] = []

    def run(args, **kwargs):
        calls.append(args)
        return _Done(returncode, stdout)

    monkeypatch.setitem(sys.modules, "psutil", None)  # psutil absent
    monkeypatch.setattr(egress.sys, "platform", "win32")
    monkeypatch.setattr(egress.subprocess, "run", run)
    return calls


def test_powershell_snapshot_needs_the_completion_marker(monkeypatch) -> None:
    calls = _fake_powershell(monkeypatch, 0, "203.0.113.9 443\r\n::1 11434\r\nqb-ok\r\n")
    assert egress.snapshot_connections(4242) == [("203.0.113.9", 443), ("::1", 11434)]
    assert "Add(4242)" in calls[0][-1]


@pytest.mark.parametrize("returncode, stdout", [(3, ""), (0, ""), (0, "203.0.113.9 443\r\n")])
def test_failed_powershell_snapshot_raises_instead_of_reporting_nothing(
    monkeypatch, returncode: int, stdout: str
) -> None:
    _fake_powershell(monkeypatch, returncode, stdout)
    with pytest.raises(egress.EgressProbeError, match="relevé incomplet"):
        egress.snapshot_connections(1)


def test_without_psutil_or_windows_the_snapshot_raises(monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "psutil", None)
    monkeypatch.setattr(egress.sys, "platform", "linux")
    with pytest.raises(egress.EgressProbeError, match="ni psutil ni PowerShell"):
        egress.snapshot_connections(1)


def _fake_psutil(
    *, net_error: bool = False, gone: bool = False, tree_denied: bool = False
) -> object:
    import types

    module = types.ModuleType("psutil")

    class Error(Exception):
        pass

    class NoSuchProcess(Error):  # noqa: N818 - nom de psutil
        pass

    class Child:
        def __init__(self, pid: int) -> None:
            self.pid = pid

    class Process:
        def __init__(self, pid: int) -> None:
            if gone:
                raise NoSuchProcess(pid)
            self.pid = pid

        def children(self, recursive: bool = False) -> list[Child]:
            if tree_denied:
                raise Error("accès refusé à l'arbre")
            return [Child(11)]

    def net_connections(kind: str) -> list[object]:
        if net_error:
            raise Error("accès refusé")
        addr = types.SimpleNamespace
        return [
            types.SimpleNamespace(pid=10, raddr=addr(ip="203.0.113.9", port=443)),
            types.SimpleNamespace(pid=11, raddr=addr(ip="198.51.100.4", port=80)),
            types.SimpleNamespace(pid=12, raddr=addr(ip="192.0.2.1", port=443)),  # autre arbre
            types.SimpleNamespace(pid=10, raddr=()),  # écoute, sans distant
        ]

    module.Error, module.NoSuchProcess = Error, NoSuchProcess
    module.Process, module.net_connections = Process, net_connections
    return module


def test_psutil_snapshot_keeps_the_process_tree_only(monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "psutil", _fake_psutil())
    assert egress.snapshot_connections(10) == [("203.0.113.9", 443), ("198.51.100.4", 80)]


def test_psutil_on_a_finished_process_sees_no_connection(monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "psutil", _fake_psutil(gone=True))
    assert egress.snapshot_connections(10) == []


def test_psutil_failure_falls_back_to_powershell_on_windows(monkeypatch) -> None:
    calls = _fake_powershell(monkeypatch, 0, "203.0.113.7 443\r\nqb-ok\r\n")
    monkeypatch.setitem(sys.modules, "psutil", _fake_psutil(net_error=True))
    assert egress.snapshot_connections(10) == [("203.0.113.7", 443)]
    assert len(calls) == 1


def test_psutil_unreadable_tree_falls_back_to_powershell_on_windows(monkeypatch) -> None:
    calls = _fake_powershell(monkeypatch, 0, "203.0.113.7 443\r\nqb-ok\r\n")
    monkeypatch.setitem(sys.modules, "psutil", _fake_psutil(tree_denied=True))
    assert egress.snapshot_connections(10) == [("203.0.113.7", 443)]
    assert len(calls) == 1


def test_psutil_failure_elsewhere_raises(monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "psutil", _fake_psutil(net_error=True))
    monkeypatch.setattr(egress.sys, "platform", "linux")
    with pytest.raises(egress.EgressProbeError, match="psutil"):
        egress.snapshot_connections(10)


def test_polling_is_slower_with_powershell_than_with_psutil(monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "psutil", None)
    assert ConnectionWatcher(1).interval_s == 2.0
    assert ConnectionWatcher(1, snapshot=lambda pid: []).interval_s == 0.2
    monkeypatch.setitem(sys.modules, "psutil", _fake_psutil())
    assert ConnectionWatcher(1).interval_s == 0.2


def test_stop_does_not_wait_for_a_slow_snapshot_to_finish(monkeypatch) -> None:
    import threading
    import time

    release = threading.Event()
    calls: list[int] = []

    def slow(pid: int):
        calls.append(pid)
        if len(calls) == 1:
            release.wait(30)  # premier relevé bloqué, comme un PowerShell qui traîne
        return []

    watcher = ConnectionWatcher(1, snapshot=slow).start()
    while not calls:
        time.sleep(0.01)
    monkeypatch.setattr(egress, "_STOP_JOIN_S", 0.2)
    started = time.monotonic()
    try:
        assert watcher.stop() == []
    finally:
        release.set()
    assert time.monotonic() - started < 5
    assert len(calls) == 2  # le dernier relevé a eu lieu malgré le premier encore en cours


@pytest.mark.skipif(
    sys.platform != "win32" and not egress.has_psutil(), reason="ni psutil ni PowerShell"
)
def test_default_snapshot_sees_a_real_local_child_only_as_local() -> None:
    """Le relevé réel tourne sans erreur sur un processus quelconque et rend une liste de
    couples (la machine n'a pas de trafic sortant garanti : on ne vérifie que la forme)."""
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(1)"])
    try:
        result = list(egress.snapshot_connections(child.pid))
    finally:
        child.kill()
        child.wait()
    assert all(isinstance(host, str) and isinstance(port, int) for host, port in result)
