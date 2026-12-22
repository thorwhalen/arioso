"""fal_demucs: what is sent, what is billed for nothing, and how stems come back (no network)."""

import io

import numpy as np
import pytest

import arioso
from arioso.platforms.fal_demucs.adapter import Adapter
from arioso.platforms.fal_demucs.config import PLATFORM_CONFIG

sf = pytest.importorskip("soundfile")


def _wav(value, rate=8000):
    buffer = io.BytesIO()
    sf.write(buffer, np.full((80, 2), value, dtype=np.float32), rate, format="WAV", subtype="FLOAT")
    return buffer.getvalue()


def _adapter(calls, *, drop=()):
    def run(endpoint, arguments):
        calls.append((endpoint, arguments))
        return {n: {"url": f"https://x/{n}"} for n in arguments["stems"] if n not in drop}

    values = {"vocals": 0.1, "drums": 0.2, "bass": 0.05, "other": 0.05}
    return Adapter(
        PLATFORM_CONFIG,
        run=run,
        upload=lambda audio: "https://x/mix",
        download=lambda url: _wav(values[url.rsplit("/", 1)[1]]),
    )


def test_vocals_sends_the_documented_fields_and_sums_the_instrumental():
    calls = []
    stems = _adapter(calls).separate("mix.wav")
    assert calls == [
        (
            "fal-ai/demucs",
            {
                "model": "htdemucs",
                "stems": ["vocals", "drums", "bass", "other"],
                "output_format": "wav",
                "audio_url": "https://x/mix",
            },
        )
    ]
    assert list(stems) == ["vocals", "instrumental"]
    assert np.allclose(stems["instrumental"].audio_array, 0.3, atol=1e-6)
    assert stems["vocals"].sample_rate == 8000


def test_named_stems_ask_only_for_them_and_piano_picks_the_six_stem_model():
    calls = []
    stems = _adapter(calls).separate("mix.wav", stems=["piano", "drums"], output_format="mp3")
    assert (calls[0][1]["model"], calls[0][1]["stems"]) == ("htdemucs_6s", ["piano", "drums"])
    assert list(stems) == ["piano", "drums"]
    assert stems["piano"].audio_url == "https://x/piano"


@pytest.mark.parametrize(
    "options",
    [
        {"model": "demucs9"},
        {"stems": ["piano"], "model": "htdemucs"},
        {"stems": ["strings"]},
        {"shifts": 11},
        {"overlap": 2},
        {"output_format": "mp3"},
        {"output_format": "flac", "stems": ["drums"]},
    ],
)
def test_a_bad_request_is_refused_before_anything_is_billed(options):
    calls = []
    with pytest.raises(ValueError):
        _adapter(calls).separate("mix.wav", **options)
    assert calls == []


def test_a_missing_stem_keeps_the_paid_ones_and_says_so():
    stems = _adapter([], drop=("drums",)).separate("mix.wav")
    assert stems["vocals"].audio_url == "https://x/vocals"
    assert any("drums" in note for note in stems.notes)


def test_no_stem_at_all_is_an_error_carrying_the_answer():
    with pytest.raises(RuntimeError, match="returned no stems"):
        _adapter([], drop=("vocals", "drums", "bass", "other")).separate("mix.wav")


def test_a_failed_download_keeps_the_urls():
    adapter = _adapter([])

    def broken(url):
        raise OSError("gone")

    adapter._download = broken
    stems = adapter.separate("mix.wav")
    assert stems["drums"].audio_url == "https://x/drums"
    assert any("not summed" in note for note in stems.notes)


def test_it_does_not_offer_itself_as_a_generator():
    assert arioso.param_schema("fal_demucs")["x-arioso"]["operations"] == ["separate"]


def test_it_is_a_separation_platform_that_generates_nothing():
    assert "fal_demucs" in arioso.separation.separation_platforms()
    with pytest.raises(ValueError, match="arioso.separate"):
        arioso.generate("x", platform="fal_demucs")
