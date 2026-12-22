# arioso.base

Core types and constants for arioso.

Defines the unified output types (Song, AudioResult) and the canonical
set of affordance names that all platform adapters map to.

### Module Attributes

| [`COMMERCIAL_USE_VALUES`](#arioso.base.COMMERCIAL_USE_VALUES)   | What a platform's `commercial_use` config field may say, about using its output commercially: the weights' licence allows it (`"yes"`), forbids it (`"no"`), allows it under conditions such as a revenue cap or use restrictions (`"conditional"`), the weights are not public and the hosted service's own terms decide (`"provider terms"`), or the terms are not settled: the licence is unstated, disputed or withdrawn, or the training-data chain is doubtful (`"unclear"`).   |
|--------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|

### Classes

| [`Affordance`](#arioso.base.Affordance)(name, type, description[, ...])      | Descriptor for a unified parameter affordance.           |
|--------------------------------------------------------------------------------------------------|----------------------------------------------------------|
| [`AudioResult`](#arioso.base.AudioResult)([audio_bytes, audio_url, ...])      | Unified audio output from any music generation platform. |
| [`Song`](#arioso.base.Song)([id, title, status, audio, metadata, ...]) | A generated song with its metadata and audio data.       |

### Exceptions

| [`CatalogMatchError`](#arioso.base.CatalogMatchError)(message, \*[, task_id, code])   | A platform refused the input audio because it matches a catalogued recording.   |
|----------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------|
| [`ResourcesBusyError`](#arioso.base.ResourcesBusyError)                                | A local model was not loaded: the machine is short of memory or already busy.   |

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
  [`type`](#arioso.base.Affordance.type)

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
  [`AudioResult`](#arioso.base.AudioResult)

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
