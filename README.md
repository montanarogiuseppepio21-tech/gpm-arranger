# GPM Arranger

[![CI](https://github.com/montanarogiuseppepio21-tech/gpm-arranger/actions/workflows/ci.yml/badge.svg)](https://github.com/montanarogiuseppepio21-tech/gpm-arranger/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Turn an 8-bar loop into a full arrangement by following a track you like.

GPM Arranger listens to a house / tech house reference, finds its structure bar by bar, and works out
where each track of your loop should play. It also compares your mix with the reference. Use it from the
command line, or as an [MCP](https://modelcontextprotocol.io) server from Codex, Claude and other AI
assistants. Audio is analyzed on your computer: the files are never uploaded.

🇮🇹 [Guida in italiano](docs/README.it.md)

```console
$ gpm-arranger analyze demo.wav
demo.wav — 125.0 BPM, A minor (8A), 112 bars
  bar   1- 16  Intro     (16 bar)  energy 0.98  [kick, hats]
  bar  17- 32  Groove    (16 bar)  energy 0.98  [kick, bass, hats]
  bar  33- 48  Drop      (16 bar)  energy 1.00  [kick, bass, hats, music]
  bar  49- 56  Break     ( 8 bar)  energy 0.59  [music]
  bar  57- 64  Build-up  ( 8 bar)  energy 0.78  [hats, music]
  bar  65- 96  Drop      (32 bar)  energy 1.00  [kick, bass, hats, music]
  bar  97-112  Outro     (16 bar)  energy 0.99  [kick, bass, hats]
  kick drops out at bars: 32
```

## What it does

| Command | MCP tool | Result |
|---|---|---|
| `analyze` | `analyze_reference` | BPM, key (with Camelot code), sections (intro, groove, build-up, drop, break, outro), which elements play in each one, bars where the kick drops out |
| `plan` | `plan_arrangement` | Where each track of your loop plays, as clip positions and locators, plus arrangement ideas |
| `mix` | `compare_mix` | Your bounce against the reference: loudness, true peak, balance over 8 bands, low-end mono, dynamics, with practical advice |
| | `reference_bars` | A passage of the reference, bar by bar |
| | `list_references` | Available and already analyzed references |

It reads WAV, AIFF, FLAC, MP3 and OGG. It never controls your DAW: plans are plain data that you place by
hand, or that an assistant applies through a separate DAW-control MCP server.

## Install

Requires Python 3.10 or newer.

```sh
pip install git+https://github.com/montanarogiuseppepio21-tech/gpm-arranger
```

No reference at hand? Clone the repository and generate the synthetic track used by the tests:

```sh
python tests/make_test_track.py demo.wav
gpm-arranger analyze demo.wav
```

## Command line

Describe each track of your loop as `NAME:BARS`. The role is guessed from the name (Kick, Bass, Clap, HH,
Open Hat, Perc, Chords, Pad, Lead, Vox, Riser...); add it as `NAME:BARS:ROLE` when the name does not say it.

```console
$ gpm-arranger plan demo.wav -t Kick:4 -t Bass:4 -t Clap:4 -t Hats:4 -t Stab:8 -t Pad:8 -t Riser:8
Plan based on demo.wav — 112 bars
      1-16  Intro      Kick, Clap, Hats
     17-32  Groove     Kick, Bass, Clap, Hats, Riser
     33-48  Drop       Kick, Bass, Clap, Hats, Stab
     49-56  Break      Stab, Pad
     57-64  Build-up   Stab, Pad, Riser
     65-96  Drop       Kick, Bass, Clap, Hats, Stab
    97-112  Outro      Kick, Bass, Clap, Hats
  + 2 shortened loop clips to fill the sections exactly
```

```sh
gpm-arranger mix my_bounce.wav reference.wav
```

Add `--json` to any command for the full result. Tempo is searched between 110 and 140 BPM: use `--bpm` for
tracks outside that range.

## Use it from an AI assistant

Without a command, `gpm-arranger` starts an MCP server over stdio.

**Codex**

```sh
codex mcp add gpm-arranger -- gpm-arranger
```

**Claude Code**

```sh
claude mcp add gpm-arranger -- gpm-arranger
```

**Claude Desktop** and other clients that use a JSON configuration:

```json
{
  "mcpServers": {
    "gpm-arranger": { "command": "gpm-arranger" }
  }
}
```

If the client cannot find `gpm-arranger`, use its full path (`which gpm-arranger`, or
`where gpm-arranger` on Windows).

Then ask, for example:

- "Analyze the reference *track name*"
- "My loop has Kick, Bass, Clap and Stab, 8 bars each. Plan an arrangement following *track name*"
- "Compare *my bounce* with *track name*"

You can give full paths, or put files in `Documents/GPM Arranger/references` and
`Documents/GPM Arranger/bounces` and use their names. Analyses are saved next to them in `analyses`. Set the
`GPM_ARRANGER_HOME` environment variable to use another folder.

## How it works

1. **Grid.** Club tracks have a constant tempo, so the BPM is the period that best aligns all the kick
   onsets (circular statistics). The downbeat is the beat where most section changes land.
2. **Elements.** For each bar, band energies and a harmonic/percussive separation tell whether kick, bass,
   hats and the musical part are playing.
3. **Sections.** 4-bar blocks are labeled with explicit rules on those levels, then merged. There is no
   trained model, so every decision can be read in [`analyze.py`](gpm_arranger/analyze.py).
4. **Plan.** Each role plays in the bars where the reference has the matching element.

## Limits

- Designed for 4/4 house and tech house with a constant tempo. Other genres may be labeled badly.
- It recognizes families of elements, not single instruments: two percussion tracks get the same plan.
- Section labels are estimates. The automated tests use a synthetic track with a known structure; accuracy on
  commercial music has not been measured yet.
- The mix check reads exported files, not live audio.

## Contributing

Bug reports and pull requests are welcome, see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
