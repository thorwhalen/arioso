"""Stem separation: split a mix into its parts (vocals, instrumental, drums, bass, ...).

One verb, :func:`separate`, over every platform that can do it::

    import arioso

    stems = arioso.separate("song.mp3")                 # free, local (denote)
    stems["vocals"], stems["instrumental"]              # an AudioResult each
    stems.save("out/")                                   # {name: path}

    stems = arioso.separate(song, platform="sunoapi")   # paid: Suno's own stem endpoint
    stems = arioso.separate(song, platform="sunoapi", stems="all")  # up to 12 stems

``platform="denote"`` (the default) runs the fleet's local separators through
``denote.separate`` (``pip install 'arioso[stems]'``, plus torch and torchaudio for its
default backend); denote's own backend is chosen with ``backend=`` (``'roformer'``,
``'demucs_mlx'``, ...). Any other platform separates only if its config declares a
``separate`` block and its adapter has a ``separate`` method:
:func:`separation_platforms` lists them.

What to ask for is ``stems``:

- ``"vocals"`` (default): two stems, ``vocals`` and ``instrumental``. The commonest ask
  (karaoke, a vocal to re-use, an accompaniment) and the cheapest on paid platforms.
- ``"all"``: every stem the platform's model produces (4 or 6 on demucs, up to 12 on Suno).
- a list of stem names from :data:`STEM_NAMES`: only those, in that order. A name the
  platform cannot produce raises; it is never dropped in silence.

The result is a :class:`Stems`, a read-only mapping of stem name to
:class:`~arioso.base.AudioResult`, which also carries what happened on the way
(``notes``) and the provider's own answer (``raw``).
"""

from __future__ import annotations

from contextlib import contextmanager
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator, Protocol

from arioso.base import AudioResult, Song

#: The canonical stem names, with what each holds. Providers' own labels are mapped onto
#: these (Suno's ``vocalUrl`` -> ``vocals``, ``backingVocalsUrl`` -> ``backing_vocals``;
#: demucs' ``vocals``, ``drums``, ``bass``, ``other``, ``guitar``, ``piano`` as they are).
STEM_NAMES: dict[str, str] = {
    "vocals": "the lead (or all) singing voice",
    "instrumental": "everything but the vocals (the accompaniment)",
    "backing_vocals": "backing vocals",
    "drums": "drum kit",
    "bass": "bass",
    "guitar": "guitars",
    "piano": "piano",
    "keyboard": "keyboards",
    "percussion": "percussion other than the kit",
    "strings": "strings",
    "brass": "brass",
    "woodwinds": "woodwinds",
    "synth": "synthesizers",
    "fx": "effects",
    "other": "what the model puts in no other stem",
}

#: The two-stem split that ``stems="vocals"`` asks for.
VOCALS_SPLIT = ("vocals", "instrumental")

#: The local platform name: separation by the fleet's ``denote`` package.
LOCAL_PLATFORM = "denote"


@dataclass(eq=False)  # equality is Mapping's: same names, equal audio
class Stems(Mapping):
    """The stems of one mix: a read-only mapping of stem name to :class:`AudioResult`.

    Attributes:
        stems: ``{name: AudioResult}``, names from :data:`STEM_NAMES`. A hosted platform
            fills ``audio_url`` (download with :meth:`save` or :meth:`to_songs` and
            :func:`arioso.fetch_audio`); a local one fills ``audio_array`` as
            ``(channels, frames)`` with ``sample_rate``.
        platform: The platform that separated.
        id: The provider's task id (hosted platforms), else ``""``.
        status: ``complete``, or ``pending`` when a hosted job was not waited for
            (:func:`check_separation` refreshes it).
        notes: What the facade did on the way (a stem computed, stems dropped, the
            model's licence), so nothing changes in silence.
        metadata: Platform particulars (Suno's per-stem audio ids, for WAV or MIDI).
        raw: The provider's own answer, untouched.

    >>> s = Stems({"vocals": AudioResult(audio_url="https://x/v.mp3")}, platform="p")
    >>> list(s), s["vocals"].audio_url
    (['vocals'], 'https://x/v.mp3')
    """

    stems: dict = field(default_factory=dict)
    platform: str = ""
    id: str = ""
    status: str = "complete"
    notes: list = field(default_factory=list)
    metadata: dict = field(default_factory=dict)
    raw: Any = field(default=None, repr=False)

    def __getitem__(self, name: str) -> AudioResult:
        try:
            return self.stems[name]
        except KeyError:
            raise KeyError(
                f"No stem {name!r} (status {self.status!r}); stems: {list(self.stems)}"
            ) from None

    def __iter__(self) -> Iterator[str]:
        return iter(self.stems)

    def __len__(self) -> int:
        return len(self.stems)

    def to_songs(self) -> list[Song]:
        """One :class:`Song` per stem (title = stem name), for the song tools.

        ``arioso.fetch_audio``, ``arioso.tools.download_songs`` and
        ``arioso._audio.save_song`` then work on stems as on any song.
        """
        stem_ids = self.metadata.get("stem_ids", {})
        return [
            Song(
                id=stem_ids.get(name, f"{self.id}:{name}" if self.id else name),
                title=name,
                status=self.status,
                audio=audio,
                platform=self.platform,
                metadata={"stem": name, "task_id": self.id},
            )
            for name, audio in self.stems.items()
        ]

    def save(self, folder, *, prefix: str = "") -> dict[str, Path]:
        """Write every stem into ``folder`` (created if missing) as ``<prefix><name>.<ext>``.

        A waveform is written as WAV, downloaded bytes in their own format (mp3 on
        Suno). Returns ``{name: path}``.

        One stem failing does not lose the others: they are all written first, then
        the error lists what was written, the URL of each stem that was not, and the
        notes. A stem held only in memory is then written to a temporary folder, which
        the error names.
        """
        from arioso._audio import save_song

        if self.status != "complete":
            raise ValueError(
                f"These stems are {self.status!r}; wait for them first "
                "(arioso.check_separation(stems))."
            )
        folder = Path(folder).expanduser()
        folder.mkdir(parents=True, exist_ok=True)
        written, failed, rescue = {}, [], None
        for song in self.to_songs():
            try:
                written[song.title] = save_song(song, folder / f"{prefix}{song.title}")
            except Exception as error:  # noqa: BLE001 - reported below, with its URL
                where = self.stems[song.title].audio_url or ""
                if not where:  # nowhere else to get it from: keep it
                    try:
                        import tempfile

                        rescue = rescue or Path(tempfile.mkdtemp(prefix="stems-"))
                        where = f"kept at {save_song(song, rescue / song.title)}"
                    except Exception as again:  # noqa: BLE001
                        where = f"and not kept elsewhere ({again})"
                failed.append(f"{song.title} {where}: {error}")
        if failed:
            raise RuntimeError(
                f"Could not save {len(failed)} stem(s) (written: {list(written)}). "
                f"Not saved: {'; '.join(failed)}. Notes: {'; '.join(self.notes)}"
            )
        return written


def stem_request(stems) -> tuple[str, tuple[str, ...] | None]:
    """Read a ``stems`` argument as ``(kind, names)``: ``kind`` is ``vocals``, ``all`` or ``pick``.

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
    """
    if stems is None or stems == "vocals":
        return "vocals", VOCALS_SPLIT
    if stems == "all":
        return "all", None
    if isinstance(stems, str) or not isinstance(stems, Sequence):
        raise ValueError(
            f"stems={stems!r}: pass 'vocals', 'all', or a list of stem names "
            f"({', '.join(STEM_NAMES)})"
        )
    names = tuple(stems)
    unknown = [n for n in names if n not in STEM_NAMES]
    if unknown:
        raise ValueError(
            f"Unknown stem name(s) {unknown}; the names are: {', '.join(STEM_NAMES)}"
        )
    if not names:
        raise ValueError("stems=[] asks for nothing; pass 'vocals', 'all' or names")
    return "pick", names


def pick_stems(available: dict, names, *, platform: str) -> dict:
    """``available`` restricted to ``names``, in that order; raises naming what is missing."""
    missing = [n for n in names if n not in available]
    if missing:
        raise ValueError(
            f"{platform} produced no {missing} stem(s) here; it produced: {list(available)}"
        )
    return {n: available[n] for n in names}


class HostedSeparator(Protocol):
    """What a platform's adapter provides to separate (its config also declares a
    ``separate`` block): :func:`separate` calls ``separate``, :func:`check_separation`
    calls ``get_separation``. Both raise on what the platform cannot do, before billing
    where they can."""

    def separate(self, audio, *, stems=None, **options) -> "Stems":
        """Separate ``audio``; poll until done unless told not to wait."""

    def get_separation(self, task_id: str, *, keep=None, notes=()) -> "Stems":
        """The state of task ``task_id``: pending, or its stems (``keep`` only)."""


def separation_platforms() -> list[str]:
    """The platforms :func:`separate` accepts: ``denote`` (local, free) first, then every
    platform whose config declares a ``separate`` block. Reads configs only.

    >>> separation_platforms()[0]
    'denote'
    """
    from arioso.registry import get_config, list_platforms

    return [LOCAL_PLATFORM] + [
        p for p in list_platforms() if get_config(p).get("separate")
    ]


def separate(
    audio,
    *,
    platform: str = LOCAL_PLATFORM,
    stems=None,
    **kwargs,
) -> Stems:
    """Split a mix into stems (vocals, instrumental, drums, bass, ...).

    Args:
        audio: The mix: a file path, bytes, an ``(array, sample_rate)`` pair, a
            :class:`Song` (a Suno song is separated by its ids on ``sunoapi``, with no
            upload) or an :class:`AudioResult`; a URL string on hosted platforms.
        platform: ``'denote'`` (default; local and free) or a platform from
            :func:`separation_platforms`. A hosted platform bills every call, and
            re-separating the same mix bills again.
        stems: ``'vocals'`` (vocals + instrumental; what ``None``, the default, means),
            ``'all'``, or a list of names from :data:`STEM_NAMES`.
        **kwargs: The platform's own options; an option it does not know raises.
            ``denote``: ``backend`` (``'roformer'``, ``'demucs_mlx'``, ...) and that
            backend's options. ``sunoapi``: ``stem_name`` (one named instrument,
            Suno's ``split_stem_advanced``; the stem is keyed by Suno's own label,
            snake-cased), ``wait_for_completion`` (default True), ``poll_interval``,
            ``timeout``.

    Returns:
        A :class:`Stems` mapping of stem name to :class:`AudioResult`.

    Raises:
        ValueError: An unknown platform, a platform that cannot separate, or a stem
            name the platform cannot produce.
    """
    stem_request(stems)  # fail on a bad request before any work or spending
    if platform == LOCAL_PLATFORM:
        return _separate_with_denote(audio, stems=stems, **kwargs)
    from arioso.registry import get_config, get_platform

    if not get_config(platform).get("separate"):
        raise ValueError(
            f"Platform {platform!r} cannot separate stems; these can: "
            f"{separation_platforms()}"
        )
    adapter = get_platform(platform)["adapter"]
    return adapter.separate(audio, stems=stems, **kwargs)


def check_separation(stems: Stems) -> Stems:
    """The current state of a hosted separation job that was not waited for."""
    if stems.status == "complete":
        return stems
    from arioso.registry import get_platform

    adapter = get_platform(stems.platform)["adapter"]
    return adapter.get_separation(
        stems.id, keep=stems.metadata.get("keep"), notes=stems.notes
    )


# --------------------------------------------------------------------------------------------
# The local platform: denote


def _mix_file(audio, folder: Path) -> str:
    """A file path holding the mix, for ``denote.separate``; written into ``folder`` if needed.

    A song that is only a URL is downloaded; a waveform is written as a float WAV (so
    nothing is clipped or quantized on the way); encoded bytes keep their format's suffix.
    """
    from urllib.parse import urlparse

    from arioso._audio import _channels_first, to_audio_ref

    if isinstance(audio, (str, Path)) and not str(audio).startswith(
        ("http://", "https://")
    ):
        return str(Path(audio).expanduser())
    if isinstance(audio, str):  # a URL
        suffix = Path(urlparse(audio).path).suffix.lstrip(".")
        audio = AudioResult(audio_url=audio, format=suffix)
    if isinstance(audio, AudioResult):
        audio = Song(audio=audio)
    if (
        isinstance(audio, Song)
        and audio.audio_url
        and (audio.audio_bytes is None and audio.audio_array is None)
    ):
        from arioso import fetch_audio

        audio = fetch_audio(audio)
    if isinstance(audio, Song) and audio.audio_bytes is not None:
        # an unknown format: a suffix-less name, which decoders sniff
        name = f"mix.{audio.audio.format}" if audio.audio.format else "mix"
        path = folder / name
        path.write_bytes(audio.audio_bytes)
        return str(path)
    import soundfile

    ref = to_audio_ref(audio)
    path = folder / "mix.wav"
    soundfile.write(
        path, _channels_first(ref.as_array()).T, ref.sample_rate, subtype="FLOAT"
    )
    return str(path)


def _check_denote_options(denote, backend, options: dict, *, task: str = "separate"):
    """The backend that will run; raises on an option it does not take.

    Checked here, before the mix is written and the machine is checked, and with one error
    for every case. denote itself raises on an unknown option (a typo such as
    ``segmnet_s``, a hosted platform's ``stem_name``) only from 0.0.18 on, and still warns
    about and drops an option it lists as one the backend does not support.
    """
    get_default, get_config = (
        getattr(denote, "get_default_backend", None),
        getattr(denote, "get_config", None),
    )
    if get_default is None or get_config is None:  # a denote without a registry
        return backend
    backend = backend or get_default(task)
    # an entry mapped to None is one the backend does not support
    param_map = get_config(backend).get("param_map", {})
    accepted = {k for k, v in param_map.items() if v is not None} - {"audio", "sr"}
    unknown = sorted(set(options) - accepted)
    if unknown:
        raise TypeError(
            f"denote backend {backend!r} takes no option(s) {unknown}; it takes: "
            f"{sorted(accepted)}"
        )
    return backend


#: The (backend, options) denote has been asked to load in this process.
_loaded_models: set = set()


@contextmanager
def _checked_until_loaded(model):
    """Check the machine before a denote call, until one with this ``model`` has succeeded
    in this process: denote keeps it loaded, and a batch must not be refused for its own
    load and memory. A call that fails leaves the next one checked."""
    from arioso._preflight import check_local_resources

    if model not in _loaded_models:
        check_local_resources("denote")
    yield
    _loaded_models.add(model)


def _separate_with_denote(audio, *, stems=None, backend=None, **kwargs) -> Stems:
    """Separate locally with ``denote.separate``; ``instrumental`` is the sum of the
    non-vocal stems when asked for."""
    import tempfile

    try:
        import denote
    except ImportError as error:  # pragma: no cover - depends on the environment
        raise ImportError(
            "Local stem separation needs denote: pip install 'arioso[stems]' "
            "(its default backend also needs torch and torchaudio)."
        ) from error
    kind, names = stem_request(stems)
    backend = _check_denote_options(denote, backend, kwargs)
    from arioso._preflight import check_local_resources

    # denote keeps its model loaded, so only the first load of a model in this process is
    # checked: a batch must not be refused for the load and memory of its own model
    model = (backend, repr(sorted(kwargs.items())))
    if model not in _loaded_models:
        check_local_resources("denote")
        _loaded_models.add(model)  # loaded from here on, even if this mix fails
    with tempfile.TemporaryDirectory() as tmp:
        result = denote.separate(_mix_file(audio, Path(tmp)), backend=backend, **kwargs)
    used = getattr(result, "backend", "") or backend or "default"
    return stems_from_arrays(
        result.stems,
        result.sr,
        kind=kind,
        names=names,
        platform=LOCAL_PLATFORM,
        notes=[
            f"separated by denote backend {used!r}",
            *_licence_notes(denote, used, result),
        ],
        raw=result,
    )


def _licence_notes(denote, backend: str, result=None) -> list[str]:
    """The weights licence and commercial use of what ran, as one note: the
    checkpoint's own (``result.raw``) when denote reports it, else the backend's row."""
    raw = getattr(result, "raw", None)
    if isinstance(raw, dict) and raw.get("weights_license"):
        row = raw
    else:
        table = getattr(denote, "backend_table", None)
        rows = [
            r for r in (table("separate") if table else ()) if r.get("name") == backend
        ]
        if not rows:
            return []
        row = rows[0]
    return [
        f"weights licence: {row.get('weights_license')}, "
        f"commercial use: {row.get('commercial_use')}"
    ]


def stems_from_arrays(
    arrays: dict,
    sr: int,
    *,
    kind: str,
    names,
    platform: str,
    notes=(),
    raw=None,
) -> Stems:
    """A :class:`Stems` from ``{name: (channels, frames) array}``, adding ``instrumental``
    (the sum of the non-vocal stems) when the request needs it.

    >>> import numpy as np
    >>> arrays = {"vocals": np.ones((1, 4)), "drums": np.ones((1, 4)), "bass": np.ones((1, 4))}
    >>> s = stems_from_arrays(arrays, 10, kind="vocals", names=VOCALS_SPLIT, platform="p")
    >>> list(s), s["instrumental"].audio_array.tolist(), s.notes
    (['vocals', 'instrumental'], [[2.0, 2.0, 2.0, 2.0]], ['instrumental = drums + bass'])
    """
    from arioso._audio import _channels_first

    available = {name: _channels_first(arr) for name, arr in arrays.items()}
    notes = list(notes)
    wanted = names or ()
    if "instrumental" in wanted and "instrumental" not in available:
        others = [n for n in available if n != "vocals"]
        if "vocals" not in available or not others:
            raise ValueError(
                f"{platform} gave {list(available)}: no vocals/rest split to make "
                "an instrumental from"
            )
        available["instrumental"] = sum(available[n] for n in others)
        notes.append(f"instrumental = {' + '.join(others)}")
    if kind != "all":
        available = pick_stems(available, wanted, platform=platform)
    return Stems(
        stems={
            name: AudioResult(
                audio_array=arr,
                sample_rate=int(sr),
                format="wav",
                duration_seconds=arr.shape[-1] / sr if sr else 0.0,
            )
            for name, arr in available.items()
        },
        platform=platform,
        status="complete",
        notes=notes,
        raw=raw,
    )
