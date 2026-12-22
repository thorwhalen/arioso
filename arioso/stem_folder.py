"""Split every song of a folder into stem folders: one song at a time, resumable.

:func:`separate_folder` is the loop around :func:`~arioso.separation.separate` that a folder
job needs. For each audio file of ``src`` it writes one WAV per stem to
``dst/<subfolder>/<song>.wav`` (by default ``voice/`` and ``accompaniment/``), at the source's
own sample rate so the stems line up with it, and records the outcome in
``dst/separations.jsonl`` (JSON lines, the last line of a song wins). A song already done
with the same settings, with all its files present, is skipped. A stem is written to a
temporary file first and renamed, so a stopped run never leaves half a stem.

A stem whose peak is over full scale is reported in the record's ``clipped`` (the PCM
subtypes clip it; ``subtype="FLOAT"`` keeps it). Only the local platform is supported:
a hosted one bills each call, and an interrupted run would pay twice.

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
"""

from __future__ import annotations

import json
import os
from collections import Counter
from pathlib import Path
from typing import Callable, Iterable, Mapping, Optional

from arioso.base import ResourcesBusyError
from arioso.cover import AUDIO_EXTENSIONS, read_manifest
from arioso.separation import LOCAL_PLATFORM, stem_request

#: The manifest's file name, inside the target folder.
DFLT_MANIFEST = "separations.jsonl"
#: The subfolder of ``dst`` each stem goes to; a stem not named here goes to its own name.
DFLT_LAYOUT = {"vocals": "voice", "instrumental": "accompaniment"}


def separate_folder(
    src,
    dst,
    *,
    platform: str = LOCAL_PLATFORM,
    stems="vocals",
    layout: Optional[Mapping[str, str]] = None,
    subtype: str = "PCM_24",
    keep_rate: bool = True,
    only: Optional[Iterable[str]] = None,
    separate: Optional[Callable] = None,
    manifest: str = DFLT_MANIFEST,
    extensions: Iterable[str] = AUDIO_EXTENSIONS,
    **separate_kwargs,
) -> list:
    """Separate every audio file of ``src`` into stem folders under ``dst``.

    Returns the records written this run (songs already done are not repeated). Needs
    ``soundfile``, and ``soxr`` or ``librosa`` when a model's rate differs from the source's.

    Args:
        src: The folder of songs (files with one of ``extensions``).
        dst: The folder for the stem folders and the manifest (created if missing).
        platform: ``'denote'``, the local separator.
        stems: As :func:`~arioso.separation.separate`: ``'vocals'``, ``'all'`` or names.
        layout: Stem name to subfolder of ``dst`` (default :data:`DFLT_LAYOUT`).
        subtype: The WAV subtype (``'PCM_24'``, ``'PCM_16'``, ``'FLOAT'``).
        keep_rate: Resample the stems back to the source file's sample rate.
        only: Source file stems to separate (default every file).
        separate: ``(path, *, stems, **kwargs) -> Stems`` (default ``arioso.separate``).
        manifest: The manifest's name in ``dst``.
        **separate_kwargs: Passed to every separation (``backend``, ...).

    Raises:
        ValueError: A hosted platform, or two songs sharing a file stem.
        ResourcesBusyError: The machine cannot take the model now; run again later.
    """
    if platform != LOCAL_PLATFORM:
        raise ValueError(
            f"separate_folder separates locally ({LOCAL_PLATFORM!r}); for {platform!r} "
            "call arioso.separate per song, which bills each call"
        )
    stem_request(stems)  # fail on a bad request before any work
    if separate is None:
        from arioso.separation import separate
    src, dst = Path(src), Path(dst)
    layout = dict(DFLT_LAYOUT if layout is None else layout)
    if len(set(layout.values())) != len(layout):
        raise ValueError(f"layout sends two stems to one folder: {layout}")
    if any((dst / folder).resolve() == src.resolve() for folder in layout.values()):
        raise ValueError(f"layout {layout} would write stems over the songs in {src}")
    exts = {e.lower() for e in extensions}
    files = sorted(
        f
        for f in src.iterdir()
        if f.suffix.lower() in exts and not f.name.startswith(".")
    )
    twins = [s for s, n in Counter(f.stem for f in files).items() if n > 1]
    if twins:
        raise ValueError(f"separate_folder: several files share the stems {twins}")
    dst.mkdir(parents=True, exist_ok=True)
    ledger = dst / manifest
    last = read_manifest(ledger)
    only = set(only) if only is not None else None
    settings = json.loads(
        json.dumps(
            dict(
                stems=stems,
                layout=layout,
                subtype=subtype,
                keep_rate=keep_rate,
                options=separate_kwargs,
            ),
            default=str,
        )
    )
    records = []
    for f in files:
        prev = last.get(f.name)
        done = (
            prev
            and prev["outcome"] == "done"
            and prev.get("settings") == settings
            and all((dst / p).exists() for p in prev["files"])
        )
        if done or (only is not None and f.stem not in only):
            continue
        rec = {"source": f.name, "settings": settings}
        try:
            rate = _file_rate(f) if keep_rate else None  # before the slow part
            result = separate(f, stems=stems, **separate_kwargs)
            targets = {n: dst / layout.get(n, n) / f"{f.stem}.wav" for n in result}
            if len(set(targets.values())) != len(targets) or f in targets.values():
                raise ValueError(
                    f"stems would overwrite each other or the song: {targets}"
                )
            # a run stopped between two stems must not leave the last "done" standing
            _append(ledger, {**rec, "outcome": "started"})
            written, clipped = [], {}
            for name, audio in result.items():
                target = targets[name]
                peak = _write_stem(audio, target, rate=rate, subtype=subtype)
                written.append(target.relative_to(dst).as_posix())
                if peak > 1:
                    clipped[name] = round(peak, 3)
            rec.update(
                outcome="done", files=written, clipped=clipped, notes=result.notes
            )
        except ResourcesBusyError:
            raise  # the machine, not the song: stop the run
        except Exception as e:  # keep going; the next run tries again
            rec.update(outcome="error", error=f"{type(e).__name__}: {e}")
        _append(ledger, rec)
        records.append(rec)
    return records


def _append(ledger: Path, rec: dict) -> None:
    with ledger.open("a") as fp:
        fp.write(json.dumps(rec, ensure_ascii=False) + "\n")


def _file_rate(path: Path) -> int:
    import soundfile

    try:
        return int(soundfile.info(str(path)).samplerate)
    except soundfile.LibsndfileError:  # m4a, aac: librosa reads them through audioread
        import librosa

        return int(librosa.get_samplerate(str(path)))


def _resample(frames, rate_from: int, rate_to: int):
    try:
        import soxr
    except ImportError:
        import librosa

        return librosa.resample(frames.T, orig_sr=rate_from, target_sr=rate_to).T
    return soxr.resample(frames, rate_from, rate_to, quality="HQ")


def _write_stem(audio, target: Path, *, rate: Optional[int], subtype: str) -> float:
    """Write one stem atomically as WAV; return its peak (before the subtype clips it)."""
    import numpy as np
    import soundfile

    from arioso._audio import _channels_first

    frames = _channels_first(np.asarray(audio.audio_array, dtype=np.float32)).T
    sr = int(audio.sample_rate)
    if rate and rate != sr:
        frames, sr = _resample(frames, sr, rate), rate
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.stem + ".part.wav")
    soundfile.write(str(part), frames, sr, subtype=subtype)
    os.replace(part, target)
    return float(np.abs(frames).max(initial=0.0))
