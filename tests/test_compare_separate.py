"""compare(task="separate"): separation backends on songs, with a fake separator."""

import numpy as np
import pytest

import arioso
from arioso import compare as ac
from arioso.base import AudioResult
from arioso.separation import Stems

sf = pytest.importorskip("soundfile")


@pytest.fixture
def songs(tmp_path, monkeypatch):
    folder = tmp_path / "songs"
    folder.mkdir()
    for name in ("b", "a"):
        sf.write(folder / f"{name}.wav", np.zeros((800, 2)), 8000)
    calls = []

    def separate(mix, *, platform, stems, **options):
        calls.append((mix, platform, stems, options))
        voice = AudioResult(audio_array=np.zeros((2, 800)), sample_rate=8000)
        notes = ["weights licence: MIT, commercial use: yes"]
        return Stems({"vocals": voice}, platform=platform, notes=notes)

    monkeypatch.setattr(arioso, "separate", separate)
    return folder, calls


def _run(folder, out, contenders="denote:backend=roformer", **kwargs):
    kwargs.setdefault("runner", ac.in_this_process)
    return list(
        ac.compare(contenders, folder, task="separate", out_dir=out, scorer=None, **kwargs)
    )


def test_each_song_gives_one_record_and_the_warm_up_is_the_cold_run(songs, tmp_path):
    folder, calls = songs
    records = _run(folder, tmp_path / "out")
    assert [r["prompt"] for r in records] == ["a", "b"]
    assert [c[0].endswith("a.wav") for c in calls] == [True, True, False]
    assert calls[0][1:] == ("denote", "vocals", {"backend": "roformer"})
    assert all(r["load_s"] is not None and r["gen_s"] is not None for r in records)
    assert all("seconds_requested" not in r and "error" not in r for r in records)
    assert {(r["weights_license"], r["commercial_use"]) for r in records} == {("MIT", "yes")}


def test_bad_requests_are_refused_before_anything_runs(songs, tmp_path):
    folder, calls = songs
    with pytest.raises(ValueError, match="cannot separate"):
        _run(folder, tmp_path / "out", "musicgen")
    with pytest.raises(ValueError, match="Only local"):
        _run(folder, tmp_path / "out", "sunoapi", allow_hosted=True)
    with pytest.raises(ValueError, match="No songs"):
        _run(tmp_path / "none", tmp_path / "out")
    assert calls == []
