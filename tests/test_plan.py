import pytest

from gpm_arranger.plan import guess_role, plan_arrangement


@pytest.mark.parametrize("name, role", [
    ("Kick 909", "kick"), ("Sub Bass", "bass"), ("Clap", "clap"), ("HH closed", "hats"), ("Open Hat", "top"),
    ("Conga loop", "perc"), ("Stab", "chords"), ("Warm Pad", "pad"), ("Vox chop", "vox"), ("Riser", "fx"),
    ("Track 7", "music"),
])
def test_guess_role(name, role):
    assert guess_role(name) == role


def test_plan_follows_reference(analysis):
    p = plan_arrangement(analysis, [{"index": 0, "name": "Kick", "loop_bars": 4},
                                    {"index": 1, "name": "Bass", "loop_bars": 4}])
    # the kick is out at bar 32 and through break and build
    assert p["tracks"][0]["active_bars"] == [[1, 31], [33, 48], [65, 112]]
    assert p["short_clips_needed"] == [{"track_index": 0, "bars": 3}]
    assert p["extra_placements"] == [{"track_index": 0, "bar": 29, "destination_beat": 112, "short_clip_bars": 3}]
    assert p["build_arrangement"][0]["segments"][:3] == [0, 16, 32]


def test_repeated_sections_are_numbered(analysis):
    p = plan_arrangement(analysis, [{"index": 0, "name": "Kick"}])
    assert [loc["name"] for loc in p["locators"]] == [
        "Intro", "Groove", "Drop 1", "Break", "Build-up", "Drop 2", "Outro"]


def test_unrecognized_name_warns(analysis):
    assert "Track 7" in plan_arrangement(analysis, [{"index": 0, "name": "Track 7"}])["warnings"][0]


@pytest.mark.parametrize("tracks, message", [
    ([], "No tracks"), ([{"index": 0, "name": "Kick", "role": "drums"}], "Unknown role")])
def test_invalid_input(analysis, tracks, message):
    with pytest.raises(ValueError, match=message):
        plan_arrangement(analysis, tracks)
