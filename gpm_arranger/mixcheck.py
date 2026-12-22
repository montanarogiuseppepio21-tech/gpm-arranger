"""Mix check: compare the user's bounce with a reference track.

Measures integrated loudness (LUFS), estimated true peak, crest factor, balance over 8 bands
(normalized, so independent of volume) and stereo width per frequency range.
The comparison uses the loudest parts (the drops), where the mix matters most.
"""
from __future__ import annotations

import numpy as np
import pyloudnorm as pyln
import soundfile as sf
from scipy.signal import butter, resample_poly, sosfilt, welch

BANDS = [
    ("sub", 20, 60), ("bass", 60, 150), ("low-mid", 150, 400), ("mid", 400, 1000),
    ("high-mid", 1000, 3000), ("presence", 3000, 6000), ("brilliance", 6000, 12000), ("air", 12000, 20000),
]

ADVICE = {
    ("sub", +1): "too much sub: check the kick tail and the bass sub, try a high-pass on everything else",
    ("sub", -1): "not enough sub: kick or bass do not go low enough (check the bass octave and the kick tuning)",
    ("bass", +1): "boomy bass: kick and bass probably overlap, use sidechain or cut the bass where the kick hits",
    ("bass", -1): "thin bass: the body of kick/bass is weak around 60-150 Hz",
    ("low-mid", +1): "muddy low-mids: cut 200-400 Hz on pads, chords and vocals",
    ("low-mid", -1): "empty low-mids: the mix may sound thin, chords/pads lack body",
    ("mid", +1): "crowded/nasal mids: ease 500 Hz-1 kHz on synths and vocals",
    ("mid", -1): "weak mids: synths/vocals may get lost in a club",
    ("high-mid", +1): "harsh high-mids: 1-3 kHz is tiring, check clap, stabs and vocals",
    ("high-mid", -1): "recessed high-mids: clap and synths may not cut through",
    ("presence", +1): "too much presence: possible harshness on hats/vocals (de-esser or EQ around 4-5 kHz)",
    ("presence", -1): "not enough presence: the mix sounds covered, clap/hats/vocals lack definition",
    ("brilliance", +1): "hats and tops too loud or too bright",
    ("brilliance", -1): "hats/tops too quiet or dark compared to the reference",
    ("air", +1): "too much air: sizzling hats/shakers, check they are not annoying",
    ("air", -1): "missing air: try a gentle shelf above 10-12 kHz on the bus or the hats",
}


def _load(path):
    x, sr = sf.read(path, always_2d=True)
    x = x.astype(np.float64)
    if x.shape[1] == 1:
        x = np.repeat(x, 2, axis=1)
    return x[:, :2], sr


def _loud_windows(x, sr, keep=0.3, win_s=3.0):
    """Audio of the loudest windows (= the drops)."""
    n = int(win_s * sr)
    mono = x.mean(axis=1)
    rms = np.array([np.sqrt(np.mean(mono[i:i + n] ** 2) + 1e-20) for i in range(0, len(mono) - n, n)])
    if len(rms) == 0:
        return x
    thr = np.quantile(rms, 1 - keep)
    parts = [x[i * n:(i + 1) * n] for i, r in enumerate(rms) if r >= thr]
    return np.concatenate(parts, axis=0)


def measure(path: str) -> dict:
    x, sr = _load(path)
    meter = pyln.Meter(sr)
    lufs = float(meter.integrated_loudness(x))
    peak = float(np.max(np.abs(x)))
    up = resample_poly(x, 4, 1, axis=0)
    tp = float(np.max(np.abs(up)))
    loud = _loud_windows(x, sr)
    try:
        lufs_loud = float(meter.integrated_loudness(loud))
    except ValueError:  # too short to measure
        lufs_loud = lufs
    mono = loud.mean(axis=1)
    side = (loud[:, 0] - loud[:, 1]) / 2
    rms = np.sqrt(np.mean(mono ** 2))
    crest = 20 * np.log10(np.max(np.abs(mono)) / max(rms, 1e-12))

    f, pm = welch(mono, fs=sr, nperseg=8192)
    _, ps = welch(side, fs=sr, nperseg=8192)
    total = pm[(f >= 20) & (f < 20000)].sum()
    bands = {}
    bands_abs = {}
    width = {}
    for name, lo, hi in BANDS:
        m = (f >= lo) & (f < min(hi, sr / 2 - 1))
        bands[name] = round(float(10 * np.log10(pm[m].sum() / total + 1e-20)), 1)
        bands_abs[name] = float(10 * np.log10(pm[m].sum() + 1e-20))
        width[name] = round(float(np.clip(ps[m].sum() / (pm[m].sum() + 1e-20), 0, 2)), 2)

    sos = butter(4, 150, btype="lowpass", fs=sr, output="sos")
    lo = sosfilt(sos, loud, axis=0)
    corr_low = float(np.corrcoef(lo[:, 0], lo[:, 1])[0, 1]) if lo.std() > 0 else 1.0
    corr_all = float(np.corrcoef(loud[:, 0], loud[:, 1])[0, 1]) if loud.std() > 0 else 1.0

    return {
        "file": path.replace("\\", "/").split("/")[-1],
        "lufs_integrated": round(lufs, 1),
        "lufs_drops": round(lufs_loud, 1),
        "sample_peak_dbfs": round(20 * np.log10(max(peak, 1e-12)), 2),
        "true_peak_dbtp": round(20 * np.log10(max(tp, 1e-12)), 2),
        "crest_db_drops": round(float(crest), 1),
        "band_balance_db": bands,
        "_band_abs_db": bands_abs,
        "stereo_side_ratio": width,
        "stereo_corr_low": round(corr_low, 2),
        "stereo_corr_full": round(corr_all, 2),
    }


def compare(mix_path: str, ref_path: str, tolerance_db: float = 2.0) -> dict:
    mix, ref = measure(mix_path), measure(ref_path)
    notes = []
    diffs = {}
    # absolute differences re-centered on the median, so one boomy band does not
    # make all the others look weak
    raw = {n: mix["_band_abs_db"][n] - ref["_band_abs_db"][n] for n, _, _ in BANDS}
    med = float(np.median(list(raw.values())))
    for name, _, _ in BANDS:
        d = round(raw[name] - med, 1)
        diffs[name] = d
        if abs(d) >= tolerance_db:
            notes.append({"area": name, "diff_db": d, "severity": "high" if abs(d) >= 2 * tolerance_db else "medium",
                          "advice": ADVICE[(name, 1 if d > 0 else -1)]})

    loud_diff = round(mix["lufs_drops"] - ref["lufs_drops"], 1)
    general = []
    if mix["true_peak_dbtp"] > -0.3:
        general.append(f"True peak at {mix['true_peak_dbtp']} dBTP: risk of clipping when converted, keep the limiter at -1 dBTP or lower.")
    if loud_diff < -4:
        general.append(f"The drops are {abs(loud_diff)} LU below the reference: normal for an unmastered mix; "
                       "the balance comparison below is still valid because it is normalized.")
    elif loud_diff > 1.5:
        general.append(f"The drops are {loud_diff} LU above the reference: probably over-compressed.")
    if mix["crest_db_drops"] < ref["crest_db_drops"] - 3:
        general.append(f"Crest factor {mix['crest_db_drops']} dB vs {ref['crest_db_drops']} dB: the mix is more squashed, transients (kick/clap) lose punch.")
    elif mix["crest_db_drops"] > ref["crest_db_drops"] + 4 and loud_diff > -4:
        general.append("Much peakier than the reference: kick or clap stick out, some compression/clipping on the drum bus would help.")
    if mix["stereo_corr_low"] < 0.85:
        general.append(f"Low end is not mono enough (correlation {mix['stereo_corr_low']}): make it mono below 120-150 Hz (in Ableton: Utility → Bass Mono).")
    if mix["stereo_side_ratio"]["brilliance"] < ref["stereo_side_ratio"]["brilliance"] * 0.5 and ref["stereo_side_ratio"]["brilliance"] > 0.15:
        general.append("Highs much narrower than the reference: widen hats/percs/tops (panning or stereo effects).")
    if mix["stereo_side_ratio"]["mid"] > ref["stereo_side_ratio"]["mid"] * 2 and mix["stereo_side_ratio"]["mid"] > 0.4:
        general.append("Mids much wider than the reference: risk of losing the center and mono compatibility.")

    for m_ in (mix, ref):
        m_.pop("_band_abs_db", None)
    return {"mix": mix, "reference": ref, "band_diff_db": diffs, "loudness_diff_drops_lu": loud_diff,
            "notes": sorted(notes, key=lambda n: -abs(n["diff_db"])), "general": general}


def compare_text(c: dict) -> str:
    m, r = c["mix"], c["reference"]
    lines = [f"Mix {m['file']} vs reference {r['file']}",
             f"  Drop loudness: {m['lufs_drops']} LUFS vs {r['lufs_drops']} LUFS   |   true peak {m['true_peak_dbtp']} dBTP",
             "  Balance (mix - ref, dB):  " + "  ".join(f"{k} {v:+.1f}" for k, v in c["band_diff_db"].items())]
    for g in c["general"]:
        lines.append("  • " + g)
    for n in c["notes"]:
        lines.append(f"  • {n['area']} {n['diff_db']:+.1f} dB: {n['advice']}")
    if not c["general"] and not c["notes"]:
        lines.append("  Balance in line with the reference.")
    return "\n".join(lines)
