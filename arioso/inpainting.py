"""``arioso.inpaint``: redo one stretch of a piece of music and keep the rest.

::

    import arioso

    takes = arioso.inpaint(song, start=30, end=45, platform="sunoapi",
                           lyrics="new words", full_lyrics="all the words, updated")

A platform inpaints only if its config declares an ``inpaint`` block naming the adapter
method (:func:`inpainting_platforms` lists them). Every current one is paid, so
``platform`` has no default: nothing is billed unless it is named.
"""

from __future__ import annotations

import math

from arioso.base import Song


def inpainting_platforms() -> list[str]:
    """The platforms :func:`inpaint` accepts. Reads configs only.

    >>> "sunoapi" in inpainting_platforms()
    True
    """
    from arioso.registry import get_config, list_platforms

    return [p for p in list_platforms() if get_config(p).get("inpaint")]


def inpaint(
    audio, *, start: float, end: float, platform: str, **kwargs
) -> list[Song]:
    """Regenerate ``audio`` between ``start`` and ``end`` seconds.

    Args:
        audio: What to edit, in any form the platform takes (on ``sunoapi``: a Suno
            ``Song``, a clip id with ``task_id``, or a recording to upload).
        start, end: The segment to replace, in seconds.
        platform: One of :func:`inpainting_platforms`. It bills every call.
        **kwargs: The platform's own options (``sunoapi``: see its
            ``replace_section``; ``lyrics`` and ``full_lyrics`` are required).

    Returns:
        A list of :class:`~arioso.base.Song`, one per take.
    """
    if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end):
        raise ValueError(f"need 0 <= start < end, got {start}-{end}")
    from arioso.registry import get_config, get_platform

    if platform not in inpainting_platforms():
        raise ValueError(
            f"Platform {platform!r} cannot inpaint; these can: {inpainting_platforms()}"
        )
    method = get_config(platform)["inpaint"]["method"]
    adapter = get_platform(platform)["adapter"]
    return getattr(adapter, method)(audio, start=start, end=end, **kwargs)
