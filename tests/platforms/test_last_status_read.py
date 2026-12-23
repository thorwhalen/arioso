"""Every REST wait reads once more after its last pause (fakes only, no network)."""

from unittest.mock import MagicMock

import pytest

from arioso.platforms._base_adapter import BaseRestAdapter
from arioso.platforms.beatoven.adapter import Adapter as Beatoven
from arioso.platforms.loudly.adapter import Adapter as Loudly
from arioso.platforms.mubert.adapter import Adapter as Mubert
from arioso.tools import poll_status

WAIT = {"poll_interval": 60, "timeout": 0.05}  # one read, one pause cut short, one read


def _adapter(cls, *replies):
    adapter = cls.__new__(cls)
    adapter.base_url, adapter.session = "https://example.org", MagicMock()
    reply = MagicMock()
    reply.json.side_effect = replies
    adapter.session.get.return_value = adapter.session.post.return_value = reply
    return adapter


def test_the_base_poll():
    adapter = _adapter(BaseRestAdapter, {"status": "running"}, {"status": "complete"})
    assert adapter._poll_until_complete("https://example.org/1", **WAIT)["status"] == "complete"


def test_loudly():
    adapter = _adapter(Loudly, {"status": "running"}, {"audio_url": "https://x/a"})
    assert adapter._poll_for_audio("1", **WAIT)[0].status == "complete"


def test_beatoven():
    adapter = _adapter(Beatoven)
    adapter.get_status = MagicMock(side_effect=["running", "composed"])
    adapter.get_audio_url = MagicMock(return_value="https://x/a")
    assert adapter._poll_and_fetch("1", **WAIT)[0].status == "complete"


def test_mubert():
    done = {"data": {"tasks": [{"task_id": "1", "download_link": "https://x/a"}]}}
    adapter = _adapter(Mubert, done)
    assert adapter._poll_for_track({}, **WAIT)[0].audio.audio_url == "https://x/a"
    adapter.session.post.assert_called_once()


def test_poll_status():
    adapter = MagicMock(spec=["get_status"])
    adapter.get_status.side_effect = [[MagicMock(status="running")], [MagicMock(status="complete")]]
    assert len(poll_status("t1", adapter=adapter, **WAIT)) == 1


def test_a_job_that_never_finishes_still_times_out():
    adapter = _adapter(BaseRestAdapter, *[{"status": "running"}] * 2)
    with pytest.raises(TimeoutError):
        adapter._poll_until_complete("https://example.org/1", **WAIT)
