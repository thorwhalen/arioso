"""``arioso.extend``: continue a piece of music past its end.

One verb over every platform that can continue audio::

    import arioso

    takes = arioso.extend("riff.wav", seconds=20, prompt="with drums")  # local: MusicGen
    takes = arioso.extend(song, platform="sunoapi")                     # paid: Suno

``platform="musicgen"`` (the default) continues the audio itself, locally (MusicGen's
weights are licensed for non-commercial use). Any other platform extends only if its
config declares an ``extend`` block and its adapter has an ``extend_audio`` method:
:func:`extension_platforms` lists them. The result is one :class:`~arioso.base.Song`
per take (a hosted platform may bill one call and return two). What a platform cannot
do raises; it is never dropped in silence.
"""

from __future__ import annotations

import math

from arioso.base import Song

#: The local default platform.
LOCAL_PLATFORM = "musicgen"


def extension_platforms() -> list[str]:
    """The platforms :func:`extend` accepts, the local default first. Reads configs only.

    >>> extension_platforms()[0]
    'musicgen'
    """
    from arioso.registry import get_config, list_platforms

    others = [
        p
        for p in list_platforms()
        if get_config(p).get("extend") and p != LOCAL_PLATFORM
    ]
    return [LOCAL_PLATFORM] + others


def extend(
    audio,
    *,
    seconds: float | None = None,
    prompt: str = "",
    platform: str = LOCAL_PLATFORM,
    **kwargs,
) -> list[Song]:
    """Continue ``audio`` past its end.

    Args:
        audio: What to continue: a file path, bytes, an ``(array, sample_rate)`` pair, a
            :class:`~arioso.base.Song` or an :class:`~arioso.base.AudioResult` (one that is
            only a URL is downloaded or passed on); on ``sunoapi`` also a URL or a Suno
            clip id.
        seconds: New audio wanted. ``None`` is the platform's own length (musicgen: 10 s);
            a platform that takes no length refuses one.
        prompt: A description of how it should go on.
        platform: ``'musicgen'`` (default; local) or a platform from
            :func:`extension_platforms`. A hosted platform bills every call.
        **kwargs: The platform's own options; an option it does not know raises.
            ``musicgen``: ``continue_at``, ``prompt_seconds``, ``model``,
            ``temperature``, ``top_k``, ``top_p``, ``guidance``. ``sunoapi``:
            the options of its ``extend`` (a Suno clip) or ``upload_extend`` (a file or
            URL), and ``wait_for_completion`` (default True).

    Returns:
        A list of :class:`~arioso.base.Song`, one per take.

    Raises:
        ValueError: An unknown platform, one that cannot extend, or a request it cannot
            honour.
    """
    if seconds is not None and not (math.isfinite(seconds) and seconds > 0):
        raise ValueError(f"seconds must be positive, got {seconds}")
    from arioso.registry import get_platform

    if platform not in extension_platforms():
        raise ValueError(
            f"Platform {platform!r} cannot extend audio; these can: "
            f"{extension_platforms()}"
        )
    adapter = get_platform(platform)["adapter"]
    return adapter.extend_audio(audio, seconds=seconds, prompt=prompt, **kwargs)
