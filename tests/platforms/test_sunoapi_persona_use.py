"""``persona_id``/``persona_model`` reach Suno, with HTTP faked. Nothing is billed."""

import warnings

import pytest

from arioso.platforms.sunoapi.config import PLATFORM_CONFIG
from arioso.services import _make_validated_generate
from tests.platforms.test_sunoapi_cover_video import kept  # noqa: F401
from tests.platforms.test_sunoapi_mashup import suno  # noqa: F401 -- the faked wire

URL = "https://example.com/in.mp3"
VOICE = dict(persona_id="v1", persona_model="voice_persona")


@pytest.mark.parametrize(
    "call",
    [
        lambda s: s.generate("hi", genre="folk", **VOICE),
        lambda s: s.generate("hi", genre="folk", audio_input=URL, **VOICE),
        lambda s: s.generate("hi", continue_from="c1", model="V5", **VOICE),
        lambda s: s.extend("c1", model="V5", **VOICE),
        lambda s: s.upload_extend(URL, **VOICE),
        lambda s: s.upload_cover(URL, **VOICE),
    ],
)
def test_every_route_sends_the_persona(kept, call):
    call(kept)
    ((_, payload),) = kept.posted
    assert (payload["personaId"], payload["personaModel"]) == ("v1", "voice_persona")


def test_without_a_persona_no_field_is_sent(kept):
    kept.generate("hi", genre="folk")
    ((_, payload),) = kept.posted
    assert not {"personaId", "personaModel"} & set(payload)


@pytest.mark.parametrize(
    "call",
    [
        lambda s: s.generate("hi", persona_id="p1"),
        lambda s: s.generate("hi", genre="folk", persona_model="voice_persona"),
        lambda s: s.upload_cover(URL, persona_id="p1", persona_model="voice"),
        lambda s: s.upload_extend(URL, model="V4", **VOICE),
    ],
)
def test_what_suno_would_not_take_is_refused_before_sending(kept, call):
    kept.upload_file = lambda path: pytest.fail("uploaded")
    with pytest.raises(ValueError):
        call(kept)
    assert not kept.posted


@pytest.mark.parametrize(
    "options",
    [dict(), dict(audio_input=URL), dict(continue_from="c1", model="V5")],
)
def test_the_services_route_sends_the_persona(kept, options):
    """It drops what the config does not declare, so declare it."""
    config = PLATFORM_CONFIG
    generate = _make_validated_generate(kept.generate, config, "sunoapi")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        generate("hi", genre="folk", **options, **VOICE)
    ((_, payload),) = kept.posted
    assert (payload["personaId"], payload["personaModel"]) == ("v1", "voice_persona")


def test_a_style_persona_on_an_older_model_is_only_refused_for_a_new_song(kept):
    old = dict(model="V4_5", persona_id="p1", persona_model="style_persona")
    with pytest.raises(ValueError):
        kept.generate("hi", genre="folk", **old)
    kept.upload_cover(URL, **old)
    assert len(kept.posted) == 1


def test_suno_spelling_is_not_silently_dropped(kept):
    with pytest.raises(ValueError, match="persona_id"):
        kept.generate("hi", genre="folk", personaId="v1")
    assert not kept.posted
