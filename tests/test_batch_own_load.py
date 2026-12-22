"""A batch must not be refused for the load of the model it loaded itself."""

import sys
import types

import numpy as np
import pytest

import arioso._preflight
import arioso.separation
from arioso.seeds import hdemucs_vocals


def test_hdemucs_vocals_checks_the_machine_only_before_its_first_load(monkeypatch):
    checks = []
    monkeypatch.setattr(arioso._preflight, "check_local_resources", checks.append)
    monkeypatch.setattr(arioso.separation, "_loaded_models", set())
    vocals = np.zeros((2, 8), dtype="float32")
    result = types.SimpleNamespace(vocals=vocals, sr=44100)
    fake = types.SimpleNamespace(separate=lambda *a, **k: result)
    monkeypatch.setitem(sys.modules, "denote", fake)
    for _ in range(3):
        hdemucs_vocals(vocals, sr=44100)
    assert checks == ["denote"]


def test_a_call_that_failed_before_loading_leaves_the_next_one_checked(monkeypatch):
    checks, calls = [], []
    monkeypatch.setattr(arioso._preflight, "check_local_resources", checks.append)
    monkeypatch.setattr(arioso.separation, "_loaded_models", set())
    vocals = np.zeros((2, 8), dtype="float32")

    def separate(*a, **k):
        calls.append(1)
        if len(calls) == 1:
            raise OSError("download failed")
        return types.SimpleNamespace(vocals=vocals, sr=44100)

    monkeypatch.setitem(sys.modules, "denote", types.SimpleNamespace(separate=separate))
    with pytest.raises(OSError):
        hdemucs_vocals(vocals, sr=44100)
    hdemucs_vocals(vocals, sr=44100)
    hdemucs_vocals(vocals, sr=44100)
    assert checks == ["denote", "denote"]
