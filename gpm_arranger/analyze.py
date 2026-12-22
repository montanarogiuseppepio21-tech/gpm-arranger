"""Reference track analysis: BPM, key, bar grid, bar-by-bar presence of the main
elements (kick, bass, hats, musical part) and section structure
(intro / groove / build / drop / break / outro).

Designed for house / tech house: constant tempo, 4/4, phrases of 4, 8 or 16 bars.
"""
from __future__ import annotations

import json
import os

import librosa
import numpy as np
from scipy.signal import find_peaks

SR = 22050
N_FFT = 2048
HOP = 512

KEY_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
# Camelot: index = pitch class of the tonic
CAMELOT_MAJ = ["8B", "3B", "10B", "5B", "12B", "7B", "2B", "9B", "4B", "11B", "6B", "1B"]
CAMELOT_MIN = ["5A", "12A", "7A", "2A", "9A", "4A", "11A", "6A", "1A", "8A", "3A", "10A"]
KS_MAJ = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
KS_MIN = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


# --------------------------------------------------------------------------- utils

def _band(freqs, lo, hi):
    return (freqs >= lo) & (freqs < hi)


def _db(x, floor=1e-12):
    return 10.0 * np.log10(np.maximum(x, floor))


def _frame_of(t):
    return np.round(np.asarray(t) * SR / HOP).astype(int)


# --------------------------------------------------------------------------- tempo

FINE_HOP = 64  # ~2.9 ms at 22050 Hz


def _low_envelope(y):
    """Power of the 35-150 Hz band at high time resolution."""
    from scipy.signal import butter, group_delay, sos2tf, sosfilt
    sos = butter(2, [35, 150], btype="bandpass", fs=SR, output="sos")
    yl = sosfilt(sos, y)  # causal: no pre-ringing before the attack
    b, a = sos2tf(sos)
    _, gd = group_delay((b, a), w=[80.0], fs=SR)
    shift = round(float(gd[0]) / FINE_HOP)  # compensate the filter delay
    p = librosa.feature.rms(y=yl, frame_length=256, hop_length=FINE_HOP, center=True)[0] ** 2
    p = np.concatenate([p[shift:], np.full(shift, p[-1])]) if shift > 0 else p
    return p.astype(np.float64)


def _fine_kick_onsets(low_env):
    lg = np.log(low_env + 1e-9)
    # derivative over ~12 ms for stability
    d = lg[4:] - lg[:-4]
    d = np.concatenate([np.zeros(2), np.maximum(d, 0), np.zeros(2)])
    return d


def _kick_flux(S, freqs):
    """Spectral flux in the kick band only (40-130 Hz)."""
    low = np.log1p(S[_band(freqs, 40, 130)] * 100.0)
    flux = np.maximum(0.0, np.diff(low, axis=1)).sum(axis=0)
    return np.concatenate([[0.0], flux])


def _estimate_grid(kick_flux, full_flux, duration, bpm_range=(110.0, 140.0), bpm_hint=None,
                   fine_onsets=None):
    """Estimate BPM and phase with sub-frame precision using circular statistics on peaks.

    Club music has a constant tempo, so we look for the period that best aligns
    ALL the kick hits of the track.
    """
    env = kick_flux if kick_flux.max() > 0 else full_flux
    min_dist = max(1, int(0.2 * SR / HOP))  # max ~300 bpm
    peaks, props = find_peaks(env, height=np.percentile(env, 70), distance=min_dist)
    if len(peaks) < 16:  # no obvious kick: fall back to the full flux
        env = full_flux
        peaks, props = find_peaks(env, height=np.percentile(env, 70), distance=min_dist)
    times = peaks * HOP / SR
    w = props["peak_heights"]

    def resultant(bpm):
        period = 60.0 / bpm
        ang = 2 * np.pi * (times / period)
        z = np.sum(w * np.exp(1j * ang)) / np.sum(w)
        return np.abs(z), np.angle(z)

    if bpm_hint:
        lo, hi = bpm_hint - 1.5, bpm_hint + 1.5
    else:
        lo, hi = bpm_range
    coarse = np.arange(lo, hi, 0.05)
    scores = np.array([resultant(b)[0] for b in coarse])
    best = coarse[int(np.argmax(scores))]
    fine = np.arange(best - 0.06, best + 0.06, 0.002)
    fscores = np.array([resultant(b)[0] for b in fine])
    bpm = float(fine[int(np.argmax(fscores))])
    R, phi = resultant(bpm)
    period = 60.0 / bpm
    if fine_onsets is not None and fine_onsets.max() > 0:
        # precise phase: kick onsets at ~3 ms resolution
        fp, fprops = find_peaks(fine_onsets, height=np.percentile(fine_onsets, 90),
                                distance=max(1, int(0.2 * SR / FINE_HOP)))
        ft = fp * FINE_HOP / SR
        fw = fprops["peak_heights"]
        z = np.sum(fw * np.exp(1j * 2 * np.pi * ft / period))
        phi = np.angle(z)
    t0 = (phi % (2 * np.pi)) / (2 * np.pi) * period
    n = int((duration - t0) / period) + 1
    beats = t0 + period * np.arange(n)
    # snap to a whole number when very close, as DAW projects usually use one
    if abs(bpm - round(bpm)) < 0.03:
        bpm_display = float(round(bpm))
    else:
        bpm_display = round(bpm, 2)
    return bpm, bpm_display, float(R), beats


# --------------------------------------------------------------------------- key

def _estimate_key(S_harm):
    chroma = librosa.feature.chroma_stft(S=S_harm ** 2, sr=SR, n_fft=N_FFT, tuning=0.0)
    prof = chroma.mean(axis=1)
    best = (-2.0, 0, "maj")
    for pc in range(12):
        for mode, tmpl in (("maj", KS_MAJ), ("min", KS_MIN)):
            r = np.corrcoef(prof, np.roll(tmpl, pc))[0, 1]
            if r > best[0]:
                best = (r, pc, mode)
    r, pc, mode = best
    name = KEY_NAMES[pc] + (" minor" if mode == "min" else " major")
    camelot = (CAMELOT_MIN if mode == "min" else CAMELOT_MAJ)[pc]
    return {"key": name, "camelot": camelot, "confidence": round(float(r), 2)}


# --------------------------------------------------------------------------- per-bar features

def _rel_level(db_values, span=24.0):
    """Level 0..1 relative to the loud end (95th percentile) of the track."""
    ref = np.percentile(db_values, 95)
    return np.clip((db_values - ref + span) / span, 0.0, 1.0)


def _bar_features(S, S_harm, S_perc, freqs, kick_flux, beats, downbeat_offset, low_env):
    period = float(np.median(np.diff(beats)))
    db_starts = beats[downbeat_offset::4]
    n_bars = len(db_starts) - 1
    n_frames = S.shape[1]
    power = S ** 2
    ph, pp = S_harm ** 2, S_perc ** 2

    total = power.sum(axis=0)
    hats = pp[_band(freqs, 6000, 11000)].sum(axis=0)
    music = ph[_band(freqs, 200, 5000)].sum(axis=0)
    snare = pp[_band(freqs, 1000, 4000)].sum(axis=0)

    win = max(1, int(0.04 * SR / HOP))
    rows = []
    for b in range(n_bars):
        s, e = _frame_of(db_starts[b]), _frame_of(db_starts[b + 1])
        s, e = max(0, s), min(n_frames, max(e, s + 1))
        bar_beats = beats[downbeat_offset + 4 * b: downbeat_offset + 4 * b + 4]
        # kick: peak of the low flux near each beat
        k_vals = []
        prof = np.zeros(4)
        for bt in bar_beats:
            f = int(_frame_of(bt))
            k_vals.append(kick_flux[max(0, f - win): f + win + 1].max(initial=0.0))
            for q in range(4):  # the 4 sixteenths of the beat
                a = int((bt + q * period / 4 + 0.012) * SR / FINE_HOP)
                c = int((bt + (q + 1) * period / 4) * SR / FINE_HOP)
                if a < len(low_env):
                    prof[q] += low_env[a:max(c, a + 1)].mean()
        prof = _db(prof / 4)
        # kick alone: energy falls sixteenth after sixteenth.
        # bass: after the first sixteenth the energy rises again or stays flat.
        rise = max(prof[2] - prof[1], prof[3] - prof[2], prof[3] - prof[1] + 3.0)
        rows.append({
            "kick_raw": float(np.median(k_vals)),
            "bass_db": float(np.max(prof[1:])),
            "bass_rise": float(rise),
            "energy_db": float(_db(total[s:e].mean())),
            "hats_db": float(_db(hats[s:e].mean())),
            "music_db": float(_db(music[s:e].mean())),
            "snare_db": float(_db(snare[s:e].mean())),
        })
    return db_starts, rows


def _choose_downbeat(S, freqs, beats):
    """Pick which of the 4 beats is the downbeat: section changes land on beat 1."""
    power = S ** 2
    bands = [(30, 150), (150, 500), (500, 2000), (2000, 6000), (6000, 12000)]
    feats = []
    for i in range(len(beats) - 1):
        s, e = _frame_of(beats[i]), _frame_of(beats[i + 1])
        e = max(e, s + 1)
        feats.append([_db(power[_band(freqs, lo, hi), s:e].sum(axis=0).mean()) for lo, hi in bands])
    F = np.array(feats)
    if len(F) < 16:
        return 0
    # ignore silence (start/end) and clamp dB: silence creates huge false "changes"
    F = np.maximum(F, F.max() - 60.0)
    loud = F.max(axis=1) > F.max() - 30.0
    nov = np.zeros(len(F))
    for i in range(4, len(F) - 4):
        if loud[i - 4:i + 4].all():
            nov[i] = np.linalg.norm(F[i:i + 4].mean(0) - F[i - 4:i].mean(0))
    peaks, _ = find_peaks(nov, distance=3)
    if len(peaks) < 3:
        return 0
    w = np.minimum(nov[peaks], np.percentile(nov[peaks], 90))
    scores = [float(w[(peaks % 4) == o].sum()) for o in range(4)]
    return int(np.argmax(scores))


# --------------------------------------------------------------------------- sections

SECTION_NAMES = {
    "intro": "Intro", "groove": "Groove", "build": "Build-up", "drop": "Drop",
    "break": "Break", "outro": "Outro",
}


def _phrase_offset(bars):
    """Offset (0..3) of the phrase grid: where the changes land."""
    def vec(b):
        return np.array([b["kick"], b["bass"], b["hats"], b["music"], b["energy"]])
    V = np.array([vec(b) for b in bars])
    n = len(V)
    if n < 16:
        return 0
    nov = np.zeros(n)
    for i in range(1, n):
        nov[i] = np.abs(V[i] - V[i - 1]).sum()
    scores = [nov[o::8].sum() + 0.5 * nov[(o + 4) % 8::8].sum() for o in range(8)]
    return int(np.argmax(scores)) % 4  # blocks use the 4-bar grid


def _label_blocks(bars, block_starts):
    """Label 4-bar blocks, then merge them into sections."""
    blocks = []
    for bs in block_starts:
        seg = bars[bs: bs + 4]
        if not seg:
            continue
        blocks.append({
            "start": bs,
            "len": len(seg),
            "kick": np.mean([b["kick_on"] for b in seg]) >= 0.5,
            "bass": np.mean([b["bass_on"] for b in seg]) >= 0.5,
            "energy": float(np.mean([b["energy"] for b in seg])),
            "hats": float(np.mean([b["hats"] for b in seg])),
            "music": float(np.mean([b["music"] for b in seg])),
            "energy_first": seg[0]["energy"],
            "energy_last": seg[-1]["energy"],
            "hats_first": seg[0]["hats"], "hats_last": seg[-1]["hats"],
            "snare_first": seg[0]["snare"], "snare_last": seg[-1]["snare"],
            "snare_mean": float(np.mean([b["snare"] for b in seg])),
        })
    if not blocks:
        return []
    full = [i for i, b in enumerate(blocks) if b["kick"] and b["bass"]]
    if full:
        first_full, last_full = full[0], full[-1]
        full_energy = np.percentile([blocks[i]["energy"] for i in full], 75)
        full_music = np.percentile([blocks[i]["music"] for i in full], 75)
    else:
        first_full, last_full = len(blocks), -1
        full_energy = full_music = 1.0

    for i, b in enumerate(blocks):
        if i < first_full:
            b["label"] = "intro"
        elif i > last_full:
            b["label"] = "outro"
        elif b["kick"] and b["bass"]:
            peak = b["energy"] >= full_energy - 0.06 and b["music"] >= full_music - 0.12
            b["label"] = "drop" if peak else "groove"
        elif b["kick"]:
            b["label"] = "groove"
        else:
            b["label"] = "break"

    # everything after the last drop is outro
    drops = [i for i, b in enumerate(blocks) if b["label"] == "drop"]
    if drops:
        for b in blocks[drops[-1] + 1:]:
            b["label"] = "outro"

    # build-up: tail of a break (or groove) that rises before a drop/groove.
    def lift(b):
        return (b["energy"] + b["hats"] + b["snare_mean"]) / 3.0

    for b in blocks:
        b.setdefault("snare_mean", (b["snare_first"] + b["snare_last"]) / 2)
    for i in range(1, len(blocks)):
        if blocks[i]["label"] not in ("drop", "groove") or blocks[i - 1]["label"] in ("drop", "groove", "outro"):
            # build with kick: a groove whose highs clearly rise right before a drop
            if blocks[i]["label"] == "drop" and blocks[i - 1]["label"] == "groove":
                p = blocks[i - 1]
                if (p["hats_last"] - p["hats_first"] > 0.2 or p["snare_last"] - p["snare_first"] > 0.25):
                    p["label"] = "build"
            continue
        # walk back through the breakdown that precedes the drop
        j = i - 1
        run = []
        while j >= 0 and blocks[j]["label"] in ("break", "intro"):
            run.append(j)
            j -= 1
        run = run[::-1]
        if not run:
            continue
        base = lift(blocks[run[0]])
        last = blocks[run[-1]]
        grows = (lift(last) - base > 0.1 or last["energy_last"] - last["energy_first"] > 0.08
                 or last["hats_last"] - last["hats_first"] > 0.15)
        if not grows:
            continue
        # all rising blocks at the end become build (max 16 bars)
        k = len(run) - 1
        n = 0
        while k >= 0 and n < 4:
            bk = blocks[run[k]]
            if k < len(run) - 1 and lift(bk) - base <= 0.1 and len(run) > 1:
                break
            if bk["label"] == "intro" and k == 0 and len(run) > 1:
                break
            # an intro with kick that only adds layers (e.g. the clap enters) is not a build
            if bk["kick"] and bk["energy_last"] - bk["energy_first"] <= 0.08 \
                    and bk["hats_last"] - bk["hats_first"] <= 0.15:
                break
            bk["label"] = "build"
            k -= 1
            n += 1

    sections = []
    for b in blocks:
        if sections and sections[-1]["label"] == b["label"]:
            sections[-1]["bars"] += b["len"]
        else:
            sections.append({"label": b["label"], "start_bar": b["start"], "bars": b["len"]})

    # merge sections that are too short (<4 bars) into the previous one
    merged = []
    for s in sections:
        if merged and s["bars"] < 4 and s["label"] != "build":
            merged[-1]["bars"] += s["bars"]
        else:
            merged.append(s)
    return merged


def _section_summary(sec, bars):
    seg = bars[sec["start_bar"]: sec["start_bar"] + sec["bars"]]
    return {
        **sec,
        "name": SECTION_NAMES[sec["label"]],
        "end_bar": sec["start_bar"] + sec["bars"],
        "kick": round(float(np.mean([b["kick_on"] for b in seg])), 2),
        "bass": round(float(np.mean([b["bass_on"] for b in seg])), 2),
        "hats": round(float(np.mean([b["hats"] for b in seg])), 2),
        "music": round(float(np.mean([b["music"] for b in seg])), 2),
        "energy": round(float(np.mean([b["energy"] for b in seg])), 2),
    }


# --------------------------------------------------------------------------- main

def analyze_track(path: str, bpm_hint: float | None = None) -> dict:
    y, _ = librosa.load(path, sr=SR, mono=True)
    duration = len(y) / SR
    if duration < 20:
        raise ValueError("Track too short to analyze its structure (at least 20 seconds are needed).")

    S = np.abs(librosa.stft(y, n_fft=N_FFT, hop_length=HOP)).astype(np.float32)
    freqs = librosa.fft_frequencies(sr=SR, n_fft=N_FFT)
    S_harm, S_perc = librosa.decompose.hpss(S, kernel_size=(17, 17))

    kflux = _kick_flux(S, freqs)
    full_flux = librosa.onset.onset_strength(S=librosa.amplitude_to_db(S), sr=SR)
    low_env = _low_envelope(y)
    bpm, bpm_display, grid_conf, beats = _estimate_grid(
        kflux, full_flux, duration, bpm_hint=bpm_hint, fine_onsets=_fine_kick_onsets(low_env))

    db_off = _choose_downbeat(S, freqs, beats)
    db_starts, raw = _bar_features(S, S_harm, S_perc, freqs, kflux, beats, db_off, low_env)

    # normalize relative to the track
    kick_raw = np.array([r["kick_raw"] for r in raw])
    kick_ref = np.percentile(kick_raw, 90) if len(kick_raw) else 1.0
    kick_lvl = kick_raw / max(kick_ref, 1e-9)
    bass_lvl = _rel_level(np.array([r["bass_db"] for r in raw]), span=30)
    energy_lvl = _rel_level(np.array([r["energy_db"] for r in raw]), span=30)
    hats_lvl = _rel_level(np.array([r["hats_db"] for r in raw]), span=30)
    music_lvl = _rel_level(np.array([r["music_db"] for r in raw]), span=30)
    snare_lvl = _rel_level(np.array([r["snare_db"] for r in raw]), span=30)

    silent = energy_lvl < 0.15
    bars = []
    for i, r in enumerate(raw):
        bars.append({
            "bar": i,
            "time": round(float(db_starts[i]), 3),
            "kick": round(float(min(kick_lvl[i], 1.5)), 2),
            "kick_on": bool(kick_lvl[i] > 0.45 and not silent[i]),
            "bass": round(float(bass_lvl[i]), 2),
            "bass_rise": round(float(r["bass_rise"]), 1),
            "bass_on": bool(bass_lvl[i] > 0.55 and not silent[i]
                            and (kick_lvl[i] <= 0.45 or r["bass_rise"] > -5.0)),
            "hats": round(float(hats_lvl[i]), 2),
            "music": round(float(music_lvl[i]), 2),
            "snare": round(float(snare_lvl[i]), 2),
            "energy": round(float(energy_lvl[i]), 2),
        })

    # skip silent bars at the start and end
    first = 0
    while first < len(bars) and bars[first]["energy"] < 0.15:
        first += 1
    last = len(bars)
    while last > first and bars[last - 1]["energy"] < 0.15:
        last -= 1
    bars = bars[first:last]
    for i, b in enumerate(bars):
        b["bar"] = i
    off = _phrase_offset(bars)
    block_starts = ([0] if off else []) + list(range(off, len(bars), 4))
    # the first block may be short (pickup)
    block_starts = sorted(set(block_starts))
    sections = _label_blocks(bars, block_starts)
    sections = [_section_summary(s, bars) for s in sections]

    # bars without kick inside sections with kick (e.g. the kick drops out before a drop)
    kick_dropouts = []
    for i in range(1, len(bars) - 1):
        if not bars[i]["kick_on"] and bars[i - 1]["kick_on"] and \
                (bars[i + 1]["kick_on"] or (i + 2 < len(bars) and bars[i + 2]["kick_on"])):
            kick_dropouts.append(i)

    key = _estimate_key(S_harm)

    return {
        "file": os.path.basename(path),
        "path": os.path.abspath(path),
        "duration_sec": round(duration, 1),
        "bpm": bpm_display,
        "bpm_exact": round(bpm, 3),
        "grid_confidence": round(grid_conf, 2),
        "first_downbeat_sec": round(float(db_starts[first]) if first < len(db_starts) else 0.0, 3),
        "total_bars": len(bars),
        **key,
        "sections": sections,
        "kick_dropout_bars": kick_dropouts,
        "bars": bars,
    }


def structure_text(a: dict) -> str:
    """Human-readable summary of the structure."""
    lines = [f"{a['file']} — {a['bpm']} BPM, {a['key']} ({a['camelot']}), {a['total_bars']} bars"]
    for s in a["sections"]:
        el = [k for k in ("kick", "bass", "hats", "music") if s[k] >= 0.5]
        lines.append(f"  bar {s['start_bar'] + 1:>3}-{s['end_bar']:>3}  {s['name']:<9} ({s['bars']:>2} bar)  "
                     f"energy {s['energy']:.2f}  [{', '.join(el) or '—'}]")
    if a.get("kick_dropout_bars"):
        lines.append("  kick drops out at bars: " + ", ".join(str(b + 1) for b in a["kick_dropout_bars"]))
    return "\n".join(lines)


def save_analysis(a: dict, out_dir: str) -> str:
    os.makedirs(out_dir, exist_ok=True)
    name = os.path.splitext(a["file"])[0]
    out = os.path.join(out_dir, name + ".json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(a, f, ensure_ascii=False, indent=1)
    return out
