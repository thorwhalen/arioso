# arioso.inpainting

`arioso.inpaint`: redo one stretch of a piece of music and keep the rest.

```default
import arioso

takes = arioso.inpaint(song, start=30, end=45, platform="sunoapi",
                       lyrics="new words", full_lyrics="all the words, updated")
```

A platform inpaints only if its config declares an `inpaint` block naming the adapter
method ([`inpainting_platforms()`](#arioso.inpainting.inpainting_platforms) lists them). Every current one is paid, so
`platform` has no default: nothing is billed unless it is named.

### Functions

| [`inpaint`](#arioso.inpainting.inpaint)(audio, \*, start, end, platform, \*\*kwargs)   | Regenerate `audio` between `start` and `end` seconds.                             |
|---------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------|
| [`inpainting_platforms`](#arioso.inpainting.inpainting_platforms)()                                 | The platforms [`inpaint()`](#arioso.inpainting.inpaint) accepts. |

### arioso.inpainting.inpaint(audio, `*`, start, end, platform, \*\*kwargs)

Regenerate `audio` between `start` and `end` seconds.

* **Parameters:**
  * **audio** – What to edit, in any form the platform takes (on `sunoapi`: a Suno
    `Song`, a clip id with `task_id`, or a recording to upload).
  * **start** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – The segment to replace, in seconds.
  * **end** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – The segment to replace, in seconds.
  * **platform** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – One of [`inpainting_platforms()`](#arioso.inpainting.inpainting_platforms). It bills every call.
  * **\*\*kwargs** – The platform’s own options (`sunoapi`: see its
    `replace_section`; `lyrics` and `full_lyrics` are required).
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](arioso.base.html.md#arioso.base.Song)]
* **Returns:**
  A list of [`Song`](arioso.base.html.md#arioso.base.Song), one per take.

### arioso.inpainting.inpainting_platforms()

The platforms [`inpaint()`](#arioso.inpainting.inpaint) accepts. Reads configs only.

```pycon
>>> "sunoapi" in inpainting_platforms()
True
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]
