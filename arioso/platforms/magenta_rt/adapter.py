"""Magenta RealTime 2 adapter: offline renders from a worker in magenta-rt's own environment.

The model loads once, in a :class:`~arioso._isolated.Worker` running
``arioso/_workers/magenta_rt_worker.py`` with the runtime's Python (MLX pinned below 0.32, which arioso's environment
need not share). Style comes from the text ``prompt`` or a ``reference_audio`` clip; there
is no tempo control beyond the words, and no seed (the sampler is not seedable).
"""

from __future__ import annotations

import os
import tempfile
import threading
import time
from pathlib import Path

from arioso._audio import to_audio_ref
from arioso._isolated import Runtime, Worker, song_from_wav, worker_file
from arioso.platforms.magenta_rt.config import PLATFORM_CONFIG


class Adapter:
    """Local Magenta RealTime 2 (MLX) adapter."""

    #: One render at a time: the check, the worker and ``_loaded`` change together.
    _lock = threading.RLock()
    #: The model sizes the worker has loaded (it keeps them all).
    _loaded: frozenset = frozenset()
    #: When the last render ended (``time.monotonic``), for the load check.
    _last_render_at: float = None

    def __init__(self, config: dict = None, *, make_worker=Worker):
        self.config = config or PLATFORM_CONFIG
        self.runtime = Runtime(**self.config["runtime"])
        self._make_worker = make_worker
        self._worker = None

    def _magenta_home(self) -> dict:
        """``$MAGENTA_HOME``, else ``<runtime>/home`` when it exists, else magenta-rt's own default."""
        if os.environ.get("MAGENTA_HOME"):
            return {"MAGENTA_HOME": os.environ["MAGENTA_HOME"]}
        home = self.runtime.root() / "home"
        return {"MAGENTA_HOME": str(home)} if home.exists() else {}

    def _ensure_worker(self, model: str = "mrt2_small"):
        """The worker, after checking the machine if it has ``model`` still to load."""
        if not getattr(self._worker, "running", True):
            self._loaded = frozenset()  # it died, and will restart empty
        if model not in self._loaded:
            from arioso._preflight import check_local_resources, load_is_others

            check_local_resources(
                "magenta_rt", load=load_is_others(self._last_render_at)
            )
        if self._worker is None:
            env = self._magenta_home()
            self._worker = self._make_worker(
                self.runtime.interpreter(),
                worker_file(self.config["worker"]),
                env=env,
                cwd=self.runtime.workdir(),
                stderr=None,
            )
        return self._worker

    def close(self):
        """Stop the worker (the loaded model is released)."""
        with self._lock:
            if self._worker is not None:
                self._worker.close()
                self._worker = None
                self._loaded = frozenset()

    def generate(
        self,
        prompt: str,
        *,
        duration: float = 10.0,
        model: str = "mrt2_small",
        temperature: float = 1.3,
        top_k: int = 40,
        guidance: float = 3.0,
        reference_audio=None,
        **kwargs,
    ):
        """Render ``duration`` seconds in the style of ``prompt`` (or of ``reference_audio``).

        Args:
            prompt: Style text (genre, instruments, mood; tempo only as words).
            duration: Seconds of audio (25 frames a second).
            model: ``"mrt2_small"`` (real time on M1-class Macs) or ``"mrt2_base"``.
            temperature: Sampling temperature.
            top_k: Top-k sampling.
            guidance: CFG scale on the style embedding.
            reference_audio: A clip whose style replaces the text prompt's.

        Returns:
            A complete Song (48 kHz stereo wav).
        """
        out = Path(tempfile.mkdtemp(prefix="arioso_mrt_")) / "out.wav"
        req = {
            "prompt": prompt,
            "seconds": float(duration),
            "size": model,
            "temperature": float(temperature),
            "top_k": int(top_k),
            "guidance": float(guidance),
            "out": str(out),
        }
        ref = to_audio_ref(reference_audio) if reference_audio is not None else None
        try:
            if ref is not None:
                req["reference_audio"] = ref.as_path(suffix=".wav")
            with self._lock:
                worker = self._ensure_worker(model)
                try:
                    result = worker.call("render", **req)
                except BaseException:
                    self.close()  # what it holds is unknown: start over
                    raise
                finally:  # a failed render loaded the machine too
                    self._last_render_at = time.monotonic()
                self._loaded |= {model}
        finally:
            if ref is not None:
                ref.cleanup()
        return song_from_wav(
            result["out"],
            platform="magenta_rt",
            remove=True,
            metadata={
                "model": model,
                "temperature": temperature,
                "top_k": top_k,
                "guidance": guidance,
                "frames": result["frames"],
                "seed": None,
                "style_from_audio": reference_audio is not None,
            },
        )
