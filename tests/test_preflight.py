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


def _adapter(platform, **attrs):
    from importlib import import_module

    cls = import_module(f"arioso.platforms.{platform}.adapter").Adapter
    adapter = cls.__new__(cls)
    adapter.__dict__.update(attrs)
    return adapter


def _boom(*args, **kwargs):
    raise AssertionError("a model was started on a short machine")


def _loaders():
    """Every local load path, with its worker or runner stubbed to fail if reached."""
    from arioso import cover, seeds
    from arioso.platforms.ace_step._local import LocalAceStep
    from arioso.platforms.musicgen import backends
    from arioso.platforms.stable_audio.adapter import load_pipeline

    foundation = _adapter(
        "foundation_1", _worker=None, _make_worker=_boom, _device=None,
        _is_supported=lambda: True, _python=lambda: "python",
    )
    sa3 = _adapter("stable_audio_3", _run=_boom, _is_supported=lambda: True)
    ace = LocalAceStep.__new__(LocalAceStep)
    ace.__dict__.update(_worker=None, _make_worker=_boom)
    return {
        "ace_step": ace._ensure_worker,
        "foundation_1": lambda: foundation._ensure_worker(None),
        "stable_audio_3": lambda: sa3.generate("p"),
        "magenta_rt": _adapter("magenta_rt", _worker=None, _make_worker=_boom)._ensure_worker,
        "harmonai": _adapter("harmonai", _pipe=None)._ensure_model,
        "riffusion": _adapter("riffusion", _pipe=None)._ensure_model,
        "stable_audio": lambda: load_pipeline("x"),
        "yue": lambda: _adapter("yue")._generate_local(
            "p", lyrics="l", duration=30, model="m", batch_size=1,
            max_tokens=1, repetition_penalty=1.0, audio_input="",
        ),
        "audiocraft": lambda: backends.AudiocraftBackend.load("facebook/musicgen-small"),
        "transformers": lambda: backends.TransformersBackend.load("facebook/musicgen-small"),
        "mlx": lambda: backends.MlxBackend.load("facebook/musicgen-small", make_worker=_boom),
        "cover_lyrics": lambda: cover.vocal_lyrics("x.wav", separate=None, transcribe=_boom),
        "seeds_vocals": lambda: seeds.hdemucs_vocals(None, 44100),
    }


@pytest.mark.parametrize("name", sorted(_loaders()))
def test_every_local_load_path_refuses_on_a_short_machine(machine, monkeypatch, name):
    import sys
    import types

    machine["available"] = 1e9
    # stand-ins for optional packages a path imports before it loads anything
    for module in ("denote", "librosa"):
        monkeypatch.setitem(sys.modules, module, types.SimpleNamespace(separate=_boom, load=_boom))
    with pytest.raises(ResourcesBusyError):
        _loaders()[name]()


@pytest.mark.parametrize(
    "variant", ["medium", "large", "melody", "melody-large", "stereo-medium", "stereo-melody-large"]
)
def test_a_larger_checkpoint_needs_more_memory(machine, variant):
    machine["available"] = 8e9
    _preflight.check_local_resources("musicgen", model="facebook/musicgen-small")
    with pytest.raises(ResourcesBusyError):
        _preflight.check_local_resources("musicgen", model=f"facebook/musicgen-{variant}")


@pytest.mark.parametrize("value", ["nan", "-1", "lots"])
def test_a_bad_limit_is_an_error_not_a_disabled_check(machine, monkeypatch, value):
    monkeypatch.setenv(_preflight.MIN_FREE_GB_VAR, value)
    with pytest.raises(ValueError):
        _preflight.check_local_resources("musicgen")


def test_without_the_load_check_memory_is_still_checked(machine):
    machine["load"] = 50.0
    _preflight.check_local_resources("stable_audio_3", load=False)
    with pytest.raises(ResourcesBusyError):
        _preflight.check_local_resources("stable_audio_3")
    machine["available"] = 1e8
    with pytest.raises(ResourcesBusyError, match="memory"):
        _preflight.check_local_resources("stable_audio_3", load=False)


def test_only_a_take_that_just_ended_excuses_the_load(monkeypatch):
    from unittest.mock import MagicMock

    from arioso.base import AudioResult, Song
    from arioso.platforms.stable_audio_3 import adapter as module

    seen = []
    monkeypatch.setattr(
        _preflight, "check_local_resources", lambda name, *, load: seen.append(load)
    )
    done = Song(id="x", platform="stable_audio_3", status="complete", audio=AudioResult())
    monkeypatch.setattr(module, "song_from_wav", lambda *a, **k: done)

    def run(cmd, **kwargs):
        from pathlib import Path

        Path(cmd[cmd.index("--out") + 1]).write_bytes(b"w")
        return 0, ""

    sa3 = module.Adapter(runner=run, is_supported=lambda: True)
    monkeypatch.setattr(sa3, "runtime", MagicMock())  # nothing is installed here
    sa3.generate("p")
    sa3.generate("p")
    sa3._last_take_at -= _preflight.OWN_LOAD_SECONDS + 1
    sa3.generate("p")
    assert seen == [True, False, True]
