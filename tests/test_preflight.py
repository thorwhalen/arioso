"""The check that refuses to load a local model on a busy machine."""

import pytest

from arioso import ResourcesBusyError, _preflight


@pytest.fixture
def machine(monkeypatch):
    """A machine with 32 GB available and no load; tests change the readings."""
    state = {"available": 32e9, "load": 0.0}
    monkeypatch.delenv(_preflight.MIN_FREE_GB_VAR)
    monkeypatch.delenv(_preflight.MAX_LOAD_PER_CPU_VAR)
    monkeypatch.setattr(_preflight, "available_memory", lambda: state["available"])
    monkeypatch.setattr(_preflight, "_load_per_cpu", lambda: state["load"])
    return state


def test_an_idle_machine_passes(machine):
    _preflight.check_local_resources("yue")


@pytest.mark.parametrize(
    "reading, value, word",
    [("available", 2e9, "memory"), ("load", 3.0, "load average")],
)
def test_a_short_or_busy_machine_is_refused(machine, reading, value, word):
    machine[reading] = value
    with pytest.raises(ResourcesBusyError, match=word):
        _preflight.check_local_resources("musicgen")


def test_limits_can_be_changed_or_switched_off(machine, monkeypatch):
    machine.update(available=2e9, load=3.0)
    monkeypatch.setenv(_preflight.MIN_FREE_GB_VAR, "1")
    monkeypatch.setenv(_preflight.MAX_LOAD_PER_CPU_VAR, "0")
    _preflight.check_local_resources("musicgen")


def test_unknown_readings_do_not_refuse(machine):
    machine.update(available=None, load=None)
    _preflight.check_local_resources("musicgen")


def test_a_loader_refuses_before_importing_the_model(machine):
    from arioso.platforms.stable_audio.adapter import load_pipeline

    machine["available"] = 1e9
    with pytest.raises(ResourcesBusyError, match="stable_audio"):
        load_pipeline("stabilityai/stable-audio-open-1.0")
