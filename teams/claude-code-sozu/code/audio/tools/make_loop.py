#!/usr/bin/env python3
"""Make loop.wav: the real sozu recording wrapped into a 15.000 s ring, the real last drop on its landing sample,
levelled and peak-limited on the ring (so the seam is untouched), written as 48 kHz / 24-bit stereo.

    python3 audio/tools/make_loop.py [--out loop.wav] [--target -16.5]

Sources (all public domain, Wikimedia Commons; see assets/ASSETS-audio.md):
  assets/audio/src/Shishiodoshi-LS100103.ogg      the whole act (trickle, spill, pour, tok, bounce), Fg2, Shisen-do
  assets/audio/src/Water_flowing_pouring_trickling.ogg   one drop into water at rec 18.2598 s (the last drop)
Times: audio/timing.json (measured); the last drop's landing time from the newest scene/cache/vNNN/info.json.
Writes audio/out/report.json (levels, event samples) beside loop.wav.
"""
import argparse, glob, json, os, sys
import numpy as np, soundfile as sf
from scipy import signal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_loop as B
import master as M
from loud import integrated, true_peak, momentary

ROOT = B.ROOT
SR, N = B.SR, B.N
DROP_SRC = os.path.join(ROOT, "assets/audio/src/Water_flowing_pouring_trickling.ogg")
DROP_ONSET = 18.2598      # rec seconds, a single clean drop into water (3.4 kHz bubble ring), 50 dB above the room
DROP_LEN = 0.120


REBOUND_ONSET = 18.6298   # rec seconds: a second, different clean drop from the same recording (for the rebound)


INFO = None  # --info scene/cache/vNNN/info.json pins the sound to a frozen version's water cache


def cache_info():
    if INFO:
        return json.load(open(INFO)), os.path.relpath(INFO, ROOT)
    infos = sorted(glob.glob(os.path.join(ROOT, "scene/cache/v*/info.json")))
    if not infos:
        return {}, None
    return json.load(open(infos[-1])), os.path.relpath(infos[-1], ROOT)


def last_drop_time():
    d, src = cache_info()
    if "last_drop_lands" not in d:
        return None, None
    return float(d["last_drop_lands"]), src


def drop_clip(onset=DROP_ONSET):
    x = B.load(DROP_SRC)
    i0 = int(round((onset - 0.003) * SR))
    c = x[i0:i0 + int(DROP_LEN * SR)].copy()
    b, a = signal.butter(2, 180, "high", fs=SR)          # light cleanup: bucket rumble only
    c = signal.filtfilt(b, a, c, axis=0)
    n = len(c); g = np.ones(n)
    fi = int(0.002 * SR); fo = int(0.050 * SR)
    g[:fi] = np.linspace(0, 1, fi); g[n - fo:] = np.cos(np.linspace(0, np.pi / 2, fo)) ** 2
    c = c * g[:, None]
    m = c.mean(1, keepdims=True)                         # mono source: centred
    return np.repeat(m, 2, axis=1)


def mix_keys(t_drop, a):
    """level (dB), ceiling (dBFS) and limiter release (ms) along the loop. The trickle's droplets are very peaky
    (~25 dB peak-to-loudness), so the bed gets its own low ceiling with a fast release; the pour a little more; only
    the tok may reach the top, held with a slow release so its ring keeps its shape; the knock stays under the tok."""
    bd = a.bed_db
    gain = [(0.0, bd), (7.6, bd), (8.0, a.pour_db), (9.7, a.pour_db), (9.95, a.tok_db), (10.4, a.tok_db), (11.0, bd)]
    cb, cp = a.bed_ceiling, a.pour_ceiling
    ceil = [(0.0, cb), (7.7, cb), (8.0, cp), (9.85, cp), (9.97, -2.0), (10.12, -2.0), (10.2, -5.5), (10.4, -5.5),
            (10.62, cb)]
    if t_drop is not None:  # the last drop's own headroom
        ceil += [(t_drop - 0.05, cb), (t_drop - 0.01, a.drop_peak + 0.5), (t_drop + 0.10, a.drop_peak + 0.5),
                 (t_drop + 0.16, cb)]
        ceil = sorted([k for k in ceil if not (t_drop - 0.05 < k[0] < t_drop + 0.16 and k not in ceil[-4:])])
    rel = [(0.0, 20.0), (9.8, 20.0), (9.95, 140.0), (10.5, 140.0), (10.8, 20.0)]
    return gain, ceil, rel


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "loop.wav"))
    ap.add_argument("--target", type=float, default=-16.8)
    ap.add_argument("--pour-db", type=float, default=-4.0)
    ap.add_argument("--tok-db", type=float, default=-16.0)
    ap.add_argument("--bed-ceiling", type=float, default=-8.0)
    ap.add_argument("--pour-ceiling", type=float, default=-5.0)
    ap.add_argument("--drop-peak", type=float, default=-6.0, help="dBFS peak of the last drop in the final mix")
    ap.add_argument("--no-drop", action="store_true")
    ap.add_argument("--balance-db", type=float, default=1.5, help="+L / -R balance in dB")
    ap.add_argument("--rebound-below", type=float, default=12.0, help="rebound droplet peak, dB under the last drop")
    ap.add_argument("--hp", type=float, default=100.0, help="high-pass on the field recording (Hz): rumble cleanup")
    ap.add_argument("--bed-db", type=float, default=0.0, help="trickle bed level relative to the act (dB)")
    ap.add_argument("--info", default=None, help="water cache info.json of the version being delivered (default: newest)")
    a = ap.parse_args()
    global INFO
    if a.info:
        INFO = os.path.abspath(a.info)

    class Args:  # build_loop defaults
        xf_in, xf_out, xf_piece, b0, b1, pieces = 0.4, 0.5, 0.25, 1.687, 13.687, B.WRAP_PIECES
        hp_hz = a.hp
    raw = B.build(Args)
    # stereo: the recorder heard the thread right of centre (L/R -6 dB) and the tok near centre; in the 16:9 frame
    # the thread falls near centre and the stone sits left of it, so a constant balance moves both where we see them
    bal = 10 ** (np.array([a.balance_db, -a.balance_db]) / 20)
    raw = raw * bal[None, :]
    t_drop, src_info = last_drop_time()
    if a.no_drop:
        t_drop = None
    gain, ceil, rel = mix_keys(t_drop, a)
    rep = {"target": a.target, "gain_keys": gain, "ceiling_keys": ceil, "release_keys": rel}
    # master the act alone first, to learn the gain at the drop's landing
    y0, off, I0, gs0, lev0 = M.master3(raw, gain, ceil, rel, a.target)
    mix = raw
    if t_drop is not None:
        clip = drop_clip()
        auto = 10 ** ((M.curve(N, gain) + lev0) / 20)
        k = int(round(t_drop * SR))
        g_here = auto[k] * 10 ** (off / 20)
        gain_d = 10 ** (a.drop_peak / 20) / (np.abs(clip).max() * g_here)
        mix = raw.copy()
        B.ring_add(mix, clip * gain_d, t_drop)
        rep["last_drop"] = {"t": round(t_drop, 5), "frame60": round(t_drop * 60, 2), "from": src_info,
                            "sample": k, "gain_db": round(20 * np.log10(gain_d), 2)}
        info, _ = cache_info()
        if info.get("rebound_lands") is not None:   # the tiny rebound droplet: a different real drop, quieter
            t_rb = float(info["rebound_lands"]) % 15.0
            c2 = drop_clip(REBOUND_ONSET)
            k2 = int(round(t_rb * SR))
            g2 = auto[k2] * 10 ** (off / 20)
            gain_r = 10 ** ((a.drop_peak - a.rebound_below) / 20) / (np.abs(c2).max() * g2)
            B.ring_add(mix, c2 * gain_r, t_rb)
            rep["rebound_drop"] = {"t": round(t_rb, 5), "frame60": round(t_rb * 60, 2), "sample": k2,
                                   "gain_db": round(20 * np.log10(gain_r), 2)}
    y, off, I, gs, lev = M.master3(mix, gain, ceil, rel, a.target)
    sf.write(a.out, y.astype(np.float32), SR, subtype="PCM_24")
    t, l = momentary(y)
    bedsel = ((t > 0.5) & (t < 7.2)) | ((t > 11.2) & (t < 14.5))
    m = np.abs(y).max(1)
    pk = lambda t0, t1: round(float(20 * np.log10(m[int(t0 * SR):int(t1 * SR)].max())), 2)
    g = 20 * np.log10(gs)
    rep.update(integrated=round(integrated(y), 2), true_peak=round(true_peak(y), 2), offset_db=round(off, 2),
               bed_lufs_m=round(float(np.median(l[bedsel])), 1),
               pour_lufs_m=round(float(np.median(l[(t > 8.0) & (t < 9.6)])), 1),
               peaks_dbfs=dict(tok=pk(10.0, 10.06), knock=pk(10.26, 10.33), pour=pk(8.0, 9.8), bed=pk(0.5, 7.2),
                               drop=pk(t_drop, t_drop + 0.1) if t_drop else None),
               gr_db=dict(tok=round(float(g[int(9.99 * SR):int(10.06 * SR)].min()), 1),
                          bed_median=round(float(np.median(g[int(0.5 * SR):int(7.2 * SR)])), 1),
                          pour_median=round(float(np.median(g[int(8.2 * SR):int(9.6 * SR)])), 1),
                          leveler_min=round(float(lev.min()), 1)),
               wrap_step=float(np.abs(y[0] - y[-1]).max()), median_step=float(np.median(np.abs(np.diff(y, axis=0)))))
    json.dump(rep, open(os.path.join(ROOT, "audio/out/report.json"), "w"), indent=1)
    print({k: rep[k] for k in ("integrated", "true_peak", "bed_lufs_m", "pour_lufs_m", "peaks_dbfs", "gr_db", "last_drop",
                               "rebound_drop") if k in rep})


if __name__ == "__main__":
    main()
