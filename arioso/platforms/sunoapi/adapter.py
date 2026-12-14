"""Suno adapter via sunoapi.org REST API."""

import re
import os
import warnings
import time
from pathlib import Path

from arioso.base import AudioResult, CatalogMatchError, Song
from arioso.platforms._base_adapter import BaseRestAdapter
from arioso.platforms.sunoapi.config import PLATFORM_CONFIG

# Model versions accepted by sunoapi.org (2026-10: the V6 family is current; the rest still
# accepted but deprecated).
SUNO_MODELS = (
    "V6",
    "V6_WILD",
    "V6_MINI",
    "V5_5",
    "V5",
    "V4_5PLUS",
    "V4_5ALL",
    "V4_5",
    "V4",
)
# Models that honour an exact ``duration`` (10-360 s).
SUNO_DURATION_MODELS = ("V6", "V6_WILD", "V6_MINI", "V5_5")
# The ranges are the config's (what param_schema reports), not restated here.
SUNO_DURATION_RANGE = (
    PLATFORM_CONFIG["param_map"]["duration"]["minimum"],
    PLATFORM_CONFIG["param_map"]["duration"]["maximum"],
)
SUNO_VARIETY_RANGE = (
    PLATFORM_CONFIG["adapter_params"]["variety"]["minimum"],
    PLATFORM_CONFIG["adapter_params"]["variety"]["maximum"],
)

# File upload base URL (separate from the generation API).
# Configurable via env var in case the provider changes domains again.
SUNO_FILE_UPLOAD_BASE_URL = os.environ.get(
    "SUNO_FILE_UPLOAD_BASE_URL", "https://sunoapiorg.redpandaai.co"
)

# Default model, configurable via env var
SUNO_DEFAULT_MODEL = os.environ.get("SUNO_DEFAULT_MODEL", "V6")

# Default callback URL, configurable via env var.
# The upload-extend and upload-cover endpoints require a callBackUrl field,
# but polling via record-info works regardless of whether the URL is reachable.
# We default to a no-op placeholder so the API works out of the box when
# using wait_for_completion=True (polling mode).  Override with a real webhook
# URL via the SUNO_CALLBACK_URL env var if you want push notifications.
_NOOP_CALLBACK_URL = "https://localhost/noop-callback"
SUNO_DEFAULT_CALLBACK_URL = os.environ.get("SUNO_CALLBACK_URL", _NOOP_CALLBACK_URL)

# Status values returned by the record-info endpoint
_COMPLETE_STATUSES = {"SUCCESS"}
_ERROR_STATUSES = {
    "CREATE_TASK_FAILED",
    "GENERATE_AUDIO_FAILED",
    "SENSITIVE_WORD_ERROR",
    "CALLBACK_EXCEPTION",
}
_PARTIAL_STATUSES = {"TEXT_SUCCESS", "FIRST_SUCCESS"}


def _cover_source(audio_input):
    """``(url_or_path, ref_to_clean_up)`` for upload-cover from any audio input.

    A URL (or a Song/AudioResult that is only a remote URL) is passed as is,
    since upload-cover takes one; anything else goes through
    :func:`arioso._audio.to_audio_ref` to a local file that
    :meth:`Adapter.upload_file` sends.
    """
    from arioso._audio import to_audio_ref

    if isinstance(audio_input, str) and audio_input.startswith(("http://", "https://")):
        return audio_input, None
    audio = audio_input.audio if isinstance(audio_input, Song) else audio_input
    if (
        isinstance(audio, AudioResult)
        and audio.audio_url
        and audio.audio_array is None
        and audio.audio_bytes is None
    ):
        return audio.audio_url, None
    ref = to_audio_ref(audio_input)
    return ref.as_path(), ref


def _custom_controls(
    custom_mode: bool,
    model: str,
    *,
    duration: float = 0,
    style_weight: float | None = None,
    weirdness: float | None = None,
    variety: int | None = None,
    vocal_gender: str = "",
) -> dict:
    """The custom-mode-only generate fields, validated (empty when none is given).

    >>> _custom_controls(True, "V6", duration=300, style_weight=0.75)
    {'duration': 300, 'styleWeight': 0.75}
    """
    controls = {}
    if duration:
        lo, hi = SUNO_DURATION_RANGE
        if not lo <= duration <= hi:
            raise ValueError(f"sunoapi: duration must be {lo}-{hi} s, got {duration}")
        if model not in SUNO_DURATION_MODELS:
            raise ValueError(
                f"sunoapi: duration needs one of {SUNO_DURATION_MODELS}, not {model!r}"
            )
        controls["duration"] = duration
    for name, value in (
        ("styleWeight", style_weight),
        ("weirdnessConstraint", weirdness),
    ):
        if value is not None:
            if not 0 <= value <= 1:
                raise ValueError(f"sunoapi: {name} must be 0-1, got {value}")
            controls[name] = round(value, 2)
    if variety is not None:
        lo, hi = SUNO_VARIETY_RANGE
        if not lo <= variety <= hi:
            raise ValueError(f"sunoapi: variety must be {lo}-{hi}, got {variety}")
        controls["variety"] = int(variety)
    if vocal_gender:
        if vocal_gender not in ("m", "f"):
            raise ValueError(
                f"sunoapi: vocal_gender must be 'm' or 'f', got {vocal_gender!r}"
            )
        controls["vocalGender"] = vocal_gender
    if controls and not custom_mode:
        raise ValueError(
            f"sunoapi: {sorted(controls)} only work in custom mode; pass genre= or title= "
            "(or lyrics=) to switch to it"
        )
    return controls


def _optional_text(*, style: str, title: str, lyrics: str, instrumental: bool) -> dict:
    """The upload endpoints' optional text fields, only those given (lyrics only with vocals).

    >>> _optional_text(style="folk", title="", lyrics="la", instrumental=True)
    {'style': 'folk'}
    """
    fields = {"style": style, "title": title}
    if not instrumental:
        fields["lyrics"] = lyrics
    return {k: v for k, v in fields.items() if v}


def _check_api_error(data: dict):
    """Raise if the API response indicates an error.

    A 413 "matches an existing recording in our catalog" is a
    :class:`~arioso.base.CatalogMatchError` (final), whether it comes at submit time
    (here) or at poll time (:meth:`Adapter.get_status`); anything else a RuntimeError.

    >>> _check_api_error({"code": 413, "msg": "This audio matches an existing recording in our catalog."})
    Traceback (most recent call last):
    ...
    arioso.base.CatalogMatchError: sunoapi refused the audio (code 413): This audio matches an existing recording in our catalog.
    """
    if isinstance(data, dict) and data.get("code") and data["code"] != 200:
        msg = data.get("msg", "Unknown API error")
        if str(data["code"]) == "413" and "catalog" in str(msg).lower():
            raise CatalogMatchError(
                f"sunoapi refused the audio (code 413): {msg}", code=data["code"]
            )
        raise RuntimeError(f"sunoapi error (code {data['code']}): {msg}")


class Adapter(BaseRestAdapter):
    """Adapter for Suno music generation via sunoapi.org.

    Handles the distinction between simple generation (prompt only)
    and custom generation (with lyrics/style via customMode).

    The sunoapi.org API is callback-based: it returns a taskId immediately
    and POSTs results to your callBackUrl when generation completes.
    A no-op placeholder callback URL is used by default, so polling via
    ``get_status()`` (or ``wait_for_completion=True``) works out of the box.
    Set the SUNO_CALLBACK_URL env var to a real webhook if you want push
    notifications.

    After calling generate(), use get_status() to poll for results, or
    use generate() with wait_for_completion=True to block until audio is ready.

    All generation requests and status polls are automatically recorded in a
    local task store (``SunoTasks``).  Access it via the ``tasks`` property::

        adapter = Adapter(config)
        adapter.tasks                # SunoTasks Mapping
        adapter.tasks.last(10)       # last 10 tasks
        adapter.tasks.failed()       # all failed tasks
    """

    def __init__(self, config: dict, *, task_store=None):
        super().__init__(config)
        self._task_store = task_store  # lazy-init if None

    @property
    def tasks(self):
        """Local task store (``SunoTasks`` Mapping) for recorded requests."""
        if self._task_store is None:
            from arioso.platforms.sunoapi.task_store import SunoTasks

            self._task_store = SunoTasks()
        return self._task_store

    def _record_task(
        self, task_id, *, operation, request_params, status="PENDING", response=None
    ):
        """Save a new task record to the local store."""
        from arioso.platforms.sunoapi.task_store import _make_record

        record = _make_record(
            task_id,
            operation=operation,
            request_params=request_params,
            status=status,
            response=response,
        )
        self.tasks.save(record)

    def generate(
        self,
        prompt: str,
        *,
        genre: str = "",
        lyrics: str = "",
        title: str = "",
        instrumental: bool = False,
        model: str = "",
        continue_from: str = "",
        continue_at: float = 0,
        callback_url: str = "",
        negative_prompt: str = "",
        audio_input: str = "",
        audio_input_strength: float = 0,
        duration: float = 0,
        style_weight: float | None = None,
        weirdness: float | None = None,
        variety: int | None = None,
        vocal_gender: str = "",
        wait_for_completion: bool = False,
        poll_interval: float = 5.0,
        timeout: float = 300.0,
        **kwargs,
    ) -> list[Song]:
        """Generate music via sunoapi.org.

        Args:
            prompt: Text description of desired music. In simple mode, this
                is the generation prompt. In custom mode (when lyrics or
                genre are provided), this is used as style if genre is empty.
            genre: Genre/style tags (triggers customMode).
            lyrics: Custom lyrics (triggers customMode). Ignored when
                instrumental=True.
            title: Song title (used in customMode).
            instrumental: If True, generate without vocals.
            model: Suno model version. Valid: {models}.
                Defaults to SUNO_DEFAULT_MODEL env var, or 'V6'.
            continue_from: Clip ID to extend from.
            continue_at: Timestamp in seconds to continue from.
            callback_url: Webhook URL for completion notification.
                Defaults to SUNO_CALLBACK_URL env var, or a no-op
                placeholder (polling still works).
            negative_prompt: Styles to exclude (negativeTags).
            audio_input: Audio to start from, in any form the ``audio_input``
                affordance accepts (a URL, a file path, a ``Song`` or
                ``AudioResult``, bytes, an ``(array, sample_rate)`` pair).
                Given, the call goes to :meth:`upload_cover` (sunoapi's
                upload-cover endpoint) with the same prompt, style, lyrics and
                title, instead of plain generation. A ``Song`` that is only a
                remote URL is passed as that URL.
            audio_input_strength: How much ``audio_input`` shapes the output,
                0-1 (upload-cover's ``audioWeight``). 0 leaves it to the API.
            duration: Exact length in seconds, 10-360 (custom mode; V6, V6_WILD,
                V6_MINI, V5_5). 0 leaves it to the API.
            style_weight: How strongly the style is followed, 0-1 (Suno's
                "Style Influence"; custom mode).
            weirdness: How experimental the result is, 0-1 (Suno's "Weirdness";
                custom mode).
            variety: Variation between the two takes, 0-4 (custom mode).
            vocal_gender: 'm' or 'f', a preference for sung parts (custom mode).
            wait_for_completion: If True, poll until audio is ready (or
                timeout). If False (default), return pending Songs immediately.
            poll_interval: Seconds between status checks (default 5).
            timeout: Max seconds to wait for completion (default 300).

        Returns:
            List of Song objects (typically 2 per call).
        """.format(models=", ".join(SUNO_MODELS))
        model = model or SUNO_DEFAULT_MODEL
        callback_url = callback_url or SUNO_DEFAULT_CALLBACK_URL

        # Determine if we need customMode (lyrics, genre, or title provided)
        custom_mode = bool(lyrics or genre or title)

        if audio_input:
            # upload-cover: the description becomes the style when no Styles are given,
            # and only real lyrics are sent as lyrics (its `prompt` is sung).
            if continue_from:
                raise ValueError(
                    "sunoapi: audio_input and continue_from are two different "
                    "endpoints (upload-cover vs extend); pass one of them."
                )
            if continue_at:
                warnings.warn(
                    "sunoapi: continue_at is ignored with audio_input "
                    "(upload-cover has no start point)",
                    stacklevel=2,
                )
            if variety is not None:
                raise ValueError(
                    "sunoapi: upload-cover (audio_input) does not take ['variety']"
                )
            style = genre or prompt
            source, ref = _cover_source(audio_input)
            try:
                return self.upload_cover(
                    source,
                    style=style,
                    title=title,
                    lyrics=lyrics,
                    instrumental=instrumental,
                    model=model,
                    callback_url=callback_url,
                    negative_prompt=negative_prompt,
                    audio_weight=audio_input_strength,
                    style_weight=style_weight or 0,
                    weirdness=weirdness or 0,
                    vocal_gender=vocal_gender,
                    duration=duration,
                    wait_for_completion=wait_for_completion,
                    poll_interval=poll_interval,
                    timeout=timeout,
                )
            finally:
                if ref is not None:
                    ref.cleanup()

        payload = {
            "model": model,
            "instrumental": instrumental,
            "callBackUrl": callback_url,
            "customMode": custom_mode,
        }

        if custom_mode:
            payload["style"] = genre or prompt
            if title:
                payload["title"] = title
            if not instrumental and lyrics:
                payload["prompt"] = lyrics
            elif not instrumental:
                payload["prompt"] = prompt
        else:
            payload["prompt"] = prompt

        if negative_prompt:
            payload["negativeTags"] = negative_prompt

        payload.update(
            _custom_controls(
                custom_mode,
                model,
                duration=duration,
                style_weight=style_weight,
                weirdness=weirdness,
                variety=variety,
                vocal_gender=vocal_gender,
            )
        )

        if continue_from:
            payload["continue_clip_id"] = continue_from
            if continue_at:
                payload["continue_at"] = continue_at

        endpoint = "/api/v1/generate"
        response = self.session.post(f"{self.base_url}{endpoint}", json=payload)
        response.raise_for_status()
        data = response.json()

        _check_api_error(data)

        # The API returns a taskId; songs arrive via callback or polling.
        task_id = ""
        if isinstance(data, dict):
            inner = data.get("data")
            if isinstance(inner, dict):
                task_id = inner.get("taskId", "")
            if not task_id:
                task_id = data.get("taskId", "")

        if not task_id:
            return self._parse_songs(data, title=title)

        self._record_task(
            task_id,
            operation="generate",
            request_params=payload,
            response=data if isinstance(data, dict) else {"raw": data},
        )

        if wait_for_completion:
            return self._poll_for_songs(
                task_id,
                title=title,
                poll_interval=poll_interval,
                timeout=timeout,
            )

        # Return pending songs immediately
        return [
            Song(
                id=task_id,
                title=title,
                audio=AudioResult(format="mp3"),
                platform="sunoapi",
                status="pending",
                metadata=data if isinstance(data, dict) else {"raw": data},
            )
        ]

    def upload_file(self, file_path: str) -> str:
        """Upload a local audio file and return a public URL.

        Uses the sunoapi.org file upload API. Uploaded files are temporary
        and automatically deleted after 3 days.

        Args:
            file_path: Path to the local audio file.

        Returns:
            Public URL of the uploaded file.
        """
        file_path = str(file_path)
        if not os.path.isfile(file_path):
            raise FileNotFoundError(f"Audio file not found: {file_path}")

        url = f"{SUNO_FILE_UPLOAD_BASE_URL}/api/file-stream-upload"
        filename = os.path.basename(file_path)

        # Use a fresh session without the default Content-Type: application/json
        import requests

        headers = dict(self.session.headers)
        headers.pop("Content-Type", None)

        with open(file_path, "rb") as f:
            resp = requests.post(
                url,
                headers=headers,
                files={"file": (filename, f)},
                data={"fileName": filename, "uploadPath": "arioso-uploads"},
            )
        resp.raise_for_status()
        data = resp.json()

        if not data.get("success") and data.get("code") != 200:
            msg = data.get("msg", "Unknown upload error")
            raise RuntimeError(f"File upload failed: {msg}")

        file_url = data.get("data", {}).get("fileUrl", "")
        if not file_url:
            file_url = data.get("data", {}).get("downloadUrl", "")
        if not file_url:
            raise RuntimeError(f"Upload succeeded but no URL returned: {data}")
        return file_url

    def upload_extend(
        self,
        audio_source: str,
        *,
        style: str = "",
        title: str = "",
        prompt: str = "",
        instrumental: bool = False,
        model: str = "",
        continue_at: float = 0,
        callback_url: str = "",
        negative_prompt: str = "",
        audio_weight: float = 0,
        style_weight: float = 0,
        lyrics: str = "",
        wait_for_completion: bool = False,
        poll_interval: float = 5.0,
        timeout: float = 300.0,
        **kwargs,
    ) -> list[Song]:
        """Generate music from an uploaded audio file via upload-extend.

        Uploads a local file (if a path is given) or uses a URL directly,
        then calls the sunoapi.org upload-extend endpoint.

        Args:
            audio_source: Local file path or public URL to the source audio.
                Max 8 minutes (1 minute for V4_5ALL model).
            style: Genre/style tags for the generation.
            title: Song title.
            prompt: Lyrics or text prompt (used when instrumental=False).
            instrumental: If True, generate without vocals.
            model: Suno model version ({models}).
            continue_at: Start point in seconds within the uploaded audio.
            callback_url: Webhook URL. Defaults to SUNO_CALLBACK_URL env var.
            negative_prompt: Styles to exclude.
            audio_weight: How much the source audio influences output (0.0-1.0).
            style_weight: How much the style prompt influences output (0.0-1.0).
            wait_for_completion: If True, poll until audio is ready.
            poll_interval: Seconds between status checks (default 5).
            timeout: Max seconds to wait (default 300).

        Returns:
            List of Song objects.
        """.format(models=", ".join(SUNO_MODELS))
        model = model or SUNO_DEFAULT_MODEL
        callback_url = callback_url or SUNO_DEFAULT_CALLBACK_URL

        # Determine upload URL: if it looks like a local path, upload it first
        if os.path.isfile(audio_source):
            upload_url = self.upload_file(audio_source)
        elif audio_source.startswith(("http://", "https://")):
            upload_url = audio_source
        else:
            raise ValueError(
                f"audio_source must be a local file path or a URL, "
                f"got: {audio_source!r}"
            )

        # No simple mode (docs.sunoapi.org, 2026-11): text is optional, `prompt` is the
        # lyrics, and continueAt, when given, must fall inside the source.
        payload = {
            "uploadUrl": upload_url,
            "model": model,
            "instrumental": instrumental,
            "callBackUrl": callback_url,
        }
        if continue_at:
            payload["continueAt"] = continue_at
        payload.update(
            _optional_text(
                style=style,
                title=title,
                lyrics=lyrics or prompt,
                instrumental=instrumental,
            )
        )

        if negative_prompt:
            payload["negativeTags"] = negative_prompt
        if audio_weight:
            payload["audioWeight"] = audio_weight
        if style_weight:
            payload["styleWeight"] = style_weight

        endpoint = "/api/v1/generate/upload-extend"
        response = self.session.post(f"{self.base_url}{endpoint}", json=payload)
        response.raise_for_status()
        data = response.json()

        _check_api_error(data)

        task_id = ""
        if isinstance(data, dict):
            inner = data.get("data")
            if isinstance(inner, dict):
                task_id = inner.get("taskId", "")
            if not task_id:
                task_id = data.get("taskId", "")

        if not task_id:
            return self._parse_songs(data, title=title)

        self._record_task(
            task_id,
            operation="upload_extend",
            request_params=payload,
            response=data if isinstance(data, dict) else {"raw": data},
        )

        if wait_for_completion:
            return self._poll_for_songs(
                task_id,
                title=title,
                poll_interval=poll_interval,
                timeout=timeout,
            )

        return [
            Song(
                id=task_id,
                title=title,
                audio=AudioResult(format="mp3"),
                platform="sunoapi",
                status="pending",
                metadata=data if isinstance(data, dict) else {"raw": data},
            )
        ]

    def upload_cover(
        self,
        audio_source: str,
        *,
        style: str = "",
        title: str = "",
        prompt: str = "",
        instrumental: bool = False,
        model: str = "",
        callback_url: str = "",
        negative_prompt: str = "",
        audio_weight: float = 0,
        style_weight: float = 0,
        weirdness: float = 0,
        lyrics: str = "",
        vocal_gender: str = "",
        duration: float = 0,
        wait_for_completion: bool = False,
        poll_interval: float = 5.0,
        timeout: float = 300.0,
        **kwargs,
    ) -> list[Song]:
        """Cover/transform an uploaded audio file via upload-cover.

        Uploads a local file (if a path is given) or uses a URL directly,
        then calls the sunoapi.org upload-cover endpoint to re-generate
        the track in the specified style.

        Args:
            audio_source: Local file path or public URL to the source audio.
                Max 8 minutes.
            style: Genre/style tags for the cover.
            title: Song title.
            prompt: Lyrics (the endpoint's ``prompt`` field is lyrics); kept for
                callers that pass lyrics this way. Prefer ``lyrics``.
            lyrics: Lyrics to sing. Omit to send none (wrong lyrics are worse than
                none: they are sung).
            vocal_gender: ``"m"`` or ``"f"``.
            duration: Target length in seconds (V5_5 and the V6 family).
            instrumental: If True, generate without vocals.
            model: Suno model version ({models}).
            callback_url: Webhook URL. Defaults to SUNO_CALLBACK_URL env var.
            negative_prompt: Styles to exclude.
            audio_weight: How much the source audio influences output (0.0-1.0).
            style_weight: How much the style prompt influences output (0.0-1.0).
            weirdness: Creative deviation limit (0.0-1.0).
            wait_for_completion: If True, poll until audio is ready.
            poll_interval: Seconds between status checks (default 5).
            timeout: Max seconds to wait (default 300).

        Returns:
            List of Song objects (typically 2 per call).
        """.format(models=", ".join(SUNO_MODELS))
        model = model or SUNO_DEFAULT_MODEL
        callback_url = callback_url or SUNO_DEFAULT_CALLBACK_URL

        # Resolve audio source to a URL
        if os.path.isfile(audio_source):
            upload_url = self.upload_file(audio_source)
        elif audio_source.startswith(("http://", "https://")):
            upload_url = audio_source
        else:
            raise ValueError(
                f"audio_source must be a local file path or a URL, "
                f"got: {audio_source!r}"
            )

        # The endpoint has no simple mode (docs.sunoapi.org, 2026-11): style, title and
        # lyrics are all optional, and its `prompt` field IS the lyrics. A description
        # must never go there, or it is sung; with no lyrics, none are sent.
        payload = {
            "uploadUrl": upload_url,
            "model": model,
            "instrumental": instrumental,
            "callBackUrl": callback_url,
        }
        payload.update(
            _optional_text(
                style=style,
                title=title,
                lyrics=lyrics or prompt,
                instrumental=instrumental,
            )
        )
        if negative_prompt:
            payload["negativeTags"] = negative_prompt
        if audio_weight:
            payload["audioWeight"] = round(audio_weight, 2)
        if style_weight:
            payload["styleWeight"] = round(style_weight, 2)
        if weirdness:
            payload["weirdnessConstraint"] = round(weirdness, 2)
        if vocal_gender:
            payload["vocalGender"] = vocal_gender
        if duration:
            payload["duration"] = duration

        endpoint = "/api/v1/generate/upload-cover"
        response = self.session.post(f"{self.base_url}{endpoint}", json=payload)
        response.raise_for_status()
        data = response.json()

        _check_api_error(data)

        task_id = ""
        if isinstance(data, dict):
            inner = data.get("data")
            if isinstance(inner, dict):
                task_id = inner.get("taskId", "")
            if not task_id:
                task_id = data.get("taskId", "")

        if not task_id:
            return self._parse_songs(data, title=title)

        self._record_task(
            task_id,
            operation="upload_cover",
            request_params=payload,
            response=data if isinstance(data, dict) else {"raw": data},
        )

        if wait_for_completion:
            return self._poll_for_songs(
                task_id,
                title=title,
                poll_interval=poll_interval,
                timeout=timeout,
            )

        return [
            Song(
                id=task_id,
                title=title,
                audio=AudioResult(format="mp3"),
                platform="sunoapi",
                status="pending",
                metadata=data if isinstance(data, dict) else {"raw": data},
            )
        ]

    def credits(self, *, timeout: float = 30.0) -> float:
        """The remaining credit balance of the account (``GET /api/v1/generate/credit``).

        Read it before spending, and again after one call to see what that call cost: arioso
        has no cost gate of its own, the caller owns it. Raises ``RuntimeError`` when the API
        answers with an error body or with no number; an HTTP failure (401, 429, a network error) raises
        what ``requests`` raises.
        """
        response = self.session.get(
            f"{self.base_url}/api/v1/generate/credit", timeout=timeout
        )
        response.raise_for_status()
        data = response.json()
        _check_api_error(data)
        balance = data.get("data") if isinstance(data, dict) else None
        if isinstance(balance, bool) or not isinstance(balance, (int, float)):
            raise RuntimeError(f"sunoapi returned no credit balance: {data!r}"[:200])
        return float(balance)

    def get_status(self, task_id: str) -> list[Song]:
        """Check the status of a generation task and return updated Songs.

        Args:
            task_id: The taskId returned from generate(), upload_extend(),
                or upload_cover().

        Returns:
            List of Song objects with current status and audio URLs
            (if generation is complete).
        """
        url = f"{self.base_url}/api/v1/generate/record-info"
        response = self.session.get(url, params={"taskId": task_id})
        response.raise_for_status()
        data = response.json()

        _check_api_error(data)

        record = data.get("data", {})
        status_raw = record.get("status", "PENDING")

        # Update local task store if this task is tracked
        if task_id in self.tasks:
            self.tasks.update(task_id, status=status_raw, response=record)

        if status_raw in _ERROR_STATUSES:
            # The provider explains the failure in errorCode/errorMessage (e.g.
            # 413 "This audio matches an existing recording in our catalog."
            # for an upload-cover of a copyrighted recording); surface it.
            reason = record.get("errorMessage") or ""
            code = record.get("errorCode")
            detail = f" [{code}] {reason}" if reason or code else ""
            if str(code) == "413" and "catalog" in reason.lower():
                raise CatalogMatchError(
                    f"sunoapi refused the audio (status={status_raw}){detail}: "
                    f"taskId={task_id}",
                    task_id=task_id,
                    code=code,
                )
            raise RuntimeError(
                f"sunoapi generation failed (status={status_raw}){detail}: "
                f"taskId={task_id}"
            )

        suno_data = (record.get("response") or {}).get("sunoData", [])
        if not suno_data:
            return [
                Song(
                    id=task_id,
                    platform="sunoapi",
                    status="pending" if status_raw == "PENDING" else "generating",
                    metadata=record,
                )
            ]

        songs = []
        for item in suno_data:
            audio_url = item.get("audioUrl", "")
            stream_url = item.get("streamAudioUrl", "")
            is_complete = bool(audio_url)
            songs.append(
                Song(
                    id=item.get("id", task_id),
                    title=item.get("title", ""),
                    audio=AudioResult(
                        audio_url=audio_url or stream_url,
                        format="mp3",
                        duration_seconds=item.get("duration", 0.0),
                    ),
                    platform="sunoapi",
                    status="complete" if is_complete else "generating",
                    metadata={**item, "task_id": task_id},
                )
            )
        return songs

    def get_timestamped_lyrics(
        self, song_or_task_id: "Song | str", audio_id: str | None = None
    ) -> dict:
        """Suno's own alignment of the sung lyric to a finished song.

        One entry per sung *word* (Suno's tokens: space-separated, so a whole
        katakana word such as ``バカンス`` is one entry), in the order sung —
        which can differ from the lyric you sent when Suno repeats or drops a
        line. Times sit on a coarse (~0.16 s) grid and tend to run late, so
        treat them as windows for a finer aligner rather than as onsets.

        Args:
            song_or_task_id: a completed ``Song`` from ``get_status`` /
                ``poll_status`` (it carries ``metadata["task_id"]``), or a taskId.
            audio_id: the song's audio id; defaults to ``song.id``.

        Returns:
            ``{"aligned_words": [...], "hoot_cer": float | None, "raw": dict}``
            where each aligned word is ``{"word", "text", "start", "end",
            "line_end", "section", "success"}``: ``word`` is Suno's raw token
            (it may carry ``[Section]`` tags and newlines), ``text`` the token
            with those removed, ``line_end`` whether a lyric line ends there,
            ``section`` the label of a section starting at this word (else
            ``None``). Bare section tags are folded onto the next word.

        Raises:
            ValueError: the Song is not complete, carries no task_id, or Suno
                has no alignment for it yet.
            ``hoot_cer`` is Suno's character error rate for the alignment.
        """
        if isinstance(song_or_task_id, Song):
            song = song_or_task_id
            task_id = (song.metadata or {}).get("task_id") or (song.metadata or {}).get(
                "taskId"
            )
            audio_id = audio_id or song.id
            if song.status != "complete":
                raise ValueError(
                    f"Song {song.id!r} is {song.status!r}; timestamps exist only "
                    "for a complete song (poll_status first)."
                )
            if not task_id:
                raise ValueError(
                    "This Song carries no task_id; pass the taskId explicitly "
                    "(get it from adapter.tasks or the generate() result)."
                )
        else:
            task_id = song_or_task_id
        if not audio_id:
            raise ValueError("audio_id is required when passing a taskId")
        url = f"{self.base_url}/api/v1/generate/get-timestamped-lyrics"
        response = self.session.post(url, json={"taskId": task_id, "audioId": audio_id})
        response.raise_for_status()
        data = response.json()
        _check_api_error(data)
        record = data.get("data") or {}
        words, section = [], None
        for w in record.get("alignedWords") or []:
            raw = w.get("word", "")
            tags = re.findall(r"\[([^\]]*)\]", raw)
            if tags:
                section = tags[-1].strip()
            text = " ".join(re.sub(r"\[[^\]]*\]", " ", raw).split())
            if not text:  # a bare section tag: carried onto the next word
                continue
            words.append(
                {
                    "word": raw,
                    "text": text,
                    "start": w.get("startS"),
                    "end": w.get("endS"),
                    "line_end": raw.rstrip(" ").endswith("\n"),
                    "section": section,
                    "success": w.get("success"),
                }
            )
            section = None
        if not words:
            raise ValueError(
                f"Suno returned no aligned words for taskId={task_id}, "
                f"audioId={audio_id} (not finished, or not aligned yet)."
            )
        return {
            "aligned_words": words,
            "hoot_cer": record.get("hootCer"),
            "raw": record,
        }

    def fetch_audio(self, song: Song) -> Song:
        """Download the audio bytes for a Song that has an audio_url.

        Args:
            song: A Song object with a populated audio_url.

        Returns:
            A new Song with audio_bytes populated.
        """
        url = song.audio_url
        if not url:
            raise ValueError(
                f"Song {song.id!r} has no audio_url. "
                "Check status with get_status() first."
            )
        response = self.session.get(url)
        response.raise_for_status()
        return Song(
            id=song.id,
            title=song.title,
            audio=AudioResult(
                audio_bytes=response.content,
                audio_url=url,
                format=song.audio.format or "mp3",
                duration_seconds=song.audio.duration_seconds,
                sample_rate=song.audio.sample_rate,
            ),
            platform=song.platform,
            status=song.status,
            metadata=song.metadata,
        )

    def _poll_for_songs(
        self,
        task_id: str,
        *,
        title: str = "",
        poll_interval: float = 5.0,
        timeout: float = 300.0,
    ) -> list[Song]:
        """Poll get_status until completion or timeout."""
        start = time.time()
        while time.time() - start < timeout:
            songs = self.get_status(task_id)
            if all(s.status == "complete" for s in songs):
                return songs
            time.sleep(poll_interval)
        raise TimeoutError(
            f"sunoapi generation did not complete within {timeout}s (taskId={task_id})"
        )

    def _parse_songs(self, data, *, title: str = "") -> list[Song]:
        """Parse Song objects from an API response."""
        songs = []
        items = data if isinstance(data, list) else data.get("data", [data])
        if isinstance(items, dict):
            items = [items]
        for item in items:
            if not isinstance(item, dict):
                continue
            audio_url = item.get("audio_url", item.get("audioUrl", ""))
            songs.append(
                Song(
                    id=item.get("id", ""),
                    title=item.get("title", title),
                    audio=AudioResult(
                        audio_url=audio_url,
                        format="mp3",
                    ),
                    platform="sunoapi",
                    status="complete" if audio_url else "pending",
                    metadata=item,
                )
            )
        return songs
