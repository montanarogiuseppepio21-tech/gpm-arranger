"""Command line interface. Without a command it starts the MCP server."""
from __future__ import annotations

import argparse
import json
import sys

from . import __version__


def _track(spec: str) -> dict:
    """Parse NAME[:BARS[:ROLE]]."""
    parts = spec.split(":")
    try:
        bars = int(parts[1]) if len(parts) > 1 else 4
    except ValueError:
        bars = 0
    if len(parts) > 3 or not parts[0] or bars < 1:
        raise argparse.ArgumentTypeError(f"'{spec}' is not NAME[:BARS[:ROLE]]")
    track = {"name": parts[0], "loop_bars": bars}
    if len(parts) == 3:
        track["role"] = parts[2]
    return track


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="gpm-arranger", description="Reference analysis, arrangement planning and "
                                "mix checks for club music. Without a command, starts the MCP server.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command")
    sub.add_parser("serve", help="start the MCP server (stdio)")

    a = sub.add_parser("analyze", help="analyze a reference track")
    a.add_argument("file")

    pl = sub.add_parser("plan", help="plan an arrangement for your loop, following a reference")
    pl.add_argument("reference")
    pl.add_argument("-t", "--track", dest="tracks", type=_track, action="append", required=True,
                    metavar="NAME[:BARS[:ROLE]]", help="a track of your loop, e.g. 'Kick:4' (repeatable)")

    m = sub.add_parser("mix", help="compare a mix with a reference")
    m.add_argument("mix")
    m.add_argument("reference")

    for s in (a, pl):
        s.add_argument("--bpm", type=float, help="tempo hint, for tracks outside 110-140 BPM")
    for s in (a, pl, m):
        s.add_argument("--json", action="store_true", help="print the full result as JSON")
    return p


def _run(args) -> tuple[dict, str]:
    if args.command == "mix":
        from .mixcheck import compare, compare_text
        result = compare(args.mix, args.reference)
        return result, compare_text(result)
    from .analyze import analyze_track, structure_text
    if args.command == "analyze":
        result = analyze_track(args.file, bpm_hint=args.bpm)
        return result, structure_text(result)
    from .plan import plan_arrangement, plan_text
    tracks = [{"index": i, **t} for i, t in enumerate(args.tracks)]
    result = plan_arrangement(analyze_track(args.reference, bpm_hint=args.bpm), tracks)
    return result, plan_text(result)


def cli(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command in (None, "serve"):
        from .server import main
        main()
        return 0
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")  # Windows consoles default to a legacy code page
    try:
        result, text = _run(args)
    except (OSError, ValueError, RuntimeError) as e:  # soundfile errors are RuntimeError
        print(f"gpm-arranger: error: {e}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=1) if args.json else text)
    return 0


if __name__ == "__main__":
    sys.exit(cli())
