"""List and download the songs of your own Suno generations.

The provider has no "list my history" endpoint: every query takes a task id. The ids
arioso asked for are in the local task store (:class:`~.task_store.SunoTasks`), so the
list is built from those: each task is queried again (a read, which uses no credits)
and each song's audio is tried at every address the provider has given for it. They
expire, so download soon after generating.

    >>> from arioso.platforms.sunoapi.library import list_songs  # doctest: +SKIP
    >>> for song in list_songs():  # doctest: +SKIP
    ...     print(song["id"], song["title"])

The audio and its description are private data: they are written under the app data
folder (``arioso/suno_songs``) unless another folder is given.
"""

import json
import time
from collections.abc import Callable, Iterable, Iterator, Mapping
from pathlib import Path

from arioso.platforms.sunoapi.adapter import STATUS_READ_TIMEOUT_S

#: Song fields holding an audio address, best first: the file, then the stream.
_URL_FIELDS = (
    "audioUrl",
    "audio_url",
    "sourceAudioUrl",
    "source_audio_url",
    "streamAudioUrl",
    "stream_audio_url",
    "sourceStreamAudioUrl",
    "source_stream_audio_url",
)
#: Where Suno itself serves a clip, tried after the provider's own addresses.
_SUNO_CDN = "https://cdn1.suno.ai/{id}.mp3"
#: The provider's "you are calling too often" code, and how it is waited out.
_TOO_FREQUENT = 430
DFLT_PAUSE_S = 0.8
DFLT_RETRIES = 3
#: A smaller body is an error page, not a song.
DFLT_MIN_BYTES = 20_000


def default_songs_dir() -> Path:
    """The private folder songs are downloaded to (``<app data>/arioso/suno_songs``)."""
    from config2py import get_app_data_folder

    return Path(get_app_data_folder("arioso", ensure_exists=True)) / "suno_songs"


def _default_adapter():
    from arioso.registry import get_platform

    return get_platform("sunoapi")["adapter"]


def _songs_of(record: Mapping) -> list:
    response = (record or {}).get("response")
    return (response.get("sunoData") if isinstance(response, dict) else None) or []


def _record_info(adapter, task_id: str, *, pause: float, retries: int) -> dict:
    for attempt in range(retries + 1):
        time.sleep(pause * (attempt + 1))
        response = adapter.session.get(
            f"{adapter.base_url}/api/v1/generate/record-info",
            params={"taskId": task_id},
            timeout=STATUS_READ_TIMEOUT_S,
        )
        response.raise_for_status()
        body = response.json()
        if body.get("code") != _TOO_FREQUENT:
            break
    if body.get("code") != 200:
        raise ValueError(f"sunoapi {body.get('code')}: {body.get('msg')}")
    return body.get("data") or {}


def _urls(song_id: str, versions: Iterable[Mapping]) -> list[str]:
    versions = list(versions)
    found = [v.get(field) for field in _URL_FIELDS for v in versions]
    found.insert(
        next(
            (i for i, u in enumerate(found) if u and "stream" in u.lower()), len(found)
        ),
        _SUNO_CDN.format(id=song_id),
    )
    return list(dict.fromkeys(u for u in found if u and u.startswith("http")))


#: Recorded task operations that make no songs (their status lives at another endpoint).
NOT_SONG_OPERATIONS = (
    "cover_art",
    "music_video",
    "recovery",
    "persona",
    "midi",
    "voice_phrase",
    "voice",
    "separate",
    "wav",
    "lyrics",
)


def list_songs(
    tasks: Mapping | None = None,
    *,
    adapter=None,
    refresh: bool = True,
    pause: float = DFLT_PAUSE_S,
    retries: int = DFLT_RETRIES,
    on_error: Callable[[str, Exception], None] | None = None,
) -> Iterator[dict]:
    """Yield every song of the recorded generation tasks.

    Args:
        tasks: Task records by task id (default: the local ``SunoTasks``). Any
            mapping will do, for instance the records of several machines merged.
        adapter: The sunoapi adapter to query with (default: the registered one).
        refresh: Query each task again, for songs finished or addresses renewed
            since it was recorded. False reads the records only (no network).
        pause: Seconds between queries.
        retries: Extra tries when the provider says the calls are too frequent.
        on_error: Called with ``(task_id, error)`` when a query fails; the record's
            own songs are still yielded. Default: the error is raised.

    Yields:
        ``{"id", "task_id", "title", "tags", "prompt", "duration", "created_at",
        "operation", "urls"}``, with ``urls`` in the order worth trying.
    """
    if tasks is None:
        from arioso.platforms.sunoapi.task_store import SunoTasks

        tasks = SunoTasks()
    if refresh and adapter is None:
        adapter = _default_adapter()
    for task_id in list(tasks):
        task = tasks[task_id]
        if task.get("operation") in NOT_SONG_OPERATIONS:
            continue
        fresh = {}
        if refresh:
            try:
                fresh = _record_info(adapter, task_id, pause=pause, retries=retries)
            except Exception as error:
                if on_error is None:
                    raise
                on_error(task_id, error)
        versions = {}
        for song in [*_songs_of(fresh), *_songs_of(task.get("response"))]:
            if song.get("id"):
                versions.setdefault(song["id"], []).append(song)
        for song_id, seen in versions.items():

            def first(field, seen=seen):
                return next((v[field] for v in seen if v.get(field)), "")

            yield {
                "id": song_id,
                "task_id": task_id,
                "title": first("title")
                or (task.get("request_params") or {}).get("title", ""),
                "tags": first("tags"),
                "prompt": first("prompt"),
                "duration": float(first("duration") or 0),
                "created_at": task.get("created_at", ""),
                "operation": task.get("operation", ""),
                "urls": _urls(song_id, seen),
            }


def _fetch_audio(url: str, *, min_bytes: int = DFLT_MIN_BYTES) -> bytes | None:
    """The audio at *url*, or None when it no longer serves any."""
    import requests

    try:
        response = requests.get(url, timeout=120)
    except requests.RequestException:
        return None
    kind = response.headers.get("content-type", "")
    ok = response.status_code == 200 and ("audio" in kind or "octet" in kind)
    return response.content if ok and len(response.content) >= min_bytes else None


def download_songs(
    dest: str | Path | None = None,
    songs: Iterable[Mapping] | None = None,
    *,
    fetch: Callable[[str], bytes | None] = _fetch_audio,
    **list_kwargs,
) -> dict:
    """Download the audio of each song, as ``<id>.mp3`` beside ``<id>.json``.

    A song already in *dest* is left alone, so a run can be repeated.

    Args:
        dest: The folder (default: :func:`default_songs_dir`).
        songs: What :func:`list_songs` yields (default: ``list_songs(**list_kwargs)``).
        fetch: ``url -> bytes or None``.

    Returns:
        ``{"downloaded": [ids], "present": [ids], "lost": [ids], "dir": str}``,
        ``lost`` being the songs no address serves any more.
    """
    dest = Path(dest) if dest is not None else default_songs_dir()
    dest.mkdir(parents=True, exist_ok=True)
    report = {"downloaded": [], "present": [], "lost": [], "dir": str(dest)}
    for song in list_songs(**list_kwargs) if songs is None else songs:
        song_id = song["id"]
        audio_path = dest / f"{Path(song_id).name}.mp3"
        if audio_path.is_file():
            report["present"].append(song_id)
            continue
        for url in song["urls"]:
            audio = fetch(url)
            if audio:
                partial = audio_path.with_suffix(".part")
                partial.write_bytes(audio)
                audio_path.with_suffix(".json").write_text(
                    json.dumps({**song, "downloaded_from": url}, indent=2)
                )
                partial.replace(audio_path)
                report["downloaded"].append(song_id)
                break
        else:
            report["lost"].append(song_id)
    return report
