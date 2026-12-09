"""RAM disponible à la pointe (story 2.1) : mesure de ``common/memory.py`` (échantillons simulés,
aucun accès au système), schéma ``qb.memory/2`` et lecture des lignes ``qb.memory/1``."""

from __future__ import annotations

import pytest

from slm_quality_bench.common import memory
from slm_quality_bench.common.memory import MemorySampler, Reading
from slm_quality_bench.common.schemas import SchemaValidationError, validate

from .test_memory import Probe, fake_wait


def _available(ram_available):
    return Reading(ram_total=32768, ram_used=32768 - ram_available, ram_available=ram_available)


def test_segment_ram_available_min_is_the_minimum_observed():
    probe = Probe([_available(9000), _available(4000), _available(1500), _available(7000)])
    sampler = MemorySampler(probe, wait=fake_wait(0))
    sampler.baseline()  # la référence n'est pas un échantillon du segment
    sampler.sample()  # 4000
    sampler.sample()  # 1500
    sampler.sample()  # 7000
    summary = sampler.checkpoint()
    assert summary["samples"] == 3
    assert summary["ram_available_min_mib"] == 1500
    assert sampler.summary()["ram_available_min_mib"] is None  # segment suivant remis à zéro


def test_ram_available_min_ignores_unknown_values_and_is_null_without_any():
    probe = Probe([Reading(), _available(3000), Reading(ram_total=100), _available(5000)])
    sampler = MemorySampler(probe, wait=fake_wait(0))
    for _ in range(4):
        sampler.sample()
    assert sampler.summary()["ram_available_min_mib"] == 3000
    empty = MemorySampler(Probe([Reading()]), wait=fake_wait(0))
    empty.sample()
    assert empty.summary()["ram_available_min_mib"] is None


def test_system_probe_reports_available_and_used_from_one_measurement(monkeypatch):
    monkeypatch.setattr(memory, "read_ram_available", lambda: (16000, 3000))
    monkeypatch.setattr(memory, "read_gpu", lambda: (None, None, None))
    reading = memory.SystemProbe()()
    assert (reading.ram_total, reading.ram_available, reading.ram_used) == (16000, 3000, 13000)


def test_read_ram_available_on_an_unsupported_system_or_error_is_null(monkeypatch):
    monkeypatch.setattr(memory.sys, "platform", "sunos")
    assert memory.read_ram_available() == (None, None)
    monkeypatch.setattr(memory.sys, "platform", "linux")
    monkeypatch.setattr(memory, "_ram_linux", lambda: 1 / 0)
    assert memory.read_ram_available() == (None, None)
    assert memory.read_ram() == (None, None)


def test_read_ram_used_is_total_minus_available(monkeypatch):
    monkeypatch.setattr(memory, "read_ram_available", lambda: (32768, 10000))
    assert memory.read_ram() == (32768, 22768)


def test_read_ram_available_real_system_is_plausible():
    total, available = memory.read_ram_available()
    if total is not None:
        assert 0 <= available <= total


def test_ram_available_threshold_is_2048_mib_exclusive():
    assert memory.RAM_AVAILABLE_MIN_MIB == 2048
    assert memory.ram_available_low(2047) is True
    assert memory.ram_available_low(2048) is False
    assert memory.ram_available_low(None) is False
    assert memory.RAM_AVAILABLE_WARNING == "RAM disponible < 2 Gio à la pointe"


def test_ram_available_min_of_reads_v1_lines_as_unknown():
    v1 = {"schema": "qb.memory/1"}
    assert memory.ram_available_min_of([v1]) is None
    assert memory.ram_available_min_of([v1, {"ram_available_min_mib": 5000}]) == 5000
    records = [
        {"ram_available_min_mib": 5000},
        {"ram_available_min_mib": None},
        {"ram_available_min_mib": 1900},
    ]
    assert memory.ram_available_min_of(records) == 1900


def _v2_record():
    sampler = MemorySampler(Probe([_available(1800)]), wait=fake_wait(0))
    sampler.sample()
    return {
        "schema": "qb.memory/2",
        "key": "c|m|0",
        "manifest": "a" * 64,
        "campaign": "c",
        "model": "m",
        **sampler.summary(),
        "created_at": "2026-12-09T10:00:00Z",
    }


def test_memory_v2_schema_requires_the_field_and_v1_stays_valid():
    record = _v2_record()
    assert record["ram_available_min_mib"] == 1800
    assert validate(record) == "qb.memory/2"
    validate({**record, "ram_available_min_mib": None})
    without = {k: v for k, v in record.items() if k != "ram_available_min_mib"}
    with pytest.raises(SchemaValidationError):
        validate(without)
    # Les lignes /1 des campagnes existantes restent valides, sans le champ.
    assert validate({**without, "schema": "qb.memory/1"}) == "qb.memory/1"
    with pytest.raises(SchemaValidationError):
        validate({**record, "schema": "qb.memory/1"})  # /1 est fermé : pas de champ en trop
    with pytest.raises(SchemaValidationError):
        validate({**record, "ram_available_min_mib": -1})
