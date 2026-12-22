"""``persona``, ``sounds`` and ``recover_links``: the requests, with HTTP faked. Nothing is billed."""

import pytest

from tests.platforms.test_sunoapi_cover_video import SONG, kept  # noqa: F401
from tests.platforms.test_sunoapi_mashup import Reply, suno  # noqa: F401 -- the faked wire


class Coded(Reply):
    def __init__(self, code, data):
        super().__init__(data)
        self.code = code

    def json(self):
        return {"code": self.code, "msg": "x", "data": self.data}


def test_persona_sends_the_track_and_returns_its_id(kept):
    kept.answer = {"personaId": "p1"}
    assert kept.persona(SONG, name="n", description="d")["personaId"] == "p1"
    ((path, payload),) = kept.posted
    assert path == "/api/v1/generate/generate-persona"
    assert payload == {"taskId": "t0", "audioId": "clip-1", "name": "n", "description": "d"}


def test_sounds_sends_only_what_was_set(kept):
    kept.sounds("rain", tempo=90, key="C#m", wait_for_completion=False)
    ((path, payload),) = kept.posted
    assert path == "/api/v1/generate/sounds"
    assert (payload["soundTempo"], payload["soundKey"], payload["model"]) == (90, "C#m", "V6")
    assert "soundLoop" not in payload and kept.tasks["t1"]["operation"] == "sounds"


def test_recovered_links_keep_polling_then_give_the_successes(kept):
    kept.answer = {"task_id": "r1"}
    tracks = [
        {"id": "a", "status": "success", "audio_url": "https://x/a.m4a"},
        {"id": "b", "status": "failed", "audio_url": ""},
    ]
    kept.session.get.side_effect = [Coded(201, None), Coded(200, tracks)]
    assert kept.recover_links(SONG, poll_interval=0) == {"a": "https://x/a.m4a"}
    assert kept.tasks["r1"]["status"] == "SUCCESS"


def test_a_recovery_that_failed_ends_the_wait(kept):
    kept.answer = {"task_id": "r1"}
    kept.session.get.side_effect = lambda *a, **k: Coded(500, None)
    with pytest.raises(RuntimeError, match="recovered no track"):
        kept.recover_links("t0", poll_interval=0)


@pytest.mark.parametrize(
    "call",
    [
        lambda s: s.persona(SONG, name=" ", description="d"),
        lambda s: s.persona(SONG, name="n", description="d", vocal_start=0, vocal_end=5),
        lambda s: s.sounds(""),
        lambda s: s.sounds("x", tempo=301),
        lambda s: s.sounds("x", key="H"),
        lambda s: s.recover_links(""),
    ],
)
def test_bad_requests_are_refused_before_anything_is_sent(kept, call):
    with pytest.raises(ValueError):
        call(kept)
    assert not kept.posted
