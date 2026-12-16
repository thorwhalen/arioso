"""sunoapi: continue_from goes to the extend endpoint, and no request carries a field its
endpoint does not document (mocked HTTP; issue #106)."""

from unittest.mock import MagicMock, patch

import pytest

from arioso import Song
from arioso.platforms.sunoapi.adapter import SUNO_DURATION_MODELS, SUNO_MODELS, Adapter
from arioso.platforms.sunoapi.config import PLATFORM_CONFIG

SUBMITTED = {"code": 200, "msg": "success", "data": {"taskId": "ext-1"}}


@pytest.fixture
def adapter_and_session():
    with patch("arioso.platforms._base_adapter.make_session") as make_session:
        session = MagicMock()
        session.post.return_value.json.return_value = SUBMITTED
        make_session.return_value = session
        yield Adapter(PLATFORM_CONFIG), session


def _sent(session):
    (url,), kwargs = session.post.call_args
    return url, kwargs["json"]


def test_continue_from_calls_the_extend_endpoint(adapter_and_session):
    adapter, session = adapter_and_session
    songs = adapter.generate("warm folk", continue_from="clip-1", continue_at=30, title="T")
    url, payload = _sent(session)
    assert url.endswith("/api/v1/generate/extend")
    assert payload["audioId"] == "clip-1" and payload["continueAt"] == 30
    assert payload["style"] == "warm folk" and payload["model"] == "V6"
    assert "continue_clip_id" not in payload and "prompt" not in payload  # a description is never sung
    assert songs[0].id == "ext-1" and songs[0].status == "pending"
    assert adapter.tasks["ext-1"]["operation"] == "extend"


def test_extend_a_suno_song_sends_its_task_id(adapter_and_session):
    adapter, session = adapter_and_session
    song = Song(id="audio-9", platform="sunoapi", status="complete", metadata={"task_id": "gen-3"})
    adapter.extend(song, lyrics="[Verse] more", genre="folk")
    _, payload = _sent(session)
    assert payload["audioId"] == "audio-9" and payload["taskId"] == "gen-3"
    assert payload["lyrics"] == "[Verse] more"


def test_extend_refuses_what_the_endpoint_does_not_take(adapter_and_session):
    adapter, session = adapter_and_session
    with pytest.raises(ValueError, match="needs continue_from"):
        adapter.generate("x", continue_at=12)
    with pytest.raises(ValueError, match="no duration"):
        adapter.generate("x", continue_from="clip-1", duration=60, genre="folk")
    session.post.assert_not_called()


def test_an_undocumented_field_is_refused_before_sending(adapter_and_session):
    adapter, session = adapter_and_session
    with pytest.raises(ValueError, match=r"does not document \['continue_clip_id'\]"):
        adapter._post("/api/v1/generate", {"prompt": "x", "continue_clip_id": "c"})
    with pytest.raises(ValueError, match="no documented fields"):
        adapter._post("/api/v1/generate/not-an-endpoint", {})
    session.post.assert_not_called()


def test_the_v6_1_models_are_known():
    assert {"V6_1", "V6_1_WILD"} <= set(SUNO_MODELS) & set(SUNO_DURATION_MODELS)
    assert {"V6_1", "V6_1_WILD"} <= set(PLATFORM_CONFIG["param_map"]["model"]["choices"])


def test_root_generate_routes_continue_from_to_extend(adapter_and_session, monkeypatch):
    import arioso
    from arioso import registry

    adapter, session = adapter_and_session
    monkeypatch.setattr(registry, "get_platform", lambda name: {"config": PLATFORM_CONFIG, "adapter": adapter})
    arioso.generate_many("folk", platform="sunoapi", continue_from="clip-1", continue_at=20)
    url, payload = _sent(session)
    assert url.endswith("/api/v1/generate/extend") and payload["continueAt"] == 20
