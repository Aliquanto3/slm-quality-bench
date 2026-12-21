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
