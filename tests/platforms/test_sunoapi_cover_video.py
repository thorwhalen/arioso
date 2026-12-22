"""``cover_art`` and ``music_video``: the requests, with HTTP faked. Nothing is billed."""

import pytest

from arioso.base import AudioResult, Song
from tests.platforms.test_sunoapi_mashup import Reply, suno  # noqa: F401 -- the faked wire

SONG = Song(
    id="clip-1",
    title="Tune",
    audio=AudioResult(format="mp3"),
    platform="sunoapi",
    status="complete",
    metadata={"task_id": "t0"},
)


def test_cover_art_waits_for_the_images(suno):
    suno.session.get.return_value = Reply(
        {"successFlag": 1, "response": {"images": ["https://x/1.png"]}}
    )
    assert suno.cover_art(SONG, poll_interval=0) == ["https://x/1.png"]
    ((path, payload),) = suno.posted
    assert path == "/api/v1/suno/cover/generate" and payload["taskId"] == "t0"


def test_cover_art_asked_twice_reads_the_first_request(suno):
    class Again(Reply):
        def json(self):
            return {"code": 409, "msg": "exists", "data": {"taskId": "first"}}

    suno.session.post.side_effect = lambda *a, **k: Again({})
    assert suno.cover_art("t0", wait_for_completion=False) == "first"


def test_a_failed_cover_ends_the_wait(suno):
    suno.session.get.return_value = Reply({"successFlag": 3, "errorMessage": "no"})
    with pytest.raises(RuntimeError, match="cover art failed"):
        suno.cover_art("t0", poll_interval=0)


def test_music_video_returns_the_url(suno):
    suno.session.get.return_value = Reply(
        {"successFlag": "SUCCESS", "response": {"videoUrl": "https://x/v.mp4"}}
    )
    assert suno.music_video(SONG, poll_interval=0) == "https://x/v.mp4"
    ((path, payload),) = suno.posted
    assert path == "/api/v1/mp4/generate"
    assert (payload["taskId"], payload["audioId"]) == ("t0", "clip-1")
    assert "author" not in payload


@pytest.mark.parametrize(
    "options", [dict(), dict(task_id="t0", audio_id="t0"), dict(task_id="t0")]
)
def test_music_video_needs_a_track(suno, options):
    with pytest.raises(ValueError):
        suno.music_video(**options)
    assert not suno.posted


def test_cover_art_needs_a_task(suno):
    with pytest.raises(ValueError):
        suno.cover_art("")
    assert not suno.posted
