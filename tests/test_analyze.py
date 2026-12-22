import numpy as np
import pytest
import soundfile as sf

from gpm_arranger.analyze import analyze_track, structure_text


def test_tempo_key_and_grid(analysis):
    assert analysis["bpm"] == 125.0
    assert (analysis["key"], analysis["camelot"]) == ("A minor", "8A")
    assert analysis["first_downbeat_sec"] == pytest.approx(0.3, abs=0.02)


def test_structure(analysis):
    got = [(s["label"], s["start_bar"], s["bars"]) for s in analysis["sections"]]
    assert got == [("intro", 0, 16), ("groove", 16, 16), ("drop", 32, 16), ("break", 48, 8),
                   ("build", 56, 8), ("drop", 64, 32), ("outro", 96, 16)]
    assert analysis["kick_dropout_bars"] == [31]


def test_summary_is_one_based(analysis):
    text = structure_text(analysis)
    assert "125.0 BPM, A minor (8A), 112 bars" in text
    assert "kick drops out at bars: 32" in text


def test_too_short(tmp_path):
    path = tmp_path / "short.wav"
    sf.write(path, np.zeros(44100), 44100)
    with pytest.raises(ValueError, match="too short"):
        analyze_track(str(path))
