"""add_vocals / add_instrumental (mocked HTTP, nothing billed)."""

from unittest.mock import MagicMock, patch

import pytest

from arioso.platforms.sunoapi.adapter import SUNO_DEFAULT_CALLBACK_URL, Adapter
from arioso.platforms.sunoapi.config import PLATFORM_CONFIG

URL = "https://x/in.mp3"
NEEDED = {"style": "folk", "title": "Rain", "negative_prompt": "metal"}


def _response(payload):
    r = MagicMock()
    r.json.return_value = payload
    return r


@pytest.fixture
def adapter(monkeypatch):
    monkeypatch.setattr(Adapter, "tasks", property(lambda self: MagicMock()))
    session = MagicMock()
    session.post.return_value = _response({"code": 200, "data": {"taskId": "t1"}})
    with patch("arioso.platforms._base_adapter.make_session", return_value=session):
        yield Adapter(PLATFORM_CONFIG)


@pytest.mark.parametrize(
    "method, path, style_field",
    [
        ("add_vocals", "/api/v1/generate/add-vocals", "style"),
        ("add_instrumental", "/api/v1/generate/add-instrumental", "tags"),
    ],
)
def test_the_request_has_the_documented_fields(adapter, method, path, style_field):
    (song,) = getattr(adapter, method)(
        URL, **NEEDED, lyrics="la", audio_weight=0, weirdness=0.5, variety=2
    )
    assert (song.id, song.status, song.metadata["task_id"]) == ("t1", "pending", "t1")
    assert adapter.session.post.call_args.args[0].endswith(path)
    sent = adapter.session.post.call_args.kwargs["json"]
    assert sent == {
        style_field: "folk",
        "title": "Rain",
        "negativeTags": "metal",
        "lyrics": "la",
        "uploadUrl": URL,
        "model": "V6",
        "callBackUrl": SUNO_DEFAULT_CALLBACK_URL,
        "audioWeight": 0,
        "weirdnessConstraint": 0.5,
        "variety": 2,
    }


@pytest.mark.parametrize("method", ["add_vocals", "add_instrumental"])
@pytest.mark.parametrize(
    "bad",
    [
        {"title": " "},
        {"negative_prompt": ""},
        {"style_weight": 2},
        {"vocal_gender": "x"},
        {"style": ""},
        {"model": "V7"},
        {"variety": 2.7},
        {"lyrics": "x" * 5001},
    ],
)
def test_a_bad_request_neither_uploads_nor_bills(adapter, method, bad):
    adapter.upload_file = MagicMock()
    with pytest.raises(ValueError):
        getattr(adapter, method)(__file__, **{**NEEDED, **bad})
    assert not adapter.upload_file.called
    assert not adapter.session.post.called


def test_a_local_file_is_uploaded_and_waiting_returns_the_takes(adapter):
    adapter.upload_file = MagicMock(return_value=URL)
    adapter.session.get.return_value = _response(
        {
            "code": 200,
            "data": {
                "status": "SUCCESS",
                "response": {"sunoData": [{"id": "a1", "audioUrl": "https://x/a.mp3"}]},
            },
        }
    )
    (song,) = adapter.add_vocals(__file__, **NEEDED, wait_for_completion=True)
    adapter.upload_file.assert_called_once_with(__file__)
    assert (song.id, song.audio_url) == ("a1", "https://x/a.mp3")


def test_lyrics_none_means_no_lyrics(adapter):
    adapter.add_vocals(URL, **NEEDED, lyrics=None)
    assert "lyrics" not in adapter.session.post.call_args.kwargs["json"]


def test_a_source_that_is_neither_file_nor_url_is_refused(adapter):
    with pytest.raises(ValueError, match="local file path or a URL"):
        adapter.add_instrumental("nope.mp3", **NEEDED)
