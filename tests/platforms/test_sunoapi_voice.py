"""The custom voice workflow, with HTTP faked. Nothing is billed or uploaded."""

import pytest

from tests.platforms.test_sunoapi_cover_video import kept  # noqa: F401
from tests.platforms.test_sunoapi_mashup import Reply, suno  # noqa: F401 -- the faked wire

URL = "https://example.com/me.wav"


def test_the_phrase_is_read_once_it_is_ready(kept):
    kept.session.get.side_effect = [
        Reply({"status": "processing_validate"}),
        Reply({"status": "wait_validating", "validateInfo": "sing this"}),
    ]
    got = kept.voice_phrase(URL, start=0, end=10, poll_interval=0)
    assert got == {"task_id": "t1", "phrase": "sing this"}
    ((path, payload),) = kept.posted
    assert path == "/api/v1/voice/validate" and payload["voiceUrl"] == URL
    assert kept.tasks["t1"]["status"] == "SUCCESS"


def test_the_voice_is_not_ready_while_it_waits_to_validate(kept):
    kept.session.get.side_effect = [
        Reply({"status": "wait_validating"}),
        Reply({"status": "success", "voiceId": "v1"}),
    ]
    assert kept.voice("t0", URL, skill="beginner", poll_interval=0) == "v1"
    ((path, payload),) = kept.posted
    assert path == "/api/v1/voice/generate"
    assert (payload["taskId"], payload["verifyUrl"]) == ("t0", URL)


def test_a_local_recording_is_uploaded_first(kept, tmp_path):
    take = tmp_path / "me.wav"
    take.write_bytes(b"RIFF")
    kept.upload_file = lambda path: "https://files/me.wav"
    kept.voice("t0", str(take), wait_for_completion=False)
    ((_, payload),) = kept.posted
    assert payload["verifyUrl"] == "https://files/me.wav"


def test_a_failed_voice_ends_the_wait_and_shows_as_failed(kept):
    kept.session.get.return_value = Reply({"status": "fail", "errorMessage": "no"})
    with pytest.raises(RuntimeError, match="custom voice failed"):
        kept.voice("t0", URL, poll_interval=0)
    assert list(kept.tasks.failed())


def test_regenerate_spells_the_callback_as_the_endpoint_does(kept):
    kept.new_voice_phrase("t0", wait_for_completion=False)
    ((path, payload),) = kept.posted
    assert path == "/api/v1/voice/regenerate" and "calBackUrl" in payload


def test_availability(kept):
    kept.answer = {"isAvailable": True}
    assert kept.voice_available("t0") is True


@pytest.mark.parametrize(
    "call",
    [
        lambda s: s.voice_phrase(URL, start=5, end=5),
        lambda s: s.voice_phrase(URL, start=0.5, end=9),
        lambda s: s.voice("", URL),
        lambda s: s.voice("t0", URL, skill="pro"),
        lambda s: s.new_voice_phrase(""),
    ],
)
def test_bad_requests_are_refused_before_anything_is_sent(kept, call):
    with pytest.raises(ValueError):
        call(kept)
    assert not kept.posted


def test_a_new_phrase_under_the_same_id_is_waited_for(kept):
    old = {"status": "wait_validating", "validateInfo": "old"}
    new = {"status": "wait_validating", "validateInfo": "new"}
    kept.answer = {"taskId": "t0"}
    # the state before the request, then one stale read, then the new one
    kept.session.get.side_effect = [Reply(old), Reply(old), Reply(new), Reply(new)]
    assert kept.new_voice_phrase("t0", poll_interval=0)["phrase"] == "new"


def test_a_retried_take_does_not_read_the_old_failure(kept):
    failed = {"status": "fail", "errorMessage": "bad take"}
    done = {"status": "success", "voiceId": "v2"}
    kept.answer = {"taskId": "t0"}
    kept.session.get.side_effect = [
        Reply(failed),
        Reply(failed),
        Reply(done),
        Reply(done),
    ]
    assert kept.voice("t0", URL, poll_interval=0) == "v2"


def test_a_phrase_survives_a_failed_voice(kept):
    kept.session.get.return_value = Reply({"status": "fail", "validateInfo": "sing"})
    assert kept.get_voice_phrase("t0") == "sing"


@pytest.mark.parametrize(
    "call",
    [
        lambda s: s.voice_phrase("me.wav", start=0, end=9, language="english"),
        lambda s: s.voice({"task_id": "t0"}, "me.wav"),
    ],
)
def test_nothing_is_uploaded_for_a_request_that_is_refused(kept, call):
    kept.upload_file = lambda path: pytest.fail("uploaded")
    with pytest.raises(ValueError):
        call(kept)
    assert not kept.posted


def _reads(*records):
    return [r if isinstance(r, Exception) else Reply(r) for r in records]


def test_the_same_failure_after_a_change_is_the_new_takes_own(kept):
    failed = {"status": "fail", "errorMessage": "bad take"}
    busy = {"status": "processing_validate"}
    kept.answer = {"taskId": "t0"}
    # before, then: stale, a failed read, busy (peek and read), the same failure again
    kept.session.get.side_effect = _reads(
        failed, failed, OSError("net"), busy, busy, failed
    )
    with pytest.raises(RuntimeError, match="custom voice failed"):
        kept.voice("t0", URL, poll_interval=0)


def test_a_wait_that_saw_no_change_names_the_real_reader(kept):
    kept.answer = {"taskId": "t0"}
    kept.session.get.return_value = Reply({"status": "fail"})
    with pytest.raises(TimeoutError, match=r"get_voice\('t0'\)"):
        kept.voice("t0", URL, poll_interval=0, timeout=0.05)


def test_a_failed_regenerate_does_not_pass_off_the_old_phrase(kept):
    old = {"status": "wait_validating", "validateInfo": "old"}
    failed = {"status": "fail", "validateInfo": "old"}
    kept.answer = {"taskId": "t0"}
    kept.session.get.side_effect = _reads(old, failed, failed)
    with pytest.raises(RuntimeError, match="voice phrase failed"):
        kept.new_voice_phrase("t0", poll_interval=0)
