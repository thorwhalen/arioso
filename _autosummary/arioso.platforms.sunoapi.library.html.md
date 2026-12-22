# arioso.platforms.sunoapi.library

List and download the songs of your own Suno generations.

The provider has no “list my history” endpoint: every query takes a task id. The ids
arioso asked for are in the local task store ([`SunoTasks`](arioso.platforms.sunoapi.task_store.html.md#arioso.platforms.sunoapi.task_store.SunoTasks)), so the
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

| [`DFLT_MIN_BYTES`](#arioso.platforms.sunoapi.library.DFLT_MIN_BYTES)      | A smaller body is an error page, not a song.                                          |
|----------------------------------------------------------------------|---------------------------------------------------------------------------------------|
| [`NOT_SONG_OPERATIONS`](#arioso.platforms.sunoapi.library.NOT_SONG_OPERATIONS) | Recorded task operations that make no songs (their status lives at another endpoint). |

### Functions

| [`default_songs_dir`](#arioso.platforms.sunoapi.library.default_songs_dir)()                               | The private folder songs are downloaded to (`<app data>/arioso/suno_songs`).   |
|----------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------|
| [`download_songs`](#arioso.platforms.sunoapi.library.download_songs)([dest, songs, fetch])              | Download the audio of each song, as `<id>.mp3` beside `<id>.json`.             |
| [`list_songs`](#arioso.platforms.sunoapi.library.list_songs)([tasks, adapter, refresh, pause, ...]) | Yield every song of the recorded generation tasks.                             |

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
  * **dest** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The folder (default: [`default_songs_dir()`](#arioso.platforms.sunoapi.library.default_songs_dir)).
  * **songs** ([`Iterable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterable)[[`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – What [`list_songs()`](#arioso.platforms.sunoapi.library.list_songs) yields (default: `list_songs(**list_kwargs)`).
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
