"""Tests for arioso.separate: the local route (a fake denote) and sunoapi's stem endpoint (mocked HTTP)."""

import sys
import types
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

import arioso
from arioso import Song, AudioResult, Stems
from arioso.platforms.sunoapi.adapter import Adapter
from arioso.platforms.sunoapi.config import PLATFORM_CONFIG
from arioso.separation import stems_from_arrays

SR = 8000


@pytest.fixture
def fake_denote(monkeypatch):
    """A ``denote`` whose ``separate`` records its call and returns four constant stems."""
    calls = []

    def separate(audio, *, sr=None, backend=None, **kwargs):
        calls.append({"audio": audio, "sr": sr, "backend": backend, **kwargs})
        assert Path(audio).is_file(), "the mix reaches denote as a file"
        stems = {
            name: np.full((2, 16), value, dtype=np.float32)
            for name, value in [("drums", 0.1), ("bass", 0.2), ("other", 0.3), ("vocals", 0.4)]
        }
        return types.SimpleNamespace(stems=stems, sr=SR, backend=backend or "torchaudio_hdemucs")

    monkeypatch.setitem(sys.modules, "denote", types.SimpleNamespace(separate=separate))
    return calls


def _mix():
    return np.zeros((2, 64), dtype=np.float32), SR


def test_default_is_local_vocals_and_instrumental(fake_denote):
    stems = arioso.separate(_mix())
    assert isinstance(stems, Stems)
    assert list(stems) == ["vocals", "instrumental"]
    assert stems.platform == "denote" and stems.status == "complete"
    np.testing.assert_allclose(stems["instrumental"].audio_array, 0.6, rtol=1e-6)
    assert stems["vocals"].sample_rate == SR
    assert "instrumental = drums + bass + other" in stems.notes
    assert fake_denote[0]["backend"] is None  # denote picks its own default


def test_all_and_picked_stems_and_backend_passthrough(fake_denote):
    assert list(arioso.separate(_mix(), stems="all")) == ["drums", "bass", "other", "vocals"]
    picked = arioso.separate(_mix(), stems=["bass", "drums"], backend="demucs_mlx", shifts=2)
    assert list(picked) == ["bass", "drums"]
    assert fake_denote[-1]["backend"] == "demucs_mlx" and fake_denote[-1]["shifts"] == 2


def test_a_stem_the_backend_cannot_give_raises(fake_denote):
    with pytest.raises(ValueError, match="produced no \\['guitar'\\]"):
        arioso.separate(_mix(), stems=["guitar"])


def test_bad_requests_fail_before_any_work(fake_denote):
    with pytest.raises(ValueError, match="Unknown stem"):
        arioso.separate(_mix(), stems=["vocal"])
    with pytest.raises(ValueError, match="cannot separate"):
        arioso.separate(_mix(), platform="musicgen")
    with pytest.raises(KeyError, match="Unknown platform"):
        arioso.separate(_mix(), platform="no_such_platform")
    assert fake_denote == []


def test_encoded_song_keeps_its_format(fake_denote):
    song = Song(audio=AudioResult(audio_bytes=b"ID3fake", format="mp3"), platform="x")
    arioso.separate(song)
    assert fake_denote[0]["audio"].endswith(".mp3")


def test_save_writes_each_stem(fake_denote, tmp_path):
    paths = arioso.separate(_mix()).save(tmp_path / "out", prefix="take1_")
    assert sorted(p.name for p in paths.values()) == ["take1_instrumental.wav", "take1_vocals.wav"]
    assert all(p.is_file() for p in paths.values())


def test_instrumental_needs_a_vocal_split():
    with pytest.raises(ValueError, match="no vocals/rest split"):
        stems_from_arrays(
            {"other": np.ones((1, 4))}, SR, kind="vocals", names=("vocals", "instrumental"), platform="p"
        )


def test_separation_platforms_are_declared():
    assert arioso.separation_platforms()[:1] == ["denote"]
    assert "sunoapi" in arioso.separation_platforms()
    assert "musicgen" not in arioso.separation_platforms()


# ---------------------------------------------------------------------------------------------
# sunoapi


def _response(payload):
    response = MagicMock()
    response.json.return_value = payload
    return response


SUBMITTED = {"code": 200, "msg": "success", "data": {"taskId": "sep-1"}}
PENDING = {"code": 200, "data": {"taskId": "sep-1", "successFlag": "PENDING"}}
DONE_VOCAL = {
    "code": 200,
    "data": {
        "taskId": "sep-1",
        "successFlag": "SUCCESS",
        "response": {
            "originUrl": "https://cdn/o.mp3",
            "vocalUrl": "https://cdn/v.mp3",
            "instrumentalUrl": "https://cdn/i.mp3",
            "drumsUrl": None,
            "originData": [
                {"id": "a-v", "audio_url": "https://cdn/v.mp3", "duration": 12.5, "stem_type_group_name": "Vocals"},
                {"id": "a-i", "audio_url": "https://cdn/i.mp3", "duration": 12.5, "stem_type_group_name": "Instrumental"},
            ],
        },
    },
}


def _adapter(mock_make_session, *responses_get):
    session = MagicMock()
    session.post.return_value = _response(SUBMITTED)
    session.get.side_effect = [_response(r) for r in responses_get]
    mock_make_session.return_value = session
    return Adapter(PLATFORM_CONFIG), session


SUNO_SONG = Song(id="audio-9", platform="sunoapi", status="complete", metadata={"task_id": "gen-3"})


@patch("arioso.platforms._base_adapter.make_session")
def test_suno_separates_a_suno_song_by_its_ids(mock_make_session):
    adapter, session = _adapter(mock_make_session, PENDING, DONE_VOCAL)
    stems = adapter.separate(SUNO_SONG, poll_interval=0)
    url, kwargs = session.post.call_args[0][0], session.post.call_args[1]
    assert url.endswith("/api/v1/vocal-removal/generate")
    assert kwargs["json"]["type"] == "separate_vocal"
    assert kwargs["json"]["taskId"] == "gen-3" and kwargs["json"]["audioId"] == "audio-9"
    assert "audioUrl" not in kwargs["json"]
    assert {n: a.audio_url for n, a in stems.items()} == {
        "vocals": "https://cdn/v.mp3",
        "instrumental": "https://cdn/i.mp3",
    }
    assert stems.metadata["stem_ids"] == {"vocals": "a-v", "instrumental": "a-i"}
    assert stems["vocals"].duration_seconds == 12.5
    assert adapter.tasks["sep-1"]["operation"] == "separate"


@patch("arioso.platforms._base_adapter.make_session")
def test_suno_picks_the_cheapest_type_and_notes_the_drop(mock_make_session):
    done = {"code": 200, "data": {"successFlag": "SUCCESS", "response": {
        "vocalUrl": "v", "drumsUrl": "d", "bassUrl": "b", "guitarUrl": "g"}}}
    adapter, session = _adapter(mock_make_session, done)
    stems = adapter.separate("https://example.com/mix.mp3", stems=["drums", "bass"])
    payload = session.post.call_args[1]["json"]
    assert payload["type"] == "split_stem" and payload["audioUrl"] == "https://example.com/mix.mp3"
    assert list(stems) == ["drums", "bass"]
    assert any("dropped" in n and "guitar" in n for n in stems.notes)


@patch("arioso.platforms._base_adapter.make_session")
def test_suno_named_instrument_and_pending_handle(mock_make_session):
    adapter, session = _adapter(mock_make_session, DONE_VOCAL)
    pending = adapter.separate(SUNO_SONG, stem_name="Piano", wait_for_completion=False)
    payload = session.post.call_args[1]["json"]
    assert payload["type"] == "split_stem_advanced" and payload["stemName"] == "Piano"
    assert pending.status == "pending" and pending.id == "sep-1"
    with pytest.raises(ValueError, match="are 'pending'"):
        pending.save("/nonexistent")
    with patch("arioso.registry.get_platform", return_value={"adapter": adapter}):
        done = arioso.check_separation(pending)
    assert done.status == "complete" and "vocals" in done


@patch("arioso.platforms._base_adapter.make_session")
def test_suno_rejects_what_it_cannot_do_before_spending(mock_make_session):
    adapter, session = _adapter(mock_make_session)
    with pytest.raises(ValueError, match="no stem 'Banjolele'"):
        adapter.separate(SUNO_SONG, stem_name="Banjolele")
    with pytest.raises(ValueError, match="cannot give"):
        adapter.separate(SUNO_SONG, stems=["piano"])
    with pytest.raises(ValueError, match="not both"):
        adapter.separate(SUNO_SONG, stems="all", stem_name="Piano")
    session.post.assert_not_called()


@patch("arioso.platforms._base_adapter.make_session")
def test_suno_failed_task_raises(mock_make_session):
    failed = {"code": 200, "data": {"successFlag": "GENERATE_AUDIO_FAILED", "errorCode": 500, "errorMessage": "boom"}}
    adapter, _ = _adapter(mock_make_session, failed)
    with pytest.raises(RuntimeError, match="boom"):
        adapter.separate(SUNO_SONG)


@patch("arioso.platforms._base_adapter.make_session")
def test_suno_uploads_local_audio_within_the_size_limit(mock_make_session, tmp_path):
    adapter, session = _adapter(mock_make_session, DONE_VOCAL)
    uploaded = []
    adapter.upload_file = lambda path: uploaded.append(path) or "https://up/mix.mp3"
    mix = tmp_path / "mix.mp3"
    mix.write_bytes(b"\0" * 1024)
    adapter.separate(str(mix))
    assert uploaded == [str(mix)]
    assert session.post.call_args[1]["json"]["audioUrl"] == "https://up/mix.mp3"
    big = tmp_path / "big.mp3"
    big.write_bytes(b"\0" * (21 * 2**20))
    with pytest.raises(ValueError, match="at most 20 MB"):
        adapter.separate(str(big))


@patch("arioso.platforms._base_adapter.make_session")
def test_root_verb_routes_to_the_suno_adapter(mock_make_session):
    adapter, _ = _adapter(mock_make_session, DONE_VOCAL)
    with patch("arioso.registry.get_platform", return_value={"adapter": adapter}):
        stems = arioso.separate(SUNO_SONG, platform="sunoapi")
    assert stems.platform == "sunoapi" and list(stems) == ["vocals", "instrumental"]


def test_cli_separate_writes_the_stems(fake_denote, tmp_path):
    from arioso import cli
    from arioso._audio import write_wav

    mix = write_wav(*_mix(), tmp_path / "mix.wav")
    lines = cli.separate(mix, stems="drums, bass", output=str(tmp_path / "out"))
    assert [Path(line).name for line in lines[:2]] == ["drums.wav", "bass.wav"]
    assert lines[2].startswith("# separated by denote")
    assert "separate" in cli.commands
