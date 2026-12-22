"""Arioso - Unified facade for AI music generation platforms.

Usage::

    import arioso

    # Generate with the default platform (musicgen)
    song = arioso.generate("upbeat jazz piano", duration=10)

    # Generate with a specific platform
    song = arioso.generate("epic orchestral", platform="elevenlabs", duration=30)

    # List available platforms
    arioso.list_platforms()  # ['musicgen', 'sunoapi', 'elevenlabs', ...]

    # Get platform config
    arioso.get_platform_info("musicgen")

    # Every platform with its access type and weights licence
    arioso.platform_table()

    # The parameters a platform accepts, as JSON Schema (common + its extras)
    arioso.param_schema("sunoapi")

    # Split a mix into stems: free and local by default, or on a platform that can
    stems = arioso.separate("song.mp3")                   # vocals + instrumental
    stems = arioso.separate(song, platform="sunoapi", stems="all")  # paid, up to 12
    stems.save("out/")
    arioso.separation_platforms()  # ['denote', 'elevenlabs', 'fal_demucs', 'sunoapi']

    # Cover every song in a folder (lyrics kept, takes saved, resumable)
    arioso.cover_folder("~/songs", "~/covers", platform="sunoapi")

    # Rich platform access via services
    s = arioso.services.sunoapi
    s.generate("jazz piano", duration=30)       # unified names
    s.native_generate("jazz", genre="jazz")     # native names
    s.upload_file("/path/to/audio.mp3")         # platform-specific

    # Cross-platform slices
    arioso.generators["sunoapi"]("jazz")
    arioso.generators.sunoapi("jazz")
"""

from arioso.base import (
    Song,
    AudioResult,
    AFFORDANCES,
    COMMERCIAL_USE_VALUES,
    CatalogMatchError,
    ResourcesBusyError,
)
from arioso.services import ServiceCollection, SliceMapping
from arioso.schema import param_schema, common_params
from arioso.cover import cover_folder
from arioso.stem_folder import separate_folder
from arioso.transcription import (
    Transcription,
    transcribe,
    transcription_platforms,
)
from arioso.extension import extend, extension_platforms
from arioso.inpainting import inpaint, inpainting_platforms
from arioso.separation import (
    separate,
    check_separation,
    separation_platforms,
    Stems,
    STEM_NAMES,
)

services = ServiceCollection()
generators = SliceMapping(services, "generate")
native_generators = SliceMapping(services, "native_generate")
infos = SliceMapping(services, "info")
configs = SliceMapping(services, "config")
adapters = SliceMapping(services, "adapter")


def generate(prompt: str, *, platform: str = "musicgen", **kwargs) -> Song:
    """Generate music using the specified platform.

    Args:
        prompt: Text description of desired music.
        platform: Name of the generation platform (default: 'musicgen').
        **kwargs: Parameters using unified affordance names.
            See ``arioso.base.AFFORDANCES`` for the full list.

    Returns:
        A Song object containing the generated audio and metadata.

    Example::

        song = generate("upbeat jazz piano", platform="musicgen", duration=10)
    """
    from arioso.registry import get_platform
    from arioso.translation import check_supported_params

    from arioso.services import validate_params

    entry = get_platform(platform)
    adapter = entry["adapter"]
    check_supported_params(kwargs, entry["config"])
    validate_params(kwargs, entry["config"], platform)

    if hasattr(adapter, "generate"):
        result = adapter.generate(prompt, **kwargs)
    elif callable(adapter):
        result = adapter(prompt, **kwargs)
    else:
        raise TypeError(f"Adapter for {platform!r} is not callable")

    # Normalize: if adapter returns a list, return first item
    if isinstance(result, list):
        return result[0] if result else Song(platform=platform, status="error")
    return result


def generate_many(prompt: str, *, platform: str = "musicgen", **kwargs) -> list[Song]:
    """Generate music, returning all results (some platforms return multiple).

    Same interface as :func:`generate` but always returns a list.
    """
    from arioso.registry import get_platform
    from arioso.translation import check_supported_params

    from arioso.services import validate_params

    entry = get_platform(platform)
    adapter = entry["adapter"]
    check_supported_params(kwargs, entry["config"])
    validate_params(kwargs, entry["config"], platform)

    if hasattr(adapter, "generate"):
        result = adapter.generate(prompt, **kwargs)
    elif callable(adapter):
        result = adapter(prompt, **kwargs)
    else:
        raise TypeError(f"Adapter for {platform!r} is not callable")

    if isinstance(result, list):
        return result
    return [result]


#: Affordances that carry caller-supplied *input* audio (used by :func:`enhance`).
#: Distinct from the clip-extension affordance ``continue_from``, which extends
#: a track rather than conditioning on one (a prior generation's id/URL on
#: hosted platforms, the audio itself on musicgen).
AUDIO_INPUT_AFFORDANCES = ("audio_input", "melody", "reference_audio")


def supports_audio_input(platform: str) -> bool:
    """Whether *platform* can condition on caller-supplied input audio.

    Returns True if the platform declares any of
    :data:`AUDIO_INPUT_AFFORDANCES` (``audio_input`` / ``melody`` /
    ``reference_audio``) in its config's ``supported_affordances``.

    Example::

        arioso.supports_audio_input("stable_audio")  # True
        arioso.supports_audio_input("mubert")        # False
    """
    try:
        config = get_platform_info(platform)
    except Exception:
        return False
    supported = set(config.get("supported_affordances", []))
    return any(a in supported for a in AUDIO_INPUT_AFFORDANCES)


def _audio_affordance_for(platform: str, prefer: str = "auto") -> str:
    """Pick which audio-carrying affordance to route input audio into.

    ``prefer='auto'`` selects the first supported of
    :data:`AUDIO_INPUT_AFFORDANCES`; otherwise validates the explicit choice.
    """
    config = get_platform_info(platform)
    supported = set(config.get("supported_affordances", []))
    if prefer != "auto":
        if prefer not in AUDIO_INPUT_AFFORDANCES:
            raise ValueError(
                f"as_={prefer!r} must be one of {AUDIO_INPUT_AFFORDANCES} or 'auto'"
            )
        if prefer not in supported:
            raise ValueError(
                f"Platform {platform!r} does not support the {prefer!r} affordance"
            )
        return prefer
    for aff in AUDIO_INPUT_AFFORDANCES:
        if aff in supported:
            return aff
    raise ValueError(
        f"Platform {platform!r} does not accept input audio. Check with "
        f"arioso.supports_audio_input(platform); audio-capable platforms "
        f"include 'stable_audio' and 'musicgen'."
    )


def enhance(
    audio,
    prompt: str = "",
    *,
    platform: str = "stable_audio",
    strength: float = None,
    as_: str = "auto",
    **kwargs,
) -> Song:
    """Transform existing audio into AI-enhanced audio (pipeline stage 3->4).

    Progressive-disclosure sugar over :func:`generate`: routes *audio* into the
    platform's audio-conditioning affordance and generates. This is the entry
    point for the "rendered MIDI audio -> AI-enhanced audio" step.

    Args:
        audio: The input audio to transform -- a :class:`~arioso.base.Song`,
            :class:`~arioso.base.AudioResult`, ``bytes``, a file path, an
            ``(array, sample_rate)`` pair, or a NumPy waveform (normalized by
            ``arioso._audio.to_audio_ref``).
        prompt: Optional text guiding the transformation.
        platform: An audio-capable platform (default ``'stable_audio'``); verify
            with :func:`supports_audio_input`.
        strength: How much the input audio influences the output (0-1: 0 leaves it
            to the prompt, 1 follows the audio closely), where the platform
            supports it. The direction is the same on every platform. (Note: ``stable_audio`` via diffusers has no
            strength knob and will warn if one is passed.)
        as_: Which affordance to route *audio* into -- ``'auto'`` (default; picks
            ``audio_input`` > ``melody`` > ``reference_audio``) or an explicit
            affordance name from :data:`AUDIO_INPUT_AFFORDANCES`.
        **kwargs: Further unified affordance parameters (duration, seed, ...).

    Returns:
        A :class:`~arioso.base.Song` with the enhanced audio.

    Example::

        rendered = ...  # a Song from a score2audio render
        better = arioso.enhance(rendered, "warm analog studio band")
    """
    affordance = _audio_affordance_for(platform, as_)
    call_kwargs = dict(kwargs)
    call_kwargs[affordance] = audio
    if strength is not None:
        call_kwargs["audio_input_strength"] = strength
    return generate(prompt, platform=platform, **call_kwargs)


def list_platforms() -> list[str]:
    """Return names of all available platforms."""
    from arioso.registry import list_platforms as _list

    return _list()


def get_platform_info(name: str) -> dict:
    """Get configuration info for a platform.

    Args:
        name: Platform identifier.

    Returns:
        The platform's PLATFORM_CONFIG dict.
    """
    from arioso.registry import get_platform

    return get_platform(name)["config"]


#: The config fields :func:`platform_table` reports, in column order.
PLATFORM_TABLE_FIELDS = ("name", "access_type", "weights_license", "commercial_use")


def platform_table(*, fields=PLATFORM_TABLE_FIELDS) -> list[dict]:
    """One row per platform: its access type, weights licence and commercial use.

    Reads the platforms' configs only, so no adapter (and no optional dependency)
    is loaded. ``commercial_use`` is one of :data:`COMMERCIAL_USE_VALUES`.

    Args:
        fields: The config keys each row carries (a missing key reads ``None``).

    Returns:
        A list of dicts, one per platform, keyed by ``fields``.

    Example::

        free = [r["name"] for r in arioso.platform_table() if r["commercial_use"] == "yes"]
    """
    from arioso.registry import get_config, list_platforms as _list

    return [
        {field: get_config(name).get(field) for field in fields} for name in _list()
    ]


def check_status(song: Song) -> list[Song]:
    """Check the current status of a pending Song and return updated Songs.

    For platforms that use async/callback-based generation (like sunoapi),
    this polls the platform's status endpoint to get the latest state,
    including audio URLs once generation is complete.

    Args:
        song: A Song object (typically with status='pending').

    Returns:
        List of updated Song objects with current status and audio URLs.

    Example::

        songs = arioso.generate_many("reggae", platform="sunoapi", ...)
        # ... wait a bit ...
        updated = arioso.check_status(songs[0])
        if updated[0].status == "complete":
            print(updated[0].audio_url)
    """
    from arioso.registry import get_platform

    platform = song.platform
    if not platform:
        raise ValueError("Song has no platform set, cannot check status")

    entry = get_platform(platform)
    adapter = entry["adapter"]

    if not hasattr(adapter, "get_status"):
        raise NotImplementedError(
            f"Platform {platform!r} does not support status checking"
        )

    # A completed Suno song's id is its AUDIO id; the task id rides in metadata.
    task_id = (song.metadata or {}).get("task_id") or song.id
    if not task_id:
        raise ValueError("Song has no id/taskId, cannot check status")

    return adapter.get_status(task_id)


def balance(platform: str) -> float | None:
    """The credits left on ``platform``'s account, or ``None`` when that platform cannot say.

    arioso has no cost gate: the caller owns it. Read the balance before and after a call to
    see what the call cost (``sunoapi`` today; a platform answers by having a ``credits()``
    method on its adapter). A network or auth failure raises, so ``None`` always means
    "this platform has no balance to read", never "unknown right now".
    """
    from arioso.registry import get_platform

    adapter = get_platform(platform)["adapter"]
    credits = getattr(adapter, "credits", None)
    return None if credits is None else credits()


def fetch_audio(song: Song) -> Song:
    """Download the audio bytes for a Song that has an audio_url.

    Args:
        song: A Song with a populated audio_url (status='complete').

    Returns:
        A new Song with audio_bytes populated.

    Example::

        updated = arioso.check_status(song)
        if updated[0].status == "complete":
            song_with_audio = arioso.fetch_audio(updated[0])
            # song_with_audio.audio_bytes is now the raw MP3 data
    """
    from arioso.registry import get_platform

    platform = song.platform
    if not platform:
        raise ValueError("Song has no platform set")

    entry = get_platform(platform)
    adapter = entry["adapter"]

    if hasattr(adapter, "fetch_audio"):
        return adapter.fetch_audio(song)

    # Generic fallback: download from audio_url
    url = song.audio_url
    if not url:
        raise ValueError(
            f"Song {song.id!r} has no audio_url. "
            "Is the generation complete? Try check_status() first."
        )
    import requests

    response = requests.get(url)
    response.raise_for_status()
    return Song(
        id=song.id,
        title=song.title,
        audio=AudioResult(
            audio_bytes=response.content,
            audio_url=url,
            format=song.audio.format,
            duration_seconds=song.audio.duration_seconds,
            sample_rate=song.audio.sample_rate,
        ),
        platform=song.platform,
        status=song.status,
        metadata=song.metadata,
    )
