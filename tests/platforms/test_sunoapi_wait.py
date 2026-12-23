"""Waiting for a billed generation: failed reads, partial records, refused controls."""

from unittest.mock import MagicMock

import pytest

from arioso.platforms.sunoapi.adapter import STATUS_READ_TIMEOUT_S
from arioso.platforms.sunoapi.task_store import SunoTasks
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
