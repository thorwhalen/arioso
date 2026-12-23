"""Suno adapter via sunoapi.org REST API."""

import re
import functools
import os
from collections.abc import Mapping
import warnings
import time
import uuid
from pathlib import Path

from arioso._util import LATE_TAKE_GRACE_S, reads_until
from arioso.base import AudioResult, CatalogMatchError, Song
from arioso.platforms._base_adapter import BaseRestAdapter
from arioso.platforms.sunoapi.config import PLATFORM_CONFIG

# Model versions accepted by sunoapi.org (2026-10: the V6 family is current; the rest still
# accepted but deprecated).
SUNO_MODELS = (
    "V6",
    "V6_WILD",
    "V6_MINI",
    "V6_1",
    "V6_1_WILD",
    "V5_5",
    "V5",
    "V4_5PLUS",
    "V4_5ALL",
    "V4_5",
    "V4",
)
# Models that honour an exact ``duration`` (10-360 s).
SUNO_DURATION_MODELS = ("V6", "V6_WILD", "V6_MINI", "V6_1", "V6_1_WILD", "V5_5")
# The ranges are the config's (what param_schema reports), not restated here.
SUNO_DURATION_RANGE = (
    PLATFORM_CONFIG["param_map"]["duration"]["minimum"],
    PLATFORM_CONFIG["param_map"]["duration"]["maximum"],
)
#: Longest lyrics the V6 family takes (docs.sunoapi.org, 2026-12).
SUNO_V6_MAX_LYRICS = 5000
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
    "GENERATE_WAV_FAILED",
    "GENERATE_LYRICS_FAILED",
    "GENERATE_COVER_FAILED",
    "GENERATE_MP4_FAILED",
    "GENERATE_MIDI_FAILED",
    "GENERATE_VOICE_FAILED",
}
_PARTIAL_STATUSES = {"GENERATING", "TEXT_SUCCESS", "FIRST_SUCCESS"}
#: The statuses that end a task for good. Not ``CALLBACK_EXCEPTION``: only the
#: delivery of the result failed.
_FINAL_ERROR_STATUSES = _ERROR_STATUSES - {"CALLBACK_EXCEPTION"}

#: Seconds one status read may take: a stalled connection must not hold a wait past
#: its limit (the wait asks again).
STATUS_READ_TIMEOUT_S = 30.0

#: How many takes a generation makes, and the operations that make another number.
DFLT_TAKES = 2
TAKES_OF = {"replace_section": 1}


#: The models ``/api/v1/generate/replace-section`` takes for an upload (the docs, 2026-12).
REPLACE_SECTION_MODELS = (
    "V6",
    "V6_WILD",
    "V6_MINI",
    "V6_1",
    "V6_1_WILD",
    "V5_5",
    "V5",
    "V4_5PLUS",
    "V4_5ALL",
    "V4_5",
    "V4",
)

#: The cover record's numeric ``successFlag`` in the task store's words (0 arrives as unset).
_COVER_STATUSES = {"1": "SUCCESS", "2": "PENDING", "3": "GENERATE_COVER_FAILED"}

#: The models ``/api/v1/generate/speech`` takes.
SPEECH_MODELS = ("V6_MINI", "V6", "V6_WILD", "V6_1", "V6_1_WILD")

#: The MIDI record's numeric ``successFlag`` in the task store's words.
_MIDI_STATUSES = {
    "1": "SUCCESS",
    "2": "CREATE_TASK_FAILED",
    "3": "GENERATE_MIDI_FAILED",
}

#: Voice task ``status`` words in the task store's words. ``wait_validating`` means
#: the phrase is ready (for the phrase) but the voice is not (for the voice).
_VOICE_STATUSES = {
    "wait_processing": "PENDING",
    "processing_validate": "PENDING",
    "wait_validating": "PENDING",
    "success": "SUCCESS",
    "processing_validate_fail": "GENERATE_VOICE_FAILED",
    "fail": "GENERATE_VOICE_FAILED",
}
_PHRASE_STATUSES = {**_VOICE_STATUSES, "wait_validating": "SUCCESS"}

#: The languages ``/api/v1/voice/validate`` takes.
VOICE_LANGUAGES = ("en", "zh", "es", "fr", "pt", "de", "ja", "ko", "hi", "ru")

#: What ``/api/v1/voice/generate`` takes as ``singerSkillLevel``.
VOICE_SKILLS = ("beginner", "intermediate", "advanced", "professional")

#: The keys ``/api/v1/generate/sounds`` takes.
SOUND_KEYS = ("Any",) + tuple(
    f"{note}{mode}"
    for mode in ("m", "")
    for note in ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
)

#: ``personaModel``: ``style_persona`` for a :meth:`Adapter.persona` id (Suno's
#: default), ``voice_persona`` for a :meth:`Adapter.voice` id.
PERSONA_MODELS = ("style_persona", "voice_persona")
#: The model versions on which ``personaModel`` may be sent.
PERSONA_MODEL_VERSIONS = ("V5", "V5_5", "V6", "V6_MINI", "V6_WILD", "V6_1", "V6_1_WILD")

#: The models ``/api/v1/generate/mashup`` takes (the live docs, 2026-12).
MASHUP_MODELS = ("V4", "V4_5", "V4_5PLUS", "V4_5ALL", "V5")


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
    try:
        return ref.as_path(), ref
    except Exception:  # the caller never gets ``ref``, so clean up here
        ref.cleanup()
        raise


#: Suno's named stem URL fields -> arioso's stem names (arioso.separation.STEM_NAMES).
_SUNO_STEM_FIELDS = {
    "vocalUrl": "vocals",
    "instrumentalUrl": "instrumental",
    "backingVocalsUrl": "backing_vocals",
    "drumsUrl": "drums",
    "bassUrl": "bass",
    "guitarUrl": "guitar",
    "keyboardUrl": "keyboard",
    "percussionUrl": "percussion",
    "stringsUrl": "strings",
    "synthUrl": "synth",
    "fxUrl": "fx",
    "brassUrl": "brass",
    "woodwindsUrl": "woodwinds",
}


#: Suno's stem group labels (``originData[].stem_type_group_name``, snake-cased) that
#: differ from arioso's stem names.
_SUNO_LABEL_ALIASES = {
    "vocal": "vocals",
    "lead_vocal": "vocals",
    "backing_vocal": "backing_vocals",
    "fx_other": "fx",
    "keyboards": "keyboard",
    "drum": "drums",
}


def _stem_key(label: str) -> str:
    """arioso's stem name for a Suno group label.

    >>> _stem_key("FX/Other"), _stem_key("Backing Vocals"), _stem_key("Drum Kit")
    ('fx', 'backing_vocals', 'drum_kit')
    """
    key = _snake(label)
    return _SUNO_LABEL_ALIASES.get(key, key)


def _snake(label: str) -> str:
    """A provider's stem label as an arioso stem key.

    >>> _snake("Backing Vocals"), _snake("Hi-Hat"), _snake("808")
    ('backing_vocals', 'hi_hat', '808')
    """
    return re.sub(r"[^0-9a-z]+", "_", label.lower()).strip("_")


def _separation_type(spec: dict, stems, stem_name) -> tuple[str, tuple | None, list]:
    """``(suno type, stem names to keep or None for all, notes)`` for a separate request.

    >>> from arioso.platforms.sunoapi.config import PLATFORM_CONFIG as c
    >>> _separation_type(c["separate"], "vocals", None)
    ('separate_vocal', ('vocals', 'instrumental'), [])
    >>> _separation_type(c["separate"], ["drums"], None)[:2]
    ('split_stem', ('drums',))
    >>> _separation_type(c["separate"], None, "Piano")
    ('split_stem_advanced', None, [])
    """
    from arioso.separation import stem_request

    kind, names = stem_request(stems)
    if stem_name is not None:
        if stems is not None:
            raise ValueError("Pass stem_name= or stems=, not both")
        if stem_name not in spec["stem_names"]:
            raise ValueError(
                f"Suno has no stem {stem_name!r}; its names: {spec['stem_names']}"
            )
        return "split_stem_advanced", None, []
    if kind == "all":
        return spec["types"]["all"], None, []
    for suno_type, offered in spec["stems"].items():  # cheapest first
        if set(names) <= set(offered):
            return suno_type, names, []
    every = sorted({n for offered in spec["stems"].values() for n in offered})
    raise ValueError(
        f"Suno cannot give {[n for n in names if n not in every] or list(names)} "
        f"together in one call; it gives: {spec['stems']}"
    )


def _stems_from_separation(response: dict) -> tuple[dict, dict]:
    """``({name: AudioResult}, {name: Suno audio id})`` from a separation record's response.

    The named URL fields come first; ``originData`` adds each stem's audio id (matched by
    URL, else by its label) and any stem with no named field (``split_stem_advanced``),
    keyed by its label; a label seen twice gets ``_2``, ``_3`` (no stem is lost).

    >>> found, ids = _stems_from_separation({
    ...     "originUrl": "o", "vocalUrl": "v", "instrumentalUrl": "i", "drumsUrl": None,
    ...     "originData": [{"id": "a1", "audio_url": "v", "stem_type_group_name": "Vocals"},
    ...                    {"id": "a2", "audio_url": "p", "stem_type_group_name": "Piano",
    ...                     "duration": 3.5}]})
    >>> {n: a.audio_url for n, a in found.items()}, ids
    ({'vocals': 'v', 'instrumental': 'i', 'piano': 'p'}, {'vocals': 'a1', 'piano': 'a2'})
    """
    found = {
        name: AudioResult(audio_url=response[field], format="mp3")
        for field, name in _SUNO_STEM_FIELDS.items()
        if response.get(field)
    }
    by_url = {audio.audio_url: name for name, audio in found.items()}
    ids = {}
    for item in response.get("originData") or []:
        url = item.get("audio_url")
        if not url or url == response.get("originUrl"):
            continue
        name = by_url.get(url)
        if name is None:
            label = _stem_key(item.get("stem_type_group_name") or "stem")
            if label in found and label not in ids:  # a named field, another URL
                name = label
            else:
                name, n = label, 1
                while name in found:
                    n += 1
                    name = f"{label}_{n}"
                found[name] = AudioResult(audio_url=url, format="mp3")
        found[name].duration_seconds = item.get("duration") or 0.0
        if item.get("id"):
            ids[name] = item["id"]
    return found, ids


def _weights(**weights) -> dict:
    """The 0-1 weights that were given (``None`` = not set; 0 is a value), validated.

    >>> _weights(audio_weight=0, style_weight=None, weirdness=0.456)
    {'audioWeight': 0, 'weirdnessConstraint': 0.46}
    """
    native = {
        "audio_weight": "audioWeight",
        "style_weight": "styleWeight",
        "weirdness": "weirdnessConstraint",
    }
    out = {}
    for name, value in weights.items():
        if value is None:
            continue
        if not 0 <= value <= 1:
            raise ValueError(f"sunoapi: {name} must be 0-1, got {value}")
        out[native[name]] = round(value, 2)
    return out


def _clip_ids(response) -> set:
    """The audio ids in a stored record-info response (either nesting).

    >>> sorted(_clip_ids({"response": {"sunoData": [{"id": "a"}, {"id": "b"}]}}))
    ['a', 'b']
    """
    if not isinstance(response, dict):
        return set()
    items = response.get("sunoData") or (response.get("response") or {}).get("sunoData")
    return {item.get("id") for item in items or () if isinstance(item, dict)}


def _persona_fields(
    persona_id: str, persona_model: str, *, model: str, new_song: bool = False
) -> dict:
    """The ``personaId``/``personaModel`` fields, refusing what Suno would not take."""
    if not persona_id:
        if persona_model:
            raise ValueError("sunoapi: persona_model needs a persona_id")
        return {}
    if not persona_model:
        return {"personaId": persona_id}
    if persona_model not in PERSONA_MODELS:
        raise ValueError(f"sunoapi: persona_model is one of {PERSONA_MODELS}")
    # the docs limit style_persona to these versions only on /generate
    limited = new_song or persona_model == "voice_persona"
    if limited and model not in PERSONA_MODEL_VERSIONS:
        raise ValueError(
            f"sunoapi: persona_model works with {PERSONA_MODEL_VERSIONS}, not {model!r}"
        )
    return {"personaId": persona_id, "personaModel": persona_model}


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
        if not lo <= variety <= hi or variety != int(variety):
            raise ValueError(
                f"sunoapi: variety must be a whole number {lo}-{hi}, got {variety}"
            )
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


def _is_permanent(error: Exception) -> bool:
    """Whether asking again cannot help: a refused key or an unknown address.

    >>> _is_permanent(RuntimeError("sunoapi error (code 401): no")), _is_permanent(OSError())
    (True, False)
    """
    status = getattr(getattr(error, "response", None), "status_code", None)
    codes = (401, 403, 404)
    return status in codes or any(f"(code {c})" in str(error) for c in codes)


def _progress(status: str, *, takes: int = DFLT_TAKES) -> dict:
    """What a song says about its task: ``takes_pending`` while more may come, and
    ``takes_in_doubt`` when delivery failed with fewer ``takes`` than are usually made.

    >>> _progress("FIRST_SUCCESS"), _progress("SUCCESS")
    ({'task_status': 'FIRST_SUCCESS', 'takes_pending': True}, {'task_status': 'SUCCESS'})
    """
    pending = {"takes_pending": True} if status in _PARTIAL_STATUSES else {}
    if status == "CALLBACK_EXCEPTION" and takes < DFLT_TAKES:
        pending = {"takes_in_doubt": True}
    return {"task_status": status, **pending}


class _TaskFailed(RuntimeError):
    """The provider's final answer: polling again cannot change it."""


def _check_task_id(task_id) -> None:
    """Refuse anything but a task id (e.g. the whole answer of ``voice_phrase``)."""
    if not task_id or not isinstance(task_id, str):
        raise ValueError(f"sunoapi: needs a voice task id, not {task_id!r}"[:200])


def _raise_if_failed(flag: str, record: dict, task_id: str, *, what: str) -> None:
    """Raise on a final failure status (``CREATE_TASK_FAILED``, ``..._FAILED``, ...).

    ``CALLBACK_EXCEPTION`` is not one: arioso's callback URL is a placeholder, so a
    delivery failure says nothing about the result, which may still arrive.
    """
    if flag != "CALLBACK_EXCEPTION" and (
        flag in _ERROR_STATUSES or flag.endswith(("_FAILED", "_ERROR"))
    ):
        code, reason = record.get("errorCode"), record.get("errorMessage") or ""
        raise _TaskFailed(
            f"sunoapi {what} failed (status={flag}) [{code}] {reason}: taskId={task_id}"
        )


def _with_numeric_times(midi: dict) -> dict:
    """``midi`` with note ``start``/``end`` as numbers (Suno may send strings)."""

    def note(n: dict) -> dict:
        return {
            **n,
            **{k: float(n[k]) for k in ("start", "end") if n.get(k) is not None},
        }

    return {
        **midi,
        "instruments": [
            {**i, "notes": [note(n) for n in i.get("notes") or []]}
            for i in midi.get("instruments") or []
        ],
    }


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

    def clip_model(self, clip, *, task_id: str | None = None) -> str | None:
        """The model that made a Suno clip, from the local task store; ``None`` if the
        clip's generation is not recorded on this machine.

        Extending a clip must use its model (Suno's rule), so a caller can check this
        first and choose another route (``upload_extend``) when it is ``None``.

        Args:
            clip: A complete sunoapi ``Song`` or its audio id.
            task_id: The generation's task id, when known (faster than the search).
        """
        if isinstance(clip, Song):
            task_id = task_id or (clip.metadata or {}).get("task_id")
            clip = clip.id
        return self._source_model(task_id, clip or "")

    def _source_model(self, task_id: str | None, clip: str = "") -> str | None:
        """The model a recorded generation used: by its task id, else by finding the
        task whose results hold ``clip`` (an audio id). ``None`` when not recorded here.
        """

        def model_of(record):
            return (record.get("request_params") or {}).get("model")

        if task_id:
            try:
                return model_of(self.tasks[task_id])
            except KeyError:
                return None
        if not clip:
            return None
        for tid in self.tasks:
            try:
                record = self.tasks[tid]
            except (KeyError, ValueError):
                continue
            if clip in _clip_ids(record.get("response")):
                return model_of(record)
        return None

    def _post(self, endpoint: str, payload: dict):
        """POST ``payload`` to ``endpoint``, refusing any field the endpoint does not
        document (the config's ``api.fields``): the API ignores unknown fields, so a
        misnamed one would be dropped without a word, and the call still billed.
        """
        documented = self.config["api"]["fields"].get(endpoint)
        if documented is None:
            raise ValueError(
                f"sunoapi: no documented fields for {endpoint!r} in the config"
            )
        unknown = sorted(set(payload) - set(documented))
        if unknown:
            raise ValueError(
                f"sunoapi: {endpoint} does not document {unknown}; refusing to send "
                "fields the API would ignore (check docs.sunoapi.org and the config's "
                "api.fields)"
            )
        return self.session.post(f"{self.base_url}{endpoint}", json=payload)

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
        audio_input_strength: float | None = None,
        duration: float = 0,
        style_weight: float | None = None,
        weirdness: float | None = None,
        variety: int | None = None,
        vocal_gender: str = "",
        persona_id: str = "",
        persona_model: str = "",
        wait_for_completion: bool = False,
        poll_interval: float = 5.0,
        timeout: float = 300.0,
        **kwargs,
    ) -> list[Song]:
        """Generate music via sunoapi.org.

        ``persona_id`` (with ``genre``, ``title`` or ``lyrics``) sings with a
        :meth:`persona`, or with a :meth:`voice` when ``persona_model`` is
        ``"voice_persona"``; :meth:`extend` and the uploads take both too.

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
            continue_from: A Suno clip to extend (its audio id, or a complete Suno
                ``Song``): the call goes to :meth:`extend` (Suno's extend endpoint).
            continue_at: Where in that clip the extension starts, in seconds.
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
                0-1 (``audioWeight``); ``None`` leaves it to the API, and 0 is sent.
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
        if misspelt := sorted({"personaId", "personaModel"} & set(kwargs)):
            raise ValueError(
                f"sunoapi: {', '.join(misspelt)}: pass persona_id / persona_model"
            )
        source_model = model  # extend reads the source's model when none is given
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
                    style_weight=style_weight,
                    weirdness=weirdness,
                    vocal_gender=vocal_gender,
                    duration=duration,
                    variety=variety,
                    persona_id=persona_id,
                    persona_model=persona_model,
                    wait_for_completion=wait_for_completion,
                    poll_interval=poll_interval,
                    timeout=timeout,
                )
            finally:
                if ref is not None:
                    ref.cleanup()

        if continue_from:
            return self.extend(
                continue_from,
                continue_at=continue_at or None,
                prompt=prompt,
                genre=genre,
                lyrics=lyrics,
                title=title,
                instrumental=instrumental,
                model=source_model,
                negative_prompt=negative_prompt,
                audio_weight=audio_input_strength,
                style_weight=style_weight,
                weirdness=weirdness,
                variety=variety,
                vocal_gender=vocal_gender,
                duration=duration,
                callback_url=callback_url,
                persona_id=persona_id,
                persona_model=persona_model,
                wait_for_completion=wait_for_completion,
                poll_interval=poll_interval,
                timeout=timeout,
            )
        if continue_at:
            raise ValueError(
                "sunoapi: continue_at needs continue_from (the clip to extend)"
            )

        if persona_id and not custom_mode:
            raise ValueError(
                "sunoapi: a persona needs custom mode: give genre, title or lyrics"
            )
        persona = _persona_fields(persona_id, persona_model, model=model, new_song=True)
        payload = {
            **persona,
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

        endpoint = "/api/v1/generate"
        response = self._post(endpoint, payload)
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
            return self.wait_for_songs(
                task_id,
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

    def extend(
        self,
        clip,
        *,
        continue_at: float | None = None,
        prompt: str = "",
        genre: str = "",
        lyrics: str = "",
        title: str = "",
        instrumental: bool = False,
        model: str | None = None,
        negative_prompt: str = "",
        audio_weight: float | None = None,
        style_weight: float | None = None,
        weirdness: float | None = None,
        variety: int | None = None,
        vocal_gender: str | None = None,
        duration: float | None = None,
        task_id: str | None = None,
        callback_url: str | None = None,
        persona_id: str = "",
        persona_model: str = "",
        wait_for_completion: bool = False,
        poll_interval: float = 5.0,
        timeout: float = 300.0,
    ) -> list[Song]:
        """Continue a Suno clip (``POST /api/v1/generate/extend``); billed like a generation.

        Args:
            clip: The clip's audio id, or a complete Suno ``Song`` (its id, and the
                generation's task id from its metadata).
            continue_at: Where the extension starts, in seconds (inside the clip);
                ``None`` lets Suno decide.
            prompt: A description, used as the style when ``genre`` is empty (never
                sung: the endpoint's ``prompt`` field is lyrics).
            genre: The style (``style``).
            lyrics: Lyrics for the extension (not sent with ``instrumental``).
            model: Must match the model that made the clip (the docs' rule). ``None``
                reads it from the local task record of the clip's generation, and
                raises when that is unknown rather than guessing.
            audio_weight: How closely the extension keeps to the clip, 0-1
                (``audioWeight``).
            task_id: The task that made the clip (default: from a ``Song``'s metadata).
            duration: Refused: the endpoint takes no duration.

        Returns:
            Pending Songs (or complete ones with ``wait_for_completion``).
        """
        if duration:
            raise ValueError("sunoapi: the extend endpoint takes no duration")
        if continue_at is not None and continue_at <= 0:
            raise ValueError(f"sunoapi: continue_at must be > 0 s, got {continue_at}")
        if instrumental and vocal_gender:
            raise ValueError(
                "sunoapi: vocal_gender cannot go with an instrumental extension"
            )
        if audio_weight is not None and not 0 <= audio_weight <= 1:
            raise ValueError(f"sunoapi: audio_weight must be 0-1, got {audio_weight}")
        if isinstance(clip, Song):
            meta_task = (clip.metadata or {}).get("task_id")
            if not (
                clip.platform == "sunoapi"
                and clip.status == "complete"
                and meta_task
                and clip.id
                and clip.id != meta_task
            ):
                raise ValueError(
                    "sunoapi: extend needs a finished Suno clip (a complete sunoapi Song "
                    f"from polling, or its audio id); got status={clip.status!r}, "
                    f"platform={clip.platform!r}, id={clip.id!r}"
                )
            task_id = task_id or meta_task
            clip = clip.id
        if not clip or not isinstance(clip, str):
            raise ValueError(f"sunoapi: extend needs a clip's audio id, got {clip!r}")
        if task_id and clip == task_id:
            raise ValueError(f"sunoapi: {clip!r} is a task id, not a clip's audio id")
        model = model or self._source_model(task_id, clip)
        if not model:
            raise ValueError(
                "sunoapi: extend needs model= matching the clip's model (Suno's rule), "
                "and no local record of the clip's generation gives it"
            )
        payload = {
            **_persona_fields(persona_id, persona_model, model=model),
            "audioId": clip,
            "model": model,
            "instrumental": instrumental,
            "callBackUrl": callback_url or SUNO_DEFAULT_CALLBACK_URL,
        }
        if task_id:
            payload["taskId"] = task_id
        if continue_at:
            payload["continueAt"] = continue_at
        payload.update(
            _optional_text(
                style=genre or prompt,
                title=title,
                lyrics=lyrics,
                instrumental=instrumental,
            )
        )
        if negative_prompt:
            payload["negativeTags"] = negative_prompt
        if audio_weight is not None:
            payload["audioWeight"] = round(audio_weight, 2)
        payload.update(
            _custom_controls(
                True,
                model,
                duration=None,
                style_weight=style_weight,
                weirdness=weirdness,
                variety=variety,
                vocal_gender=vocal_gender,
            )
        )
        endpoint = "/api/v1/generate/extend"
        response = self._post(endpoint, payload)
        response.raise_for_status()
        data = response.json()
        _check_api_error(data)
        new_task = ((data.get("data") or {}) if isinstance(data, dict) else {}).get(
            "taskId"
        )
        if not new_task:
            raise RuntimeError(f"sunoapi returned no extend taskId: {data!r}"[:300])
        self._record_task(
            new_task, operation="extend", request_params=payload, response=data
        )
        if wait_for_completion:
            return self.wait_for_songs(
                new_task, poll_interval=poll_interval, timeout=timeout
            )
        return [
            Song(
                id=new_task,
                title=title,
                audio=AudioResult(format="mp3"),
                platform="sunoapi",
                status="pending",
                metadata=data,
            )
        ]

    def extend_audio(
        self,
        audio,
        *,
        seconds: float | None = None,
        prompt: str = "",
        wait_for_completion: bool = True,
        **options,
    ) -> list[Song]:
        """:func:`arioso.extend` on Suno. Billed.

        A Suno ``Song`` from a generation, or a clip's audio id, goes to :meth:`extend`;
        everything else (a file, URL, bytes, waveform, another platform's ``Song``) is
        uploaded to :meth:`upload_extend`. ``prompt``, ``style`` and ``genre`` are one
        thing here, the style (Suno's own ``prompt`` is lyrics: pass ``lyrics``), so give
        one of them.
        """
        if seconds is not None:
            raise ValueError(
                "sunoapi: extend takes no length (Suno chooses it); leave seconds out"
            )
        styles = [
            value
            for value in (prompt, options.pop("style", ""), options.pop("genre", ""))
            if value
        ]
        if len(styles) > 1:
            raise ValueError(
                f"sunoapi: give one of prompt, style or genre, not {styles}"
            )
        style = styles[0] if styles else ""
        continue_at = options.get("continue_at")
        if continue_at is not None and continue_at <= 0:
            raise ValueError(f"sunoapi: continue_at must be > 0 s, got {continue_at}")
        options["wait_for_completion"] = wait_for_completion

        if isinstance(audio, os.PathLike):  # a path is never a clip id
            audio = os.fspath(audio)
            if not os.path.isfile(audio):
                raise FileNotFoundError(f"sunoapi: no such audio file: {audio!r}")
        meta = (audio.metadata or {}) if isinstance(audio, Song) else {}
        is_clip = (  # a stem's task_id is the separation's: its audio is uploaded
            isinstance(audio, Song)
            and audio.platform == "sunoapi"
            and "stem" not in meta
            and bool(meta.get("task_id") or audio.status != "complete")
        )
        if isinstance(audio, str) and not audio.startswith(("http://", "https://")):
            if not os.path.isfile(audio):
                if os.sep in audio or "." in audio:
                    raise FileNotFoundError(f"sunoapi: no such audio file: {audio!r}")
                is_clip = True
        if is_clip:
            return self.extend(audio, genre=style, **options)

        source, ref = _cover_source(audio)
        try:
            if ref is not None and not os.path.getsize(source):
                raise ValueError("sunoapi: the audio to extend is empty")
            return self.upload_extend(str(source), style=style, **options)
        finally:
            if ref is not None:
                ref.cleanup()

    def boost_style(self, content: str) -> str:
        """Suno's expansion of a brief style description (``/api/v1/style/generate``).

        Answered at once, with no task to poll. Billed by Suno.

        Args:
            content: The style to enhance, e.g. ``"Pop, Mysterious"``.

        Returns:
            The richer description, ready to pass as ``genre``/``style``.
        """
        if not content or not content.strip():
            raise ValueError("sunoapi: boost_style needs a style description")
        response = self._post("/api/v1/style/generate", {"content": content})
        response.raise_for_status()
        data = response.json()
        _check_api_error(data)
        answer = data.get("data") or {}
        if not answer.get("result"):
            raise RuntimeError(
                "sunoapi: boost_style returned no result: "
                f"{answer.get('errorMessage') or data!r}"[:300]
            )
        return answer["result"]

    def mashup(
        self,
        audio_sources,
        *,
        prompt: str = "",
        style: str = "",
        title: str = "",
        instrumental: bool = False,
        model: str = "V5",
        vocal_gender: str = "",
        audio_weight: float | None = None,
        style_weight: float | None = None,
        weirdness: float | None = None,
        callback_url: str = "",
        wait_for_completion: bool = False,
        poll_interval: float = 5.0,
        timeout: float = 300.0,
    ) -> list[Song]:
        """Blend two recordings into a new track (``/api/v1/generate/mashup``). Billed.

        Args:
            audio_sources: Exactly two, each a file path, URL, bytes,
                ``(array, sample_rate)``, ``Song`` or ``AudioResult`` (what is not a URL
                is uploaded).
            prompt: What to make (lyrics too: in custom mode Suno sings it).
            style, title: Give both for custom mode, or neither and a ``prompt``.
            instrumental: No vocals.
            model: One of :data:`MASHUP_MODELS`.
            vocal_gender, style_weight, weirdness: Custom mode only.
            audio_weight: How much the two recordings count, 0-1.
            wait_for_completion: Poll until the songs are ready.

        Returns:
            The songs (pending unless ``wait_for_completion``).
        """
        if isinstance(audio_sources, (str, bytes)) or len(audio_sources) != 2:
            raise ValueError("sunoapi: mashup takes exactly two audio sources")
        if model not in MASHUP_MODELS:
            raise ValueError(
                f"sunoapi: mashup needs one of {MASHUP_MODELS}, not {model!r}"
            )
        prompt, style, title = prompt.strip(), style.strip(), title.strip()
        custom = bool(style or title)
        if custom and not (style and title):
            raise ValueError("sunoapi: mashup's custom mode needs both style and title")
        if not prompt and not (custom and instrumental):
            raise ValueError(
                "sunoapi: mashup needs a prompt (or style, title and instrumental)"
            )
        controls = _custom_controls(
            custom,
            model,
            style_weight=style_weight,
            weirdness=weirdness,
            vocal_gender=vocal_gender,
        )
        weights = _weights(audio_weight=audio_weight)

        refs = []
        try:
            urls = []
            for source in audio_sources:  # both are checked before either is uploaded
                path, ref = _cover_source(source)
                refs.append(ref)
                path = str(path)
                if not path.startswith(("http://", "https://")) and not (
                    os.path.isfile(path) and os.path.getsize(path)
                ):
                    raise ValueError(f"sunoapi: no audio at {path!r}")
                urls.append(path)
            payload = {
                "uploadUrlList": [self._upload_url(url) for url in urls],
                "customMode": custom,
                "instrumental": instrumental,
                "model": model,
                "callBackUrl": callback_url or SUNO_DEFAULT_CALLBACK_URL,
                **{
                    k: v
                    for k, v in (("prompt", prompt), ("style", style), ("title", title))
                    if v
                },
                **controls,
                **weights,
            }
            task_id = self._submit(
                "/api/v1/generate/mashup", payload, operation="mashup"
            )
        finally:
            for ref in refs:
                if ref is not None:
                    ref.cleanup()
        if wait_for_completion:
            return self.wait_for_songs(
                task_id, poll_interval=poll_interval, timeout=timeout
            )
        return [
            Song(
                id=task_id,
                title=title,
                audio=AudioResult(format="mp3"),
                platform="sunoapi",
                status="pending",
                metadata={"task_id": task_id},
            )
        ]

    def replace_section(
        self,
        audio,
        *,
        start: float,
        end: float,
        lyrics: str,
        full_lyrics: str,
        style: str = "",
        title: str = "",
        task_id: str = "",
        model: str = "V6",
        negative_prompt: str = "",
        vocal_gender: str = "",
        style_weight: float | None = None,
        weirdness: float | None = None,
        audio_weight: float | None = None,
        callback_url: str = "",
        wait_for_completion: bool = True,
        poll_interval: float = 5.0,
        timeout: float = 600.0,
    ) -> list[Song]:
        """Regenerate the part of a song between ``start`` and ``end`` seconds
        (``/api/v1/generate/replace-section``). Billed by Suno.

        Args:
            audio: A Suno ``Song`` from a generation (its own track is edited), a clip's
                audio id together with ``task_id``, or any recording (a path, URL, bytes,
                ``(array, sample_rate)``), which is uploaded.
            start, end: The segment, in seconds: at least 10 s, and at most half of
                the song (checked here when its duration is known).
            lyrics: The words of the new segment.
            full_lyrics: The words of the whole song after the change.
            style, title: Suno requires both; a Suno ``Song``'s own are used if omitted.
            task_id: The generation task of a clip given by its audio id.
            model: Used for an uploaded recording only; a Suno track keeps its own.

        Returns:
            The new takes (complete unless ``wait_for_completion=False``).
        """
        start, end = round(start, 2), round(end, 2)  # what is sent is what is checked
        if not (0 <= start < end) or round(end - start, 2) < 10:
            raise ValueError(
                f"sunoapi: replace at least 10 s with 0 <= start < end, got {start}-{end}"
            )
        is_song = isinstance(audio, Song) and audio.platform == "sunoapi"
        meta = (audio.metadata or {}) if is_song else {}
        clip = ""
        if is_song and "stem" not in meta and meta.get("task_id"):
            if audio.status != "complete":
                raise ValueError("sunoapi: wait for the song to be complete first")
            task_id, clip = meta["task_id"], audio.id
        elif task_id:
            if not isinstance(audio, str) or audio.startswith(("http://", "https://")):
                raise ValueError("sunoapi: with task_id, give the clip's audio id")
            if (
                audio == task_id
                or os.path.isfile(audio)
                or os.sep in audio
                or "." in audio
            ):
                raise ValueError(f"sunoapi: {audio!r} is not a clip's audio id")
            clip = audio
        if not clip and model not in REPLACE_SECTION_MODELS:
            raise ValueError(f"sunoapi: model must be one of {REPLACE_SECTION_MODELS}")
        duration = meta.get("duration")
        if duration and end > duration + 1:  # a second of slack for rounding
            raise ValueError(f"sunoapi: the song ends at {duration:.0f} s, not {end}")
        if duration and end - start > duration / 2:
            raise ValueError(
                f"sunoapi: at most half of the song ({duration / 2:.0f} s) can be replaced"
            )
        style = (style or meta.get("tags") or "").strip()
        title = (title or (audio.title if is_song else "") or "").strip()
        required = dict(
            lyrics=lyrics, full_lyrics=full_lyrics, style=style, title=title
        )
        if missing := [k for k, v in required.items() if not (v or "").strip()]:
            raise ValueError(f"sunoapi: replace_section needs {', '.join(missing)}")

        payload = {
            "prompt": lyrics,
            "tags": style,
            "title": title,
            "fullLyrics": full_lyrics,
            "infillStartS": round(start, 2),
            "infillEndS": round(end, 2),
            "callBackUrl": callback_url or SUNO_DEFAULT_CALLBACK_URL,
            **({"negativeTags": negative_prompt} if negative_prompt else {}),
            **_custom_controls(
                True,
                model,
                style_weight=style_weight,
                weirdness=weirdness,
                vocal_gender=vocal_gender,
            ),
            **_weights(audio_weight=audio_weight),
        }
        ref = None
        try:
            if clip:
                payload.update(taskId=task_id, audioId=clip)
            else:
                path, ref = _cover_source(audio)
                if ref is not None and not os.path.getsize(path):
                    raise ValueError("sunoapi: the audio to edit is empty")
                payload.update(uploadUrl=self._upload_url(path), model=model)
            new_task = self._submit(
                "/api/v1/generate/replace-section", payload, operation="replace_section"
            )
        finally:
            if ref is not None:
                ref.cleanup()
        if not wait_for_completion:
            return [
                Song(
                    id=new_task,
                    title=title,
                    audio=AudioResult(format="mp3"),
                    platform="sunoapi",
                    status="pending",
                    metadata={"task_id": new_task},
                )
            ]

        return self.wait_for_songs(
            new_task, poll_interval=poll_interval, timeout=timeout, takes=1
        )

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
        # unique, so two files of one name in one request never overwrite each other
        filename = f"{uuid.uuid4().hex[:8]}-{os.path.basename(file_path)}"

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
        audio_weight: float | None = None,
        style_weight: float | None = None,
        lyrics: str = "",
        weirdness: float | None = None,
        variety: int | None = None,
        vocal_gender: str | None = None,
        persona_id: str = "",
        persona_model: str = "",
        wait_for_completion: bool = False,
        poll_interval: float = 5.0,
        timeout: float = 300.0,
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
            audio_weight: How much the source audio influences output (0.0-1.0);
                ``None`` leaves it to the API, and 0 is sent as 0.
            style_weight: How much the style prompt influences output (0.0-1.0);
                ``None`` leaves it to the API.
            weirdness: How experimental the result is, 0-1 (``weirdnessConstraint``).
            variety: Variation between the two takes, 0-4.
            vocal_gender: 'm' or 'f' (not with ``instrumental``).
            wait_for_completion: If True, poll until audio is ready.
            poll_interval: Seconds between status checks (default 5).
            timeout: Max seconds to wait (default 300).

        Returns:
            List of Song objects.
        """.format(models=", ".join(SUNO_MODELS))
        model = model or SUNO_DEFAULT_MODEL
        callback_url = callback_url or SUNO_DEFAULT_CALLBACK_URL
        if instrumental and vocal_gender:
            raise ValueError(
                "sunoapi: vocal_gender cannot go with an instrumental extension"
            )
        controls = _custom_controls(
            True,
            model,
            weirdness=weirdness,
            variety=variety,
            vocal_gender=vocal_gender,
        )

        persona = _persona_fields(persona_id, persona_model, model=model)
        weights = _weights(audio_weight=audio_weight, style_weight=style_weight)
        upload_url = self._upload_url(audio_source)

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
        payload.update(weights)
        payload.update(controls)
        payload.update(persona)

        endpoint = "/api/v1/generate/upload-extend"
        response = self._post(endpoint, payload)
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
            return self.wait_for_songs(
                task_id,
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
        audio_weight: float | None = None,
        style_weight: float | None = None,
        weirdness: float | None = None,
        lyrics: str = "",
        vocal_gender: str = "",
        duration: float = 0,
        variety: int | None = None,
        persona_id: str = "",
        persona_model: str = "",
        wait_for_completion: bool = False,
        poll_interval: float = 5.0,
        timeout: float = 300.0,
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
            variety: Variation between the two takes, 0-4.
            instrumental: If True, generate without vocals.
            model: Suno model version ({models}).
            callback_url: Webhook URL. Defaults to SUNO_CALLBACK_URL env var.
            negative_prompt: Styles to exclude.
            audio_weight: How much the source audio influences output (0.0-1.0);
                ``None`` leaves it to the API, and 0 is sent as 0.
            style_weight: How much the style prompt influences output (0.0-1.0);
                ``None`` leaves it to the API.
            weirdness: Creative deviation limit (0.0-1.0).
            wait_for_completion: If True, poll until audio is ready.
            poll_interval: Seconds between status checks (default 5).
            timeout: Max seconds to wait (default 300).

        Returns:
            List of Song objects (typically 2 per call).
        """.format(models=", ".join(SUNO_MODELS))
        model = model or SUNO_DEFAULT_MODEL
        callback_url = callback_url or SUNO_DEFAULT_CALLBACK_URL

        persona = _persona_fields(persona_id, persona_model, model=model)
        weights = _weights(
            audio_weight=audio_weight,
            style_weight=style_weight,
            weirdness=weirdness,
        )
        custom = (
            {} if variety is None else _custom_controls(True, model, variety=variety)
        )
        upload_url = self._upload_url(audio_source)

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
        payload.update(weights)
        if vocal_gender:
            payload["vocalGender"] = vocal_gender
        if duration:
            payload["duration"] = duration
        payload.update(custom)

        payload.update(persona)

        endpoint = "/api/v1/generate/upload-cover"
        response = self._post(endpoint, payload)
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
            return self.wait_for_songs(
                task_id,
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

    def add_vocals(
        self,
        audio_source: str,
        *,
        style: str,
        title: str,
        negative_prompt: str,
        lyrics: str = "",
        model: str = "",
        vocal_gender: str = "",
        audio_weight: float | None = None,
        style_weight: float | None = None,
        weirdness: float | None = None,
        variety: int | None = None,
        callback_url: str = "",
        wait_for_completion: bool = False,
        poll_interval: float = 5.0,
        timeout: float = 300.0,
    ) -> list[Song]:
        """Sing over an instrumental recording (``/api/v1/generate/add-vocals``). Billed.

        Args:
            audio_source: Local file path or public URL of the instrumental.
            style: Music and vocal style (required by the API).
            title: Song title (required by the API).
            negative_prompt: Styles or vocal traits to avoid (required by the API).
            lyrics: What to sing. A description does not belong here: it is sung.
            model: Suno model version; the default model when empty.
            vocal_gender: ``"m"`` or ``"f"``.
            audio_weight: How closely to follow the source, 0-1.
            style_weight: How closely to follow ``style``, 0-1.
            weirdness: How experimental the result is, 0-1.
            variety: Variation between the takes, 0-4.
            callback_url: Webhook URL. Defaults to SUNO_CALLBACK_URL env var.
            wait_for_completion: If True, poll until the audio is ready.
            poll_interval: Seconds between status checks.
            timeout: Max seconds to wait.

        Returns:
            List of Song objects; with ``wait_for_completion=False`` one pending
            Song whose id is the task id (read it with :meth:`get_status`).
        """
        return self._generate_over_upload(
            "/api/v1/generate/add-vocals",
            audio_source,
            operation="add_vocals",
            required={
                "style": ("style", style),
                "title": ("title", title),
                "negative_prompt": ("negativeTags", negative_prompt),
            },
            lyrics=lyrics,
            model=model,
            vocal_gender=vocal_gender,
            audio_weight=audio_weight,
            style_weight=style_weight,
            weirdness=weirdness,
            variety=variety,
            callback_url=callback_url,
            wait_for_completion=wait_for_completion,
            poll_interval=poll_interval,
            timeout=timeout,
        )

    def add_instrumental(
        self,
        audio_source: str,
        *,
        style: str,
        title: str,
        negative_prompt: str,
        lyrics: str = "",
        model: str = "",
        vocal_gender: str = "",
        audio_weight: float | None = None,
        style_weight: float | None = None,
        weirdness: float | None = None,
        variety: int | None = None,
        callback_url: str = "",
        wait_for_completion: bool = False,
        poll_interval: float = 5.0,
        timeout: float = 300.0,
    ) -> list[Song]:
        """Put an accompaniment under a voice or melody recording
        (``/api/v1/generate/add-instrumental``). Billed.

        Takes the arguments of :meth:`add_vocals`; ``style`` describes the
        accompaniment (the API's ``tags``).
        """
        return self._generate_over_upload(
            "/api/v1/generate/add-instrumental",
            audio_source,
            operation="add_instrumental",
            required={
                "style": ("tags", style),
                "title": ("title", title),
                "negative_prompt": ("negativeTags", negative_prompt),
            },
            lyrics=lyrics,
            model=model,
            vocal_gender=vocal_gender,
            audio_weight=audio_weight,
            style_weight=style_weight,
            weirdness=weirdness,
            variety=variety,
            callback_url=callback_url,
            wait_for_completion=wait_for_completion,
            poll_interval=poll_interval,
            timeout=timeout,
        )

    def _generate_over_upload(
        self,
        endpoint: str,
        audio_source: str,
        *,
        operation: str,
        required: dict,
        lyrics: str,
        model: str,
        vocal_gender: str,
        audio_weight: float | None,
        style_weight: float | None,
        weirdness: float | None,
        variety: int | None,
        callback_url: str,
        wait_for_completion: bool,
        poll_interval: float,
        timeout: float,
    ) -> list[Song]:
        """Submit a generation built on an uploaded recording. ``required`` maps
        each required argument to ``(native field, value)``. Everything is checked
        before the file is uploaded and the billed request is sent.
        """
        missing = [name for name, (_, v) in required.items() if not (v or "").strip()]
        if missing:
            raise ValueError(f"sunoapi: {operation} needs {', '.join(missing)}")
        model = model or SUNO_DEFAULT_MODEL
        if model not in SUNO_MODELS:
            raise ValueError(
                f"sunoapi: model must be one of {SUNO_MODELS}, got {model!r}"
            )
        if model.startswith("V6") and len(lyrics or "") > SUNO_V6_MAX_LYRICS:
            raise ValueError(
                f"sunoapi: {model} takes at most {SUNO_V6_MAX_LYRICS} characters of "
                f"lyrics, got {len(lyrics)}"
            )
        payload = {native: value for native, value in required.values()}
        payload.update(
            _custom_controls(
                True,
                model,
                style_weight=style_weight,
                weirdness=weirdness,
                variety=variety,
                vocal_gender=vocal_gender,
            )
        )
        payload.update(_weights(audio_weight=audio_weight))
        if lyrics:
            payload["lyrics"] = lyrics
        payload["model"] = model
        payload["callBackUrl"] = callback_url or SUNO_DEFAULT_CALLBACK_URL
        payload["uploadUrl"] = self._upload_url(audio_source)

        task_id = self._submit(endpoint, payload, operation=operation)
        title = payload["title"]
        if wait_for_completion:
            return self.wait_for_songs(
                task_id, poll_interval=poll_interval, timeout=timeout
            )
        return [
            Song(
                id=task_id,
                title=title,
                audio=AudioResult(format="mp3"),
                platform="sunoapi",
                status="pending",
                metadata={"task_id": task_id},
            )
        ]

    def _upload_url(self, audio_source: str) -> str:
        """A public URL for ``audio_source``: itself, or the upload of a local file."""
        audio_source = str(audio_source)
        if os.path.isfile(audio_source):
            return self.upload_file(audio_source)
        if audio_source.startswith(("http://", "https://")):
            return audio_source
        raise ValueError(
            f"audio_source must be a local file path or a URL, got: {audio_source!r}"
        )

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

    # ------------------------------------------------------------------
    # Endpoints only Suno has: methods here, not facade verbs
    # ------------------------------------------------------------------

    def convert_to_wav(
        self,
        clip=None,
        *,
        task_id: str = "",
        audio_id: str = "",
        wait_for_completion: bool = True,
        poll_interval: float = 5.0,
        timeout: float = 600.0,
    ):
        """A WAV of a Suno track or stem (``/api/v1/wav/generate``; billed by Suno).

        Args:
            clip: A finished Suno :class:`Song`; else give ``task_id`` and ``audio_id``.
                For a separated stem: ``task_id=stems.id``,
                ``audio_id=stems.metadata["stem_ids"][name]``.
            wait_for_completion: Poll until the file is ready (default).

        Returns:
            An :class:`~arioso.base.AudioResult` with the WAV's URL (kept 15 days), or,
            when not waiting, the conversion's task id (read it with :meth:`get_wav`).
        """
        if clip is not None:
            task_id = task_id or (clip.metadata or {}).get("task_id", "")
            audio_id = audio_id or clip.id
        if not task_id or not audio_id or task_id == audio_id:
            raise ValueError(
                "convert_to_wav needs a finished Suno Song, or task_id and audio_id"
            )
        payload = {
            "taskId": task_id,
            "audioId": audio_id,
            "callBackUrl": SUNO_DEFAULT_CALLBACK_URL,
        }
        try:
            new_id = self._submit("/api/v1/wav/generate", payload, operation="wav")
        except RuntimeError as error:
            if "(code 409)" not in str(error):
                raise
            # already converted: read the conversion that was paid for
            new_id = self._stored_wav_task(task_id, audio_id)
            if not new_id:
                raise RuntimeError(
                    f"{error} (audioId={audio_id}): this track was converted before, "
                    "by a task not recorded on this machine"
                ) from error
        if not wait_for_completion:
            return new_id
        return self._wait(
            self.get_wav, new_id, poll_interval=poll_interval, timeout=timeout
        )

    def get_wav(self, task_id: str):
        """The WAV of conversion ``task_id`` (free): an ``AudioResult``, or ``None`` while pending."""
        record, flag = self._read_task(
            "/api/v1/wav/record-info", task_id, status_key="successFlag"
        )
        url = (record.get("response") or {}).get("audioWavUrl")
        if url and flag in ("SUCCESS", "CALLBACK_EXCEPTION"):
            self._mark_done(task_id)
            return AudioResult(audio_url=url, format="wav")
        _raise_if_failed(flag, record, task_id, what="WAV conversion")
        return None

    def lyrics(
        self,
        prompt: str,
        *,
        wait_for_completion: bool = True,
        poll_interval: float = 5.0,
        timeout: float = 300.0,
    ):
        """Suno's lyric writer (``/api/v1/lyrics``; billed by Suno).

        Args:
            prompt: What the lyrics are about, at most 200 characters.
            wait_for_completion: Poll until they are written (default).

        Returns:
            ``[{"title": ..., "text": ...}]`` (Suno writes several versions), or, when
            not waiting, the task id (read it with :meth:`get_lyrics`).
        """
        limit = 200
        if not prompt or len(prompt) > limit:
            raise ValueError(f"the lyrics prompt needs 1-{limit} characters")
        payload = {"prompt": prompt, "callBackUrl": SUNO_DEFAULT_CALLBACK_URL}
        task_id = self._submit("/api/v1/lyrics", payload, operation="lyrics")
        if not wait_for_completion:
            return task_id
        return self._wait(
            self.get_lyrics, task_id, poll_interval=poll_interval, timeout=timeout
        )

    def get_lyrics(self, task_id: str):
        """The lyrics of task ``task_id`` (free): a list, or ``None`` while pending."""
        record, flag = self._read_task(
            "/api/v1/lyrics/record-info", task_id, status_key="status"
        )
        written = [
            {"title": v.get("title", ""), "text": v["text"]}
            for v in (record.get("response") or {}).get("data") or []
            if v.get("text")
        ]
        if written and flag in ("SUCCESS", "CALLBACK_EXCEPTION"):
            self._mark_done(task_id)
            return written
        _raise_if_failed(flag, record, task_id, what="lyrics")
        return None

    def cover_art(
        self,
        song,
        *,
        wait_for_completion: bool = True,
        poll_interval: float = 5.0,
        timeout: float = 300.0,
    ):
        """Cover images for a generation task (``/api/v1/suno/cover/generate``; billed
        by Suno). Suno makes them once per task: asking again reads the first request.

        Args:
            song: A Suno ``Song`` from a generation, or that generation's task id.
            wait_for_completion: Poll until the images are ready (default).

        Returns:
            The image URLs (kept 14 days; usually two), or, when not waiting, the cover
            task's id (read it with :meth:`get_cover_art`).
        """
        task_id = (
            (song.metadata or {}).get("task_id", "") if isinstance(song, Song) else song
        )
        if not task_id:
            raise ValueError("cover_art needs a Song from a generation, or its task id")
        payload = {"taskId": task_id, "callBackUrl": SUNO_DEFAULT_CALLBACK_URL}
        new_id = self._submit_once(
            "/api/v1/suno/cover/generate",
            payload,
            operation="cover_art",
            same=("taskId",),
            repeats=(400, 409),
        )
        if not wait_for_completion:
            return new_id
        return self._wait(
            self.get_cover_art, new_id, poll_interval=poll_interval, timeout=timeout
        )

    def get_cover_art(self, task_id: str):
        """The image URLs of cover task ``task_id`` (free), or ``None`` while pending."""
        record, flag = self._read_task(
            "/api/v1/suno/cover/record-info",
            task_id,
            status_key="successFlag",
            statuses=_COVER_STATUSES,
        )
        images = (record.get("response") or {}).get("images")
        if flag == "SUCCESS":
            if images:
                return list(images)
            if task_id in self.tasks:  # done but not delivered yet
                self.tasks.update(task_id, status="PENDING")
        _raise_if_failed(flag, record, task_id, what="cover art")
        return None

    def music_video(
        self,
        clip=None,
        *,
        task_id: str = "",
        audio_id: str = "",
        author: str = "",
        domain_name: str = "",
        wait_for_completion: bool = True,
        poll_interval: float = 10.0,
        timeout: float = 600.0,
    ):
        """An MP4 visualisation of a Suno track (``/api/v1/mp4/generate``; billed by Suno).

        Args:
            clip: A finished Suno :class:`Song`; else give ``task_id`` and ``audio_id``.
            author, domain_name: Optional branding, at most 50 characters each.
            wait_for_completion: Poll until the video is ready (default).

        Returns:
            The video's URL (kept 15 days), or, when not waiting, the video task's id
            (read it with :meth:`get_music_video`).
        """
        if clip is not None:
            task_id = task_id or (clip.metadata or {}).get("task_id", "")
            audio_id = audio_id or clip.id
        if not task_id or not audio_id or task_id == audio_id:
            raise ValueError(
                "music_video needs a finished Suno Song, or task_id and audio_id"
            )
        branding = {"author": author, "domainName": domain_name}
        if long := [k for k, v in branding.items() if len(v) > 50]:
            raise ValueError(f"sunoapi: {', '.join(long)}: at most 50 characters")
        payload = {
            "taskId": task_id,
            "audioId": audio_id,
            "callBackUrl": SUNO_DEFAULT_CALLBACK_URL,
            **{k: v for k, v in branding.items() if v},
        }
        new_id = self._submit_once(
            "/api/v1/mp4/generate",
            payload,
            operation="music_video",
            same=("taskId", "audioId"),
        )
        if not wait_for_completion:
            return new_id
        return self._wait(
            self.get_music_video,
            new_id,
            poll_interval=poll_interval,
            timeout=timeout,
        )

    def get_music_video(self, task_id: str):
        """The video URL of task ``task_id`` (free), or ``None`` while pending."""
        record, flag = self._read_task(
            "/api/v1/mp4/record-info", task_id, status_key="successFlag"
        )
        url = (record.get("response") or {}).get("videoUrl")
        if url and flag in ("SUCCESS", "CALLBACK_EXCEPTION"):
            self._mark_done(task_id)
            return url
        _raise_if_failed(flag, record, task_id, what="music video")
        return None

    def persona(
        self,
        clip=None,
        *,
        name: str,
        description: str,
        task_id: str = "",
        audio_id: str = "",
        vocal_start: float | None = None,
        vocal_end: float | None = None,
        style: str = "",
    ) -> dict:
        """A reusable Persona from a generated track
        (``/api/v1/generate/generate-persona``; billed by Suno).

        Args:
            clip: A finished Suno :class:`Song`; else give ``task_id`` and ``audio_id``.
            name, description: What to call it and what it sounds like.
            vocal_start, vocal_end: The 10-30 s stretch to analyse (Suno's default 0-30).
            style: A style label.

        Returns:
            ``{"personaId": ..., "name": ..., "description": ...}``.
        """
        if clip is not None:
            task_id = task_id or (clip.metadata or {}).get("task_id", "")
            audio_id = audio_id or clip.id
        if not task_id or not audio_id or task_id == audio_id:
            raise ValueError(
                "persona needs a finished Suno Song, or task_id and audio_id"
            )
        if not name.strip() or not description.strip():
            raise ValueError("sunoapi: a persona needs a name and a description")
        if vocal_start is not None or vocal_end is not None:
            lo = 0.0 if vocal_start is None else vocal_start
            hi = 30.0 if vocal_end is None else vocal_end
            if not (lo >= 0 and 10 <= round(hi - lo, 2) <= 30):
                raise ValueError(f"sunoapi: analyse 10-30 s, got {lo}-{hi}")
        optional = {"vocalStart": vocal_start, "vocalEnd": vocal_end, "style": style}
        payload = {
            "taskId": task_id,
            "audioId": audio_id,
            "name": name,
            "description": description,
            **{k: v for k, v in optional.items() if v not in (None, "")},
        }
        # Suno makes one persona per track and offers no way to read it back, so the
        # answer is kept locally, under a key of its own (never the generation's task id)
        key = f"persona-{audio_id}"
        response = self._post("/api/v1/generate/generate-persona", payload)
        try:
            data = response.json()
        except ValueError:
            data = {}
        if 409 in (data.get("code"), getattr(response, "status_code", None)):
            kept = self.tasks[key] if key in self.tasks else None
            if not kept:
                raise RuntimeError(
                    f"sunoapi: this track (audioId={audio_id}) already has a persona, "
                    "made where this machine has no record of it"
                )
            stretch = {"vocalStart": 0, "vocalEnd": 30}  # Suno's defaults
            asked = {**stretch, **(kept.get("request_params") or {})}
            now = {**stretch, **payload}
            if changed := sorted(
                k for k in {*asked, *now} if asked.get(k) != now.get(k)
            ):
                raise ValueError(
                    f"sunoapi: this track has the persona {kept['response']!r}, made "
                    f"with another {', '.join(changed)}; a track gets only one"
                )
            return kept["response"]
        response.raise_for_status()
        _check_api_error(data)
        answer = data.get("data") or {}
        if not answer.get("personaId"):
            raise RuntimeError(f"sunoapi returned no personaId: {data!r}"[:300])
        try:
            self._record_task(
                key,
                operation="persona",
                request_params=payload,
                status="SUCCESS",
                response=answer,
            )
        except OSError as error:  # paid for, and only this answer holds the id
            warnings.warn(
                f"persona {answer['personaId']} was made (audioId={audio_id}) but could "
                f"not be recorded, so keep the id yourself: {error}",
                stacklevel=2,
            )
        return answer

    def sounds(
        self,
        prompt: str,
        *,
        loop: bool = False,
        tempo: int | None = None,
        key: str = "",
        grab_lyrics: bool = False,
        model: str = "V6",
        wait_for_completion: bool = True,
        poll_interval: float = 5.0,
        timeout: float = 600.0,
    ) -> list[Song]:
        """A sound or loop from a description (``/api/v1/generate/sounds``; billed by Suno).

        Args:
            prompt: At most 500 characters.
            loop: Make it loop.
            tempo: BPM, 1-300 (Suno chooses when omitted).
            key: A key such as ``"Am"`` or ``"C#"`` (any when omitted).
            grab_lyrics: Also fetch subtitle data.
        """
        if not prompt.strip() or len(prompt) > 500:
            raise ValueError("sunoapi: sounds needs a prompt of at most 500 characters")
        if tempo is not None and not (1 <= tempo <= 300 and tempo == int(tempo)):
            raise ValueError(
                f"sunoapi: tempo must be a whole number 1-300, got {tempo}"
            )
        if key and key not in SOUND_KEYS:
            raise ValueError(f"sunoapi: key must be one of {SOUND_KEYS}, not {key!r}")
        if model not in REPLACE_SECTION_MODELS:
            raise ValueError(f"sunoapi: model must be one of {REPLACE_SECTION_MODELS}")
        optional = {
            "soundLoop": loop or None,
            "soundTempo": None if tempo is None else int(tempo),
            "soundKey": key or None,
            "grabLyrics": grab_lyrics or None,
        }
        payload = {
            "prompt": prompt,
            "model": model,
            "callBackUrl": SUNO_DEFAULT_CALLBACK_URL,
            **{k: v for k, v in optional.items() if v is not None},
        }
        task_id = self._submit("/api/v1/generate/sounds", payload, operation="sounds")
        if not wait_for_completion:
            return [
                Song(
                    id=task_id,
                    audio=AudioResult(format="mp3"),
                    platform="sunoapi",
                    status="pending",
                    metadata={"task_id": task_id},
                )
            ]
        return self.wait_for_songs(
            task_id, poll_interval=poll_interval, timeout=timeout
        )

    def recover_links(
        self,
        song,
        *,
        wait_for_completion: bool = True,
        poll_interval: float = 5.0,
        timeout: float = 300.0,
    ):
        """Fresh audio links for an old generation whose links expired
        (``/api/v1/suno/recovery``; Suno may bill it).

        Args:
            song: A Suno ``Song`` from a generation, or that generation's task id.

        Returns:
            ``{audio_id: url}`` of the tracks recovered, or, when not waiting, the
            recovery task's id (read it with :meth:`get_recovered_links`).
        """
        if isinstance(song, Song):
            source = (song.metadata or {}).get("task_id", "")
        elif isinstance(song, Mapping):  # a row of library.list_songs()
            source = song.get("task_id", "")
        else:
            source = song
        if not source or not isinstance(source, str):
            raise ValueError(
                "recover_links needs a Song from a generation, or its task id"
            )
        payload = {"sunoTaskId": source, "callBackUrl": SUNO_DEFAULT_CALLBACK_URL}
        response = self._post("/api/v1/suno/recovery", payload)
        response.raise_for_status()
        data = response.json()
        _check_api_error(data)
        task_id = (data.get("data") or {}).get("task_id", "")
        if not task_id:
            raise RuntimeError(f"sunoapi returned no recovery task_id: {data!r}"[:300])
        self._record_task(
            task_id, operation="recovery", request_params=payload, response=data
        )
        if not wait_for_completion:
            return task_id
        return self._wait(
            self.get_recovered_links,
            task_id,
            poll_interval=poll_interval,
            timeout=timeout,
        )

    def get_recovered_links(self, task_id: str):
        """``{audio_id: url}`` of recovery task ``task_id`` (free), or ``None`` while it runs."""
        response = self._status_get(
            f"{self.base_url}/api/v1/suno/recovery/record-info",
            params={"task_id": task_id},
        )
        response.raise_for_status()
        data = response.json()
        code = data.get("code")
        if code == 201:  # still running
            return None
        tracks = data.get("data")
        if code == 500 and tracks:  # every track failed (a bare 500 may pass: retried)
            why = sorted({str(t.get("error")) for t in tracks if t.get("error")})
            if task_id in self.tasks:
                self.tasks.update(task_id, status="CREATE_TASK_FAILED", response=data)
            raise _TaskFailed(
                f"sunoapi recovered no track ({', '.join(why) or data.get('msg')}): "
                f"taskId={task_id}"
            )
        _check_api_error(data)
        if tracks is None:
            return None
        if task_id in self.tasks:
            self.tasks.update(task_id, status="SUCCESS", response=data)
        return {
            t["id"]: t["audio_url"]
            for t in tracks
            if t.get("status") == "success" and t.get("audio_url")
        }

    def speech(
        self,
        prompt: str = "",
        *,
        script: str = "",
        tone: str = "",
        variety: int | None = None,
        vocal_gender: str = "",
        background_music: bool | None = None,
        model: str = "V6_MINI",
        wait_for_completion: bool = True,
        poll_interval: float = 5.0,
        timeout: float = 600.0,
    ) -> list[Song]:
        """Spoken audio (``/api/v1/generate/speech``; billed by Suno). Not fixed-voice TTS.

        Give ``prompt`` (a scene; Suno writes the words) or ``script`` (the words).

        Args:
            prompt: At most 3000 characters. Takes no other option but ``model``.
            script: The text to speak, at most 5000 characters.
            tone: With ``script``: tone, rhythm, setting; at most 1000 characters.
            variety: With ``script``: a whole number 0-4.
            vocal_gender: With ``script``: ``"m"`` or ``"f"``.
            background_music: With ``script``: whether to add music.
        """
        prompt, script = prompt.strip(), script.strip()
        if bool(prompt) == bool(script):
            raise ValueError("sunoapi: speech takes a prompt or a script, not both")
        scripted = {
            "tone": tone or None,
            "variety": variety,
            "vocalGender": vocal_gender or None,
            "backgroundMusic": background_music,
        }
        scripted = {k: v for k, v in scripted.items() if v is not None}
        if prompt and scripted:
            raise ValueError(f"sunoapi: {', '.join(scripted)} need a script")
        for name, text, limit in (
            ("prompt", prompt, 3000),
            ("script", script, 5000),
            ("tone", tone, 1000),
        ):
            if len(text) > limit:
                raise ValueError(f"sunoapi: {name} takes at most {limit} characters")
        if variety is not None and (
            type(variety) is not int or variety not in range(5)
        ):
            raise ValueError(f"sunoapi: variety is a whole number 0-4, got {variety!r}")
        if vocal_gender not in ("", "m", "f"):
            raise ValueError(
                f"sunoapi: vocal_gender is 'm' or 'f', not {vocal_gender!r}"
            )
        if model not in SPEECH_MODELS:
            raise ValueError(f"sunoapi: speech model must be one of {SPEECH_MODELS}")
        payload = {
            "customMode": bool(script),
            **({"script": script} if script else {"prompt": prompt}),
            "model": model,
            "callBackUrl": SUNO_DEFAULT_CALLBACK_URL,
            **scripted,
        }
        task_id = self._submit("/api/v1/generate/speech", payload, operation="speech")
        if not wait_for_completion:
            return [
                Song(
                    id=task_id,
                    audio=AudioResult(format="mp3"),
                    platform="sunoapi",
                    status="pending",
                    metadata={"task_id": task_id},
                )
            ]
        return self.wait_for_songs(
            task_id, poll_interval=poll_interval, timeout=timeout
        )

    def midi(
        self,
        stems,
        *,
        audio_id: str = "",
        wait_for_completion: bool = True,
        poll_interval: float = 5.0,
        timeout: float = 600.0,
    ):
        """MIDI notes of separated stems (``/api/v1/midi/generate``; billed by Suno).

        Args:
            stems: The result of a stem separation, or its task id.
            audio_id: One stem only (``stems.metadata["stem_ids"][name]``).

        Returns:
            ``{"instruments": [{"name", "notes": [{"pitch", "start", "end",
            "velocity"}]}], ...}``, or, when not waiting, the MIDI task's id (read it
            with :meth:`get_midi`).
        """
        source = stems
        if not isinstance(stems, str):
            meta = getattr(stems, "metadata", None) or {}
            source = stems.id if "stem_ids" in meta else ""
        if not source:
            raise ValueError("midi needs a stem separation's result, or its task id")
        payload = {
            "taskId": source,
            "callBackUrl": SUNO_DEFAULT_CALLBACK_URL,
            **({"audioId": audio_id} if audio_id else {}),
        }
        task_id = self._submit("/api/v1/midi/generate", payload, operation="midi")
        if not wait_for_completion:
            return task_id
        return self._wait(
            self.get_midi, task_id, poll_interval=poll_interval, timeout=timeout
        )

    def get_midi(self, task_id: str):
        """The MIDI data of task ``task_id`` (free), or ``None`` while pending.

        A finished task may hold no notes at all (Suno says so for some separations):
        ``{"instruments": []}``."""
        record, flag = self._read_task(
            "/api/v1/midi/record-info",
            task_id,
            status_key="successFlag",
            statuses=_MIDI_STATUSES,
        )
        data = record.get("midiData")
        if flag == "SUCCESS":
            if data or record.get("completeTime"):
                return _with_numeric_times(data or {"instruments": []})
            if task_id in self.tasks:  # done but not delivered yet
                self.tasks.update(task_id, status="PENDING")
        _raise_if_failed(flag, record, task_id, what="MIDI generation")
        return None

    # -- Suno Voice: your own singing voice, proven by reading a phrase aloud ----

    def voice_phrase(
        self,
        audio,
        *,
        start: int,
        end: int,
        language: str = "",
        wait_for_completion: bool = True,
        poll_interval: float = 5.0,
        timeout: float = 300.0,
    ) -> dict | str:
        """Step 1 of a custom voice (``/api/v1/voice/validate``): the phrase to record.

        Args:
            audio: A recording of the voice: a URL, a path, or any audio input (a
                local file is uploaded to Suno's host).
            start, end: The stretch of clean singing to use, in whole seconds.
            language: Of the phrase, e.g. ``"en"`` (Suno's default when omitted).

        Returns:
            ``{"task_id": ..., "phrase": ...}``: have the same person sing the phrase,
            then give that recording to :meth:`voice`. When not waiting, the task id
            (read it with :meth:`get_voice_phrase`).
        """
        if not (type(start) is int and type(end) is int and 0 <= start < end):
            raise ValueError(
                f"sunoapi: start and end are whole seconds, got {start}-{end}"
            )
        if language and language not in VOICE_LANGUAGES:
            raise ValueError(f"sunoapi: language must be one of {VOICE_LANGUAGES}")
        payload = {
            "voiceUrl": self._public_url(audio),
            "vocalStartS": start,
            "vocalEndS": end,
            "callBackUrl": SUNO_DEFAULT_CALLBACK_URL,
            **({"language": language} if language else {}),
        }
        task_id = self._submit(
            "/api/v1/voice/validate", payload, operation="voice_phrase"
        )
        return self._phrase(task_id, wait_for_completion, poll_interval, timeout)

    def get_voice_phrase(self, task_id: str) -> str | None:
        """The phrase of task ``task_id`` (free), or ``None`` while it is being made.

        The phrase is still given when the task says ``fail``: after a rejected take
        that is about the voice, not the phrase.
        """
        record, flag = self._read_task(
            "/api/v1/voice/validate-info",
            task_id,
            status_key="status",
            statuses=_PHRASE_STATUSES,
        )
        phrase = record.get("validateInfo")
        # "fail" is about the whole flow: a phrase that came with it is still good
        if phrase and flag == "SUCCESS":
            self._mark_done(task_id)
            return phrase
        if phrase and record.get("status") == "fail":
            return phrase  # the record stays failed: the voice did
        if flag == "SUCCESS":
            self._mark_pending(task_id)
        _raise_if_failed(flag, record, task_id, what="voice phrase")
        return None

    def voice(
        self,
        task_id: str,
        recording,
        *,
        name: str = "",
        description: str = "",
        style: str = "",
        skill: str = "",
        wait_for_completion: bool = True,
        poll_interval: float = 5.0,
        timeout: float = 600.0,
    ) -> str:
        """Step 2 (``/api/v1/voice/generate``; billed by Suno): the custom voice.

        Args:
            task_id: From :meth:`voice_phrase`.
            recording: The same person singing the phrase: a URL, path or audio input.
            name, description, style: What to call it and how it sounds.
            skill: ``"beginner"``, ``"intermediate"``, ``"advanced"`` or
                ``"professional"``.

        Returns:
            The ``voiceId``, or, when not waiting, the task id (read it with
            :meth:`get_voice`). Suno takes it as ``personaId`` with
            ``personaModel="voice_persona"``: ``generate(..., persona_id=voice_id,
            persona_model="voice_persona")``.
        """
        _check_task_id(task_id)
        if skill and skill not in VOICE_SKILLS:
            raise ValueError(f"sunoapi: skill must be one of {VOICE_SKILLS}")
        optional = {
            "voiceName": name,
            "description": description,
            "style": style,
            "singerSkillLevel": skill,
        }
        payload = {
            "taskId": task_id,
            "verifyUrl": self._public_url(recording),
            "callBackUrl": SUNO_DEFAULT_CALLBACK_URL,
            **{k: v for k, v in optional.items() if v},
        }
        new_id, stale = self._resubmit(
            "/api/v1/voice/generate",
            payload,
            operation="voice",
            read_at="/api/v1/voice/record-info",
        )
        if not wait_for_completion:
            return new_id
        return self._wait(
            self._once_changed(self.get_voice, "/api/v1/voice/record-info", stale),
            new_id,
            poll_interval=poll_interval,
            timeout=timeout,
        )

    def get_voice(self, task_id: str) -> str | None:
        """The ``voiceId`` of task ``task_id`` (free), or ``None`` while pending."""
        record, flag = self._read_task(
            "/api/v1/voice/record-info",
            task_id,
            status_key="status",
            statuses=_VOICE_STATUSES,
        )
        if flag == "SUCCESS":
            if record.get("voiceId"):
                return record["voiceId"]
            self._mark_pending(task_id)
        _raise_if_failed(flag, record, task_id, what="custom voice")
        return None

    def voice_available(self, task_id: str) -> bool:
        """Whether the voice made by task ``task_id`` can be used yet (free)."""
        response = self._post("/api/v1/voice/check-voice", {"task_id": task_id})
        response.raise_for_status()
        data = response.json()
        _check_api_error(data)
        return bool((data.get("data") or {}).get("isAvailable"))

    def _peek(self, endpoint: str, task_id: str) -> dict:
        """A task's record as it is now, without touching the task store; ``{}`` if
        it cannot be read."""
        try:
            response = self._status_get(
                f"{self.base_url}{endpoint}", params={"taskId": task_id}
            )
            return response.json().get("data") or {}
        except Exception:  # not knowing the old state is the same as having none
            return {}

    def _resubmit(
        self, endpoint: str, payload: dict, *, operation: str, read_at: str
    ) -> tuple[str, dict]:
        """Submit on an existing voice task: the new id, and the state to ignore when
        Suno keeps the old id (else ``{}``). What was recorded before is kept."""
        old_id = payload["taskId"]
        stale = self._peek(read_at, old_id)
        before = self.tasks[old_id] if old_id in self.tasks else {}
        new_id = self._submit(endpoint, payload, operation=operation)
        if new_id != old_id:
            return new_id, {}
        if before:
            record = self.tasks[new_id]
            record["request_params"] = {
                **(before.get("request_params") or {}),
                **payload,
            }
            self.tasks.save(record)
        return new_id, stale

    def _once_changed(self, read, endpoint: str, stale: dict):
        """``read``, answering "pending" until the task has stopped showing ``stale``.

        Only until then: a later state equal to ``stale`` is a result of its own. A
        read that fails says nothing either way.
        """
        if not stale:
            return read
        changed = False

        @functools.wraps(read)  # _wait names the reader in its timeout message
        def fresh(task_id):
            nonlocal changed
            if not changed:
                now = self._peek(endpoint, task_id)
                if not now or now == stale:
                    return None
                changed = True
            return read(task_id)

        return fresh

    def _phrase(self, task_id, wait, poll_interval, timeout) -> dict | str:
        if not wait:
            return task_id
        phrase = self._wait(
            self.get_voice_phrase,
            task_id,
            poll_interval=poll_interval,
            timeout=timeout,
        )
        return {"task_id": task_id, "phrase": phrase}

    def _public_url(self, audio) -> str:
        """``audio`` as a URL Suno can fetch: its own, or that of an upload."""
        source, ref = _cover_source(audio)
        try:
            if source.startswith(("http://", "https://")):
                return source
            return self.upload_file(source)
        finally:
            if ref is not None:
                ref.cleanup()

    def wait_for_songs(
        self,
        task_id: str,
        *,
        poll_interval: float = 5.0,
        timeout: float = 300.0,
        takes: int = None,
        callback_grace: float = LATE_TAKE_GRACE_S,
    ) -> list[Song]:
        """The songs of a generation-like task, once all of them have their audio.

        A failed read (a reset, a rate limit) is asked again, and a partial status
        (one take of two) is not the end. If the time runs out on a partial status
        while every listed take has its audio, those takes are returned with a
        warning rather than lost. Fewer than ``takes`` with a failed callback are returned
        after ``callback_grace`` more seconds: delivery failed, and it is not known that the
        rest cannot follow. ``takes`` defaults to what the recorded operation makes.
        """
        if takes is None:
            record = self.tasks[task_id] if task_id in self.tasks else {}
            takes = TAKES_OF.get(record.get("operation"), DFLT_TAKES)
        seen, ready, short_since = "", [], None

        def get_status(task):
            nonlocal seen, ready, short_since
            songs = self.get_status(task)
            seen = songs[0].metadata.get("task_status", "") if songs else seen
            done = songs and all(s.status == "complete" for s in songs)
            ready = songs if done else []
            if not done or seen in _PARTIAL_STATUSES:
                return None
            if seen == "CALLBACK_EXCEPTION" and len(songs) < takes:
                short_since = short_since or time.monotonic()
                if time.monotonic() - short_since < callback_grace:
                    return None
            return songs

        try:
            return self._wait(
                get_status, task_id, poll_interval=poll_interval, timeout=timeout
            )
        except TimeoutError as error:
            if ready:
                warnings.warn(
                    f"sunoapi: task {task_id} still says {seen} after {timeout}s; "
                    f"returning the {len(ready)} finished take(s)"
                )
                return ready
            if not seen:
                raise
            raise TimeoutError(f"{error}. Last status: {seen}") from error.__cause__

    def _mark_pending(self, task_id: str) -> None:
        if task_id in self.tasks:
            self.tasks.update(task_id, status="PENDING")

    def _mark_done(self, task_id: str) -> None:
        if task_id in self.tasks:
            self.tasks.update(task_id, status="SUCCESS")

    def _stored_wav_task(self, task_id: str, audio_id: str) -> str:
        """The recorded conversion of this track, or ``""``: a successful one first,
        then the newest; a failed one never."""
        wanted = (task_id, audio_id)
        usable = []
        for key in list(self.tasks):
            record = self.tasks[key]
            sent = record.get("request_params") or {}
            status = record.get("status") or "PENDING"
            if (
                record.get("operation") == "wav"
                and (sent.get("taskId"), sent.get("audioId")) == wanted
                and (status == "CALLBACK_EXCEPTION" or status not in _ERROR_STATUSES)
            ):
                rank = (status == "SUCCESS", record.get("created_at") or "")
                usable.append((rank, key))
        return max(usable)[1] if usable else ""

    def _submit(self, endpoint: str, payload: dict, *, operation: str) -> str:
        """POST one asynchronous request and return its task id."""
        response = self._post(endpoint, payload)
        response.raise_for_status()
        data = response.json()
        _check_api_error(data)
        task_id = ((data.get("data") or {}) if isinstance(data, dict) else {}).get(
            "taskId", ""
        )
        if not task_id:
            raise RuntimeError(
                f"sunoapi returned no {operation} taskId: {data!r}"[:300]
            )
        self._record_task(
            task_id, operation=operation, request_params=payload, response=data
        )
        return task_id

    def _submit_once(
        self,
        endpoint: str,
        payload: dict,
        *,
        operation: str,
        same: tuple,
        repeats: tuple = (409,),
    ) -> str:
        """Like :meth:`_submit`, for what Suno makes once: a repeat request gives the
        first task's id, from the reply or from the local record (matched on ``same``)."""
        response = self._post(endpoint, payload)
        try:
            data = response.json()
        except ValueError:
            data = {}
        codes = {data.get("code"), getattr(response, "status_code", None)}
        task_id = (data.get("data") or {}).get("taskId", "")
        if codes & set(repeats):
            if task_id == payload.get(
                "taskId"
            ):  # the source's id, not the first task's
                task_id = ""
            task_id = task_id or self._recorded_task(operation, payload, same)
            if not task_id:
                response.raise_for_status()
                _check_api_error(data)
            first = self.tasks[task_id] if task_id in self.tasks else {}
            asked = first.get("request_params") or {}
            if changed := [
                k
                for k in ("author", "domainName")
                if payload.get(k) and payload[k] != asked.get(k)
            ]:
                raise ValueError(
                    f"sunoapi already made this, not with this {', '.join(changed)} "
                    f"(taskId={task_id}); read it, or leave the branding out"
                )
        else:
            response.raise_for_status()
            _check_api_error(data)
        if not task_id:
            raise RuntimeError(
                f"sunoapi returned no {operation} taskId: {data!r}"[:300]
            )
        if task_id not in self.tasks:
            self._record_task(
                task_id, operation=operation, request_params=payload, response=data
            )
        return task_id

    def _recorded_task(self, operation: str, payload: dict, same: tuple) -> str:
        """The newest recorded task of this request that did not fail, or ``""``."""
        found = [
            record
            for record in self.tasks.values()
            if record.get("operation") == operation
            and record.get("status") not in _FINAL_ERROR_STATUSES
            and all(
                (record.get("request_params") or {}).get(k) == payload[k] for k in same
            )
        ]
        if not found:
            return ""
        return max(found, key=lambda r: r.get("created_at", ""))["task_id"]

    def _status_get(self, url: str, **kwargs):
        """A status read: a GET that gives up instead of stalling."""
        return self.session.get(url, timeout=STATUS_READ_TIMEOUT_S, **kwargs)

    def _read_task(
        self, endpoint: str, task_id: str, *, status_key: str, statuses: dict = None
    ):
        """``(record, status)`` of an asynchronous task."""
        response = self._status_get(
            f"{self.base_url}{endpoint}", params={"taskId": task_id}
        )
        response.raise_for_status()
        data = response.json()
        try:
            _check_api_error(data)
        except RuntimeError as error:
            raise type(error)(f"{error} (taskId={task_id})") from error
        record = data.get("data") or {}
        flag = str(record.get(status_key) or "PENDING")  # some flags are numbers
        flag = (statuses or {}).get(flag, flag)
        if task_id in self.tasks:
            self.tasks.update(task_id, status=flag, response=record)
        return record, flag

    def _wait(self, read, task_id: str, *, poll_interval: float, timeout: float):
        last = None
        for _ in reads_until(timeout, poll_interval=poll_interval):
            try:
                result = read(task_id)
            except (_TaskFailed, CatalogMatchError):
                raise
            except Exception as error:  # noqa: BLE001 - a rate limit, a reset
                if _is_permanent(error):
                    raise
                result, last = None, error
            if result is not None:
                return result
        raise TimeoutError(
            f"sunoapi did not finish within {timeout}s (taskId={task_id}); it is "
            f"still billed: read it later with {read.__name__}({task_id!r})"
            + (f". Last error: {last}" if last else "")
        ) from last

    def separate(
        self,
        audio,
        *,
        stems=None,
        stem_name: str | None = None,
        wait_for_completion: bool = True,
        poll_interval: float = 10.0,
        timeout: float = 600.0,
    ):
        """Split a mix into stems with Suno's stem endpoint (``/api/v1/vocal-removal/generate``).

        Billed on every call (``credits`` in the config's ``separate`` block: 10 for
        ``stems='vocals'``, 50 for ``'all'``, 20 for one ``stem_name``), and again when
        the same mix is separated again.

        Args:
            audio: A Suno :class:`Song` (separated by its ids, no upload), a URL, or any
                audio :func:`arioso._audio.to_audio_ref` accepts (uploaded first; at most
                20 MB).
            stems: ``'vocals'`` or ``None`` (vocals + instrumental: ``separate_vocal``), ``'all'``
                (up to 12 stems: ``split_stem``), or a list of names; a list is served by
                the cheapest type that holds all of them, and the rest are dropped (noted).
            stem_name: One instrument by Suno's own name (``'Piano'``, ``'Kick'``, ...;
                the config's ``separate.stem_names``): ``split_stem_advanced``. The
                stems come keyed by Suno's labels, snake-cased (``piano``). Leave
                ``stems`` out with it.
            wait_for_completion: Poll until the stems are ready (default). Else return
                a pending :class:`~arioso.separation.Stems`; see :meth:`get_separation`.

        Returns:
            :class:`~arioso.separation.Stems` of stem URLs (mp3). Each stem's Suno audio
            id is in ``stems.metadata["stem_ids"]`` (for WAV conversion or MIDI).
        """
        from arioso.separation import Stems

        spec = self.config["separate"]
        suno_type, keep, notes = _separation_type(spec, stems, stem_name)
        payload = {"type": suno_type, "callBackUrl": SUNO_DEFAULT_CALLBACK_URL}
        if stem_name:
            payload["stemName"] = stem_name
        payload.update(self._separation_source(audio))
        response = self._post(spec["endpoint"], payload)
        response.raise_for_status()
        data = response.json()
        _check_api_error(data)
        task_id = ((data.get("data") or {}) if isinstance(data, dict) else {}).get(
            "taskId", ""
        )
        if not task_id:
            raise RuntimeError(f"sunoapi returned no separation taskId: {data!r}"[:300])
        self._record_task(
            task_id, operation="separate", request_params=payload, response=data
        )
        pending = Stems(
            platform="sunoapi",
            id=task_id,
            status="pending",
            notes=notes,
            metadata={"keep": keep, "type": suno_type},
            raw=data,
        )
        if not wait_for_completion:
            return pending

        def get_separation(task):
            result = self.get_separation(task, keep=keep, notes=notes)
            return result if result.status == "complete" else None

        return self._wait(
            get_separation, task_id, poll_interval=poll_interval, timeout=timeout
        )

    def _separation_source(self, audio) -> dict:
        """The request fields naming the mix: Suno ids, or an ``audioUrl`` (uploading)."""
        if isinstance(audio, Song) and audio.platform == "sunoapi":
            task_id = (audio.metadata or {}).get("task_id")
            if task_id and audio.id and audio.id != task_id:
                return {"taskId": task_id, "audioId": audio.id}
        source, ref = _cover_source(audio)
        try:
            if not source.startswith(("http://", "https://")):
                size_mb = os.path.getsize(source) / 2**20
                limit = self.config["separate"]["max_upload_mb"]
                if size_mb > limit:
                    raise ValueError(
                        f"The mix is {size_mb:.1f} MB; Suno separates uploads of at "
                        f"most {limit} MB (compress it to mp3 first)."
                    )
                source = self.upload_file(source)
        finally:
            if ref is not None:
                ref.cleanup()
        return {"audioUrl": source}

    def get_separation(self, task_id: str, *, keep=None, notes=()):
        """The state of a separation task, as :class:`~arioso.separation.Stems`.

        Free (no credits). The stems were paid for when the task was submitted, so none
        is discarded: a requested stem Suno did not return is reported in ``notes``,
        not raised.

        Args:
            task_id: The separation task id (``stems.id``).
            keep: Stem names to keep, in order (default: every stem returned).
            notes: Notes to carry on (from the request).

        Raises:
            RuntimeError: The task failed (Suno's ``errorCode`` / ``errorMessage``);
                the message names the task id.
        """
        from arioso.separation import Stems

        spec = self.config["separate"]
        response = self._status_get(
            f"{self.base_url}{spec['status_endpoint']}", params={"taskId": task_id}
        )
        response.raise_for_status()
        data = response.json()
        try:
            _check_api_error(data)
        except RuntimeError as error:
            raise type(error)(f"{error} (separation taskId={task_id})") from error
        record = data.get("data") or {}
        flag = record.get("successFlag", "PENDING")
        if task_id in self.tasks:
            self.tasks.update(task_id, status=flag, response=record)
        found, stem_ids = _stems_from_separation(record.get("response") or {})
        notes = list(notes)
        if flag == "CALLBACK_EXCEPTION" and found:
            # arioso's callback URL is a no-op placeholder, so delivery can fail
            # while the stems are ready: keep what was paid for.
            notes.append(
                "Suno reported CALLBACK_EXCEPTION (callback delivery); stems kept"
            )
        elif flag in _ERROR_STATUSES:
            code, reason = record.get("errorCode"), record.get("errorMessage") or ""
            # CALLBACK_EXCEPTION with no stems yet: they may still come
            kind = _TaskFailed if flag in _FINAL_ERROR_STATUSES else RuntimeError
            raise kind(
                f"sunoapi separation failed (status={flag}) [{code}] {reason}: "
                f"taskId={task_id}"
            )
        elif flag != "SUCCESS":
            return Stems(
                platform="sunoapi",
                id=task_id,
                status="pending",
                notes=notes,
                metadata={"keep": keep},
                raw=record,
            )
        if keep:
            missing = [n for n in keep if n not in found]
            dropped = [n for n in found if n not in keep]
            found = {n: found[n] for n in keep if n in found}
            if missing:
                notes.append(
                    f"Suno returned no {missing} stem(s) (the mix may have none)"
                )
            if dropped:
                notes.append(f"dropped stems not asked for: {dropped}")
        return Stems(
            stems=found,
            platform="sunoapi",
            id=task_id,
            status="complete",
            notes=notes,
            metadata={"stem_ids": {n: stem_ids[n] for n in found if n in stem_ids}},
            raw=record,
        )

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
        response = self._status_get(url, params={"taskId": task_id})
        response.raise_for_status()
        data = response.json()

        _check_api_error(data)

        record = data.get("data", {})
        status_raw = record.get("status", "PENDING")

        # Update local task store if this task is tracked
        if task_id in self.tasks:
            self.tasks.update(task_id, status=status_raw, response=record)

        # CALLBACK_EXCEPTION is not a failure of the task: arioso's callback URL is a
        # placeholder, and the record may hold finished audio
        if status_raw in _FINAL_ERROR_STATUSES:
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
            raise _TaskFailed(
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
                    metadata={**record, **_progress(status_raw)},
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
                    metadata={
                        **item,
                        "task_id": task_id,
                        **_progress(status_raw, takes=len(suno_data)),
                    },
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
        response = self._post(
            "/api/v1/generate/get-timestamped-lyrics",
            {"taskId": task_id, "audioId": audio_id},
        )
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
