"""A batch must not be refused for the load of the model it loaded itself."""

import sys
import types

import numpy as np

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
