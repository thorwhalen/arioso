"""
Music cues for a story: several short pieces ordered as one generation, cut apart exactly, and laid
into a spoken track.

A narrated story needs a handful of short cues (a signature, a bridge, a comic tag), not one long
track. Ordered one by one they do not belong together; found by hand in one long track they cost an
afternoon. A provider that takes a timed plan (ElevenLabs Music, ``music_v2*``) gives both: one
generation whose sections share a sound, with lengths you set, billed by the minute.

- ``Cue``: a name, a length, what this cue sounds like.
- ``quote(cues)``: what it will cost, before anything is spent.
- ``compose(cues, shared=...)``: one paid generation; returns the raw audio. Save it before cutting.
- ``cut(audio, cues, sr)``: ``{name: audio}``, cut at the planned times, moved to the quietest moment
  close by, with short fades. For a provider that only approximates the times, raise ``snap_s``.
- ``pause_after(words, phrase, voice, sr)``: where to put a cue, named by the words before it, so a
  placement survives a new take of the voice.
- ``lay(voice, sr, placements)``: open a pause in the voice, let a cue play there, and carry it down
  under the voice and away. ``Laid.span`` then moves a transcript with the voice.

How to choose, place and describe cues: the ``arioso-story-music`` skill.

>>> cues = [Cue("signature", 12, ["solo lute"]), Cue("bridge", 8, ["tabor joins"])]
>>> spans(cues)
{'signature': (0.0, 12.0), 'bridge': (12.0, 20.0)}
>>> quote(cues)
{'seconds': 20.0, 'usd': 0.05}
"""

import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from arioso.scoring import DFLT_SR, SILENCE_DB, _ramp, active_db, duck_gain, loudness_db

#: List price of a minute of music. ElevenLabs' API pricing page, read 2026-12-27.
USD_PER_MINUTE = {"elevenlabs": 0.15}
#: The provider's bounds on a plan (composition-plan docs, read 2026-12-27).
CUE_SECONDS = (3.0, 120.0)
MAX_CUES = 30
MAX_SECONDS = 600.0
MAX_STYLES = 50
#: The model that takes these plans, and its best mp3.
DFLT_MODEL, DFLT_FORMAT = "music_v2_5", "mp3_48000_192"
#: A cue under this level (dBFS) is a failed one: raising it would only raise noise.
NEAR_SILENT_DB = -50.0


@dataclass(frozen=True)
class Cue:
    """One short piece of music in a set.

    ``styles`` say what this cue adds to the shared sound; ``avoid`` what must stay out of it.
    ``direction`` is one inline instruction ("a single drum hit, then silence"). ``adherence``
    is how closely it follows its neighbours in the generation: ``"low"`` for a change of scene.
    """

    name: str
    seconds: float
    styles: Sequence[str]
    avoid: Sequence[str] = ()
    direction: str = ""
    adherence: str = "medium"


def _check(cues: Sequence[Cue]) -> None:
    """What any set must satisfy, whoever makes it."""
    names = [c.name for c in cues]
    if not cues:
        raise ValueError("a set needs at least one cue")
    if len(set(names)) != len(names):
        raise ValueError(f"cue names must differ: {names}")
    for c in cues:
        if isinstance(c.styles, str) or isinstance(c.avoid, str):
            raise TypeError(f"{c.name}: styles and avoid are lists of strings")
        if not c.seconds > 0:
            raise ValueError(f"{c.name}: {c.seconds} s")


def _check_plan(cues: Sequence[Cue]) -> None:
    """What ElevenLabs accepts as one plan."""
    _check(cues)
    if len(cues) > MAX_CUES:
        raise ValueError(f"a set holds at most {MAX_CUES} cues; got {len(cues)}")
    lo, hi = CUE_SECONDS
    for c in cues:
        if not lo <= c.seconds <= hi:
            raise ValueError(f"{c.name}: {c.seconds} s; a cue lasts {lo:g} to {hi:g} s")
    if sum(c.seconds for c in cues) > MAX_SECONDS:
        raise ValueError(f"a set lasts at most {MAX_SECONDS:g} s in all")


def spans(cues: Sequence[Cue]) -> dict[str, tuple[float, float]]:
    """Where each cue sits in the one generation: ``{name: (start_s, end_s)}``."""
    out, t = {}, 0.0
    for c in cues:
        out[c.name] = (t, t + c.seconds)
        t += c.seconds
    return out


def quote(cues: Sequence[Cue], *, platform: str = "elevenlabs") -> dict:
    """Seconds and list price of one generation. ``usd`` is ``None`` where the price is unknown."""
    (_check_plan if platform == "elevenlabs" else _check)(cues)
    seconds = float(sum(c.seconds for c in cues))
    rate = USD_PER_MINUTE.get(platform)
    usd = None if rate is None else round(seconds / 60 * rate, 4)
    return {"seconds": seconds, "usd": usd}


def chunks(
    cues: Sequence[Cue],
    *,
    shared: Sequence[str] = (),
    avoid: Sequence[str] = ("vocals", "singing", "spoken word"),
) -> list[dict]:
    """The cues as ElevenLabs plan chunks: ``shared`` styles and ``avoid`` go into every one.

    >>> chunks([Cue("tag", 3, ["bassoon"], direction="two notes")], shared=["dry room"])[0]["text"]
    '[tag]\\n{two notes}'
    """
    _check_plan(cues)
    out = []
    for c in cues:
        positive = [
            *c.styles,
            *(s for s in shared if s not in c.styles),
            "instrumental",
        ]
        negative = [*c.avoid, *(s for s in avoid if s not in c.avoid)]
        if max(len(positive), len(negative)) > MAX_STYLES:
            raise ValueError(f"{c.name}: more than {MAX_STYLES} styles")
        out.append(
            {
                "text": f"[{c.name}]" + (f"\n{{{c.direction}}}" if c.direction else ""),
                "duration_ms": int(round(c.seconds * 1000)),
                "positive_styles": positive,
                "negative_styles": negative,
                "context_adherence": c.adherence,
            }
        )
    return out


def compose(
    cues: Sequence[Cue],
    *,
    shared: Sequence[str] = (),
    avoid: Sequence[str] = ("vocals", "singing", "spoken word"),
    seed: int | None = None,
    model: str | None = None,
    output_format: str | None = None,
    generate=None,
):
    """Generate the whole set in ONE paid call (ElevenLabs Music); returns the ``Song``.

    Spends money: ``quote`` first. Write ``song.audio_bytes`` to disk before anything else, so a
    later mistake never costs a second generation. ``model`` and ``output_format`` default to
    :data:`DFLT_MODEL` and :data:`DFLT_FORMAT`. ``generate`` replaces ``arioso.generate``.
    """
    plan = chunks(cues, shared=shared, avoid=avoid)
    if generate is None:
        from arioso import generate
    return generate(
        ", ".join(shared) or "instrumental story cues",
        platform="elevenlabs",
        structure=plan,
        model=model or DFLT_MODEL,
        duration=quote(cues)["seconds"],
        output_format=output_format or DFLT_FORMAT,
        **({} if seed is None else {"seed": seed}),
    )


def _power(y: np.ndarray) -> np.ndarray:
    """One channel with the power of all of them (a plain average loses what differs between them)."""
    return (
        y if y.ndim == 1 else np.sqrt(np.mean(np.square(y, dtype=np.float64), axis=1))
    )


def _level(y: np.ndarray, sr: int) -> float:
    """The level (dBFS) of the sound itself, however quiet the whole was delivered."""
    return active_db(_power(y), sr, floor_rel_db=-35.0) if len(y) else SILENCE_DB


def _shaped(gain: np.ndarray, y: np.ndarray) -> np.ndarray:
    return gain if y.ndim == 1 else gain[:, None]


def _quietest(y: np.ndarray, sr: int, at_s: float, reach_s: float) -> float:
    """The quietest moment within ``reach_s`` of ``at_s`` (``at_s`` itself when nothing is quieter)."""
    frame = 0.05
    lo = max(0.0, at_s - reach_s)
    part = _power(y[int(lo * sr) : int((at_s + reach_s) * sr)])
    if reach_s <= 0 or len(part) < int(frame * sr):
        return at_s
    db = loudness_db(part, sr, frame_s=frame)
    times = lo + (np.arange(len(db)) + 0.5) * frame
    # nearest of the quietest, so flat silence does not pull the cut away from the plan
    near = np.flatnonzero(db <= db.min() + 1.0)
    return float(times[near[np.argmin(np.abs(times[near] - at_s))]])


def _sounding(y: np.ndarray, sr: int, below_db: float) -> np.ndarray:
    """``y`` without the dead air at its ends (quieter than ``below_db`` under its own level)."""
    frame, power = 0.05, _power(y)
    loud = np.flatnonzero(
        loudness_db(power, sr, frame_s=frame) > _level(y, sr) - below_db
    )
    if not len(loud):
        return y
    return y[int(loud[0] * frame * sr) : int((loud[-1] + 1) * frame * sr) + 1]


def cut(
    audio: np.ndarray,
    cues: Sequence[Cue],
    sr: int = DFLT_SR,
    *,
    snap_s: float = 0.4,
    fade_in_s: float = 0.02,
    fade_out_s: float = 0.4,
    trim_db: float | None = 35.0,
) -> dict[str, np.ndarray]:
    """The generation, cut into its cues: ``{name: audio}`` (mono or ``(n, channels)``).

    Each inner cut moves to the quietest moment within ``snap_s`` of the planned time, and never
    further than a quarter of the shorter cue beside it. Dead air at the ends of a cue (more than
    ``trim_db`` under its level) is dropped, so a cue may come out shorter than ordered;
    ``trim_db=None`` keeps it.
    """
    _check(cues)
    total = len(audio) / sr
    planned = list(spans(cues).values())
    if total < planned[-1][1] - cues[-1].seconds / 2:
        raise ValueError(
            f"the audio lasts {total:.1f} s; the cues need {planned[-1][1]:.1f} s"
        )
    inner = [
        _quietest(audio, sr, end, min(snap_s, 0.25 * min(c.seconds, after.seconds)))
        for (_, end), c, after in zip(planned, cues, cues[1:])
    ]
    edges = [0.0, *inner, min(total, planned[-1][1])]
    out = {}
    for c, a, b in zip(cues, edges, edges[1:]):
        y = audio[int(a * sr) : int(b * sr)]
        if trim_db is not None:
            y = _sounding(y, sr, trim_db)
        t = np.arange(len(y)) / sr
        end = len(y) / sr
        gain = _ramp(t, 0, fade_in_s) * (1 - _ramp(t, end - fade_out_s, end))
        out[c.name] = (y * _shaped(gain, y)).astype(np.float32)
    return out


def _tokens(text: str) -> list[str]:
    text = unicodedata.normalize("NFC", text).lower()
    return re.findall(r"[^\W_]+", re.sub(r"['\u2019]", "", text))


def pause_after(
    words: Sequence[Mapping],
    phrase: str,
    voice: np.ndarray,
    sr: int,
    *,
    occurrence: int | None = None,
) -> float:
    """The quietest moment between ``phrase`` and the word that follows it, in seconds.

    ``words`` is a transcript of ``voice`` with times (``{"word", "start", "end"}`` each, as speech
    recognisers give). Case, punctuation and how the words were split do not count. The phrase must
    be in it once; for a line said several times, ``occurrence`` picks one (1 is the first).
    """
    want = _tokens(phrase)
    if not want:
        raise ValueError("the phrase has no words")
    heard = [(token, i) for i, w in enumerate(words) for token in _tokens(w["word"])]
    said = [token for token, _ in heard]
    found = [
        heard[k + len(want) - 1][1]
        for k in range(len(heard) - len(want) + 1)
        if said[k : k + len(want)] == want
    ]
    if not found:  # the recogniser may have split or joined the words differently
        joined, whole, begins, ends, at = "".join(want), "".join(said), [], {}, 0
        for token, i in heard:
            begins.append(at)
            at += len(token)
            ends[at] = i  # the word that ends here
        found = [
            ends[k + len(joined)]
            for k in begins
            if whole.startswith(joined, k) and k + len(joined) in ends
        ]
    if occurrence is None and len(found) != 1:
        raise ValueError(
            f"{phrase!r} is in the transcript {len(found)} times, not once"
        )
    if occurrence is not None and not 1 <= occurrence <= len(found):
        raise ValueError(
            f"{phrase!r} is in the transcript {len(found)} times, not {occurrence}"
        )
    last = found[(occurrence or 1) - 1]
    following = next((w for w in words[last + 1 :] if _tokens(w["word"])), None)
    length = len(voice) / sr
    a = words[last].get("end")
    b = length if following is None else following.get("start")
    if a is None or b is None:
        raise ValueError(f"no time for the end of {phrase!r} in the transcript")
    # recognisers place word edges loosely, so look a little to both sides, but never past the
    # middle of either word: that would leave the word on the wrong side of the pause
    lo, hi = max(0.0, min(a, b) - 0.15), min(length, max(a, b) + 0.15)
    if words[last].get("start") is not None:
        lo = max(lo, (words[last]["start"] + a) / 2)
    if following is not None and following.get("end") is not None:
        hi = min(hi, (b + following["end"]) / 2)
    return _quietest(voice, sr, (lo + hi) / 2, max(0.0, hi - lo) / 2)


@dataclass(frozen=True)
class Placement:
    """A cue, and the moment in the voice where it goes.

    At ``at_s`` (seconds into the untouched voice; its length for "after the end") the voice pauses for
    ``alone_s`` and the music has the floor. The music starts ``lead_s`` before that pause, under the
    voice, and goes on for ``tail_s`` after it, fading out. A negative ``lead_s`` is a breath: the music
    waits that long after the voice stops. A cue that is shorter simply ends sooner, unfaded but for its
    last half second. Levels are relative to the voice's own.
    """

    cue: np.ndarray
    at_s: float
    alone_s: float
    lead_s: float = 0.0
    tail_s: float = 3.0
    alone_rel_db: float = -5.0
    under_rel_db: float = -20.0
    fade_in_s: float = 0.3


@dataclass(frozen=True)
class Laid:
    """The mix, and where the pauses were opened: ``[(voice time, seconds added), ...]``."""

    mix: np.ndarray
    sr: int
    pauses: tuple[tuple[float, float], ...]

    def when(self, voice_s: float) -> float:
        """Where this moment of the untouched voice is in the mix (after a pause opened exactly there)."""
        return voice_s + sum(added for at, added in self.pauses if at <= voice_s)

    def span(
        self, start_s: float, end_s: float, *, edge_s: float | None = None
    ) -> tuple[float, float]:
        """Where a word of the transcript is in the mix: whole, on the side of a pause its middle is on.

        For a line, whose edges are exact, give a small ``edge_s``: a pause further inside the line than
        that stretches it. With word times, take the first word's start and the last word's end instead.
        """
        mid = (start_s + end_s) / 2
        first, last = (
            (mid, mid)
            if edge_s is None
            else (min(start_s + edge_s, mid), max(end_s - edge_s, mid))
        )
        return start_s + (self.when(first) - first), end_s + (self.when(last) - last)


def _check_placements(places: Sequence[Placement], length: float, sr: int) -> None:
    for p in places:
        if not 0 <= p.at_s <= length + 1 / sr:
            raise ValueError(
                f"at_s={p.at_s} is outside the voice (0 to {length:.2f} s)"
            )
        if p.alone_s < 0 or p.tail_s < 0:
            raise ValueError(f"at {p.at_s} s: alone_s and tail_s cannot be negative")
        if p.lead_s < 0 and -p.lead_s >= p.alone_s:
            raise ValueError(
                f"at {p.at_s} s: the breath ({-p.lead_s} s) fills the whole pause"
            )
        if len(p.cue) and _level(p.cue, sr) < NEAR_SILENT_DB:
            raise ValueError(f"at {p.at_s} s: the cue is close to silence")


def lay(
    voice: np.ndarray,
    sr: int,
    placements: Sequence[Placement],
    *,
    peak: float = 0.89,
) -> Laid:
    """Lay the cues into ``voice`` (mono, or stereo ``(n, 2)``): the voice is moved, not changed.

    Put a pause where nobody is speaking: the voice is cut there without a fade. A cue still playing
    when the next one starts fades out there. The mix is stereo when any part is. Only if it would
    exceed ``peak`` is the whole of it, voice included, turned down.
    """
    places = sorted(placements, key=lambda p: p.at_s)
    length = len(voice) / sr
    _check_placements(places, length, sr)
    laid = Laid(voice, sr, tuple((p.at_s, p.alone_s) for p in places))
    stereo = voice.ndim == 2 or any(p.cue.ndim == 2 for p in places)

    def wide(y):
        return np.repeat(y[:, None], 2, axis=1) if stereo and y.ndim == 1 else y

    # where each pause opens, and where its music starts and stops, in the mix
    opens = [p.at_s + sum(q.alone_s for q in places[:k]) for k, p in enumerate(places)]
    # a lead never reaches back into the pause before it, which is the other cue's
    floors = [0.0, *(o + p.alone_s for o, p in zip(opens, places))]
    starts = [max(floor, o - p.lead_s) for floor, o, p in zip(floors, opens, places)]
    playing = [s if len(p.cue) else np.inf for s, p in zip(starts, places)]
    ends = [
        min(s + len(p.cue) / sr, o + p.alone_s + p.tail_s, following)
        for s, o, p, following in zip(
            starts,
            opens,
            places,
            [min([*playing[k + 1 :], np.inf]) for k in range(len(places))],
        )
    ]
    n = int(np.ceil(max([length + sum(p.alone_s for p in places), *ends]) * sr)) + 1
    mix = np.zeros((n, 2) if stereo else n, dtype=np.float32)

    edges = sorted({0.0, *(p.at_s for p in places), length})
    talking = []
    for a, b in zip(edges, edges[1:]):
        part = wide(voice[int(round(a * sr)) : int(round(b * sr))])
        i = int(round(laid.when(a) * sr))
        mix[i : i + len(part)] += part
        talking.append((i / sr, i / sr + len(part) / sr))

    speech_db = _level(voice, sr)
    for p, opened, start, stop in zip(places, opens, starts, ends):
        cue = p.cue[: max(0, int((stop - start) * sr))]
        if not len(cue):
            continue
        last = len(cue) / sr
        after = last - (
            opened + p.alone_s - start
        )  # what is left to fade once the voice is back
        ramp = min(0.8, p.alone_s / 3)  # a short pause still lets the music come up
        gain = duck_gain(
            len(cue),
            sr,
            [
                (max(0.0, s - start), e - start)
                for s, e in talking
                if e > start and s < start + last
            ],
            under_db=p.under_rel_db - p.alone_rel_db,
            ramp_down_s=ramp,
            ramp_up_s=ramp,
            pre_s=0.0,
            post_s=0.0,
            fade_in_s=p.fade_in_s,
            fade_out_s=min(max(after, 0.5), last),
            end_s=last,
        )
        level = 10 ** ((speech_db + p.alone_rel_db - _level(p.cue, sr)) / 20)
        i = int(round(start * sr))
        cue = wide(cue * _shaped(gain * level, cue))[: n - i]
        mix[i : i + len(cue)] += cue.astype(np.float32)
    top = float(np.abs(mix).max()) if len(mix) else 0.0
    if top > peak:
        mix *= peak / top
    return Laid(mix, sr, laid.pauses)
