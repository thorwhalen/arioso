# arioso.transcription

`arioso.transcribe`: audio to MIDI, locally through `denote.transcribe`.

The default backend is denote’s (basic-pitch, Apache-2.0). A hosted platform would
declare a `transcribe` block in its config and have `transcribe(audio, **options)`
on its adapter, returning a [`Transcription`](#arioso.transcription.Transcription); none does yet.

### Module Attributes

| [`BASIC_PITCH_MIN_NOTE_SECONDS`](#arioso.transcription.BASIC_PITCH_MIN_NOTE_SECONDS)   | basic-pitch's own shortest note, in seconds.   |
|---------------------------------------------------------------------------------|------------------------------------------------|

### Functions

| [`transcribe`](#arioso.transcription.transcribe)(audio, \*[, platform])   | Transcribe audio to MIDI.                                                                                          |
|--------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------|
| [`transcription_platforms`](#arioso.transcription.transcription_platforms)()           | The platforms [`transcribe()`](#arioso.transcription.transcribe) accepts: `denote` (local, free) first. |

### Classes

| [`Transcription`](#arioso.transcription.Transcription)(midi[, events, platform, ...])   | The notes heard in one piece of audio.   |
|-------------------------------------------------------------------------------------------------|------------------------------------------|

### arioso.transcription.BASIC_PITCH_MIN_NOTE_SECONDS *= 0.128*

basic-pitch’s own shortest note, in seconds.

### *class* arioso.transcription.Transcription(midi, events=list(), platform='', backend='', notes=list(), raw=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The notes heard in one piece of audio.

#### midi

A `pretty_midi.PrettyMIDI` ([`save()`](#arioso.transcription.Transcription.save) writes it).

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
    [`transcription_platforms()`](#arioso.transcription.transcription_platforms).
  * **\*\*kwargs** – The platform’s own options; one it does not know raises.
    `denote`: `backend` and that backend’s options (basic-pitch:
    `onset_threshold`, `frame_threshold`, …).
* **Return type:**
  [`Transcription`](#arioso.transcription.Transcription)
* **Returns:**
  A [`Transcription`](#arioso.transcription.Transcription).

### arioso.transcription.transcription_platforms()

The platforms [`transcribe()`](#arioso.transcription.transcribe) accepts: `denote` (local, free) first.

```pycon
>>> transcription_platforms()[0]
'denote'
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]
