"""Suno-only methods: WAV conversion and lyrics (mocked HTTP, nothing billed)."""

from unittest.mock import MagicMock, patch

import pytest

from arioso.base import Song
from arioso.platforms.sunoapi.adapter import Adapter
from arioso.platforms.sunoapi.config import PLATFORM_CONFIG

SONG = Song(id="audio-9", platform="sunoapi", status="complete", metadata={"task_id": "gen-3"})


def _response(payload):
    r = MagicMock()
    r.json.return_value = payload
    return r


def _adapter(make_session, tmp_path, *records):
    session = MagicMock()
    session.post.return_value = _response({"code": 200, "data": {"taskId": "t1"}})
    session.get.side_effect = [_response({"code": 200, "data": r}) for r in records]
    make_session.return_value = session
    adapter = Adapter(PLATFORM_CONFIG)
    adapter._tasks = {}
    return adapter, session


@pytest.fixture(autouse=True)
def _no_task_store(monkeypatch):
    monkeypatch.setattr(Adapter, "tasks", property(lambda self: MagicMock()))


@patch("arioso.platforms._base_adapter.make_session")
def test_wav_of_a_song_is_polled_until_ready(make_session, tmp_path):
    adapter, session = _adapter(
        make_session,
        tmp_path,
        {"successFlag": "PENDING"},
        {"successFlag": "SUCCESS", "response": {"audioWavUrl": "https://x/a.wav"}},
    )
    wav = adapter.convert_to_wav(SONG, poll_interval=0)
    assert (wav.audio_url, wav.format) == ("https://x/a.wav", "wav")
    url = session.post.call_args.args[0]
    assert url.endswith("/api/v1/wav/generate")
    sent = session.post.call_args.kwargs["json"]
    assert (sent["taskId"], sent["audioId"]) == ("gen-3", "audio-9")


@patch("arioso.platforms._base_adapter.make_session")
def test_lyrics_come_back_as_versions(make_session, tmp_path):
    versions = [{"text": "la", "title": "A"}, {"text": "", "status": "failed"}]
    adapter, _ = _adapter(
        make_session, tmp_path, {"status": "SUCCESS", "response": {"data": versions}}
    )
    assert adapter.lyrics("a song about rain", poll_interval=0) == [{"title": "A", "text": "la"}]


@patch("arioso.platforms._base_adapter.make_session")
def test_a_failed_task_raises_and_bad_requests_are_not_sent(make_session, tmp_path):
    adapter, session = _adapter(
        make_session, tmp_path, {"status": "SENSITIVE_WORD_ERROR", "errorMessage": "no"}
    )
    for call in (lambda: adapter.lyrics("x" * 201), lambda: adapter.convert_to_wav()):
        with pytest.raises(ValueError):
            call()
    assert session.post.call_count == 0
    with pytest.raises(RuntimeError, match="SENSITIVE_WORD_ERROR"):
        adapter.lyrics("rain", poll_interval=0)
