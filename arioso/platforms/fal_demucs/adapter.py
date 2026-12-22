"""Stem separation on ``fal-ai/demucs``: billed per second of audio, on every call.

The call blocks until the stems are ready, so there is no job to poll. ``stems='vocals'``
also needs the sum of the non-vocal stems, which fal does not return: those are
downloaded as WAV and summed here.
"""

from __future__ import annotations

import io
import time

from arioso._fal import fal_run, fal_upload_audio
from arioso.base import AudioResult
from arioso.separation import Stems, pick_stems, stem_request, stems_from_arrays


def _download(url: str, *, tries: int = 3) -> bytes:
    import requests

    for attempt in range(tries):
        try:
            response = requests.get(url, timeout=300)
            response.raise_for_status()
            return response.content
        except requests.RequestException:
            if attempt == tries - 1:
                raise
            time.sleep(2**attempt)


class Adapter:
    """``separate`` for ``fal-ai/demucs``; the transport is injectable for tests."""

    def __init__(self, config: dict, *, run=None, upload=None, download=None):
        self.config = config
        self._run = run or fal_run
        self._upload = upload or fal_upload_audio
        self._download = download or _download

    def generate(self, *args, **kwargs):
        raise ValueError(
            "fal_demucs separates stems and generates nothing: use "
            "arioso.separate(audio, platform='fal_demucs')"
        )

    def separate(
        self,
        audio,
        *,
        stems=None,
        model: str | None = None,
        shifts: int | None = None,
        overlap: float | None = None,
        output_format: str | None = None,
    ) -> Stems:
        """Split ``audio`` (a URL, or anything :func:`arioso.enhance` accepts) with Demucs.

        Args:
            stems: ``'vocals'`` or ``None`` (vocals + instrumental), ``'all'``, or names.
            model: A Demucs model (the config's ``separate.models``); by default
                ``htdemucs``, or ``htdemucs_6s`` when guitar or piano is asked.
            shifts: Random shifts to average, 1-10 (more is slower; fal's default 1).
            overlap: Overlap between segments, 0-1.
            output_format: ``'mp3'`` or ``'wav'`` (default). ``'vocals'`` needs WAV,
                since the instrumental is summed here.

        What has been paid for is not thrown away: when a stem is missing or the
        instrumental cannot be summed, the stems that exist come back as URLs, and
        the notes say what failed.
        """
        spec = self.config["separate"]
        kind, names = stem_request(stems)
        if model is None:
            six = kind == "pick" and {"guitar", "piano"} & set(names)
            model = spec["six_stem_model" if six else "default_model"]
        if model not in spec["models"]:
            raise ValueError(
                f"model must be one of {list(spec['models'])}, got {model!r}"
            )
        available = spec["models"][model]
        output_format = output_format or "wav"
        if output_format not in spec["output_formats"]:
            raise ValueError(f"output_format must be one of {spec['output_formats']}")
        summed = kind == "vocals" or (kind == "pick" and "instrumental" in names)
        if summed and output_format != "wav":
            raise ValueError(
                "an instrumental is summed from WAV stems; drop output_format"
            )
        if kind == "pick":
            missing = [n for n in names if n not in (*available, "instrumental")]
            if missing:
                raise ValueError(
                    f"model {model!r} has no {missing} stem(s): {available}"
                )
        if shifts is not None and not 1 <= shifts <= 10:
            raise ValueError(f"shifts must be 1-10, got {shifts}")
        if overlap is not None and not 0 <= overlap <= 1:
            raise ValueError(f"overlap must be 0-1, got {overlap}")

        if summed:
            import soundfile  # noqa: F401  (fail before the billed call, not after)

        asked = available if summed or kind == "all" else list(names)
        arguments = {"model": model, "stems": asked, "output_format": output_format}
        for key, value in (("shifts", shifts), ("overlap", overlap)):
            if value is not None:
                arguments[key] = value
        arguments["audio_url"] = self._upload(audio)
        result = self._run(spec["endpoint"], arguments)

        urls = {
            name: result[name]["url"]
            for name in asked
            if isinstance(result, dict) and (result.get(name) or {}).get("url")
        }
        if not urls:
            raise RuntimeError(f"fal_demucs returned no stems; its answer: {result!r}")
        notes = [
            f"separated by fal-ai/demucs model {model!r}, billed "
            f"${spec['usd_per_second']} per second of audio"
        ]
        lost = [n for n in asked if n not in urls]
        if lost:
            notes.append(f"fal_demucs returned no {lost} stem(s)")
        elif summed:
            try:
                return self._summed(
                    urls, kind=kind, names=names, notes=notes, raw=result
                )
            except Exception as error:
                notes.append(f"instrumental not summed ({error}): stems kept as URLs")
        found = {
            name: AudioResult(audio_url=url, format=output_format)
            for name, url in urls.items()
        }
        if kind == "pick" and all(n in found for n in names):
            found = pick_stems(found, names, platform="fal_demucs")
        return Stems(found, platform="fal_demucs", notes=notes, raw=result)

    def _summed(self, urls, *, kind, names, notes, raw) -> Stems:
        import soundfile

        arrays, rates = {}, set()
        for name, url in urls.items():
            data, rate = soundfile.read(
                io.BytesIO(self._download(url)), dtype="float32", always_2d=True
            )
            arrays[name] = data.T
            rates.add(rate)
        if len(rates) != 1:
            raise RuntimeError(f"the stems differ in sample rate: {sorted(rates)}")
        return stems_from_arrays(
            arrays,
            rates.pop(),
            kind=kind,
            names=names,
            platform="fal_demucs",
            notes=notes,
            raw=raw,
        )

    def get_separation(self, task_id: str, *, keep=None, notes=()) -> Stems:
        raise ValueError(
            "fal_demucs waits for its result: there is no job to read later"
        )
