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
[`extension_platforms()`](#arioso.extension.extension_platforms) lists them. The result is one [`Song`](arioso.base.html.md#arioso.base.Song)
per take (a hosted platform may bill one call and return two). What a platform cannot
do raises; it is never dropped in silence.

### Module Attributes

| [`LOCAL_PLATFORM`](#arioso.extension.LOCAL_PLATFORM)   | The local default platform.   |
|-------------------------------------------------------------------|-------------------------------|

### Functions

| [`extend`](#arioso.extension.extend)(audio, \*[, seconds, prompt, platform])   | Continue `audio` past its end.                                                                            |
|---------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------|
| [`extension_platforms`](#arioso.extension.extension_platforms)()                            | The platforms [`extend()`](#arioso.extension.extend) accepts, the local default first. |

### arioso.extension.LOCAL_PLATFORM *= 'musicgen'*

The local default platform.

### arioso.extension.extend(audio, `*`, seconds=None, prompt='', platform='musicgen', \*\*kwargs)

Continue `audio` past its end.

* **Parameters:**
  * **audio** – What to continue: a file path, bytes, an `(array, sample_rate)` pair, a
    [`Song`](arioso.base.html.md#arioso.base.Song) or an [`AudioResult`](arioso.base.html.md#arioso.base.AudioResult) (one that is
    only a URL is downloaded or passed on); on `sunoapi` also a URL or a Suno
    clip id.
  * **seconds** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – New audio wanted. `None` is the platform’s own length (musicgen: 10 s);
    a platform that takes no length refuses one.
  * **prompt** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – A description of how it should go on.
  * **platform** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `'musicgen'` (default; local) or a platform from
    [`extension_platforms()`](#arioso.extension.extension_platforms). A hosted platform bills every call.
  * **\*\*kwargs** – The platform’s own options; an option it does not know raises.
    `musicgen`: `continue_at`, `prompt_seconds`, `model`,
    `temperature`, `top_k`, `top_p`, `guidance`. `sunoapi`:
    the options of its `extend` (a Suno clip) or `upload_extend` (a file or
    URL), and `wait_for_completion` (default True).
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](arioso.base.html.md#arioso.base.Song)]
* **Returns:**
  A list of [`Song`](arioso.base.html.md#arioso.base.Song), one per take.
* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – An unknown platform, one that cannot extend, or a request it cannot
      honour.

### arioso.extension.extension_platforms()

The platforms [`extend()`](#arioso.extension.extend) accepts, the local default first. Reads configs only.

```pycon
>>> extension_platforms()[0]
'musicgen'
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]
