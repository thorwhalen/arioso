"""``arioso._measure``: memory readings come through ``ps.memory``, the lifetime peak included."""

import sys

import pytest

from arioso import _measure
from arioso._measure import available_memory, current_memory, peak_memory
from ps.memory import SystemMemory


@pytest.mark.skipif(not sys.platform.startswith(("darwin", "linux")), reason="no memory reader on this platform")
def test_readings_are_plausible():
    now, peak, free = current_memory(), peak_memory(), available_memory()
    assert now and now > 1_000_000
    assert peak and peak > 1_000_000
    assert free and free > 0


def test_a_missing_process_reads_as_none():
    assert current_memory(2**22 + 12345) is None
    assert peak_memory(2**22 + 12345) is None


def test_peak_memory_delegates_to_ps_peak_footprint(monkeypatch):
    seen = []

    def fake(pid):
        seen.append(pid)
        return 7 * 2**20

    monkeypatch.setattr(_measure._ps_memory, "peak_footprint", fake)
    assert peak_memory(123) == 7 * 2**20
    assert peak_memory() == 7 * 2**20
    assert seen == [123, _measure.os.getpid()]


def test_available_memory_is_the_share_of_the_total(monkeypatch):
    monkeypatch.setattr(_measure._ps_memory, "system_memory", lambda: SystemMemory(total=64 * 2**30, available_percent=25.0))
    assert available_memory() == 16 * 2**30
    for reading in (SystemMemory(total=None, available_percent=50.0), SystemMemory(total=2**30, available_percent=None)):
        monkeypatch.setattr(_measure._ps_memory, "system_memory", lambda reading=reading: reading)
        assert available_memory() is None
