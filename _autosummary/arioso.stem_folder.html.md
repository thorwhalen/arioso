# arioso.stem_folder

Split every song of a folder into stem folders: one song at a time, resumable.

[`separate_folder()`](#arioso.stem_folder.separate_folder) is the loop around [`separate()`](arioso.separation.html.md#arioso.separation.separate) that a folder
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

| [`DFLT_MANIFEST`](#arioso.stem_folder.DFLT_MANIFEST)   | The manifest's file name, inside the target folder.                                   |
|------------------------------------------------------------------|---------------------------------------------------------------------------------------|
| [`DFLT_LAYOUT`](#arioso.stem_folder.DFLT_LAYOUT)     | The subfolder of `dst` each stem goes to; a stem not named here goes to its own name. |

### Functions

| [`separate_folder`](#arioso.stem_folder.separate_folder)(src, dst, \*[, platform, ...])   | Separate every audio file of `src` into stem folders under `dst`.   |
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
  * **stems** – As [`separate()`](arioso.separation.html.md#arioso.separation.separate): `'vocals'`, `'all'` or names.
  * **layout** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]) – Stem name to subfolder of `dst` (default [`DFLT_LAYOUT`](#arioso.stem_folder.DFLT_LAYOUT)).
  * **subtype** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The WAV subtype (`'PCM_24'`, `'PCM_16'`, `'FLOAT'`).
  * **keep_rate** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Resample the stems back to the source file’s sample rate.
  * **only** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]) – Source file stems to separate (default every file).
  * **separate** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)]) – `(path, *, stems, **kwargs) -> Stems` (default `arioso.separate`).
  * **manifest** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The manifest’s name in `dst`.
  * **\*\*separate_kwargs** – Passed to every separation (`backend`, …).
* **Raises:**
  * [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – A hosted platform, or two songs sharing a file stem.
  * [**ResourcesBusyError**](arioso.base.html.md#arioso.base.ResourcesBusyError) – The machine cannot take the model now; run again later.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)
