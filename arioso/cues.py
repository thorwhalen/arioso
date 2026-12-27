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
  under the voice and away. Returns the mix and where every moment of the voice went, so a transcript
  can be moved with it.

How to choose, place and describe cues: the ``arioso-story-music`` skill.

>>> cues = [Cue("signature", 12, ["solo lute"]), Cue("bridge", 8, ["tabor joins"])]
>>> spans(cues)
{'signature': (0.0, 12.0), 'bridge': (12.0, 20.0)}
>>> quote(cues)
{'seconds': 20.0, 'usd': 0.05}
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from arioso.scoring import DFLT_SR, _ramp, active_db, duck_gain, loudness_db

#: List price of a minute of music. ElevenLabs' API pricing page, read 2026-12-27.
USD_PER_MINUTE = {"elevenlabs": 0.15}
#: The provider's bounds on a plan (composition-plan docs, read 2026-12-27).
CUE_SECONDS = (3.0, 120.0)
MAX_CUES = 30
MAX_STYLES = 50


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
    names = [c.name for c in cues]
    if not cues or len(cues) > MAX_CUES:
        raise ValueError(f"a set holds 1 to {MAX_CUES} cues; got {len(cues)}")
    if len(set(names)) != len(names):
        raise ValueError(f"cue names must differ: {names}")
    lo, hi = CUE_SECONDS
    for c in cues:
        if isinstance(c.styles, str) or isinstance(c.avoid, str):
            raise TypeError(f"{c.name}: styles and avoid are lists of strings")
        if not lo <= c.seconds <= hi:
            raise ValueError(f"{c.name}: {c.seconds} s; a cue lasts {lo:g} to {hi:g} s")


def spans(cues: Sequence[Cue]) -> dict[str, tuple[float, float]]:
    """Where each cue sits in the one generation: ``{name: (start_s, end_s)}``."""
    out, t = {}, 0.0
    for c in cues:
        out[c.name] = (t, t + c.seconds)
        t += c.seconds
    return out


def quote(cues: Sequence[Cue], *, platform: str = "elevenlabs") -> dict:
    """Seconds and list price of one generation. ``usd`` is ``None`` where the price is unknown."""
    _check(cues)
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
    _check(cues)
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
    model: str = "music_v2_5",
    output_format: str = "mp3_48000_192",
    generate=None,
):
    """Generate the whole set in ONE paid call (ElevenLabs Music); returns the ``Song``.

    Spends money: ``quote`` first. Write ``song.audio_bytes`` to disk before anything else, so a
    later mistake never costs a second generation. ``generate`` replaces ``arioso.generate``.
    """
    plan = chunks(cues, shared=shared, avoid=avoid)
    if generate is None:
        from arioso import generate
    return generate(
        ", ".join(shared) or "instrumental story cues",
        platform="elevenlabs",
        structure=plan,
        model=model,
        duration=quote(cues)["seconds"],
        output_format=output_format,
        **({} if seed is None else {"seed": seed}),
    )


def _mono(y: np.ndarray) -> np.ndarray:
    return y if y.ndim == 1 else y.mean(axis=1)


def _shaped(gain: np.ndarray, y: np.ndarray) -> np.ndarray:
    return gain if y.ndim == 1 else gain[:, None]


def _quietest(y: np.ndarray, sr: int, at_s: float, reach_s: float) -> float:
    """The quietest moment within ``reach_s`` of ``at_s`` (``at_s`` itself when nothing is quieter)."""
    frame = 0.05
    lo = max(0.0, at_s - reach_s)
    part = _mono(y[int(lo * sr) : int((at_s + reach_s) * sr)])
    if reach_s <= 0 or len(part) < int(frame * sr):
        return at_s
    db = loudness_db(part, sr, frame_s=frame)
    times = lo + (np.arange(len(db)) + 0.5) * frame
    # nearest of the quietest, so flat silence does not pull the cut away from the plan
    near = np.flatnonzero(db <= db.min() + 1.0)
    return float(times[near[np.argmin(np.abs(times[near] - at_s))]])


def _sounding(y: np.ndarray, sr: int, below_db: float) -> np.ndarray:
    """``y`` without the dead air at its ends (quieter than ``below_db`` under its own level)."""
    frame = 0.05
    loud = np.flatnonzero(
        loudness_db(_mono(y), sr, frame_s=frame) > active_db(_mono(y), sr) - below_db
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

    Each inner cut moves to the quietest moment within ``snap_s`` of the planned time. Dead air at the
    ends of a cue (more than ``trim_db`` under its level) is dropped, so a cue may come out shorter than
    ordered; ``trim_db=None`` keeps it.
    """
    _check(cues)
    total = len(audio) / sr
    planned = list(spans(cues).values())
    if total < planned[-1][0]:
        raise ValueError(
            f"the audio lasts {total:.1f} s; the last cue starts at {planned[-1][0]:.1f} s"
        )
    edges = [
        0.0,
        *(_quietest(audio, sr, end, snap_s) for _, end in planned[:-1]),
        min(total, planned[-1][1]),
    ]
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
    return re.findall(r"[^\W_]+", re.sub(r"['\u2019]", "", text.lower()))


def pause_after(
    words: Sequence[Mapping], phrase: str, voice: np.ndarray, sr: int
) -> float:
    """The quietest moment between ``phrase`` and the word that follows it, in seconds.

    ``words`` is a transcript of ``voice`` with times (``{"word", "start", "end"}`` each, as speech
    recognisers give). The phrase must be in it once; case and punctuation do not count.
    """
    heard = [(token, i) for i, w in enumerate(words) for token in _tokens(w["word"])]
    want = _tokens(phrase)
    if not want:
        raise ValueError("the phrase has no words")
    found = [
        heard[k + len(want) - 1][1]
        for k in range(len(heard) - len(want) + 1)
        if [token for token, _ in heard[k : k + len(want)]] == want
    ]
    if len(found) != 1:
        raise ValueError(
            f"{phrase!r} is in the transcript {len(found)} times, not once"
        )
    last = found[0]
    length = len(voice) / sr
    a = float(words[last]["end"])
    b = float(words[last + 1]["start"]) if last + 1 < len(words) else length
    # recognisers place word edges loosely, so look a little to both sides
    lo, hi = max(0.0, min(a, b) - 0.15), min(length, max(a, b) + 0.15)
    return _quietest(voice, sr, (lo + hi) / 2, (hi - lo) / 2)


@dataclass(frozen=True)
class Placement:
    """A cue, and the moment in the voice where it goes.

    At ``at_s`` (seconds into the untouched voice; its length for "after the end") the voice pauses for
    ``alone_s`` and the music has the floor. The music starts ``lead_s`` before that pause, under the
    voice, and goes on for ``tail_s`` after it, fading out. A negative ``lead_s`` is a breath: the music
    waits that long after the voice stops. Levels are relative to the voice's own.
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


def lay(
    voice: np.ndarray, sr: int, placements: Sequence[Placement], *, peak: float = 0.89
) -> Laid:
    """Lay the cues into ``voice`` (mono, or stereo ``(n, 2)``); the voice is moved, never changed.

    Put a pause where nobody is speaking: the voice is cut there without a fade. The mix is stereo
    when any part is. Only if it would exceed ``peak`` is the whole turned down.
    """
    places = sorted(placements, key=lambda p: p.at_s)
    length = len(voice) / sr
    for p in places:
        if not 0 <= p.at_s <= length + 1 / sr:
            raise ValueError(
                f"at_s={p.at_s} is outside the voice (0 to {length:.2f} s)"
            )
    laid = Laid(voice, sr, tuple((p.at_s, p.alone_s) for p in places))
    tail = max(
        (p.alone_s + p.tail_s for p in places if p.at_s >= length - 1 / sr), default=0.0
    )
    added = sum(p.alone_s for p in places if p.at_s < length - 1 / sr)
    n = int(np.ceil((length + added + tail) * sr)) + 1
    stereo = voice.ndim == 2 or any(p.cue.ndim == 2 for p in places)

    def wide(y):
        return np.repeat(y[:, None], 2, axis=1) if stereo and y.ndim == 1 else y

    mix = np.zeros((n, 2) if stereo else n, dtype=np.float32)
    edges = sorted({0.0, *(p.at_s for p in places), length})
    talking = []
    for a, b in zip(edges, edges[1:]):
        part = wide(voice[int(round(a * sr)) : int(round(b * sr))])
        i = int(round(laid.when(a) * sr))
        mix[i : i + len(part)] += part
        talking.append((i / sr, i / sr + len(part) / sr))
    speech_db = active_db(_mono(voice), sr)
    for k, p in enumerate(places):
        opens = p.at_s + sum(q.alone_s for q in places[:k])
        start = max(0.0, opens - p.lead_s)
        cue = p.cue[: int((opens - start + p.alone_s + p.tail_s) * sr)]
        end = len(cue) / sr
        gain = duck_gain(
            len(cue),
            sr,
            [
                (max(0.0, s - start), e - start)
                for s, e in talking
                if e > start and s < start + end
            ],
            under_db=p.under_rel_db - p.alone_rel_db,
            ramp_down_s=0.8,
            ramp_up_s=0.8,
            pre_s=0.0,
            post_s=0.0,
            fade_in_s=p.fade_in_s,
            fade_out_s=min(max(p.tail_s, 0.5), end),
            end_s=end,
        )
        level = 10 ** ((speech_db + p.alone_rel_db - active_db(_mono(p.cue), sr)) / 20)
        i = int(round(start * sr))
        cue = wide(cue * _shaped(gain * level, cue))[: n - i]
        mix[i : i + len(cue)] += cue.astype(np.float32)
    top = float(np.abs(mix).max()) if len(mix) else 0.0
    if top > peak:
        mix *= peak / top
    return Laid(mix, sr, laid.pauses)
