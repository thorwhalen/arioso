# arioso.platforms.sunoapi.adapter

Suno adapter via sunoapi.org REST API.

### Module Attributes

| [`SUNO_V6_MAX_LYRICS`](#arioso.platforms.sunoapi.adapter.SUNO_V6_MAX_LYRICS)     | Longest lyrics the V6 family takes (docs.sunoapi.org, 2026-12).                                                                                                                                          |
|-------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`STATUS_READ_TIMEOUT_S`](#arioso.platforms.sunoapi.adapter.STATUS_READ_TIMEOUT_S)  | a stalled connection must not hold a wait past its limit (the wait asks again).                                                                                                                          |
| [`DFLT_TAKES`](#arioso.platforms.sunoapi.adapter.DFLT_TAKES)             | How many takes a generation makes, and the operations that make another number.                                                                                                                          |
| [`REPLACE_SECTION_MODELS`](#arioso.platforms.sunoapi.adapter.REPLACE_SECTION_MODELS) | The models `/api/v1/generate/replace-section` takes for an upload (the docs, 2026-12).                                                                                                                   |
| [`SPEECH_MODELS`](#arioso.platforms.sunoapi.adapter.SPEECH_MODELS)          | The models `/api/v1/generate/speech` takes.                                                                                                                                                              |
| [`VOICE_LANGUAGES`](#arioso.platforms.sunoapi.adapter.VOICE_LANGUAGES)        | The languages `/api/v1/voice/validate` takes.                                                                                                                                                            |
| [`VOICE_SKILLS`](#arioso.platforms.sunoapi.adapter.VOICE_SKILLS)           | What `/api/v1/voice/generate` takes as `singerSkillLevel`.                                                                                                                                               |
| [`SOUND_KEYS`](#arioso.platforms.sunoapi.adapter.SOUND_KEYS)             | The keys `/api/v1/generate/sounds` takes.                                                                                                                                                                |
| [`PERSONA_MODELS`](#arioso.platforms.sunoapi.adapter.PERSONA_MODELS)         | `style_persona` for a [`Adapter.persona()`](#arioso.platforms.sunoapi.adapter.Adapter.persona) id (Suno's default), `voice_persona` for a [`Adapter.voice()`](#arioso.platforms.sunoapi.adapter.Adapter.voice) id. |
| [`PERSONA_MODEL_VERSIONS`](#arioso.platforms.sunoapi.adapter.PERSONA_MODEL_VERSIONS) | The model versions on which `personaModel` may be sent.                                                                                                                                                  |
| [`MASHUP_MODELS`](#arioso.platforms.sunoapi.adapter.MASHUP_MODELS)          | The models `/api/v1/generate/mashup` takes (the live docs, 2026-12).                                                                                                                                     |

### Classes

| [`Adapter`](#arioso.platforms.sunoapi.adapter.Adapter)(config, \*[, task_store])   | Adapter for Suno music generation via sunoapi.org.   |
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

Takes the arguments of [`add_vocals()`](#arioso.platforms.sunoapi.adapter.Adapter.add_vocals); `style` describes the
accompaniment (the API’s `tags`).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](arioso.base.html.md#arioso.base.Song)]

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
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](arioso.base.html.md#arioso.base.Song)]
* **Returns:**
  List of Song objects; with `wait_for_completion=False` one pending
  Song whose id is the task id (read it with [`get_status()`](#arioso.platforms.sunoapi.adapter.Adapter.get_status)).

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
  An [`AudioResult`](arioso.base.html.md#arioso.base.AudioResult) with the WAV’s URL (kept 15 days), or,
  when not waiting, the conversion’s task id (read it with [`get_wav()`](#arioso.platforms.sunoapi.adapter.Adapter.get_wav)).

#### cover_art(song, `*`, wait_for_completion=True, poll_interval=5.0, timeout=300.0)

Cover images for a generation task (`/api/v1/suno/cover/generate`; billed
by Suno). Suno makes them once per task: asking again reads the first request.

* **Parameters:**
  * **song** – A Suno `Song` from a generation, or that generation’s task id.
  * **wait_for_completion** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Poll until the images are ready (default).
* **Returns:**
  The image URLs (kept 14 days; usually two), or, when not waiting, the cover
  task’s id (read it with [`get_cover_art()`](#arioso.platforms.sunoapi.adapter.Adapter.get_cover_art)).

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
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](arioso.base.html.md#arioso.base.Song)]
* **Returns:**
  Pending Songs (or complete ones with `wait_for_completion`).

#### extend_audio(audio, `*`, seconds=None, prompt='', wait_for_completion=True, \*\*options)

`arioso.extend()` on Suno. Billed.

A Suno `Song` from a generation, or a clip’s audio id, goes to [`extend()`](#arioso.platforms.sunoapi.adapter.Adapter.extend);
everything else (a file, URL, bytes, waveform, another platform’s `Song`) is
uploaded to `upload_extend()`. `prompt`, `style` and `genre` are one
thing here, the style (Suno’s own `prompt` is lyrics: pass `lyrics`), so give
one of them.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](arioso.base.html.md#arioso.base.Song)]

#### fetch_audio(song)

Download the audio bytes for a Song that has an audio_url.

* **Parameters:**
  **song** ([`Song`](arioso.base.html.md#arioso.base.Song)) – A Song object with a populated audio_url.
* **Return type:**
  [`Song`](arioso.base.html.md#arioso.base.Song)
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

The state of a separation task, as [`Stems`](arioso.separation.html.md#arioso.separation.Stems).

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
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](arioso.base.html.md#arioso.base.Song)]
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
  * **song_or_task_id** ([`Song`](arioso.base.html.md#arioso.base.Song) | [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – a completed `Song` from `get_status` /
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
  not waiting, the task id (read it with [`get_lyrics()`](#arioso.platforms.sunoapi.adapter.Adapter.get_lyrics)).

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
  * **model** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – One of [`MASHUP_MODELS`](#arioso.platforms.sunoapi.adapter.MASHUP_MODELS).
  * **vocal_gender** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Custom mode only.
  * **style_weight** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Custom mode only.
  * **weirdness** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Custom mode only.
  * **audio_weight** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – How much the two recordings count, 0-1.
  * **wait_for_completion** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Poll until the songs are ready.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](arioso.base.html.md#arioso.base.Song)]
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
  with [`get_midi()`](#arioso.platforms.sunoapi.adapter.Adapter.get_midi)).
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
  (read it with [`get_music_video()`](#arioso.platforms.sunoapi.adapter.Adapter.get_music_video)).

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
  recovery task’s id (read it with [`get_recovered_links()`](#arioso.platforms.sunoapi.adapter.Adapter.get_recovered_links)).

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
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](arioso.base.html.md#arioso.base.Song)]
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
    a pending [`Stems`](arioso.separation.html.md#arioso.separation.Stems); see [`get_separation()`](#arioso.platforms.sunoapi.adapter.Adapter.get_separation).
* **Returns:**
  [`Stems`](arioso.separation.html.md#arioso.separation.Stems) of stem URLs (mp3). Each stem’s Suno audio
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
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](arioso.base.html.md#arioso.base.Song)]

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
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](arioso.base.html.md#arioso.base.Song)]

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
  * **task_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – From [`voice_phrase()`](#arioso.platforms.sunoapi.adapter.Adapter.voice_phrase).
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
  [`get_voice()`](#arioso.platforms.sunoapi.adapter.Adapter.get_voice)). Suno takes it as `personaId` with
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
  then give that recording to [`voice()`](#arioso.platforms.sunoapi.adapter.Adapter.voice). When not waiting, the task id
  (read it with [`get_voice_phrase()`](#arioso.platforms.sunoapi.adapter.Adapter.get_voice_phrase)).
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
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](arioso.base.html.md#arioso.base.Song)]

### arioso.platforms.sunoapi.adapter.DFLT_TAKES *= 2*

How many takes a generation makes, and the operations that make another number.

### arioso.platforms.sunoapi.adapter.MASHUP_MODELS *= ('V4', 'V4_5', 'V4_5PLUS', 'V4_5ALL', 'V5')*

The models `/api/v1/generate/mashup` takes (the live docs, 2026-12).

### arioso.platforms.sunoapi.adapter.PERSONA_MODELS *= ('style_persona', 'voice_persona')*

`style_persona` for a [`Adapter.persona()`](#arioso.platforms.sunoapi.adapter.Adapter.persona) id (Suno’s
default), `voice_persona` for a [`Adapter.voice()`](#arioso.platforms.sunoapi.adapter.Adapter.voice) id.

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
