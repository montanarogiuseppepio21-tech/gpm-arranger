"""Generate a synthetic tech house track with a known structure, to test the analyzer.

  python tests/make_test_track.py demo.wav

Structure (bars, 0-based, end excluded):
  0-16   intro   kick + hats (clap from bar 8)
  16-32  groove  + bass   (kick drops out at bar 31)
  32-48  drop    + chords + open hat
  48-56  break   pad, no kick/bass
  56-64  build   pad + riser + rising snare roll
  64-96  drop    everything
  96-112 outro   kick + hats (bass until 104)
"""
import sys

import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt

SR = 44100
BPM = 125.0
BEAT = 60.0 / BPM
BAR = 4 * BEAT
N_BARS = 112
LEAD_IN = 0.3  # leading silence
rng = np.random.default_rng(1)

total = int((LEAD_IN + N_BARS * BAR + 2) * SR)
out = np.zeros((total, 2))


def put(sig, t, gain=1.0, pan=0.0):
    i = int((LEAD_IN + t) * SR)
    sig = sig[: max(0, total - i)]
    l, r = np.sqrt(0.5 * (1 - pan)), np.sqrt(0.5 * (1 + pan))
    out[i:i + len(sig), 0] += sig * gain * l * 1.414
    out[i:i + len(sig), 1] += sig * gain * r * 1.414


def env(n, decay):
    return np.exp(-np.arange(n) / (decay * SR))


def filt(x, kind, f):
    return sosfilt(butter(4, f, btype=kind, fs=SR, output="sos"), x)


def kick():
    n = int(0.35 * SR)
    t = np.arange(n) / SR
    f = 50 + 90 * np.exp(-t * 30)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.12)


def hat(open_=False):
    n = int((0.2 if open_ else 0.04) * SR)
    return filt(rng.standard_normal(n), "highpass", 7000) * env(n, 0.07 if open_ else 0.012)


def clap():
    n = int(0.15 * SR)
    return filt(rng.standard_normal(n), "bandpass", [900, 3000]) * env(n, 0.04)


def saw(freq, dur):
    t = np.arange(int(dur * SR)) / SR
    return 2 * ((t * freq) % 1.0) - 1


def bass_note(freq=55.0):
    n_dur = 0.16
    x = filt(saw(freq, n_dur), "lowpass", 300)
    return x * env(len(x), 0.08)


def chord(dur, freqs=(220.0, 261.63, 329.63), decay=0.1):
    x = sum(saw(f, dur) for f in freqs) / 3
    x = filt(x, "lowpass", 2500)
    return x * (env(len(x), decay) if decay else 1)


K, CL, BA, HAT, OH, CH = kick(), clap(), bass_note(), hat(), hat(True), chord(0.2)

for bar in range(N_BARS):
    t0 = bar * BAR
    intro, groove, drop1 = bar < 16, 16 <= bar < 32, 32 <= bar < 48
    brk, build, drop2, outro = 48 <= bar < 56, 56 <= bar < 64, 64 <= bar < 96, bar >= 96
    has_kick = not (brk or build) and bar != 31
    has_hats = not brk
    has_clap = (bar >= 8) and not (brk or build) and bar < 104
    has_bass = (groove or drop1 or drop2 or (outro and bar < 104))
    has_chords = drop1 or drop2
    for b in range(4):
        tb = t0 + b * BEAT
        if has_kick:
            put(K, tb, 0.9)
        if has_hats and not build:
            put(OH if (drop1 or drop2) else HAT, tb + BEAT / 2, 0.25 if (drop1 or drop2) else 0.2)
        if has_clap and b in (1, 3):
            put(CL, tb, 0.35)
        if has_bass:
            put(BA, tb + BEAT / 2, 0.55)
        if has_chords:
            put(CH, tb + 0.75 * BEAT, 0.25, pan=0.3)
    if brk or build:
        put(chord(BAR, decay=None) * 0.6, t0, 0.3, pan=-0.2)
    if build:
        k = bar - 56  # 0..7
        # riser: rising filtered noise
        n = int(BAR * SR)
        noise = filt(rng.standard_normal(n), "highpass", 1500 + 700 * k) * (0.05 + 0.04 * k)
        put(noise, t0, 1.0)
        # snare roll: 4 -> 8 -> 16 hits per bar
        hits = 4 if k < 4 else (8 if k < 6 else 16)
        for h in range(hits):
            put(clap(), t0 + h * BAR / hits, 0.15 + 0.03 * k)

out /= np.max(np.abs(out)) * 1.12
path = sys.argv[1] if len(sys.argv) > 1 else "test_ref.wav"
sf.write(path, out, SR)
print("wrote", path, f"{len(out) / SR:.1f}s")
