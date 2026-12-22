import json

import pytest

from gpm_arranger.__main__ import cli


def test_plan_json(ref_wav, capsys):
    assert cli(["plan", ref_wav, "-t", "Kick:4", "-t", "Synth 3:8:lead", "--json"]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert [(t["role"], t["loop_bars"]) for t in plan["tracks"]] == [("kick", 4), ("lead", 8)]


@pytest.mark.parametrize("args", [["analyze", "missing.wav"], ["mix", "missing.wav", "missing.wav"]])
def test_missing_file_is_a_clean_error(args, capsys):
    assert cli(args) == 1
    assert "error:" in capsys.readouterr().err


@pytest.mark.parametrize("spec", ["", "Kick:x", "Kick:0", "a:1:b:c"])
def test_bad_track(spec):
    with pytest.raises(SystemExit):
        cli(["plan", "ref.wav", "-t", spec])
