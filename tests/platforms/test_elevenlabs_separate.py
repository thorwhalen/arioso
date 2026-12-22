"""ElevenLabs stem separation: the request sent and the ZIP read (no network)."""

import io
import zipfile

import pytest

import arioso
from arioso.platforms.elevenlabs.adapter import Adapter
from arioso.platforms.elevenlabs.config import PLATFORM_CONFIG


def _zip(*names):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name in names:
            archive.writestr(name, name.encode())
    return buffer.getvalue()


def _adapter(calls, *names):
    class Response:
        content = _zip(*names)

        def raise_for_status(self):
            pass

    class Session:
        def post(self, url, **kwargs):
            calls.append((url, kwargs))
            return Response()

    adapter = Adapter(PLATFORM_CONFIG)
    adapter.session = Session()
    return adapter


def test_vocals_posts_the_file_as_two_stems():
    calls = []
    stems = _adapter(calls, "vocals.mp3", "instrumental.mp3").separate(b"mix")
    [(url, sent)] = calls
    assert url == "https://api.elevenlabs.io/v1/music/stem-separation"
    assert sent["data"] == {"stem_variation_id": "two_stems_v1", "sign_with_c2pa": "false"}
    assert sent["files"]["file"][1] == b"mix" and sent["params"] == {}
    assert sorted(stems) == ["instrumental", "vocals"]
    assert stems["vocals"].audio_bytes == b"vocals.mp3" and stems["vocals"].format == "mp3"


def test_named_instruments_use_six_stems_and_keep_only_them():
    calls = []
    adapter = _adapter(calls, "drums.mp3", "bass.mp3", "vocals.mp3")
    stems = adapter.separate(b"mix", stems=["bass"], output_format="mp3_44100_128")
    assert calls[0][1]["data"]["stem_variation_id"] == "six_stems_v1"
    assert calls[0][1]["params"] == {"output_format": "mp3_44100_128"}
    assert list(stems) == ["bass"]


def test_files_with_unexpected_names_are_kept_not_lost():
    stems = _adapter([], "a.mp3", "b.mp3").separate(b"mix", stems=["drums"])
    assert sorted(stems) == ["a", "b"] and any("all kept" in n for n in stems.notes)


@pytest.mark.parametrize("audio, stems", [("https://x/a.mp3", None), (b"m", ["instrumental", "drums"]), (b"m", ["strings"])])
def test_what_cannot_be_done_is_refused_before_billing(audio, stems):
    calls = []
    with pytest.raises(ValueError):
        _adapter(calls, "vocals.mp3").separate(audio, stems=stems)
    assert calls == []


def test_it_is_a_separation_platform():
    assert "elevenlabs" in arioso.separation.separation_platforms()


def test_the_upload_goes_out_as_multipart_on_the_real_session():
    requests = pytest.importorskip("requests")
    sent = []

    class Capture(requests.adapters.BaseAdapter):
        def send(self, request, **kwargs):
            sent.append(request)
            response = requests.Response()
            response.status_code, response._content = 200, _zip("vocals.mp3")
            return response

        def close(self):
            pass

    adapter = Adapter(PLATFORM_CONFIG)
    adapter.session.mount("https://", Capture())
    adapter.separate(b"mix")
    assert sent[0].headers["Content-Type"].startswith("multipart/form-data; boundary=")
    assert b'name="stem_variation_id"' in sent[0].body


def test_the_second_of_two_stems_is_the_instrumental_whatever_it_is_called():
    stems = _adapter([], "vocals.mp3", "other.mp3").separate(b"mix")
    assert stems["instrumental"].audio_bytes == b"other.mp3"


def test_an_unreadable_answer_is_kept_on_disk(tmp_path, monkeypatch):
    import tempfile

    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    adapter = _adapter([], "vocals.mp3")

    class Response:
        content = b"not a zip"

        def raise_for_status(self):
            pass

    adapter.session.post = lambda url, **kwargs: Response()
    with pytest.raises(RuntimeError, match="kept at"):
        adapter.separate(b"mix")
    [kept] = tmp_path.glob("elevenlabs-stems-*.zip")
    assert kept.read_bytes() == b"not a zip"
