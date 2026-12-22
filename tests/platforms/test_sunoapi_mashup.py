"""``boost_style`` and ``mashup``: the requests, with HTTP faked. Nothing is billed."""

import os
from unittest.mock import MagicMock

import pytest

from arioso.platforms.sunoapi.adapter import Adapter
from arioso.platforms.sunoapi.config import PLATFORM_CONFIG


class Reply:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        pass

    def json(self):
        return {"code": 200, "data": self.data}


@pytest.fixture
def suno():
    """The real adapter with only the wire faked, so its field check runs."""
    adapter = Adapter(PLATFORM_CONFIG)
    adapter.posted, adapter.uploaded, adapter.recorded = [], [], []
    adapter.answer = {"taskId": "t1", "result": "dark synth pop"}
    adapter.session = MagicMock()

    def post(url, *, json, **kwargs):
        adapter.posted.append((url[len(adapter.base_url) :], json))
        return Reply(adapter.answer)

    adapter.session.post.side_effect = post
    adapter._record_task = lambda task_id, **record: adapter.recorded.append(
        (task_id, record["operation"])
    )
    adapter.upload_file = lambda path: adapter.uploaded.append(path) or "https://x/up.mp3"
    return adapter


def test_boost_style_returns_the_text_and_raises_without_one(suno):
    assert suno.boost_style("Pop") == "dark synth pop"
    assert suno.posted == [("/api/v1/style/generate", {"content": "Pop"})]
    with pytest.raises(ValueError):
        suno.boost_style("  ")
    suno.answer = {"errorMessage": "nope"}
    with pytest.raises(RuntimeError, match="nope"):
        suno.boost_style("Pop")


def test_mashup_uploads_what_is_not_a_url_and_sends_both(suno):
    songs = suno.mashup(["https://x/a.mp3", b"abc"], prompt="a party mix")
    ((endpoint, payload),) = suno.posted
    assert endpoint == "/api/v1/generate/mashup"
    assert payload["uploadUrlList"] == ["https://x/a.mp3", "https://x/up.mp3"]
    assert payload["customMode"] is False and payload["model"] == "V5"
    assert payload["prompt"] == "a party mix" and payload["callBackUrl"]
    assert "style" not in payload and "title" not in payload
    assert [(s.id, s.status) for s in songs] == [("t1", "pending")]
    assert suno.recorded == [("t1", "mashup")]
    assert not os.path.exists(suno.uploaded[0])  # the temp copy of the bytes is gone


def test_mashup_custom_mode_carries_style_title_and_controls(suno):
    suno.mashup(
        ["https://x/a.mp3", "https://x/b.mp3"],
        style="house",
        title="Two",
        instrumental=True,
        style_weight=0.7,
        audio_weight=0,
    )
    payload = suno.posted[0][1]
    assert payload["customMode"] is True and payload["audioWeight"] == 0
    assert (payload["style"], payload["title"], payload["styleWeight"]) == ("house", "Two", 0.7)


@pytest.mark.parametrize(
    "sources, kwargs",
    [
        ("https://x/a.mp3", {"prompt": "p"}),
        (["https://x/a.mp3"], {"prompt": "p"}),
        (["https://x/a.mp3", "https://x/b.mp3"], {}),
        (["https://x/a.mp3", "https://x/b.mp3"], {"style": "s", "prompt": "p"}),
        (["https://x/a.mp3", "https://x/b.mp3"], {"prompt": "p", "model": "V6"}),
        (["https://x/a.mp3", "https://x/b.mp3"], {"prompt": "p", "vocal_gender": "f"}),
        (["https://x/a.mp3", "missing.mp3"], {"prompt": "p"}),
        (["https://x/a.mp3", "https://x/b.mp3"], {"prompt": "   "}),
        ([b"abc", b""], {"prompt": "p"}),
    ],
)
def test_a_bad_mashup_request_uploads_and_bills_nothing(suno, sources, kwargs):
    with pytest.raises(ValueError):
        suno.mashup(sources, **kwargs)
    assert not suno.posted and not suno.uploaded
