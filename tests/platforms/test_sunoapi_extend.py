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
    songs = adapter.generate(
        "warm folk", continue_from="clip-1", continue_at=30, title="T", model="V6"
    )
    url, payload = _sent(session)
    assert url.endswith("/api/v1/generate/extend")
    assert payload["audioId"] == "clip-1" and payload["continueAt"] == 30
    assert payload["style"] == "warm folk" and payload["model"] == "V6"
    assert "continue_clip_id" not in payload and "prompt" not in payload  # a description is never sung
    assert songs[0].id == "ext-1" and songs[0].status == "pending"
    assert adapter.tasks["ext-1"]["operation"] == "extend"


def test_extend_a_suno_song_sends_its_task_id(adapter_and_session):
    adapter, session = adapter_and_session
    adapter._record_task("gen-3", operation="generate", request_params={"model": "V5"})
    song = Song(id="audio-9", platform="sunoapi", status="complete", metadata={"task_id": "gen-3"})
    adapter.extend(song, lyrics="[Verse] more", genre="folk")
    _, payload = _sent(session)
    assert payload["audioId"] == "audio-9" and payload["taskId"] == "gen-3"
    assert payload["lyrics"] == "[Verse] more"
    assert payload["model"] == "V5"  # the source's model, as the docs require


def test_extend_refuses_what_the_endpoint_does_not_take(adapter_and_session):
    adapter, session = adapter_and_session
    with pytest.raises(ValueError, match="needs continue_from"):
        adapter.generate("x", continue_at=12)
    with pytest.raises(ValueError, match="no duration"):
        adapter.generate("x", continue_from="clip-1", duration=60, genre="folk")
    with pytest.raises(ValueError, match="needs model="):
        adapter.generate("x", continue_from="clip-unknown")
    with pytest.raises(ValueError, match="vocal_gender cannot"):
        adapter.extend("c", model="V6", instrumental=True, vocal_gender="f")
    with pytest.raises(ValueError, match="must be > 0"):
        adapter.extend("c", model="V6", continue_at=-5)
    pending = Song(id="t-1", platform="sunoapi", status="pending", metadata={"task_id": "t-1"})
    other = Song(id="m-1", platform="musicgen", status="complete", metadata={"task_id": "x"})
    for song in (pending, other):
        with pytest.raises(ValueError, match="needs a finished Suno clip"):
            adapter.extend(song, model="V6")
    session.post.assert_not_called()


def test_audio_input_strength_becomes_audio_weight_on_extend(adapter_and_session):
    adapter, session = adapter_and_session
    adapter.generate("x", continue_from="c", model="V6", audio_input_strength=0.613)
    assert _sent(session)[1]["audioWeight"] == 0.61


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
    arioso.generate_many(
        "folk", platform="sunoapi", continue_from="clip-1", continue_at=20, model="V6"
    )
    url, payload = _sent(session)
    assert url.endswith("/api/v1/generate/extend") and payload["continueAt"] == 20


def test_a_suno_song_passes_the_facade_check_without_a_warning(adapter_and_session):
    import warnings

    from arioso.services import _make_validated_generate

    adapter, session = adapter_and_session
    adapter._record_task("gen-3", operation="generate", request_params={"model": "V6_1"})
    song = Song(id="audio-9", platform="sunoapi", status="complete", metadata={"task_id": "gen-3"})
    generate = _make_validated_generate(adapter.generate, PLATFORM_CONFIG, "sunoapi")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        generate("folk", continue_from=song)
    assert _sent(session)[1]["model"] == "V6_1"


def test_upload_extend_sends_the_documented_controls(adapter_and_session):
    adapter, session = adapter_and_session
    adapter.upload_extend(
        "https://e.x/a.mp3", style="folk", weirdness=0.3, variety=2, vocal_gender="f"
    )
    url, payload = _sent(session)
    assert url.endswith("/api/v1/generate/upload-extend")
    assert (payload["weirdnessConstraint"], payload["variety"], payload["vocalGender"]) == (
        0.3,
        2,
        "f",
    )


def test_upload_methods_refuse_what_they_would_drop(adapter_and_session):
    adapter, session = adapter_and_session
    with pytest.raises(TypeError):  # used to vanish into **kwargs
        adapter.upload_extend("https://e.x/a.mp3", made_up=1)
    with pytest.raises(TypeError):
        adapter.upload_cover("https://e.x/a.mp3", made_up=1)
    with pytest.raises(ValueError, match="vocal_gender cannot"):
        adapter.upload_extend("https://e.x/a.mp3", instrumental=True, vocal_gender="m")
    session.post.assert_not_called()


def test_a_clip_id_alone_finds_its_model_in_the_task_store(adapter_and_session):
    adapter, session = adapter_and_session
    adapter._record_task(
        "gen-7",
        operation="generate",
        request_params={"model": "V6_WILD"},
        response={"response": {"sunoData": [{"id": "clip-a"}, {"id": "clip-b"}]}},
    )
    adapter.generate("folk", continue_from="clip-b")
    assert _sent(session)[1]["model"] == "V6_WILD"


def test_duration_is_offered_only_where_it_is_taken():
    ops = PLATFORM_CONFIG["param_map"]["duration"]["operations"]
    assert "extend" not in ops and {"generate", "cover"} <= set(ops)


def test_clip_model_is_public(adapter_and_session):
    adapter, _ = adapter_and_session
    adapter._record_task(
        "gen-8",
        operation="generate",
        request_params={"model": "V6_1"},
        response={"response": {"sunoData": [{"id": "clip-z"}]}},
    )
    assert adapter.clip_model("clip-z") == "V6_1"
    song = Song(id="clip-z", platform="sunoapi", status="complete", metadata={"task_id": "gen-8"})
    assert adapter.clip_model(song) == "V6_1"
    assert adapter.clip_model("not-here") is None


def test_a_zero_weight_is_sent_not_dropped(adapter_and_session):
    adapter, session = adapter_and_session
    adapter.upload_extend("https://e.x/a.mp3", audio_weight=0, style_weight=0)
    payload = _sent(session)[1]
    assert (payload["audioWeight"], payload["styleWeight"]) == (0, 0)
    adapter.upload_cover("https://e.x/a.mp3", audio_weight=0, weirdness=0)
    payload = _sent(session)[1]
    assert (payload["audioWeight"], payload["weirdnessConstraint"]) == (0, 0)
    adapter.upload_extend("https://e.x/a.mp3")
    assert "audioWeight" not in _sent(session)[1]
    with pytest.raises(ValueError, match="style_weight must be 0-1"):
        adapter.upload_extend("https://e.x/a.mp3", style_weight=2)
