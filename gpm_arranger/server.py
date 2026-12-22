"""MCP server: lets an AI assistant listen to audio files, plan arrangements and check mixes.

It never touches the DAW. Plans are plain data that the user, or another MCP server that
controls the DAW, can apply.
"""
from __future__ import annotations

import glob
import json
import os

from .analyze import analyze_track, save_analysis, structure_text
from .mixcheck import compare, compare_text
from .plan import plan_arrangement as _plan
from .plan import plan_text

try:  # MCP SDK 2.x
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:  # MCP SDK 1.x
    from mcp.server.fastmcp import FastMCP as _Server

AUDIO_EXT = (".wav", ".aif", ".aiff", ".flac", ".mp3", ".ogg")
HOME = os.environ.get("GPM_ARRANGER_HOME") or os.path.join(os.path.expanduser("~"), "Documents", "GPM Arranger")
REF_DIR = os.path.join(HOME, "references")
ANALYSIS_DIR = os.path.join(HOME, "analyses")
BOUNCE_DIR = os.path.join(HOME, "bounces")

INSTRUCTIONS = f"""GPM Arranger analyzes audio files to help finish house / tech house tracks.
It does not control the DAW: it returns plans that you or a DAW-control MCP server can apply.

"Extend my loop like this reference":
1. analyze_reference on the reference (full path, or just the name if it is in {REF_DIR}).
2. Get the name and loop length in bars of each loop track, from a DAW-control server if one is
   available, otherwise by asking the user.
3. plan_arrangement with the reference and the tracks. Show the user the sections x tracks table
   and the guessed roles; fix the roles if asked.
4. Apply it as described in 'how_to_apply', or give the user the bar positions to place by hand.
Mix check: the user exports a bounce (path, or name if it is in {BOUNCE_DIR}), then compare_mix.
Positions are in beats (4 beats = 1 bar).
"""

mcp = _Server("gpm-arranger", instructions=INSTRUCTIONS)


def _audio_files(folder: str) -> list[str]:
    return sorted(f for f in glob.glob(os.path.join(glob.escape(folder), "**", "*"), recursive=True)
                  if f.lower().endswith(AUDIO_EXT))


def _resolve_audio(p: str, folder: str) -> str:
    """Accept a path, a file name inside the folder, or a unique part of a file name."""
    p = os.path.expanduser(p.strip().strip('"'))
    if not p:
        raise FileNotFoundError("No audio file given.")
    for cand in [p, os.path.join(folder, p)] + [os.path.join(folder, p + e) for e in AUDIO_EXT]:
        if os.path.isfile(cand):
            return cand
    hits = [f for f in _audio_files(folder) if p.lower() in os.path.basename(f).lower()]
    if len(hits) == 1:
        return hits[0]
    if hits:
        raise FileNotFoundError("Several files match: " + "; ".join(os.path.basename(h) for h in hits[:10]))
    raise FileNotFoundError(f"Audio file not found: {p} (looked in {folder})")


def _load_analysis(reference: str) -> dict:
    """Accept the name of a saved analysis, or the name/path of an audio file."""
    name = os.path.splitext(os.path.basename(reference.strip().strip('"')))[0]
    saved = os.path.join(ANALYSIS_DIR, name + ".json")
    if not os.path.isfile(saved):
        hits = [f for f in glob.glob(os.path.join(glob.escape(ANALYSIS_DIR), "*.json"))
                if name.lower() in os.path.basename(f).lower()]
        saved = hits[0] if len(hits) == 1 else None
    if saved:
        with open(saved, encoding="utf-8") as f:
            return json.load(f)
    a = analyze_track(_resolve_audio(reference, REF_DIR))
    save_analysis(a, ANALYSIS_DIR)
    return a


@mcp.tool()
def analyze_reference(audio_path: str, bpm_hint: float | None = None) -> dict:
    """Analyze a reference track (wav/aiff/flac/mp3/ogg): BPM, key (with Camelot code), sections with
    their bars (intro, groove, build-up, drop, break, outro), which elements play in each section
    (kick, bass, hats, musical part) and where the kick drops out.
    audio_path: full path, or just the file name if it is in the references folder.
    bpm_hint: optional, for tracks outside 110-140 BPM or when the detected BPM is wrong."""
    a = analyze_track(_resolve_audio(audio_path, REF_DIR), bpm_hint=bpm_hint)
    saved = save_analysis(a, ANALYSIS_DIR)
    return {"summary": structure_text(a), "saved_to": saved, **{k: v for k, v in a.items() if k != "bars"}}


@mcp.tool()
def list_references() -> dict:
    """List the available reference tracks and the ones already analyzed."""
    analyzed = []
    for j in sorted(glob.glob(os.path.join(glob.escape(ANALYSIS_DIR), "*.json"))):
        try:
            with open(j, encoding="utf-8") as f:
                a = json.load(f)
            analyzed.append({"name": os.path.splitext(os.path.basename(j))[0], "bpm": a["bpm"], "key": a["key"],
                             "camelot": a["camelot"], "bars": a["total_bars"],
                             "structure": " → ".join(f"{s['name']} {s['bars']}" for s in a["sections"])})
        except (OSError, ValueError, KeyError, TypeError):
            continue  # not one of our files
    return {"reference_folder": REF_DIR, "audio_files": [os.path.relpath(f, REF_DIR) for f in _audio_files(REF_DIR)],
            "analyzed": analyzed}


@mcp.tool()
def reference_bars(reference: str, start_bar: int = 1, end_bar: int | None = None) -> dict:
    """Bar-by-bar detail (1-based) of a reference: 0-1 levels of kick, bass, hats, clap/snare, musical
    part and energy. Useful to understand a precise passage, such as a build."""
    a = _load_analysis(reference)
    end = end_bar or a["total_bars"]
    return {"reference": a["file"],
            "bars": [{**b, "bar": b["bar"] + 1} for b in a["bars"][max(0, start_bar - 1): end]]}


@mcp.tool()
def plan_arrangement(reference: str, tracks: list[dict]) -> dict:
    """Plan how to extend the user's loop into a full track, following the structure of a reference.
    reference: name of a saved analysis, or a reference audio file.
    tracks: one entry per track of the loop:
      {"index": track index in the DAW, "name": track name, "loop_bars": length of the loop clip in bars,
       "role": optional (kick, bass, clap, hats, top, perc, chords, pad, lead, vox, fx, music),
       "source_slot": optional, slot of the source clip (default 0)}
    Returns clip positions in beats, short clips to create, locators and arrangement ideas."""
    p = _plan(_load_analysis(reference), tracks)
    return {"summary": plan_text(p), **p}


@mcp.tool()
def compare_mix(mix_path: str, reference: str) -> dict:
    """Compare a bounce of the user's mix with a reference track: loudness (LUFS), true peak, balance over
    8 bands (normalized, so it works on unmastered mixes), low-end stereo and dynamics.
    Returns the differences and practical advice.
    mix_path: path, or file name in the bounces folder. reference: path, or file name in the references folder."""
    c = compare(_resolve_audio(mix_path, BOUNCE_DIR), _resolve_audio(reference, REF_DIR))
    return {"summary": compare_text(c), **c}


def main():
    for d in (REF_DIR, ANALYSIS_DIR, BOUNCE_DIR):
        os.makedirs(d, exist_ok=True)
    mcp.run()


if __name__ == "__main__":
    main()
