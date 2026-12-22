import pytest
import soundfile as sf
from scipy.signal import butter, sosfilt

from gpm_arranger.mixcheck import compare, compare_text


@pytest.fixture(scope="module")
def drop_wav(ref_wav, tmp_path_factory):
    """30 seconds of the synthetic drop: enough to measure, much faster than the whole track."""
    x, sr = sf.read(ref_wav, start=70 * 44100, frames=30 * 44100)
    path = str(tmp_path_factory.mktemp("mix") / "drop.wav")
    sf.write(path, x, sr)
    return path


def test_identical_files_have_no_differences(drop_wav):
    c = compare(drop_wav, drop_wav)
    assert set(c["band_diff_db"].values()) == {0.0}
    assert c["loudness_diff_drops_lu"] == 0 and c["notes"] == []


def test_volume_does_not_change_balance(drop_wav, tmp_path):
    x, sr = sf.read(drop_wav)
    quiet = str(tmp_path / "quiet.wav")
    sf.write(quiet, x * 0.5, sr, subtype="FLOAT")
    c = compare(quiet, drop_wav)
    assert c["loudness_diff_drops_lu"] == pytest.approx(-6, abs=0.2)
    assert all(abs(d) < 0.2 for d in c["band_diff_db"].values())
    assert any("below the reference" in g for g in c["general"])


def test_boosted_sub_is_reported(drop_wav, tmp_path):
    x, sr = sf.read(drop_wav)
    low = sosfilt(butter(2, 60, btype="lowpass", fs=sr, output="sos"), x, axis=0)
    boomy = str(tmp_path / "boomy.wav")
    sf.write(boomy, (x + 2 * low) * 0.3, sr, subtype="FLOAT")
    c = compare(boomy, drop_wav)
    assert c["band_diff_db"]["sub"] > 4
    assert "too much sub" in compare_text(c)
