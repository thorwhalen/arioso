"""The functions behind the ``arioso`` command line.

Plain functions with no CLI library in sight: :mod:`arioso.__main__` projects
:data:`commands` onto a parser with ``cw``. Each returns what the command prints.
"""

from __future__ import annotations


def generate(
    prompt: str,
    *,
    platform: str = "musicgen",
    duration: float = None,
    output: str = "out.wav",
    model: str = None,
    seed: int = None,
) -> str:
    """Generate music from a text prompt and write it to a file.

    Args:
        prompt: Text description of the music.
        platform: The platform to generate with (see ``arioso platforms``).
        duration: Length in seconds (default: the platform's own).
        output: Where to write the audio. A waveform is written as WAV and
            encoded audio from a hosted platform keeps its own format; either
            way the suffix follows the format.
        model: The platform's model or checkpoint, when it offers a choice.
        seed: Random seed, on platforms that take one.

    Returns:
        The path written.
    """
    import arioso
    from arioso._audio import save_song

    if platform not in arioso.list_platforms():
        raise ValueError(
            f"Unknown platform {platform!r}. See `arioso platforms` for the list."
        )
    given = {"duration": duration, "model": model, "seed": seed}
    kwargs = {k: v for k, v in given.items() if v is not None}
    song = arioso.generate(prompt, platform=platform, **kwargs)
    return str(save_song(song, output))


def platforms() -> list[str]:
    """List the platforms with their access type, weights licence and commercial use.

    Returns:
        The table's lines, a header first.
    """
    from arioso import PLATFORM_TABLE_FIELDS, platform_table

    rows = [PLATFORM_TABLE_FIELDS] + [
        tuple(str(row[f]) for f in PLATFORM_TABLE_FIELDS) for row in platform_table()
    ]
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
    return [
        "  ".join(cell.ljust(w) for cell, w in zip(row, widths)).rstrip()
        for row in rows
    ]


def compare(
    contenders: str,
    *,
    prompts: str = None,
    duration: float = 10.0,
    seed: int = 0,
    out_dir: str = "arioso_compare",
    warmup: float = 2.0,
    allow_hosted: bool = False,
    min_free_gb: float = None,
    timeout: float = None,
    preload: str = None,
    no_page: bool = False,
    separate: str = None,
) -> list[str]:
    """Render the same prompts with several platforms; time, measure and check each take.

    Each contender runs in its own process, one after the other, with one progress line per
    take on stderr. Takes go to ``<out_dir>/<run>/<contender>/``, one JSON line per take to
    ``<out_dir>/results.jsonl``.

    Args:
        contenders: Comma-separated platforms, each optionally with options:
            ``stable_audio_3,magenta_rt,ace_step:runtime=local``.
        prompts: A JSON file holding a list of prompts (``text``, and optionally ``id``,
            ``bpm``, ``key``, ``melody``, ``duration``); default: three built-in prompts.
        duration: Seconds asked of each take.
        seed: Random seed, on platforms that take one.
        out_dir: Where takes, records and the page go.
        warmup: Seconds generated once per contender before the timed takes (0: none).
        allow_hosted: Allow platforms that call a paid hosted service.
        min_free_gb: Skip a contender when less memory than this is available.
        timeout: Seconds a contender may run before it is killed (with its workers).
        preload: Comma-separated modules (``module`` or ``module:function``) that
            register third-party platforms.
        no_page: Do not write ``<out_dir>/<run>/index.html`` (a page of players).
        separate: A song or a folder of songs: compare separation backends on them
            instead (contenders such as ``denote:backend=roformer``).

    Returns:
        A summary table, one line per contender, then the paths written.

    Raises:
        ValueError: When every take failed (the command exits 1).
    """
    import sys
    from pathlib import Path

    from arioso import compare as ac

    prompt_list = ac.load_mixes(separate) if separate else ac.load_prompts(prompts)
    records = []
    for rec in ac.compare(
        contenders,
        [p["mix"] for p in prompt_list] if separate else prompt_list,
        task="separate" if separate else "generate",
        duration=duration,
        seed=seed,
        out_dir=out_dir,
        warmup=warmup or None,
        allow_hosted=allow_hosted,
        min_free_gb=min_free_gb,
        timeout=timeout,
        preload=[m for m in (preload or "").split(",") if m.strip()],
    ):
        records.append(rec)
        status = rec.get("error") or f"{rec.get('gen_s')} s, RTF {rec.get('rtf')}"
        print(
            f"{rec['contender']} {rec['prompt']}: {status}", file=sys.stderr, flush=True
        )
    if records and all("error" in r for r in records):
        raise ValueError(
            "every take failed:\n" + "\n".join(ac.summary_lines(records)[1:])
        )
    lines = ac.summary_lines(records) + [str(Path(out_dir) / ac.RESULTS_FILE)]
    if not no_page and records:
        run_dir = Path(out_dir) / records[0]["run_id"]
        lines.append(
            str(ac.compare_page(records, run_dir / "index.html", prompts=prompt_list))
        )
    return lines


def schema(platform: str, *, indent: int = 2) -> str:
    """Print the JSON Schema of the parameters a platform accepts.

    Common parameters (shared names across platforms) are marked
    ``"x-arioso": {"group": "common"}``; the platform's own extras ``"extra"``.
    A web form, an agent tool or a validator can be generated from it.

    Args:
        platform: The platform (see ``arioso platforms``).
        indent: JSON indentation (0: one line).

    Returns:
        The schema as JSON.
    """
    import json

    import arioso
    from arioso.schema import param_schema

    if platform not in arioso.list_platforms():
        raise ValueError(
            f"Unknown platform {platform!r}. See `arioso platforms` for the list."
        )
    return json.dumps(param_schema(platform), indent=indent or None)


def suno_songs(
    *,
    download: bool = False,
    dest: str = None,
    tasks_dir: str = None,
    offline: bool = False,
) -> list[str]:
    """List your Suno songs, and download their audio.

    The list comes from the tasks arioso recorded (the provider has no history
    endpoint). Querying them uses no credits.

    Args:
        download: Also save each song's audio and description.
        dest: Where to save (default: the arioso app data folder, ``suno_songs``).
        tasks_dir: Another task-record folder (default: the local one).
        offline: Use the records only, without querying the provider.

    Returns:
        One line per song, or the download counts.
    """
    import sys

    from arioso.platforms.sunoapi import library
    from arioso.platforms.sunoapi.task_store import SunoTasks

    kwargs = {
        "tasks": SunoTasks(tasks_dir) if tasks_dir else None,
        "refresh": not offline,
        "on_error": lambda task, error: print(
            f"{task}: {error}", file=sys.stderr, flush=True
        ),
    }
    if not download:
        return [
            f"{s['id']}  {s['duration']:7.1f}s  {s['title']}"
            for s in library.list_songs(**kwargs)
        ]
    report = library.download_songs(dest, **kwargs)
    counts = [f"{k}: {len(report[k])}" for k in ("downloaded", "present", "lost")]
    return counts + [report["dir"]]


def separate(
    audio: str,
    *,
    platform: str = "denote",
    stems: str = "vocals",
    output: str = "stems",
    extra: str = "",
) -> list[str]:
    """Split a mix into stems and write one file per stem.

    Args:
        audio: The mix: a file path (or a URL, on a hosted platform).
        platform: ``denote`` (local and free, the default) or a platform that can
            separate (``sunoapi``, ``fal_demucs``, ``elevenlabs``: billed on every call).
        stems: ``vocals`` (vocals + instrumental), ``all``, or comma-separated names
            (``drums,bass``).
        output: The folder to write into; each stem is ``<stem>.<format>``.
        extra: The platform's own options, ``key=value`` pairs separated by commas
            (values read as JSON when they parse, else as text): ``backend=roformer``
            on denote, ``stem_name=Piano`` on sunoapi. An option the platform does not
            take is refused.

    Returns:
        The paths written, then the notes (as ``# note``).
    """
    import tempfile
    from pathlib import Path

    from arioso.separation import separate as _separate

    if stems not in ("vocals", "all"):
        stems = [name.strip() for name in stems.split(",") if name.strip()]
    options = _key_values(extra)
    # an unwritable folder must fail before a paid call, not after it
    folder = Path(output).expanduser()
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryFile(dir=folder):
        pass
    result = _separate(audio, platform=platform, stems=stems, **options)
    paths = result.save(output)
    return [str(path) for path in paths.values()] + [f"# {n}" for n in result.notes]


def _key_values(text: str) -> dict:
    """``'a=1, b=x'`` as ``{'a': 1, 'b': 'x'}`` (JSON values when they parse).

    >>> _key_values("backend=roformer, shifts=2, build_env=true")
    {'backend': 'roformer', 'shifts': 2, 'build_env': True}
    """
    import json

    pairs = {}
    for item in filter(None, (part.strip() for part in (text or "").split(","))):
        key, sep, value = item.partition("=")
        if not sep:
            raise ValueError(f"option {item!r} is not key=value")
        try:
            pairs[key.strip()] = json.loads(value.strip())
        except json.JSONDecodeError:
            pairs[key.strip()] = value.strip()
    return pairs


#: The commands of the ``arioso`` command line (the SSOT its parser is built from).
commands = {
    "generate": generate,
    "platforms": platforms,
    "compare": compare,
    "schema": schema,
    "separate": separate,
    "suno-songs": suno_songs,
}
