"""Cues on synthetic audio: the plan sent, exact cuts, and laying them into a voice."""

import numpy as np
import pytest

from arioso.cues import (
    Cue,
    Placement,
    chunks,
    compose,
    cut,
    lay,
    pause_after,
    quote,
    spans,
)
from arioso.scoring import read_audio, write_audio

SR = 8000


def tone(seconds, hz, amp=0.3):
    return (amp * np.sin(2 * np.pi * hz * np.arange(int(seconds * SR)) / SR)).astype(
        np.float32
    )


def rms(y):
    return float(np.sqrt(np.mean(np.asarray(y, dtype=float) ** 2)))


CUES = [
    Cue("a", 4, ["lute"]),
    Cue("b", 3, ["fiddle"], avoid=["lute"], adherence="low"),
    Cue("c", 5, ["drum"]),
]


def test_compose_sends_one_timed_plan():
    calls = []
    compose(
        CUES,
        shared=["dry room", "lute"],
        generate=lambda prompt, **kw: calls.append(kw),
    )
    (kw,) = calls
    assert [c["duration_ms"] for c in kw["structure"]] == [4000, 3000, 5000]
    assert kw["duration"] == 12 and kw["model"] == "music_v2_5" and "seed" not in kw
    assert kw["structure"][0]["positive_styles"] == ["lute", "dry room", "instrumental"]
    assert (
        "lute" in kw["structure"][1]["negative_styles"]
        and "vocals" in kw["structure"][1]["negative_styles"]
    )


def test_quote_is_by_the_second_and_unknown_is_not_free():
    assert quote(CUES) == {"seconds": 12.0, "usd": 0.03}
    assert quote(CUES, platform="elsewhere")["usd"] is None


@pytest.mark.parametrize(
    "bad",
    [
        [],
        [Cue("a", 2, ["x"])],
        [Cue("a", 4, ["x"]), Cue("a", 4, ["y"])],
        [Cue("a", 4, ["x"])] * 31,
    ],
)
def test_a_plan_the_provider_would_refuse_is_refused_first(bad):
    with pytest.raises(ValueError):
        chunks(bad)


def test_a_string_of_styles_is_not_a_list_of_letters():
    with pytest.raises(TypeError):
        chunks([Cue("a", 4, "lute")])


def test_cut_moves_to_the_nearest_breath():
    y = np.concatenate(
        [tone(3.7, 220), np.zeros(int(0.2 * SR), np.float32), tone(8.1, 440)]
    )
    got = cut(y, CUES, SR, snap_s=0.5, trim_db=None)
    assert list(got) == ["a", "b", "c"]
    assert len(got["a"]) / SR == pytest.approx(
        3.8, abs=0.1
    )  # the breath, not the planned 4.0
    assert abs(got["a"][-1]) < 1e-3 and abs(got["b"][0]) < 1e-3  # no click
    assert sum(map(len, got.values())) == pytest.approx(len(y), abs=3)


def test_cut_refuses_audio_that_is_too_short():
    with pytest.raises(ValueError, match="last cue"):
        cut(tone(5, 220), CUES, SR)


def test_lay_opens_a_pause_and_moves_the_transcript():
    voice = np.concatenate([tone(4, 200), tone(4, 200)])
    laid = lay(voice, SR, [Placement(tone(9, 900), at_s=4.0, alone_s=3.0, tail_s=2.0)])
    assert len(laid.mix) / SR == pytest.approx(11.0, abs=0.01)
    assert (laid.when(1.0), laid.when(4.0), laid.when(5.0)) == (1.0, 7.0, 8.0)
    # the voice itself is untouched where no music plays
    assert np.allclose(laid.mix[: 3 * SR], voice[: 3 * SR], atol=1e-4)
    assert np.allclose(
        laid.mix[int(9.5 * SR) : 11 * SR], voice[int(6.5 * SR) : 8 * SR], atol=1e-4
    )


def test_the_music_is_up_alone_and_down_under_the_voice():
    voice = np.concatenate([tone(6, 200), tone(6, 200)])
    p = Placement(
        tone(20, 900),
        at_s=6.0,
        alone_s=4.0,
        lead_s=3.0,
        tail_s=4.0,
        alone_rel_db=-6,
        under_rel_db=-20,
    )
    laid = lay(voice, SR, [p])
    only_music = laid.mix.copy()
    only_music[: 6 * SR] -= voice[: 6 * SR]
    only_music[10 * SR : 16 * SR] -= voice[6 * SR :]
    db = lambda a, b: (
        20 * np.log10(rms(only_music[int(a * SR) : int(b * SR)]) / rms(voice))
    )
    assert db(4.0, 5.0) == pytest.approx(-20, abs=1.5)
    assert db(7.5, 8.8) == pytest.approx(-6, abs=1.5)
    assert db(10.2, 11.0) < -18
    assert rms(only_music[: 3 * SR]) < 1e-4 and rms(only_music[int(14.1 * SR) :]) < 1e-4


def test_opening_and_closing_cues():
    voice = tone(5, 200)
    laid = lay(
        voice,
        SR,
        [
            Placement(tone(6, 900), 0.0, 3.0),
            Placement(tone(6, 900), 5.0, 2.0, tail_s=2.0),
        ],
    )
    assert laid.when(0.0) == 3.0
    assert len(laid.mix) / SR == pytest.approx(3 + 5 + 4, abs=0.01)
    assert rms(laid.mix[int(8.5 * SR) : int(9.5 * SR)]) > 0.01


def test_a_place_outside_the_voice_is_refused():
    with pytest.raises(ValueError, match="outside"):
        lay(tone(5, 200), SR, [Placement(tone(3, 900), 6.0, 1.0)])


def test_stereo_survives_the_file_and_the_mix(tmp_path):
    music = np.stack([tone(4, 300), tone(4, 500)], axis=1)
    write_audio(tmp_path / "m.wav", music, SR)
    back = read_audio(tmp_path / "m.wav", SR, channels=2)
    assert back.shape == music.shape and np.allclose(back, music, atol=1e-3)
    assert lay(tone(5, 200), SR, [Placement(back, 0.0, 2.0)]).mix.shape[1] == 2


def test_spans():
    assert spans(CUES)["c"] == (7.0, 12.0)


def test_a_negative_lead_is_a_breath_before_the_music():
    voice = tone(5, 200)
    laid = lay(voice, SR, [Placement(tone(9, 900), 5.0, 4.0, lead_s=-1.0, tail_s=1.0)])
    assert rms(laid.mix[int(5.1 * SR) : int(5.9 * SR)]) == 0
    assert rms(laid.mix[int(6.6 * SR) : int(8.5 * SR)]) > 0.01


def test_cut_drops_dead_air_but_not_a_quiet_passage():
    quiet, silence = tone(1, 220, amp=0.02), np.zeros(2 * SR, np.float32)
    got = cut(
        np.concatenate([silence, tone(2, 220), quiet]), [Cue("a", 5, ["lute"])], SR
    )["a"]
    assert len(got) / SR == pytest.approx(3.0, abs=0.1)


def test_pause_after_finds_the_silence_behind_the_words():
    voice = np.concatenate([tone(2, 200), np.zeros(SR, np.float32), tone(2, 200)])
    words = [
        {"word": " The", "start": 0.0, "end": 0.5},
        {"word": " lamp's", "start": 0.5, "end": 1.0},
        {
            "word": " out.",
            "start": 1.0,
            "end": 2.6,
        },  # the recogniser runs the word into the silence
        {"word": " Out?", "start": 2.8, "end": 5.0},
    ]
    assert 2.0 < pause_after(words, "the lamp\u2019s out", voice, SR) < 3.0
    for phrase in ("out", "lantern"):  # twice, never
        with pytest.raises(ValueError, match="times, not once"):
            pause_after(words, phrase, voice, SR)
