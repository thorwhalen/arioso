"""ElevenLabs Music adapter.

Uses ``ho.route_to_func`` to auto-generate the raw callable from the
ElevenLabs OpenAPI spec, then handles parameter translation for
complex fields like ``composition_plan``.
"""

import io
import os
import re
import tempfile
import warnings
import zipfile
from pathlib import PurePosixPath

import requests

from arioso._audio import to_audio_ref
from arioso.base import AudioResult, Song
from arioso.separation import STEM_NAMES, Stems, stem_request
from arioso.platforms._base_adapter import BaseRestAdapter


class Adapter(BaseRestAdapter):
    """ElevenLabs Music adapter with OpenAPI-based function generation."""

    def __init__(self, config: dict):
        super().__init__(config)
        self._raw_func = None

    def _ensure_func(self):
        """Lazy-build the raw function from the OpenAPI spec."""
        if self._raw_func is not None:
            return

        try:
            from ho import route_to_func
            from ju.oas import Routes, ensure_openapi_dict

            spec = ensure_openapi_dict(self.config["api"]["openapi_spec_url"])
            routes = Routes(spec)
            endpoint = self.config["api"]["generate_endpoint"]
            target_route = routes[endpoint["method"], endpoint["path"]]

            api_key = os.environ.get(self.config["auth"]["env_var"], "")
            header = self.config["auth"]["header_name"]
            raw = route_to_func(
                target_route,
                self.config["api"]["base_url"],
                custom_headers={header: api_key},
            )
            self._raw_func = _bind_header_param(raw, header, api_key)
        except (ImportError, Exception):
            # Fallback to plain requests if ho/ju not available
            self._raw_func = self._fallback_func

    def _fallback_func(self, **kwargs):
        """Plain-requests call: used when ho/ju are missing or their binding fails."""
        endpoint = self.config["api"]["generate_endpoint"]
        url = f"{self.base_url}{endpoint['path']}"
        params = {}
        if "output_format" in kwargs:  # a query parameter in the spec, not body
            params["output_format"] = kwargs.pop("output_format")
        response = self.session.post(url, json=kwargs, params=params)
        response.raise_for_status()
        content_type = response.headers.get("content-type", "")
        if "json" in content_type:
            return response.json()
        return response.content

    def separate(
        self,
        audio,
        *,
        stems=None,
        output_format: str | None = None,
        watermark: bool = False,
    ) -> Stems:
        """Split ``audio`` with ElevenLabs' stem separation (billed on every call).

        Args:
            audio: A file path, bytes, ``(array, sample_rate)``, :class:`Song` or
                :class:`AudioResult`; not a URL (fetch it first).
            stems: ``'vocals'`` or ``None`` (``two_stems_v1``), ``'all'`` or a list of
                names (``six_stems_v1``).
            output_format: ElevenLabs' output format (e.g. ``'mp3_44100_128'``).
            watermark: Sign the stems with C2PA.

        The API does not document the file names in the ZIP it returns, so files are
        matched to stem names when they can be; a paid-for file is never dropped for
        having an unexpected name (``'all'`` and ``'vocals'`` keep it, noted).
        """
        kind, names = stem_request(stems)
        spec = self.config["separate"]
        two, six = spec["variations"]
        wanted = set(names or ())
        if kind == "vocals" or (
            kind == "pick" and wanted <= set(spec["variations"][two])
        ):
            variation = two
        else:
            variation = six
        missing = sorted(wanted - set(spec["variations"][variation]))
        if missing and kind == "pick":
            raise ValueError(
                f"ElevenLabs cannot give {missing} here; it gives "
                f"{spec['variations'][two]} or {spec['variations'][six]}"
            )
        filename, payload = _upload_of(audio)
        response = self.session.post(
            f"{self.base_url}{spec['endpoint']}",
            files={"file": (filename, payload)},
            # drop the session's JSON default, so requests writes the multipart one
            headers={"Content-Type": None},
            data={
                "stem_variation_id": variation,
                "sign_with_c2pa": "true" if watermark else "false",
            },
            params={"output_format": output_format} if output_format else {},
            timeout=spec["timeout"],
        )
        response.raise_for_status()
        try:
            found, notes = _stems_of_zip(
                response.content, max_mb=spec["max_unzipped_mb"]
            )
        except Exception as error:  # noqa: BLE001 - whatever it is, keep what was billed
            fd, kept = tempfile.mkstemp(prefix="elevenlabs-stems-", suffix=".zip")
            with os.fdopen(fd, "wb") as fp:
                fp.write(response.content)
            raise RuntimeError(
                f"ElevenLabs' answer could not be read ({error}); it was billed, so "
                f"it is kept at {kept}"
            ) from error
        if variation == two and len(found) == 2 and "vocals" in found:
            (rest,) = set(found) - {"vocals"}
            if rest != "instrumental":
                found["instrumental"] = found.pop(rest)
                notes.append(f"the file read as {rest!r} is the instrumental")
        notes.insert(0, f"separated by ElevenLabs {variation} (billed by ElevenLabs)")
        if kind == "pick":
            if all(n in found for n in names):
                found = {n: found[n] for n in names}
            else:
                notes.append(
                    f"asked for {list(names)}; the ZIP held {list(found)}: all kept"
                )
        return Stems(found, platform="elevenlabs", notes=notes)

    def get_separation(self, task_id: str, *, keep=None, notes=()) -> Stems:
        raise ValueError("ElevenLabs answers with the stems: there is no job to read")

    def generate(
        self,
        prompt: str,
        *,
        duration: float = 30.0,
        instrumental: bool = False,
        model: str = "music_v1",
        output_format: str = "mp3_44100_128",
        lyrics: str = "",
        title: str = "",
        structure: list = None,
        watermark: bool = False,
        seed: int = None,
        **kwargs,
    ) -> Song:
        """Generate music using the ElevenLabs Music API.

        Args:
            prompt: Text description of desired music.
            duration: Length in seconds (3-600).
            instrumental: If True, generate without vocals.
            model: Model ID.
            output_format: Output format string (e.g. 'mp3_44100_128').
            lyrics: Lyrics to sing. ``[Section]`` lines (or blank lines) split them into
                sections; they turn the request into a composition plan.
            title: Song title. Kept on the returned Song only: the API has no title.
            structure: Your own composition-plan sections (``music_v1``) or chunks
                (``music_v2*``), sent as given.
            watermark: Apply C2PA content watermark.
            seed: Random seed; only with a composition plan (the API refuses it with
                a plain prompt, so it is dropped there, with a warning).

        Returns:
            A Song with audio_bytes populated.
        """
        self._ensure_func()

        native_kwargs = _music_request(
            prompt,
            duration=duration,
            instrumental=instrumental,
            model=model,
            lyrics=lyrics,
            structure=structure,
            seed=seed,
        )
        native_kwargs["output_format"] = output_format
        native_kwargs["sign_with_c2pa"] = watermark

        try:
            try:
                result = self._raw_func(**native_kwargs)
            except TypeError as exc:
                # ho can turn optional, nullable spec fields into required
                # arguments (e.g. ``generation_mode``); the plain request needs
                # none of them.
                if "missing a required argument" not in str(exc):
                    raise
                self._raw_func = self._fallback_func
                result = self._raw_func(**native_kwargs)
        except requests.HTTPError as exc:
            # The reason (a refused style, with a suggested plan) is only in the body.
            if exc.response is None:
                raise
            raise requests.HTTPError(
                f"{exc}\nElevenLabs said: {exc.response.text}", response=exc.response
            ) from exc

        # Determine actual audio bytes
        if isinstance(result, bytes):
            audio_bytes = result
        elif hasattr(result, "content"):
            audio_bytes = result.content
        elif isinstance(result, dict):
            audio_bytes = None
        else:
            audio_bytes = bytes(result)

        fmt, *rates = output_format.split("_")  # "mp3_48000_192"

        return Song(
            audio=AudioResult(
                audio_bytes=audio_bytes,
                format=fmt,
                sample_rate=int(rates[0]) if rates and rates[0].isdigit() else 44100,
                duration_seconds=duration,
            ),
            platform="elevenlabs",
            status="complete",
            title=title,
            metadata={"model": model, "output_format": output_format},
        )


#: ElevenLabs' limits on a composition plan (POST /v1/music, docs 2026-11).
SECTION_MS = (3000, 120000)
MAX_LINES = 30
MAX_LINE_CHARS = 200


#: Spellings a stem file may use, to arioso's stem names.
_STEM_SPELLINGS = {
    "vocal": "vocals",
    "voice": "vocals",
    "drum": "drums",
    "accompaniment": "instrumental",
    "instrumentals": "instrumental",
    "no_vocals": "instrumental",
}


def _stem_name(filename: str) -> str:
    """The stem a file in the ZIP holds, or its cleaned file name if none is recognised.

    >>> _stem_name("song/Vocals.mp3"), _stem_name("track_drums.mp3")
    ('vocals', 'drums')
    >>> _stem_name("no_vocals.wav"), _stem_name("part 3.mp3")
    ('instrumental', 'part_3')
    """
    words = re.sub(r"[^a-z0-9]+", "_", PurePosixPath(filename).stem.lower()).strip("_")
    parts = words.split("_")
    for tail in ("_".join(parts[-2:]), parts[-1]):
        name = _STEM_SPELLINGS.get(tail, tail)
        if name in STEM_NAMES:
            return name
    return words


def _stems_of_zip(content: bytes, *, max_mb: float) -> tuple[dict, list]:
    """``({stem: AudioResult}, notes)`` from the ZIP ElevenLabs returns (read in memory)."""
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        files = [i for i in archive.infolist() if not i.is_dir()]
        if not files:
            raise RuntimeError("ElevenLabs returned an empty ZIP of stems")
        if sum(i.file_size for i in files) > max_mb * 2**20:
            raise RuntimeError(f"ElevenLabs returned more than {max_mb} MB of stems")
        found, notes = {}, []
        for info in files:
            name = _stem_name(info.filename)
            while name in found:
                name += "_2"
            if name not in STEM_NAMES:
                notes.append(f"{info.filename!r} is not a stem name; kept as {name!r}")
            found[name] = AudioResult(
                audio_bytes=archive.read(info),
                format=PurePosixPath(info.filename).suffix.lstrip(".").lower(),
            )
    return found, notes


def _upload_of(audio) -> tuple[str, bytes]:
    """``(file name, bytes)`` of the mix, to send as a multipart file."""
    if isinstance(audio, str) and audio.startswith(("http://", "https://")):
        raise ValueError("ElevenLabs takes a file, not a URL: fetch it first")
    ref = to_audio_ref(audio)
    try:
        path = ref.as_path()
        with open(path, "rb") as fp:
            return os.path.basename(path), fp.read()
    finally:
        ref.cleanup()


def _lyric_sections(lyrics: str) -> list[tuple[str, list[str]]]:
    """``[(name, lines)]`` from lyrics: ``[Verse]``-style lines and blank lines split them.

    >>> _lyric_sections("[Verse]\\na\\nb\\n\\n[Chorus]\\nc")
    [('Verse', ['a', 'b']), ('Chorus', ['c'])]
    """
    sections, name, lines = [], "", []

    def close():
        if lines:
            for i in range(0, len(lines), MAX_LINES):
                sections.append(
                    (name or f"Part {len(sections) + 1}", lines[i : i + MAX_LINES])
                )

    for raw in lyrics.replace("\r", "\n").split("\n"):
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            close()
            name, lines = line[1:-1].strip()[:100], []
        elif not line:
            close()
            name, lines = "", []
        else:
            lines.append(line[:MAX_LINE_CHARS])
    close()
    return sections


def _music_request(
    prompt: str,
    *,
    duration: float,
    instrumental: bool,
    model: str,
    lyrics: str = "",
    structure=None,
    seed=None,
) -> dict:
    """The POST /v1/music body: a plain ``prompt``, or a ``composition_plan`` when there
    are lyrics or a structure (the two are mutually exclusive, and ``seed``,
    ``music_length_ms`` and ``force_instrumental`` belong to one side each).
    """
    sing = bool(lyrics) and not instrumental
    if not (sing or structure):
        if seed is not None:
            warnings.warn(
                "elevenlabs: seed only works with a composition plan; dropped",
                stacklevel=3,
            )
        return {
            "prompt": prompt,
            "music_length_ms": int(duration * 1000),
            "force_instrumental": instrumental,
            "model_id": model,
        }
    styles = [s.strip() for s in prompt.split(",") if s.strip()] or (
        [prompt] if prompt else []
    )
    if structure:
        plan = (
            {"chunks": list(structure)}
            if model.startswith("music_v2")
            else {
                "positive_global_styles": styles,
                "negative_global_styles": [],
                "sections": list(structure),
            }
        )
    else:
        parts = _lyric_sections(lyrics)
        lo, hi = SECTION_MS
        each = max(lo, min(hi, int(duration * 1000 / max(1, len(parts)))))
        if model.startswith("music_v2"):
            plan = {
                "chunks": [
                    {
                        "text": "\n".join(lines),
                        "duration_ms": each,
                        "positive_styles": styles,
                    }
                    for _, lines in parts
                ]
            }
        else:
            plan = {
                "positive_global_styles": styles,
                "negative_global_styles": [],
                "sections": [
                    {
                        "section_name": name,
                        "positive_local_styles": [],
                        "negative_local_styles": [],
                        "duration_ms": each,
                        "lines": lines,
                    }
                    for name, lines in parts
                ],
            }
    body = {"composition_plan": plan, "model_id": model}
    if seed is not None:
        body["seed"] = seed
    return body


def _bind_header_param(func, header: str, value: str):
    """Pre-fill the auth header when the spec also declares it as a parameter.

    The live ElevenLabs OpenAPI spec lists ``xi-api-key`` as a header
    parameter, so ``ho`` turns it into a required ``xi_api_key`` argument and
    ``custom_headers`` alone no longer satisfies the signature
    (``TypeError: missing a required argument: 'xi_api_key'``).
    """
    import functools
    import inspect

    name = header.replace("-", "_").lower()
    try:
        params = inspect.signature(func).parameters
    except (TypeError, ValueError):  # pragma: no cover - uninspectable callable
        return func
    if name in params:
        return functools.partial(func, **{name: value})
    return func
