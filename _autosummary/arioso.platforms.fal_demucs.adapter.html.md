# arioso.platforms.fal_demucs.adapter

Stem separation on `fal-ai/demucs`: billed per second of audio, on every call.

The call blocks until the stems are ready, so there is no job to poll. `stems='vocals'`
also needs the sum of the non-vocal stems, which fal does not return: those are
downloaded as WAV and summed here.

### Classes

| [`Adapter`](#arioso.platforms.fal_demucs.adapter.Adapter)(config, \*[, run, upload, download])   | `separate` for `fal-ai/demucs`; the transport is injectable for tests.   |
|-------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------|

### *class* arioso.platforms.fal_demucs.adapter.Adapter(config, `*`, run=None, upload=None, download=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

`separate` for `fal-ai/demucs`; the transport is injectable for tests.

#### separate(audio, `*`, stems=None, model=None, shifts=None, overlap=None, output_format=None)

Split `audio` (a URL, or anything [`arioso.enhance()`](arioso.html.md#arioso.enhance) accepts) with Demucs.

* **Parameters:**
  * **stems** – `'vocals'` or `None` (vocals + instrumental), `'all'`, or names.
  * **model** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – A Demucs model (the config’s `separate.models`); by default
    `htdemucs`, or `htdemucs_6s` when guitar or piano is asked.
  * **shifts** ([`int`](https://docs.python.org/3/builtins/functions.html#int) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Random shifts to average, 1-10 (more is slower; fal’s default 1).
  * **overlap** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Overlap between segments, 0-1.
  * **output_format** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – `'mp3'` or `'wav'` (default). `'vocals'` needs WAV,
    since the instrumental is summed here.
* **Return type:**
  [`Stems`](arioso.separation.html.md#arioso.separation.Stems)

What has been paid for is not thrown away: when a stem is missing or the
instrumental cannot be summed, the stems that exist come back as URLs, and
the notes say what failed.
