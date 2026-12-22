"""separate_folder: stem folders, resume, rates, clipping and failures."""

import json

import numpy as np
import pytest

from arioso import ResourcesBusyError, separate_folder
from arioso.base import AudioResult
from arioso.separation import Stems

sf = pytest.importorskip("soundfile")


def _song(path, rate=22050):
    sf.write(str(path), np.zeros((rate, 2), dtype=np.float32), rate)


def _separator(calls, *, level=0.5, rate=44100):
    def separate(path, **kwargs):
        calls.append(path.name)
        audio = AudioResult(audio_array=np.full((2, rate), level), sample_rate=rate)
        return Stems({"vocals": audio, "instrumental": audio}, platform="denote")

    return separate


def test_stems_keep_the_source_rate_and_resume_skips_done_songs(tmp_path):
    src, dst, calls = tmp_path / "src", tmp_path / "dst", []
    src.mkdir()
    _song(src / "a.wav")
    separate_folder(src, dst, separate=_separator(calls))
    info = sf.info(str(dst / "voice" / "a.wav"))
    assert (info.samplerate, info.subtype) == (22050, "PCM_24")
    assert abs(info.frames - 22050) <= 2
    assert not list(dst.rglob("*.part.wav"))
    assert separate_folder(src, dst, separate=_separator(calls)) == []
    assert calls == ["a.wav"]


@pytest.mark.parametrize("change", ["missing_file", "settings"])
def test_a_song_is_redone_when_its_files_or_settings_change(tmp_path, change):
    src, dst, calls = tmp_path / "src", tmp_path / "dst", []
    src.mkdir()
    _song(src / "a.wav")
    separate_folder(src, dst, separate=_separator(calls))
    if change == "missing_file":
        (dst / "voice" / "a.wav").unlink()
        separate_folder(src, dst, separate=_separator(calls))
    else:
        separate_folder(src, dst, separate=_separator(calls), subtype="FLOAT")
    assert calls == ["a.wav", "a.wav"]


def test_clipping_is_reported(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    _song(src / "a.wav")
    (rec,) = separate_folder(src, tmp_path / "dst", separate=_separator([], level=1.5))
    assert set(rec["clipped"]) == {"vocals", "instrumental"}


def test_a_failed_song_is_recorded_and_the_next_one_runs(tmp_path):
    src, calls = tmp_path / "src", []
    src.mkdir()
    for name in ("a.wav", "b.wav"):
        _song(src / name)
    good = _separator(calls)

    def flaky(path, **kwargs):
        if path.name == "a.wav":
            raise RuntimeError("boom")
        return good(path, **kwargs)

    records = separate_folder(src, tmp_path / "dst", separate=flaky)
    assert [r["outcome"] for r in records] == ["error", "done"]


def test_a_busy_machine_stops_the_run_and_records_nothing(tmp_path):
    src, dst = tmp_path / "src", tmp_path / "dst"
    src.mkdir()
    _song(src / "a.wav")

    def busy(path, **kwargs):
        raise ResourcesBusyError("busy")

    with pytest.raises(ResourcesBusyError):
        separate_folder(src, dst, separate=busy)
    assert not (dst / "separations.jsonl").exists()


def test_a_hosted_platform_is_refused(tmp_path):
    with pytest.raises(ValueError, match="bills"):
        separate_folder(tmp_path, tmp_path / "dst", platform="sunoapi")
