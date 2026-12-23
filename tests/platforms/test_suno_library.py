"""Listing and downloading one's own Suno songs, with a fake provider."""

from arioso.platforms.sunoapi.library import download_songs, list_songs


def _tasks():
    old = {"id": "s1", "title": "One", "audioUrl": "https://expired/s1.mp3"}
    return {
        "t1": {"response": {"response": {"sunoData": [old]}}},
        "t2": {"response": {"response": {"sunoData": [{"id": "s2"}]}}},
    }


class _Session:
    def __init__(self, codes):
        self.codes = codes

    def get(self, url, params, timeout=None):
        code = self.codes.pop(0) if self.codes else 200
        song = {"id": "s1", "streamAudioUrl": "https://stream/s1"}
        data = {"response": {"sunoData": [song]}} if params["taskId"] == "t1" else {}
        body = {"code": code, "msg": "m", "data": data}

        class R:
            raise_for_status = staticmethod(lambda: None)
            json = staticmethod(lambda: body)

        return R


class _Adapter:
    base_url = "https://api"

    def __init__(self, *codes):
        self.session = _Session(list(codes))


def test_a_song_keeps_every_address_and_the_stream_comes_after_the_files():
    s1, s2 = list_songs(_tasks(), adapter=_Adapter(430), pause=0)  # 430 is retried
    assert s1["title"] == "One"
    assert s1["urls"] == [
        "https://expired/s1.mp3",
        "https://cdn1.suno.ai/s1.mp3",
        "https://stream/s1",
    ]
    assert s2["urls"] == ["https://cdn1.suno.ai/s2.mp3"]


def test_a_failed_query_still_yields_the_recorded_songs():
    failed = []
    songs = list(
        list_songs(
            _tasks(),
            adapter=_Adapter(500),
            pause=0,
            on_error=lambda task, error: failed.append(task),
        )
    )
    assert [s["id"] for s in songs] == ["s1", "s2"] and failed == ["t1"]


def test_download_saves_what_still_plays_and_reports_the_rest(tmp_path):
    songs = list(list_songs(_tasks(), adapter=_Adapter(), pause=0))
    fetch = lambda url: b"audio" if url == "https://stream/s1" else None
    report = download_songs(tmp_path, songs, fetch=fetch)
    assert report["downloaded"] == ["s1"] and report["lost"] == ["s2"]
    assert (tmp_path / "s1.mp3").read_bytes() == b"audio"
    assert (tmp_path / "s1.json").is_file()
    assert download_songs(tmp_path, songs, fetch=fetch)["present"] == ["s1"]
