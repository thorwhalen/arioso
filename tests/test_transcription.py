"""arioso.transcribe through a fake denote."""

import sys
import types

import numpy as np
import pytest

import arioso
from arioso import transcription


@pytest.fixture
def denote(monkeypatch):
    calls = []

    class Midi:
        def write(self, path):
            open(path, "wb").write(b"MThd")

    def transcribe(audio, *, backend=None, **kwargs):
        calls.append((audio, backend, kwargs))
        return types.SimpleNamespace(midi=Midi(), notes=["n1"], raw="r", backend="bp")

    fake = types.SimpleNamespace(
        transcribe=transcribe,
        get_default_backend=lambda task: {"transcribe": "bp"}[task],
        get_config=lambda name: {
            "param_map": {"audio": 1, "onset_threshold": 1, "min_note_length": 1, "model": None}
        },
    )
    monkeypatch.setitem(sys.modules, "denote", fake)
    monkeypatch.setattr(transcription, "_loaded_models", set())
    return calls


def test_it_passes_a_file_and_options_to_denote_and_saves_midi(denote, tmp_path):
    heard = arioso.transcribe((np.zeros(800), 8000), onset_threshold=0.3)
    [(path, backend, options)] = denote
    assert path.endswith(".wav") and backend == "bp"
    assert options == {"onset_threshold": 0.3}
    assert (heard.events, heard.backend, heard.raw) == (["n1"], "bp", "r")
    assert heard.save(tmp_path / "out" / "a.mid").read_bytes() == b"MThd"


def test_an_unknown_option_or_platform_is_an_error(denote):
    with pytest.raises(TypeError, match="onset_threshold"):
        arioso.transcribe("a.wav", onset=0.3)
    with pytest.raises(ValueError, match="cannot transcribe"):
        arioso.transcribe("a.wav", platform="musicgen")
    assert denote == []


def test_an_option_the_backend_maps_to_nothing_is_refused(denote):
    with pytest.raises(TypeError, match="model"):
        arioso.transcribe("a.wav", model="big")
    assert denote == []


def test_basic_pitch_gets_its_own_shortest_note_in_seconds(denote, monkeypatch):
    fake = sys.modules["denote"]
    monkeypatch.setattr(fake, "get_default_backend", lambda task: "basic_pitch")
    arioso.transcribe((np.zeros(800), 8000))
    assert denote[0][2] == {"min_note_length": 0.128}
