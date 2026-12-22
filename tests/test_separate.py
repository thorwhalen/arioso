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


# ---------------------------------------------------------------------------------------------
# Review findings (one test each)


@pytest.fixture
def registry_denote(monkeypatch, fake_denote):
    """The fake denote, plus a registry: its backends' options and their licences."""
    module = sys.modules["denote"]
    params = {"torchaudio_hdemucs": ["audio", "sr", "segment_s", "sources"], "roformer": ["audio", "sr", "model", "sources"]}
    module.get_default_backend = lambda task: "torchaudio_hdemucs"
    module.get_config = lambda name: {"param_map": {p: {} for p in params[name]}}  # None = unsupported
    module.backend_table = lambda task: [
        {"name": "torchaudio_hdemucs", "weights_license": "unstated", "commercial_use": "unclear"},
        {"name": "roformer", "weights_license": "MIT", "commercial_use": "yes"},
    ]
    return fake_denote


def test_denote_refuses_an_option_its_backend_does_not_take(registry_denote):
    with pytest.raises(TypeError, match="segmnet_s"):
        arioso.separate(_mix(), segmnet_s=1)
    with pytest.raises(TypeError, match="stem_name"):
        arioso.separate(_mix(), stem_name="Piano")
    assert registry_denote == []
    arioso.separate(_mix(), segment_s=5)
    assert registry_denote[-1]["backend"] == "torchaudio_hdemucs"


def test_licence_note_prefers_the_checkpoint_licence(registry_denote, monkeypatch):
    module = sys.modules["denote"]
    plain = module.separate

    def with_raw(audio, **kwargs):
        result = plain(audio, **kwargs)
        result.raw = {"weights_license": "unstated", "commercial_use": "unclear"}
        return result

    monkeypatch.setattr(module, "separate", with_raw)
    stems = arioso.separate(_mix(), backend="roformer", model="other.ckpt")
    assert "weights licence: unstated, commercial use: unclear" in stems.notes


def test_float_mix_is_not_clipped_and_frames_first_arrays_are_read(fake_denote, monkeypatch):
    import soundfile

    seen = {}
    module = sys.modules["denote"]
    plain = module.separate

    def read_back(audio, **kwargs):
        seen["peak"] = float(np.abs(soundfile.read(audio)[0]).max())
        return plain(audio, **kwargs)

    monkeypatch.setattr(module, "separate", read_back)
    arioso.separate((np.full((2, 64), 1.5, dtype=np.float32), SR))
    assert seen["peak"] == pytest.approx(1.5)
    frames_first = stems_from_arrays(
        {"vocals": np.ones((SR, 2)), "other": np.ones((SR, 2))}, SR, kind="all", names=None, platform="p"
    )
    assert frames_first["vocals"].duration_seconds == pytest.approx(1.0)


def test_url_suffix_ignores_the_query(monkeypatch, tmp_path):
    from arioso import separation

    monkeypatch.setattr(
        "arioso.fetch_audio", lambda song: Song(audio=AudioResult(audio_bytes=b"x", format=song.audio.format))
    )
    path = separation._mix_file("https://cdn.example/a.mp3?sig=x", tmp_path)
    assert Path(path).name == "mix.mp3"


def test_stems_compare_as_mappings():
    # (Stems of waveforms compare through AudioResult's own dataclass equality, which
    # cannot compare arrays: a pre-existing limit of AudioResult, not of Stems.)
    url_stems = Stems({"vocals": AudioResult(audio_url="u")}, platform="p")
    assert url_stems == {"vocals": AudioResult(audio_url="u")}


@patch("arioso.platforms._base_adapter.make_session")
def test_suno_pending_handle_keeps_the_request_across_checks(mock_make_session):
    done = {"code": 200, "data": {"successFlag": "SUCCESS", "response": {
        "vocalUrl": "v", "drumsUrl": "d", "bassUrl": "b", "guitarUrl": "g"}}}
    adapter, _ = _adapter(mock_make_session, PENDING, done)
    pending = adapter.separate(SUNO_SONG, stems=["drums"], wait_for_completion=False)
    with patch("arioso.registry.get_platform", return_value={"adapter": adapter}):
        still = arioso.check_separation(pending)
        assert still.status == "pending" and still.metadata["keep"] == ("drums",)
        final = arioso.check_separation(still)
    assert list(final) == ["drums"]
    assert any("dropped" in n for n in final.notes)


@patch("arioso.platforms._base_adapter.make_session")
def test_suno_keeps_paid_stems_when_one_asked_for_is_missing(mock_make_session):
    done = {"code": 200, "data": {"successFlag": "SUCCESS", "response": {"drumsUrl": "d", "bassUrl": "b"}}}
    adapter, _ = _adapter(mock_make_session, done)
    stems = adapter.separate(SUNO_SONG, stems=["drums", "brass"])
    assert list(stems) == ["drums"]
    assert any("no ['brass']" in n for n in stems.notes)


@patch("arioso.platforms._base_adapter.make_session")
def test_suno_callback_exception_with_stems_keeps_them(mock_make_session):
    record = dict(DONE_VOCAL["data"], successFlag="CALLBACK_EXCEPTION")
    adapter, _ = _adapter(mock_make_session, {"code": 200, "data": record})
    stems = adapter.separate(SUNO_SONG)
    assert list(stems) == ["vocals", "instrumental"]
    assert any("CALLBACK_EXCEPTION" in n for n in stems.notes)


def test_suno_labels_map_to_stem_names_and_duplicates_survive():
    from arioso.platforms.sunoapi.adapter import _stems_from_separation

    found, ids = _stems_from_separation({
        "fxUrl": "https://a/fx.mp3",
        "originData": [
            {"id": "f", "audio_url": "https://b/fx.mp3?resigned", "stem_type_group_name": "FX/Other"},
            {"id": "p1", "audio_url": "https://a/p1.mp3", "stem_type_group_name": "Piano"},
            {"id": "p2", "audio_url": "https://a/p2.mp3", "stem_type_group_name": "Piano"},
        ],
    })
    assert ids == {"fx": "f", "piano": "p1", "piano_2": "p2"}
    assert sorted(found) == ["fx", "piano", "piano_2"]


def test_suno_song_list_skips_separation_tasks():
    from arioso.platforms.sunoapi import library

    tasks = {
        "sep": {"operation": "separate", "response": {}},
        "gen": {"operation": "generate", "response": {"response": {"sunoData": [{"id": "s1", "title": "t", "audioUrl": "u"}]}}},
    }
    songs = list(library.list_songs(tasks=tasks, refresh=False))
    assert [s["task_id"] for s in songs] == ["gen"]


def test_a_stem_that_cannot_be_saved_does_not_lose_the_others(tmp_path, monkeypatch):
    from arioso import _audio
    from arioso.base import AudioResult

    def save_song(song, path):
        if song.title == "vocals":
            raise OSError("gone")
        return path

    monkeypatch.setattr(_audio, "save_song", save_song)
    stems = arioso.Stems(
        {
            "vocals": AudioResult(audio_url="https://x/v"),
            "drums": AudioResult(audio_url="https://x/d"),
        },
        notes=["billed"],
    )
    with pytest.raises(RuntimeError, match="(?s)drums.*https://x/v.*billed"):
        stems.save(tmp_path)


def test_a_stem_only_in_memory_is_kept_elsewhere_when_saving_fails(tmp_path, monkeypatch):
    import tempfile

    from arioso import _audio
    from arioso.base import AudioResult

    real = _audio.save_song

    def save_song(song, path):
        if str(path).startswith(str(tmp_path / "out")):
            raise OSError("disk full")
        return real(song, path)

    monkeypatch.setattr(_audio, "save_song", save_song)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    stems = arioso.Stems({"vocals": AudioResult(audio_bytes=b"paid", format="mp3")})
    with pytest.raises(RuntimeError, match="kept at"):
        stems.save(tmp_path / "out")
    [kept] = tmp_path.glob("stems-*/vocals*")
    assert kept.read_bytes() == b"paid"
