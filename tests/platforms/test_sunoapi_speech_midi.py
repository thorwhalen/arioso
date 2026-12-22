"""``speech`` and ``midi``: the requests, with HTTP faked. Nothing is billed."""

import pytest

from arioso.base import AudioResult, Song
from tests.platforms.test_sunoapi_cover_video import SONG, kept  # noqa: F401
from tests.platforms.test_sunoapi_mashup import Reply, suno  # noqa: F401 -- the faked wire

STEMS = Song(
    id="sep-1",
    audio=AudioResult(format="mp3"),
    platform="sunoapi",
    metadata={"stem_ids": {"bass": "b1"}},
)


def test_speech_from_a_script_sends_its_options(kept):
    kept.speech(script="Hi.", variety=0, background_music=False, wait_for_completion=False)
    ((path, payload),) = kept.posted
    assert path == "/api/v1/generate/speech" and payload["customMode"] is True
    assert (payload["variety"], payload["backgroundMusic"]) == (0, False)
    assert "prompt" not in payload and kept.tasks["t1"]["operation"] == "speech"


def test_speech_from_a_prompt_is_the_simple_mode(kept):
    kept.speech("a weather report", wait_for_completion=False)
    ((_, payload),) = kept.posted
    assert payload["customMode"] is False and "script" not in payload


def test_midi_waits_for_the_notes(kept):
    notes = {"instruments": [{"name": "Bass", "notes": []}]}
    kept.session.get.side_effect = [
        Reply({"successFlag": 0}),
        Reply({"successFlag": 1, "midiData": notes}),
    ]
    assert kept.midi(STEMS, audio_id="b1", poll_interval=0) == notes
    ((path, payload),) = kept.posted
    assert path == "/api/v1/midi/generate"
    assert (payload["taskId"], payload["audioId"]) == ("sep-1", "b1")


def test_failed_midi_ends_the_wait_and_shows_as_failed(kept):
    kept.session.get.return_value = Reply({"successFlag": 3, "errorMessage": "no"})
    with pytest.raises(RuntimeError, match="MIDI generation failed"):
        kept.midi("sep-1", poll_interval=0)
    assert list(kept.tasks.failed())


@pytest.mark.parametrize(
    "call",
    [
        lambda s: s.speech(),
        lambda s: s.speech("a", script="b"),
        lambda s: s.speech("a", tone="warm"),
        lambda s: s.speech(script="a", variety=5),
        lambda s: s.speech(script="a", vocal_gender="female"),
        lambda s: s.midi(SONG),
        lambda s: s.midi(""),
    ],
)
def test_bad_requests_are_refused_before_anything_is_sent(kept, call):
    with pytest.raises(ValueError):
        call(kept)
    assert not kept.posted
