"""``arioso.extend``: routing and requests, with fake platforms (no model, no network)."""

import os

import pytest

import arioso
from arioso.base import AudioResult, Song
from arioso.platforms.musicgen.adapter import Adapter as MusicGen
from arioso.platforms.musicgen.config import PLATFORM_CONFIG as MUSICGEN
from arioso.platforms.sunoapi.adapter import Adapter as Suno
from arioso.platforms.sunoapi.config import PLATFORM_CONFIG as SUNO
from arioso.registry import get_platform


def _musicgen(calls):
    adapter = MusicGen(MUSICGEN, load_backend=lambda model: None)
    adapter.generate = lambda prompt, **kw: calls.append((prompt, kw)) or Song(platform="musicgen")
    return adapter


def _suno(calls):
    adapter = Suno(SUNO)
    for name in ("extend", "upload_extend"):
        setattr(adapter, name, lambda audio, _n=name, **kw: calls.append((_n, audio, kw)) or [Song()])
    return adapter


@pytest.fixture
def use(monkeypatch):
    def use(adapter, platform):
        entry = {**get_platform(platform), "adapter": adapter}
        monkeypatch.setattr("arioso.registry.get_platform", lambda name: entry)

    return use


@pytest.mark.parametrize(
    "seconds, rounds, per_round", [(None, 1, 10.0), (20, 1, 20.0), (50, 3, 50 / 3)]
)
def test_musicgen_splits_a_long_extension_into_rounds_that_fit_its_window(
    use, seconds, rounds, per_round
):
    calls = []
    use(_musicgen(calls), "musicgen")
    takes = arioso.extend(b"wav", seconds=seconds, prompt="drums")
    assert len(takes) == 1
    ((prompt, kw),) = calls
    assert prompt == "drums" and kw["continue_from"] == b"wav"
    assert kw["rounds"] == rounds and kw["extend_seconds"] == pytest.approx(per_round)
    assert kw["prompt_seconds"] + kw["extend_seconds"] <= 30


def test_what_a_platform_cannot_do_raises(use, tmp_path):
    with pytest.raises(ValueError, match="positive"):
        arioso.extend("x.wav", seconds=0)
    with pytest.raises(ValueError, match="cannot extend"):
        arioso.extend("x.wav", platform="mubert")
    use(_musicgen([]), "musicgen")
    for bad in ({"seconds": 0.005}, {"prompt_seconds": 29.99}):
        with pytest.raises(ValueError, match="at least"):
            arioso.extend(b"wav", **bad)
    with pytest.raises(ValueError, match="not a file"):
        arioso.extend(tmp_path / "nope.wav")
    with pytest.raises(TypeError):
        arioso.extend(b"wav", nonsense=1)
    calls = []
    use(_suno(calls), "sunoapi")
    with pytest.raises(ValueError, match="length"):
        arioso.extend("clip123", seconds=30, platform="sunoapi")
    with pytest.raises(FileNotFoundError):
        arioso.extend("missing.mp3", platform="sunoapi")
    with pytest.raises(ValueError, match="one of"):
        arioso.extend("clip123", platform="sunoapi", prompt="a", style="b")
    with pytest.raises(FileNotFoundError):
        arioso.extend(tmp_path / "riff", platform="sunoapi")
    with pytest.raises(ValueError, match="continue_at"):
        arioso.extend("https://x/a.mp3", platform="sunoapi", continue_at=-5)
    assert not calls  # nothing was billed


def test_suno_sends_files_and_urls_to_upload_extend_and_clips_to_extend(use, tmp_path):
    calls = []
    use(_suno(calls), "sunoapi")
    mix = tmp_path / "mix.mp3"
    mix.write_bytes(b"x")
    clip = Song(
        id="clip1", platform="sunoapi", status="complete", metadata={"task_id": "t1"}
    )
    other = Song(platform="musicgen", audio=AudioResult(audio_url="https://x/y.wav"))
    for audio in (mix, "https://x/a.mp3", other, "clip1", clip):
        arioso.extend(audio, platform="sunoapi", prompt="jazz")
    assert [(name, audio) for name, audio, _ in calls] == [
        ("upload_extend", str(mix)),
        ("upload_extend", "https://x/a.mp3"),
        ("upload_extend", "https://x/y.wav"),
        ("extend", "clip1"),
        ("extend", clip),
    ]
    assert calls[0][2] == {"style": "jazz", "wait_for_completion": True}
    assert calls[-1][2] == {"genre": "jazz", "wait_for_completion": True}


def test_both_platforms_are_listed():
    assert arioso.extension_platforms() == ["musicgen", "sunoapi"]


def test_suno_payloads_carry_the_style_and_uploaded_bytes_are_cleaned_up(use):
    adapter = Suno(SUNO)
    adapter._record_task = lambda *args, **kwargs: None
    posted, uploaded = [], []

    class Reply:
        def raise_for_status(self):
            pass

        def json(self):
            return {"code": 200, "data": {"taskId": "new"}}

    adapter._post = lambda endpoint, payload: posted.append((endpoint, payload)) or Reply()
    adapter.upload_file = lambda path: uploaded.append(path) or "https://x/up.mp3"
    use(adapter, "sunoapi")
    options = {"platform": "sunoapi", "model": "V5", "wait_for_completion": False}
    arioso.extend(b"abc", prompt="with drums", **options)
    arioso.extend("clip1", prompt="with strings", **options)
    assert [(e, p["style"]) for e, p in posted] == [
        ("/api/v1/generate/upload-extend", "with drums"),
        ("/api/v1/generate/extend", "with strings"),
    ]
    assert len(uploaded) == 1 and not os.path.exists(uploaded[0])


def test_a_stem_is_uploaded_and_empty_audio_is_not_billed(use):
    calls = []
    use(_suno(calls), "sunoapi")
    stem = Song(
        id="sep1:drums",
        platform="sunoapi",
        status="complete",
        metadata={"stem": "drums", "task_id": "sep1"},
        audio=AudioResult(audio_url="https://x/drums.mp3"),
    )
    arioso.extend(stem, platform="sunoapi")
    with pytest.raises(ValueError, match="empty"):
        arioso.extend(b"", platform="sunoapi")
    assert [(name, audio) for name, audio, _ in calls] == [
        ("upload_extend", "https://x/drums.mp3")
    ]


def test_musicgen_downloads_a_url_only_result_and_refuses_before_loading(
    use, monkeypatch
):
    class Response:
        content = b"mp3"

        def raise_for_status(self):
            pass

    monkeypatch.setattr("requests.get", lambda url, **kwargs: Response())
    calls = []
    use(_musicgen(calls), "musicgen")
    arioso.extend(AudioResult(audio_url="https://x/a.mp3"))
    assert calls[0][1]["continue_from"].audio.audio_bytes == b"mp3"
    np = pytest.importorskip("numpy")
    for bad in ({"audio": np.zeros(10)}, {"audio": b"wav", "continue_at": -1}):
        with pytest.raises(ValueError):
            arioso.extend(bad.pop("audio"), **bad)
    assert len(calls) == 1
