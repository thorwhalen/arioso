---
name: arioso
description: >-
  Generate music with AI using the `arioso` package — one Python interface over
  16 music-generation backends (Suno, ElevenLabs Music, Udio, YuE, ACE-Step, MusicGen,
  Stable Audio, Stable Audio 2.5, Riffusion, Harmonai, Lyria, Mubert, Beatoven,
  Loudly, Jen).
  Use when the user wants to "make a song", "generate music", "write a song
  about X", "turn this poem/text/script into a song", "set these lyrics to
  music", "text to music", "make a theme tune", "I need background music", or
  "a royalty-free instrumental track", "music under the narration", "a bed for this voice-over",
  "split this song into stems", "isolate the vocals", "remove the vocals / karaoke version" — or when they name a platform (Suno,
  ElevenLabs Music, Udio, MusicGen, Stable Audio, Riffusion, Lyria). Covers the
  one-line call, which five backends can actually SING lyrics you wrote (the
  other eleven drop them silently), the Suno customMode title/genre requirement,
  which backends are free versus paid, polling an async job, and writing the
  audio to disk.
metadata:
  audience: users
---

# Making a song with arioso

`arioso` is a facade: one `generate()` call, sixteen backends behind it, plus
`separate()` for stems. Everything below is `import arioso`; an `arioso` command
(`arioso generate`, `arioso separate`, `arioso platforms`) covers the common calls.

Two questions decide everything else. Answer them before you write any code.

1. **Does it have to sing words the user wrote?** Only **five** of the sixteen
   backends can. Get this wrong and you get a pleasant instrumental and no error.
2. **Are you allowed to spend money?** arioso has **no cost gate, no
   `estimate()`, and no confirmation prompt.** A `generate()` call to a paid
   backend spends the user's credit the moment it runs.

## The shortest thing that works (free, local, instrumental)

```python
import arioso

song = arioso.generate("upbeat jazz piano trio, brushed drums", duration=15)
# platform defaults to "musicgen": runs on this machine, no API key

import soundfile as sf

sf.write("out.wav", song.audio_array, song.sample_rate)
```

Needs `pip install 'arioso[musicgen]'` (pulls torch) and downloads model weights
on the first call. Use this whenever the ask is *background music*, *a bed*, *a
loop*, *an instrumental* — it costs nothing and needs no account.

## Setting words to music

**Only these five platforms accept `lyrics=`:**

| Platform | `platform=` | Key | Sings your words? |
|---|---|---|---|
| Suno (via sunoapi.org) | `"sunoapi"` | `SUNO_API_KEY` | yes — the usual choice |
| ElevenLabs Music | `"elevenlabs"` | `ELEVENLABS_API_KEY` | yes |
| Udio (unofficial wrapper) | `"udio"` | `UDIO_AUTH_COOKIE` | yes |
| YuE (via fal.ai) | `"yue"` | `FAL_KEY` | yes |
| ACE-Step (via fal.ai) | `"ace_step"` | `FAL_KEY` | yes (empty lyrics = instrumental) |

The other eleven — `musicgen`, `stable_audio`, `stable_audio_25`, `harmonai`,
`riffusion`, `lyria2`, `lyria_rt`, `mubert`, `beatoven`, `loudly`, `jen` — **do not**. Every adapter
takes `**kwargs`, so `lyrics=` lands there and is **dropped silently**: no
warning, no error, a normal-looking `Song` with no vocals. (The
`on_unsupported_param: "warn"` in the configs only fires on the config-driven
REST path, and all 16 platforms ship a custom adapter, so nothing reaches it.)

Check rather than remember:

```python
"lyrics" in arioso.get_platform_info("mubert")["supported_affordances"]  # False
```

## MUST: with `lyrics=` on Suno, always pass `title=` and `genre=`

Passing any of `lyrics` / `genre` / `title` flips the Suno adapter into
**customMode**, where the API documents `style` **and** `title` as *required*.
The adapter fills `style` for you (`genre or prompt`) but writes `title` **only
if you passed one**. So `lyrics=` alone produces a request the API rejects.

```python
songs = arioso.generate_many(
    "slow chanson, spare piano, rain",  # becomes `style` if genre is omitted
    platform="sunoapi",
    lyrics=poem_text,
    title="Il pleut",  # REQUIRED in customMode — the adapter will not invent one
    genre="chanson, ambient, french",  # sets `style` explicitly; do this too
    model="V6",
)
```

Three more Suno rules in the same family:

- **`instrumental=True` discards `lyrics`.** The adapter only sends lyrics
  `if not instrumental`. Never pass both.
- **The default model is `V6`** (2026-12: `V6`, `V6_WILD`, `V6_MINI`, `V6_1`, `V6_1_WILD` are current;
  `V5_5`, `V5`, `V4_5PLUS`, `V4_5ALL`, `V4_5`, `V4` are deprecated but accepted).
  Lyrics up to 5,000 chars and style up to 1,000 on V6; V4 is the tight one (3,000 / 200).
- **Custom-mode controls** (pass `genre=` or `title=` to be in custom mode):
  `duration=` exact length 10-360 s (V6 family and V5_5), `style_weight=` 0-1 (Suno's
  "Style Influence"), `weirdness=` 0-1, `variety=` 0-4, `vocal_gender="m"|"f"`.
- **A rejected lyric fails at poll time, not call time** — `get_status` raises
  `RuntimeError` with `SENSITIVE_WORD_ERROR` once the job has run.

## Suno is asynchronous — you get two pending songs, not audio

`generate_many` returns immediately with **two** `Song`s, `status="pending"`,
carrying only a task id. Nothing is downloaded yet.

Simplest: let the adapter block for you.

```python
songs = arioso.generate_many(
    "chanson, spare piano",
    platform="sunoapi",
    lyrics=poem_text,
    title="Il pleut",
    genre="chanson",
    model="V6",
    wait_for_completion=True,
    timeout=600,  # default is 300s; Suno often needs more
)
```

Or poll yourself, which is what you want if you need to report progress:

```python
from arioso.tools import poll_status, download_songs

pending = arioso.generate_many(...)  # as above, without wait_for_completion
task_id = pending[0].id

done = poll_status(task_id, adapter="sunoapi", poll_interval=15, timeout=900)
paths = download_songs(done, "out/", name_prefix="il_pleut", adapter="sunoapi")
```

`arioso.check_status(song)` is the single-shot version (it returns a **list**).
`poll_status` loops until every song reads `complete` and raises `TimeoutError`
otherwise.

## Getting audio onto disk — there is no `song.save()`

What you get back differs per backend. Look at the field that is populated.

| Backends | `Song` field | How to write it |
|---|---|---|
| `sunoapi`, `udio`, `mubert`, `beatoven`, `loudly`, `jen` | `audio_url` | `arioso.fetch_audio(song)` first, then write `.audio_bytes` |
| `elevenlabs`, `lyria2`, `lyria_rt`, `yue`, `stable_audio_25`, `ace_step` | `audio_bytes` | write the bytes directly |
| `musicgen`, `stable_audio`, `riffusion`, `harmonai` | `audio_array` | `soundfile.write(path, arr, song.sample_rate)` |

```python
song = arioso.fetch_audio(song)  # url -> bytes (no-op cost, but it downloads)
with open("song.mp3", "wb") as f:
    f.write(song.audio_bytes)
```

`fetch_audio` raises `ValueError` if `audio_url` is still empty — that means the
job is not finished, so poll first.

## When was each word sung? — Suno's timestamped lyrics

For a lyric video or karaoke you need word times. Suno computes them; ask for them
on a *finished* song (free, no generation):

```python
ad = arioso.services.sunoapi.adapter
done = poll_status(task_id, adapter="sunoapi")  # Songs now carry metadata["task_id"]
ts = ad.get_timestamped_lyrics(done[0])
ts["aligned_words"]  # [{"word","text","start","end","line_end","success"}, ...]
ts["hoot_cer"]  # Suno's own character error rate for the alignment
```

Three things to know: the words are **what was sung**, which can differ from the
lyric you sent (Suno repeats or drops lines) — so display this sequence, not
your input; the unit is a space-separated token, so a whole katakana or CJK
word is one entry; and the times sit on a ~0.16 s grid and run ~0.1 s late
(measured against vocal onsets, 2026-10). Use them as windows for a finer
forced aligner (muvid's), not as onsets.

## Free versus paid — say so before you spend

| Free (local inference, no key, no account) | Paid / metered (needs a key) |
|---|---|
| `musicgen`, `stable_audio`, `riffusion`, `harmonai` | `sunoapi`, `elevenlabs`, `udio`, `yue`, `stable_audio_25`, `ace_step`, `lyria2`, `lyria_rt`, `mubert`, `beatoven`, `loudly`, `jen` |

The free four need a heavy install (`torch`, `diffusers`/`audiocraft`) and real
CPU/GPU time, but cost nothing and send nothing anywhere.

**Because arioso has no cost gate, the gate is you.** Before the first call to a
paid backend, tell the user which platform you are about to use, that it draws
on their account, and that Suno returns **two** songs per call — then get
agreement. Suno via sunoapi.org is credit-based on top of a subscription;
arioso cannot quote a per-call price, so do not invent one. ElevenLabs Music is
billed by duration, not per song: `arioso.cues.quote` gives its list price, and the
`arioso-story-music` skill orders several short cues in one generation.

Never retry a failed paid call blind. A `generate` that reached the API has
already consumed credit even if polling later fails; re-check with
`check_status(song)` before generating again.

## A refusal is a result to report

When the chosen backend refuses (a catalog match, a content filter, `ResourcesBusyError`, no credit), **stop and tell the user**. Do not try another backend, a local model included: that changes the cost, the quality and the machine load without their choosing it.

- `arioso.CatalogMatchError`: the service's copyright filter refused the input. Final: no retry, no re-render, no other backend unless the user asks for one.
- `yue` without `FAL_KEY` raises `ValueError`: report it. Do not add `runtime="local"` on your own.
- `arioso.ResourcesBusyError`: a local model was not loaded because memory is short or the machine is busy. Report it; the user decides whether to close other jobs, change `$ARIOSO_MIN_FREE_GB` / `$ARIOSO_MAX_LOAD_PER_CPU` (`0` switches a check off), or use something else.

## Writing the prompt

The prompt is the *style*, not the story: instrumentation, tempo feel, era,
production, vocal type. Keep the narrative in `lyrics`.

arioso ships a ledger of sonic descriptions you can look up by name, so you can
describe an artist's sound without naming them (many services reject that):

```python
from arioso.named_prompts import named_prompts, search

named_prompts.artists["billie_eilish"]  # a prompt-safe description of the sound
search("jazz")  # across artists / moods / genres / instruments / decades / vocals
```

Categories: `artists`, `decades`, `genres`, `instruments`, `moods`,
`production`, `scenes`, `vocals`. Add your own with
`arioso.named_prompts.add_prompt(...)`; user entries overlay the shipped ones.

## Picking a platform when it is not obvious

```python
arioso.list_platforms()
arioso.get_platform_info("elevenlabs")  # auth, supported_affordances, output
arioso.supports_audio_input("stable_audio")  # can it take audio IN? -> True
```

| The ask | Use |
|---|---|
| A full song that sings the user's words | `sunoapi` (paid) |
| Same, but one synchronous call returning bytes | `elevenlabs` (paid) |
| Background bed / loop / instrumental, free | `musicgen` |
| Free, texture / sound-design rather than a tune | `stable_audio` |
| Transform audio the user already has | `arioso.enhance(audio, prompt)` — see below |
| The same piece, subtly changed (a strength knob) | `enhance(..., platform="stable_audio_25", strength=0.5-0.8)` (paid, fal) |
| Remix existing audio toward style tags | `enhance(..., platform="ace_step")` (paid, fal) |

`arioso.enhance(audio, "warm analog studio band")` routes existing audio into
whichever conditioning affordance the platform has (`audio_input` / `melody` /
`reference_audio`). It accepts a `Song`, bytes, a path, an `(array, rate)` pair
or a waveform. Only some platforms take input audio — check
`supports_audio_input` first.

Audio-in platforms: `stable_audio` (local, no strength knob), `stable_audio_25`
(fal; `strength` 0-1, higher keeps more of the input), `ace_step` (fal remix),
`musicgen` (melody, or continuation via `continue_from`; local, 30 s window), `sunoapi` (`upload_cover` /
`upload_extend`), `yue` (vocal prompt), `udio`.

To continue a piece with one verb: `arioso.extend(audio, seconds=20, prompt="add drums")` (MusicGen, local; non-commercial weights) or `arioso.extend(clip_or_file, platform="sunoapi")` (billed; Suno chooses the length, so no `seconds`); it returns one `Song` per take.

By hand, to extend a Suno song on Suno (billed like a generation): `arioso.generate_many(style, platform="sunoapi", continue_from=song, continue_at=60)`, with `song` a complete Suno `Song` or its audio id (Suno's extend endpoint; `model` must match the source). To extend a recording that Suno refuses, continue it locally: `arioso.generate(prompt, platform="musicgen", continue_from=audio, prompt_seconds=10, extend_seconds=20, rounds=2)` returns the original plus 40 s; `song.metadata["continuation"]` holds the new part alone. `prompt_seconds + extend_seconds` must fit in 30 s.

**Suno refuses copyrighted material on upload**, and not only the recording:
an upload-cover of a synthesized render of a copyrighted *score* fails too,
with `[413] This audio matches an existing recording in our catalog.` at poll
time (raised as `arioso.CatalogMatchError`, a `RuntimeError` subclass with `.task_id`; a policy refusal, so retry loops should stop on it). Suno matches the *composition* (melody, harmony, structure), not just the
recording, so no re-render or re-performance gets through. The fal-hosted
platforms did not check (2026-10). Why, and what to expect: [research note](https://github.com/thorwhalen/arioso/blob/main/misc/docs/research/general/music-gen-upload-copyright-detection.md).

**To keep a melody but not its harmony** (a raga-style take over one drone), cover a seed that has no harmony: `arioso.seeds.melody_over_drone(melody_contour(source), sa)` renders the melody of a MIDI track or of a recording's separated voice as a bowed line over a tanpura (`pip install 'arioso[seeds]'`). A recorded tanpura (`drone=array`, retuned to Sa) sounds less synthetic than the default; `musicgen_variation(voice, sa, prompt=...)` makes a seed in MusicGen-melody's own phrasing, its bass removed so the drone carries the bottom. Covers of such a seed hold the drone; check each take with `arioso.analysis.drone_report(take, sr, sa=...)` and `melody_match(take, seed, sr)` (about 0.9 for the tune itself, 0.45 for another song or the drone alone).

## Music under a narration (a bed for an audiobook, podcast or voice-over)

When the music goes *under speech*, the work is mostly fitting and post-production, not generation. Read the [research note](https://github.com/thorwhalen/arioso/blob/main/misc/docs/research/general/scoring-narration.md) before choosing a route; in short:

- **Always instrumental**, and exclude vocals, singing, choir and humming in the style. A sparse, unmetered texture (a drone with free melody, like a Hindustani alap) sits under speech without fighting its rhythm; save the pulse for the gaps between sections.
- **Fit to the timeline:** generate a little longer than needed and cut at downbeats, or ask for exact section lengths with ElevenLabs Music's composition plan (`platform="elevenlabs"`, `structure=[...]`). Suno's duration control is a target, not a guarantee.
- **Accompaniment around an existing voice** exists in Suno (Add Instrumental, Studio) and ACE-Step (Vocal2BGM), but none is documented for spoken word: try one short section first and keep only the instrumental stem.
- **Duck, swell and time the pauses with `arioso.scoring`** (`pip install 'arioso[scoring]'`, plus ffmpeg): `score(segments, music, sr)` lays the spoken segments over the music with the pauses chosen so each segment enters just after a musical phrase begins (`phrase_starts`, a loudness-rise detector that works on free-rhythm music), the music `under_rel_db` (default -26 dB) below the voice while it speaks and `gap_rel_db` (-12 dB) between, with raised-cosine ramps. `plan_starts` and `duck_gain` are usable alone; any other phrase finder (beat_this downbeats, allin1 sections) can feed `phrases=`.
- Suno (since 2026-09) has only v6-family models, monthly download caps on paid plans, and watermarks its tracks.

## Splitting a song into stems (vocals, instrumental, drums, ...)

`arioso.separate(audio)` is free and local by default (the fleet's `denote`, Hybrid Demucs; `pip install 'arioso[stems]'`). Use it unless the user asks for a paid one:

```python
stems = arioso.separate("song.mp3")  # vocals + instrumental
stems = arioso.separate("song.mp3", stems="all")  # drums, bass, other, vocals
stems = arioso.separate("song.mp3", stems=["drums"])  # a stem it cannot give raises
paths = stems.save("out/")  # {name: path}
stems.notes  # how instrumental was made, the licence
```

- **Licence**: denote's default weights have no stated licence (commercial use unclear); `backend="roformer"` (vocals vs the rest) has MIT weights. Say so when the stems will be published.
- **Suno is paid per call, and again for the same song**: 10 credits (`stems="vocals"`), 50 (`"all"`, up to 12 stems), 20 (`stem_name="Piano"`, one of 98 instruments). Get the user's yes first. A finished Suno song is separated by its ids (no upload); other audio is uploaded, 20 MB at most. Each stem's Suno audio id is in `stems.metadata["stem_ids"]`.
- **The other paid separators** bill every call too, so get the user's yes first: `platform="fal_demucs"` (per second of audio) and `platform="elevenlabs"` (two or six stems). If a result carries a note that something failed, the stems it holds were paid for: keep them.
- `wait_for_completion=False` on Suno returns a pending `Stems`; `arioso.check_separation(stems)` reads it later (free).
- Command line: `arioso separate song.mp3 --stems all -o stems/`.

## Three levels of control

```python
arioso.generate("jazz", platform="sunoapi")  # 1. facade, unified names
arioso.services.sunoapi.native_generate(...)  # 2. the adapter's own signature
arioso.services.sunoapi.upload_file(path)  # 3. platform-only methods
```

Level 2 and 3 exist for the things the unified vocabulary does not cover —
Suno's `upload_extend` / `upload_cover`, `add_vocals` / `add_instrumental`
(billed), its local task store
(`arioso.services.sunoapi.adapter.tasks.last(10)`), and so on.

## When it goes wrong

| Symptom | Cause | Fix |
|---|---|---|
| Song has no vocals though you passed `lyrics` | the platform is not one of the four | check `supported_affordances`; switch to `sunoapi` |
| Suno rejects the request outright | customMode with no `title` | always pass `title=` alongside `lyrics=` |
| Lyrics ignored on Suno specifically | `instrumental=True` was also passed | drop `instrumental` |
| Long poem truncated | an old `V4` model (3,000 chars) | use the default `V6` |
| Song length not what you need | no `duration=` | `duration=` 10-360 s (custom mode, V6 family) |
| `ValueError: ... has no audio_url` | job not finished | `poll_status` / `check_status` before `fetch_audio` |
| `TimeoutError` after 300s | Suno is slower than the default | raise `timeout=` (600–900) |
| `RuntimeError ... SENSITIVE_WORD_ERROR` | the lyric or style tripped a filter | reword and regenerate; that attempt still cost credit |
| `song.audio_bytes` is `None` on a local model | local models return arrays | use `song.audio_array` + `soundfile.write` |

## Rules you must not break

- **Never call a paid backend without saying so first.** Nothing in arioso will
  stop you, and one call to Suno bills for two songs.
- **Never assume `lyrics=` was honoured.** It is silent when unsupported. Check
  `supported_affordances`, or check the audio.
- **Never pass `lyrics` without `title` on Suno**, and never with
  `instrumental=True`.
- **Never install every extra.** `import arioso` is light; each platform's deps
  are an extra (`pip install 'arioso[sunoapi]'`, `'arioso[musicgen]'`, ...) and
  lazy-imported at first use.
