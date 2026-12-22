"""``cover_art`` and ``music_video``: the requests, with HTTP faked. Nothing is billed."""

import pytest

from arioso.base import AudioResult, Song
from arioso.platforms.sunoapi.task_store import SunoTasks
from tests.platforms.test_sunoapi_mashup import Reply, suno  # noqa: F401 -- the faked wire

SONG = Song(
    id="clip-1",
    title="Tune",
    audio=AudioResult(format="mp3"),
    platform="sunoapi",
    status="complete",
    metadata={"task_id": "t0"},
)


@pytest.fixture
def kept(suno, tmp_path):
    """The faked wire over a real task store in a temporary folder."""
    del suno._record_task
    suno._task_store = SunoTasks(tmp_path)
    return suno


def test_cover_art_waits_for_the_images(kept):
    kept.session.get.return_value = Reply(
        {"successFlag": 1, "response": {"images": ["https://x/1.png"]}}
    )
    assert kept.cover_art(SONG, poll_interval=0) == ["https://x/1.png"]
    ((path, payload),) = kept.posted
    assert path == "/api/v1/suno/cover/generate" and payload["taskId"] == "t0"


def test_cover_art_asked_twice_reads_the_first_request(kept):
    class Again(Reply):
        def json(self):
            return {"code": 409, "msg": "exists", "data": {"taskId": "first"}}

    kept.session.post.side_effect = lambda *a, **k: Again({})
    assert kept.cover_art("t0", wait_for_completion=False) == "first"


def test_a_failed_cover_ends_the_wait(kept):
    kept.session.get.return_value = Reply({"successFlag": 3, "errorMessage": "no"})
    with pytest.raises(RuntimeError, match="cover art failed"):
        kept.cover_art("t0", poll_interval=0)


def test_music_video_returns_the_url(kept):
    kept.session.get.return_value = Reply(
        {"successFlag": "SUCCESS", "response": {"videoUrl": "https://x/v.mp4"}}
    )
    assert kept.music_video(SONG, poll_interval=0) == "https://x/v.mp4"
    ((path, payload),) = kept.posted
    assert path == "/api/v1/mp4/generate"
    assert (payload["taskId"], payload["audioId"]) == ("t0", "clip-1")
    assert "author" not in payload


@pytest.mark.parametrize(
    "options", [dict(), dict(task_id="t0", audio_id="t0"), dict(task_id="t0")]
)
def test_music_video_needs_a_track(kept, options):
    with pytest.raises(ValueError):
        kept.music_video(**options)
    assert not kept.posted


def test_cover_art_needs_a_task(kept):
    with pytest.raises(ValueError):
        kept.cover_art("")
    assert not kept.posted


class Exists(Reply):
    status_code = 409

    def __init__(self, data=None):
        super().__init__(data)

    def json(self):
        return {"code": 409, "msg": "Mp4 record already exists", "data": self.data}

    def raise_for_status(self):
        raise OSError("HTTP 409")


def test_a_video_already_paid_for_is_read_not_refused(kept):
    first = kept.music_video(SONG, wait_for_completion=False)
    kept.session.post.side_effect = lambda *a, **k: Exists()
    assert kept.music_video(SONG, wait_for_completion=False) == first
    with pytest.raises(ValueError, match="not with this author"):
        kept.music_video(SONG, author="me", wait_for_completion=False)
    with pytest.raises(OSError):  # another track: nothing recorded to fall back on
        kept.music_video(task_id="t9", audio_id="a9", wait_for_completion=False)
