# arioso.separation

Stem separation: split a mix into its parts (vocals, instrumental, drums, bass, …).

One verb, [`separate()`](#arioso.separation.separate), over every platform that can do it:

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
[`separation_platforms()`](#arioso.separation.separation_platforms) lists them.

What to ask for is `stems`:

- `"vocals"` (default): two stems, `vocals` and `instrumental`. The commonest ask
  (karaoke, a vocal to re-use, an accompaniment) and the cheapest on paid platforms.
- `"all"`: every stem the platform’s model produces (4 or 6 on demucs, up to 12 on Suno).
- a list of stem names from [`STEM_NAMES`](#arioso.separation.STEM_NAMES): only those, in that order. A name the
  platform cannot produce raises; it is never dropped in silence.

The result is a [`Stems`](#arioso.separation.Stems), a read-only mapping of stem name to
[`AudioResult`](arioso.base.html.md#arioso.base.AudioResult), which also carries what happened on the way
(`notes`) and the provider’s own answer (`raw`).

### Module Attributes

| [`STEM_NAMES`](#arioso.separation.STEM_NAMES)     | The canonical stem names, with what each holds.    |
|-----------------------------------------------------------------|----------------------------------------------------|
| [`VOCALS_SPLIT`](#arioso.separation.VOCALS_SPLIT)   | The two-stem split that `stems="vocals"` asks for. |
| [`LOCAL_PLATFORM`](#arioso.separation.LOCAL_PLATFORM) | separation by the fleet's `denote` package.        |

### Functions

| [`check_separation`](#arioso.separation.check_separation)(stems)                      | The current state of a hosted separation job that was not waited for.                                                                                                               |
|-----------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`pick_stems`](#arioso.separation.pick_stems)(available, names, \*, platform)   | `available` restricted to `names`, in that order; raises naming what is missing.                                                                                                    |
| [`separate`](#arioso.separation.separate)(audio, \*[, platform, stems])       | Split a mix into stems (vocals, instrumental, drums, bass, ...).                                                                                                                    |
| [`separation_platforms`](#arioso.separation.separation_platforms)()                       | The platforms [`separate()`](#arioso.separation.separate) accepts: `denote` (local, free) first, then every platform whose config declares a `separate` block.      |
| [`stem_request`](#arioso.separation.stem_request)(stems)                          | Read a `stems` argument as `(kind, names)`: `kind` is `vocals`, `all` or `pick`.                                                                                                    |
| [`stems_from_arrays`](#arioso.separation.stems_from_arrays)(arrays, sr, \*, kind, ...) | A [`Stems`](#arioso.separation.Stems) from `{name: (channels, frames) array}`, adding `instrumental` (the sum of the non-vocal stems) when the request needs it. |

### Classes

| [`HostedSeparator`](#arioso.separation.HostedSeparator)(\*args, \*\*kwargs)              | What a platform's adapter provides to separate (its config also declares a `separate` block): [`separate()`](#arioso.separation.separate) calls `separate`, [`check_separation()`](#arioso.separation.check_separation) calls `get_separation`.   |
|---------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`Stems`](#arioso.separation.Stems)([stems, platform, id, status, notes, ...]) | The stems of one mix: a read-only mapping of stem name to `AudioResult`.                                                                                                                                                                                                  |

### *class* arioso.separation.HostedSeparator(\*args, \*\*kwargs)

Bases: [`Protocol`](https://docs.python.org/3/library/typing.html#typing.Protocol)

What a platform’s adapter provides to separate (its config also declares a
`separate` block): [`separate()`](#arioso.separation.separate) calls `separate`, [`check_separation()`](#arioso.separation.check_separation)
calls `get_separation`. Both raise on what the platform cannot do, before billing
where they can.

#### get_separation(task_id, `*`, keep=None, notes=())

The state of task `task_id`: pending, or its stems (`keep` only).

* **Return type:**
  [`Stems`](#arioso.separation.Stems)

#### separate(audio, `*`, stems=None, \*\*options)

Separate `audio`; poll until done unless told not to wait.

* **Return type:**
  [`Stems`](#arioso.separation.Stems)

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

`{name: AudioResult}`, names from [`STEM_NAMES`](#arioso.separation.STEM_NAMES). A hosted platform
fills `audio_url` (download with [`save()`](#arioso.separation.Stems.save) or [`to_songs()`](#arioso.separation.Stems.to_songs) and
[`arioso.fetch_audio()`](arioso.html.md#arioso.fetch_audio)); a local one fills `audio_array` as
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
([`check_separation()`](#arioso.separation.check_separation) refreshes it).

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
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Song`](arioso.base.html.md#arioso.base.Song)]

### arioso.separation.VOCALS_SPLIT *= ('vocals', 'instrumental')*

The two-stem split that `stems="vocals"` asks for.

### arioso.separation.check_separation(stems)

The current state of a hosted separation job that was not waited for.

* **Return type:**
  [`Stems`](#arioso.separation.Stems)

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
    [`separation_platforms()`](#arioso.separation.separation_platforms). A hosted platform bills every call, and
    re-separating the same mix bills again.
  * **stems** – `'vocals'` (vocals + instrumental; what `None`, the default, means),
    `'all'`, or a list of names from [`STEM_NAMES`](#arioso.separation.STEM_NAMES).
  * **\*\*kwargs** – The platform’s own options; an option it does not know raises.
    `denote`: `backend` (`'roformer'`, `'demucs_mlx'`, …) and that
    backend’s options. `sunoapi`: `stem_name` (one named instrument,
    Suno’s `split_stem_advanced`; the stem is keyed by Suno’s own label,
    snake-cased), `wait_for_completion` (default True), `poll_interval`,
    `timeout`.
* **Return type:**
  [`Stems`](#arioso.separation.Stems)
* **Returns:**
  A [`Stems`](#arioso.separation.Stems) mapping of stem name to `AudioResult`.
* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – An unknown platform, a platform that cannot separate, or a stem
      name the platform cannot produce.

### arioso.separation.separation_platforms()

The platforms [`separate()`](#arioso.separation.separate) accepts: `denote` (local, free) first, then every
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

A [`Stems`](#arioso.separation.Stems) from `{name: (channels, frames) array}`, adding `instrumental`
(the sum of the non-vocal stems) when the request needs it.

```pycon
>>> import numpy as np
>>> arrays = {"vocals": np.ones((1, 4)), "drums": np.ones((1, 4)), "bass": np.ones((1, 4))}
>>> s = stems_from_arrays(arrays, 10, kind="vocals", names=VOCALS_SPLIT, platform="p")
>>> list(s), s["instrumental"].audio_array.tolist(), s.notes
(['vocals', 'instrumental'], [[2.0, 2.0, 2.0, 2.0]], ['instrumental = drums + bass'])
```

* **Return type:**
  [`Stems`](#arioso.separation.Stems)
