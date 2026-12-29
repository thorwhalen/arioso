"""Refuse to load a local model on a machine that is short of memory or already busy.

A local music model takes gigabytes and every core it can get; loading one on a loaded
machine can freeze it. Each local loader calls :func:`check_local_resources` before it
loads, which raises :class:`~arioso.base.ResourcesBusyError` instead.

The trade-off between the two errors is not flat: refusing a load that would have been fine
costs one retry (or one environment variable), while allowing one that freezes the machine
costs the whole session. So the thresholds lean towards refusing. They are estimates, not
measurements, except where noted.

Both limits can be changed or switched off without code:

- ``$ARIOSO_MIN_FREE_GB``: the available memory every local model needs (``0``: no check).
- ``$ARIOSO_MAX_LOAD_PER_CPU``: the highest 1-minute load average per CPU (``0``: no check).

Where the platform cannot say (no load average on Windows), that check is skipped.
"""

from __future__ import annotations

import importlib.util
import math
import os
import time
from contextlib import contextmanager
from typing import Optional

from arioso._measure import available_memory
from arioso.base import ResourcesBusyError

MIN_FREE_GB_VAR = "ARIOSO_MIN_FREE_GB"
MAX_LOAD_PER_CPU_VAR = "ARIOSO_MAX_LOAD_PER_CPU"

#: Available memory (GB) wanted before loading a local platform's default model.
MIN_FREE_GB = {
    "ace_step": 10,
    "denote": 4,
    "basic_pitch": 2,
    "foundation_1": 16,  # README: a measured 14 GB worker peak
    "harmonai": 4,
    "magenta_rt": 8,
    "musicgen": 6,
    "riffusion": 6,
    "stable_audio": 8,
    "stable_audio_3": 8,
    "yue": 16,
}
#: Larger MusicGen checkpoints, by a word of the model name; the first that matches wins
#: (``stereo-melody-large`` is large; ``melody`` alone is the medium-sized 1.5B model).
MIN_FREE_GB_OF_MODEL = {"large": 14, "medium": 9, "melody": 9}
DFLT_MIN_FREE_GB = 8
#: 1-minute load average per CPU above which the machine counts as busy.
DFLT_MAX_LOAD_PER_CPU = 1.5


def _setting(var: str, default: float) -> float:
    value = os.environ.get(var, "").strip()
    if not value:
        return default
    try:
        number = float(value)
    except ValueError:
        number = None
    if number is None or not math.isfinite(number) or number < 0:
        raise ValueError(f"${var} must be a number >= 0, got {value!r}")
    return number


def _load_per_cpu() -> Optional[float]:
    try:
        return os.getloadavg()[0] / (os.cpu_count() or 1)
    except (AttributeError, OSError):
        return None


#: Seconds after a take during which the load average is still mostly that take's own.
OWN_LOAD_SECONDS = 180.0


def load_is_others(last_take_at: Optional[float]) -> bool:
    """Whether the load average speaks of other work: no take of ours ended just now.

    >>> load_is_others(None), load_is_others(time.monotonic())
    (True, False)
    """
    return last_take_at is None or time.monotonic() - last_take_at > OWN_LOAD_SECONDS


#: When (``time.time``, which processes share) a run this process is part of last ended a
#: take of its own, if it said so (see :func:`own_run_load`).
_run_take_ended_at: Optional[float] = None


@contextmanager
def own_run_load(last_take_at: Optional[float]):
    """While the block runs, a load average that a take of the same run left is not refused.

    For a run that loads several models one after the other, each perhaps in a process of
    its own (``arioso.compare``). ``last_take_at`` is when its last local take ended
    (``time.time()``; ``None``: none did). For :data:`OWN_LOAD_SECONDS` from then the load
    average is not checked; memory always is. The time is kept for the whole process:
    not for overlapping use from several threads.
    """
    global _run_take_ended_at
    before, _run_take_ended_at = _run_take_ended_at, last_take_at
    try:
        yield
    finally:
        _run_take_ended_at = before


def _load_is_our_runs() -> bool:
    ended = _run_take_ended_at
    # a time still to come (the clock was set back) says nothing
    return ended is not None and 0 <= time.time() - ended <= OWN_LOAD_SECONDS


def _is_missing(package: str) -> bool:
    """Whether ``package`` is not installed (found without importing it: that is heavy)."""
    try:
        return importlib.util.find_spec(package) is None
    except (ImportError, ValueError):  # a stub in sys.modules, say
        return False


def check_local_resources(
    platform: str, *, model: str = "", load: bool = True, needs: tuple = ()
) -> None:
    """Raise :class:`~arioso.base.ResourcesBusyError` if ``platform``'s model should not load now.

    ``needs`` names the packages the loader imports next: a refusal also says which
    are not installed, so a second try does not fail on that.

    >>> import os
    >>> os.environ[MIN_FREE_GB_VAR] = os.environ[MAX_LOAD_PER_CPU_VAR] = "0"
    >>> check_local_resources("musicgen")
    >>> del os.environ[MIN_FREE_GB_VAR], os.environ[MAX_LOAD_PER_CPU_VAR]
    """
    problems = []
    default = MIN_FREE_GB.get(platform, DFLT_MIN_FREE_GB)
    if platform == "musicgen":
        default = next(
            (gb for word, gb in MIN_FREE_GB_OF_MODEL.items() if word in model), default
        )
    needed = _setting(MIN_FREE_GB_VAR, default)
    if needed > 0:
        available = available_memory()
        if available is not None and available < needed * 1e9:
            problems.append(
                f"{available / 1e9:.1f} GB of memory available, {needed:g} GB wanted "
                f"(${MIN_FREE_GB_VAR})"
            )
    # load=False, or a run's own take just ended: the average still carries our own
    # previous take, so a batch would refuse itself; memory is checked either way
    if _load_is_our_runs():
        load = False
    limit = _setting(MAX_LOAD_PER_CPU_VAR, DFLT_MAX_LOAD_PER_CPU) if load else 0
    if limit > 0:
        load = _load_per_cpu()
        if load is not None and load > limit:
            problems.append(
                f"load average {load:.1f} per CPU, limit {limit:g} (${MAX_LOAD_PER_CPU_VAR})"
            )
    if problems:
        missing = [p for p in needs if _is_missing(p)]
        if missing:
            problems.append(f"also, not installed: {', '.join(missing)}")
        raise ResourcesBusyError(
            f"{platform}: not loading the local model: {'; '.join(problems)}. "
            "Close other heavy jobs and try again, or change the limit. "
            "Do not switch to another backend without the caller's say-so."
        )
