> built 2026-12-29 20:32 UTC from 14ca7b1 (main) · arioso 0.0.104. Details: build_info.json

# index.html.md

# arioso

Unified Python facade for AI music generation.

One interface, many backends. Arioso wraps 16 AI music generation platforms — from local open-source models to commercial REST APIs — behind a single `generate()` call.

## Install

```default
pip install arioso
```

## Quick start

```python
import arioso

# Generate music (defaults to MusicGen, runs locally)
song = arioso.generate("upbeat jazz piano")

# The result is a Song object with audio data
song.audio.audio_array  # numpy array (for local models)
song.audio.sample_rate  # e.g. 32000

# Use a different platform
song = arioso.generate("epic orchestral soundtrack", platform="elevenlabs", duration=30)
song.audio.audio_bytes  # MP3 bytes
```

## Command line

Installing arioso also installs an `arioso` command (`python -m arioso` does the same).

```default
arioso generate "warm lo-fi piano" --platform musicgen --duration 10 -o out.wav
arioso generate "ambient pads" --platform stable_audio --model stabilityai/stable-audio-open-1.0 --seed 7 -o pads.wav
arioso platforms
```

`generate` writes the audio and prints the path it wrote. A waveform from a local model is written as WAV (with `soundfile` when installed, else the standard library’s `wave`); encoded audio from a hosted platform keeps its format, and the file’s suffix follows it. `--model` and `--seed` are passed on only when given.

`platforms` lists every platform with its access type, weights licence and whether its output may be used commercially (`yes`, `no`, `conditional`, `unclear` when the terms are not settled (licence unstated, disputed or withdrawn, or a doubtful training-data chain), or `provider terms` for hosted models whose service terms decide). The same table is `arioso.platform_table()` in Python, and each platform’s `weights_license` and `commercial_use` are in `arioso.get_platform_info(name)`. MusicGen’s weights are CC-BY-NC-4.0, so its output is not for commercial use.

Local torch platforms (MusicGen on transformers, Stable Audio Open) run on CUDA, else Apple MPS, else CPU; set `ARIOSO_TORCH_DEVICE` to force one.

### Comparing platforms

`compare` renders the same prompts with several platforms and measures each take:

```default
arioso compare stable_audio_3,magenta_rt,ace_step:runtime=local --prompts prompts.json --duration 10
```

A contender is a platform with optional `key=value` options (`musicgen:model=facebook/musicgen-small`). Each one runs in a fresh process, one after the other, so only one model is in memory at a time and its peak memory is its own: on macOS the peak physical footprint, which counts Metal allocations, on Linux the peak resident set, in GB (10^9 bytes), for the process and, sampled while it runs, for the processes it starts (a runtime’s worker, or one process per take). Every take becomes one JSON line in `<out_dir>/results.jsonl`: model load plus warm-up time, generation time, real-time factor (generation time over the seconds that came back), peak memory, available memory before the run, the weights licence, and objective checks: peak level and clipping (takes are kept as float WAVs, so a peak over full scale shows), and, when `denote` is installed, the detected tempo against the prompt’s `bpm` (half and double time forgiven) and the estimated key against its `key`. A check that cannot run says why under `checks_skipped`. Takes of one run go to `<out_dir>/<run id>/<contender>/<prompt id>.wav` with a page of players beside them (`index.html`), and the command prints a progress line per take, then a summary per contender.

Load times compare like with like only between runtimes of the same kind: a runtime that keeps a worker (Magenta RealTime, ACE-Step) loads once, in the warm-up, while one that starts a process per take (Stable Audio 3) loads in every take, so its load is inside its real-time factor.

Without `--prompts` it uses three built-in prompts (a groove at 100 BPM, an accompaniment in C major, a loop at 85 BPM). A prompts file is a JSON list of `{"id", "text", "bpm", "key", "melody", "duration"}` (only `text` is required; a `melody` path is passed to platforms that take one). Platforms that may call a paid hosted service are refused unless you pass `--allow-hosted`: anything that is not a `python_lib` or `local_runtime`, has provider terms, or takes any credential (even an optional one, as `yue` takes a fal key); `runtime=local` counts as local only on a platform that has a local runtime (`ace_step`). `--min-free-gb` skips a contender when the machine is short of memory.

In Python, `arioso.compare.compare(contenders, prompts)` yields the same records. Its seams are `runner=` (how a contender is run and measured: `in_child_process`, with `python=`, or `in_this_process`), `scorer=` (audio to a dict of checks), `preload=` (modules that register third-party platforms, run here and in each child; `--preload` on the command line) and `timeout=` (seconds before a contender is killed with every process it started; `--timeout`). A killed or crashing contender keeps the takes it finished. Worker memory is sampled every 0.1 s, so it is a lower bound: memory a process takes just before exiting can be missed.

## Enhance existing audio (audio-to-audio)

Beyond text-to-music, arioso can transform audio you already have – e.g. turn a plain synthesized/”MIDI” render into something richer, or re-generate music that follows an input melody. This is the `enhance()` entry point:

```python
import arioso

rendered = (
    ...
)  # a Song, a file path, bytes, an (array, sample_rate) pair, or a numpy waveform

# Audio-to-audio: continue/transform the input (Stable Audio Open, local)
better = arioso.enhance(rendered, "warm analog studio band", platform="stable_audio")

# Subtle variation: high strength keeps the input, low lets the prompt take over
# (Stable Audio 2.5 on fal.ai; needs FAL_KEY)
close = arioso.enhance(
    rendered, "full symphony orchestra", platform="stable_audio_25", strength=0.7
)

# Remix toward style tags (ACE-Step on fal.ai)
remix = arioso.enhance(rendered, "orchestral, film score, brass", platform="ace_step")

# Melody-conditioned: keep the tune, take the style from the prompt (MusicGen-melody)
variation = arioso.enhance(rendered, "energetic EDM", platform="musicgen")

# Discover which platforms accept input audio
arioso.supports_audio_input("stable_audio")  # True
arioso.supports_audio_input("mubert")  # False
```

To *extend* a recording rather than transform it, pass it as `continue_from` to `musicgen`. The last `prompt_seconds` (default 10) of the audio prompt the model, which writes `extend_seconds` (default `duration`) of what comes next, chained over `rounds` calls. The result is the original followed by the continuation; the continuation alone is in `song.metadata["continuation"]`. It runs locally, so it also extends audio that a hosted extend route refuses (Suno’s `upload_extend` rejects uploads that match a catalogued composition).

```python
longer = arioso.generate(
    "warm piano trio",
    platform="musicgen",
    model="facebook/musicgen-medium",
    continue_from="take.wav",
    prompt_seconds=10,
    extend_seconds=20,
    rounds=2,
)
```

`enhance(audio, prompt='', *, platform='stable_audio', strength=None, as_='auto')` routes your audio into the platform’s audio-conditioning affordance (`audio_input`, `melody`, or `reference_audio`) and generates. Input audio is accepted in any form a `Song`/`AudioResult`/`bytes`/path/`(array, sample_rate)`/ numpy-waveform can take (normalized internally). Note that `stable_audio` via diffusers uses the input as an initial waveform (continuation/init) and has no `strength` knob (a value passed there is ignored with a warning); for a strength-controlled transform use `stable_audio_25`.

## Local models and a busy machine

Before loading a local model, arioso checks the available memory and the load average and raises `ResourcesBusyError` rather than load into a machine that may freeze. `ARIOSO_MIN_FREE_GB` and `ARIOSO_MAX_LOAD_PER_CPU` change the limits (`0` switches a check off); `compare --min-free-gb` is a separate, additional skip.

## Stems (source separation)

`separate` splits a mix into its parts. By default it runs locally and free, through the fleet’s [denote](https://github.com/thorwhalen/denote) (`pip install 'arioso[stems]'`, which brings torch and torchaudio for denote’s default model, Hybrid Demucs); a platform that can separate does it on its service instead.

```python
stems = arioso.separate("song.mp3")  # vocals + instrumental
stems["vocals"].audio_array, stems["vocals"].sample_rate
stems.save("out/")  # {name: path}

arioso.separate("song.mp3", stems="all")  # every stem the model makes
arioso.separate("song.mp3", stems=["drums", "bass"])  # just these
arioso.separate("song.mp3", backend="roformer")  # another denote backend
arioso.separation_platforms()  # ['denote', 'elevenlabs', 'fal_demucs', 'sunoapi']
```

```python
# Suno: billed on every call (10 credits for vocals + instrumental, 50 for "all", 20 for one
# named instrument); a Suno song is separated by its ids, other audio is uploaded (20 MB max).
stems = arioso.separate(song, platform="sunoapi", stems="all")
stems = arioso.separate(song, platform="sunoapi", stem_name="Piano")
```

`stems` is `"vocals"` (vocals and instrumental, the default), `"all"`, or a list of names from `arioso.STEM_NAMES`. A stem or an option the platform cannot take raises before anything runs or is billed; a stem a paid platform was asked for but did not return (the mix had none) is named in the notes, and the stems paid for are kept. The result, `Stems`, maps each name to an `AudioResult` (a waveform locally, a URL on a hosted platform) and carries `notes` (how `instrumental` was made, the model’s weights licence, stems dropped) and the provider’s answer in `raw`. On the command line: `arioso separate song.mp3 --stems all -o stems/` (the platform’s own options as `-e backend=roformer` or `-e stem_name=Piano`).

The weights licence of denote’s default model is unstated, so its stems are not cleared for commercial use; `backend="roformer"` (vocals and the rest only) has MIT weights. The notes say which applies.

`platform="fal_demucs"` runs Demucs on fal.ai (`FAL_KEY`; billed per second of audio): `arioso.separate("song.mp3", platform="fal_demucs", stems="all")`. `platform="elevenlabs"` uses ElevenLabs’ two- or six-stem separation and returns the files of its ZIP as bytes.

To time backends on your own songs (cold and warm time, peak memory, one process per backend): `arioso compare denote:backend=roformer,denote:backend=demucs_mlx --separate songs/`.

### A folder of songs

```python
arioso.separate_folder(
    "songs/", "stems/", backend="roformer"
)  # stems/voice/, stems/accompaniment/
```

One song at a time, resumable (`stems/separations.jsonl`), at each song’s own sample rate.

## Transcribe (audio to MIDI)

```python
heard = arioso.transcribe("riff.wav")  # pip install 'arioso[transcribe]'; local, free
heard.save("riff.mid")
```

Runs `denote.transcribe` (basic-pitch by default). `heard.events` are the notes. The extra does not resolve on Linux with Python 3.12 or later (basic-pitch’s TensorFlow pin): there, install `basic-pitch` with `--no-deps` beside `onnxruntime` and its other dependencies.

## Extend (continue a piece)

```python
takes = arioso.extend("riff.wav", seconds=20, prompt="add drums")  # local: MusicGen
takes = arioso.extend(song, platform="sunoapi")  # billed: Suno
```

One `Song` per take. On MusicGen (non-commercial weights) the take is the input followed by its continuation, in as many rounds as the model’s 30 s window needs. On `sunoapi` a Suno generation (its `Song` or clip id) is extended and any other audio is uploaded and extended; Suno chooses the length, so `seconds` is refused. `arioso.extension_platforms()` lists what can extend.

## Inpaint (redo one stretch)

```python
takes = arioso.inpaint(
    song,
    start=30,
    end=45,
    platform="sunoapi",
    lyrics="new words",
    full_lyrics="all the words, updated",
)  # billed: Suno
```

`platform` has no default, so nothing is billed unless it is named. `arioso.inpainting_platforms()` lists what can.

## Suno-only endpoints

Methods on the adapter, billed by Suno:

```python
suno = arioso.services.sunoapi.adapter
wav = suno.convert_to_wav(
    song
)  # or task_id=stems.id, audio_id=stems.metadata["stem_ids"]["vocals"]
versions = suno.lyrics("a slow song about rain")  # [{"title", "text"}, ...]
songs = suno.add_vocals(  # sing over an instrumental; add_instrumental is the reverse
    "backing.mp3",
    style="folk",
    title="Rain",
    negative_prompt="metal",
    lyrics="[Verse] ...",
    wait_for_completion=True,
)
richer = suno.boost_style("Pop, Mysterious")  # a fuller style description
songs = suno.mashup(["one.mp3", "two.mp3"], prompt="a party mix of the two")
images = suno.cover_art(songs[0])  # image URLs, once per generation
video = suno.music_video(songs[0])  # an MP4 URL
who = suno.persona(songs[0], name="Lou", description="warm alto, folk")  # a personaId
loops = suno.sounds("vinyl rain", loop=True, tempo=90)
urls = suno.recover_links(songs[0])  # fresh links once the old ones expire
talk = suno.speech(script="Good evening.", tone="calm radio host")
notes = suno.midi(stems_task_id)  # notes of a stem separation
ask = suno.voice_phrase("me.wav", start=0, end=20)  # sing ask["phrase"], record it
mine = suno.voice(ask["task_id"], "phrase.wav", name="Me")  # a voiceId
```

## Seeds: a melody over a drone

To make a generator keep a known melody with no harmony (a Suno upload-cover, MusicGen-melody), give it the melody alone over a drone: a cover keeps its source’s harmony static, so a source with no harmony gives takes that hold the drone. `arioso.seeds` builds that source from a recording or a score (`pip install 'arioso[seeds]'`; separating a voice from a mix goes through `denote`, which also needs `torch` and `torchaudio`).

```python
from arioso.seeds import melody_contour, melody_over_drone
from arioso.analysis import drone_report, melody_match

contour = melody_contour(
    "song.mid"
)  # one MIDI track's skyline, with glides and vibrato
contour = melody_contour(
    "song.mp3"
)  # or a recording: voice separated, f0 tracked, cleaned
seed, sr = melody_over_drone(
    contour.transposed(-3), "C#"
)  # bowed line over a tanpura on C#

drone_report(take, sr, sa="C#").holds()  # does a take hold the drone?
melody_match(take, seed, sr)  # does it keep the tune? (~0.9 vs ~0.45 for another song)
```

Every step is a seam: `audio_contour(..., separator=, f0_tracker=)`, `melody_over_drone(..., drone=, timbre=)`. A low (male) line is lifted by octaves above the drone’s register (`floor_midi`), where it would otherwise fail `drone_report`.

A real tanpura sounds less synthetic than `tanpura()`: pass a recording as `drone=` (or `drone=recorded_drone(y, sr)`). It is retuned to Sa by varispeed (up to `max_shift`, 2 semitones by default) and looped with crossfades. A CC0 one to start from: [“Tanpura in E”](https://freesound.org/s/148850/) on Freesound.

For a source in a generator’s own phrasing, `musicgen_variation(voice, "C#", prompt="slow sarangi", transpose=..., slow=1.2)` runs MusicGen-melody on the voice over the drone, high-passes its take below the drone’s band, and puts the drone back underneath.

## Platforms

19 platforms are included, spanning local models, REST APIs, and SDK-based services:

| Platform                   | Access                                              | Auth                                 | Install                               |
|----------------------------|-----------------------------------------------------|--------------------------------------|---------------------------------------|
| **MusicGen**               | Local (audiocraft/transformers)                     | None                                 | `pip install arioso[musicgen]`        |
| **Stable Audio Open**      | Local (diffusers)                                   | None                                 | `pip install arioso[stable-audio]`    |
| **Harmonai**               | Local (diffusers)                                   | None                                 | `pip install arioso[harmonai]`        |
| **Riffusion**              | Local (diffusers)                                   | None                                 | `pip install arioso[riffusion]`       |
| **Stable Audio 3**         | Local (MLX runtime, Apple Silicon)                  | None                                 | runtime: see below                    |
| **Magenta RealTime 2**     | Local (MLX runtime, Apple Silicon)                  | None                                 | runtime: see below                    |
| **Foundation-1**           | Local (stable-audio-tools, own environment)         | None                                 | built on first use: see below         |
| **ElevenLabs**             | REST API                                            | `ELEVENLABS_API_KEY`                 | `pip install arioso[elevenlabs]`      |
| **Suno** (via sunoapi.org) | REST API                                            | `SUNO_API_KEY`                       | `pip install arioso[sunoapi]`         |
| **Google Lyria 2**         | REST (Vertex AI)                                    | `GOOGLE_CLOUD_PROJECT` + gcloud auth | `pip install arioso[lyria2]`          |
| **Google Lyria RT**        | WebSocket (genai SDK)                               | `GOOGLE_API_KEY`                     | `pip install arioso[lyria-rt]`        |
| **Mubert**                 | REST API                                            | `MUBERT_PAT`                         | `pip install arioso[mubert]`          |
| **Beatoven.ai**            | REST API                                            | `BEATOVEN_API_KEY`                   | `pip install arioso[beatoven]`        |
| **Loudly**                 | REST API                                            | `LOUDLY_API_KEY`                     | `pip install arioso[loudly]`          |
| **Jen**                    | REST API                                            | `JEN_API_KEY`                        | `pip install arioso[jen]`             |
| **YuE**                    | fal.ai (default) / local CLI with `runtime="local"` | `FAL_KEY`                            | `pip install arioso[yue]`             |
| **Stable Audio 2.5**       | fal.ai                                              | `FAL_KEY`                            | `pip install arioso[stable-audio-25]` |
| **ACE-Step**               | fal.ai, or local ACE-Step 1.5 (`runtime="local"`)   | `FAL_KEY` (fal only)                 | `pip install arioso[ace-step]`        |
| **Udio**                   | Unofficial wrapper                                  | `UDIO_AUTH_COOKIE`                   | `pip install arioso[udio]`            |
```python
# See what's available
arioso.list_platforms()
# ['beatoven', 'elevenlabs', 'harmonai', 'jen', 'loudly', 'lyria2', ...]

# Inspect a platform's configuration
arioso.get_platform_info("musicgen")
```

### MusicGen (local, no API key)

Runs on your machine, with one of three libraries:

- **MLX** (Apple Silicon, text prompts): Apple’s port in `ml-explore/mlx-examples`, run in its own environment by a worker. On an M1 Max a 10 s clip of `musicgen-small` takes about 11 s, against 3 to 6 minutes with `transformers` on the GPU. It is used for text takes whenever its runtime is installed:
  ```default
  git init --quiet ~/.local/share/arioso/runtimes/mlx-examples
  git -C ~/.local/share/arioso/runtimes/mlx-examples fetch --quiet --depth 1 https://github.com/ml-explore/mlx-examples 796f5b53cab69a3d48a44233ce21aae889e94a08
  git -C ~/.local/share/arioso/runtimes/mlx-examples checkout --quiet --detach 796f5b53cab69a3d48a44233ce21aae889e94a08
  cd ~/.local/share/arioso/runtimes/mlx-examples/musicgen && uv venv .venv --python 3.12 && uv pip install --python .venv/bin/python -r requirements.txt
  ```

  (or point `$ARIOSO_MLX_EXAMPLES_DIR` at an existing checkout). The checkout is pinned to that commit, the one arioso was measured on: a runtime at another commit is not used for automatic selection (arioso warns and falls back to the next backend), and the error says how to move it. `python -c "from arioso.platforms.musicgen.backends import MlxBackend; print(MlxBackend.runtime().hint())"` prints the commands for the current pin. It runs Meta’s mono text checkpoints (`facebook/musicgen-small`, `-medium`, `-large`); `top_p` is ignored there, and takes past MusicGen’s 30 s context are warned about. Alternating text takes with melody or continuation takes reloads a model at each switch, so batch them by kind.
- **audiocraft**, Meta’s library, when it imports.
- **transformers** otherwise. On Apple Silicon the text checkpoints run on the CPU unless `ARIOSO_TORCH_DEVICE=mps`: on MPS they were slower than the CPU and grew GPU memory with every step. The melody checkpoint keeps MPS.

Melody-following and continuation always use audiocraft or transformers. `ARIOSO_MUSICGEN_BACKEND=mlx|audiocraft|transformers` forces one (`mlx` for text takes only).

```python
song = arioso.generate(
    "chill lofi beats",
    platform="musicgen",
    duration=10,
    temperature=0.8,
    guidance=3.0,
    model="facebook/musicgen-small",  # or medium, large, melody
)
```

### Local models in their own environments (Stable Audio 3, Magenta RealTime 2, ACE-Step 1.5)

Some local models pin library versions (MLX, torch) that cannot share an environment with each other, so arioso runs them in their own: each platform names a runtime directory and the commands that install it, and a missing one raises `RuntimeNotInstalled` with those commands. Runtimes live under `~/.local/share/arioso/runtimes/<name>` unless `$ARIOSO_RUNTIMES_DIR` or the platform’s own variable (`$ARIOSO_SA3_DIR`, `$ARIOSO_MAGENTA_RT_DIR`, `$ARIOSO_ACE_STEP_DIR`, `$ARIOSO_MLX_EXAMPLES_DIR` for MusicGen on MLX) points elsewhere. Magenta RealTime, ACE-Step and MusicGen on MLX keep one worker process alive, so the model loads once per session.

```python
import arioso

# Stable Audio 3 (Stability's MLX build, Apple Silicon): model="sm-music" (default), "sm-sfx" or "medium"
song = arioso.generate(
    "lo-fi hip hop loop, 85 BPM, mellow Rhodes",
    platform="stable_audio_3",
    duration=11.29,
    seed=1,
)

# Magenta RealTime 2 (MLX, Apple Silicon): style from text or from a reference clip
song = arioso.generate("funky drum and bass groove", platform="magenta_rt", duration=10)

# ACE-Step 1.5 run locally (fal.ai stays the default; $ARIOSO_ACE_STEP_RUNTIME=local changes it): explicit BPM and key
song = arioso.generate(
    "acoustic guitar and soft piano",
    platform="ace_step",
    runtime="local",
    bpm=100,
    key="C Major",
    duration=30,
)
```

| platform           | weights licence                                                     | commercial use                  |
|--------------------|---------------------------------------------------------------------|---------------------------------|
| `stable_audio_3`   | Stability AI Community License (+ Gemma terms for its text encoder) | free under US$1M annual revenue |
| `magenta_rt`       | CC-BY-4.0                                                           | yes, with attribution           |
| `ace_step` (local) | MIT                                                                 | yes                             |
| `foundation_1`     | Stability AI Community License                                      | free under US$1M annual revenue |

### Foundation-1 (local loops and one-shots, stable-audio-tools)

[Foundation-1](https://huggingface.co/RoyalCities/Foundation-1) is a Stable Audio Open 1.0 fine-tune for instrument loops and one-shots, prompted with tags: instrument family and sub-family, timbre, notation and FX, then bars, tempo and key (`"Synth Lead, Warm, Arp, Medium Reverb, 8 Bars, 140 BPM, E minor"`; the tag list is in the model card’s `Master_Tag_Reference.md`). The prompt is passed through; `bpm` and `key` are appended as those tags. With a tempo the clip is exactly `bars` bars of 4/4 (`bars=4` or `8`, else the count nearest to `duration`); without one, `duration` is the clip length (at most 20 s). Tags already in the prompt are read (a short key such as `Am` is spelt out; a contradiction with the arguments is an error), and missing ones go in the card’s order. `note="C3"` makes a one-shot at that pitch (`Target Note, C3` appended, 3 s by default). Three checkpoints share one model: `model="foundation-1"` (loops, the default), `"1.2-samples"` (loops and one-shots) and `"1.2-keybeds"` (pitch-consistent one-shots; with `note=` the prompt takes that checkpoint’s single-note form, `Keybed, Timbre Profile, ..., Target Note, C3`).

stable-audio-tools pins its own torch and Python 3.10, so arioso builds an environment for it with `uv` on first use (once, under `~/.local/share/arioso/envs/foundation-1`, or `$ARIOSO_ENVS_DIR`; `$ARIOSO_FOUNDATION_1_ENV` names an existing one instead) from pinned requirements resolved with `--exclude-newer`, and runs the model in one worker process there. Each checkpoint (2.4 GB) and the T5-base text encoder download once to the Hugging Face cache, at pinned revisions, and are read from it without network calls afterwards. On a Mac it needs Apple Silicon (torch 2.7 has no Intel macOS wheels). It runs on CUDA, Apple MPS or the CPU (`device=` to choose). On MPS it samples with plain classifier-free guidance, as Stable Audio Open does: stable-audio-tools’ default adaptive projected guidance computes in float64, which MPS does not support, so it is turned off, and `PYTORCH_ENABLE_MPS_FALLBACK=1` lets any operator MPS lacks run on the CPU.

```python
import arioso

# A 4-bar loop at 100 BPM in A minor (9.6 s)
song = arioso.generate(
    "Rhodes Piano, Warm, Chord Progression, Low Reverb",
    platform="foundation_1",
    bpm=100,
    key="Am",
    bars=4,
    seed=7,
)
song.metadata[
    "prompt_sent"
]  # 'Rhodes Piano, Warm, Chord Progression, Low Reverb, 4 Bars, 100 BPM, A minor'

# A one-shot: no tempo, so duration is the length
song = arioso.generate(
    "Grand Piano, Near, Bright, Hit",
    platform="foundation_1",
    model="1.2-samples",
    duration=3,
)
```

Measured on an M1 Max (64 GB, MPS, the default 100 steps): a 10 s clip takes 70 s once the model is loaded (92 s for the first, loading included), about 7 times real time, and the worker process peaks at 14 GB.

Playable sampler instruments from the keybeds checkpoint: `arioso.keybed.keybed_instrument("Rhodes Piano, Warm", folder)` renders every key from C3 to C5 in chromatic chunks with one seed and writes an SF2, an SFZ and a metadata JSON. Some timbres come back an octave low in part of the register (“Grand Piano, Warm” from B3 to A#4); such notes are left out and their on-pitch neighbours cover them, at most six semitones away (`octave_low="keep"` keeps them), and the metadata says which key covers which.

### ElevenLabs

Needs `ELEVENLABS_API_KEY` environment variable.

```python
song = arioso.generate(
    "dramatic film score",
    platform="elevenlabs",
    duration=60,
    instrumental=True,
    output_format="mp3_44100_128",
)

# With lyrics
song = arioso.generate(
    "pop ballad",
    platform="elevenlabs",
    lyrics="[Verse]\nWalking through the rain\n[Chorus]\nI found my way home",
    title="Coming Home",
)
```

### Suno (via sunoapi.org)

Needs `SUNO_API_KEY` environment variable.

```python
songs = arioso.generate_many(
    "summer reggae vibes",
    platform="sunoapi",
    genre="reggae, tropical",
    instrumental=True,
)
# Suno returns 2 songs per call
for song in songs:
    print(song.title, song.audio_url)
```

## Parameters

All platforms share a common vocabulary of parameter names. Use any that the platform supports — unsupported ones are warned about and ignored.

```python
song = arioso.generate(
    "ambient soundscape",  # prompt (required)
    platform="musicgen",
    duration=15,  # seconds
    temperature=1.2,  # sampling randomness
    top_k=250,  # top-k sampling
    guidance=3.0,  # classifier-free guidance
    seed=42,  # reproducibility
)
```

The full set of unified parameter names (42):

| Parameter       | Type   | Description                         |
|-----------------|--------|-------------------------------------|
| `prompt`        | str    | Text description of desired music   |
| `duration`      | float  | Output length in seconds            |
| `lyrics`        | str    | Custom lyrics text                  |
| `instrumental`  | bool   | Force instrumental-only output      |
| `genre`         | str    | Genre tag or category               |
| `title`         | str    | Song title                          |
| `model`         | str    | Model version or variant            |
| `seed`          | int    | Random seed for reproducibility     |
| `guidance`      | float  | Classifier-free guidance scale      |
| `temperature`   | float  | Sampling randomness                 |
| `top_k`         | int    | Top-k sampling parameter            |
| `top_p`         | float  | Top-p (nucleus) sampling            |
| `bpm`           | int    | Beats per minute                    |
| `key`           | str    | Musical key (e.g. “C major”)        |
| `energy`        | float  | Energy/intensity level 0-1          |
| `output_format` | str    | Desired output format               |
| …               |        | See `arioso.AFFORDANCES` for all 40 |

Each platform maps these to its native parameter names automatically. For example, `instrumental=True` becomes `make_instrumental=True` for Suno and `force_instrumental=True` for ElevenLabs.

### Parameter schemas (for forms, agents and validators)

`arioso.param_schema(platform)` returns the parameters a platform accepts as JSON Schema: each one’s type, bounds or choices, a title and a description. Unified names are marked `"x-arioso": {"group": "common"}`; parameters only that platform has (Suno’s `weirdness`, `style_weight`, `vocal_gender`, …) are marked `"extra"`. A front end can render the common part once and reveal a platform’s extras when it is selected.

```python
schema = arioso.param_schema("sunoapi")
schema["properties"][
    "audio_input_strength"
]  # {'type': 'number', 'minimum': 0, 'maximum': 1, 'title': 'Audio Influence', ...}
schema["x-arioso"]["extra"]  # ['weirdness', 'style_weight', 'vocal_gender', 'variety']
arioso.common_params(["sunoapi", "elevenlabs"])  # the names both accept
```

From a shell: `arioso schema sunoapi`.

## Output

Every call returns a `Song` object:

```python
song = arioso.generate("jazz piano", platform="musicgen")

song.status  # 'complete'
song.platform  # 'musicgen'
song.title  # ''
song.metadata  # {'model': 'facebook/musicgen-small', ...}

# Audio is in song.audio (an AudioResult)
song.audio.audio_array  # numpy array (local models)
song.audio.audio_bytes  # raw bytes (REST APIs)
song.audio.audio_url  # URL string (Suno)
song.audio.sample_rate  # e.g. 32000
song.audio.format  # 'wav', 'mp3', etc.

# Shortcuts
song.audio_array  # same as song.audio.audio_array
song.audio_bytes  # same as song.audio.audio_bytes
song.sample_rate  # same as song.audio.sample_rate
```

Use `generate_many()` when you want all results (some platforms return multiple):

```python
songs = arioso.generate_many("pop song", platform="sunoapi")
# Returns list[Song]
```

## Adding a new platform

Arioso uses a plugin architecture. Each platform is a subfolder under `arioso/platforms/` with two files:

```default
arioso/platforms/myplatform/
    __init__.py
    config.py        # required: declares PLATFORM_CONFIG
    adapter.py       # optional: custom generation logic
```

### Minimal example (REST API)

For a REST API, you may only need `config.py`:

```python
# arioso/platforms/myplatform/config.py

PLATFORM_CONFIG = {
    "name": "myplatform",
    "display_name": "My Platform",
    "website": "https://myplatform.com",
    "tier": "simple",
    "access_type": "rest_api",
    "auth": {
        "type": "bearer_token",
        "env_var": "MYPLATFORM_API_KEY",
    },
    "param_map": {
        "prompt": {"native_name": "text", "required": True},
        "duration": {"native_name": "length_seconds"},
    },
    "supported_affordances": ["prompt", "duration"],
    "on_unsupported_param": "warn",
    "output": {
        "default_format": "mp3",
        "sample_rate": 44100,
        "returns": "bytes",
    },
    "api": {
        "base_url": "https://api.myplatform.com",
        "generate_endpoint": {"method": "post", "path": "/v1/generate"},
    },
}
```

The platform is auto-discovered on the next `arioso.list_platforms()` call.

### Custom adapter (Python library)

For platforms that are Python libraries rather than REST APIs, add an `adapter.py`:

```python
# arioso/platforms/myplatform/adapter.py

from arioso.base import Song, AudioResult


class Adapter:
    def __init__(self, config):
        self.config = config

    def generate(self, prompt, *, duration=10, **kwargs):
        # Your generation logic here
        from some_library import generate_audio

        audio = generate_audio(prompt, length=duration)

        return Song(
            audio=AudioResult(audio_array=audio, sample_rate=44100, format="wav"),
            platform="myplatform",
            status="complete",
        )
```

### Manual registration

Third-party packages can register platforms at runtime:

```python
from arioso.registry import register_platform

register_platform("custom", my_config_dict, my_adapter_instance)
```

## Platforms Without Public APIs

The following platforms were considered during the design of arioso’s unified parameter vocabulary and affordance system, but do not have public APIs (nor a reliable third-party API wrapper). They are listed here for completeness.

| Platform       | Website                                  | What It Does                                                                                           | Affordances Considered                 |
|----------------|------------------------------------------|--------------------------------------------------------------------------------------------------------|----------------------------------------|
| **AIVA**       | [aiva.ai](https://aiva.ai)               | Orchestral AI composition. Desktop/web DAW with 250+ style presets, direct BPM/key/instrument control. | genre, bpm, key, instruments, duration |
| **ACE Studio** | [acestudio.ai](https://acestudio.ai)     | AI vocal synthesis DAW plugin. 140+ voice models for singing voice generation.                         | voice_id, lyrics, instruments          |
| **Boomy**      | [boomy.com](https://boomy.com)           | AI song creation with Auto Vocal and streaming platform distribution. Enterprise-only API.             | prompt, voice_id, instrumental         |
| **Soundraw**   | [soundraw.io](https://soundraw.io)       | AI music generation for content creators. Enterprise B2B API only ($11/mo consumer web app).           | genre, duration, energy                |
| **CassetteAI** | [cassetteai.com](https://cassetteai.com) | Prompt-based music generation. Web-only, no known API.                                                 | prompt, duration                       |
| **Musicfy**    | [musicfy.lol](https://musicfy.lol)       | AI music generation with voice cloning and pitch shifting. Web-only, no known API.                     | prompt, voice_id, pitch_shift          |

## Research & Background

Arioso’s design is informed by extensive research into the AI music generation landscape. Two reference documents in [`misc/docs/`](misc/docs/) provide the full background:

### Platform comparison and API landscape

[**AI Music Generation Tools: A Unified API Reference for 21 Platforms**](misc/docs/AI%20music%20generation%20tools%20-%20a%20unified%20API%20reference%20for%2021%20platforms.md) maps the full union of capabilities across every tool we investigated. Highlights:

- [General characteristics comparison](misc/docs/AI%20music%20generation%20tools%20-%20a%20unified%20API%20reference%20for%2021%20platforms.md#1-general-characteristics-comparison) — pricing, API availability, max length, sample rate, vocal support, and quality tier for 18 tools
- [Documentation and integration links](misc/docs/AI%20music%20generation%20tools%20-%20a%20unified%20API%20reference%20for%2021%20platforms.md#2-documentation-and-integration-links) — docs URLs, OpenAPI specs, Python/JS SDKs, and MCP servers per platform
- [Feature affordance matrix](misc/docs/AI%20music%20generation%20tools%20-%20a%20unified%20API%20reference%20for%2021%20platforms.md#3-feature-affordance-matrix) — which platforms support text prompts, negative prompts, lyrics, audio conditioning, melody conditioning, duration, BPM, key, genre tags, energy, instruments, and more
- [Unified affordance mapping](misc/docs/AI%20music%20generation%20tools%20-%20a%20unified%20API%20reference%20for%2021%20platforms.md#4-unified-affordance-mapping-for-fa%C3%A7ade-design) — the 40 common parameter names that arioso exposes, with native parameter names per platform
- [Complete API parameter catalogs](misc/docs/AI%20music%20generation%20tools%20-%20a%20unified%20API%20reference%20for%2021%20platforms.md#5-complete-api-parameter-catalogs-for-key-tools) — full endpoint and parameter documentation for Suno, ElevenLabs, MusicGen, Lyria RealTime, Stable Audio Open, and YuE

### Prompt engineering across platforms

[**Prompt Engineering for Music AI Generation: A Resource Guide**](misc/docs/Prompt%20Engineering%20for%20Music%20AI%20Generation%20--%20A%20Resource%20Guide.md) compiles 78 resources (papers, datasets, tools, taxonomies, and guides) covering how to write effective prompts for text-to-music systems. Key sections:

- [Papers on prompt engineering techniques](misc/docs/Prompt%20Engineering%20for%20Music%20AI%20Generation%20--%20A%20Resource%20Guide.md#a-papers-directly-addressing-prompt-engineering-for-music-generation) — chain-of-thought prompting, prompt tuning, user studies, and structured prompting strategies
- [Model architecture and text encoders](misc/docs/Prompt%20Engineering%20for%20Music%20AI%20Generation%20--%20A%20Resource%20Guide.md#b-model-architecture-papers-revealing-how-text-prompts-are-processed) — how T5, CLAP, FLAN-T5, and MuLan encoders determine which prompt styles work best
- [Text-audio alignment models](misc/docs/Prompt%20Engineering%20for%20Music%20AI%20Generation%20--%20A%20Resource%20Guide.md#c-text-audio-alignment-models-defining-the-prompt-embedding-space) — CLAP, MuLan, LAION-CLAP, and how they shape the vocabulary space
- [CFG and parameter interactions](misc/docs/Prompt%20Engineering%20for%20Music%20AI%20Generation%20--%20A%20Resource%20Guide.md#d-how-numerical-parameters-interact-with-text-prompts) — how guidance scale, temperature, and other parameters interact with text prompts
- [Captioning datasets defining vocabulary](misc/docs/Prompt%20Engineering%20for%20Music%20AI%20Generation%20--%20A%20Resource%20Guide.md#e-music-captioning-datasets-defining-the-vocabulary-space) — MusicCaps, LP-MusicCaps, MusicBench, and 11 other datasets that trained these models
- [Vocabulary and taxonomy resources](misc/docs/Prompt%20Engineering%20for%20Music%20AI%20Generation%20--%20A%20Resource%20Guide.md#f-vocabulary-taxonomy-and-terminology-resources) — AudioSet ontology, Music Ontology, Cyanite AI taxonomy
- [Platform-specific prompt guides](misc/docs/Prompt%20Engineering%20for%20Music%20AI%20Generation%20--%20A%20Resource%20Guide.md#i-platform-specific-prompt-guides-and-prompt-builder-tools) — official and community guides for Stable Audio, Udio, Lyria, Suno, ElevenLabs, and more

### Beyond generation: stems, MIDI, extend, inpaint

[**Music-AI capabilities across providers**](misc/docs/research/general/music-api-capabilities-across-providers.md) (2026-12) checks stem separation, audio-to-MIDI, extend, cover, replace-section, add vocals or accompaniment, lyrics and the rest across hosted providers and local models, with prices and sources, and says which become arioso verbs. [**sunoapi.org endpoints vs arioso**](misc/docs/research/general/sunoapi-endpoint-inventory.md) lists all 40 Suno endpoints against what the adapter wraps.

Each platform also has a `<PLATFORM>_REFERENCE.md` in its directory under `arioso/platforms/` with platform-specific prompt engineering guidance, API details, and links to further reading.

## Architecture

```default
arioso/
    __init__.py          # Facade: generate(), list_platforms()
    base.py              # Song, AudioResult, AFFORDANCES (42 unified params)
    registry.py          # Auto-discovery, lazy loading, manual registration
    translation.py       # Parameter renaming & coercion (common -> native)
    _util.py             # Auth helpers, HTTP session factory

    platforms/
        _base_adapter.py   # BaseRestAdapter (shared REST infrastructure)
        musicgen/          # Local inference via audiocraft/transformers
        stable_audio/      # Local inference via diffusers
        harmonai/          # Unconditional generation via Dance Diffusion
        riffusion/         # Spectrogram-based via diffusers
        elevenlabs/        # REST with OpenAPI spec via ho
        sunoapi/           # REST via sunoapi.org
        lyria2/            # Google Vertex AI REST
        lyria_rt/          # Google Lyria RealTime WebSocket
        mubert/            # Mubert REST API
        beatoven/          # Beatoven.ai REST API
        loudly/            # Loudly REST API
        jen/               # Jen REST API
        yue/               # YuE via fal.ai or local CLI
        stable_audio_25/   # Stable Audio 2.5 via fal.ai (audio-to-audio with strength)
        ace_step/          # ACE-Step via fal.ai (tags -> music, audio remix)
        udio/              # Udio via unofficial wrapper
```

Key design choices:

- **Zero required dependencies.** The core package imports nothing outside stdlib. Platform dependencies are lazy-imported when you first call `generate()`.
- **Config-driven plugins.** Each platform declares a `PLATFORM_CONFIG` dict with parameter mappings, auth scheme, endpoints, and output format. Adding a platform is mostly configuration.
- **Automatic parameter translation.** The translation layer renames unified affordance names to native platform names and applies type coercions (e.g. `duration` seconds to `music_length_ms` milliseconds for ElevenLabs) for platforms served by the config-generated REST adapter. A platform with its own `adapter.py` takes unified names directly, on every path (`arioso.generate` and `arioso.services.<platform>.generate` alike).
- **Leverages existing libraries.** Uses [ho](https://github.com/i2mint/ho) for OpenAPI-to-Python-function generation, [i2](https://github.com/i2mint/i2) for signature manipulation and function wrapping.


# api.html.md

# API reference

| [`arioso`](_autosummary/arioso.html.md#module-arioso)   | Arioso - Unified facade for AI music generation platforms.   |
|-------------------------------------------------------------------------|--------------------------------------------------------------|


# _autosummary/arioso.html.md

# arioso

Arioso - Unified facade for AI music generation platforms.

Usage:

```default
import arioso

# Generate with the default platform (musicgen)
song = arioso.generate("upbeat jazz piano", duration=10)

# Generate with a specific platform
song = arioso.generate("epic orchestral", platform="elevenlabs", duration=30)

# List available platforms
arioso.list_platforms()  # ['musicgen', 'sunoapi', 'elevenlabs', ...]

# Get platform config
arioso.get_platform_info("musicgen")

# Every platform with its access type and weights licence
arioso.platform_table()

# The parameters a platform accepts, as JSON Schema (common + its extras)
arioso.param_schema("sunoapi")

# Split a mix into stems: free and local by default, or on a platform that can
stems = arioso.separate("song.mp3")                   # vocals + instrumental
stems = arioso.separate(song, platform="sunoapi", stems="all")  # paid, up to 12
stems.save("out/")
arioso.separation_platforms()  # ['denote', 'elevenlabs', 'fal_demucs', 'sunoapi']

# Cover every song in a folder (lyrics kept, takes saved, resumable)
arioso.cover_folder("~/songs", "~/covers", platform="sunoapi")

# Rich platform access via services
s = arioso.services.sunoapi
s.generate("jazz piano", duration=30)       # unified names
s.native_generate("jazz", genre="jazz")     # native names
s.upload_file("/path/to/audio.mp3")         # platform-specific

# Cross-platform slices
arioso.generators["sunoapi"]("jazz")
arioso.generators.sunoapi("jazz")
```

### Module Attributes

| [`AUDIO_INPUT_AFFORDANCES`](_autosummary/arioso.html.md#arioso.AUDIO_INPUT_AFFORDANCES)   | Affordances that carry caller-supplied *input* audio (used by [`enhance()`](_autosummary/arioso.html.md#arioso.enhance)).   |
|----------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------|
| [`PLATFORM_TABLE_FIELDS`](_autosummary/arioso.html.md#arioso.PLATFORM_TABLE_FIELDS)     | The config fields [`platform_table()`](_autosummary/arioso.html.md#arioso.platform_table) reports, in column order.                |

### Functions

| [`balance`](_autosummary/arioso.html.md#arioso.balance)(platform)                                 | The credits left on `platform`'s account, or `None` when that platform cannot say.   |
|----------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------|
| [`check_status`](_autosummary/arioso.html.md#arioso.check_status)(song)                                | Check the current status of a pending Song and return updated Songs.                 |
| [`enhance`](_autosummary/arioso.html.md#arioso.enhance)(audio[, prompt, platform, strength, as_]) | Transform existing audio into AI-enhanced audio (pipeline stage 3->4).               |
| [`fetch_audio`](_autosummary/arioso.html.md#arioso.fetch_audio)(song)                                 | Download the audio bytes for a Song that has an audio_url.                           |
| [`generate`](_autosummary/arioso.html.md#arioso.generate)(prompt, \*[, platform])                  | Generate music using the specified platform.                                         |
| [`generate_many`](_autosummary/arioso.html.md#arioso.generate_many)(prompt, \*[, platform])             | Generate music, returning all results (some platforms return multiple).              |
| [`get_platform_info`](_autosummary/arioso.html.md#arioso.get_platform_info)(name)                           | Get configuration info for a platform.                                               |
| [`list_platforms`](_autosummary/arioso.html.md#arioso.list_platforms)()                                  | Return names of all available platforms.                                             |
| [`platform_table`](_autosummary/arioso.html.md#arioso.platform_table)(\*[, fields])                      | One row per platform: its access type, weights licence and commercial use.           |
| [`supports_audio_input`](_autosummary/arioso.html.md#arioso.supports_audio_input)(platform)                    | Whether *platform* can condition on caller-supplied input audio.                     |

### arioso.AUDIO_INPUT_AFFORDANCES *= ('audio_input', 'melody', 'reference_audio')*

Affordances that carry caller-supplied *input* audio (used by [`enhance()`](_autosummary/arioso.html.md#arioso.enhance)).
Distinct from the clip-extension affordance `continue_from`, which extends
a track rather than conditioning on one (a prior generation’s id/URL on
hosted platforms, the audio itself on musicgen).

### arioso.PLATFORM_TABLE_FIELDS *= ('name', 'access_type', 'weights_license', 'commercial_use')*

The config fields [`platform_table()`](_autosummary/arioso.html.md#arioso.platform_table) reports, in column order.

### arioso.balance(platform)

The credits left on `platform`’s account, or `None` when that platform cannot say.

arioso has no cost gate: the caller owns it. Read the balance before and after a call to
see what the call cost (`sunoapi` today; a platform answers by having a `credits()`
method on its adapter). A network or auth failure raises, so `None` always means
“this platform has no balance to read”, never “unknown right now”.

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### arioso.check_status(song)

Check the current status of a pending Song and return updated Songs.

For platforms that use async/callback-based generation (like sunoapi),
this polls the platform’s status endpoint to get the latest state,
including audio URLs once generation is complete.

* **Parameters:**
  **song** ([`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)) – A Song object (typically with status=’pending’).
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)]
* **Returns:**
  List of updated Song objects with current status and audio URLs.

Example:

```default
songs = arioso.generate_many("reggae", platform="sunoapi", ...)
# ... wait a bit ...
updated = arioso.check_status(songs[0])
if updated[0].status == "complete":
    print(updated[0].audio_url)
```

### arioso.enhance(audio, prompt='', `*`, platform='stable_audio', strength=None, as_='auto', \*\*kwargs)

Transform existing audio into AI-enhanced audio (pipeline stage 3->4).

Progressive-disclosure sugar over [`generate()`](_autosummary/arioso.html.md#arioso.generate): routes *audio* into the
platform’s audio-conditioning affordance and generates. This is the entry
point for the “rendered MIDI audio -> AI-enhanced audio” step.

* **Parameters:**
  * **audio** – The input audio to transform – a [`Song`](_autosummary/arioso.base.html.md#arioso.base.Song),
    [`AudioResult`](_autosummary/arioso.base.html.md#arioso.base.AudioResult), `bytes`, a file path, an
    `(array, sample_rate)` pair, or a NumPy waveform (normalized by
    `arioso._audio.to_audio_ref`).
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Optional text guiding the transformation.
  * **platform** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – An audio-capable platform (default `'stable_audio'`); verify
    with [`supports_audio_input()`](_autosummary/arioso.html.md#arioso.supports_audio_input).
  * **strength** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – How much the input audio influences the output (0-1: 0 leaves it
    to the prompt, 1 follows the audio closely), where the platform
    supports it. The direction is the same on every platform. (Note: `stable_audio` via diffusers has no
    strength knob and will warn if one is passed.)
  * **as_** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Which affordance to route *audio* into – `'auto'` (default; picks
    `audio_input` > `melody` > `reference_audio`) or an explicit
    affordance name from [`AUDIO_INPUT_AFFORDANCES`](_autosummary/arioso.html.md#arioso.AUDIO_INPUT_AFFORDANCES).
  * **\*\*kwargs** – Further unified affordance parameters (duration, seed, …).
* **Return type:**
  [`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)
* **Returns:**
  A [`Song`](_autosummary/arioso.base.html.md#arioso.base.Song) with the enhanced audio.

Example:

```default
rendered = ...  # a Song from a score2audio render
better = arioso.enhance(rendered, "warm analog studio band")
```

### arioso.fetch_audio(song)

Download the audio bytes for a Song that has an audio_url.

* **Parameters:**
  **song** ([`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)) – A Song with a populated audio_url (status=’complete’).
* **Return type:**
  [`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)
* **Returns:**
  A new Song with audio_bytes populated.

Example:

```default
updated = arioso.check_status(song)
if updated[0].status == "complete":
    song_with_audio = arioso.fetch_audio(updated[0])
    # song_with_audio.audio_bytes is now the raw MP3 data
```

### arioso.generate(prompt, `*`, platform='musicgen', \*\*kwargs)

Generate music using the specified platform.

* **Parameters:**
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Text description of desired music.
  * **platform** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Name of the generation platform (default: ‘musicgen’).
  * **\*\*kwargs** – Parameters using unified affordance names.
    See `arioso.base.AFFORDANCES` for the full list.
* **Return type:**
  [`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)
* **Returns:**
  A Song object containing the generated audio and metadata.

Example:

```default
song = generate("upbeat jazz piano", platform="musicgen", duration=10)
```

### arioso.generate_many(prompt, `*`, platform='musicgen', \*\*kwargs)

Generate music, returning all results (some platforms return multiple).

Same interface as [`generate()`](_autosummary/arioso.html.md#arioso.generate) but always returns a list.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)]

### arioso.get_platform_info(name)

Get configuration info for a platform.

* **Parameters:**
  **name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Platform identifier.
* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)
* **Returns:**
  The platform’s PLATFORM_CONFIG dict.

### arioso.list_platforms()

Return names of all available platforms.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### arioso.platform_table(`*`, fields=('name', 'access_type', 'weights_license', 'commercial_use'))

One row per platform: its access type, weights licence and commercial use.

Reads the platforms’ configs only, so no adapter (and no optional dependency)
is loaded. `commercial_use` is one of `COMMERCIAL_USE_VALUES`.

* **Parameters:**
  **fields** – The config keys each row carries (a missing key reads `None`).
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]
* **Returns:**
  A list of dicts, one per platform, keyed by `fields`.

Example:

```default
free = [r["name"] for r in arioso.platform_table() if r["commercial_use"] == "yes"]
```

### arioso.supports_audio_input(platform)

Whether *platform* can condition on caller-supplied input audio.

Returns True if the platform declares any of
[`AUDIO_INPUT_AFFORDANCES`](_autosummary/arioso.html.md#arioso.AUDIO_INPUT_AFFORDANCES) (`audio_input` / `melody` /
`reference_audio`) in its config’s `supported_affordances`.

Example:

```default
arioso.supports_audio_input("stable_audio")  # True
arioso.supports_audio_input("mubert")        # False
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### Modules

| [`base`](_autosummary/arioso.base.html.md#module-arioso.base)                   | Core types and constants for arioso.                                                        |
|--------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------|
| [`cli`](_autosummary/arioso.cli.html.md#module-arioso.cli)                     | The functions behind the `arioso` command line.                                             |
| [`closeness`](_autosummary/arioso.closeness.html.md#module-arioso.closeness)         | Is a take a cover of its source? Lyric recall when there are words, melody rank otherwise.  |
| [`compare`](_autosummary/arioso.compare.html.md#module-arioso.compare)             | Compare platforms on the same prompts: time, memory and objective checks, as records.       |
| [`cover`](_autosummary/arioso.cover.html.md#module-arioso.cover)                 | Cover every song in a folder: lyrics, one cover call per song, every take saved, resumable. |
| [`extension`](_autosummary/arioso.extension.html.md#module-arioso.extension)         | `arioso.extend`: continue a piece of music past its end.                                    |
| [`inpainting`](_autosummary/arioso.inpainting.html.md#module-arioso.inpainting)       | `arioso.inpaint`: redo one stretch of a piece of music and keep the rest.                   |
| [`named_prompts`](_autosummary/arioso.named_prompts.html.md#module-arioso.named_prompts) | Named prompts: a ledger of (name, prompt_text) pairs organized by category.                 |
| [`platforms`](_autosummary/arioso.platforms.html.md#module-arioso.platforms)         | Platform packages for arioso.                                                               |
| [`registry`](_autosummary/arioso.registry.html.md#module-arioso.registry)           | Platform registry with auto-discovery and lazy loading.                                     |
| [`schema`](_autosummary/arioso.schema.html.md#module-arioso.schema)               | Machine-readable parameter schemas: what each platform accepts, as JSON Schema.             |
| [`separation`](_autosummary/arioso.separation.html.md#module-arioso.separation)       | Stem separation: split a mix into its parts (vocals, instrumental, drums, bass, ...).       |
| [`services`](_autosummary/arioso.services.html.md#arioso.services)                  | Lazy mapping of platform names to `ServiceHandle` objects.                                  |
| [`stem_folder`](_autosummary/arioso.stem_folder.html.md#module-arioso.stem_folder)     | Split every song of a folder into stem folders: one song at a time, resumable.              |
| [`tools`](_autosummary/arioso.tools.html.md#module-arioso.tools)                 | High-level tools for common arioso workflows (submit, poll, download).                      |
| [`transcription`](_autosummary/arioso.transcription.html.md#module-arioso.transcription) | `arioso.transcribe`: audio to MIDI, locally through `denote.transcribe`.                    |
| [`translation`](_autosummary/arioso.translation.html.md#module-arioso.translation)     | Parameter translation layer.                                                                |


# _autosummary/arioso.base.html.md

# arioso.base

Core types and constants for arioso.

Defines the unified output types (Song, AudioResult) and the canonical
set of affordance names that all platform adapters map to.

### Module Attributes

| [`COMMERCIAL_USE_VALUES`](_autosummary/arioso.base.html.md#arioso.base.COMMERCIAL_USE_VALUES)   | What a platform's `commercial_use` config field may say, about using its output commercially: the weights' licence allows it (`"yes"`), forbids it (`"no"`), allows it under conditions such as a revenue cap or use restrictions (`"conditional"`), the weights are not public and the hosted service's own terms decide (`"provider terms"`), or the terms are not settled: the licence is unstated, disputed or withdrawn, or the training-data chain is doubtful (`"unclear"`).   |
|--------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|

### Classes

| [`Affordance`](_autosummary/arioso.base.html.md#arioso.base.Affordance)(name, type, description[, ...])      | Descriptor for a unified parameter affordance.           |
|--------------------------------------------------------------------------------------------------|----------------------------------------------------------|
| [`AudioResult`](_autosummary/arioso.base.html.md#arioso.base.AudioResult)([audio_bytes, audio_url, ...])      | Unified audio output from any music generation platform. |
| [`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)([id, title, status, audio, metadata, ...]) | A generated song with its metadata and audio data.       |

### Exceptions

| [`CatalogMatchError`](_autosummary/arioso.base.html.md#arioso.base.CatalogMatchError)(message, \*[, task_id, code])   | A platform refused the input audio because it matches a catalogued recording.   |
|----------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------|
| [`ResourcesBusyError`](_autosummary/arioso.base.html.md#arioso.base.ResourcesBusyError)                                | A local model was not loaded: the machine is short of memory or already busy.   |

### *class* arioso.base.Affordance(name, type, description, default=None, minimum=None, maximum=None, title='', multiline=False)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Descriptor for a unified parameter affordance.

#### name

Canonical parameter name used at the facade level.

* **Type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### type

Expected Python type.

* **Type:**
  [`type`](_autosummary/arioso.base.html.md#arioso.base.Affordance.type)

#### description

Human-readable description.

* **Type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### default

Default value (None means no default / required).

* **Type:**
  [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)

#### minimum

Smallest meaningful value, for bounded numbers (None: unbounded).

* **Type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]

#### maximum

Largest meaningful value, for bounded numbers (None: unbounded).

* **Type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]

#### title

Short display name (empty: derived from `name`). A platform’s
`param_map` entry may give its own (Suno calls
`audio_input_strength` “Audio Influence”).

* **Type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### multiline

The value is free text whose line breaks matter (lyrics, a
description), so a form must offer a multi-line field and keep its
newlines. Emitted as the `x-arioso.multiline` schema hint for every
platform; a `param_map` entry may still override it.

* **Type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### *class* arioso.base.AudioResult(audio_bytes=None, audio_url='', audio_array=None, sample_rate=0, format='', duration_seconds=0.0)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Unified audio output from any music generation platform.

Exactly one of audio_bytes, audio_url, or audio_array will typically
be populated by the platform adapter. Conversion between forms can
be done on demand by the caller.

#### audio_bytes

Raw audio file bytes (MP3, WAV, etc.).

* **Type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes)]

#### audio_url

URL to download the audio file.

* **Type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### audio_array

Numpy array of audio samples.

* **Type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

#### sample_rate

Sample rate in Hz (e.g. 44100, 32000).

* **Type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

#### format

Audio format string (e.g. “mp3”, “wav”, “pcm”).

* **Type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### duration_seconds

Duration of the audio in seconds.

* **Type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)

### arioso.base.COMMERCIAL_USE_VALUES *= ('yes', 'no', 'conditional', 'unclear', 'provider terms')*

What a platform’s `commercial_use` config field may say, about using its
output commercially: the weights’ licence allows it (`"yes"`), forbids it
(`"no"`), allows it under conditions such as a revenue cap or use
restrictions (`"conditional"`), the weights are not public and the
hosted service’s own terms decide (`"provider terms"`), or the terms are
not settled: the licence is unstated, disputed or withdrawn, or the
training-data chain is doubtful (`"unclear"`). Obligations on
redistributing the weights themselves (LGPL, attribution) belong in
`weights_license`, not here. denote’s backends use the same values.

### *exception* arioso.base.CatalogMatchError(message, `*`, task_id=None, code=None)

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

A platform refused the input audio because it matches a catalogued recording.

This is a policy refusal (copyright filter), not a transient failure: callers
that retry or regenerate in a loop should treat it as final.

#### task_id

The provider task id of the refused generation, if known.

#### code

The provider’s error code (e.g. `413`), if given.

### *exception* arioso.base.ResourcesBusyError

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

A local model was not loaded: the machine is short of memory or already busy.

### *class* arioso.base.Song(id='', title='', status='pending', audio=AudioResult(), metadata=dict(), platform='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A generated song with its metadata and audio data.

#### id

Provider-specific identifier for the song.

* **Type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### title

Song title (may be auto-generated by the platform).

* **Type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### status

Generation status: pending, generating, complete, error.

* **Type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### audio

The audio output.

* **Type:**
  [`AudioResult`](_autosummary/arioso.base.html.md#arioso.base.AudioResult)

#### metadata

Provider-specific metadata dict.

* **Type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

#### platform

Name of the platform that generated this song.

* **Type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### *property* audio_array *: [Optional](https://docs.python.org/3/library/typing.html#typing.Optional)[[Any](https://docs.python.org/3/library/typing.html#typing.Any)]*

Shortcut to audio.audio_array.

#### *property* audio_bytes *: [Optional](https://docs.python.org/3/library/typing.html#typing.Optional)[[bytes](https://docs.python.org/3/builtins/stdtypes.html#bytes)]*

Shortcut to audio.audio_bytes.

#### *property* audio_url *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Shortcut to audio.audio_url.

#### *property* error_message *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Extract error message from metadata, if any.

#### *property* is_error *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Check if this Song represents an error response.

#### *property* sample_rate *: [int](https://docs.python.org/3/builtins/functions.html#int)*

Shortcut to audio.sample_rate.


# _autosummary/arioso.cli.html.md

# arioso.cli

The functions behind the `arioso` command line.

Plain functions with no CLI library in sight: `arioso.__main__` projects
[`commands`](_autosummary/arioso.cli.html.md#arioso.cli.commands) onto a parser with `cw`. Each returns what the command prints.

### Module Attributes

| [`commands`](_autosummary/arioso.cli.html.md#arioso.cli.commands)   | The commands of the `arioso` command line (the SSOT its parser is built from).   |
|-------------------------------------------------------------|----------------------------------------------------------------------------------|

### Functions

| [`compare`](_autosummary/arioso.cli.html.md#arioso.cli.compare)(contenders, \*[, prompts, duration, ...])   | Render the same prompts with several platforms; time, measure and check each take.   |
|------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------|
| [`generate`](_autosummary/arioso.cli.html.md#arioso.cli.generate)(prompt, \*[, platform, duration, ...])     | Generate music from a text prompt and write it to a file.                            |
| [`platforms`](_autosummary/arioso.cli.html.md#arioso.cli.platforms)()                                         | List the platforms with their access type, weights licence and commercial use.       |
| [`schema`](_autosummary/arioso.cli.html.md#arioso.cli.schema)(platform, \*[, indent])                      | Print the JSON Schema of the parameters a platform accepts.                          |
| [`separate`](_autosummary/arioso.cli.html.md#arioso.cli.separate)(audio, \*[, platform, stems, ...])         | Split a mix into stems and write one file per stem.                                  |
| [`suno_songs`](_autosummary/arioso.cli.html.md#arioso.cli.suno_songs)(\*[, download, dest, tasks_dir, ...])    | List your Suno songs, and download their audio.                                      |

### arioso.cli.commands *= {'compare': <function compare>, 'generate': <function generate>, 'platforms': <function platforms>, 'schema': <function schema>, 'separate': <function separate>, 'suno-songs': <function suno_songs>}*

The commands of the `arioso` command line (the SSOT its parser is built from).

### arioso.cli.compare(contenders, `*`, prompts=None, duration=10.0, seed=0, out_dir='arioso_compare', warmup=2.0, allow_hosted=False, min_free_gb=None, timeout=None, preload=None, no_page=False, separate=None)

Render the same prompts with several platforms; time, measure and check each take.

Each contender runs in its own process, one after the other, with one progress line per
take on stderr. Takes go to `<out_dir>/<run>/<contender>/`, one JSON line per take to
`<out_dir>/results.jsonl`.

* **Parameters:**
  * **contenders** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Comma-separated platforms, each optionally with options:
    `stable_audio_3,magenta_rt,ace_step:runtime=local`.
  * **prompts** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – A JSON file holding a list of prompts (`text`, and optionally `id`,
    `bpm`, `key`, `melody`, `duration`); default: three built-in prompts.
  * **duration** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Seconds asked of each take.
  * **seed** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Random seed, on platforms that take one.
  * **out_dir** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Where takes, records and the page go.
  * **warmup** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Seconds generated once per contender before the timed takes (0: none).
  * **allow_hosted** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Allow platforms that call a paid hosted service.
  * **min_free_gb** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Skip a contender when less memory than this is available.
  * **timeout** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Seconds a contender may run before it is killed (with its workers).
  * **preload** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Comma-separated modules (`module` or `module:function`) that
    register third-party platforms.
  * **no_page** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Do not write `<out_dir>/<run>/index.html` (a page of players).
  * **separate** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – A song or a folder of songs: compare separation backends on them
    instead (contenders such as `denote:backend=roformer`).
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]
* **Returns:**
  A summary table, one line per contender, then the paths written.
* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – When every take failed (the command exits 1).

### arioso.cli.generate(prompt, `*`, platform='musicgen', duration=None, output='out.wav', model=None, seed=None)

Generate music from a text prompt and write it to a file.

* **Parameters:**
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Text description of the music.
  * **platform** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The platform to generate with (see `arioso platforms`).
  * **duration** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Length in seconds (default: the platform’s own).
  * **output** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Where to write the audio. A waveform is written as WAV and
    encoded audio from a hosted platform keeps its own format; either
    way the suffix follows the format.
  * **model** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The platform’s model or checkpoint, when it offers a choice.
  * **seed** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Random seed, on platforms that take one.
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
* **Returns:**
  The path written.

### arioso.cli.platforms()

List the platforms with their access type, weights licence and commercial use.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]
* **Returns:**
  The table’s lines, a header first.

### arioso.cli.schema(platform, `*`, indent=2)

Print the JSON Schema of the parameters a platform accepts.

Common parameters (shared names across platforms) are marked
`"x-arioso": {"group": "common"}`; the platform’s own extras `"extra"`.
A web form, an agent tool or a validator can be generated from it.

* **Parameters:**
  * **platform** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The platform (see `arioso platforms`).
  * **indent** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – JSON indentation (0: one line).
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
* **Returns:**
  The schema as JSON.

### arioso.cli.separate(audio, `*`, platform='denote', stems='vocals', output='stems', extra='')

Split a mix into stems and write one file per stem.

* **Parameters:**
  * **audio** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The mix: a file path (or a URL, on a hosted platform).
  * **platform** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `denote` (local and free, the default) or a platform that can
    separate (`sunoapi`, `fal_demucs`, `elevenlabs`: billed on every call).
  * **stems** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `vocals` (vocals + instrumental), `all`, or comma-separated names
    (`drums,bass`).
  * **output** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The folder to write into; each stem is `<stem>.<format>`.
  * **extra** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The platform’s own options, `key=value` pairs separated by commas
    (values read as JSON when they parse, else as text): `backend=roformer`
    on denote, `stem_name=Piano` on sunoapi. An option the platform does not
    take is refused.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]
* **Returns:**
  The paths written, then the notes (as `# note`).

### arioso.cli.suno_songs(`*`, download=False, dest=None, tasks_dir=None, offline=False)

List your Suno songs, and download their audio.

The list comes from the tasks arioso recorded (the provider has no history
endpoint). Querying them uses no credits.

* **Parameters:**
  * **download** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Also save each song’s audio and description.
  * **dest** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Where to save (default: the arioso app data folder, `suno_songs`).
  * **tasks_dir** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Another task-record folder (default: the local one).
  * **offline** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Use the records only, without querying the provider.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]
* **Returns:**
  One line per song, or the download counts.


# _autosummary/arioso.closeness.html.md

# arioso.closeness

Is a take a cover of its source? Lyric recall when there are words, melody rank otherwise.

Measured on the 2026-11-10 folder job (arioso#69, #81): six Suno upload-cover takes of three
home-recorded children’s songs, scored against those three sources and three unrelated songs
by the same family. `arioso.analysis.melody_match()` alone cannot answer “is this take a
cover of that song”: a take’s score against its own source (0.57 to 0.71 on the mix) sits
inside the range of its scores against unrelated songs (up to 0.66), so no fixed threshold
separates them. Two signals did:

- **lyric recall** (the source’s words found, in order, in the take’s words): 0.60 to 0.94
  against the true source, at most 0.15 against any other, for every take with words;
- **melody rank**: for the instrumental takes, the true source had the highest
  `melody_match` of all six songs on the mix (by 0.05 to 0.11), though not in absolute terms.

So [`cover_closeness()`](_autosummary/arioso.closeness.html.md#arioso.closeness.cover_closeness) reports both and gives a verdict from the one that applies: the
words when the source and the take both have them, else the melody’s rank among
`references` (other songs: the rest of the folder serves), else no verdict (“unclear”).

```pycon
>>> lyric_recall("stinky poo where are you", "oh stinky poo stinky poo where are you now")
1.0
>>> lyric_recall("stinky poo where are you", "climbing up the mountain")
0.0
>>> lyric_recall("", "anything") is None
True
```

### Module Attributes

| [`MIN_WORDS`](_autosummary/arioso.closeness.html.md#arioso.closeness.MIN_WORDS)       | The fewest words a side must have for its lyric recall to count.                                        |
|------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------|
| [`LYRIC_COVER`](_autosummary/arioso.closeness.html.md#arioso.closeness.LYRIC_COVER)     | the take sings the source's words (true pairs measured 0.60-0.94).                                      |
| [`LYRIC_UNRELATED`](_autosummary/arioso.closeness.html.md#arioso.closeness.LYRIC_UNRELATED) | not the source's song (others measured <= 0.15).                                                        |
| [`DFLT_SR`](_autosummary/arioso.closeness.html.md#arioso.closeness.DFLT_SR)         | The rate audio is read at for the melody comparison.                                                    |
| [`AUTO`](_autosummary/arioso.closeness.html.md#arioso.closeness.AUTO)            | [`arioso.cover.vocal_lyrics()`](_autosummary/arioso.cover.html.md#arioso.cover.vocal_lyrics). |

### Functions

| [`cover_closeness`](_autosummary/arioso.closeness.html.md#arioso.closeness.cover_closeness)(source, takes, \*[, ...])   | How close each take is to `source`, and whether it is a cover of it.                        |
|----------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------|
| [`lyric_recall`](_autosummary/arioso.closeness.html.md#arioso.closeness.lyric_recall)(source_text, take_text)        | The share of the source's words the take sings, in order (`None` when the source has none). |
| [`words`](_autosummary/arioso.closeness.html.md#arioso.closeness.words)(text)                                 | The words of `text`, lowercased.                                                            |

### arioso.closeness.AUTO *= 'auto'*

[`arioso.cover.vocal_lyrics()`](_autosummary/arioso.cover.html.md#arioso.cover.vocal_lyrics).

* **Type:**
  `transcribe`’s default

### arioso.closeness.DFLT_SR *= 22050*

The rate audio is read at for the melody comparison.

### arioso.closeness.LYRIC_COVER *= 0.4*

the take sings the source’s words (true pairs measured 0.60-0.94).

* **Type:**
  Lyric recall at or above this

### arioso.closeness.LYRIC_UNRELATED *= 0.25*

not the source’s song (others measured <= 0.15).

* **Type:**
  Lyric recall at or below this, with words on both sides

### arioso.closeness.MIN_WORDS *= 12*

The fewest words a side must have for its lyric recall to count.

### arioso.closeness.cover_closeness(source, takes, `*`, references=(), transcribe='auto', source_text=None, melody=None, load=None, min_words=12)

How close each take is to `source`, and whether it is a cover of it.

Matches `cover_folder`’s `assess` keyword: `(source_path, take_paths) -> dict`;
give it references with `functools.partial(cover_closeness, references=[...])`.

* **Parameters:**
  * **source** – The source song’s audio file.
  * **takes** ([`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)) – The takes’ audio files.
  * **references** ([`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)) – Other songs’ audio files, for the melody’s rank (the source itself, if
    listed, is skipped). Without them a take with no words gets no verdict.
  * **transcribe** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`None`](https://docs.python.org/3/builtins/constants.html#None)]) – `(path) -> text`; the default is [`arioso.cover.vocal_lyrics()`](_autosummary/arioso.cover.html.md#arioso.cover.vocal_lyrics)
    (the vocal stem, transcribed: `pip install arioso[cover]`); `None` skips
    the words.
  * **source_text** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – The source’s words, when already known (it is then not transcribed).
  * **melody** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)]) – `(take, source, sr) -> float`, default `arioso.analysis.melody_match()`.
  * **load** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)]) – `(path) -> mono array` at `DFLT_SR`; default `librosa.load`.
  * **min_words** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – The fewest words each side needs for the words to decide.
* **Returns:**
  name, “source_words”: n, “references”: [names], “takes”: {name:
  {“lyric_recall”, “take_words”, “melody”, “melody_rank”, “verdict”, “why”}}}\`\`.
* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### arioso.closeness.lyric_recall(source_text, take_text)

The share of the source’s words the take sings, in order (`None` when the source has none).

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]

### arioso.closeness.words(text)

The words of `text`, lowercased.

```pycon
>>> words("Stinky poo, where ARE you? Don't go!")
['stinky', 'poo', 'where', 'are', 'you', "don't", 'go']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)


# _autosummary/arioso.compare.html.md

# arioso.compare

Compare platforms on the same prompts: time, memory and objective checks, as records.

Choosing a local model is a measurement. [`compare()`](_autosummary/arioso.compare.html.md#arioso.compare.compare) renders every prompt with every
contender and yields one flat record per take: wall time (model load plus warm-up, then per
take), real-time factor, peak memory, and objective checks of the audio (detected tempo
against the BPM asked for, estimated key against the key asked for, clipping, level):

```default
import arioso.compare as ac

records = list(ac.compare(["stable_audio_3", "magenta_rt", "ace_step:runtime=local"]))
ac.compare_page(records, "arioso_compare/index.html")
```

or, from the shell:

```default
arioso compare stable_audio_3,magenta_rt,ace_step:runtime=local --prompts prompts.json
```

The records are the single source of truth: they are appended to `<out_dir>/results.jsonl`
as they come, the command prints a summary of them, and [`compare_page()`](_autosummary/arioso.compare.html.md#arioso.compare.compare_page) renders them as a
page of players. Each contender runs in a fresh child process (see [`in_child_process()`](_autosummary/arioso.compare.html.md#arioso.compare.in_child_process)),
one after the other, so only one model is in memory at a time and each one’s peak memory is
its own.

A **contender** is a platform plus the options it is called with, written
`platform[:key=value[:key=value...]]` (values are read as JSON when they parse, so
`num_steps=8` is an int): `ace_step:runtime=local`, `musicgen:model=facebook/musicgen-small`.

A **prompt** is a dict: `text` (required), `id`, and optionally `bpm`, `key` (`"C
major"`), `melody` (an audio file, passed to platforms that take a melody) and
`duration`. [`DFLT_PROMPTS`](_autosummary/arioso.compare.html.md#arioso.compare.DFLT_PROMPTS) is a small set covering a groove, an accompaniment and a
loop.

Hosted platforms cost money per call, so [`compare()`](_autosummary/arioso.compare.html.md#arioso.compare.compare) refuses them unless
`allow_hosted=True` ([`is_hosted()`](_autosummary/arioso.compare.html.md#arioso.compare.is_hosted) says which those are).

Seams, all keyword arguments: `runner` (how one contender is run and measured:
[`in_child_process()`](_autosummary/arioso.compare.html.md#arioso.compare.in_child_process) or [`in_this_process()`](_autosummary/arioso.compare.html.md#arioso.compare.in_this_process)), `scorer` (audio to a dict of checks:
[`objective_checks()`](_autosummary/arioso.compare.html.md#arioso.compare.objective_checks)), and `min_free_gb` (refuse to start a contender when the machine
has less memory available than that).

### Module Attributes

| [`DFLT_PROMPTS`](_autosummary/arioso.compare.html.md#arioso.compare.DFLT_PROMPTS)       | a groove at a tempo, an accompaniment in a key, a loop.                                 |
|---------------------------------------------------------------------|-----------------------------------------------------------------------------------------|
| [`LOCAL_PLATFORM`](_autosummary/arioso.compare.html.md#arioso.compare.LOCAL_PLATFORM)     | `arioso.separation.LOCAL_PLATFORM`, repeated to keep this import light.                 |
| [`DFLT_WARMUP`](_autosummary/arioso.compare.html.md#arioso.compare.DFLT_WARMUP)        | Seconds of audio generated once before the timed takes, so load is not counted in them. |
| [`LOCAL_ACCESS_TYPES`](_autosummary/arioso.compare.html.md#arioso.compare.LOCAL_ACCESS_TYPES) | The `access_type` values of platforms that run on this machine.                         |

### Functions

| [`compare`](_autosummary/arioso.compare.html.md#arioso.compare.compare)(contenders[, prompts, duration, ...])   | Render every prompt with every contender; yield one record per take.                                                  |
|--------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------|
| [`compare_page`](_autosummary/arioso.compare.html.md#arioso.compare.compare_page)(records[, path, title, prompts])   | Write a self-contained HTML page: a summary table, then each prompt's takes as players.                               |
| [`in_child_process`](_autosummary/arioso.compare.html.md#arioso.compare.in_child_process)(contender, prompts, \*, ...)   | Run `contender` in a fresh `python -m arioso.compare` process (the default runner).                                   |
| [`in_this_process`](_autosummary/arioso.compare.html.md#arioso.compare.in_this_process)(contender, prompts, \*, ...)    | Run `contender` on `prompts` here; one record per prompt, audio under `out_dir`.                                      |
| [`is_hosted`](_autosummary/arioso.compare.html.md#arioso.compare.is_hosted)(contender)                            | Whether a contender may call a hosted (paid, per call) service rather than a local model.                             |
| [`key_agreement`](_autosummary/arioso.compare.html.md#arioso.compare.key_agreement)(detected, asked)                  | `"exact"`, `"relative"` (C major vs A minor), `"other"`, or `None` if unparsable.                                     |
| [`load_mixes`](_autosummary/arioso.compare.html.md#arioso.compare.load_mixes)(source)                              | The songs a separation comparison runs on, as prompts.                                                                |
| [`load_prompts`](_autosummary/arioso.compare.html.md#arioso.compare.load_prompts)([source])                          | Prompts from a JSON file (a list of dicts), a list, or [`DFLT_PROMPTS`](_autosummary/arioso.compare.html.md#arioso.compare.DFLT_PROMPTS). |
| [`objective_checks`](_autosummary/arioso.compare.html.md#arioso.compare.objective_checks)(y, sr, prompt)                 | Checks a listener would otherwise make by ear: level, clipping, tempo, key.                                           |
| [`parse_contenders`](_autosummary/arioso.compare.html.md#arioso.compare.parse_contenders)(specs)                         | Contenders from a comma-separated string or an iterable of specs.                                                     |
| [`read_records`](_autosummary/arioso.compare.html.md#arioso.compare.read_records)([out_dir])                         | The records in `<out_dir>/results.jsonl`, keeping the latest per (contender, prompt).                                 |
| [`summarize`](_autosummary/arioso.compare.html.md#arioso.compare.summarize)(records)                              | One row per contender: takes, failures, median RTF, load, peak memory, check rates.                                   |
| [`summary_lines`](_autosummary/arioso.compare.html.md#arioso.compare.summary_lines)(records)                          | [`summarize()`](_autosummary/arioso.compare.html.md#arioso.compare.summarize) as aligned text lines, a header first.                   |
| [`tempo_error`](_autosummary/arioso.compare.html.md#arioso.compare.tempo_error)(detected, asked)                    | Relative tempo error, forgiving the half/double-time slips beat trackers make.                                        |

### Classes

| [`Contender`](_autosummary/arioso.compare.html.md#arioso.compare.Contender)(platform[, options, label])   | A platform and the options it is called with; `label` names it in records.   |
|------------------------------------------------------------------------------------------|------------------------------------------------------------------------------|

### *class* arioso.compare.Contender(platform, options=dict(), label='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A platform and the options it is called with; `label` names it in records.

#### *classmethod* parse(spec)

`"ace_step:runtime=local:num_steps=8"` -> `Contender("ace_step", {...})`.

```pycon
>>> Contender.parse("ace_step:runtime=local:num_steps=8").options
{'runtime': 'local', 'num_steps': 8}
```

* **Return type:**
  [`Contender`](_autosummary/arioso.compare.html.md#arioso.compare.Contender)

### arioso.compare.DFLT_PROMPTS *= ({'bpm': 100, 'id': 'groove100', 'text': 'funky drum and bass groove at 100 BPM, tight hi-hats, punchy kick, warm electric bass, steady pocket, instrumental'}, {'bpm': 100, 'id': 'accomp', 'key': 'C major', 'text': 'gentle acoustic guitar and soft piano accompaniment, 100 BPM, C major, warm and simple, instrumental'}, {'bpm': 85, 'id': 'loop85', 'text': '4-bar lo-fi hip hop loop, 85 BPM, mellow Rhodes chords, dusty drums, vinyl crackle, seamless loop, instrumental'})*

a groove at a tempo, an accompaniment in a key, a loop.

* **Type:**
  Prompts covering three common asks

### arioso.compare.DFLT_WARMUP *= 2.0*

Seconds of audio generated once before the timed takes, so load is not counted in them.

### arioso.compare.LOCAL_ACCESS_TYPES *= frozenset({'local_runtime', 'python_lib'})*

The `access_type` values of platforms that run on this machine.

### arioso.compare.LOCAL_PLATFORM *= 'denote'*

`arioso.separation.LOCAL_PLATFORM`, repeated to keep this import light.

### arioso.compare.compare(contenders, prompts=None, \*, duration=10.0, seed=0, out_dir='arioso_compare', warmup=2.0, runner=None, scorer=<function objective_checks>, allow_hosted=False, min_free_gb=None, preload=(), timeout=None, run_id=None, task='generate')

Render every prompt with every contender; yield one record per take.

* **Parameters:**
  * **contenders** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Iterable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Contender`](_autosummary/arioso.compare.html.md#arioso.compare.Contender)]) – Platform specs (`"ace_step:runtime=local"`, see [`Contender`](_autosummary/arioso.compare.html.md#arioso.compare.Contender)),
    comma-separated or as an iterable.
  * **prompts** – A JSON file, a list of prompt dicts, or `None` for [`DFLT_PROMPTS`](_autosummary/arioso.compare.html.md#arioso.compare.DFLT_PROMPTS).
  * **duration** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Seconds asked of each take (a prompt’s own `duration` wins).
  * **seed** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`int`](https://docs.python.org/3/builtins/functions.html#int)]) – Passed to platforms that take one (`None`: don’t).
  * **out_dir** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`PathLike`](https://docs.python.org/3/library/os.html#os.PathLike)) – Takes go to `<out_dir>/<run_id>/<contender>/<prompt id>.wav`; records
    are appended to `<out_dir>/results.jsonl` (one file for every run).
  * **warmup** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]) – Seconds generated once per contender before the timed takes (`0`/`None`:
    no warm-up, so the first take’s time includes loading the model).
  * **runner** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis), [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]]]) – Runs one contender: [`in_child_process()`](_autosummary/arioso.compare.html.md#arioso.compare.in_child_process) (`None`, the default) or
    [`in_this_process()`](_autosummary/arioso.compare.html.md#arioso.compare.in_this_process), or any callable with their signature.
  * **scorer** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`Any`](https://docs.python.org/3/library/typing.html#typing.Any), [`int`](https://docs.python.org/3/builtins/functions.html#int), [`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)], [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]]) – `(audio, sample_rate, prompt) -> dict` merged into each record; `None`
    for no checks.
  * **allow_hosted** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Allow contenders that call paid hosted services ([`is_hosted()`](_autosummary/arioso.compare.html.md#arioso.compare.is_hosted)).
  * **min_free_gb** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]) – When the machine has less memory available than this before a
    contender starts, record that contender as an error instead of running it.
  * **preload** ([`Iterable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – Modules (`"module"` or `"module:function"`) that make third-party
    platforms known, run here before anything is checked and passed to a runner
    that takes `preload` (the child process runs them too).
  * **timeout** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]) – Seconds a contender may run before it is killed with every process it
    started, passed to a runner that takes `timeout` (the default one does).
    (A runner that names `last_take_at` is told when the last local take ended.)
  * **run_id** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – Names this run in its records and its folder (default: the start time).
  * **task** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `"generate"` (default), or `"separate"`: the contenders are
    local separation backends (`"denote:backend=roformer"`; hosted
    separators bill every call and answer with URLs, so they are refused), `prompts` names the
    songs (a file, a folder or a list, see [`load_mixes()`](_autosummary/arioso.compare.html.md#arioso.compare.load_mixes)), and each record
    is one song’s vocal stem. The warm-up then separates the first song, so
    `load_s` is the cold time (model load included) and `gen_s` the warm one.
* **Yields:**
  *Flat dicts* – `contender`, `platform`, `options`, `prompt`, timings
  (`load_s`, `gen_s`, `rtf`), memory (`peak_memory_gb`,
  `workers_peak_memory_gb`, `available_memory_gb`), `path`, the scorer’s
  checks, `error` when a take failed, and the machine.
* **Return type:**
  [*Iterator*](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[*dict*](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### arioso.compare.compare_page(records, path=PosixPath('arioso_compare/index.html'), `*`, title='Music generation compared', prompts=None)

Write a self-contained HTML page: a summary table, then each prompt’s takes as players.

Audio is linked relative to the page, so keep the page beside the takes (the default
`<out_dir>/index.html`) and publish the folder.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### arioso.compare.in_child_process(contender, prompts, `*`, duration, seed, out_dir, warmup, python=None, preload=(), timeout=None, last_take_at=None)

Run `contender` in a fresh `python -m arioso.compare` process (the default runner).

A fresh process per contender frees the previous model’s memory before the next loads,
and makes the process’s lifetime peak memory that contender’s own. `python` is the
interpreter (default: this one); `preload` names what the child runs first, to make
third-party platforms known: `"module"` is imported, `"module:function"` is imported
and `function()` called. The child’s output goes to `<out_dir>/<contender>/child.log`.
The child writes each take’s record as soon as it is made, so a child killed after
`timeout` seconds (with every process it started) or exiting non-zero still returns
the takes it finished, each marked with `child_exit`; prompts it never reached get an
`error`. Processes the child started are killed when it ends, however it ends; on
Windows only when it is killed (thorwhalen/ps#25). `last_take_at` is as in
[`in_this_process()`](_autosummary/arioso.compare.html.md#arioso.compare.in_this_process), which the child runs.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### arioso.compare.in_this_process(contender, prompts, `*`, duration, seed, out_dir, warmup, on_record=None, last_take_at=None)

Run `contender` on `prompts` here; one record per prompt, audio under `out_dir`.

A take that fails becomes a record with an `error` (the others still run); a contender
that fails its warm-up makes every record an error. `peak_memory_gb` is this process’s
lifetime peak, so run each contender in a fresh process ([`in_child_process()`](_autosummary/arioso.compare.html.md#arioso.compare.in_child_process)) to
attribute it; `workers_peak_memory_gb` is the peak of the processes it started (a local
runtime’s worker, or one process per take), sampled while it ran (see
`PeakSampler`; here its exit-time floor also covers children of
earlier contenders run in this process). `on_record` is called with each take’s record
as soon as it is made, before the memory figures are added at the end.
`last_take_at` is when an earlier local contender’s take ended (`time.time()`), so
that this one is not refused for the load average that take left.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### arioso.compare.is_hosted(contender)

Whether a contender may call a hosted (paid, per call) service rather than a local model.

Errs on the side of caution. Local means: `access_type` is `python_lib` or
`local_runtime` (a missing one is the translation layer’s `rest_api`), the terms are
not the provider’s, no credential is taken (even an optional one: `yue`’s default
runtime is fal.ai), and no fal model is declared. Anything else is hosted,
unless the contender asks for `runtime="local"` *and* the platform declares a local
runtime (`ace_step`). On any other platform the option changes nothing here (`yue`
takes it, but declares no local runtime, so it still counts as hosted).

```pycon
>>> is_hosted("elevenlabs"), is_hosted("stable_audio_3"), is_hosted("ace_step:runtime=local")
(True, False, False)
>>> is_hosted("elevenlabs:runtime=local")
True
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### arioso.compare.key_agreement(detected, asked)

`"exact"`, `"relative"` (C major vs A minor), `"other"`, or `None` if unparsable.

```pycon
>>> key_agreement("A minor", "C major"), key_agreement("c major", "C Major")
('relative', 'exact')
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### arioso.compare.load_mixes(source)

The songs a separation comparison runs on, as prompts.

`source` is an audio file, a folder of them, or a list of paths; each becomes
`{"id": stem, "text": file name, "mix": absolute path}`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### arioso.compare.load_prompts(source=None)

Prompts from a JSON file (a list of dicts), a list, or [`DFLT_PROMPTS`](_autosummary/arioso.compare.html.md#arioso.compare.DFLT_PROMPTS).

A `melody` path in a file is read relative to that file. Prompts without an `id`
get `p0`, `p1`…

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### arioso.compare.objective_checks(y, sr, prompt)

Checks a listener would otherwise make by ear: level, clipping, tempo, key.

Level and clipping need numpy only. Tempo comes from `denote.get_beats` and key from
`denote.get_key` when `denote` provides them; a check that cannot run goes into
`checks_skipped` (check name to reason) instead of failing the take.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### arioso.compare.parse_contenders(specs)

Contenders from a comma-separated string or an iterable of specs.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Contender`](_autosummary/arioso.compare.html.md#arioso.compare.Contender)]

### arioso.compare.read_records(out_dir='arioso_compare')

The records in `<out_dir>/results.jsonl`, keeping the latest per (contender, prompt).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### arioso.compare.summarize(records)

One row per contender: takes, failures, median RTF, load, peak memory, check rates.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### arioso.compare.summary_lines(records)

[`summarize()`](_autosummary/arioso.compare.html.md#arioso.compare.summarize) as aligned text lines, a header first.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### arioso.compare.tempo_error(detected, asked)

Relative tempo error, forgiving the half/double-time slips beat trackers make.

```pycon
>>> tempo_error(50, 100), tempo_error(110, 100)
(0.0, 0.1)
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]


# _autosummary/arioso.cover.html.md

# arioso.cover

Cover every song in a folder: lyrics, one cover call per song, every take saved, resumable.

[`cover_folder()`](_autosummary/arioso.cover.html.md#arioso.cover.cover_folder) is the loop around one-song `generate(audio_input=...)` that a folder
job needs. Per source file it:

1. skips the song when the folder’s manifest already records it as done or refused;
2. reuses the cover task the manifest recorded for it, when a run stopped between
   submitting and saving (so a crash or a re-run never pays twice), or else
3. transcribes its lyrics (`transcribe`, default [`vocal_lyrics()`](_autosummary/arioso.cover.html.md#arioso.cover.vocal_lyrics): the vocal stem
   from `denote.separate`, transcribed by `scribed`; only for a platform that takes
   lyrics), so the cover keeps the words; no words heard makes it instrumental; and
   submits one cover, recording the task id in the manifest before waiting for it;
4. waits for it and saves every take as `<stem> (<platform> N).<ext>` in `dst`, and
   checks them against the source when asked (`assess`, e.g.
   [`arioso.closeness.cover_closeness()`](_autosummary/arioso.closeness.html.md#arioso.closeness.cover_closeness));
5. records the outcome in the manifest (`dst/covers.jsonl`, JSON lines, the last line
   of a song wins): `done`, `refused` (a [`CatalogMatchError`](_autosummary/arioso.base.html.md#arioso.base.CatalogMatchError),
   final) or `error` (tried again on the next run: by reusing its task once, then by
   submitting anew).

```pycon
>>> from arioso.base import AudioResult, Song
>>> import tempfile, pathlib
>>> src, dst = pathlib.Path(tempfile.mkdtemp()), pathlib.Path(tempfile.mkdtemp())
>>> _ = (src / "Lullaby.wav").write_bytes(b"RIFF")
>>> def fake(prompt, **kw):  # a platform that answers at once, with two takes
...     return [Song(id=f"t{i}", status="complete", platform="fake",
...                  audio=AudioResult(audio_bytes=b"ID3", format="mp3")) for i in (1, 2)]
>>> [r["outcome"] for r in cover_folder(src, dst, platform="fake", generate=fake,
...                                     transcribe=lambda p: "hush now")]
['done']
>>> sorted(p.name for p in dst.iterdir())
['Lullaby (fake 1).mp3', 'Lullaby (fake 2).mp3', 'covers.jsonl']
>>> cover_folder(src, dst, platform="fake", generate=fake, transcribe=None)  # resumed
[]
```

### Module Attributes

| [`AUDIO_EXTENSIONS`](_autosummary/arioso.cover.html.md#arioso.cover.AUDIO_EXTENSIONS)   | The audio files [`cover_folder()`](_autosummary/arioso.cover.html.md#arioso.cover.cover_folder) picks up from the source folder.   |
|---------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------|
| [`DFLT_MANIFEST`](_autosummary/arioso.cover.html.md#arioso.cover.DFLT_MANIFEST)      | The manifest's file name, inside the target folder.                                                                |
| [`FINAL_OUTCOMES`](_autosummary/arioso.cover.html.md#arioso.cover.FINAL_OUTCOMES)     | Outcomes that end a song's job; `error` is tried again on the next run.                                            |
| [`DFLT_STRENGTH`](_autosummary/arioso.cover.html.md#arioso.cover.DFLT_STRENGTH)      | a folder cover is meant to keep each song (the #69 run used 0.9).                                                  |
| [`DFLT_POLL_INTERVAL`](_autosummary/arioso.cover.html.md#arioso.cover.DFLT_POLL_INTERVAL) | seconds between status checks, and the most to wait.                                                               |
| [`DFLT_TIMEOUT`](_autosummary/arioso.cover.html.md#arioso.cover.DFLT_TIMEOUT)       | seconds between status checks, and the most to wait.                                                               |
| [`AUTO`](_autosummary/arioso.cover.html.md#arioso.cover.AUTO)               | [`vocal_lyrics()`](_autosummary/arioso.cover.html.md#arioso.cover.vocal_lyrics) when the platform takes lyrics, else none.         |

### Functions

| [`cover_folder`](_autosummary/arioso.cover.html.md#arioso.cover.cover_folder)(src, dst, \*[, platform, ...])     | Cover every audio file in `src` with `platform`, takes saved in `dst`.          |
|--------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------|
| [`cover_params`](_autosummary/arioso.cover.html.md#arioso.cover.cover_params)(path, \*, lyrics, style, strength) | The cover call's keyword arguments for one song (unified names).                |
| [`read_manifest`](_autosummary/arioso.cover.html.md#arioso.cover.read_manifest)(path)                             | The last record of each song in a manifest (JSON lines), by source file name.   |
| [`save_takes`](_autosummary/arioso.cover.html.md#arioso.cover.save_takes)(songs, folder, stem, \*, platform)   | Write each take as `<stem> (<platform> N).<ext>`; returns their file names.     |
| [`vocal_lyrics`](_autosummary/arioso.cover.html.md#arioso.cover.vocal_lyrics)(path, \*[, separate, transcribe])  | The words sung in `path`: its vocal stem (`denote.separate`), transcribed.      |
| [`wait_for_songs`](_autosummary/arioso.cover.html.md#arioso.cover.wait_for_songs)(songs, \*[, poll_interval, ...]) | `songs` once all complete, polled with `check` (default `arioso.check_status`). |

### arioso.cover.AUDIO_EXTENSIONS *= ('.wav', '.mp3', '.m4a', '.aac', '.flac', '.ogg', '.aiff', '.aif')*

The audio files [`cover_folder()`](_autosummary/arioso.cover.html.md#arioso.cover.cover_folder) picks up from the source folder.

### arioso.cover.AUTO *= 'auto'*

[`vocal_lyrics()`](_autosummary/arioso.cover.html.md#arioso.cover.vocal_lyrics) when the platform takes lyrics, else none.

* **Type:**
  `transcribe`’s default

### arioso.cover.DFLT_MANIFEST *= 'covers.jsonl'*

The manifest’s file name, inside the target folder.

### arioso.cover.DFLT_POLL_INTERVAL *= 15.0*

seconds between status checks, and the most to wait.

* **Type:**
  Waiting for a hosted cover

### arioso.cover.DFLT_STRENGTH *= 0.9*

a
folder cover is meant to keep each song (the #69 run used 0.9).

* **Type:**
  How much the source shapes the cover. Higher than `tools.DFLT_AUDIO_WEIGHT` (0.5)

### arioso.cover.DFLT_TIMEOUT *= 1200.0*

seconds between status checks, and the most to wait.

* **Type:**
  Waiting for a hosted cover

### arioso.cover.FINAL_OUTCOMES *= ('done', 'refused')*

Outcomes that end a song’s job; `error` is tried again on the next run.

### arioso.cover.cover_folder(src, dst, \*, platform='sunoapi', audio_input_strength=0.9, transcribe='auto', style=None, only=None, params=<function cover_params>, generate=None, wait=<function wait_for_songs>, manifest='covers.jsonl', extensions=('.wav', '.mp3', '.m4a', '.aac', '.flac', '.ogg', '.aiff', '.aif'), assess=None, \*\*generate_kwargs)

Cover every audio file in `src` with `platform`, takes saved in `dst`.

Returns the records written this run (one per song attempted; songs the manifest
already holds as done or refused are skipped). See the module docstring.

* **Parameters:**
  * **src** – The folder of source songs (files with one of `extensions`).
  * **dst** – The folder for the takes and the manifest (created if missing).
  * **platform** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – An arioso platform that takes `audio_input`.
  * **audio_input_strength** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – How much the source shapes the cover, 0-1.
  * **transcribe** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`None`](https://docs.python.org/3/builtins/constants.html#None)]) – `(path) -> lyrics`; `""` makes the cover instrumental, `None`
    sends no lyrics. The default uses [`vocal_lyrics()`](_autosummary/arioso.cover.html.md#arioso.cover.vocal_lyrics) when `platform`
    takes lyrics, and none otherwise.
  * **style** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable), [`None`](https://docs.python.org/3/builtins/constants.html#None)]) – The style for every song, or `(path) -> style`; `None` sends none.
  * **only** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]) – Source stems to cover (default every file).
  * **params** ([`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)) – `(path, *, lyrics, style, strength) -> kwargs` for the cover call
    (default [`cover_params()`](_autosummary/arioso.cover.html.md#arioso.cover.cover_params)); parameters `platform` does not take are
    dropped.
  * **generate** ([`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)) – `(prompt, **kwargs) -> list[Song]`; default `arioso.generate_many`.
  * **wait** ([`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)) – `(songs) -> songs`, all complete (default [`wait_for_songs()`](_autosummary/arioso.cover.html.md#arioso.cover.wait_for_songs)).
  * **manifest** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The manifest’s name in `dst`.
  * **assess** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)]) – `(source_path, take_paths) -> dict`, run on each song’s saved takes and
    kept in its record as `assessment` (e.g.
    `functools.partial(arioso.closeness.cover_closeness, references=<the other
    sources>)`); a failure is recorded as `assessment_error` and does not undo
    the takes.
  * **\*\*generate_kwargs** – Passed to every cover call (`model`, `vocal_gender`, …).
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

### arioso.cover.cover_params(path, `*`, lyrics, style, strength)

The cover call’s keyword arguments for one song (unified names).

`lyrics=""` (no words heard) asks for an instrumental; `None` sends nothing.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### arioso.cover.read_manifest(path)

The last record of each song in a manifest (JSON lines), by source file name.

A line that does not parse (a run killed mid-write) is skipped.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### arioso.cover.save_takes(songs, folder, stem, `*`, platform)

Write each take as `<stem> (<platform> N).<ext>`; returns their file names.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

### arioso.cover.vocal_lyrics(path, `*`, separate=None, transcribe=None, \*\*transcribe_kwargs)

The words sung in `path`: its vocal stem (`denote.separate`), transcribed.

One line per transcript segment; `""` when no words are heard. `separate` and
`transcribe` default to `denote.separate` and `scribed.transcribe` (both
imported only here; `pip install arioso[cover]`); `transcribe_kwargs` go to the
transcriber (`backend`, `model`, `language`, …).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### arioso.cover.wait_for_songs(songs, `*`, poll_interval=15.0, timeout=1200.0, check=None, late_take_grace=60.0)

`songs` once all complete, polled with `check` (default `arioso.check_status`).

Songs already complete (a local platform) come back at once. Raises `TimeoutError`
past `timeout` (unless every take listed is complete: those are then returned
with a warning), and `RuntimeError` on a song in error. When the platform does not
say whether another take will come, it gets `late_take_grace` seconds more.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)


# _autosummary/arioso.extension.html.md

# arioso.extension

`arioso.extend`: continue a piece of music past its end.

One verb over every platform that can continue audio:

```default
import arioso

takes = arioso.extend("riff.wav", seconds=20, prompt="with drums")  # local: MusicGen
takes = arioso.extend(song, platform="sunoapi")                     # paid: Suno
```

`platform="musicgen"` (the default) continues the audio itself, locally (MusicGen’s
weights are licensed for non-commercial use). Any other platform extends only if its
config declares an `extend` block and its adapter has an `extend_audio` method:
[`extension_platforms()`](_autosummary/arioso.extension.html.md#arioso.extension.extension_platforms) lists them. The result is one [`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)
per take (a hosted platform may bill one call and return two). What a platform cannot
do raises; it is never dropped in silence.

### Module Attributes

| [`LOCAL_PLATFORM`](_autosummary/arioso.extension.html.md#arioso.extension.LOCAL_PLATFORM)   | The local default platform.   |
|-------------------------------------------------------------------|-------------------------------|

### Functions

| [`extend`](_autosummary/arioso.extension.html.md#arioso.extension.extend)(audio, \*[, seconds, prompt, platform])   | Continue `audio` past its end.                                                                            |
|---------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------|
| [`extension_platforms`](_autosummary/arioso.extension.html.md#arioso.extension.extension_platforms)()                            | The platforms [`extend()`](_autosummary/arioso.extension.html.md#arioso.extension.extend) accepts, the local default first. |

### arioso.extension.LOCAL_PLATFORM *= 'musicgen'*

The local default platform.

### arioso.extension.extend(audio, `*`, seconds=None, prompt='', platform='musicgen', \*\*kwargs)

Continue `audio` past its end.

* **Parameters:**
  * **audio** – What to continue: a file path, bytes, an `(array, sample_rate)` pair, a
    [`Song`](_autosummary/arioso.base.html.md#arioso.base.Song) or an [`AudioResult`](_autosummary/arioso.base.html.md#arioso.base.AudioResult) (one that is
    only a URL is downloaded or passed on); on `sunoapi` also a URL or a Suno
    clip id.
  * **seconds** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – New audio wanted. `None` is the platform’s own length (musicgen: 10 s);
    a platform that takes no length refuses one.
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – A description of how it should go on.
  * **platform** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `'musicgen'` (default; local) or a platform from
    [`extension_platforms()`](_autosummary/arioso.extension.html.md#arioso.extension.extension_platforms). A hosted platform bills every call.
  * **\*\*kwargs** – The platform’s own options; an option it does not know raises.
    `musicgen`: `continue_at`, `prompt_seconds`, `model`,
    `temperature`, `top_k`, `top_p`, `guidance`. `sunoapi`:
    the options of its `extend` (a Suno clip) or `upload_extend` (a file or
    URL), and `wait_for_completion` (default True).
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)]
* **Returns:**
  A list of [`Song`](_autosummary/arioso.base.html.md#arioso.base.Song), one per take.
* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – An unknown platform, one that cannot extend, or a request it cannot
      honour.

### arioso.extension.extension_platforms()

The platforms [`extend()`](_autosummary/arioso.extension.html.md#arioso.extension.extend) accepts, the local default first. Reads configs only.

```pycon
>>> extension_platforms()[0]
'musicgen'
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]


# _autosummary/arioso.inpainting.html.md

# arioso.inpainting

`arioso.inpaint`: redo one stretch of a piece of music and keep the rest.

```default
import arioso

takes = arioso.inpaint(song, start=30, end=45, platform="sunoapi",
                       lyrics="new words", full_lyrics="all the words, updated")
```

A platform inpaints only if its config declares an `inpaint` block naming the adapter
method ([`inpainting_platforms()`](_autosummary/arioso.inpainting.html.md#arioso.inpainting.inpainting_platforms) lists them). Every current one is paid, so
`platform` has no default: nothing is billed unless it is named.

### Functions

| [`inpaint`](_autosummary/arioso.inpainting.html.md#arioso.inpainting.inpaint)(audio, \*, start, end, platform, \*\*kwargs)   | Regenerate `audio` between `start` and `end` seconds.                             |
|---------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------|
| [`inpainting_platforms`](_autosummary/arioso.inpainting.html.md#arioso.inpainting.inpainting_platforms)()                                 | The platforms [`inpaint()`](_autosummary/arioso.inpainting.html.md#arioso.inpainting.inpaint) accepts. |

### arioso.inpainting.inpaint(audio, `*`, start, end, platform, \*\*kwargs)

Regenerate `audio` between `start` and `end` seconds.

* **Parameters:**
  * **audio** – What to edit, in any form the platform takes (on `sunoapi`: a Suno
    `Song`, a clip id with `task_id`, or a recording to upload).
  * **start** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – The segment to replace, in seconds.
  * **end** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – The segment to replace, in seconds.
  * **platform** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – One of [`inpainting_platforms()`](_autosummary/arioso.inpainting.html.md#arioso.inpainting.inpainting_platforms). It bills every call.
  * **\*\*kwargs** – The platform’s own options (`sunoapi`: see its
    `replace_section`; `lyrics` and `full_lyrics` are required).
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)]
* **Returns:**
  A list of [`Song`](_autosummary/arioso.base.html.md#arioso.base.Song), one per take.

### arioso.inpainting.inpainting_platforms()

The platforms [`inpaint()`](_autosummary/arioso.inpainting.html.md#arioso.inpainting.inpaint) accepts. Reads configs only.

```pycon
>>> "sunoapi" in inpainting_platforms()
True
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]


# _autosummary/arioso.named_prompts.html.md

# arioso.named_prompts

Named prompts: a ledger of (name, prompt_text) pairs organized by category.

Provides a system for looking up sonic descriptions by name (artist, mood, genre,
instrument, etc.) to help users craft prompts for AI music generation without using
restricted names.

The system has two layers:

- **Starter data**: ships with arioso in `arioso/data/named_prompts/*.yaml`
- **User data**: stored in `~/.local/share/arioso/named_prompts/*.yaml`

User data overlays starter data, so users can extend or override entries.

Usage:

```default
>>> from arioso.named_prompts import named_prompts, search
>>> named_prompts.artists['billie_eilish']  # attribute access by category
'...'
>>> named_prompts['artists', 'billie_eilish']  # flat key access
'...'
>>> results = search('jazz')  # search across all categories
```

### Functions

| [`add_prompt`](_autosummary/arioso.named_prompts.html.md#arioso.named_prompts.add_prompt)(category, name, prompt_text, \*[, ...])   | Add or update a prompt in the user's data.               |
|-------------------------------------------------------------------------------------------------------|----------------------------------------------------------|
| [`get_named_prompts`](_autosummary/arioso.named_prompts.html.md#arioso.named_prompts.get_named_prompts)()                                  | Return a module-level singleton `NamedPrompts` instance. |
| [`remove_prompt`](_autosummary/arioso.named_prompts.html.md#arioso.named_prompts.remove_prompt)(category, name)                        | Remove a prompt from the user's data.                    |
| [`search`](_autosummary/arioso.named_prompts.html.md#arioso.named_prompts.search)(query, \*[, categories, ...])                 | Search for prompts matching a query string.              |

### Classes

| [`NamedPrompts`](_autosummary/arioso.named_prompts.html.md#arioso.named_prompts.NamedPrompts)(\*[, include_user_data])   | Two-level mapping of `(category, name) -> prompt_text`.   |
|------------------------------------------------------------------------------------------|-----------------------------------------------------------|

### *class* arioso.named_prompts.NamedPrompts(`*`, include_user_data=True)

Bases: [`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)

Two-level mapping of `(category, name) -> prompt_text`.

Supports both hierarchical and flat access:

```default
np = NamedPrompts()
np.artists['billie_eilish']     # attribute access to a category
np['artists']['billie_eilish']  # dict-style
np['artists', 'billie_eilish']  # flat tuple key
```

Categories are auto-discovered from YAML files in the starter and user dirs.

* **Parameters:**
  **include_user_data** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Whether to layer user data on top of starter data.
  Defaults to `True`.

#### *property* categories *: [Tuple](https://docs.python.org/3/library/typing.html#typing.Tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]*

Return all available category names.

#### flat()

Return a flat dict of `{(category, name): prompt_text}`.

* **Return type:**
  [`Dict`](https://docs.python.org/3/library/typing.html#typing.Dict)[[`Tuple`](https://docs.python.org/3/library/typing.html#typing.Tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

#### flat_names(`*`, warn_collisions=True)

Return a flat dict of `{name: prompt_text}`, ignoring categories.

If the same name appears in multiple categories, the last one wins
and a warning is issued (unless `warn_collisions=False`).

* **Return type:**
  [`Dict`](https://docs.python.org/3/library/typing.html#typing.Dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### arioso.named_prompts.add_prompt(category, name, prompt_text, `*`, confirm_override=True)

Add or update a prompt in the user’s data.

If the name already exists in either user or starter data and
`confirm_override` is True, a confirmation prompt is printed on the
first collision.

* **Parameters:**
  * **category** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The category to add to (e.g. ‘artists’, ‘moods’).
  * **name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The identifier for this prompt.
  * **prompt_text** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The sonic description / prompt text.
  * **confirm_override** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, warn when overriding an existing entry.
* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### arioso.named_prompts.get_named_prompts()

Return a module-level singleton `NamedPrompts` instance.

* **Return type:**
  [`NamedPrompts`](_autosummary/arioso.named_prompts.html.md#arioso.named_prompts.NamedPrompts)

### arioso.named_prompts.remove_prompt(category, name)

Remove a prompt from the user’s data.

This only removes from user data. Starter data entries cannot be removed
(but can be overridden via `add_prompt`).

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### arioso.named_prompts.search(query, `*`, categories=None, search_prompts=True, search_names=True)

Search for prompts matching a query string.

* **Parameters:**
  * **query** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Case-insensitive substring to search for.
  * **categories** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Tuple`](https://docs.python.org/3/library/typing.html#typing.Tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]]) – If given, restrict search to these categories.
  * **search_prompts** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Whether to search in prompt text.
  * **search_names** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Whether to search in entry names.
* **Return type:**
  [`Dict`](https://docs.python.org/3/library/typing.html#typing.Dict)[[`Tuple`](https://docs.python.org/3/library/typing.html#typing.Tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]
* **Returns:**
  Dict of `{(category, name): prompt_text}` for all matches.


# _autosummary/arioso.platforms.html.md

# arioso.platforms

Platform packages for arioso.

Each subdirectory is a platform plugin containing at minimum a
`config.py` with a `PLATFORM_CONFIG` dict. Platforms are
auto-discovered by [`arioso.registry.discover_platforms()`](_autosummary/arioso.registry.html.md#arioso.registry.discover_platforms).

### Modules

| [`ace_step`](_autosummary/arioso.platforms.ace_step.html.md#module-arioso.platforms.ace_step)               | ACE-Step (hosted on fal.ai) platform for arioso.                                     |
|----------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------|
| [`beatoven`](_autosummary/arioso.platforms.beatoven.html.md#module-arioso.platforms.beatoven)               | Beatoven.ai platform for arioso.                                                     |
| [`elevenlabs`](_autosummary/arioso.platforms.elevenlabs.html.md#module-arioso.platforms.elevenlabs)           | ElevenLabs Music platform for arioso.                                                |
| [`fal_demucs`](_autosummary/arioso.platforms.fal_demucs.html.md#module-arioso.platforms.fal_demucs)           | Demucs stem separation on fal.ai, for `arioso.separate()` (it generates nothing).    |
| [`foundation_1`](_autosummary/arioso.platforms.foundation_1.html.md#module-arioso.platforms.foundation_1)       | Foundation-1 platform (local, stable-audio-tools in its own environment) for arioso. |
| [`harmonai`](_autosummary/arioso.platforms.harmonai.html.md#module-arioso.platforms.harmonai)               | Harmonai (Dance Diffusion) platform for arioso.                                      |
| [`jen`](_autosummary/arioso.platforms.jen.html.md#module-arioso.platforms.jen)                         | Jen platform for arioso.                                                             |
| [`loudly`](_autosummary/arioso.platforms.loudly.html.md#module-arioso.platforms.loudly)                   | Loudly platform for arioso.                                                          |
| [`lyria2`](_autosummary/arioso.platforms.lyria2.html.md#module-arioso.platforms.lyria2)                   | Google Lyria 2 platform for arioso.                                                  |
| [`lyria_rt`](_autosummary/arioso.platforms.lyria_rt.html.md#module-arioso.platforms.lyria_rt)               | Google Lyria RealTime platform for arioso.                                           |
| [`magenta_rt`](_autosummary/arioso.platforms.magenta_rt.html.md#module-arioso.platforms.magenta_rt)           | Magenta RealTime 2 platform (local, MLX) for arioso.                                 |
| [`mubert`](_autosummary/arioso.platforms.mubert.html.md#module-arioso.platforms.mubert)                   | Mubert platform for arioso.                                                          |
| [`musicgen`](_autosummary/arioso.platforms.musicgen.html.md#module-arioso.platforms.musicgen)               | MusicGen platform for arioso.                                                        |
| [`riffusion`](_autosummary/arioso.platforms.riffusion.html.md#module-arioso.platforms.riffusion)             | Riffusion platform for arioso.                                                       |
| [`stable_audio`](_autosummary/arioso.platforms.stable_audio.html.md#module-arioso.platforms.stable_audio)       | Stable Audio Open platform for arioso.                                               |
| [`stable_audio_25`](_autosummary/arioso.platforms.stable_audio_25.html.md#module-arioso.platforms.stable_audio_25) | Stable Audio 2.5 (hosted on fal.ai) platform for arioso.                             |
| [`stable_audio_3`](_autosummary/arioso.platforms.stable_audio_3.html.md#module-arioso.platforms.stable_audio_3)   | Stable Audio 3 platform (local, Stability's pure-MLX build) for arioso.              |
| [`sunoapi`](_autosummary/arioso.platforms.sunoapi.html.md#module-arioso.platforms.sunoapi)                 | Suno platform (via sunoapi.org) for arioso.                                          |
| [`udio`](_autosummary/arioso.platforms.udio.html.md#module-arioso.platforms.udio)                       | Udio platform (via UdioWrapper) for arioso.                                          |
| [`yue`](_autosummary/arioso.platforms.yue.html.md#module-arioso.platforms.yue)                         | YuE platform for arioso.                                                             |


# _autosummary/arioso.platforms.ace_step.html.md

# arioso.platforms.ace_step

ACE-Step (hosted on fal.ai) platform for arioso.

### Modules

| [`adapter`](_autosummary/arioso.platforms.ace_step.adapter.html.md#module-arioso.platforms.ace_step.adapter)   | ACE-Step adapter: fal.ai's hosted endpoint, or ACE-Step 1.5 run locally.     |
|-----------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------|
| [`config`](_autosummary/arioso.platforms.ace_step.config.html.md#module-arioso.platforms.ace_step.config)     | ACE-Step platform configuration: fal.ai hosted, or ACE-Step 1.5 run locally. |


# _autosummary/arioso.platforms.ace_step.adapter.html.md

# arioso.platforms.ace_step.adapter

ACE-Step adapter: fal.ai’s hosted endpoint, or ACE-Step 1.5 run locally.

`runtime="fal"` (the default) is the config-driven `arioso._fal.FalAdapter` (the
mapping lives in this platform’s `config.py`); `runtime="local"` runs ACE-Step 1.5 in
its own environment (`arioso.platforms.ace_step._local`). `$ARIOSO_ACE_STEP_RUNTIME`
changes the default, e.g. to `local` on a machine with the runtime installed. The module-level `fal_run` /
`fal_upload_audio` are looked up at call time, so tests can patch them here.

### Module Attributes

| [`LOCAL_ONLY`](_autosummary/arioso.platforms.ace_step.adapter.html.md#arioso.platforms.ace_step.adapter.LOCAL_ONLY)   | Keywords only the local runtime understands (fal's endpoint has no such controls).   |
|---------------------------------------------------------------|--------------------------------------------------------------------------------------|

### Classes

| [`Adapter`](_autosummary/arioso.platforms.ace_step.adapter.html.md#arioso.platforms.ace_step.adapter.Adapter)([config, local])   | ACE-Step adapter (fal.ai hosted, or local ACE-Step 1.5).   |
|-----------------------------------------------------------------------------|------------------------------------------------------------|

### *class* arioso.platforms.ace_step.adapter.Adapter(config=None, `*`, local=None)

Bases: `FalAdapter`

ACE-Step adapter (fal.ai hosted, or local ACE-Step 1.5).

#### accepted_params()

fal’s keywords plus the local runtime’s own controls and `runtime` itself.

* **Return type:**
  [`frozenset`](https://docs.python.org/3/builtins/stdtypes.html#frozenset)

#### generate(prompt='', `*`, runtime=None, \*\*params)

Generate with fal or locally; see the module docstring for how `runtime` resolves.

#### *property* local *: LocalAceStep*

The local runtime (built on first use; its worker starts on the first call).

### arioso.platforms.ace_step.adapter.LOCAL_ONLY *= ('bpm', 'key', 'model', 'lm_model', 'audio_input_strength', 'reference_audio', 'timesignature')*

Keywords only the local runtime understands (fal’s endpoint has no such controls).


# _autosummary/arioso.platforms.ace_step.config.html.md

# arioso.platforms.ace_step.config

ACE-Step platform configuration: fal.ai hosted, or ACE-Step 1.5 run locally.

Live docs (verified 2026-10-03): [https://fal.ai/models/fal-ai/ace-step/api](https://fal.ai/models/fal-ai/ace-step/api) and
[https://fal.ai/models/fal-ai/ace-step/audio-to-audio/api](https://fal.ai/models/fal-ai/ace-step/audio-to-audio/api). Local runtime: the
`ACE-Step/ACE-Step-1.5` checkout (MIT code and weights), verified against its
`docs/en/INFERENCE.md` and `acestep.inference.GenerationParams` on 2026-11-10.

### Module Attributes

| [`DFLT_STYLE`](_autosummary/arioso.platforms.ace_step.config.html.md#arioso.platforms.ace_step.config.DFLT_STYLE)   | The style ACE-Step is given when the caller names none (no Styles, no prompt).   |
|---------------------------------------------------------------|----------------------------------------------------------------------------------|

### arioso.platforms.ace_step.config.DFLT_STYLE *= 'melodic, natural instruments, steady groove, warm, balanced mix, well produced'*

The style ACE-Step is given when the caller names none (no Styles, no prompt). It asks
for a well-made recording and names no genre, which is left to the lyrics, the source
audio and ACE-Step’s own planner. A schema shows it as the prompt’s `default`, so a
form can say what an empty field does instead of demanding text.


# _autosummary/arioso.platforms.beatoven.html.md

# arioso.platforms.beatoven

Beatoven.ai platform for arioso.

### Modules

| [`adapter`](_autosummary/arioso.platforms.beatoven.adapter.html.md#module-arioso.platforms.beatoven.adapter)   | Beatoven.ai adapter via REST API.   |
|-----------------------------------------------------------------------------------------------------|-------------------------------------|
| [`config`](_autosummary/arioso.platforms.beatoven.config.html.md#module-arioso.platforms.beatoven.config)     | Beatoven.ai platform configuration. |


# _autosummary/arioso.platforms.beatoven.adapter.html.md

# arioso.platforms.beatoven.adapter

Beatoven.ai adapter via REST API.

### Classes

| [`Adapter`](_autosummary/arioso.platforms.beatoven.adapter.html.md#arioso.platforms.beatoven.adapter.Adapter)(config)   | Adapter for Beatoven.ai music generation.   |
|--------------------------------------------------------------------|---------------------------------------------|

### *class* arioso.platforms.beatoven.adapter.Adapter(config)

Bases: `BaseRestAdapter`

Adapter for Beatoven.ai music generation.

Beatoven uses a three-step flow:

1. POST /tracks to create a track and get a track_id.
2. Poll GET /tracks/{track_id} until status is ‘composed’.
3. GET /tracks/{track_id}/audio to retrieve the download URL.

#### generate(prompt, `*`, duration=30, negative_prompt='', seed=None, guidance=16, num_steps=100, looping=False, wait_for_completion=True, poll_interval=5.0, timeout=300.0, \*\*kwargs)

Generate music via Beatoven.ai.

* **Parameters:**
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Text description of desired music.
  * **duration** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Track duration in seconds (5-150).
  * **negative_prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Elements to avoid in generation.
  * **seed** ([`int`](https://docs.python.org/3/builtins/functions.html#int) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Random seed for reproducibility.
  * **guidance** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Creativity/guidance scale (default 16).
  * **num_steps** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Refinement steps (default 100).
  * **looping** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Whether to generate loopable audio.
  * **wait_for_completion** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, poll until audio is ready.
  * **poll_interval** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Seconds between status checks.
  * **timeout** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Max seconds to wait for completion.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)]
* **Returns:**
  List containing a single Song object.

#### get_audio_url(track_id)

Retrieve the audio download URL for a completed track.

* **Parameters:**
  **track_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The track ID of a composed track.
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
* **Returns:**
  The audio download URL.

#### get_status(track_id)

Check the generation status of a track.

* **Parameters:**
  **track_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The track ID returned from generate().
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
* **Returns:**
  Status string from the API (e.g. ‘composing’, ‘composed’).


# _autosummary/arioso.platforms.beatoven.config.html.md

# arioso.platforms.beatoven.config

Beatoven.ai platform configuration.


# _autosummary/arioso.platforms.elevenlabs.html.md

# arioso.platforms.elevenlabs

ElevenLabs Music platform for arioso.

### Modules

| [`adapter`](_autosummary/arioso.platforms.elevenlabs.adapter.html.md#module-arioso.platforms.elevenlabs.adapter)   | ElevenLabs Music adapter.                |
|-------------------------------------------------------------------------------------------------------|------------------------------------------|
| [`config`](_autosummary/arioso.platforms.elevenlabs.config.html.md#module-arioso.platforms.elevenlabs.config)     | ElevenLabs Music platform configuration. |


# _autosummary/arioso.platforms.elevenlabs.adapter.html.md

# arioso.platforms.elevenlabs.adapter

ElevenLabs Music adapter.

Uses `ho.route_to_func` to auto-generate the raw callable from the
ElevenLabs OpenAPI spec, then handles parameter translation for
complex fields like `composition_plan`.

### Module Attributes

| [`SECTION_MS`](_autosummary/arioso.platforms.elevenlabs.adapter.html.md#arioso.platforms.elevenlabs.adapter.SECTION_MS)   | ElevenLabs' limits on a composition plan (POST /v1/music, docs 2026-11).   |
|---------------------------------------------------------------|----------------------------------------------------------------------------|

### Classes

| [`Adapter`](_autosummary/arioso.platforms.elevenlabs.adapter.html.md#arioso.platforms.elevenlabs.adapter.Adapter)(config)   | ElevenLabs Music adapter with OpenAPI-based function generation.   |
|--------------------------------------------------------------------|--------------------------------------------------------------------|

### *class* arioso.platforms.elevenlabs.adapter.Adapter(config)

Bases: `BaseRestAdapter`

ElevenLabs Music adapter with OpenAPI-based function generation.

#### generate(prompt, `*`, duration=30.0, instrumental=False, model='music_v1', output_format='mp3_44100_128', lyrics='', title='', structure=None, watermark=False, seed=None, \*\*kwargs)

Generate music using the ElevenLabs Music API.

* **Parameters:**
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Text description of desired music.
  * **duration** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Length in seconds (3-600).
  * **instrumental** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, generate without vocals.
  * **model** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Model ID.
  * **output_format** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Output format string (e.g. ‘mp3_44100_128’).
  * **lyrics** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Lyrics to sing. `[Section]` lines (or blank lines) split them into
    sections; they turn the request into a composition plan.
  * **title** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Song title. Kept on the returned Song only: the API has no title.
  * **structure** ([`list`](https://docs.python.org/3/builtins/stdtypes.html#list)) – Your own composition-plan sections (`music_v1`) or chunks
    (`music_v2*`), sent as given.
  * **watermark** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Apply C2PA content watermark.
  * **seed** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Random seed; only with a composition plan (the API refuses it with
    a plain prompt, so it is dropped there, with a warning).
* **Return type:**
  [`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)
* **Returns:**
  A Song with audio_bytes populated.

#### separate(audio, `*`, stems=None, output_format=None, watermark=False)

Split `audio` with ElevenLabs’ stem separation (billed on every call).

* **Parameters:**
  * **audio** – A file path, bytes, `(array, sample_rate)`, `Song` or
    `AudioResult`; not a URL (fetch it first).
  * **stems** – `'vocals'` or `None` (`two_stems_v1`), `'all'` or a list of
    names (`six_stems_v1`).
  * **output_format** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – ElevenLabs’ output format (e.g. `'mp3_44100_128'`).
  * **watermark** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Sign the stems with C2PA.
* **Return type:**
  [`Stems`](_autosummary/arioso.separation.html.md#arioso.separation.Stems)

The API does not document the file names in the ZIP it returns, so files are
matched to stem names when they can be; a paid-for file is never dropped for
having an unexpected name (`'all'` and `'vocals'` keep it, noted).

### arioso.platforms.elevenlabs.adapter.SECTION_MS *= (3000, 120000)*

ElevenLabs’ limits on a composition plan (POST /v1/music, docs 2026-11).


# _autosummary/arioso.platforms.elevenlabs.config.html.md

# arioso.platforms.elevenlabs.config

ElevenLabs Music platform configuration.


# _autosummary/arioso.platforms.fal_demucs.html.md

# arioso.platforms.fal_demucs

Demucs stem separation on fal.ai, for `arioso.separate()` (it generates nothing).

### Modules

| [`adapter`](_autosummary/arioso.platforms.fal_demucs.adapter.html.md#module-arioso.platforms.fal_demucs.adapter)   | Stem separation on `fal-ai/demucs`: billed per second of audio, on every call.   |
|-------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------|
| [`config`](_autosummary/arioso.platforms.fal_demucs.config.html.md#module-arioso.platforms.fal_demucs.config)     | `fal-ai/demucs` configuration (from the endpoint's API page, 2026-12-22).        |


# _autosummary/arioso.platforms.fal_demucs.adapter.html.md

# arioso.platforms.fal_demucs.adapter

Stem separation on `fal-ai/demucs`: billed per second of audio, on every call.

The call blocks until the stems are ready, so there is no job to poll. `stems='vocals'`
also needs the sum of the non-vocal stems, which fal does not return: those are
downloaded as WAV and summed here.

### Classes

| [`Adapter`](_autosummary/arioso.platforms.fal_demucs.adapter.html.md#arioso.platforms.fal_demucs.adapter.Adapter)(config, \*[, run, upload, download])   | `separate` for `fal-ai/demucs`; the transport is injectable for tests.   |
|-------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------|

### *class* arioso.platforms.fal_demucs.adapter.Adapter(config, `*`, run=None, upload=None, download=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

`separate` for `fal-ai/demucs`; the transport is injectable for tests.

#### separate(audio, `*`, stems=None, model=None, shifts=None, overlap=None, output_format=None)

Split `audio` (a URL, or anything [`arioso.enhance()`](_autosummary/arioso.html.md#arioso.enhance) accepts) with Demucs.

* **Parameters:**
  * **stems** – `'vocals'` or `None` (vocals + instrumental), `'all'`, or names.
  * **model** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – A Demucs model (the config’s `separate.models`); by default
    `htdemucs`, or `htdemucs_6s` when guitar or piano is asked.
  * **shifts** ([`int`](https://docs.python.org/3/builtins/functions.html#int) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Random shifts to average, 1-10 (more is slower; fal’s default 1).
  * **overlap** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Overlap between segments, 0-1.
  * **output_format** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – `'mp3'` or `'wav'` (default). `'vocals'` needs WAV,
    since the instrumental is summed here.
* **Return type:**
  [`Stems`](_autosummary/arioso.separation.html.md#arioso.separation.Stems)

What has been paid for is not thrown away: when a stem is missing or the
instrumental cannot be summed, the stems that exist come back as URLs, and
the notes say what failed.


# _autosummary/arioso.platforms.fal_demucs.config.html.md

# arioso.platforms.fal_demucs.config

`fal-ai/demucs` configuration (from the endpoint’s API page, 2026-12-22).


# _autosummary/arioso.platforms.foundation_1.html.md

# arioso.platforms.foundation_1

Foundation-1 platform (local, stable-audio-tools in its own environment) for arioso.

### Modules

| [`adapter`](_autosummary/arioso.platforms.foundation_1.adapter.html.md#module-arioso.platforms.foundation_1.adapter)   | Foundation-1 adapter: stable-audio-tools in its own environment, one worker per adapter.   |
|---------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------|
| [`config`](_autosummary/arioso.platforms.foundation_1.config.html.md#module-arioso.platforms.foundation_1.config)     | Foundation-1 platform configuration (local, stable-audio-tools in its own environment).    |


# _autosummary/arioso.platforms.foundation_1.adapter.html.md

# arioso.platforms.foundation_1.adapter

Foundation-1 adapter: stable-audio-tools in its own environment, one worker per adapter.

The model loads once, in a `Worker` running
`arioso/_workers/foundation_1_worker.py` with the Python of the `foundation-1`
environment, which `ensure_env()` builds on first use (pinned
stable-audio-tools, torch 2.7). `make_worker=` and `ensure_env=` are the seams.

Foundation-1 reads a tag prompt: instrument family and sub-family, timbre, notation and FX
tags, then `"<N> Bars, <BPM> BPM, <key>"` (see [`build_prompt()`](_autosummary/arioso.platforms.foundation_1.adapter.html.md#arioso.platforms.foundation_1.adapter.build_prompt)). arioso’s `bpm`
and `key` become those tags; a loop’s length follows from its bars and tempo, so with a
tempo the clip is exactly `bars` bars of 4/4 (`bars=` 4 or 8, else the count nearest
to `duration`). Without one, `duration` is the clip length (a one-shot or free clip).

### Module Attributes

| [`BEATS_PER_BAR`](_autosummary/arioso.platforms.foundation_1.adapter.html.md#arioso.platforms.foundation_1.adapter.BEATS_PER_BAR)     | Beats in a bar (the loops are 4/4).                                                                                                         |
|--------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------|
| [`WINDOW_SECONDS`](_autosummary/arioso.platforms.foundation_1.adapter.html.md#arioso.platforms.foundation_1.adapter.WINDOW_SECONDS)    | Seconds of audio the model renders at most (its 882000-sample window at 44.1 kHz).                                                          |
| [`DFLT_SAMPLER`](_autosummary/arioso.platforms.foundation_1.adapter.html.md#arioso.platforms.foundation_1.adapter.DFLT_SAMPLER)      | stable-audio-tools' sampler and noise schedule used for Stable Audio Open 1.0.                                                              |
| [`WORKER_ENV`](_autosummary/arioso.platforms.foundation_1.adapter.html.md#arioso.platforms.foundation_1.adapter.WORKER_ENV)        | MPS falls back to the CPU for an operator it lacks.                                                                                         |
| [`TARGET_NOTE_TAG`](_autosummary/arioso.platforms.foundation_1.adapter.html.md#arioso.platforms.foundation_1.adapter.TARGET_NOTE_TAG)   | The tag before a one-shot's pitch, and the keybeds checkpoint's single-note prefix (`keybed_training_strategy.md` in the model repository). |
| [`DFLT_NOTE_SECONDS`](_autosummary/arioso.platforms.foundation_1.adapter.html.md#arioso.platforms.foundation_1.adapter.DFLT_NOTE_SECONDS) | A one-shot's length when no duration is given (the keybed notes were trained at 3 s).                                                       |

### Functions

| [`build_prompt`](_autosummary/arioso.platforms.foundation_1.adapter.html.md#arioso.platforms.foundation_1.adapter.build_prompt)(prompt, \*[, bpm, key, bars, ...])   | The tag prompt, the clip's seconds and the timing it used, from arioso's controls.    |
|----------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------|
| [`cached_weights`](_autosummary/arioso.platforms.foundation_1.adapter.html.md#arioso.platforms.foundation_1.adapter.cached_weights)([model, config])                   | The local path of `model`'s checkpoint in the Hugging Face cache, or None if absent.  |
| [`hf_hub_cache`](_autosummary/arioso.platforms.foundation_1.adapter.html.md#arioso.platforms.foundation_1.adapter.hf_hub_cache)()                                    | The Hugging Face hub cache: `$HF_HUB_CACHE`, else `$HF_HOME/hub`, else the default.   |
| [`normalize_key`](_autosummary/arioso.platforms.foundation_1.adapter.html.md#arioso.platforms.foundation_1.adapter.normalize_key)(key)                                | A key as Foundation-1's tags spell it: `"Am"` -> `"A minor"`, `"f#"` -> `"F# major"`. |
| [`normalize_note`](_autosummary/arioso.platforms.foundation_1.adapter.html.md#arioso.platforms.foundation_1.adapter.normalize_note)(note)                              | A pitch as the tags spell it (`"c#3"` -> `"C#3"`); a ValueError if it is not one.     |
| [`parse_key`](_autosummary/arioso.platforms.foundation_1.adapter.html.md#arioso.platforms.foundation_1.adapter.parse_key)(key)                                    | `(spelling, pitch_class, mode)` of a key, or None if `key` is not one.                |

### Classes

| [`Adapter`](_autosummary/arioso.platforms.foundation_1.adapter.html.md#arioso.platforms.foundation_1.adapter.Adapter)([config, make_worker, ensure_env, ...])   | Local Foundation-1 adapter (stable-audio-tools, MPS / CUDA / CPU).   |
|----------------------------------------------------------------------------------------------------|----------------------------------------------------------------------|

### *class* arioso.platforms.foundation_1.adapter.Adapter(config=None, \*, make_worker=<class 'ps.isolated.Worker'>, ensure_env=<function ensure_env>, is_supported=<function \_is_supported>)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Local Foundation-1 adapter (stable-audio-tools, MPS / CUDA / CPU).

#### close()

Stop the worker (the loaded model is released).

#### generate(prompt, `*`, duration=None, bpm=None, key=None, bars=None, note=None, model='foundation-1', num_steps=100, guidance=7.0, seed=None, negative_prompt=None, sampler='dpmpp-3m-sde', device=None, normalize=True, \*\*kwargs)

Render a loop or a one-shot for the tag prompt `prompt`.

* **Parameters:**
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Foundation-1 tags, e.g. `"Synth Lead, Warm, Arp, Medium Reverb"`
    (instrument, timbre, notation, FX; see the model card). Passed through,
    with the bar, tempo and key tags appended when given as arguments.
  * **duration** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Seconds; without a tempo, the clip length (default 10), with one,
    only the hint for the bar count.
  * **bpm** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Tempo, appended as `"<bpm> BPM"` (trained on 100-150, see the config).
  * **key** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Key, appended as e.g. `"E minor"` (`"Em"` and `"E minor"` both work).
  * **bars** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – 4 or 8, with a tempo: the loop is exactly that many 4/4 bars.
  * **note** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – A one-shot’s pitch (`"C3"`), appended as `"Target Note, C3"`; with
    `model="1.2-keybeds"` the prompt takes that checkpoint’s single-note
    form (`"Keybed, Timbre Profile, ..."`). Default length 3 s.
  * **model** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `"foundation-1"` (loops), `"1.2-samples"` (loops and one-shots) or
    `"1.2-keybeds"` (pitch-consistent one-shots).
  * **num_steps** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Sampler steps.
  * **guidance** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – CFG scale.
  * **seed** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Seed; a fresh one is drawn and recorded when None.
  * **negative_prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – What to steer away from.
  * **sampler** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – stable-audio-tools sampler type.
  * **device** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `"mps"`, `"cuda"` or `"cpu"`; default: the best available.
  * **normalize** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Scale the take to full scale (its peak at 0 dBFS). `False`
    keeps the model’s own level (written as float, so nothing clips): takes
    meant to sit side by side, such as a keybed’s chunks, keep their balance.
* **Returns:**
  A complete Song (44.1 kHz stereo wav), the prompt sent in its metadata.

### arioso.platforms.foundation_1.adapter.BEATS_PER_BAR *= 4*

Beats in a bar (the loops are 4/4).

### arioso.platforms.foundation_1.adapter.DFLT_NOTE_SECONDS *= 3.0*

A one-shot’s length when no duration is given (the keybed notes were trained at 3 s).

### arioso.platforms.foundation_1.adapter.DFLT_SAMPLER *= 'dpmpp-3m-sde'*

stable-audio-tools’ sampler and noise schedule used for Stable Audio Open 1.0.

### arioso.platforms.foundation_1.adapter.TARGET_NOTE_TAG *= 'Target Note'*

The tag before a one-shot’s pitch, and the keybeds checkpoint’s single-note prefix
(`keybed_training_strategy.md` in the model repository).

### arioso.platforms.foundation_1.adapter.WINDOW_SECONDS *= 20.0*

Seconds of audio the model renders at most (its 882000-sample window at 44.1 kHz).

### arioso.platforms.foundation_1.adapter.WORKER_ENV *= {'PYTORCH_ENABLE_MPS_FALLBACK': '1', 'TOKENIZERS_PARALLELISM': 'false'}*

MPS falls back to the CPU for an operator it lacks.

* **Type:**
  Variables for the worker

### arioso.platforms.foundation_1.adapter.build_prompt(prompt, `*`, bpm=None, key=None, bars=None, duration=None, note=None, keybed=False, supported_bars=(4, 8))

The tag prompt, the clip’s seconds and the timing it used, from arioso’s controls.

Tags already in `prompt` are read and must agree with the arguments (`"140 BPM"`
with `bpm=120` is an error; keys compare by pitch class and mode, so `"Cb major"`
agrees with `"B major"`); a short key tag (`"Am"`) is spelt out. Missing tags go
in the model card’s order, `..., 8 Bars, 140 BPM, E minor`: bars before the tempo
(also when only the tempo was in the prompt), the key last.

With a tempo (`bpm` or a `BPM` tag) the clip is `bars` bars of 4/4: `bars`,
else a `Bars` tag, else the supported count nearest to `duration * bpm / 240` (4
without a duration); a `duration` more than a bar away from that warns. Without a
tempo the clip is `duration` seconds (default 10).

`note` makes a one-shot at that pitch: `"Target Note, <note>"` is appended (no
tempo or bars then; default length 3 s; a key goes before it; a `Target Note` already
in the prompt is read like the other tags), and with `keybed=True` (the keybeds
checkpoint) the prompt starts with its single-note prefix `"Keybed, Timbre Profile"`.

```pycon
>>> build_prompt("Synth Lead, Warm, Arp", bpm=140, key="Em", duration=12)
('Synth Lead, Warm, Arp, 8 Bars, 140 BPM, E minor', 13.714285714285714, {'bpm': 140, 'bars': 8, 'key': 'E minor', 'note': None})
>>> build_prompt("Grand Piano, Bright", note="c3", keybed=True)[:2]
('Keybed, Timbre Profile, Grand Piano, Bright, Target Note, C3', 3.0)
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`float`](https://docs.python.org/3/builtins/functions.html#float), [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### arioso.platforms.foundation_1.adapter.cached_weights(model='foundation-1', `*`, config=None)

The local path of `model`’s checkpoint in the Hugging Face cache, or None if absent.

Looks at the pinned revision only (no network, no huggingface_hub import).

### arioso.platforms.foundation_1.adapter.hf_hub_cache()

The Hugging Face hub cache: `$HF_HUB_CACHE`, else `$HF_HOME/hub`, else the default.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### arioso.platforms.foundation_1.adapter.normalize_key(key)

A key as Foundation-1’s tags spell it: `"Am"` -> `"A minor"`, `"f#"` -> `"F# major"`.

Anything that is not a key comes back stripped, unchanged.

```pycon
>>> normalize_key("Am"), normalize_key("C# minor"), normalize_key("eb")
('A minor', 'C# minor', 'Eb major')
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### arioso.platforms.foundation_1.adapter.normalize_note(note)

A pitch as the tags spell it (`"c#3"` -> `"C#3"`); a ValueError if it is not one.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### arioso.platforms.foundation_1.adapter.parse_key(key)

`(spelling, pitch_class, mode)` of a key, or None if `key` is not one.

The spelling is the tags’ (`"A minor"`); the pitch class compares enharmonics.

```pycon
>>> parse_key("Am"), parse_key("f# major"), parse_key("Bell")
(('A minor', 9, 'minor'), ('F# major', 6, 'major'), None)
```


# _autosummary/arioso.platforms.foundation_1.config.html.md

# arioso.platforms.foundation_1.config

Foundation-1 platform configuration (local, stable-audio-tools in its own environment).

Foundation-1 (`RoyalCities/Foundation-1` on the Hugging Face Hub, ungated) is a fine-tune
of Stable Audio Open 1.0 for structured, tempo- and bar-aware instrument loops and
one-shots: one `model_config.json` (a stable-audio-tools `diffusion_cond` model: oobleck
VAE, T5-base prompt encoder, `seconds_start`/`seconds_total`, DiT; 44.1 kHz stereo, a
20 s window) shared by three checkpoints. Weights: Stability AI Community License (free
for research and non-commercial use, commercial use below US$1M annual revenue). Verified
against the model card, `Master_Tag_Reference.md` and `model_config.json` at the
revision below on 2026-11-10.

stable-audio-tools pins its own torch and Python (`<3.11`), so it runs in an environment
arioso builds once with `uv` (`EnvSpec`, under
`~/.local/share/arioso/envs/foundation-1`; `$ARIOSO_FOUNDATION_1_ENV` names an existing
environment instead); weights go to the Hugging Face cache. torch 2.7 has no Intel macOS
wheels, so on a Mac it needs Apple Silicon.

### Module Attributes

| [`SUPPORTED_BARS`](_autosummary/arioso.platforms.foundation_1.config.html.md#arioso.platforms.foundation_1.config.SUPPORTED_BARS)   | bar counts and tempos the loops were trained on.                                                                                                                     |
|-------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`RESOLVED_ON`](_autosummary/arioso.platforms.foundation_1.config.html.md#arioso.platforms.foundation_1.config.RESOLVED_ON)      | uv ignores anything published later, so the packages left unpinned below resolve to the same versions on every machine.                                              |
| [`REQUIREMENTS`](_autosummary/arioso.platforms.foundation_1.config.html.md#arioso.platforms.foundation_1.config.REQUIREMENTS)     | stable-audio-tools and the packages whose versions decide its behaviour, pinned (the set resolved on RESOLVED_ON); the rest follow from these and `--exclude-newer`. |
| [`T5`](_autosummary/arioso.platforms.foundation_1.config.html.md#arioso.platforms.foundation_1.config.T5)               | the worker fetches these files at this revision and points the conditioner at them, so nothing is looked up online once they are cached.                             |

### Functions

| [`env_spec`](_autosummary/arioso.platforms.foundation_1.config.html.md#arioso.platforms.foundation_1.config.env_spec)([system])   | The environment for `system` (`platform.system()` by default).   |
|-----------------------------------------------------------------------|------------------------------------------------------------------|

### arioso.platforms.foundation_1.config.REQUIREMENTS *= ('stable-audio-tools==0.0.20', 'torch==2.7.1', 'torchaudio==2.7.1', 'transformers==4.57.1', 'tokenizers==0.22.1', 'huggingface-hub==0.36.0', 'safetensors==0.6.2', 'numpy==1.26.4', 'scipy==1.15.3', 'sentencepiece==0.1.99', 'torchsde==0.2.6', 'soundfile==0.13.1', 'pytorch-lightning==2.5.5', '--exclude-newer=2026-11-10T00:00:00Z')*

stable-audio-tools and the packages whose versions decide its behaviour, pinned (the
set resolved on RESOLVED_ON); the rest follow from these and `--exclude-newer`.

### arioso.platforms.foundation_1.config.RESOLVED_ON *= '2026-11-10'*

uv ignores anything published later, so
the packages left unpinned below resolve to the same versions on every machine.

* **Type:**
  The date the requirements were resolved on

### arioso.platforms.foundation_1.config.SUPPORTED_BARS *= (4, 8)*

bar counts and tempos the loops were trained on.

* **Type:**
  The model card’s prompt grammar

### arioso.platforms.foundation_1.config.T5 *= {'files': ('config.json', 'generation_config.json', 'model.safetensors', 'spiece.model', 'tokenizer.json'), 'repo_id': 'google-t5/t5-base', 'revision': 'a9723ea7f1b39c1eae772870f3b547bf6ef7e6c1'}*

the worker
fetches these files at this revision and points the conditioner at them, so nothing
is looked up online once they are cached.

* **Type:**
  The T5-base text encoder the model’s prompt conditioner loads, pinned

### arioso.platforms.foundation_1.config.env_spec(system=None)

The environment for `system` (`platform.system()` by default).

On Linux uv picks the torch wheel matching the machine’s accelerator (CUDA or CPU)
instead of PyPI’s default CUDA build; macOS wheels carry MPS, there is no index to pick.

* **Return type:**
  `EnvSpec`


# _autosummary/arioso.platforms.harmonai.html.md

# arioso.platforms.harmonai

Harmonai (Dance Diffusion) platform for arioso.

### Modules

| [`adapter`](_autosummary/arioso.platforms.harmonai.adapter.html.md#module-arioso.platforms.harmonai.adapter)   | Harmonai (Dance Diffusion) adapter using diffusers.   |
|-----------------------------------------------------------------------------------------------------|-------------------------------------------------------|
| [`config`](_autosummary/arioso.platforms.harmonai.config.html.md#module-arioso.platforms.harmonai.config)     | Harmonai (Dance Diffusion) platform configuration.    |


# _autosummary/arioso.platforms.harmonai.adapter.html.md

# arioso.platforms.harmonai.adapter

Harmonai (Dance Diffusion) adapter using diffusers.

### Classes

| [`Adapter`](_autosummary/arioso.platforms.harmonai.adapter.html.md#arioso.platforms.harmonai.adapter.Adapter)(config)   | Dance Diffusion adapter with lazy model loading.   |
|--------------------------------------------------------------------|----------------------------------------------------|

### *class* arioso.platforms.harmonai.adapter.Adapter(config)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Dance Diffusion adapter with lazy model loading.

Uses the `diffusers` library to run unconditional audio generation
via the Dance Diffusion pipeline.

#### generate(prompt='', `*`, num_steps=100, seed=None, batch_size=1, \*\*kwargs)

Generate audio unconditionally.

* **Parameters:**
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Ignored (unconditional model). A warning is emitted
    if a non-empty prompt is provided.
  * **num_steps** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Number of diffusion inference steps.
  * **seed** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Random seed for reproducibility.
  * **batch_size** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Number of audio samples to generate.
* **Return type:**
  [`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)
* **Returns:**
  A Song with audio_array populated.


# _autosummary/arioso.platforms.harmonai.config.html.md

# arioso.platforms.harmonai.config

Harmonai (Dance Diffusion) platform configuration.


# _autosummary/arioso.platforms.jen.html.md

# arioso.platforms.jen

Jen platform for arioso.

### Modules

| [`adapter`](_autosummary/arioso.platforms.jen.adapter.html.md#module-arioso.platforms.jen.adapter)   | Jen adapter via REST API.   |
|------------------------------------------------------------------------------------------------|-----------------------------|
| [`config`](_autosummary/arioso.platforms.jen.config.html.md#module-arioso.platforms.jen.config)     | Jen platform configuration. |


# _autosummary/arioso.platforms.jen.adapter.html.md

# arioso.platforms.jen.adapter

Jen adapter via REST API.

### Classes

| [`Adapter`](_autosummary/arioso.platforms.jen.adapter.html.md#arioso.platforms.jen.adapter.Adapter)(config)   | Adapter for Jen music generation.   |
|--------------------------------------------------------------------|-------------------------------------|

### *class* arioso.platforms.jen.adapter.Adapter(config)

Bases: `BaseRestAdapter`

Adapter for Jen music generation.

#### generate(prompt, `*`, duration=30, output_format='mp3', continue_from='', \*\*kwargs)

Generate music via Jen.

* **Parameters:**
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Text description of desired music.
  * **duration** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Track duration in seconds.
  * **output_format** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Output format (‘mp3’ or ‘wav’).
  * **continue_from** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Track ID or URL to extend from.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)]
* **Returns:**
  List containing a single Song object.


# _autosummary/arioso.platforms.jen.config.html.md

# arioso.platforms.jen.config

Jen platform configuration.


# _autosummary/arioso.platforms.loudly.html.md

# arioso.platforms.loudly

Loudly platform for arioso.

### Modules

| [`adapter`](_autosummary/arioso.platforms.loudly.adapter.html.md#module-arioso.platforms.loudly.adapter)   | Loudly adapter via REST API.   |
|---------------------------------------------------------------------------------------------------|--------------------------------|
| [`config`](_autosummary/arioso.platforms.loudly.config.html.md#module-arioso.platforms.loudly.config)     | Loudly platform configuration. |


# _autosummary/arioso.platforms.loudly.adapter.html.md

# arioso.platforms.loudly.adapter

Loudly adapter via REST API.

### Classes

| [`Adapter`](_autosummary/arioso.platforms.loudly.adapter.html.md#arioso.platforms.loudly.adapter.Adapter)(config)   | Adapter for Loudly music generation.   |
|--------------------------------------------------------------------|----------------------------------------|

### *class* arioso.platforms.loudly.adapter.Adapter(config)

Bases: `BaseRestAdapter`

Adapter for Loudly music generation.

Loudly may return the audio URL directly or require polling,
depending on the generation complexity.

#### generate(prompt, `*`, duration=30, genre='', bpm=None, key='', energy=None, instruments=None, structure=None, wait_for_completion=True, poll_interval=5.0, timeout=300.0, \*\*kwargs)

Generate music via Loudly.

* **Parameters:**
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Text description of desired music.
  * **duration** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Track duration in seconds.
  * **genre** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Genre tag (50+ options available).
  * **bpm** ([`int`](https://docs.python.org/3/builtins/functions.html#int) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Tempo in beats per minute.
  * **key** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Musical key (e.g. ‘C major’).
  * **energy** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Energy level (0-1).
  * **instruments** ([`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – List of instruments (up to 7).
  * **structure** ([`list`](https://docs.python.org/3/builtins/stdtypes.html#list) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Song section structure.
  * **wait_for_completion** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, poll until audio is ready.
  * **poll_interval** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Seconds between status checks.
  * **timeout** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Max seconds to wait for completion.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)]
* **Returns:**
  List containing a single Song object.


# _autosummary/arioso.platforms.loudly.config.html.md

# arioso.platforms.loudly.config

Loudly platform configuration.


# _autosummary/arioso.platforms.lyria2.html.md

# arioso.platforms.lyria2

Google Lyria 2 platform for arioso.

### Modules

| [`adapter`](_autosummary/arioso.platforms.lyria2.adapter.html.md#module-arioso.platforms.lyria2.adapter)   | Google Lyria 2 adapter.                |
|---------------------------------------------------------------------------------------------------|----------------------------------------|
| [`config`](_autosummary/arioso.platforms.lyria2.config.html.md#module-arioso.platforms.lyria2.config)     | Google Lyria 2 platform configuration. |


# _autosummary/arioso.platforms.lyria2.adapter.html.md

# arioso.platforms.lyria2.adapter

Google Lyria 2 adapter.

Uses the `google-cloud-aiplatform` SDK when available, falling back to
raw REST calls against the Vertex AI prediction endpoint.

### Classes

| [`Adapter`](_autosummary/arioso.platforms.lyria2.adapter.html.md#arioso.platforms.lyria2.adapter.Adapter)(config)   | Google Lyria 2 adapter with SDK-first, REST-fallback strategy.   |
|--------------------------------------------------------------------|------------------------------------------------------------------|

### *class* arioso.platforms.lyria2.adapter.Adapter(config)

Bases: `BaseRestAdapter`

Google Lyria 2 adapter with SDK-first, REST-fallback strategy.

#### generate(prompt, `*`, negative_prompt='', seed=None, model='lyria-002', batch_size=1, \*\*kwargs)

Generate music using Google Lyria 2.

* **Parameters:**
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Text description of desired music.
  * **negative_prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Elements to avoid in the generation.
  * **seed** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Random seed for reproducibility.
  * **model** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Model version identifier.
  * **batch_size** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Number of samples to generate.
* **Return type:**
  [`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)
* **Returns:**
  A Song with WAV audio bytes (fixed 30 s duration at 48 kHz).


# _autosummary/arioso.platforms.lyria2.config.html.md

# arioso.platforms.lyria2.config

Google Lyria 2 platform configuration.


# _autosummary/arioso.platforms.lyria_rt.html.md

# arioso.platforms.lyria_rt

Google Lyria RealTime platform for arioso.

### Modules

| [`adapter`](_autosummary/arioso.platforms.lyria_rt.adapter.html.md#module-arioso.platforms.lyria_rt.adapter)   | Google Lyria RealTime adapter using the google-genai SDK.   |
|-----------------------------------------------------------------------------------------------------|-------------------------------------------------------------|
| [`config`](_autosummary/arioso.platforms.lyria_rt.config.html.md#module-arioso.platforms.lyria_rt.config)     | Google Lyria RealTime platform configuration.               |


# _autosummary/arioso.platforms.lyria_rt.adapter.html.md

# arioso.platforms.lyria_rt.adapter

Google Lyria RealTime adapter using the google-genai SDK.

### Classes

| [`Adapter`](_autosummary/arioso.platforms.lyria_rt.adapter.html.md#arioso.platforms.lyria_rt.adapter.Adapter)(config)   | Lyria RealTime adapter using streaming music sessions.   |
|--------------------------------------------------------------------|----------------------------------------------------------|

### *class* arioso.platforms.lyria_rt.adapter.Adapter(config)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Lyria RealTime adapter using streaming music sessions.

Creates a live music session via the `google-genai` SDK, sends a
prompt, collects PCM audio chunks for a configurable duration, and
returns them as a single `Song`.

#### generate(prompt, `*`, duration=10.0, bpm=None, key=None, energy=None, brightness=None, guidance=4.0, temperature=1.1, top_k=40, seed=None, prompt_weight=None, \*\*kwargs)

Generate music using a Lyria RealTime streaming session.

* **Parameters:**
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Text description of desired music.
  * **duration** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Seconds of audio to collect from the stream.
  * **bpm** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Beats per minute (60-200).
  * **key** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Musical scale (e.g. `"C_MAJOR"`).
  * **energy** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Density / energy level (0-1).
  * **brightness** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Spectral brightness (0-1).
  * **guidance** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Guidance strength (0-6).
  * **temperature** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Sampling temperature (0-3).
  * **top_k** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Top-k sampling (1-1000).
  * **seed** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Random seed for reproducibility (0-2.1B).
  * **prompt_weight** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Weight applied to the WeightedPrompt.
* **Return type:**
  [`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)
* **Returns:**
  A Song with PCM audio bytes at 48 kHz.


# _autosummary/arioso.platforms.lyria_rt.config.html.md

# arioso.platforms.lyria_rt.config

Google Lyria RealTime platform configuration.


# _autosummary/arioso.platforms.magenta_rt.html.md

# arioso.platforms.magenta_rt

Magenta RealTime 2 platform (local, MLX) for arioso.

### Modules

| [`adapter`](_autosummary/arioso.platforms.magenta_rt.adapter.html.md#module-arioso.platforms.magenta_rt.adapter)   | Magenta RealTime 2 adapter: offline renders from a worker in magenta-rt's own environment.   |
|-------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------|
| [`config`](_autosummary/arioso.platforms.magenta_rt.config.html.md#module-arioso.platforms.magenta_rt.config)     | Magenta RealTime 2 platform configuration (local MLX runtime, Apple Silicon).                |


# _autosummary/arioso.platforms.magenta_rt.adapter.html.md

# arioso.platforms.magenta_rt.adapter

Magenta RealTime 2 adapter: offline renders from a worker in magenta-rt’s own environment.

The model loads once, in a `Worker` running
`arioso/_workers/magenta_rt_worker.py` with the runtime’s Python (MLX pinned below 0.32, which arioso’s environment
need not share). Style comes from the text `prompt` or a `reference_audio` clip; there
is no tempo control beyond the words, and no seed (the sampler is not seedable).

### Classes

| [`Adapter`](_autosummary/arioso.platforms.magenta_rt.adapter.html.md#arioso.platforms.magenta_rt.adapter.Adapter)([config, make_worker])   | Local Magenta RealTime 2 (MLX) adapter.   |
|-----------------------------------------------------------------------------------|-------------------------------------------|

### *class* arioso.platforms.magenta_rt.adapter.Adapter(config=None, \*, make_worker=<class 'ps.isolated.Worker'>)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Local Magenta RealTime 2 (MLX) adapter.

#### close()

Stop the worker (the loaded model is released).

#### generate(prompt, `*`, duration=10.0, model='mrt2_small', temperature=1.3, top_k=40, guidance=3.0, reference_audio=None, \*\*kwargs)

Render `duration` seconds in the style of `prompt` (or of `reference_audio`).

* **Parameters:**
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Style text (genre, instruments, mood; tempo only as words).
  * **duration** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Seconds of audio (25 frames a second).
  * **model** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `"mrt2_small"` (real time on M1-class Macs) or `"mrt2_base"`.
  * **temperature** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Sampling temperature.
  * **top_k** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Top-k sampling.
  * **guidance** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – CFG scale on the style embedding.
  * **reference_audio** – A clip whose style replaces the text prompt’s.
* **Returns:**
  A complete Song (48 kHz stereo wav).


# _autosummary/arioso.platforms.magenta_rt.config.html.md

# arioso.platforms.magenta_rt.config

Magenta RealTime 2 platform configuration (local MLX runtime, Apple Silicon).

`magenta-rt[mlx]` (Apache-2.0 code) with the exported `.mlxfn` models; weights
CC-BY-4.0 (Google claims no rights in generated outputs). `mlx<0.32` is pinned because
MLX 0.32 cannot load the exported functions (magenta/magenta-realtime#103). Verified
against `magenta_rt/mlx/generate.py` of magenta-rt on 2026-11-10. Offline renders only:
the streaming state is not exposed yet.


# _autosummary/arioso.platforms.mubert.html.md

# arioso.platforms.mubert

Mubert platform for arioso.

### Modules

| [`adapter`](_autosummary/arioso.platforms.mubert.adapter.html.md#module-arioso.platforms.mubert.adapter)   | Mubert adapter via REST API.   |
|---------------------------------------------------------------------------------------------------|--------------------------------|
| [`config`](_autosummary/arioso.platforms.mubert.config.html.md#module-arioso.platforms.mubert.config)     | Mubert platform configuration. |


# _autosummary/arioso.platforms.mubert.adapter.html.md

# arioso.platforms.mubert.adapter

Mubert adapter via REST API.

### Classes

| [`Adapter`](_autosummary/arioso.platforms.mubert.adapter.html.md#arioso.platforms.mubert.adapter.Adapter)(config)   | Adapter for Mubert music generation.   |
|--------------------------------------------------------------------|----------------------------------------|

### *class* arioso.platforms.mubert.adapter.Adapter(config)

Bases: `BaseRestAdapter`

Adapter for Mubert music generation.

Mubert uses a two-step flow: POST to /RecordTrackTTM to start a task,
then poll until the download_link becomes available.

#### generate(prompt, `*`, duration=30, output_format='mp3', bitrate=320, energy=None, wait_for_completion=True, poll_interval=5.0, timeout=300.0, \*\*kwargs)

Generate music via Mubert.

* **Parameters:**
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Text description of desired music.
  * **duration** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Track duration in seconds (15-1500).
  * **output_format** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Output format (‘mp3’ or ‘wav’).
  * **bitrate** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Audio bitrate (128 or 320).
  * **energy** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Energy level 0-1 (coerced to low/medium/high).
  * **wait_for_completion** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, poll until audio is ready.
  * **poll_interval** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Seconds between status checks.
  * **timeout** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Max seconds to wait for completion.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)]
* **Returns:**
  List containing a single Song object.


# _autosummary/arioso.platforms.mubert.config.html.md

# arioso.platforms.mubert.config

Mubert platform configuration.


# _autosummary/arioso.platforms.musicgen.html.md

# arioso.platforms.musicgen

MusicGen platform for arioso.

### Modules

| [`adapter`](_autosummary/arioso.platforms.musicgen.adapter.html.md#module-arioso.platforms.musicgen.adapter)   | MusicGen adapter using MLX (text, Apple Silicon), audiocraft or transformers.   |
|-----------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------|
| [`backends`](_autosummary/arioso.platforms.musicgen.backends.html.md#module-arioso.platforms.musicgen.backends) | The ways to run MusicGen, behind one interface (thorwhalen/arioso#31, #54).     |
| [`config`](_autosummary/arioso.platforms.musicgen.config.html.md#module-arioso.platforms.musicgen.config)     | MusicGen platform configuration.                                                |


# _autosummary/arioso.platforms.musicgen.adapter.html.md

# arioso.platforms.musicgen.adapter

MusicGen adapter using MLX (text, Apple Silicon), audiocraft or transformers.

The adapter holds the modes; `backends.py` holds how each library runs them.

Supports text-to-music generation and, via `facebook/musicgen-melody`,
melody-conditioned generation (the `melody` affordance / `arioso.enhance`
stage): the output follows the pitch contour of an input audio while taking its
style from the text prompt.

It also *continues* a recording (the `continue_from` affordance): the last
`prompt_seconds` of the audio are fed to the model as an audio prompt and it
generates what comes next, chained over `rounds` calls for longer extensions.
This is the local fallback for extending audio that a hosted extend route
refuses (`sunoapi.upload_extend` rejects uploads matching a catalogued
composition; thorwhalen/arioso#29).

### Module Attributes

| [`WINDOW_SECONDS`](_autosummary/arioso.platforms.musicgen.adapter.html.md#arioso.platforms.musicgen.adapter.WINDOW_SECONDS)         | an audio prompt plus the new audio it generates must fit in it (transformers caps generation at 1500 frames).                                         |
|-------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`MIN_EXTEND_SECONDS`](_autosummary/arioso.platforms.musicgen.adapter.html.md#arioso.platforms.musicgen.adapter.MIN_EXTEND_SECONDS)     | The shortest extension (and room left beside the prompt) [`Adapter.extend_audio()`](_autosummary/arioso.platforms.musicgen.adapter.html.md#arioso.platforms.musicgen.adapter.Adapter.extend_audio) takes.               |
| [`SEAM_CROSSFADE_SECONDS`](_autosummary/arioso.platforms.musicgen.adapter.html.md#arioso.platforms.musicgen.adapter.SEAM_CROSSFADE_SECONDS) | Crossfade from the original audio into the model's re-decoded prompt at each seam, hiding the codec's reconstruction error there (a click otherwise). |

### Classes

| [`Adapter`](_autosummary/arioso.platforms.musicgen.adapter.html.md#arioso.platforms.musicgen.adapter.Adapter)(config, \*[, backend_for, load_backend])   | MusicGen adapter with lazy model loading.   |
|-----------------------------------------------------------------------------------------------------|---------------------------------------------|

### *class* arioso.platforms.musicgen.adapter.Adapter(config, `*`, backend_for=None, load_backend=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

MusicGen adapter with lazy model loading.

`backend_for` (model variant -> backend class) chooses the library without
loading weights (`select_backend_class()`: MLX for text takes on Apple Silicon when
its runtime is installed, else `audiocraft` when it imports, else `transformers`);
a chooser that takes a `task` keyword is told the task. The chosen class is
asked what it can do (`can_continue`) and then loads the weights, so the class
that answers is the class that loads. `load_backend` (model variant ->
`Backend`) replaces the choice and the loading together: nothing is asked
before it loads, and the backend it returns is on its own.

#### extend_audio(audio, `*`, seconds=None, prompt='', continue_at=None, prompt_seconds=10.0, model='facebook/musicgen-small', temperature=1.0, top_k=250, top_p=0.0, guidance=3.0)

`arioso.extend()` on MusicGen: `seconds` (default 10) of continuation,
in as many rounds as its window needs. The one Song is the input followed by the
continuation.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)]

#### generate(prompt, `*`, duration=8.0, temperature=1.0, top_k=250, top_p=0.0, guidance=3.0, model='facebook/musicgen-small', melody=None, continue_from=None, continue_at=None, prompt_seconds=10.0, extend_seconds=None, rounds=1, \*\*kwargs)

Generate music from a text prompt, optionally following a melody or
continuing a recording.

* **Parameters:**
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Text description of desired music.
  * **duration** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Length in seconds.
  * **temperature** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Sampling randomness.
  * **top_k** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Top-k sampling parameter.
  * **top_p** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Top-p nucleus sampling.
  * **guidance** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Classifier-free guidance scale.
  * **model** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Model variant name (e.g. ‘facebook/musicgen-small’). When a
    `melody` is supplied and `model` isn’t already a melody
    variant, it is switched to `facebook/musicgen-melody`.
  * **melody** – Optional input audio whose pitch contour the output follows
    (a Song/AudioResult/bytes/path/(array, sample_rate)/waveform).
    This is the `arioso.enhance` path for musicgen.
  * **continue_from** – Optional audio to extend, in any of the forms
    `melody` accepts. The result is this audio followed by its
    continuation (mono, at the model’s sample rate); the
    continuation alone is in `metadata['continuation']`. Each
    seam crossfades over 10 ms into the model’s re-decoded prompt,
    so join the result, not the original plus the continuation.
  * **continue_at** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Continue from this time (seconds) in
    `continue_from` instead of from its end; what follows it is
    dropped.
  * **prompt_seconds** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Length of the tail of the audio fed to the model as
    the prompt for each round.
  * **extend_seconds** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – New audio per round, in seconds (default
    `duration`). `prompt_seconds + extend_seconds` must fit in
    [`WINDOW_SECONDS`](_autosummary/arioso.platforms.musicgen.adapter.html.md#arioso.platforms.musicgen.adapter.WINDOW_SECONDS).
  * **rounds** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Number of chained continuation calls, each prompted by the
    tail of the audio so far, so the extension totals
    `rounds * extend_seconds`.
* **Return type:**
  [`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)
* **Returns:**
  A Song with audio_array populated.

### arioso.platforms.musicgen.adapter.MIN_EXTEND_SECONDS *= 1.0*

The shortest extension (and room left beside the prompt) [`Adapter.extend_audio()`](_autosummary/arioso.platforms.musicgen.adapter.html.md#arioso.platforms.musicgen.adapter.Adapter.extend_audio) takes.

### arioso.platforms.musicgen.adapter.SEAM_CROSSFADE_SECONDS *= 0.01*

Crossfade from the original audio into the model’s re-decoded prompt at each
seam, hiding the codec’s reconstruction error there (a click otherwise).

### arioso.platforms.musicgen.adapter.WINDOW_SECONDS *= 30.0*

an audio prompt plus the new audio it
generates must fit in it (transformers caps generation at 1500 frames).

* **Type:**
  MusicGen’s context window in seconds


# _autosummary/arioso.platforms.musicgen.backends.html.md

# arioso.platforms.musicgen.backends

The ways to run MusicGen, behind one interface (thorwhalen/arioso#31, #54).

The adapter holds the modes (text, melody, continuation: window checks, chaining, splicing); a
backend holds what one library needs to load a model and run it in each of them. `audiocraft`
is Meta’s library, `transformers` the HuggingFace port, and `mlx` Apple’s MLX port
(`ml-explore/mlx-examples`), which runs in its own environment through a worker and only
does text. Each backend wraps a model that is already loaded, so building one is free;
`load` is what loads one.

Which one runs ([`select_backend_class()`](_autosummary/arioso.platforms.musicgen.backends.html.md#arioso.platforms.musicgen.backends.select_backend_class)): `$ARIOSO_MUSICGEN_BACKEND` when set; else
MLX for a text take on Apple Silicon when its runtime is installed; else audiocraft when it
imports; else transformers. On Apple Silicon, transformers runs on the CPU unless
`$ARIOSO_TORCH_DEVICE` says otherwise: on MPS it was 15-30x slower and grew Metal memory
on every decoding step (42 GB after three 10 s clips on an M1 Max).

audiocraft and transformers return the model’s own layout for text and melody,
`(channels, frames)` from audiocraft and `(frames,)` from transformers’ first channel, and
mono for a continuation; MLX returns `(frames,)`.

### Module Attributes

| [`DEFAULT_FRAME_RATE`](_autosummary/arioso.platforms.musicgen.backends.html.md#arioso.platforms.musicgen.backends.DEFAULT_FRAME_RATE)   | Codec frames per second, used when a model does not report its own.                   |
|-----------------------------------------------------------------------|---------------------------------------------------------------------------------------|
| [`BACKEND_ENV_VAR`](_autosummary/arioso.platforms.musicgen.backends.html.md#arioso.platforms.musicgen.backends.BACKEND_ENV_VAR)      | `audiocraft`, `transformers` or `mlx`.                                                |
| [`MLX_MAX_SECONDS`](_autosummary/arioso.platforms.musicgen.backends.html.md#arioso.platforms.musicgen.backends.MLX_MAX_SECONDS)      | MusicGen's context in seconds (1500 frames); the MLX port does not stop there itself. |
| [`MLX_CHECKPOINTS`](_autosummary/arioso.platforms.musicgen.backends.html.md#arioso.platforms.musicgen.backends.MLX_CHECKPOINTS)      | The checkpoints the MLX port loads.                                                   |
| [`TASKS`](_autosummary/arioso.platforms.musicgen.backends.html.md#arioso.platforms.musicgen.backends.TASKS)                | plain text, follow a melody, or continue audio.                                       |
| [`BACKENDS`](_autosummary/arioso.platforms.musicgen.backends.html.md#arioso.platforms.musicgen.backends.BACKENDS)             | The backends by the name `$ARIOSO_MUSICGEN_BACKEND` takes.                            |

### Functions

| [`select_backend_class`](_autosummary/arioso.platforms.musicgen.backends.html.md#arioso.platforms.musicgen.backends.select_backend_class)(model_variant, \*[, task])   | The library that runs `model_variant` for `task` (see the module docstring).   |
|----------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------|

### Classes

| [`AudiocraftBackend`](_autosummary/arioso.platforms.musicgen.backends.html.md#arioso.platforms.musicgen.backends.AudiocraftBackend)(model)                          | A loaded `audiocraft.models.MusicGen`.                                              |
|----------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------|
| [`Backend`](_autosummary/arioso.platforms.musicgen.backends.html.md#arioso.platforms.musicgen.backends.Backend)(\*args, \*\*kwargs)                       | What the adapter needs from a library that runs a loaded MusicGen model.            |
| [`MlxBackend`](_autosummary/arioso.platforms.musicgen.backends.html.md#arioso.platforms.musicgen.backends.MlxBackend)(worker, model_variant, info)           | MusicGen on MLX, in the `mlx-examples` runtime's own process (text only).           |
| [`Sampling`](_autosummary/arioso.platforms.musicgen.backends.html.md#arioso.platforms.musicgen.backends.Sampling)(\*, temperature, top_k, top_p, guidance) | Sampling settings shared by every MusicGen mode.                                    |
| [`TransformersBackend`](_autosummary/arioso.platforms.musicgen.backends.html.md#arioso.platforms.musicgen.backends.TransformersBackend)(model, processor)             | A loaded transformers `Musicgen(Melody)ForConditionalGeneration` and its processor. |

### *class* arioso.platforms.musicgen.backends.AudiocraftBackend(model)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A loaded `audiocraft.models.MusicGen`.

#### *classmethod* can_continue(model_variant)

Every checkpoint takes an audio prompt to extend.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### continuation(prompt, tail, `*`, seconds, sampling)

Continue `tail` (mono, at `sample_rate`) by `seconds`.

* **Parameters:**
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Text description of the music.
  * **tail** (`ndarray`) – The audio prompt to continue.
  * **seconds** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Length of new audio to generate after `tail`.
  * **sampling** ([`Sampling`](_autosummary/arioso.platforms.musicgen.backends.html.md#arioso.platforms.musicgen.backends.Sampling)) – Sampling settings.
* **Return type:**
  `ndarray`
* **Returns:**
  The re-decoded `tail` followed by the new audio, mono.

#### *property* frame_rate *: [int](https://docs.python.org/3/builtins/functions.html#int)*

Codec frames per second (50 for every MusicGen checkpoint).

#### *classmethod* load(model_variant)

Load `model_variant` (e.g. `'facebook/musicgen-small'`) with audiocraft.

* **Parameters:**
  **model_variant** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – A MusicGen checkpoint name.
* **Return type:**
  [`AudiocraftBackend`](_autosummary/arioso.platforms.musicgen.backends.html.md#arioso.platforms.musicgen.backends.AudiocraftBackend)
* **Returns:**
  The backend wrapping the loaded model.
* **Raises:**
  [**ImportError**](https://docs.python.org/3/builtins/exceptions.html#ImportError) – If audiocraft is not installed.

#### melody(prompt, ref, `*`, seconds, sampling)

Generate from a text prompt, following the chroma of `ref`.

* **Parameters:**
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Text description of the music.
  * **ref** (`AudioRef`) – The audio whose melody to follow.
  * **seconds** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Length to generate.
  * **sampling** ([`Sampling`](_autosummary/arioso.platforms.musicgen.backends.html.md#arioso.platforms.musicgen.backends.Sampling)) – Sampling settings.
* **Return type:**
  `ndarray`
* **Returns:**
  The audio, `(channels, frames)`.

#### *property* sample_rate *: [int](https://docs.python.org/3/builtins/functions.html#int)*

Output samples per second.

#### text(prompt, `*`, seconds, sampling)

Generate from a text prompt.

* **Parameters:**
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Text description of the music.
  * **seconds** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Length to generate.
  * **sampling** ([`Sampling`](_autosummary/arioso.platforms.musicgen.backends.html.md#arioso.platforms.musicgen.backends.Sampling)) – Sampling settings.
* **Return type:**
  `ndarray`
* **Returns:**
  The audio, `(channels, frames)`.

### arioso.platforms.musicgen.backends.BACKENDS *= {'audiocraft': <class 'arioso.platforms.musicgen.backends.AudiocraftBackend'>, 'mlx': <class 'arioso.platforms.musicgen.backends.MlxBackend'>, 'transformers': <class 'arioso.platforms.musicgen.backends.TransformersBackend'>}*

The backends by the name `$ARIOSO_MUSICGEN_BACKEND` takes.

### arioso.platforms.musicgen.backends.BACKEND_ENV_VAR *= 'ARIOSO_MUSICGEN_BACKEND'*

`audiocraft`, `transformers` or `mlx`.

* **Type:**
  Forces a backend

### *class* arioso.platforms.musicgen.backends.Backend(\*args, \*\*kwargs)

Bases: [`Protocol`](https://docs.python.org/3/library/typing.html#typing.Protocol)

What the adapter needs from a library that runs a loaded MusicGen model.

#### *classmethod* can_continue(model_variant)

Whether this library can continue audio with `model_variant` (cheap: loads nothing).

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### continuation(prompt, tail, `*`, seconds, sampling)

The re-decoded `tail` and `seconds` after it, mono.

* **Return type:**
  `ndarray`

#### *property* frame_rate *: [int](https://docs.python.org/3/builtins/functions.html#int)*

Codec frames per second.

#### melody(prompt, ref, `*`, seconds, sampling)

`seconds` of audio for `prompt` that follows the chroma of `ref`.

* **Return type:**
  `ndarray`

#### *property* sample_rate *: [int](https://docs.python.org/3/builtins/functions.html#int)*

Output samples per second.

#### text(prompt, `*`, seconds, sampling)

`seconds` of audio for the text `prompt`.

* **Return type:**
  `ndarray`

### arioso.platforms.musicgen.backends.DEFAULT_FRAME_RATE *= 50*

Codec frames per second, used when a model does not report its own.

### arioso.platforms.musicgen.backends.MLX_CHECKPOINTS *= frozenset({'facebook/musicgen-large', 'facebook/musicgen-medium', 'facebook/musicgen-small'})*

The checkpoints the MLX port loads.

### arioso.platforms.musicgen.backends.MLX_MAX_SECONDS *= 30.0*

MusicGen’s context in seconds (1500 frames); the MLX port does not stop there itself.

### *class* arioso.platforms.musicgen.backends.MlxBackend(worker, model_variant, info)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

MusicGen on MLX, in the `mlx-examples` runtime’s own process (text only).

The model lives in a `Worker` running
`arioso/_workers/musicgen_mlx_worker.py`; audio comes back through a `.npy` file.
`top_p` has no MLX counterpart (a non-zero one is warned about and ignored).

#### *classmethod* available(model_variant)

Apple Silicon, a supported checkpoint, and the runtime installed at its pinned commit.

A runtime at another commit (or with edits) is not available: a warning says
how to move it, and selection falls back to the next backend rather than
failing a take that another backend can make.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### *classmethod* can_continue(model_variant)

No: the MLX port generates from text only.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### close()

Stop the worker (the model is released).

#### continuation(prompt, tail, `*`, seconds, sampling)

Not on MLX: the selection sends continuations to another backend.

#### *property* frame_rate *: [int](https://docs.python.org/3/builtins/functions.html#int)*

Codec frames per second.

#### *classmethod* load(model_variant, `*`, make_worker=None)

Start the worker and load `model_variant` in it.

* **Raises:**
  * [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – For a checkpoint the MLX port does not run.
  * **arioso._isolated.RuntimeNotInstalled** – With the commands that install it.
* **Return type:**
  [`MlxBackend`](_autosummary/arioso.platforms.musicgen.backends.html.md#arioso.platforms.musicgen.backends.MlxBackend)

#### melody(prompt, ref, `*`, seconds, sampling)

Not on MLX: the selection sends melody takes to another backend.

#### *static* runtime()

The `mlx-examples` runtime (see the musicgen config’s `mlx_runtime`).

#### *property* sample_rate *: [int](https://docs.python.org/3/builtins/functions.html#int)*

Output samples per second.

#### *classmethod* supports(model_variant)

Whether the MLX port runs `model_variant`: Meta’s mono text checkpoints only
(the port reads their audiocraft `state_dict.bin`; fine-tunes in transformers
format have none).

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### text(prompt, `*`, seconds, sampling)

`seconds` of mono audio for `prompt`, `(frames,)`.

* **Return type:**
  `ndarray`

### *class* arioso.platforms.musicgen.backends.Sampling(`*`, temperature, top_k, top_p, guidance)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Sampling settings shared by every MusicGen mode.

### arioso.platforms.musicgen.backends.TASKS *= ('text', 'melody', 'continuation')*

plain text, follow a melody, or continue audio.

* **Type:**
  What a backend is asked to do

### *class* arioso.platforms.musicgen.backends.TransformersBackend(model, processor)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A loaded transformers `Musicgen(Melody)ForConditionalGeneration` and its processor.

#### *property* audio_channels *: [int](https://docs.python.org/3/builtins/functions.html#int)*

Channels the decoder generates (2 for the stereo checkpoints); 1 when its
config does not say, or it has none.

#### *classmethod* can_continue(model_variant)

Not a melody checkpoint: its audio input is melody chroma, not a prompt to extend.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### continuation(prompt, tail, `*`, seconds, sampling)

Continue `tail` (mono, at `sample_rate`) by `seconds`.

* **Parameters:**
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Text description of the music.
  * **tail** (`ndarray`) – The audio prompt to continue (duplicated for a stereo model).
  * **seconds** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Length of new audio to generate after `tail`.
  * **sampling** ([`Sampling`](_autosummary/arioso.platforms.musicgen.backends.html.md#arioso.platforms.musicgen.backends.Sampling)) – Sampling settings.
* **Return type:**
  `ndarray`
* **Returns:**
  The re-decoded `tail` followed by the new audio, mono.

#### *property* delay_frames *: [int](https://docs.python.org/3/builtins/functions.html#int)*

Frames the codebook delay pattern consumes from `max_new_tokens` (3 for the
4-codebook checkpoints), so a call yields the seconds asked for.

#### *property* frame_rate *: [int](https://docs.python.org/3/builtins/functions.html#int)*

Codec frames per second (50 for every MusicGen checkpoint).

#### *classmethod* load(model_variant)

Load `model_variant` and its processor with transformers, on `_transformers_device()`.

* **Parameters:**
  **model_variant** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – A MusicGen checkpoint name; a melody variant gets the
  melody-specific model class.
* **Return type:**
  [`TransformersBackend`](_autosummary/arioso.platforms.musicgen.backends.html.md#arioso.platforms.musicgen.backends.TransformersBackend)
* **Returns:**
  The backend wrapping the loaded model and processor.

#### melody(prompt, ref, `*`, seconds, sampling)

Generate from a text prompt, following the chroma of `ref`.

* **Parameters:**
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Text description of the music.
  * **ref** (`AudioRef`) – The audio whose melody to follow, resampled to the processor’s rate.
  * **seconds** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Length to generate.
  * **sampling** ([`Sampling`](_autosummary/arioso.platforms.musicgen.backends.html.md#arioso.platforms.musicgen.backends.Sampling)) – Sampling settings.
* **Return type:**
  `ndarray`
* **Returns:**
  The first channel of the audio, `(frames,)`.

#### *property* sample_rate *: [int](https://docs.python.org/3/builtins/functions.html#int)*

Output samples per second.

#### text(prompt, `*`, seconds, sampling)

Generate from a text prompt.

* **Parameters:**
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Text description of the music.
  * **seconds** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Length to generate.
  * **sampling** ([`Sampling`](_autosummary/arioso.platforms.musicgen.backends.html.md#arioso.platforms.musicgen.backends.Sampling)) – Sampling settings.
* **Return type:**
  `ndarray`
* **Returns:**
  The first channel of the audio, `(frames,)`.

### arioso.platforms.musicgen.backends.select_backend_class(model_variant, `*`, task='text')

The library that runs `model_variant` for `task` (see the module docstring).

Loads no checkpoint, so it can be asked before a multi-GB one is read; a present but
broken audiocraft install falls back like a missing one.

* **Return type:**
  [`type`](https://docs.python.org/3/builtins/functions.html#type)[[`Backend`](_autosummary/arioso.platforms.musicgen.backends.html.md#arioso.platforms.musicgen.backends.Backend)]


# _autosummary/arioso.platforms.musicgen.config.html.md

# arioso.platforms.musicgen.config

MusicGen platform configuration.


# _autosummary/arioso.platforms.riffusion.html.md

# arioso.platforms.riffusion

Riffusion platform for arioso.

### Modules

| [`adapter`](_autosummary/arioso.platforms.riffusion.adapter.html.md#module-arioso.platforms.riffusion.adapter)   | Riffusion adapter using the riffusion library or diffusers fallback.   |
|------------------------------------------------------------------------------------------------------|------------------------------------------------------------------------|
| [`config`](_autosummary/arioso.platforms.riffusion.config.html.md#module-arioso.platforms.riffusion.config)     | Riffusion platform configuration.                                      |


# _autosummary/arioso.platforms.riffusion.adapter.html.md

# arioso.platforms.riffusion.adapter

Riffusion adapter using the riffusion library or diffusers fallback.

### Classes

| [`Adapter`](_autosummary/arioso.platforms.riffusion.adapter.html.md#arioso.platforms.riffusion.adapter.Adapter)(config)   | Riffusion adapter with dual backend support.   |
|--------------------------------------------------------------------|------------------------------------------------|

### *class* arioso.platforms.riffusion.adapter.Adapter(config)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Riffusion adapter with dual backend support.

Tries the `riffusion` library first for full spectrogram-to-audio
support.  Falls back to the `diffusers` StableDiffusion pipeline
which generates a spectrogram image and converts it to audio via
inverse STFT.

#### generate(prompt, `*`, negative_prompt='', seed=None, guidance=7.0, num_steps=50, audio_input_strength=0.75, \*\*kwargs)

Generate audio from a text prompt via spectrogram synthesis.

* **Parameters:**
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Text description of desired music.
  * **negative_prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Elements to avoid in generation.
  * **seed** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Random seed for reproducibility.
  * **guidance** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Classifier-free guidance scale.
  * **num_steps** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Number of diffusion inference steps.
  * **audio_input_strength** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Denoising strength (0-1).
* **Return type:**
  [`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)
* **Returns:**
  A Song with audio_array populated.


# _autosummary/arioso.platforms.riffusion.config.html.md

# arioso.platforms.riffusion.config

Riffusion platform configuration.


# _autosummary/arioso.platforms.stable_audio.html.md

# arioso.platforms.stable_audio

Stable Audio Open platform for arioso.

### Modules

| [`adapter`](_autosummary/arioso.platforms.stable_audio.adapter.html.md#module-arioso.platforms.stable_audio.adapter)   | Stable Audio Open adapter using HuggingFace Diffusers.   |
|---------------------------------------------------------------------------------------------------------|----------------------------------------------------------|
| [`config`](_autosummary/arioso.platforms.stable_audio.config.html.md#module-arioso.platforms.stable_audio.config)     | Stable Audio Open platform configuration.                |


# _autosummary/arioso.platforms.stable_audio.adapter.html.md

# arioso.platforms.stable_audio.adapter

Stable Audio Open adapter using HuggingFace Diffusers.

Runs on `arioso._util.torch_device()` (CUDA, else Apple MPS, else CPU), in
float16 on CUDA only. The Stability AI repositories are gated: accept the
licence on the model’s Hugging Face page and log in before the first load.

### Module Attributes

| [`SEED_BOUND`](_autosummary/arioso.platforms.stable_audio.adapter.html.md#arioso.platforms.stable_audio.adapter.SEED_BOUND)   | Seeds are drawn below this bound when none is given, so every take records one.   |
|---------------------------------------------------------------|-----------------------------------------------------------------------------------|

### Functions

| [`load_pipeline`](_autosummary/arioso.platforms.stable_audio.adapter.html.md#arioso.platforms.stable_audio.adapter.load_pipeline)(model)               | `diffusers.StableAudioPipeline` for *model*, on the shared torch device.   |
|-------------------------------------------------------------------------------------|----------------------------------------------------------------------------|
| [`make_torch_generator`](_autosummary/arioso.platforms.stable_audio.adapter.html.md#arioso.platforms.stable_audio.adapter.make_torch_generator)(device, seed) | A `torch.Generator` on *device* seeded with *seed*.                        |

### Classes

| [`Adapter`](_autosummary/arioso.platforms.stable_audio.adapter.html.md#arioso.platforms.stable_audio.adapter.Adapter)(config, \*[, load_pipeline, ...])   | Stable Audio Open adapter with lazy model loading.   |
|----------------------------------------------------------------------------------------------|------------------------------------------------------|

### *class* arioso.platforms.stable_audio.adapter.Adapter(config, \*, load_pipeline=<function load_pipeline>, make_generator=<function make_torch_generator>)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Stable Audio Open adapter with lazy model loading.

Uses `diffusers.StableAudioPipeline` for local inference. `load_pipeline`
(model id -> pipeline) and `make_generator` ((device, seed) -> generator)
are the seams that keep tests free of torch, diffusers and the gated weights.

#### generate(prompt, `*`, negative_prompt=None, duration=10.0, num_steps=200, guidance=7.0, seed=None, batch_size=1, sampler='dpmpp-3m-sde', audio_input=None, audio_input_strength=None, model='stabilityai/stable-audio-open-1.0', \*\*kwargs)

Generate audio from a text prompt, optionally conditioned on input audio.

* **Parameters:**
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Text description of desired audio.
  * **negative_prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Text description of undesired characteristics.
  * **duration** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Length in seconds.
  * **num_steps** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Number of diffusion inference steps.
  * **guidance** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Classifier-free guidance scale.
  * **seed** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Random seed for reproducibility. When omitted, one is drawn
    and recorded in `metadata['seed']`, so every take can be redone.
  * **batch_size** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Number of waveforms to generate.
  * **sampler** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Sampler type for the diffusion process.
  * **audio_input** – Optional input audio to condition on (audio-to-audio):
    a Song/AudioResult/bytes/path/(array, sample_rate)/NumPy waveform.
    Passed to the pipeline as `initial_audio_waveforms` – i.e. the
    model continues/initializes from this audio.
  * **audio_input_strength** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Accepted for API symmetry but **ignored** –
    the diffusers `StableAudioPipeline` exposes no denoise/strength
    control (that is a stable-audio-tools/ComfyUI feature). A warning
    is emitted if a value is passed alongside `audio_input`.
  * **model** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Hugging Face id of a Stable Audio checkpoint that
    `StableAudioPipeline` loads.
* **Return type:**
  [`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)
* **Returns:**
  A Song with audio_array populated.

### arioso.platforms.stable_audio.adapter.SEED_BOUND *= 2147483648*

Seeds are drawn below this bound when none is given, so every take records one.

### arioso.platforms.stable_audio.adapter.load_pipeline(model)

`diffusers.StableAudioPipeline` for *model*, on the shared torch device.

### arioso.platforms.stable_audio.adapter.make_torch_generator(device, seed)

A `torch.Generator` on *device* seeded with *seed*.


# _autosummary/arioso.platforms.stable_audio.config.html.md

# arioso.platforms.stable_audio.config

Stable Audio Open platform configuration.


# _autosummary/arioso.platforms.stable_audio_25.html.md

# arioso.platforms.stable_audio_25

Stable Audio 2.5 (hosted on fal.ai) platform for arioso.

### Modules

| [`adapter`](_autosummary/arioso.platforms.stable_audio_25.adapter.html.md#module-arioso.platforms.stable_audio_25.adapter)   | Stable Audio 2.5 adapter: a thin shim over the config-driven `arioso._fal.FalAdapter`.   |
|------------------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------|
| [`config`](_autosummary/arioso.platforms.stable_audio_25.config.html.md#module-arioso.platforms.stable_audio_25.config)     | Stable Audio 2.5 platform configuration (fal.ai hosted).                                 |


# _autosummary/arioso.platforms.stable_audio_25.adapter.html.md

# arioso.platforms.stable_audio_25.adapter

Stable Audio 2.5 adapter: a thin shim over the config-driven `arioso._fal.FalAdapter`.

The mapping from unified affordances to fal arguments lives in this platform’s
`config.py` (`PLATFORM_CONFIG["fal"]`); nothing here is platform-specific. The
module-level `fal_run` / `fal_upload_audio` are looked up at call time, so tests
can patch them here.

### Classes

| [`Adapter`](_autosummary/arioso.platforms.stable_audio_25.adapter.html.md#arioso.platforms.stable_audio_25.adapter.Adapter)([config])   | fal.ai Stable Audio 2.5 adapter.   |
|----------------------------------------------------------------------|------------------------------------|

### *class* arioso.platforms.stable_audio_25.adapter.Adapter(config=None)

Bases: `FalAdapter`

fal.ai Stable Audio 2.5 adapter.


# _autosummary/arioso.platforms.stable_audio_25.config.html.md

# arioso.platforms.stable_audio_25.config

Stable Audio 2.5 platform configuration (fal.ai hosted).

Live docs (verified 2026-10-03):
[https://fal.ai/models/fal-ai/stable-audio-25/text-to-audio/api](https://fal.ai/models/fal-ai/stable-audio-25/text-to-audio/api) and
[https://fal.ai/models/fal-ai/stable-audio-25/audio-to-audio/api](https://fal.ai/models/fal-ai/stable-audio-25/audio-to-audio/api)


# _autosummary/arioso.platforms.stable_audio_3.html.md

# arioso.platforms.stable_audio_3

Stable Audio 3 platform (local, Stability’s pure-MLX build) for arioso.

### Modules

| [`adapter`](_autosummary/arioso.platforms.stable_audio_3.adapter.html.md#module-arioso.platforms.stable_audio_3.adapter)   | Stable Audio 3 adapter: Stability's pure-MLX build, run as one process per take.   |
|-----------------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------|
| [`config`](_autosummary/arioso.platforms.stable_audio_3.config.html.md#module-arioso.platforms.stable_audio_3.config)     | Stable Audio 3 platform configuration (local MLX runtime, Apple Silicon).          |


# _autosummary/arioso.platforms.stable_audio_3.adapter.html.md

# arioso.platforms.stable_audio_3.adapter

Stable Audio 3 adapter: Stability’s pure-MLX build, run as one process per take.

The MLX build is a script in the `Stability-AI/stable-audio-3` checkout with its own
virtualenv (see the config’s `runtime`), so each call runs `scripts/sa3_mlx.py` there
(the small model loads in about a second, so a persistent worker would buy little) and
reads back the wav it wrote. A seed is always passed and recorded (a fresh one when none
is given). `runner=` is the process seam.

### Module Attributes

| [`DFLT_A2A_NOISE`](_autosummary/arioso.platforms.stable_audio_3.adapter.html.md#arioso.platforms.stable_audio_3.adapter.DFLT_A2A_NOISE)   | Noise level for audio-to-audio when none is given; inpainting starts from pure noise (1.0).   |
|-------------------------------------------------------------------|-----------------------------------------------------------------------------------------------|

### Classes

| [`Adapter`](_autosummary/arioso.platforms.stable_audio_3.adapter.html.md#arioso.platforms.stable_audio_3.adapter.Adapter)([config, runner, is_supported])   | Local Stable Audio 3 (MLX) adapter.   |
|--------------------------------------------------------------------------------------------|---------------------------------------|

### *class* arioso.platforms.stable_audio_3.adapter.Adapter(config=None, \*, runner=<function run_process>, is_supported=<function is_apple_silicon>)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Local Stable Audio 3 (MLX) adapter.

#### generate(prompt, `*`, duration=10.0, model='sm-music', num_steps=8, guidance=1.0, seed=None, negative_prompt=None, audio_input=None, audio_input_strength=None, inpaint_range=None, timeout=None, \*\*kwargs)

Generate `duration` seconds for `prompt`.

* **Parameters:**
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Text description (tempo and key only through the text, e.g. “100 BPM”).
  * **duration** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Seconds of audio (trimmed exactly).
  * **model** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `"sm-music"` (fast), `"sm-sfx"` (sound effects) or `"medium"`.
  * **num_steps** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Sampler steps (the models are distilled for 8).
  * **guidance** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – CFG scale; 1.0 (the default) runs no unconditional branch, so a
    `negative_prompt` acts only above 1.
  * **seed** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Seed; a fresh one is drawn and recorded when None.
  * **negative_prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – What to steer away from (needs `guidance` above 1).
  * **audio_input** – Audio to vary (audio-to-audio) or, with `inpaint_range`, to inpaint.
  * **audio_input_strength** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – How much `audio_input` shapes the output, 0-1
    (1 = follow it closely, 0 = ignore it), as for every platform. It is
    sent as the native noise level `1 - audio_input_strength`. When not
    given, the noise level is 0.7 for a variation and 1.0 for inpainting
    (which starts from noise).
  * **inpaint_range** – `(start, end)` seconds of `audio_input` to regenerate.
  * **timeout** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Seconds before the process is killed.
* **Returns:**
  A complete Song (wav bytes, array when soundfile is installed, metadata).

### arioso.platforms.stable_audio_3.adapter.DFLT_A2A_NOISE *= 0.7*

Noise level for audio-to-audio when none is given; inpainting starts from pure noise (1.0).


# _autosummary/arioso.platforms.stable_audio_3.config.html.md

# arioso.platforms.stable_audio_3.config

Stable Audio 3 platform configuration (local MLX runtime, Apple Silicon).

Stability ships the MLX build as `optimized/mlx` in `Stability-AI/stable-audio-3` (MIT
code), a script with its own small virtualenv; weights come on first use from Stability’s
ungated `stabilityai/stable-audio-3-optimized` (Stability AI Community License, plus the
Gemma terms for the T5Gemma text encoder). Verified against the checkout’s
`scripts/sa3_mlx.py` and the model card on 2026-11-10.


# _autosummary/arioso.platforms.sunoapi.html.md

# arioso.platforms.sunoapi

Suno platform (via sunoapi.org) for arioso.

### Modules

| [`adapter`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#module-arioso.platforms.sunoapi.adapter)       | Suno adapter via sunoapi.org REST API.                    |
|--------------------------------------------------------------------------------------------------------|-----------------------------------------------------------|
| [`config`](_autosummary/arioso.platforms.sunoapi.config.html.md#module-arioso.platforms.sunoapi.config)         | Suno (via sunoapi.org) platform configuration.            |
| [`library`](_autosummary/arioso.platforms.sunoapi.library.html.md#module-arioso.platforms.sunoapi.library)       | List and download the songs of your own Suno generations. |
| [`task_store`](_autosummary/arioso.platforms.sunoapi.task_store.html.md#module-arioso.platforms.sunoapi.task_store) | Local task store for Suno API requests.                   |


# _autosummary/arioso.platforms.sunoapi.adapter.html.md

# arioso.platforms.sunoapi.adapter

Suno adapter via sunoapi.org REST API.

### Module Attributes

| [`SUNO_V6_MAX_LYRICS`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.SUNO_V6_MAX_LYRICS)     | Longest lyrics the V6 family takes (docs.sunoapi.org, 2026-12).                                                                                                                                          |
|-------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`STATUS_READ_TIMEOUT_S`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.STATUS_READ_TIMEOUT_S)  | a stalled connection must not hold a wait past its limit (the wait asks again).                                                                                                                          |
| [`DFLT_TAKES`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.DFLT_TAKES)             | How many takes a generation makes, and the operations that make another number.                                                                                                                          |
| [`REPLACE_SECTION_MODELS`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.REPLACE_SECTION_MODELS) | The models `/api/v1/generate/replace-section` takes for an upload (the docs, 2026-12).                                                                                                                   |
| [`SPEECH_MODELS`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.SPEECH_MODELS)          | The models `/api/v1/generate/speech` takes.                                                                                                                                                              |
| [`VOICE_LANGUAGES`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.VOICE_LANGUAGES)        | The languages `/api/v1/voice/validate` takes.                                                                                                                                                            |
| [`VOICE_SKILLS`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.VOICE_SKILLS)           | What `/api/v1/voice/generate` takes as `singerSkillLevel`.                                                                                                                                               |
| [`SOUND_KEYS`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.SOUND_KEYS)             | The keys `/api/v1/generate/sounds` takes.                                                                                                                                                                |
| [`PERSONA_MODELS`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.PERSONA_MODELS)         | `style_persona` for a [`Adapter.persona()`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.Adapter.persona) id (Suno's default), `voice_persona` for a [`Adapter.voice()`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.Adapter.voice) id. |
| [`PERSONA_MODEL_VERSIONS`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.PERSONA_MODEL_VERSIONS) | The model versions on which `personaModel` may be sent.                                                                                                                                                  |
| [`MASHUP_MODELS`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.MASHUP_MODELS)          | The models `/api/v1/generate/mashup` takes (the live docs, 2026-12).                                                                                                                                     |

### Classes

| [`Adapter`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.Adapter)(config, \*[, task_store])   | Adapter for Suno music generation via sunoapi.org.   |
|--------------------------------------------------------------------------------------|------------------------------------------------------|

### *class* arioso.platforms.sunoapi.adapter.Adapter(config, `*`, task_store=None)

Bases: `BaseRestAdapter`

Adapter for Suno music generation via sunoapi.org.

Handles the distinction between simple generation (prompt only)
and custom generation (with lyrics/style via customMode).

The sunoapi.org API is callback-based: it returns a taskId immediately
and POSTs results to your callBackUrl when generation completes.
A no-op placeholder callback URL is used by default, so polling via
`get_status()` (or `wait_for_completion=True`) works out of the box.
Set the SUNO_CALLBACK_URL env var to a real webhook if you want push
notifications.

After calling generate(), use get_status() to poll for results, or
use generate() with wait_for_completion=True to block until audio is ready.

All generation requests and status polls are automatically recorded in a
local task store (`SunoTasks`).  Access it via the `tasks` property:

```default
adapter = Adapter(config)
adapter.tasks                # SunoTasks Mapping
adapter.tasks.last(10)       # last 10 tasks
adapter.tasks.failed()       # all failed tasks
```

#### add_instrumental(audio_source, `*`, style, title, negative_prompt, lyrics='', model='', vocal_gender='', audio_weight=None, style_weight=None, weirdness=None, variety=None, callback_url='', wait_for_completion=False, poll_interval=5.0, timeout=300.0)

Put an accompaniment under a voice or melody recording
(`/api/v1/generate/add-instrumental`). Billed.

Takes the arguments of [`add_vocals()`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.Adapter.add_vocals); `style` describes the
accompaniment (the API’s `tags`).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)]

#### add_vocals(audio_source, `*`, style, title, negative_prompt, lyrics='', model='', vocal_gender='', audio_weight=None, style_weight=None, weirdness=None, variety=None, callback_url='', wait_for_completion=False, poll_interval=5.0, timeout=300.0)

Sing over an instrumental recording (`/api/v1/generate/add-vocals`). Billed.

* **Parameters:**
  * **audio_source** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Local file path or public URL of the instrumental.
  * **style** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Music and vocal style (required by the API).
  * **title** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Song title (required by the API).
  * **negative_prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Styles or vocal traits to avoid (required by the API).
  * **lyrics** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – What to sing. A description does not belong here: it is sung.
  * **model** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Suno model version; the default model when empty.
  * **vocal_gender** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `"m"` or `"f"`.
  * **audio_weight** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – How closely to follow the source, 0-1.
  * **style_weight** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – How closely to follow `style`, 0-1.
  * **weirdness** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – How experimental the result is, 0-1.
  * **variety** ([`int`](https://docs.python.org/3/builtins/functions.html#int) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Variation between the takes, 0-4.
  * **callback_url** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Webhook URL. Defaults to SUNO_CALLBACK_URL env var.
  * **wait_for_completion** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, poll until the audio is ready.
  * **poll_interval** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Seconds between status checks.
  * **timeout** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Max seconds to wait.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)]
* **Returns:**
  List of Song objects; with `wait_for_completion=False` one pending
  Song whose id is the task id (read it with [`get_status()`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.Adapter.get_status)).

#### boost_style(content)

Suno’s expansion of a brief style description (`/api/v1/style/generate`).

Answered at once, with no task to poll. Billed by Suno.

* **Parameters:**
  **content** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The style to enhance, e.g. `"Pop, Mysterious"`.
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
* **Returns:**
  The richer description, ready to pass as `genre`/`style`.

#### clip_model(clip, `*`, task_id=None)

The model that made a Suno clip, from the local task store; `None` if the
clip’s generation is not recorded on this machine.

Extending a clip must use its model (Suno’s rule), so a caller can check this
first and choose another route (`upload_extend`) when it is `None`.

* **Parameters:**
  * **clip** – A complete sunoapi `Song` or its audio id.
  * **task_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The generation’s task id, when known (faster than the search).
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### convert_to_wav(clip=None, `*`, task_id='', audio_id='', wait_for_completion=True, poll_interval=5.0, timeout=600.0)

A WAV of a Suno track or stem (`/api/v1/wav/generate`; billed by Suno).

* **Parameters:**
  * **clip** – A finished Suno `Song`; else give `task_id` and `audio_id`.
    For a separated stem: `task_id=stems.id`,
    `audio_id=stems.metadata["stem_ids"][name]`.
  * **wait_for_completion** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Poll until the file is ready (default).
* **Returns:**
  An [`AudioResult`](_autosummary/arioso.base.html.md#arioso.base.AudioResult) with the WAV’s URL (kept 15 days), or,
  when not waiting, the conversion’s task id (read it with [`get_wav()`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.Adapter.get_wav)).

#### cover_art(song, `*`, wait_for_completion=True, poll_interval=5.0, timeout=300.0)

Cover images for a generation task (`/api/v1/suno/cover/generate`; billed
by Suno). Suno makes them once per task: asking again reads the first request.

* **Parameters:**
  * **song** – A Suno `Song` from a generation, or that generation’s task id.
  * **wait_for_completion** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Poll until the images are ready (default).
* **Returns:**
  The image URLs (kept 14 days; usually two), or, when not waiting, the cover
  task’s id (read it with [`get_cover_art()`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.Adapter.get_cover_art)).

#### credits(`*`, timeout=30.0)

The remaining credit balance of the account (`GET /api/v1/generate/credit`).

Read it before spending, and again after one call to see what that call cost: arioso
has no cost gate of its own, the caller owns it. Raises `RuntimeError` when the API
answers with an error body or with no number; an HTTP failure (401, 429, a network error) raises
what `requests` raises.

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)

#### extend(clip, `*`, continue_at=None, prompt='', genre='', lyrics='', title='', instrumental=False, model=None, negative_prompt='', audio_weight=None, style_weight=None, weirdness=None, variety=None, vocal_gender=None, duration=None, task_id=None, callback_url=None, persona_id='', persona_model='', wait_for_completion=False, poll_interval=5.0, timeout=300.0)

Continue a Suno clip (`POST /api/v1/generate/extend`); billed like a generation.

* **Parameters:**
  * **clip** – The clip’s audio id, or a complete Suno `Song` (its id, and the
    generation’s task id from its metadata).
  * **continue_at** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Where the extension starts, in seconds (inside the clip);
    `None` lets Suno decide.
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – A description, used as the style when `genre` is empty (never
    sung: the endpoint’s `prompt` field is lyrics).
  * **genre** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The style (`style`).
  * **lyrics** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Lyrics for the extension (not sent with `instrumental`).
  * **model** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Must match the model that made the clip (the docs’ rule). `None`
    reads it from the local task record of the clip’s generation, and
    raises when that is unknown rather than guessing.
  * **audio_weight** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – How closely the extension keeps to the clip, 0-1
    (`audioWeight`).
  * **task_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The task that made the clip (default: from a `Song`’s metadata).
  * **duration** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Refused: the endpoint takes no duration.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)]
* **Returns:**
  Pending Songs (or complete ones with `wait_for_completion`).

#### extend_audio(audio, `*`, seconds=None, prompt='', wait_for_completion=True, \*\*options)

`arioso.extend()` on Suno. Billed.

A Suno `Song` from a generation, or a clip’s audio id, goes to [`extend()`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.Adapter.extend);
everything else (a file, URL, bytes, waveform, another platform’s `Song`) is
uploaded to `upload_extend()`. `prompt`, `style` and `genre` are one
thing here, the style (Suno’s own `prompt` is lyrics: pass `lyrics`), so give
one of them.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)]

#### fetch_audio(song)

Download the audio bytes for a Song that has an audio_url.

* **Parameters:**
  **song** ([`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)) – A Song object with a populated audio_url.
* **Return type:**
  [`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)
* **Returns:**
  A new Song with audio_bytes populated.

#### get_cover_art(task_id)

The image URLs of cover task `task_id` (free), or `None` while pending.

#### get_lyrics(task_id)

The lyrics of task `task_id` (free): a list, or `None` while pending.

#### get_midi(task_id)

The MIDI data of task `task_id` (free), or `None` while pending.

A finished task may hold no notes at all (Suno says so for some separations):
`{"instruments": []}`.

#### get_music_video(task_id)

The video URL of task `task_id` (free), or `None` while pending.

#### get_recovered_links(task_id)

`{audio_id: url}` of recovery task `task_id` (free), or `None` while it runs.

#### get_separation(task_id, `*`, keep=None, notes=())

The state of a separation task, as [`Stems`](_autosummary/arioso.separation.html.md#arioso.separation.Stems).

Free (no credits). The stems were paid for when the task was submitted, so none
is discarded: a requested stem Suno did not return is reported in `notes`,
not raised.

* **Parameters:**
  * **task_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The separation task id (`stems.id`).
  * **keep** – Stem names to keep, in order (default: every stem returned).
  * **notes** – Notes to carry on (from the request).
* **Raises:**
  [**RuntimeError**](https://docs.python.org/3/builtins/exceptions.html#RuntimeError) – The task failed (Suno’s `errorCode` / `errorMessage`);
      the message names the task id.

#### get_status(task_id)

Check the status of a generation task and return updated Songs.

* **Parameters:**
  **task_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The taskId returned from generate(), upload_extend(),
  or upload_cover().
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)]
* **Returns:**
  List of Song objects with current status and audio URLs
  (if generation is complete).

#### get_timestamped_lyrics(song_or_task_id, audio_id=None)

Suno’s own alignment of the sung lyric to a finished song.

One entry per sung *word* (Suno’s tokens: space-separated, so a whole
katakana word such as `バカンス` is one entry), in the order sung —
which can differ from the lyric you sent when Suno repeats or drops a
line. Times sit on a coarse (~0.16 s) grid and tend to run late, so
treat them as windows for a finer aligner rather than as onsets.

* **Parameters:**
  * **song_or_task_id** ([`Song`](_autosummary/arioso.base.html.md#arioso.base.Song) | [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – a completed `Song` from `get_status` /
    `poll_status` (it carries `metadata["task_id"]`), or a taskId.
  * **audio_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – the song’s audio id; defaults to `song.id`.
* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)
* **Returns:**
  `{"aligned_words": [...], "hoot_cer": float | None, "raw": dict}`
  where each aligned word is `{"word", "text", "start", "end",
  "line_end", "section", "success"}`: `word` is Suno’s raw token
  (it may carry `[Section]` tags and newlines), `text` the token
  with those removed, `line_end` whether a lyric line ends there,
  `section` the label of a section starting at this word (else
  `None`). Bare section tags are folded onto the next word.
* **Raises:**
  * [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – the Song is not complete, carries no task_id, or Suno
        has no alignment for it yet.
  * **hoot_cer\` is Suno's character error rate for the alignment** – 

#### get_voice(task_id)

The `voiceId` of task `task_id` (free), or `None` while pending.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### get_voice_phrase(task_id)

The phrase of task `task_id` (free), or `None` while it is being made.

The phrase is still given when the task says `fail`: after a rejected take
that is about the voice, not the phrase.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### get_wav(task_id)

The WAV of conversion `task_id` (free): an `AudioResult`, or `None` while pending.

#### lyrics(prompt, `*`, wait_for_completion=True, poll_interval=5.0, timeout=300.0)

Suno’s lyric writer (`/api/v1/lyrics`; billed by Suno).

* **Parameters:**
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – What the lyrics are about, at most 200 characters.
  * **wait_for_completion** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Poll until they are written (default).
* **Returns:**
  `[{"title": ..., "text": ...}]` (Suno writes several versions), or, when
  not waiting, the task id (read it with [`get_lyrics()`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.Adapter.get_lyrics)).

#### mashup(audio_sources, `*`, prompt='', style='', title='', instrumental=False, model='V5', vocal_gender='', audio_weight=None, style_weight=None, weirdness=None, callback_url='', wait_for_completion=False, poll_interval=5.0, timeout=300.0)

Blend two recordings into a new track (`/api/v1/generate/mashup`). Billed.

* **Parameters:**
  * **audio_sources** – Exactly two, each a file path, URL, bytes,
    `(array, sample_rate)`, `Song` or `AudioResult` (what is not a URL
    is uploaded).
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – What to make (lyrics too: in custom mode Suno sings it).
  * **style** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Give both for custom mode, or neither and a `prompt`.
  * **title** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Give both for custom mode, or neither and a `prompt`.
  * **instrumental** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – No vocals.
  * **model** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – One of [`MASHUP_MODELS`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.MASHUP_MODELS).
  * **vocal_gender** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Custom mode only.
  * **style_weight** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Custom mode only.
  * **weirdness** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Custom mode only.
  * **audio_weight** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – How much the two recordings count, 0-1.
  * **wait_for_completion** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Poll until the songs are ready.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)]
* **Returns:**
  The songs (pending unless `wait_for_completion`).

#### midi(stems, `*`, audio_id='', wait_for_completion=True, poll_interval=5.0, timeout=600.0)

MIDI notes of separated stems (`/api/v1/midi/generate`; billed by Suno).

* **Parameters:**
  * **stems** – The result of a stem separation, or its task id.
  * **audio_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – One stem only (`stems.metadata["stem_ids"][name]`).
* **Returns:**
  [{“name”, “notes”: [{“pitch”, “start”, “end”,
  “velocity”}]}], …}\`\`, or, when not waiting, the MIDI task’s id (read it
  with [`get_midi()`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.Adapter.get_midi)).
* **Return type:**
  ```
  ``
  ```

  {“instruments”

#### music_video(clip=None, `*`, task_id='', audio_id='', author='', domain_name='', wait_for_completion=True, poll_interval=10.0, timeout=600.0)

An MP4 visualisation of a Suno track (`/api/v1/mp4/generate`; billed by Suno).

* **Parameters:**
  * **clip** – A finished Suno `Song`; else give `task_id` and `audio_id`.
  * **author** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Optional branding, at most 50 characters each.
  * **domain_name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Optional branding, at most 50 characters each.
  * **wait_for_completion** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Poll until the video is ready (default).
* **Returns:**
  The video’s URL (kept 15 days), or, when not waiting, the video task’s id
  (read it with [`get_music_video()`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.Adapter.get_music_video)).

#### persona(clip=None, `*`, name, description, task_id='', audio_id='', vocal_start=None, vocal_end=None, style='')

A reusable Persona from a generated track
(`/api/v1/generate/generate-persona`; billed by Suno).

* **Parameters:**
  * **clip** – A finished Suno `Song`; else give `task_id` and `audio_id`.
  * **name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – What to call it and what it sounds like.
  * **description** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – What to call it and what it sounds like.
  * **vocal_start** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The 10-30 s stretch to analyse (Suno’s default 0-30).
  * **vocal_end** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The 10-30 s stretch to analyse (Suno’s default 0-30).
  * **style** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – A style label.
* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)
* **Returns:**
  `{"personaId": ..., "name": ..., "description": ...}`.

#### recover_links(song, `*`, wait_for_completion=True, poll_interval=5.0, timeout=300.0)

Fresh audio links for an old generation whose links expired
(`/api/v1/suno/recovery`; Suno may bill it).

* **Parameters:**
  **song** – A Suno `Song` from a generation, or that generation’s task id.
* **Returns:**
  `{audio_id: url}` of the tracks recovered, or, when not waiting, the
  recovery task’s id (read it with [`get_recovered_links()`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.Adapter.get_recovered_links)).

#### replace_section(audio, `*`, start, end, lyrics, full_lyrics, style='', title='', task_id='', model='V6', negative_prompt='', vocal_gender='', style_weight=None, weirdness=None, audio_weight=None, callback_url='', wait_for_completion=True, poll_interval=5.0, timeout=600.0)

Regenerate the part of a song between `start` and `end` seconds
(`/api/v1/generate/replace-section`). Billed by Suno.

* **Parameters:**
  * **audio** – A Suno `Song` from a generation (its own track is edited), a clip’s
    audio id together with `task_id`, or any recording (a path, URL, bytes,
    `(array, sample_rate)`), which is uploaded.
  * **start** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – The segment, in seconds: at least 10 s, and at most half of
    the song (checked here when its duration is known).
  * **end** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – The segment, in seconds: at least 10 s, and at most half of
    the song (checked here when its duration is known).
  * **lyrics** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The words of the new segment.
  * **full_lyrics** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The words of the whole song after the change.
  * **style** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Suno requires both; a Suno `Song`’s own are used if omitted.
  * **title** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Suno requires both; a Suno `Song`’s own are used if omitted.
  * **task_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The generation task of a clip given by its audio id.
  * **model** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Used for an uploaded recording only; a Suno track keeps its own.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)]
* **Returns:**
  The new takes (complete unless `wait_for_completion=False`).

#### separate(audio, `*`, stems=None, stem_name=None, wait_for_completion=True, poll_interval=10.0, timeout=600.0)

Split a mix into stems with Suno’s stem endpoint (`/api/v1/vocal-removal/generate`).

Billed on every call (`credits` in the config’s `separate` block: 10 for
`stems='vocals'`, 50 for `'all'`, 20 for one `stem_name`), and again when
the same mix is separated again.

* **Parameters:**
  * **audio** – A Suno `Song` (separated by its ids, no upload), a URL, or any
    audio `arioso._audio.to_audio_ref()` accepts (uploaded first; at most
    20 MB).
  * **stems** – `'vocals'` or `None` (vocals + instrumental: `separate_vocal`), `'all'`
    (up to 12 stems: `split_stem`), or a list of names; a list is served by
    the cheapest type that holds all of them, and the rest are dropped (noted).
  * **stem_name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – One instrument by Suno’s own name (`'Piano'`, `'Kick'`, …;
    the config’s `separate.stem_names`): `split_stem_advanced`. The
    stems come keyed by Suno’s labels, snake-cased (`piano`). Leave
    `stems` out with it.
  * **wait_for_completion** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Poll until the stems are ready (default). Else return
    a pending [`Stems`](_autosummary/arioso.separation.html.md#arioso.separation.Stems); see [`get_separation()`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.Adapter.get_separation).
* **Returns:**
  [`Stems`](_autosummary/arioso.separation.html.md#arioso.separation.Stems) of stem URLs (mp3). Each stem’s Suno audio
  id is in `stems.metadata["stem_ids"]` (for WAV conversion or MIDI).

#### sounds(prompt, `*`, loop=False, tempo=None, key='', grab_lyrics=False, model='V6', wait_for_completion=True, poll_interval=5.0, timeout=600.0)

A sound or loop from a description (`/api/v1/generate/sounds`; billed by Suno).

* **Parameters:**
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – At most 500 characters.
  * **loop** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Make it loop.
  * **tempo** ([`int`](https://docs.python.org/3/builtins/functions.html#int) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – BPM, 1-300 (Suno chooses when omitted).
  * **key** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – A key such as `"Am"` or `"C#"` (any when omitted).
  * **grab_lyrics** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Also fetch subtitle data.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)]

#### speech(prompt='', `*`, script='', tone='', variety=None, vocal_gender='', background_music=None, model='V6_MINI', wait_for_completion=True, poll_interval=5.0, timeout=600.0)

Spoken audio (`/api/v1/generate/speech`; billed by Suno). Not fixed-voice TTS.

Give `prompt` (a scene; Suno writes the words) or `script` (the words).

* **Parameters:**
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – At most 3000 characters. Takes no other option but `model`.
  * **script** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The text to speak, at most 5000 characters.
  * **tone** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – With `script`: tone, rhythm, setting; at most 1000 characters.
  * **variety** ([`int`](https://docs.python.org/3/builtins/functions.html#int) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – With `script`: a whole number 0-4.
  * **vocal_gender** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – With `script`: `"m"` or `"f"`.
  * **background_music** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – With `script`: whether to add music.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)]

#### *property* tasks

Local task store (`SunoTasks` Mapping) for recorded requests.

#### upload_file(file_path)

Upload a local audio file and return a public URL.

Uses the sunoapi.org file upload API. Uploaded files are temporary
and automatically deleted after 3 days.

* **Parameters:**
  **file_path** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Path to the local audio file.
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
* **Returns:**
  Public URL of the uploaded file.

#### voice(task_id, recording, `*`, name='', description='', style='', skill='', wait_for_completion=True, poll_interval=5.0, timeout=600.0)

Step 2 (`/api/v1/voice/generate`; billed by Suno): the custom voice.

* **Parameters:**
  * **task_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – From [`voice_phrase()`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.Adapter.voice_phrase).
  * **recording** – The same person singing the phrase: a URL, path or audio input.
  * **name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – What to call it and how it sounds.
  * **description** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – What to call it and how it sounds.
  * **style** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – What to call it and how it sounds.
  * **skill** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `"beginner"`, `"intermediate"`, `"advanced"` or
    `"professional"`.
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
* **Returns:**
  The `voiceId`, or, when not waiting, the task id (read it with
  [`get_voice()`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.Adapter.get_voice)). Suno takes it as `personaId` with
  `personaModel="voice_persona"`: `generate(..., persona_id=voice_id,
  persona_model="voice_persona")`.

#### voice_available(task_id)

Whether the voice made by task `task_id` can be used yet (free).

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### voice_phrase(audio, `*`, start, end, language='', wait_for_completion=True, poll_interval=5.0, timeout=300.0)

Step 1 of a custom voice (`/api/v1/voice/validate`): the phrase to record.

* **Parameters:**
  * **audio** – A recording of the voice: a URL, a path, or any audio input (a
    local file is uploaded to Suno’s host).
  * **start** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – The stretch of clean singing to use, in whole seconds.
  * **end** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – The stretch of clean singing to use, in whole seconds.
  * **language** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Of the phrase, e.g. `"en"` (Suno’s default when omitted).
* **Returns:**
  have the same person sing the phrase,
  then give that recording to [`voice()`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.Adapter.voice). When not waiting, the task id
  (read it with [`get_voice_phrase()`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.Adapter.get_voice_phrase)).
* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict) | [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### wait_for_songs(task_id, `*`, poll_interval=5.0, timeout=300.0, takes=None, callback_grace=60.0)

The songs of a generation-like task, once all of them have their audio.

A failed read (a reset, a rate limit) is asked again, and a partial status
(one take of two) is not the end. If the time runs out on a partial status
while every listed take has its audio, those takes are returned with a
warning rather than lost. Fewer than `takes` with a failed callback are returned
after `callback_grace` more seconds: delivery failed, and it is not known that the
rest cannot follow. `takes` defaults to what the recorded operation makes.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)]

### arioso.platforms.sunoapi.adapter.DFLT_TAKES *= 2*

How many takes a generation makes, and the operations that make another number.

### arioso.platforms.sunoapi.adapter.MASHUP_MODELS *= ('V4', 'V4_5', 'V4_5PLUS', 'V4_5ALL', 'V5')*

The models `/api/v1/generate/mashup` takes (the live docs, 2026-12).

### arioso.platforms.sunoapi.adapter.PERSONA_MODELS *= ('style_persona', 'voice_persona')*

`style_persona` for a [`Adapter.persona()`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.Adapter.persona) id (Suno’s
default), `voice_persona` for a [`Adapter.voice()`](_autosummary/arioso.platforms.sunoapi.adapter.html.md#arioso.platforms.sunoapi.adapter.Adapter.voice) id.

* **Type:**
  `personaModel`

### arioso.platforms.sunoapi.adapter.PERSONA_MODEL_VERSIONS *= ('V5', 'V5_5', 'V6', 'V6_MINI', 'V6_WILD', 'V6_1', 'V6_1_WILD')*

The model versions on which `personaModel` may be sent.

### arioso.platforms.sunoapi.adapter.REPLACE_SECTION_MODELS *= ('V6', 'V6_WILD', 'V6_MINI', 'V6_1', 'V6_1_WILD', 'V5_5', 'V5', 'V4_5PLUS', 'V4_5ALL', 'V4_5', 'V4')*

The models `/api/v1/generate/replace-section` takes for an upload (the docs, 2026-12).

### arioso.platforms.sunoapi.adapter.SOUND_KEYS *= ('Any', 'Cm', 'C#m', 'Dm', 'D#m', 'Em', 'Fm', 'F#m', 'Gm', 'G#m', 'Am', 'A#m', 'Bm', 'C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B')*

The keys `/api/v1/generate/sounds` takes.

### arioso.platforms.sunoapi.adapter.SPEECH_MODELS *= ('V6_MINI', 'V6', 'V6_WILD', 'V6_1', 'V6_1_WILD')*

The models `/api/v1/generate/speech` takes.

### arioso.platforms.sunoapi.adapter.STATUS_READ_TIMEOUT_S *= 30.0*

a stalled connection must not hold a wait past
its limit (the wait asks again).

* **Type:**
  Seconds one status read may take

### arioso.platforms.sunoapi.adapter.SUNO_V6_MAX_LYRICS *= 5000*

Longest lyrics the V6 family takes (docs.sunoapi.org, 2026-12).

### arioso.platforms.sunoapi.adapter.VOICE_LANGUAGES *= ('en', 'zh', 'es', 'fr', 'pt', 'de', 'ja', 'ko', 'hi', 'ru')*

The languages `/api/v1/voice/validate` takes.

### arioso.platforms.sunoapi.adapter.VOICE_SKILLS *= ('beginner', 'intermediate', 'advanced', 'professional')*

What `/api/v1/voice/generate` takes as `singerSkillLevel`.


# _autosummary/arioso.platforms.sunoapi.config.html.md

# arioso.platforms.sunoapi.config

Suno (via sunoapi.org) platform configuration.


# _autosummary/arioso.platforms.sunoapi.library.html.md

# arioso.platforms.sunoapi.library

List and download the songs of your own Suno generations.

The provider has no “list my history” endpoint: every query takes a task id. The ids
arioso asked for are in the local task store ([`SunoTasks`](_autosummary/arioso.platforms.sunoapi.task_store.html.md#arioso.platforms.sunoapi.task_store.SunoTasks)), so the
list is built from those: each task is queried again (a read, which uses no credits)
and each song’s audio is tried at every address the provider has given for it. They
expire, so download soon after generating.

```pycon
>>> from arioso.platforms.sunoapi.library import list_songs
>>> for song in list_songs():
...     print(song["id"], song["title"])
```

The audio and its description are private data: they are written under the app data
folder (`arioso/suno_songs`) unless another folder is given.

### Module Attributes

| [`DFLT_MIN_BYTES`](_autosummary/arioso.platforms.sunoapi.library.html.md#arioso.platforms.sunoapi.library.DFLT_MIN_BYTES)      | A smaller body is an error page, not a song.                                          |
|----------------------------------------------------------------------|---------------------------------------------------------------------------------------|
| [`NOT_SONG_OPERATIONS`](_autosummary/arioso.platforms.sunoapi.library.html.md#arioso.platforms.sunoapi.library.NOT_SONG_OPERATIONS) | Recorded task operations that make no songs (their status lives at another endpoint). |

### Functions

| [`default_songs_dir`](_autosummary/arioso.platforms.sunoapi.library.html.md#arioso.platforms.sunoapi.library.default_songs_dir)()                               | The private folder songs are downloaded to (`<app data>/arioso/suno_songs`).   |
|----------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------|
| [`download_songs`](_autosummary/arioso.platforms.sunoapi.library.html.md#arioso.platforms.sunoapi.library.download_songs)([dest, songs, fetch])              | Download the audio of each song, as `<id>.mp3` beside `<id>.json`.             |
| [`list_songs`](_autosummary/arioso.platforms.sunoapi.library.html.md#arioso.platforms.sunoapi.library.list_songs)([tasks, adapter, refresh, pause, ...]) | Yield every song of the recorded generation tasks.                             |

### arioso.platforms.sunoapi.library.DFLT_MIN_BYTES *= 20000*

A smaller body is an error page, not a song.

### arioso.platforms.sunoapi.library.NOT_SONG_OPERATIONS *= ('cover_art', 'music_video', 'recovery', 'persona', 'midi', 'voice_phrase', 'voice', 'separate', 'wav', 'lyrics')*

Recorded task operations that make no songs (their status lives at another endpoint).

### arioso.platforms.sunoapi.library.default_songs_dir()

The private folder songs are downloaded to (`<app data>/arioso/suno_songs`).

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### arioso.platforms.sunoapi.library.download_songs(dest=None, songs=None, \*, fetch=<function \_fetch_audio>, \*\*list_kwargs)

Download the audio of each song, as `<id>.mp3` beside `<id>.json`.

A song already in *dest* is left alone, so a run can be repeated.

* **Parameters:**
  * **dest** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The folder (default: [`default_songs_dir()`](_autosummary/arioso.platforms.sunoapi.library.html.md#arioso.platforms.sunoapi.library.default_songs_dir)).
  * **songs** ([`Iterable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterable)[[`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – What [`list_songs()`](_autosummary/arioso.platforms.sunoapi.library.html.md#arioso.platforms.sunoapi.library.list_songs) yields (default: `list_songs(**list_kwargs)`).
  * **fetch** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`None`](https://docs.python.org/3/builtins/constants.html#None)]) – `url -> bytes or None`.
* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)
* **Returns:**
  `{"downloaded": [ids], "present": [ids], "lost": [ids], "dir": str}`,
  `lost` being the songs no address serves any more.

### arioso.platforms.sunoapi.library.list_songs(tasks=None, `*`, adapter=None, refresh=True, pause=0.8, retries=3, on_error=None)

Yield every song of the recorded generation tasks.

* **Parameters:**
  * **tasks** ([`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Task records by task id (default: the local `SunoTasks`). Any
    mapping will do, for instance the records of several machines merged.
  * **adapter** – The sunoapi adapter to query with (default: the registered one).
  * **refresh** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Query each task again, for songs finished or addresses renewed
    since it was recorded. False reads the records only (no network).
  * **pause** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Seconds between queries.
  * **retries** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Extra tries when the provider says the calls are too frequent.
  * **on_error** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Exception`](https://docs.python.org/3/builtins/exceptions.html#Exception)], [`None`](https://docs.python.org/3/builtins/constants.html#None)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Called with `(task_id, error)` when a query fails; the record’s
    own songs are still yielded. Default: the error is raised.
* **Yields:**
  `{"id", "task_id", "title", "tags", "prompt", "duration", "created_at",
  "operation", "urls"}`, with `urls` in the order worth trying.
* **Return type:**
  [*Iterator*](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[*dict*](https://docs.python.org/3/builtins/stdtypes.html#dict)]


# _autosummary/arioso.platforms.sunoapi.task_store.html.md

# arioso.platforms.sunoapi.task_store

Local task store for Suno API requests.

Provides a `collections.abc.Mapping` interface over locally-persisted task
records, so you can list, filter, and retrieve past Suno generation requests
without depending on a (non-existent) “list all” API endpoint.

Each task is stored as a JSON file keyed by `taskId`.  The store records
request parameters, status, timestamps, and the full API response.

Typical usage:

```default
from arioso.platforms.sunoapi.task_store import SunoTasks

tasks = SunoTasks()           # uses default data dir
tasks['5c79...be8e']          # get one task record
list(tasks)                   # all task IDs
len(tasks)                    # how many tasks

# Filtered views (return new Mapping objects):
tasks.last(20)                # last 20 by creation time
tasks.since(hours=24)         # created in last 24 hours
tasks.status('SUCCESS')       # only successful tasks
tasks.status('PENDING')       # only pending tasks
tasks.failed()                # all failed tasks
```

### Classes

| [`SunoTasks`](_autosummary/arioso.platforms.sunoapi.task_store.html.md#arioso.platforms.sunoapi.task_store.SunoTasks)([root_dir])   | A `Mapping[str, dict]` of Suno task records persisted as JSON files.   |
|--------------------------------------------------------------------------|------------------------------------------------------------------------|

### *class* arioso.platforms.sunoapi.task_store.SunoTasks(root_dir=None)

Bases: [`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)

A `Mapping[str, dict]` of Suno task records persisted as JSON files.

Keys are task IDs, values are task-record dicts with fields:

```default
task_id, operation, status, created_at, updated_at,
request_params, response
```

The store is backed by individual `.json` files in *root_dir*.

#### failed()

Return all tasks with an error status.

Not `CALLBACK_EXCEPTION`: only the delivery of the result failed, so the
audio may be there, and asking for it again would be billed again.

* **Return type:**
  `_FilteredTaskView`

#### last(n=20)

Return a view of the most recent *n* tasks (newest first).

* **Return type:**
  `_FilteredTaskView`

#### pending()

Return all tasks that are still pending or in progress.

* **Return type:**
  `_FilteredTaskView`

#### save(record)

Persist a task record (create or overwrite).

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### since(`*`, hours=0, minutes=0)

Return tasks created within the last *hours* + *minutes*.

* **Return type:**
  `_FilteredTaskView`

#### status(status_value)

Return tasks matching *status_value* (case-insensitive).

* **Return type:**
  `_FilteredTaskView`

#### succeeded()

Return all tasks that completed successfully.

* **Return type:**
  `_FilteredTaskView`

#### update(task_id, `*`, status='', response=None)

Update an existing record’s status and/or response.


# _autosummary/arioso.platforms.udio.html.md

# arioso.platforms.udio

Udio platform (via UdioWrapper) for arioso.

### Modules

| [`adapter`](_autosummary/arioso.platforms.udio.adapter.html.md#module-arioso.platforms.udio.adapter)   | Udio adapter via udio-wrapper (unofficial).     |
|-------------------------------------------------------------------------------------------------|-------------------------------------------------|
| [`config`](_autosummary/arioso.platforms.udio.config.html.md#module-arioso.platforms.udio.config)     | Udio platform configuration (via udio-wrapper). |


# _autosummary/arioso.platforms.udio.adapter.html.md

# arioso.platforms.udio.adapter

Udio adapter via udio-wrapper (unofficial).

### Classes

| [`Adapter`](_autosummary/arioso.platforms.udio.adapter.html.md#arioso.platforms.udio.adapter.Adapter)(config)   | Adapter for Udio using the unofficial udio-wrapper package.   |
|--------------------------------------------------------------------|---------------------------------------------------------------|

### *class* arioso.platforms.udio.adapter.Adapter(config)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Adapter for Udio using the unofficial udio-wrapper package.

Requires `pip install udio-wrapper` and a valid auth cookie
set in the UDIO_AUTH_COOKIE environment variable.

#### generate(prompt, `*`, lyrics='', seed=-1, audio_input='', \*\*kwargs)

Generate music via Udio.

* **Parameters:**
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Text description of desired music.
  * **lyrics** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Custom lyrics text.
  * **seed** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Random seed (-1 for random).
  * **audio_input** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Path to conditioning audio file.
* **Return type:**
  [`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)
* **Returns:**
  A Song with audio_url populated.


# _autosummary/arioso.platforms.udio.config.html.md

# arioso.platforms.udio.config

Udio platform configuration (via udio-wrapper).


# _autosummary/arioso.platforms.yue.html.md

# arioso.platforms.yue

YuE platform for arioso.

### Modules

| [`adapter`](_autosummary/arioso.platforms.yue.adapter.html.md#module-arioso.platforms.yue.adapter)   | YuE adapter supporting fal.ai REST API and local CLI backends.   |
|------------------------------------------------------------------------------------------------|------------------------------------------------------------------|
| [`config`](_autosummary/arioso.platforms.yue.config.html.md#module-arioso.platforms.yue.config)     | YuE platform configuration.                                      |


# _autosummary/arioso.platforms.yue.adapter.html.md

# arioso.platforms.yue.adapter

YuE adapter supporting fal.ai REST API and local CLI backends.

### Module Attributes

| [`RUNTIME_VAR`](_autosummary/arioso.platforms.yue.adapter.html.md#arioso.platforms.yue.adapter.RUNTIME_VAR)   | Environment variable that sets yue's runtime when the call does not.   |
|----------------------------------------------------------------|------------------------------------------------------------------------|

### Classes

| [`Adapter`](_autosummary/arioso.platforms.yue.adapter.html.md#arioso.platforms.yue.adapter.Adapter)(config)   | YuE adapter with dual backend support.   |
|--------------------------------------------------------------------|------------------------------------------|

### *class* arioso.platforms.yue.adapter.Adapter(config)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

YuE adapter with dual backend support.

`runtime="fal"` (the default) calls the fal.ai hosted API and needs `FAL_KEY`;
`runtime="local"` runs `infer.py` in a subprocess. `$ARIOSO_YUE_RUNTIME` sets
the default. Neither is ever chosen for you: a missing key is an error, not a
reason to load a local model.

#### generate(prompt, `*`, lyrics='', duration=30.0, model='m-a-p/YuE-s1-7B-anneal-en-cot', batch_size=4, max_tokens=3000, repetition_penalty=1.1, audio_input='', runtime=None, \*\*kwargs)

Generate music from genre description and lyrics.

* **Parameters:**
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Genre/style description (mapped to `genre_txt`).
  * **lyrics** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Lyrics text (mapped to `lyrics_txt`).
  * **duration** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Desired length in seconds (converted to segments).
  * **model** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Stage-1 model identifier.
  * **batch_size** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Stage-2 batch size.
  * **max_tokens** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Maximum new tokens for generation.
  * **repetition_penalty** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Token repetition penalty.
  * **audio_input** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Path to a vocal track prompt file, if any.
  * **runtime** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `"fal"` or `"local"` (see the class docstring).
* **Return type:**
  [`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)
* **Returns:**
  A Song with audio_url or audio_bytes populated.

### arioso.platforms.yue.adapter.RUNTIME_VAR *= 'ARIOSO_YUE_RUNTIME'*

Environment variable that sets yue’s runtime when the call does not.


# _autosummary/arioso.platforms.yue.config.html.md

# arioso.platforms.yue.config

YuE platform configuration.


# _autosummary/arioso.registry.html.md

# arioso.registry

Platform registry with auto-discovery and lazy loading.

### Functions

| [`discover_platforms`](_autosummary/arioso.registry.html.md#arioso.registry.discover_platforms)()                       | Scan arioso.platforms for valid platform packages.                   |
|---------------------------------------------------------------------------------------------|----------------------------------------------------------------------|
| [`get_config`](_autosummary/arioso.registry.html.md#arioso.registry.get_config)(name)                           | The PLATFORM_CONFIG of platform *name*, without loading its adapter. |
| [`get_platform`](_autosummary/arioso.registry.html.md#arioso.registry.get_platform)(name)                         | Get registered platform info, lazy-loading the adapter if needed.    |
| [`list_platforms`](_autosummary/arioso.registry.html.md#arioso.registry.list_platforms)()                           | Return names of all registered platforms.                            |
| [`register_platform`](_autosummary/arioso.registry.html.md#arioso.registry.register_platform)(name, config[, adapter]) | Manually register a platform (for third-party plugins).              |

### arioso.registry.discover_platforms()

Scan arioso.platforms for valid platform packages.

A valid platform package is a directory under arioso/platforms/ that:

1. Is a Python package (_\_init_\_.py exists)
2. Contains a config.py with a PLATFORM_CONFIG dict

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]
* **Returns:**
  List of discovered platform names.

### arioso.registry.get_config(name)

The PLATFORM_CONFIG of platform *name*, without loading its adapter.

* **Raises:**
  [**KeyError**](https://docs.python.org/3/builtins/exceptions.html#KeyError) – If the platform is not found.
* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### arioso.registry.get_platform(name)

Get registered platform info, lazy-loading the adapter if needed.

* **Parameters:**
  **name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Platform identifier.
* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)
* **Returns:**
  Dict with ‘config’ and ‘adapter’ keys.
* **Raises:**
  [**KeyError**](https://docs.python.org/3/builtins/exceptions.html#KeyError) – If the platform is not found.

### arioso.registry.list_platforms()

Return names of all registered platforms.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### arioso.registry.register_platform(name, config, adapter=None)

Manually register a platform (for third-party plugins).

* **Parameters:**
  * **name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Platform identifier.
  * **config** ([`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)) – PLATFORM_CONFIG dict following the standard schema.
  * **adapter** ([`Any`](https://docs.python.org/3/library/typing.html#typing.Any)) – Optional pre-instantiated adapter object or class.


# _autosummary/arioso.schema.html.md

# arioso.schema

Machine-readable parameter schemas: what each platform accepts, as JSON Schema.

A front end, an agent or a form generator needs more than the parameter names: it
needs each parameter’s type, its bounds or choices, a display title and whether it
is shared across platforms. [`param_schema()`](_autosummary/arioso.schema.html.md#arioso.schema.param_schema) assembles that from the two places
arioso already keeps it, so nothing is restated:

- **common** parameters are the unified affordances (`arioso.base.AFFORDANCES`)
  a platform lists in `supported_affordances`; their type, description and bounds
  come from the affordance, overridden by the platform’s `param_map` entry
  (`title`, `description`, `minimum`/`min`, `maximum`/`max`,
  `choices`, `default`, `type`).
- **extra** parameters are the platform’s own `adapter_params`. A platform may
  declare them as a dict of name to spec (the same keys as a `param_map` entry,
  `type` being a Python type); a bare list of names is still accepted, and such
  extras are marked `untyped` so a form can leave them out.

`native_default` is never used as a default: it is in the platform’s units
(milliseconds, a noise level), not the unified ones. A unified default is the
`default` key.

Example:

```default
>>> schema = param_schema("sunoapi")
>>> schema["properties"]["weirdness"]["x-arioso"]["group"]
'extra'
>>> schema["properties"]["audio_input_strength"]["maximum"]
1
```

### Module Attributes

| [`AUDIO_AFFORDANCES`](_autosummary/arioso.schema.html.md#arioso.schema.AUDIO_AFFORDANCES)     | Affordances whose value is audio (a file, bytes, a waveform), not a scalar.                  |
|------------------------------------------------------------------------|----------------------------------------------------------------------------------------------|
| [`MECHANICS_AFFORDANCES`](_autosummary/arioso.schema.html.md#arioso.schema.MECHANICS_AFFORDANCES) | Affordances that steer the call rather than the music; left out of schemas.                  |
| [`OPERATION_AFFORDANCES`](_autosummary/arioso.schema.html.md#arioso.schema.OPERATION_AFFORDANCES) | Operations a platform supports, from the affordance that enables each.                       |
| [`MECHANICS_EXTRAS`](_autosummary/arioso.schema.html.md#arioso.schema.MECHANICS_EXTRAS)      | Extras that steer the call (transport, process, device), not the music; left out of schemas. |

### Functions

| [`common_params`](_autosummary/arioso.schema.html.md#arioso.schema.common_params)(platforms)   | The unified parameters every one of `platforms` supports, in the first one's order.                                                                                                                    |
|-----------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`operations`](_autosummary/arioso.schema.html.md#arioso.schema.operations)(config)         | What a platform can do, from its config: `generate` plus the operations its supported affordances enable (`cover` for `audio_input`, ...), or the config's own `operations` list when it declares one. |
| [`param_schema`](_autosummary/arioso.schema.html.md#arioso.schema.param_schema)(platform)     | The JSON Schema (draft 2020-12) of the parameters `platform` accepts.                                                                                                                                  |
| [`schema_from_config`](_autosummary/arioso.schema.html.md#arioso.schema.schema_from_config)(config) | The JSON Schema of a platform config (see [`param_schema()`](_autosummary/arioso.schema.html.md#arioso.schema.param_schema)).                                                                                            |

### arioso.schema.AUDIO_AFFORDANCES *= frozenset({'audio_input', 'melody', 'reference_audio'})*

Affordances whose value is audio (a file, bytes, a waveform), not a scalar.

### arioso.schema.MECHANICS_AFFORDANCES *= frozenset({'wait_for_completion'})*

Affordances that steer the call rather than the music; left out of schemas.

### arioso.schema.MECHANICS_EXTRAS *= frozenset({'device', 'fetch', 'runtime', 'timeout'})*

Extras that steer the call (transport, process, device), not the music;
left out of schemas. A spec can also say `"mechanics": True`.

### arioso.schema.OPERATION_AFFORDANCES *= {'cover': 'audio_input', 'extend': 'continue_from', 'inpaint': 'mask_start', 'melody': 'melody', 'style_reference': 'reference_audio'}*

Operations a platform supports, from the affordance that enables each.

### arioso.schema.common_params(platforms)

The unified parameters every one of `platforms` supports, in the first one’s order.

Use it to lay out the part of a form that does not change when the user
switches platform.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### arioso.schema.operations(config)

What a platform can do, from its config: `generate` plus the operations its
supported affordances enable (`cover` for `audio_input`, …), or the
config’s own `operations` list when it declares one.

```pycon
>>> operations({"supported_affordances": ["prompt", "audio_input"]})
['generate', 'cover']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### arioso.schema.param_schema(platform)

The JSON Schema (draft 2020-12) of the parameters `platform` accepts.

Each property carries `x-arioso.group`: `"common"` for a unified
affordance (the same name on every platform that has it) or `"extra"` for a
parameter only this platform has. The schema’s own `x-arioso` lists both
groups and the platform’s `operations`. Reads the config only, so no adapter
or optional dependency is loaded.

* **Parameters:**
  **platform** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Platform identifier (see [`arioso.list_platforms()`](_autosummary/arioso.html.md#arioso.list_platforms)).
* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)
* **Returns:**
  A JSON-ready dict.

### arioso.schema.schema_from_config(config)

The JSON Schema of a platform config (see [`param_schema()`](_autosummary/arioso.schema.html.md#arioso.schema.param_schema)).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)


# _autosummary/arioso.separation.html.md

# arioso.separation

Stem separation: split a mix into its parts (vocals, instrumental, drums, bass, …).

One verb, [`separate()`](_autosummary/arioso.separation.html.md#arioso.separation.separate), over every platform that can do it:

```default
import arioso

stems = arioso.separate("song.mp3")                 # free, local (denote)
stems["vocals"], stems["instrumental"]              # an AudioResult each
stems.save("out/")                                   # {name: path}

stems = arioso.separate(song, platform="sunoapi")   # paid: Suno's own stem endpoint
stems = arioso.separate(song, platform="sunoapi", stems="all")  # up to 12 stems
```

`platform="denote"` (the default) runs the fleet’s local separators through
`denote.separate` (`pip install 'arioso[stems]'`, plus torch and torchaudio for its
default backend); denote’s own backend is chosen with `backend=` (`'roformer'`,
`'demucs_mlx'`, …). Any other platform separates only if its config declares a
`separate` block and its adapter has a `separate` method:
[`separation_platforms()`](_autosummary/arioso.separation.html.md#arioso.separation.separation_platforms) lists them.

What to ask for is `stems`:

- `"vocals"` (default): two stems, `vocals` and `instrumental`. The commonest ask
  (karaoke, a vocal to re-use, an accompaniment) and the cheapest on paid platforms.
- `"all"`: every stem the platform’s model produces (4 or 6 on demucs, up to 12 on Suno).
- a list of stem names from [`STEM_NAMES`](_autosummary/arioso.separation.html.md#arioso.separation.STEM_NAMES): only those, in that order. A name the
  platform cannot produce raises; it is never dropped in silence.

The result is a [`Stems`](_autosummary/arioso.separation.html.md#arioso.separation.Stems), a read-only mapping of stem name to
[`AudioResult`](_autosummary/arioso.base.html.md#arioso.base.AudioResult), which also carries what happened on the way
(`notes`) and the provider’s own answer (`raw`).

### Module Attributes

| [`STEM_NAMES`](_autosummary/arioso.separation.html.md#arioso.separation.STEM_NAMES)     | The canonical stem names, with what each holds.    |
|-----------------------------------------------------------------|----------------------------------------------------|
| [`VOCALS_SPLIT`](_autosummary/arioso.separation.html.md#arioso.separation.VOCALS_SPLIT)   | The two-stem split that `stems="vocals"` asks for. |
| [`LOCAL_PLATFORM`](_autosummary/arioso.separation.html.md#arioso.separation.LOCAL_PLATFORM) | separation by the fleet's `denote` package.        |

### Functions

| [`check_separation`](_autosummary/arioso.separation.html.md#arioso.separation.check_separation)(stems)                      | The current state of a hosted separation job that was not waited for.                                                                                                               |
|-----------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`pick_stems`](_autosummary/arioso.separation.html.md#arioso.separation.pick_stems)(available, names, \*, platform)   | `available` restricted to `names`, in that order; raises naming what is missing.                                                                                                    |
| [`separate`](_autosummary/arioso.separation.html.md#arioso.separation.separate)(audio, \*[, platform, stems])       | Split a mix into stems (vocals, instrumental, drums, bass, ...).                                                                                                                    |
| [`separation_platforms`](_autosummary/arioso.separation.html.md#arioso.separation.separation_platforms)()                       | The platforms [`separate()`](_autosummary/arioso.separation.html.md#arioso.separation.separate) accepts: `denote` (local, free) first, then every platform whose config declares a `separate` block.      |
| [`stem_request`](_autosummary/arioso.separation.html.md#arioso.separation.stem_request)(stems)                          | Read a `stems` argument as `(kind, names)`: `kind` is `vocals`, `all` or `pick`.                                                                                                    |
| [`stems_from_arrays`](_autosummary/arioso.separation.html.md#arioso.separation.stems_from_arrays)(arrays, sr, \*, kind, ...) | A [`Stems`](_autosummary/arioso.separation.html.md#arioso.separation.Stems) from `{name: (channels, frames) array}`, adding `instrumental` (the sum of the non-vocal stems) when the request needs it. |

### Classes

| [`HostedSeparator`](_autosummary/arioso.separation.html.md#arioso.separation.HostedSeparator)(\*args, \*\*kwargs)              | What a platform's adapter provides to separate (its config also declares a `separate` block): [`separate()`](_autosummary/arioso.separation.html.md#arioso.separation.separate) calls `separate`, [`check_separation()`](_autosummary/arioso.separation.html.md#arioso.separation.check_separation) calls `get_separation`.   |
|---------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`Stems`](_autosummary/arioso.separation.html.md#arioso.separation.Stems)([stems, platform, id, status, notes, ...]) | The stems of one mix: a read-only mapping of stem name to `AudioResult`.                                                                                                                                                                                                  |

### *class* arioso.separation.HostedSeparator(\*args, \*\*kwargs)

Bases: [`Protocol`](https://docs.python.org/3/library/typing.html#typing.Protocol)

What a platform’s adapter provides to separate (its config also declares a
`separate` block): [`separate()`](_autosummary/arioso.separation.html.md#arioso.separation.separate) calls `separate`, [`check_separation()`](_autosummary/arioso.separation.html.md#arioso.separation.check_separation)
calls `get_separation`. Both raise on what the platform cannot do, before billing
where they can.

#### get_separation(task_id, `*`, keep=None, notes=())

The state of task `task_id`: pending, or its stems (`keep` only).

* **Return type:**
  [`Stems`](_autosummary/arioso.separation.html.md#arioso.separation.Stems)

#### separate(audio, `*`, stems=None, \*\*options)

Separate `audio`; poll until done unless told not to wait.

* **Return type:**
  [`Stems`](_autosummary/arioso.separation.html.md#arioso.separation.Stems)

### arioso.separation.LOCAL_PLATFORM *= 'denote'*

separation by the fleet’s `denote` package.

* **Type:**
  The local platform name

### arioso.separation.STEM_NAMES *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [str](https://docs.python.org/3/builtins/stdtypes.html#str)]* *= {'backing_vocals': 'backing vocals', 'bass': 'bass', 'brass': 'brass', 'drums': 'drum kit', 'fx': 'effects', 'guitar': 'guitars', 'instrumental': 'everything but the vocals (the accompaniment)', 'keyboard': 'keyboards', 'other': 'what the model puts in no other stem', 'percussion': 'percussion other than the kit', 'piano': 'piano', 'strings': 'strings', 'synth': 'synthesizers', 'vocals': 'the lead (or all) singing voice', 'woodwinds': 'woodwinds'}*

The canonical stem names, with what each holds. Providers’ own labels are mapped onto
these (Suno’s `vocalUrl` -> `vocals`, `backingVocalsUrl` -> `backing_vocals`;
demucs’ `vocals`, `drums`, `bass`, `other`, `guitar`, `piano` as they are).

### *class* arioso.separation.Stems(stems=dict(), platform='', id='', status='complete', notes=list(), metadata=dict(), raw=None)

Bases: [`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)

The stems of one mix: a read-only mapping of stem name to `AudioResult`.

#### stems

`{name: AudioResult}`, names from [`STEM_NAMES`](_autosummary/arioso.separation.html.md#arioso.separation.STEM_NAMES). A hosted platform
fills `audio_url` (download with [`save()`](_autosummary/arioso.separation.html.md#arioso.separation.Stems.save) or [`to_songs()`](_autosummary/arioso.separation.html.md#arioso.separation.Stems.to_songs) and
[`arioso.fetch_audio()`](_autosummary/arioso.html.md#arioso.fetch_audio)); a local one fills `audio_array` as
`(channels, frames)` with `sample_rate`.

* **Type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

#### platform

The platform that separated.

* **Type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### id

The provider’s task id (hosted platforms), else `""`.

* **Type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### status

`complete`, or `pending` when a hosted job was not waited for
([`check_separation()`](_autosummary/arioso.separation.html.md#arioso.separation.check_separation) refreshes it).

* **Type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### notes

What the facade did on the way (a stem computed, stems dropped, the
model’s licence), so nothing changes in silence.

* **Type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

#### metadata

Platform particulars (Suno’s per-stem audio ids, for WAV or MIDI).

* **Type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

#### raw

The provider’s own answer, untouched.

* **Type:**
  [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)

```pycon
>>> s = Stems({"vocals": AudioResult(audio_url="https://x/v.mp3")}, platform="p")
>>> list(s), s["vocals"].audio_url
(['vocals'], 'https://x/v.mp3')
```

#### save(folder, `*`, prefix='')

Write every stem into `folder` (created if missing) as `<prefix><name>.<ext>`.

A waveform is written as WAV, downloaded bytes in their own format (mp3 on
Suno). Returns `{name: path}`.

One stem failing does not lose the others: they are all written first, then
the error lists what was written, the URL of each stem that was not, and the
notes. A stem held only in memory is then written to a temporary folder, which
the error names.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]

#### to_songs()

One `Song` per stem (title = stem name), for the song tools.

`arioso.fetch_audio`, `arioso.tools.download_songs` and
`arioso._audio.save_song` then work on stems as on any song.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](_autosummary/arioso.base.html.md#arioso.base.Song)]

### arioso.separation.VOCALS_SPLIT *= ('vocals', 'instrumental')*

The two-stem split that `stems="vocals"` asks for.

### arioso.separation.check_separation(stems)

The current state of a hosted separation job that was not waited for.

* **Return type:**
  [`Stems`](_autosummary/arioso.separation.html.md#arioso.separation.Stems)

### arioso.separation.pick_stems(available, names, `*`, platform)

`available` restricted to `names`, in that order; raises naming what is missing.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### arioso.separation.separate(audio, `*`, platform='denote', stems=None, \*\*kwargs)

Split a mix into stems (vocals, instrumental, drums, bass, …).

* **Parameters:**
  * **audio** – The mix: a file path, bytes, an `(array, sample_rate)` pair, a
    `Song` (a Suno song is separated by its ids on `sunoapi`, with no
    upload) or an `AudioResult`; a URL string on hosted platforms.
  * **platform** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `'denote'` (default; local and free) or a platform from
    [`separation_platforms()`](_autosummary/arioso.separation.html.md#arioso.separation.separation_platforms). A hosted platform bills every call, and
    re-separating the same mix bills again.
  * **stems** – `'vocals'` (vocals + instrumental; what `None`, the default, means),
    `'all'`, or a list of names from [`STEM_NAMES`](_autosummary/arioso.separation.html.md#arioso.separation.STEM_NAMES).
  * **\*\*kwargs** – The platform’s own options; an option it does not know raises.
    `denote`: `backend` (`'roformer'`, `'demucs_mlx'`, …) and that
    backend’s options. `sunoapi`: `stem_name` (one named instrument,
    Suno’s `split_stem_advanced`; the stem is keyed by Suno’s own label,
    snake-cased), `wait_for_completion` (default True), `poll_interval`,
    `timeout`.
* **Return type:**
  [`Stems`](_autosummary/arioso.separation.html.md#arioso.separation.Stems)
* **Returns:**
  A [`Stems`](_autosummary/arioso.separation.html.md#arioso.separation.Stems) mapping of stem name to `AudioResult`.
* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – An unknown platform, a platform that cannot separate, or a stem
      name the platform cannot produce.

### arioso.separation.separation_platforms()

The platforms [`separate()`](_autosummary/arioso.separation.html.md#arioso.separation.separate) accepts: `denote` (local, free) first, then every
platform whose config declares a `separate` block. Reads configs only.

```pycon
>>> separation_platforms()[0]
'denote'
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### arioso.separation.stem_request(stems)

Read a `stems` argument as `(kind, names)`: `kind` is `vocals`, `all` or `pick`.

```pycon
>>> stem_request("vocals")
('vocals', ('vocals', 'instrumental'))
>>> stem_request("all")
('all', None)
>>> stem_request(["drums", "bass"])
('pick', ('drums', 'bass'))
>>> stem_request(["vocal"])
Traceback (most recent call last):
...
ValueError: Unknown stem name(s) ['vocal']; the names are: vocals, instrumental, backing_vocals, drums, bass, guitar, piano, keyboard, percussion, strings, brass, woodwinds, synth, fx, other
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)]

### arioso.separation.stems_from_arrays(arrays, sr, `*`, kind, names, platform, notes=(), raw=None)

A [`Stems`](_autosummary/arioso.separation.html.md#arioso.separation.Stems) from `{name: (channels, frames) array}`, adding `instrumental`
(the sum of the non-vocal stems) when the request needs it.

```pycon
>>> import numpy as np
>>> arrays = {"vocals": np.ones((1, 4)), "drums": np.ones((1, 4)), "bass": np.ones((1, 4))}
>>> s = stems_from_arrays(arrays, 10, kind="vocals", names=VOCALS_SPLIT, platform="p")
>>> list(s), s["instrumental"].audio_array.tolist(), s.notes
(['vocals', 'instrumental'], [[2.0, 2.0, 2.0, 2.0]], ['instrumental = drums + bass'])
```

* **Return type:**
  [`Stems`](_autosummary/arioso.separation.html.md#arioso.separation.Stems)


# _autosummary/arioso.services.html.md

# arioso.services

### arioso.services *= ServiceCollection(ace_step, beatoven, elevenlabs, fal_demucs, foundation_1, harmonai, jen, loudly, lyria2, lyria_rt, magenta_rt, mubert, musicgen, riffusion, stable_audio, stable_audio_25, stable_audio_3, sunoapi, udio, yue)*

Lazy mapping of platform names to `ServiceHandle` objects.

Supports both `services["sunoapi"]` and `services.sunoapi`,
both returning the same `ServiceHandle`.


# _autosummary/arioso.stem_folder.html.md

# arioso.stem_folder

Split every song of a folder into stem folders: one song at a time, resumable.

[`separate_folder()`](_autosummary/arioso.stem_folder.html.md#arioso.stem_folder.separate_folder) is the loop around [`separate()`](_autosummary/arioso.separation.html.md#arioso.separation.separate) that a folder
job needs. For each audio file of `src` it writes one WAV per stem to
`dst/<subfolder>/<song>.wav` (by default `voice/` and `accompaniment/`), at the source’s
own sample rate so the stems line up with it, and records the outcome in
`dst/separations.jsonl` (JSON lines, the last line of a song wins). A song already done
with the same settings, with all its files present, is skipped. A stem is written to a
temporary file first and renamed, so a stopped run never leaves half a stem.

A stem whose peak is over full scale is reported in the record’s `clipped` (the PCM
subtypes clip it; `subtype="FLOAT"` keeps it). Only the local platform is supported:
a hosted one bills each call, and an interrupted run would pay twice.

```pycon
>>> import tempfile, pathlib, numpy as np
>>> from arioso.base import AudioResult
>>> from arioso.separation import Stems
>>> src, dst = pathlib.Path(tempfile.mkdtemp()), pathlib.Path(tempfile.mkdtemp())
>>> _ = (src / "Lullaby.wav").write_bytes(b"RIFF")
>>> def fake(path, **kw):  # a separator that answers at once
...     tone = AudioResult(audio_array=np.zeros((2, 80)), sample_rate=8000)
...     return Stems({"vocals": tone, "instrumental": tone}, platform="denote")
>>> records = separate_folder(src, dst, separate=fake, keep_rate=False)
>>> [r["outcome"] for r in records], sorted(records[0]["files"])
(['done'], ['accompaniment/Lullaby.wav', 'voice/Lullaby.wav'])
>>> separate_folder(src, dst, separate=fake, keep_rate=False)  # resumed
[]
```

### Module Attributes

| [`DFLT_MANIFEST`](_autosummary/arioso.stem_folder.html.md#arioso.stem_folder.DFLT_MANIFEST)   | The manifest's file name, inside the target folder.                                   |
|------------------------------------------------------------------|---------------------------------------------------------------------------------------|
| [`DFLT_LAYOUT`](_autosummary/arioso.stem_folder.html.md#arioso.stem_folder.DFLT_LAYOUT)     | The subfolder of `dst` each stem goes to; a stem not named here goes to its own name. |

### Functions

| [`separate_folder`](_autosummary/arioso.stem_folder.html.md#arioso.stem_folder.separate_folder)(src, dst, \*[, platform, ...])   | Separate every audio file of `src` into stem folders under `dst`.   |
|---------------------------------------------------------------------------------------------------|---------------------------------------------------------------------|

### arioso.stem_folder.DFLT_LAYOUT *= {'instrumental': 'accompaniment', 'vocals': 'voice'}*

The subfolder of `dst` each stem goes to; a stem not named here goes to its own name.

### arioso.stem_folder.DFLT_MANIFEST *= 'separations.jsonl'*

The manifest’s file name, inside the target folder.

### arioso.stem_folder.separate_folder(src, dst, `*`, platform='denote', stems='vocals', layout=None, subtype='PCM_24', keep_rate=True, only=None, separate=None, manifest='separations.jsonl', extensions=('.wav', '.mp3', '.m4a', '.aac', '.flac', '.ogg', '.aiff', '.aif'), \*\*separate_kwargs)

Separate every audio file of `src` into stem folders under `dst`.

Returns the records written this run (songs already done are not repeated). Needs
`soundfile`, and `soxr` or `librosa` when a model’s rate differs from the source’s.

* **Parameters:**
  * **src** – The folder of songs (files with one of `extensions`).
  * **dst** – The folder for the stem folders and the manifest (created if missing).
  * **platform** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `'denote'`, the local separator.
  * **stems** – As [`separate()`](_autosummary/arioso.separation.html.md#arioso.separation.separate): `'vocals'`, `'all'` or names.
  * **layout** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]) – Stem name to subfolder of `dst` (default [`DFLT_LAYOUT`](_autosummary/arioso.stem_folder.html.md#arioso.stem_folder.DFLT_LAYOUT)).
  * **subtype** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The WAV subtype (`'PCM_24'`, `'PCM_16'`, `'FLOAT'`).
  * **keep_rate** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Resample the stems back to the source file’s sample rate.
  * **only** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]) – Source file stems to separate (default every file).
  * **separate** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)]) – `(path, *, stems, **kwargs) -> Stems` (default `arioso.separate`).
  * **manifest** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The manifest’s name in `dst`.
  * **\*\*separate_kwargs** – Passed to every separation (`backend`, …).
* **Raises:**
  * [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – A hosted platform, or two songs sharing a file stem.
  * [**ResourcesBusyError**](_autosummary/arioso.base.html.md#arioso.base.ResourcesBusyError) – The machine cannot take the model now; run again later.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)


# _autosummary/arioso.tools.html.md

# arioso.tools

High-level tools for common arioso workflows (submit, poll, download).

### Functions

| [`download_songs`](_autosummary/arioso.tools.html.md#arioso.tools.download_songs)(songs, target_folder, \*[, ...])   | Download completed songs to *target_folder*.                         |
|----------------------------------------------------------------------------------------------------|----------------------------------------------------------------------|
| [`ensure_adapter`](_autosummary/arioso.tools.html.md#arioso.tools.ensure_adapter)([adapter])                         | Return a ready-to-use platform adapter.                              |
| [`extract_style`](_autosummary/arioso.tools.html.md#arioso.tools.extract_style)(filename)                           | Parse style from a filename like `barry_{key}_{bpm}bpm_{Style}.wav`. |
| [`poll_status`](_autosummary/arioso.tools.html.md#arioso.tools.poll_status)(task_id, \*[, poll_interval, ...])    | Poll until a task completes.                                         |
| [`safe_name`](_autosummary/arioso.tools.html.md#arioso.tools.safe_name)(text)                                   | Convert arbitrary text to a filesystem-safe string.                  |
| [`submit_cover`](_autosummary/arioso.tools.html.md#arioso.tools.submit_cover)(source_path, \*[, style, ...])       | Submit an upload-cover job.                                          |
| [`wav_to_mp3`](_autosummary/arioso.tools.html.md#arioso.tools.wav_to_mp3)(wav_path, \*[, max_duration])          | Convert wav to a trimmed mp3.                                        |

### arioso.tools.download_songs(songs, target_folder, `*`, name_prefix='cover', adapter=None)

Download completed songs to *target_folder*. Returns list of saved paths.

### arioso.tools.ensure_adapter(adapter='sunoapi')

Return a ready-to-use platform adapter.

`adapter` can be:

- An existing adapter instance — returned as-is.
- A platform config dict — instantiated via its `Adapter` class.
- A string that is a valid platform name (e.g. `"sunoapi"`) — loaded
  from the arioso registry.
- `None` — falls back to `DFLT_PLATFORM`.

Raises `ValueError` for unrecognised inputs.

### arioso.tools.extract_style(filename)

Parse style from a filename like `barry_{key}_{bpm}bpm_{Style}.wav`.

### arioso.tools.poll_status(task_id, `*`, poll_interval=15, timeout=600, adapter=None)

Poll until a task completes. Returns list of completed Song objects.

### arioso.tools.safe_name(text)

Convert arbitrary text to a filesystem-safe string.

### arioso.tools.submit_cover(source_path, \*, style='', prompt='', instrumental=True, model='V6', audio_weight=0.5, style_weight=0.5, source_prep=functools.partial(<function wav_to_mp3>, max_duration=480), adapter='sunoapi')

Submit an upload-cover job. Returns `(task_id, source_path)`.

* **Parameters:**
  * **source_path** – Path to source audio file.
  * **source_prep** – Callable `(path) -> path` to prepare the source file
    before upload (e.g. convert wav to mp3).  Defaults to
    [`wav_to_mp3()`](_autosummary/arioso.tools.html.md#arioso.tools.wav_to_mp3) (trimmed to *max_duration*).
  * **adapter** – Platform adapter, config dict, platform name, or `None`.

The caller is responsible for cleaning up *source_path* when done.

### arioso.tools.wav_to_mp3(wav_path, `*`, max_duration=480)

Convert wav to a trimmed mp3. Returns path to a temp mp3 file.

The caller is responsible for deleting the temp file when done.


# _autosummary/arioso.transcription.html.md

# arioso.transcription

`arioso.transcribe`: audio to MIDI, locally through `denote.transcribe`.

The default backend is denote’s (basic-pitch, Apache-2.0). A hosted platform would
declare a `transcribe` block in its config and have `transcribe(audio, **options)`
on its adapter, returning a [`Transcription`](_autosummary/arioso.transcription.html.md#arioso.transcription.Transcription); none does yet.

### Module Attributes

| [`BASIC_PITCH_MIN_NOTE_SECONDS`](_autosummary/arioso.transcription.html.md#arioso.transcription.BASIC_PITCH_MIN_NOTE_SECONDS)   | basic-pitch's own shortest note, in seconds.   |
|---------------------------------------------------------------------------------|------------------------------------------------|

### Functions

| [`transcribe`](_autosummary/arioso.transcription.html.md#arioso.transcription.transcribe)(audio, \*[, platform])   | Transcribe audio to MIDI.                                                                                          |
|--------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------|
| [`transcription_platforms`](_autosummary/arioso.transcription.html.md#arioso.transcription.transcription_platforms)()           | The platforms [`transcribe()`](_autosummary/arioso.transcription.html.md#arioso.transcription.transcribe) accepts: `denote` (local, free) first. |

### Classes

| [`Transcription`](_autosummary/arioso.transcription.html.md#arioso.transcription.Transcription)(midi[, events, platform, ...])   | The notes heard in one piece of audio.   |
|-------------------------------------------------------------------------------------------------|------------------------------------------|

### arioso.transcription.BASIC_PITCH_MIN_NOTE_SECONDS *= 0.128*

basic-pitch’s own shortest note, in seconds.

### *class* arioso.transcription.Transcription(midi, events=list(), platform='', backend='', notes=list(), raw=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The notes heard in one piece of audio.

#### midi

A `pretty_midi.PrettyMIDI` ([`save()`](_autosummary/arioso.transcription.html.md#arioso.transcription.Transcription.save) writes it).

* **Type:**
  [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)

#### events

The note events, as the backend gives them.

* **Type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

#### platform

The platform that transcribed.

* **Type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### backend

The model or backend that ran.

* **Type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### notes

What the facade did on the way, so nothing changes in silence.

* **Type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

#### raw

The backend’s own answer, untouched.

* **Type:**
  [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)

```pycon
>>> Transcription(midi=None, platform="p").events
[]
```

#### save(path)

Write the MIDI file at `path` (folders made) and return its path.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### arioso.transcription.transcribe(audio, `*`, platform='denote', \*\*kwargs)

Transcribe audio to MIDI.

* **Parameters:**
  * **audio** – A file path, bytes, an `(array, sample_rate)` pair, a `Song`
    or an `AudioResult`.
  * **platform** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `'denote'` (default; local and free) or a platform from
    [`transcription_platforms()`](_autosummary/arioso.transcription.html.md#arioso.transcription.transcription_platforms).
  * **\*\*kwargs** – The platform’s own options; one it does not know raises.
    `denote`: `backend` and that backend’s options (basic-pitch:
    `onset_threshold`, `frame_threshold`, …).
* **Return type:**
  [`Transcription`](_autosummary/arioso.transcription.html.md#arioso.transcription.Transcription)
* **Returns:**
  A [`Transcription`](_autosummary/arioso.transcription.html.md#arioso.transcription.Transcription).

### arioso.transcription.transcription_platforms()

The platforms [`transcribe()`](_autosummary/arioso.transcription.html.md#arioso.transcription.transcribe) accepts: `denote` (local, free) first.

```pycon
>>> transcription_platforms()[0]
'denote'
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]


# _autosummary/arioso.translation.html.md

# arioso.translation

Parameter translation layer.

Translates between the unified affordance names and each platform’s
native parameter names, applying type coercions along the way.

### Module Attributes

| [`ALWAYS_RAISE_UNSUPPORTED`](_autosummary/arioso.translation.html.md#arioso.translation.ALWAYS_RAISE_UNSUPPORTED)   | Affordances that always raise on an unsupported platform, regardless of that platform's own `on_unsupported_param` policy.   |
|-----------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------|

### Functions

| [`check_supported_params`](_autosummary/arioso.translation.html.md#arioso.translation.check_supported_params)(kwargs, config, \*[, ...])   | Warn or raise for kwargs not declared in a platform's `supported_affordances`.   |
|------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------|
| [`make_generate_func`](_autosummary/arioso.translation.html.md#arioso.translation.make_generate_func)(config)                          | Build a generate() callable from a platform config.                              |
| [`make_kwargs_trans`](_autosummary/arioso.translation.html.md#arioso.translation.make_kwargs_trans)(param_map, \*[, ...])             | Build a kwargs translation function from a platform's param_map.                 |

### arioso.translation.ALWAYS_RAISE_UNSUPPORTED *= ('lyrics',)*

Affordances that always raise on an unsupported platform, regardless of
that platform’s own `on_unsupported_param` policy. Losing these silently
is losing *content*, not a quality knob – e.g. an instrumental with none
of the caller’s words in it, with no signal that happened. See
thorwhalen/arioso#3.

### arioso.translation.check_supported_params(kwargs, config, `*`, always_raise=('lyrics',))

Warn or raise for kwargs not declared in a platform’s `supported_affordances`.

`on_unsupported_param` was, until thorwhalen/arioso#3, only ever enforced
inside [`make_kwargs_trans()`](_autosummary/arioso.translation.html.md#arioso.translation.make_kwargs_trans) – reached solely by the REST-fallback
`generate` built by [`make_generate_func()`](_autosummary/arioso.translation.html.md#arioso.translation.make_generate_func). Every platform that ships
a custom `adapter.py` (which is all 14, as of this writing) never went
through that translator: its `Adapter.generate(..., **kwargs)` absorbed
and silently dropped anything unsupported, regardless of the config’s
declared policy. Call this once, uniformly, before dispatching to *any*
adapter – see `arioso.generate`/`arioso.generate_many`.

This only validates; it does not translate or drop keys itself. The
caller’s kwargs are passed to the adapter unchanged either way.

* **Parameters:**
  * **kwargs** ([`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)) – The unified-name kwargs about to be passed to an adapter
    (must not include `prompt`).
  * **config** ([`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)) – The platform’s `PLATFORM_CONFIG` dict.
  * **always_raise** ([`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)) – Affordance names that raise unconditionally when
    unsupported, overriding the platform’s own policy.
* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### arioso.translation.make_generate_func(config)

Build a generate() callable from a platform config.

This is the fallback when no custom adapter.py is provided.
For REST API platforms, it builds the HTTP function from the config
and wraps it with parameter translation and output normalization.

* **Parameters:**
  **config** ([`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)) – A PLATFORM_CONFIG dict.
* **Return type:**
  [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)
* **Returns:**
  A callable that accepts unified affordance kwargs and returns
  a Song.

### arioso.translation.make_kwargs_trans(param_map, `*`, on_unsupported='warn', passthrough=())

Build a kwargs translation function from a platform’s param_map.

The returned function transforms:

```default
{common_name: value, ...}  ->  {native_name: coerced_value, ...}
```

* **Parameters:**
  * **param_map** ([`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)) – Dict mapping common affordance names to native config
    dicts.  Each value has keys: `native_name` (str),
    `coerce` (optional callable), `adapter_handled` (optional
    bool), `type` (optional Python class: narrows the AFFORDANCES
    type for the soft type check in `arioso.services`, e.g. `str`
    for a `continue_from` that is a clip id on that platform).
  * **on_unsupported** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – What to do with params not in param_map.
    One of ‘warn’, ‘raise’, or ‘ignore’.
  * **passthrough** – Adapter-only keyword names (a config’s
    `adapter_params`) passed through untranslated and unwarned.
* **Return type:**
  [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)], [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]
* **Returns:**
  A function that translates outer kwargs to inner kwargs.


# ai-agents.html.md

# For AI agents

`arioso` ships artifacts for coding agents alongside its code. This page lists
them, says where each lives in the repository, and points at the
machine-readable copies of this documentation.

## Skills

Skills are folders holding a `SKILL.md` (the [Agent Skills](https://agentskills.io) format): a description that tells an agent when to use it and a body with the procedure. Install one into your agent with `gh skill` (any host: `--agent claude-code`, `copilot`, `cursor`, `codex`, `gemini`), or use the copy bundled in the wheel.

### `arioso`

Generate music with AI using the `arioso` package — one Python interface over 16 music-generation backends (Suno, ElevenLabs Music, Udio, YuE, ACE-Step, MusicGen, Stable Audio, Stable Audio 2.5, Riffusion, Harmonai, Lyria, Mubert, Beatoven, Loudly, Jen). Use when the user wants to “make a song”, “generate music”, “write a song about X”, “turn this poem/text/script into a song”, “set these lyrics to music”, “text to music”, “make a theme tune”, “I need background music”, or “a royalty-free instrumental track”, “music under the narration”, “a bed for this voice-over”, “split this song into stems”, “isolate the vocals”, “remove the vocals / karaoke version” — or when they name a platform (Suno, ElevenLabs Music, Udio, MusicGen, Stable Audio, Riffusion, Lyria). Covers the one-line call, which five backends can actually SING lyrics you wrote (the other eleven drop them silently), the Suno customMode title/genre requirement, which backends are free versus paid, polling an async job, and writing the audio to disk.

```bash
gh skill install thorwhalen/arioso arioso --agent claude-code
```

Source: [`arioso/data/skills/arioso`](https://github.com/thorwhalen/arioso/tree/HEAD/arioso/data/skills/arioso) (bundled with the pip package).

### `arioso-story-music`

Design, order and place the music of a spoken story: an audio story, radio play, audiobook chapter, bedtime or adventure story, story podcast. Use for “add music to this story”, “a theme and some bridges”, “opening and closing theme for a story podcast”, “music fading in and out between scenes”, “period music for a story set in …”, “short cues instead of a whole song”, “several cues in one ElevenLabs generation”, “where should the music go”. Not for a continuous bed under a narration (arioso.scoring), a whole song (the arioso skill) or sound effects. Covers what each cue is for and where silence is better, adventure writing, blending in the music of a place and time, ordering a matching set of exact-length cues in ONE generation billed by duration (arioso.cues), and laying it into a voiced track.

```bash
gh skill install thorwhalen/arioso arioso-story-music --agent claude-code
```

Source: [`arioso/data/skills/arioso-story-music`](https://github.com/thorwhalen/arioso/tree/HEAD/arioso/data/skills/arioso-story-music) (bundled with the pip package).

The bundled skills are also on disk after `pip install arioso`, under the package’s `data/skills/` directory; link them into an agent without network access with `skill link-skills <that directory>`.

## Instruction files

Files agents read before working in this repository.

- [`CLAUDE.md`](https://github.com/thorwhalen/arioso/tree/HEAD/CLAUDE.md): read by Claude Code

## Machine-readable documentation

This site publishes the same documentation in forms that fit an agent’s context window:

- [`llms.txt`](https://thorwhalen.github.io/arioso/llms.txt): an index of every page with a one-line description ([llms.txt](https://llmstxt.org) format)
- [`arioso.md`](https://thorwhalen.github.io/arioso/arioso.md): the whole documentation as one Markdown file
- `<page>.html.md`: a rendered Markdown twin of every page, advertised from each page’s `<head>` with `<link rel="alternate" type="text/markdown">`
- [`objects.inv`](https://thorwhalen.github.io/arioso/objects.inv): the Sphinx inventory: a symbol-to-URL index (`sphobjinv convert plain objects.inv -`)


# about-this-build.html.md

# About this build

This documentation was built on **2026-12-29 20:32 UTC** from commit 14ca7b1 on branch main, for **arioso 0.0.104** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 14ca7b1179378f8c65c1f556be8505a69bf386fc |
| Branch              | main                                     |
| Tags at this commit | 0.0.104                                  |
| Working tree        | clean                                    |
| Remote              | https://github.com/thorwhalen/arioso     |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | thorwhalen/arioso                                                             |
| Run          | 52607404010                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | e5b5e7615924213c719e8bb5b681608faab6d042 (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.36  |
| Sphinx   | 9.1.1   |
| docutils | 0.22.4  |
| Python   | 3.12.16 |

## Configuration as resolved

|               |                                         |
|---------------|-----------------------------------------|
| theme         | auto (Sphinx theme pydata_sphinx_theme) |
| accent        | #923240                                 |
| api_generator | autosummary                             |
| ignore        | tests/, scrap/, examples/               |
| agent_outputs | true                                    |
| aggregates    | md                                      |
| ai_artifacts  | true                                    |

## Package on PyPI

Latest release: 0.0.104, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/thorwhalen/arioso && cd arioso
git checkout 14ca7b1179378f8c65c1f556be8505a69bf386fc
pip install "epythet==0.2.36"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).


