"""Waiting for a billed generation: failed reads, partial records, refused controls."""

import time
from unittest.mock import MagicMock

import pytest

from arioso.base import AudioResult, Song
from arioso.cover import wait_for_songs
from arioso.platforms.sunoapi.adapter import STATUS_READ_TIMEOUT_S
from arioso.platforms.sunoapi.task_store import SunoTasks
from arioso.tools import poll_status
from tests.platforms.test_sunoapi_mashup import suno  # noqa: F401 -- the faked wire

_TAKES = [{"id": "a", "audioUrl": "https://x/a"}, {"id": "b", "audioUrl": "https://x/b"}]


def _reply(status, takes=()):
    reply = MagicMock()
    data = {"status": status, "response": {"sunoData": list(takes)}}
    reply.json.return_value = {"code": 200, "data": data}
    return reply


@pytest.fixture
def billed(suno, tmp_path):
    suno._task_store = SunoTasks(root_dir=str(tmp_path))
    del suno._record_task  # the real one, into that store
    post = MagicMock()
    post.json.return_value = {"code": 200, "data": {"taskId": "t1"}}
    suno.session.post = MagicMock(return_value=post)
    suno.session.get = MagicMock()
    return suno


def _generate(billed, **kwargs):
    return billed.generate("p", wait_for_completion=True, **{"poll_interval": 0, **kwargs})


def test_a_reset_does_not_end_the_wait_on_a_billed_job(billed):
    billed.session.get.side_effect = [ConnectionError("reset"), _reply("SUCCESS", _TAKES)]
    assert [song.id for song in _generate(billed)] == ["a", "b"]
    assert billed.session.get.call_args.kwargs["timeout"] == STATUS_READ_TIMEOUT_S


def test_one_take_of_two_is_not_the_end(billed):
    billed.session.get.side_effect = [
        _reply("FIRST_SUCCESS", _TAKES[:1]),
        _reply("SUCCESS", _TAKES),
    ]
    assert len(_generate(billed)) == 2


def test_the_timeout_names_the_task_and_the_status(billed):
    billed.session.get.return_value = _reply("CALLBACK_EXCEPTION")
    with pytest.raises(TimeoutError, match=r"(?s)t1.*CALLBACK_EXCEPTION"):
        _generate(billed, poll_interval=0.01, timeout=0.05)


def test_a_callback_exception_is_not_listed_as_failed(billed):
    billed.session.get.return_value = _reply("CALLBACK_EXCEPTION", _TAKES)
    _generate(billed)
    assert list(billed.tasks.failed()) == []
    assert list(billed.tasks.pending()) == ["t1"]


@pytest.mark.parametrize(
    "method, controls",
    [
        ("upload_cover", {"style_weight": 2}),
        ("upload_cover", {"variety": 10**6}),
        ("upload_extend", {"audio_weight": 2}),
    ],
)
def test_bad_controls_are_refused_before_the_upload(billed, method, controls):
    billed.upload_file = MagicMock()
    with pytest.raises(ValueError):
        getattr(billed, method)("song.wav", **controls)
    billed.upload_file.assert_not_called()
    billed.session.post.assert_not_called()


def test_both_takes_of_a_stuck_partial_status_are_returned_not_lost(billed):
    billed.session.get.return_value = _reply("FIRST_SUCCESS", _TAKES)
    with pytest.warns(UserWarning, match="finished take"):
        assert len(_generate(billed, poll_interval=0.01, timeout=0.05)) == 2


def test_poll_status_waits_like_generate_does(billed):
    billed.session.get.side_effect = [
        ConnectionError("reset"),
        _reply("FIRST_SUCCESS", _TAKES[:1]),
        _reply("SUCCESS", _TAKES),
    ]
    assert len(poll_status("t1", adapter=billed, poll_interval=0)) == 2


def test_the_cover_wait_survives_a_reset_and_waits_for_the_second_take(billed):
    billed.session.get.side_effect = [_reply("FIRST_SUCCESS", _TAKES[:1])]
    first = billed.get_status("t1")
    billed.session.get.side_effect = [
        ConnectionError("reset"),
        _reply("SUCCESS", _TAKES),
    ]
    check = lambda song: billed.get_status("t1")
    assert len(wait_for_songs(first, check=check, poll_interval=0)) == 2


def test_the_separation_wait_survives_a_reset(billed):
    done = MagicMock()
    done.json.return_value = {
        "code": 200,
        "data": {"successFlag": "SUCCESS", "response": {}},
    }
    billed.session.get.side_effect = [ConnectionError("reset"), done]
    song = Song(
        id="a",
        audio=AudioResult(format="mp3"),
        platform="sunoapi",
        metadata={"task_id": "t0"},
    )
    assert billed.separate(song, poll_interval=0).status == "complete"
    assert billed.session.get.call_args.kwargs["timeout"] == STATUS_READ_TIMEOUT_S


def test_the_cover_wait_returns_finished_takes_of_a_stuck_partial_status(billed):
    billed.session.get.return_value = _reply("FIRST_SUCCESS", _TAKES)
    first = billed.get_status("t1")
    check = lambda song: billed.get_status("t1")
    with pytest.warns(UserWarning, match="finished"):
        songs = wait_for_songs(first, check=check, poll_interval=0.01, timeout=0.05)
    assert len(songs) == 2


def test_the_cover_wait_does_not_retry_a_refused_key():
    pending = [Song(id="t1", platform="sunoapi", status="pending", audio=None)]
    check = MagicMock(side_effect=RuntimeError("sunoapi error (code 401): no"))
    with pytest.raises(RuntimeError, match="401"):
        wait_for_songs(pending, check=check, poll_interval=0)
    check.assert_called_once()


def test_a_job_that_finishes_during_the_last_pause_is_not_reported_as_timed_out(billed):
    billed.session.get.side_effect = [_reply("PENDING"), _reply("SUCCESS", _TAKES)]
    assert len(_generate(billed, poll_interval=60, timeout=0.05)) == 2


def test_the_cover_wait_reads_once_more_after_its_last_pause():
    pending = [Song(id="t1", platform="sunoapi", status="pending", audio=None)]
    done = [Song(id="t1", platform="sunoapi", status="complete", audio=None)]
    check = MagicMock(side_effect=[pending, done])
    assert wait_for_songs(pending, check=check, poll_interval=60, timeout=0.05) == done


def test_one_take_with_a_failed_callback_waits_for_the_second(billed):
    billed.session.get.side_effect = [
        _reply("CALLBACK_EXCEPTION", _TAKES[:1]),
        _reply("CALLBACK_EXCEPTION", _TAKES),
    ]
    assert len(_generate(billed)) == 2


def test_the_wait_for_a_second_take_after_a_failed_callback_is_bounded(billed):
    billed.session.get.return_value = _reply("CALLBACK_EXCEPTION", _TAKES[:1])
    wait = {"poll_interval": 0.01, "timeout": 60}
    assert len(billed.wait_for_songs("t1", callback_grace=0.05, **wait)) == 1
    assert billed.session.get.call_count > 1
    with pytest.warns(UserWarning, match="CALLBACK_EXCEPTION"):  # never past the timeout
        assert len(billed.wait_for_songs("t1", poll_interval=0.01, timeout=0.05)) == 1


def test_a_section_makes_one_take_so_a_failed_callback_ends_its_wait(billed):
    billed._record_task("t1", operation="replace_section", request_params={})
    billed.session.get.return_value = _reply("CALLBACK_EXCEPTION", _TAKES[:1])
    assert len(billed.wait_for_songs("t1", poll_interval=60)) == 1
    billed.session.get.assert_called_once()


def test_the_cover_wait_gives_a_second_take_a_bounded_time_after_a_failed_callback(billed):
    one, two = (_reply("CALLBACK_EXCEPTION", takes) for takes in (_TAKES[:1], _TAKES))
    wait = {"check": lambda song: billed.get_status("t1"), "poll_interval": 0.01, "timeout": 60}
    pending = [Song(id="t1", platform="sunoapi", status="pending", audio=None)]
    billed.session.get.side_effect = [one, two]
    assert len(wait_for_songs(pending, **wait)) == 2
    billed.session.get.side_effect = None
    billed.session.get.return_value = one
    assert len(wait_for_songs(pending, late_take_grace=0.05, **wait)) == 1


def test_the_cover_wait_asks_at_once_when_the_songs_are_not_in():
    pending = [Song(id="t1", platform="sunoapi", status="pending", audio=None)]
    done = [Song(id="t1", platform="sunoapi", status="complete", audio=None)]
    start = time.monotonic()
    assert wait_for_songs(pending, check=lambda song: done, poll_interval=60) == done
    assert time.monotonic() - start < 30
