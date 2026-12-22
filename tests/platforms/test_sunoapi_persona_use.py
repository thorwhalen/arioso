"""``persona_id``/``persona_model`` reach Suno, with HTTP faked. Nothing is billed."""

import pytest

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
