"""``arioso.transcribe``: audio to MIDI, locally through ``denote.transcribe``.

The default backend is denote's (basic-pitch, Apache-2.0). A hosted platform would
declare a ``transcribe`` block in its config and have ``transcribe(audio, **options)``
on its adapter, returning a :class:`Transcription`; none does yet.
"""

from __future__ import annotations

import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from arioso.separation import LOCAL_PLATFORM, _check_denote_options, _mix_file

#: basic-pitch's own shortest note, in seconds.
BASIC_PITCH_MIN_NOTE_SECONDS = 0.128

#: The (backend, options) denote has been asked to load in this process.
_loaded_models: set = set()


@dataclass
class Transcription:
    """The notes heard in one piece of audio.

    Attributes:
        midi: A ``pretty_midi.PrettyMIDI`` (:meth:`save` writes it).
        events: The note events, as the backend gives them.
        platform: The platform that transcribed.
        backend: The model or backend that ran.
        notes: What the facade did on the way, so nothing changes in silence.
        raw: The backend's own answer, untouched.

    >>> Transcription(midi=None, platform="p").events
    []
    """

    midi: Any
    events: list = field(default_factory=list)
    platform: str = ""
    backend: str = ""
    notes: list = field(default_factory=list)
    raw: Any = field(default=None, repr=False)

    def save(self, path) -> Path:
        """Write the MIDI file at ``path`` (folders made) and return its path."""
        if self.midi is None:
            raise ValueError("This transcription carries no MIDI to save")
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.midi.write(str(path))
        return path


def transcription_platforms() -> list[str]:
    """The platforms :func:`transcribe` accepts: ``denote`` (local, free) first.

    >>> transcription_platforms()[0]
    'denote'
    """
    from arioso.registry import get_config, list_platforms

    return [LOCAL_PLATFORM] + [
        p for p in list_platforms() if get_config(p).get("transcribe")
    ]


def transcribe(audio, *, platform: str = LOCAL_PLATFORM, **kwargs) -> Transcription:
    """Transcribe audio to MIDI.

    Args:
        audio: A file path, bytes, an ``(array, sample_rate)`` pair, a :class:`Song`
            or an :class:`AudioResult`.
        platform: ``'denote'`` (default; local and free) or a platform from
            :func:`transcription_platforms`.
        **kwargs: The platform's own options; one it does not know raises.
            ``denote``: ``backend`` and that backend's options (basic-pitch:
            ``onset_threshold``, ``frame_threshold``, ...).

    Returns:
        A :class:`Transcription`.
    """
    if platform == LOCAL_PLATFORM:
        return _transcribe_with_denote(audio, **kwargs)
    from arioso.registry import get_config, get_platform

    if not get_config(platform).get("transcribe"):
        raise ValueError(
            f"Platform {platform!r} cannot transcribe; these can: "
            f"{transcription_platforms()}"
        )
    return get_platform(platform)["adapter"].transcribe(audio, **kwargs)


def _transcribe_with_denote(audio, *, backend=None, **kwargs) -> Transcription:
    try:
        import denote
    except ImportError as error:  # pragma: no cover - depends on the environment
        raise ImportError(
            "Local transcription needs denote: pip install 'arioso[transcribe]'. "
            "On Linux with Python 3.12+ basic-pitch's TensorFlow pin does not "
            "resolve: pip install denote onnxruntime; pip install basic-pitch --no-deps "
            "and its other dependencies."
        ) from error
    backend = _check_denote_options(denote, backend, kwargs, task="transcribe")
    from arioso._preflight import check_local_resources

    if backend in (None, "basic_pitch"):
        # denote before 0.0.17 does not convert its own default (seconds) to the milliseconds
        # basic-pitch takes, which would turn the short-note filter off
        kwargs.setdefault("min_note_length", BASIC_PITCH_MIN_NOTE_SECONDS)
    model = (backend, repr(sorted(kwargs.items())))
    if model not in _loaded_models:  # see separation: a batch checks once
        check_local_resources("basic_pitch")
        _loaded_models.add(model)
    with tempfile.TemporaryDirectory() as tmp:
        result = denote.transcribe(
            _mix_file(audio, Path(tmp)), backend=backend, **kwargs
        )
    return Transcription(
        midi=result.midi,
        events=list(result.notes),
        platform=LOCAL_PLATFORM,
        backend=getattr(result, "backend", "") or backend or "",
        raw=result.raw,
    )
