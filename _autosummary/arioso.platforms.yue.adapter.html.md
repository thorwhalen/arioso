# arioso.platforms.yue.adapter

YuE adapter supporting fal.ai REST API and local CLI backends.

### Module Attributes

| [`RUNTIME_VAR`](#arioso.platforms.yue.adapter.RUNTIME_VAR)   | Environment variable that sets yue's runtime when the call does not.   |
|----------------------------------------------------------------|------------------------------------------------------------------------|

### Classes

| [`Adapter`](#arioso.platforms.yue.adapter.Adapter)(config)   | YuE adapter with dual backend support.   |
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
  [`Song`](arioso.base.html.md#arioso.base.Song)
* **Returns:**
  A Song with audio_url or audio_bytes populated.

### arioso.platforms.yue.adapter.RUNTIME_VAR *= 'ARIOSO_YUE_RUNTIME'*

Environment variable that sets yue’s runtime when the call does not.
