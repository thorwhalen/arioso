"""``replace_section`` and ``arioso.inpaint``: the requests, with HTTP faked. Nothing is billed."""

import pytest

import arioso
from arioso.base import AudioResult, Song
from tests.platforms.test_sunoapi_mashup import suno  # noqa: F401 -- the faked wire

PATH = "/api/v1/generate/replace-section"
WORDS = dict(lyrics="new line", full_lyrics="old line new line")


def song(**metadata):
    return Song(
        id="clip-1",
        title="Tune",
        audio=AudioResult(format="mp3"),
        platform="sunoapi",
        status="complete",
        metadata={"task_id": "t0", "tags": "folk", "duration": 120, **metadata},
    )


def test_a_suno_track_is_edited_in_place(suno):
    takes = suno.replace_section(
        song(), start=30, end=45, wait_for_completion=False, **WORDS
    )
    ((path, payload),) = suno.posted
    assert path == PATH
    assert (payload["taskId"], payload["audioId"]) == ("t0", "clip-1")
    assert (payload["tags"], payload["title"]) == ("folk", "Tune")
    assert (payload["infillStartS"], payload["infillEndS"]) == (30, 45)
    assert "model" not in payload and "uploadUrl" not in payload
    assert takes[0].status == "pending" and suno.recorded == [("t1", "replace_section")]


def test_a_recording_is_uploaded_with_a_model(suno):
    suno.replace_section(
        "https://x/a.mp3", start=0, end=20, style="jazz", title="T",
        wait_for_completion=False, **WORDS,
    )
    ((_, payload),) = suno.posted
    assert payload["uploadUrl"] == "https://x/a.mp3" and payload["model"] == "V6"
    assert "audioId" not in payload


@pytest.mark.parametrize(
    "audio, options",
    [
        (song(), dict(start=10, end=15)),  # under 10 s
        (song(), dict(start=0, end=61)),  # over half
        (song(), dict(start=0, end=20, lyrics=" ")),
        ("https://x/a.mp3", dict(start=0, end=20)),  # no style, no title
        ("https://x/a.mp3", dict(start=0, end=20, task_id="t0")),
    ],
)
def test_what_suno_would_refuse_is_refused_before_anything_is_sent(suno, audio, options):
    with pytest.raises(ValueError):
        suno.replace_section(audio, **{**WORDS, **options})
    assert not suno.posted and not suno.uploaded


def test_inpaint_names_its_platform():
    assert "sunoapi" in arioso.inpainting_platforms()
    with pytest.raises(TypeError):
        arioso.inpaint("a.mp3", start=0, end=20)
    with pytest.raises(ValueError, match="cannot inpaint"):
        arioso.inpaint("a.mp3", start=0, end=20, platform="musicgen")
