"""Cues on synthetic audio: the plan sent, exact cuts, and laying them into a voice."""

import shutil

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
    with pytest.raises(ValueError, match="the cues need"):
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
    if not shutil.which("ffmpeg"):
        pytest.skip("needs ffmpeg")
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


def gap(seconds):
    return np.zeros(int(seconds * SR), np.float32)


def test_a_pause_just_before_the_end_still_gets_its_whole_cue():
    voice = np.concatenate([tone(4.4, 200), gap(0.6)])
    laid = lay(
        voice, SR, [Placement(tone(20, 900), at_s=4.425, alone_s=8.0, tail_s=3.0)]
    )
    assert len(laid.mix) / SR == pytest.approx(4.425 + 8 + 3, abs=0.01)
    assert np.abs(laid.mix[-20:]).max() < 1e-3  # faded, not chopped


def test_two_cues_at_the_end_both_fit():
    p = Placement(tone(9, 900), at_s=5.0, alone_s=6.0, tail_s=3.0)
    assert len(lay(tone(5, 200), SR, [p, p]).mix) / SR == pytest.approx(20.0, abs=0.01)


def test_a_transcript_moves_whole_words_whatever_their_loose_edges():
    voice = np.concatenate([tone(2, 200), gap(0.25), tone(1.75, 200)])
    laid = lay(voice, SR, [Placement(tone(9, 900), at_s=2.2, alone_s=6.0)])
    # ends a little late: still before the music; starts a little early: still after it
    assert laid.span(1.0, 2.35) == pytest.approx((1.0, 2.35))
    assert laid.span(2.1, 4.0) == pytest.approx((8.1, 10.0))
    # a line around the pause is stretched
    assert laid.span(0.0, 4.0, edge_s=0.05) == pytest.approx((0.0, 10.0))


def test_a_wide_snap_never_swallows_a_cue():
    y = np.concatenate([tone(4.4, 220), gap(0.2), tone(4.4, 330)])
    got = cut(y, [Cue(n, 3, ["x"]) for n in "abc"], SR, snap_s=1.6, trim_db=None)
    assert min(len(v) for v in got.values()) / SR > 1.4
    with pytest.raises(ValueError, match="need"):
        cut(tone(6.02, 220), [Cue(n, 3, ["x"]) for n in "abc"], SR)


def test_pause_after_ignores_a_dash_and_how_words_were_split():
    voice = np.concatenate([tone(2, 200), gap(2), tone(1, 200)])
    words = [
        {"word": "har", "start": 0.0, "end": 0.7},
        {"word": "bour", "start": 0.7, "end": 1.5},
        {"word": "\u2014", "start": 1.5, "end": 1.6},
        {"word": "Then", "start": 4.0, "end": 5.0},
    ]
    assert 2.0 < pause_after(words, "harbour", voice, SR) < 4.0
    with pytest.raises(ValueError, match="0 times"):
        pause_after(words, "arbour", voice, SR)  # part of a word is not a word


def test_pause_after_picks_one_of_several():
    voice = np.concatenate([tone(1, 200), gap(1), tone(1, 200), gap(1)])
    words = [
        {"word": "hello", "start": 0, "end": 1},
        {"word": "hello", "start": 2, "end": 3},
    ]
    assert 1 < pause_after(words, "hello", voice, SR, occurrence=1) < 2
    assert pause_after(words, "hello", voice, SR, occurrence=2) > 3
    with pytest.raises(ValueError, match="no time"):
        pause_after([{"word": "hello"}], "hello", voice, SR)


def _music_db(laid, voice_parts, a, b):
    y = laid.mix.copy()
    for at, part in voice_parts:
        y[int(at * SR) : int(at * SR) + len(part)] -= part
    return 20 * np.log10(rms(y[int(a * SR) : int(b * SR)]) / rms(tone(1, 200)))


def test_the_music_comes_up_even_in_a_short_pause():
    v = tone(4, 200)
    laid = lay(
        np.concatenate([v, v]),
        SR,
        [Placement(tone(9, 900), 4.0, alone_s=1.0, lead_s=1.0)],
    )
    assert _music_db(laid, [(0, v), (5, v)], 4.4, 4.6) == pytest.approx(-5, abs=1.5)


def test_a_short_cue_does_not_fade_inside_its_own_pause():
    v = tone(4, 200)
    laid = lay(np.concatenate([v, v]), SR, [Placement(tone(6, 900), 4.0, alone_s=6.0)])
    assert _music_db(laid, [(0, v), (10, v)], 8.0, 9.2) == pytest.approx(-5, abs=1)


@pytest.mark.parametrize("bad", [{"lead_s": -8.0}, {"alone_s": -1.0}, {"tail_s": -1.0}])
def test_an_impossible_placement_is_refused(bad):
    with pytest.raises(ValueError):
        lay(tone(5, 200), SR, [Placement(tone(9, 900), 2.0, **{"alone_s": 4.0, **bad})])


def test_a_failed_cue_is_not_raised_to_music():
    with pytest.raises(ValueError, match="close to silence"):
        lay(tone(5, 200), SR, [Placement(tone(9, 900, amp=0.001), 2.0, 4.0)])


def test_stereo_music_is_as_loud_as_mono():
    v, rng = tone(4, 200), np.random.default_rng(0)
    noise = 0.2 * rng.standard_normal((9 * SR, 2)).astype(
        np.float32
    )  # nothing shared by the channels
    laid = lay(np.concatenate([v, v]), SR, [Placement(noise, 4.0, alone_s=5.0)])
    alone = laid.mix[int(6 * SR) : int(8 * SR)]
    assert 20 * np.log10(rms(alone) / rms(v)) == pytest.approx(-5, abs=1)


def test_a_cue_gives_way_to_the_next_one():
    a = Placement(tone(20, 900), 4.0, alone_s=2.0, tail_s=10.0)
    b = Placement(tone(20, 1500), 6.0, alone_s=3.0)
    late = lay(tone(9, 200), SR, [a, b]).mix[int(8.6 * SR) : int(10 * SR)]
    spectrum = np.abs(np.fft.rfft(late))
    hz = np.fft.rfftfreq(len(late), 1 / SR)
    assert (
        spectrum[np.abs(hz - 900) < 5].max()
        < 0.02 * spectrum[np.abs(hz - 1500) < 5].max()
    )


def test_limits_belong_to_the_provider_not_to_cutting():
    long = [Cue("a", 180, ["x"])]
    assert quote(long, platform="elsewhere") == {"seconds": 180.0, "usd": None}
    assert list(cut(tone(2, 220), [Cue("a", 1, ["x"]), Cue("b", 1, ["x"])], SR)) == [
        "a",
        "b",
    ]
    with pytest.raises(ValueError, match="in all"):
        quote([Cue(str(i), 120, ["x"]) for i in range(6)])


def test_a_line_that_ends_in_a_short_word_is_stretched():
    laid = lay(tone(5, 200), SR, [Placement(tone(9, 900), at_s=3.65, alone_s=6.0)])
    assert laid.span(0.0, 4.0, edge_s=0.05) == pytest.approx((0.0, 10.0))
    assert laid.span(3.7, 4.0) == pytest.approx((9.7, 10.0))


@pytest.mark.parametrize(
    "phrase, words, silence",
    [
        ("out", [("out", 1.5, 2.2), ("A", 2.2, 2.42), ("b", 2.42, 4.0)], (2.32, 2.40)),
        (
            "put it",
            [("put", 1.5, 2.0), ("it", 2.0, 2.2), ("b", 2.2, 4.0)],
            (2.05, 2.12),
        ),
    ],
)
def test_a_pause_never_lands_past_the_middle_of_a_short_word(phrase, words, silence):
    voice = tone(4, 200)
    voice[int(silence[0] * SR) : int(silence[1] * SR)] = 0
    words = [{"word": w, "start": a, "end": b} for w, a, b in words]
    at = pause_after(words, phrase, voice, SR)
    laid = lay(voice, SR, [Placement(tone(9, 900), at, alone_s=6.0)])
    n = len(phrase.split())
    assert laid.span(words[n - 1]["start"], words[n - 1]["end"])[0] < at
    assert laid.span(words[n]["start"], words[n]["end"])[0] > at + 5


def test_whole_words_win_over_joined_letters():
    voice = np.concatenate([tone(2, 200), gap(1), tone(1, 200)])
    said = "he nowhere now here".split()
    words = [{"word": w, "start": i, "end": i + 1} for i, w in enumerate(said)]
    assert pause_after(words, "now here", voice, SR) > 3


def test_a_long_lead_does_not_erase_the_cue_before_it():
    a = Placement(tone(9, 900), 5.0, alone_s=3.0)
    b = Placement(tone(9, 1500), 5.5, alone_s=4.0, lead_s=4.0)
    first_pause = lay(tone(9, 200), SR, [a, b]).mix[int(5.5 * SR) : int(7.5 * SR)]
    spectrum = np.abs(np.fft.rfft(first_pause))
    hz = np.fft.rfftfreq(len(first_pause), 1 / SR)
    assert hz[np.argmax(spectrum)] == pytest.approx(900, abs=5)


def test_a_plain_pause_leaves_the_music_before_it_alone():
    a = Placement(tone(20, 900), 2.0, alone_s=2.0, tail_s=6.0)
    empty = Placement(np.zeros(0, np.float32), 3.0, alone_s=2.0)
    assert (
        rms(lay(tone(9, 200), SR, [a, empty]).mix[int(5.5 * SR) : int(6.5 * SR)]) > 0.01
    )


def test_a_quiet_cue_is_raised_not_refused():
    v, quiet = tone(4, 200), tone(9, 900, amp=0.0064)  # -47 dBFS
    laid = lay(np.concatenate([v, v]), SR, [Placement(quiet, 4.0, 5.0)])
    assert _music_db(laid, [(0, v), (9, v)], 6, 8) == pytest.approx(-5, abs=1)
