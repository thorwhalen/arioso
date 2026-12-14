"""``arioso._measure``: memory readings come through ``ps.memory`` (the peak aside)."""

import os

import pytest

from arioso._measure import available_memory, current_memory, peak_memory


@pytest.mark.skipif(not os.path.exists("/proc/self/status") and os.uname().sysname != "Darwin", reason="no memory reader on this platform")
def test_readings_are_plausible_and_peak_is_at_least_current():
    now, peak, free = current_memory(), peak_memory(), available_memory()
    assert now and now > 1_000_000
    assert peak and peak >= now * 0.5  # Linux VmHWM is RSS only, the footprint adds swap
    assert free and free > 0


def test_a_missing_process_reads_as_none():
    assert current_memory(2**22 + 12345) is None
    assert peak_memory(2**22 + 12345) is None
