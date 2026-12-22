"""From an analyzed reference to an arrangement plan for the user's loop.

Each loop track gets a role (kick, bass, clap, hats, ...). For every bar of the reference we
decide whether that role plays, based on what the reference plays in that bar. Active bars
then become clip positions, in beats, that any DAW controller can apply.
"""
from __future__ import annotations

import re

# order = priority (first match wins); a few Italian names are recognized too
ROLE_KEYWORDS = [
    ("fx", ["fx", "riser", "rise", "sweep", "uplift", "uplifter", "downlift", "noise", "whoosh",
            "impact", "reverse", "rev", "transition", "crash", "build"]),
    ("kick", ["kick", "kik", "bd", "bassdrum", "cassa", "909kick"]),
    ("top", ["top", "tops", "ride", "open", "oh", "openhat", "cymbal"]),
    ("hats", ["hat", "hats", "hh", "hihat", "hihats", "shaker", "shk", "closed", "ch"]),
    ("clap", ["clap", "snare", "snr", "sd", "rim", "rimshot", "cp"]),
    ("perc", ["perc", "percs", "percussion", "conga", "bongo", "tom", "toms", "cowbell", "tamb",
              "tambourine", "clave", "block", "groove", "loop"]),
    ("bass", ["bass", "sub", "basso", "808", "reese", "bassline"]),
    ("vox", ["vox", "vocal", "vocals", "voce", "voice", "acapella", "chant", "spoken", "shout"]),
    ("lead", ["lead", "hook", "pluck", "arp", "melody", "riff", "topline", "main"]),
    ("pad", ["pad", "pads", "atmo", "atmos", "ambient", "string", "strings", "drone", "texture"]),
    ("chords", ["chord", "chords", "stab", "stabs", "key", "keys", "piano", "organ", "rhodes",
                "synth", "accordi", "accordo", "music"]),
]

ROLES = tuple(role for role, _ in ROLE_KEYWORDS) + ("music",)


def guess_role(name: str) -> str:
    n = name.lower()
    tokens = set(re.split(r"[^a-z0-9]+", n))
    for role, kws in ROLE_KEYWORDS:
        for kw in kws:
            if kw in tokens or (len(kw) >= 4 and kw in n):
                return role
    return "music"


def _section_of(bar, sections):
    for s in sections:
        if s["start_bar"] <= bar < s["end_bar"]:
            return s
    return sections[-1]


def _activity(role, bars, sections):
    """List of bools, one per bar: does the role play in that bar?"""
    act = []
    intro = next((s for s in sections if s["label"] == "intro"), None)
    build_bars = set()
    for s in sections:
        if s["label"] == "build":
            build_bars.update(range(s["start_bar"], s["end_bar"]))
    # if no build comes before a drop, put the fx in the 4 bars before it
    for s in sections:
        if s["label"] == "drop" and s["start_bar"] >= 4:
            prev = _section_of(s["start_bar"] - 1, sections)
            if prev["label"] not in ("build", "drop"):
                build_bars.update(range(s["start_bar"] - 4, s["start_bar"]))

    for b in bars:
        i = b["bar"]
        sec = _section_of(i, sections)
        L = sec["label"]
        on = False
        if role == "kick":
            on = b["kick_on"]
        elif role == "bass":
            on = b["bass_on"]
        elif role == "clap":
            on = b["kick_on"] and b["snare"] >= 0.5
        elif role == "hats":
            on = b["hats"] >= 0.45 and (b["kick_on"] or L in ("intro", "outro"))
        elif role == "top":
            on = b["kick_on"] and b["hats"] >= 0.8 and L in ("groove", "drop")
        elif role == "perc":
            in_late_intro = intro is not None and L == "intro" and i >= intro["start_bar"] + intro["bars"] // 2
            on = b["kick_on"] and (L in ("groove", "drop") or in_late_intro)
        elif role == "chords":
            on = b["music"] >= 0.6 and L in ("groove", "drop", "break", "build")
        elif role == "pad":
            on = L in ("break", "build") or (L == "drop" and b["music"] >= 0.9)
        elif role == "lead":
            on = L == "drop"
        elif role == "vox":
            on = L in ("drop", "break")
        elif role == "fx":
            on = i in build_bars
        else:  # music
            on = b["music"] >= 0.6 and L not in ("intro", "outro")
        act.append(bool(on))

    # cleanup: no 1-bar islands/holes (except kick, whose drop-outs are intended, and fx)
    if role not in ("kick", "fx"):
        n = len(act)
        for i in range(1, n - 1):
            if not act[i] and act[i - 1] and act[i + 1]:
                act[i] = True
        for i in range(n):
            if act[i] and (i == 0 or not act[i - 1]) and (i == n - 1 or not act[i + 1]):
                act[i] = False
    return act


def _runs(act):
    runs, s = [], None
    for i, a in enumerate(act + [False]):
        if a and s is None:
            s = i
        elif not a and s is not None:
            runs.append((s, i))
            s = None
    return runs


def plan_arrangement(analysis: dict, tracks: list[dict], beats_per_bar: int = 4) -> dict:
    """tracks: [{"index": int, "name": str, "loop_bars": int, "role": optional, "source_slot": optional}]"""
    if not tracks:
        raise ValueError("No tracks given.")
    bars = analysis["bars"]
    sections = analysis["sections"]
    total = analysis["total_bars"]
    bpb = beats_per_bar

    out_tracks, build_payload, extra, short_clips, warnings = [], [], [], [], []
    for t in tracks:
        role = t.get("role") or guess_role(t["name"])
        if role not in ROLES:
            raise ValueError(f"Unknown role '{role}' for track '{t['name']}'. Use one of: {', '.join(ROLES)}.")
        L = max(1, round(t.get("loop_bars", 4)))
        slot = int(t.get("source_slot", 0))
        act = _activity(role, bars, sections)
        runs = _runs(act)
        segs = []
        for s, e in runs:
            p = s
            while p + L <= e:
                segs.append(p)
                p += L
            rem = e - p
            if rem > 0:
                extra.append({"track_index": t["index"], "bar": p + 1, "destination_beat": p * bpb,
                              "short_clip_bars": rem})
                short_clips.append((t["index"], rem))
        if role == "music":
            warnings.append(f"Track '{t['name']}': role not recognized from its name, treated as a musical part. "
                            "Set the role explicitly if it is something else.")
        out_tracks.append({
            "track_index": t["index"], "name": t["name"], "role": role,
            "loop_bars": L, "source_slot": slot,
            "active_bars": [[s + 1, e] for s, e in runs],  # 1-based, inclusive
        })
        build_payload.append({"track_index": t["index"], "segments": [p * bpb for p in segs],
                              "source_slot": slot})

    locators = [{"time": s["start_bar"] * bpb, "name": s["name"]} for s in sections]
    # number repeated sections by type (Drop 1, Drop 2...)
    counts = {}
    for loc, s in zip(locators, sections):
        if sum(1 for x in sections if x["label"] == s["label"]) > 1:
            counts[s["label"]] = counts.get(s["label"], 0) + 1
            loc["name"] = f"{s['name']} {counts[s['label']]}"

    ideas = []
    for s in sections:
        a, b = s["start_bar"] + 1, s["end_bar"]
        if s["label"] == "build":
            ideas.append(f"Build, bars {a}-{b}: automate a high-pass on the musical elements (20 Hz up to ~400-800 Hz), "
                         "raise the reverb/delay sends in the last 2 bars, add a riser or an accelerating snare roll.")
        if s["label"] == "break":
            ideas.append(f"Break, bars {a}-{b}: remove the low end and open the filter on the pad; "
                         "a good spot for a vocal or a harmonic variation.")
    for d in analysis.get("kick_dropout_bars", []):
        ideas.append(f"Bar {d + 1}: the reference drops the kick here (tension before what comes next).")

    # sections x tracks table
    table = []
    for s in sections:
        on = []
        for t in out_tracks:
            if any(r0 - 1 < s["end_bar"] and r1 > s["start_bar"] for r0, r1 in t["active_bars"]):
                on.append(t["name"])
        table.append({"section": s["name"], "bars": f"{s['start_bar'] + 1}-{s['end_bar']}", "tracks_on": on})

    return {
        "reference": analysis["file"],
        "reference_bpm": analysis["bpm"],
        "total_bars": total,
        "total_beats": total * bpb,
        "sections": [{"name": s["name"], "label": s["label"], "start_bar": s["start_bar"] + 1,
                      "bars": s["bars"], "start_beat": s["start_bar"] * bpb} for s in sections],
        "tracks": out_tracks,
        "build_arrangement": build_payload,
        "short_clips_needed": [{"track_index": ti, "bars": b} for ti, b in sorted(set(short_clips))],
        "extra_placements": extra,
        "locators": locators,
        "section_table": table,
        "ideas": ideas,
        "warnings": warnings,
        "how_to_apply": (
            "All positions are in beats from the start of the arrangement. "
            "1) For each entry of 'build_arrangement', place the track's loop clip at every position in 'segments'. "
            "2) For each entry of 'short_clips_needed', make a copy of the track's loop clip shortened to 'bars' bars. "
            "3) For each entry of 'extra_placements', place that short clip at 'destination_beat'. "
            "4) Create a locator for each entry of 'locators'."
        ),
    }


def plan_text(plan: dict) -> str:
    lines = [f"Plan based on {plan['reference']} — {plan['total_bars']} bars"]
    for row in plan["section_table"]:
        lines.append(f"  {row['bars']:>8}  {row['section']:<9}  {', '.join(row['tracks_on']) or '—'}")
    if plan["extra_placements"]:
        lines.append(f"  + {len(plan['extra_placements'])} shortened loop clips to fill the sections exactly")
    for w in plan["warnings"]:
        lines.append("  ! " + w)
    return "\n".join(lines)
