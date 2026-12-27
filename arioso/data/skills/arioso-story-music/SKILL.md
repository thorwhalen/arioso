---
name: arioso-story-music
description: >-
  Design, order and place the music of a spoken story: an audio story, radio play, audiobook chapter,
  bedtime or adventure story, story podcast. Use for "add music to this story", "a theme and some
  bridges", "opening and closing theme for a story podcast", "music fading in and out between scenes",
  "period music for a story set in ...", "short cues instead of a whole song", "several cues in one
  ElevenLabs generation", "where should the music go". Not for a continuous bed under a narration
  (arioso.scoring), a whole song (the arioso skill) or sound effects. Covers what each cue is for and
  where silence is better, adventure writing, blending in the music of a place and time, ordering a
  matching set of exact-length cues in ONE generation billed by duration (arioso.cues), and laying it
  into a voiced track.
metadata:
  audience: users
---

# Music for a spoken story

The words are the story. Music opens it, turns its pages and closes it. If a listener would miss nothing without a cue, cut the cue.

## 1. Spot the script first

Mark places in the script before thinking about sound. A quarter-hour story needs four to six different cues, some used twice.

| Use | Length alone | What it does | Where |
|---|---|---|---|
| Signature | 8 to 15 s | says which story this is | before the first line |
| Bridge | 4 to 10 s | moves place or time; closes one mood, hints at the next | between scenes |
| Rise | 4 to 8 s | carries a crossing or a discovery; starts under the voice, takes over when it stops | once or twice |
| Curtain | 8 to 15 s | the signature again, whole | after the last line |

- **Leave silent**: a joke's landing, a line to remember, a frightening moment that should not get worse. For a surprise, the music goes in after it: before, it warns.
- **Mostly not under talk.** Under narration, a few seconds of tail is enough.
- **The usual transition**: last line, a breath of silence, the music of the next place. Between opposite moods, score only one of them.
- **Young listeners**: instrumental only, few cues, no sudden loud entry, and an end that comes to rest.

## 2. One sound for the story

- One short tune. Bringing it back says "we are here again" without a word; half of it, quieter, works as a hint.
- A small group of instruments, with a role for one or two of them.
- Adventure: a short repeating figure for travel; the raised fourth (Lydian mode) for "something is about to happen"; low against high for scale and night. No full orchestra in a small story.

## 3. Borrow from the place and time

1. Find what people there played and heard: instruments, occasions, dances, modes, metres. A diary or a tune book of the time beats a summary. Keep the source of each fact.
2. Take two or three audible traits, not a reconstruction, and put the story's own colour on top.
3. Know what would be wrong: an instrument not yet invented, a ceremonial music used as decoration, a neighbouring country's music.
4. **Describe, never name.** Naming a real tune book of 1651 was refused as copyrighted material; the same order describing its style went through. A cue's `name` is sent too.

Example, a story on a Venetian galley around 1500: lute and frame drum for travel, a shawm for the harbour, Dorian mode, Lydian only when the map changes; no guitar, no piano, no choir.

## 4. Order the set in one generation

ElevenLabs Music takes a timed plan and bills **by duration** ($0.15 a minute at list price in December 2026; an 82 s order was charged 2,174 credits). So order exact cues, together, and they share a sound. A service that bills per song (Suno) is the opposite: ask for one long piece and search it for segments.

Needs `pip install 'arioso[scoring]'`, ffmpeg, and `ELEVENLABS_API_KEY` for the order itself.

```python
from arioso.cues import Cue, Placement, compose, cut, lay, pause_after, quote
from arioso.scoring import read_audio, write_audio

cues = [
    Cue("theme", 14, ["solo lute, small curious tune", "84 BPM", "night, quiet"]),
    Cue(
        "harbour",
        10,
        ["shawm and frame drum", "bright, busy", "110 BPM"],
        adherence="low",
    ),
]
quote(cues)  # {'seconds': 24.0, 'usd': 0.06}: say it, get a yes
song = compose(
    cues, shared=["Venetian dance music around 1500", "D Dorian", "dry room"], seed=7
)
open("set.mp3", "wb").write(song.audio_bytes)  # first of all: it is paid for
parts = cut(read_audio("set.mp3", 48000, channels=2), cues, 48000)
```

- The first cue sets the sound of the set: give it six or seven styles. For each cue decide genre, mood, instruments, tempo and mode; what you leave open comes back average.
- `adherence="low"` where the scene changes.
- 3 to 120 s a cue, up to 30 cues and ten minutes a set. Order a second or two more than needed: `cut` drops the dead air at the ends.
- **Do not count on "the same tune again" in a later cue.** In the measured set, the closing cue ordered that way came back as a held chord. Reuse the first cue's audio instead: it is free and certainly the same tune.
- Shapes ("grows, then stops") are followed loosely. Place a cue by its level second by second, not by what was asked.
- A refused order carries its reason (`bad_composition_plan`). Change the plan; never send the same one again blindly.

## 5. Lay it in

```python
voice = read_audio("chapter.wav", 48000)
at = pause_after(
    words, "and the harbour bell stopped", voice, 48000
)  # words: a transcript with times
laid = lay(
    voice,
    48000,
    [
        Placement(parts["theme"], at_s=0.0, alone_s=9, tail_s=2.5),
        Placement(
            parts["harbour"], at_s=at, alone_s=6, lead_s=-1.0
        ),  # a breath, then the music
    ],
)
write_audio("chapter-music.mp3", laid.mix, 48000)
laid.span(words[0]["start"], words[0]["end"])  # where a word of the transcript is now
```

- Name places by the words before them (`pause_after`; `occurrence=` for a line said twice), and they survive a new take of the voice.
- **Keep the layers apart**: the voice takes, each music order with what was asked, and a sheet of placements. Then moving, softening or removing a cue is a free rebuild.
- Start levels: 5 to 9 dB under the voice when alone, 20 to 24 dB under it when the voice speaks.

## 6. Check

1. Transcribe the mix and compare it with the script: every word still heard. A recogniser skips one-word lines; look at those by hand.
2. Level second by second around each cue: no jump at an entry, silence where you wanted it, true peak under -1 dB.
3. Transcribe the music alone: no words in it.
4. Look at a spectrogram of each cue: a tune shows as steps, a drone as flat lines.
5. Then a person listens. No program says whether a tune is right for a story; say so when handing it over.

Last checked 2026-12-27. Prices and plan limits go stale first.

Sources: https://github.com/thorwhalen/arioso/blob/main/misc/docs/research/general/story-music.md
