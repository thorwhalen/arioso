"""Measure processes' memory and the machine's available memory, with the standard library.

Comparing local models is a measurement, and the obvious tool misses most of it on Apple
Silicon: ``resource.getrusage().ru_maxrss`` counts resident pages, not the Metal (GPU)
allocations that hold a model's weights and activations. The figure that does count them is
the process's *physical footprint*, which ``/usr/bin/time -l`` prints as "peak memory
footprint". The current footprint, its lifetime peak and the machine's free memory all come
from :mod:`ps.memory` (``libproc`` on macOS, ``/proc`` on Linux), so the peak can be read on
any live process, including the worker processes a local runtime keeps
(:mod:`arioso._isolated`), not only on a child that has exited.

- :func:`peak_memory` / :func:`current_memory`: one live process's lifetime peak / current
  memory, in bytes (macOS: physical footprint; Linux: ``VmHWM`` / ``VmRSS`` plus swap for the
  current figure, so on Linux the current figure can exceed the peak).
- :func:`descendants`: the live process ids under a process (:func:`ps.util.descendants`:
  ``libproc`` on macOS, ``/proc`` on Linux; no process is started to find them).
- :func:`available_memory`: what the machine can still give without swapping, in bytes
  (``ps.memory.system_memory``: the kernel's available percentage of total RAM).
- :class:`PeakSampler`: the peak memory of the processes a block of code starts, including
  short-lived ones.

Every function returns ``None`` (or an empty list) rather than raising when the platform
cannot say, as on Windows.
"""

from __future__ import annotations

import os
import sys
import threading
from typing import Optional

from ps import memory as _ps_memory
from ps.util import descendants  # noqa: F401 - part of this module's interface


def peak_memory(pid: Optional[int] = None) -> Optional[int]:
    """The lifetime peak memory of a live process (default: this one), in bytes.

    On macOS the peak physical footprint, which includes Metal (GPU) allocations; on Linux
    the peak resident set (``VmHWM``). ``None`` when the platform cannot say or the process
    is gone.

    >>> isinstance(peak_memory(), (int, type(None)))
    True
    """
    return _ps_memory.peak_footprint(os.getpid() if pid is None else pid)


def current_memory(pid: Optional[int] = None) -> Optional[int]:
    """The memory a live process holds now, in bytes (macOS: physical footprint; Linux: RSS and swap)."""
    return _ps_memory.footprint(os.getpid() if pid is None else pid)


def available_memory() -> Optional[int]:
    """What the machine can hand out without swapping, in bytes (``None`` if unknown).

    The kernel's available share of RAM (``ps.memory.system_memory``: macOS
    ``kern.memorystatus_level``, Linux ``MemAvailable``) times the machine's total memory.
    On macOS that share counts memory the kernel can free by compressing, so it reads higher
    than the old free + inactive + purgeable pages did (about twice, on a machine with swap in
    use), in steps of one percent of RAM: a ``min_free_gb`` threshold tuned on the old reading
    is more permissive now.
    """
    reading = _ps_memory.system_memory()
    if reading.total is None or reading.available_percent is None:
        return None
    return int(reading.total * reading.available_percent / 100)


def _children_maxrss() -> int:
    """The largest resident set of any waited-for child process, in bytes (0 if unknown)."""
    try:
        import resource
    except ImportError:  # Windows
        return 0
    rss = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    return rss if sys.platform == "darwin" else rss * 1024  # Linux reports kB


class PeakSampler:
    """The peak memory of this process and of the processes it starts, while in use.

    A model run in a short-lived child (one process per take) has exited, and its peak is
    gone, by the time anyone asks. So a background thread samples the live descendants
    every ``interval`` seconds, keeping two figures, and ``peak_descendants`` is the larger:

    - the largest lifetime peak of any one descendant *as of the last tick that saw it
      alive* (memory it takes after that tick, just before exiting, is missed);
    - the largest sum of the descendants' *current* memory at one tick (their concurrent
      use, as sampled; a spike between two ticks is missed).

    So it is a lower bound, tight for processes that hold their memory for longer than an
    interval, as a loaded model does. Exited children's resident peaks
    (``RUSAGE_CHILDREN``, which misses Metal allocations) are a floor under it; that floor
    covers every child this process ever waited for, not only those of this block. A
    sampling error is kept in ``errors`` and never raised.

    >>> with PeakSampler(interval=0.05) as sampler:
    ...     _ = bytearray(10 * 2**20)
    >>> sampler.peak_self is None or sampler.peak_self > 0
    True
    """

    def __init__(self, *, interval: float = 0.1):
        self.interval = interval
        self.peak_self: Optional[int] = None
        self.peak_descendants: Optional[int] = None
        self.errors: list[str] = []
        self._stop = threading.Event()
        self._thread = None

    def sample(self) -> None:
        """Take one sample now (the thread calls this; so does ``__exit__``)."""
        try:
            pids = descendants()
            now = sum(current_memory(p) or 0 for p in pids)
            single = max((peak_memory(p) or 0 for p in pids), default=0)
        except Exception as error:  # noqa: BLE001 - a measurement must not break the run
            if len(self.errors) < 10:
                self.errors.append(f"{type(error).__name__}: {error}")
            return
        best = max(now, single)
        if best and best > (self.peak_descendants or 0):
            self.peak_descendants = best

    def __enter__(self) -> PeakSampler:
        self._stop.clear()

        def run():
            while not self._stop.wait(self.interval):
                self.sample()

        self._thread = threading.Thread(target=run, name="PeakSampler", daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self._stop.set()
        self._thread.join()
        self.sample()
        floor = _children_maxrss()
        if floor > (self.peak_descendants or 0):
            self.peak_descendants = floor
        self.peak_self = peak_memory()
