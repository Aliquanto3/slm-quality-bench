"""RAM disponible à la pointe dans ``precheck`` (story 2.1) : avertissement, jamais un refus."""

from __future__ import annotations

import logging

from slm_quality_bench.common import paths
from slm_quality_bench.common.jsonl import rewrite_jsonl
from slm_quality_bench.precheck import ram_available_notes

from .test_generate_command import CAMPAIGN, _reset_logging, env  # noqa: F401
from .test_precheck import _checks, ready  # noqa: F401


def test_ram_available_notes_warn_under_2_gio(env):  # noqa: F811
    assert ram_available_notes(CAMPAIGN, lambda: (32768, 2048))[0] == (
        "RAM disponible maintenant : 2048 Mio"
    )
    assert ram_available_notes(CAMPAIGN, lambda: (32768, 2047))[0] == (
        "RAM disponible maintenant : 2047 Mio (RAM disponible < 2 Gio à la pointe)"
    )
    assert ram_available_notes(CAMPAIGN, lambda: (None, None))[0] == (
        "RAM disponible : mesure indisponible sur ce système"
    )


def test_recorded_minimum_is_reported_and_never_refuses(ready, caplog):  # noqa: F811
    base = {"schema": "qb.memory/2", "model": "m"}
    rewrite_jsonl(
        paths.memory_path(CAMPAIGN),
        [
            {**base, "key": "a", "ram_available_min_mib": 6000},
            {**base, "key": "b", "ram_available_min_mib": 1500},
            {"schema": "qb.memory/1", "key": "c", "model": "m"},
        ],
    )
    notes = ram_available_notes(CAMPAIGN, lambda: (32768, 9000))
    assert notes[1] == (
        "RAM disponible minimale déjà mesurée (memory.jsonl) : 1500 Mio "
        "(RAM disponible < 2 Gio à la pointe)"
    )
    with caplog.at_level(logging.WARNING):
        failures = _checks(ready)
    assert "RAM disponible minimale déjà mesurée (memory.jsonl) : 1500 Mio" in caplog.text
    assert not any("RAM disponible" in failure for failure in failures)


def test_memory_v1_lines_only_give_no_recorded_note(env):  # noqa: F811
    notes = ram_available_notes(CAMPAIGN, lambda: (32768, 9000))
    assert notes == ["RAM disponible maintenant : 9000 Mio"]
