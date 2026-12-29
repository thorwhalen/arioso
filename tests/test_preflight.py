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


def _fake_worker(failing: list):
    from unittest.mock import MagicMock

    def call(*args, **kwargs):
        if failing:
            raise RuntimeError("out of memory")
        return {"out": "x.wav", "frames": 1}

    worker = MagicMock(running=True)
    worker.call.side_effect = call
    return worker


def _loader(platform, monkeypatch, *, failing=()):
    """The platform's local adapter, its workers fake; ``(render(model), workers)``."""
    from importlib import import_module
    from unittest.mock import MagicMock

    from arioso.base import AudioResult, Song

    where = {"ace_step": "ace_step._local", "magenta_rt": "magenta_rt.adapter"}
    module = import_module(f"arioso.platforms.{where[platform]}")
    done = Song(id="x", platform=platform, status="complete", audio=AudioResult())
    monkeypatch.setattr(module, "song_from_wav", lambda *a, **k: done)
    workers = []

    def make_worker(*args, **kwargs):
        workers.append(_fake_worker(failing))
        return workers[-1]

    cls = getattr(module, "LocalAceStep", None) or module.Adapter
    loader = cls.__new__(cls)
    loader.__dict__.update(_worker=None, _make_worker=make_worker)
    loader.__dict__.update(runtime=MagicMock(), config={"worker": platform})
    loader._magenta_home = dict
    return lambda model: loader.generate("p", model=model), workers


@pytest.mark.parametrize(
    "platform, first, other",
    [("ace_step", "turbo", "xl"), ("magenta_rt", "mrt2_small", "mrt2_base")],
)
def test_the_machine_is_checked_when_the_worker_has_something_to_load(
    machine, monkeypatch, platform, first, other
):
    render, workers = _loader(platform, monkeypatch)
    render(first)
    machine["available"] = 1e9
    render(first)  # already loaded: no check
    with pytest.raises(ResourcesBusyError, match="memory"):
        render(other)
    machine["available"] = 32e9
    render(other)
    machine["available"] = 1e9
    # ace_step holds one model at a time, magenta_rt keeps them all
    if platform == "ace_step":
        with pytest.raises(ResourcesBusyError):
            render(first)
    else:
        render(first)


@pytest.mark.parametrize(
    "platform, model", [("ace_step", "xl"), ("magenta_rt", "mrt2_base")]
)
def test_a_failed_load_or_a_dead_worker_is_checked_again(
    machine, monkeypatch, platform, model
):
    failing = []
    render, workers = _loader(platform, monkeypatch, failing=failing)
    render("turbo")
    failing.append(True)
    with pytest.raises(RuntimeError, match="out of memory"):
        render(model)
    machine["available"] = 1e9
    with pytest.raises(ResourcesBusyError):
        render(model)
    machine["available"] = 32e9
    failing.clear()
    render(model)
    machine["available"] = 1e9
    workers[-1].running = False
    with pytest.raises(ResourcesBusyError):
        render(model)


@pytest.mark.parametrize("platform", ["ace_step", "magenta_rt"])
def test_after_a_failed_render_our_own_load_does_not_refuse(
    machine, monkeypatch, platform
):
    failing = [True]
    render, workers = _loader(platform, monkeypatch, failing=failing)
    with pytest.raises(RuntimeError, match="out of memory"):
        render("m")
    machine["load"] = 50.0
    failing.clear()
    render("m")


def test_a_refusal_also_names_a_missing_package(machine):
    machine["available"] = 1e9
    with pytest.raises(ResourcesBusyError, match="not installed: no_such_package"):
        _preflight.check_local_resources("musicgen", needs=("no_such_package", "math"))


def test_yue_never_picks_the_local_model_by_itself(monkeypatch):
    adapter = _adapter("yue")
    monkeypatch.delenv("FAL_KEY", raising=False)
    monkeypatch.delenv("ARIOSO_YUE_RUNTIME", raising=False)
    with pytest.raises(ValueError, match="FAL_KEY"):
        adapter._resolve_backend()
    assert adapter._resolve_backend("local") == "local"
    monkeypatch.setenv("ARIOSO_YUE_RUNTIME", "local")
    assert adapter._resolve_backend() == "local"
    monkeypatch.setenv("FAL_KEY", "x")
    monkeypatch.delenv("ARIOSO_YUE_RUNTIME")
    assert adapter._resolve_backend() == "fal"
    with pytest.raises(ValueError, match="'fal' or 'local'"):
        adapter._resolve_backend("cloud")


def test_yue_takes_runtime_through_the_facade_without_a_warning():
    import warnings

    from arioso.registry import get_config
    from arioso.translation import check_supported_params

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        check_supported_params({"runtime": "local"}, get_config("yue"))


@pytest.mark.parametrize(
    "key, asked, used",
    [("k", None, "fal"), ("k", "local", "local"), ("", "local", "local")],
)
def test_yue_generate_goes_where_it_was_asked(monkeypatch, key, asked, used):
    from arioso import generate
    from arioso.platforms.yue.adapter import Adapter

    monkeypatch.setenv("FAL_KEY", key)
    monkeypatch.delenv("ARIOSO_YUE_RUNTIME", raising=False)
    went = []
    for name in ("fal", "local"):
        monkeypatch.setattr(
            Adapter, f"_generate_{name}", lambda *a, _n=name, **k: went.append(_n) or "song"
        )
    extra = {"runtime": asked} if asked else {}
    assert generate("p", platform="yue", **extra) == "song" and went == [used]


def test_yue_generate_without_a_key_loads_nothing(monkeypatch):
    from arioso import generate
    from arioso.platforms.yue.adapter import Adapter

    monkeypatch.delenv("FAL_KEY", raising=False)
    monkeypatch.delenv("ARIOSO_YUE_RUNTIME", raising=False)
    monkeypatch.setattr(Adapter, "_generate_local", _boom)
    with pytest.raises(ValueError, match="FAL_KEY"):
        generate("p", platform="yue")


def test_a_runs_own_take_excuses_the_load_for_a_while_only(machine):
    import time

    machine["load"] = 50.0
    with _preflight.own_run_load(time.time()):
        _preflight.check_local_resources("musicgen")
        machine["available"] = 1e8
        with pytest.raises(ResourcesBusyError, match="memory"):
            _preflight.check_local_resources("musicgen")
        machine["available"] = 32e9
    past, future = -_preflight.OWN_LOAD_SECONDS - 1, 3600
    for last_take_at in (None, time.time() + past, time.time() + future):
        with _preflight.own_run_load(last_take_at):
            with pytest.raises(ResourcesBusyError, match="load average"):
                _preflight.check_local_resources("musicgen")
    with pytest.raises(ResourcesBusyError, match="load average"):  # the block has ended
        _preflight.check_local_resources("musicgen")
