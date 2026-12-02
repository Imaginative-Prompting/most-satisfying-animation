"""Master a loop buffer: level automation (dB keyframes on loop time, cosine-eased, circular) + a circular
true-peak lookahead limiter. Everything wraps, so the seam is untouched by processing.
python3 audio/tools/master.py in.wav out.wav [--target -16] [--ceiling -2.0]"""
import argparse, sys, os
import numpy as np, soundfile as sf
from scipy import signal
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from loud import integrated, true_peak

SR = 48000

def automation(n, keys):
    """keys: list of (t_seconds, dB), circular over the loop; cosine ease between keys"""
    T = n / SR
    ks = sorted(keys)
    ks = [(ks[-1][0] - T, ks[-1][1])] + ks + [(ks[0][0] + T, ks[0][1])]
    t = np.arange(n) / SR
    out = np.empty(n)
    for (t0, d0), (t1, d1) in zip(ks[:-1], ks[1:]):
        sel = (t >= t0) & (t < t1)
        u = (t[sel] - t0) / max(t1 - t0, 1e-9)
        out[sel] = d0 + (d1 - d0) * (0.5 - 0.5 * np.cos(np.pi * u))
    return 10 ** (out / 20)

def limiter(x, ceiling_db=-2.0, look_ms=2.5, rel_ms=140.0, blk=16):
    n = len(x)
    xx = np.concatenate([x, x, x])                     # circular
    os_ = signal.resample_poly(xx, 4, 1, axis=0)
    pk = np.abs(os_).max(1).reshape(-1, 4).max(1)      # per original sample, inter-sample peaks included
    c = 10 ** (ceiling_db / 20)
    g = np.minimum(1.0, c / np.maximum(pk, 1e-12))
    L = int(look_ms * SR / 1000)
    # lookahead min over [k, k+L]
    gm = np.minimum.reduce([np.roll(g, -j) for j in range(0, L + 1)])
    # release (block-rate recursion)
    nb = len(gm) // blk
    gb = gm[:nb * blk].reshape(nb, blk).min(1)
    a = np.exp(-blk / (rel_ms * SR / 1000))
    r = np.empty(nb); cur = 1.0
    for i in range(nb):
        cur = min(gb[i], 1 - (1 - cur) * a)
        r[i] = cur
    gr = np.repeat(r, blk)
    gr = np.concatenate([gr, np.full(len(gm) - len(gr), gr[-1])])
    gr = np.minimum(gr, gm)
    # attack smoothing: mean of the past L samples of gr (each covers the current sample by lookahead)
    k = np.ones(L + 1) / (L + 1)
    gs = np.convolve(gr, k)[:len(gr)]
    gs = np.minimum(gs, gr) if False else gs
    y = xx * gs[:, None]
    return y[n:2 * n], gs[n:2 * n]

def master(x, keys, target=-16.0, ceiling=-2.0, iters=6):
    auto = automation(len(x), keys)
    off = 0.0
    for _ in range(iters):
        y, gs = limiter(x * auto[:, None] * 10 ** (off / 20), ceiling)
        I = integrated(y)
        off += target - I
        if abs(target - I) < 0.05:
            break
    return y, off, I, gs

DEFAULT_KEYS = [
    (0.0, 0.0), (7.55, 0.0), (8.05, -3.0), (10.25, -3.0), (11.0, 0.0),
]

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("inp"); ap.add_argument("out")
    ap.add_argument("--target", type=float, default=-16.0)
    ap.add_argument("--ceiling", type=float, default=-2.0)
    a = ap.parse_args()
    x, sr = sf.read(a.inp, always_2d=True); assert sr == SR
    y, off, I, gs = master(x, DEFAULT_KEYS, a.target, a.ceiling)
    sf.write(a.out, y.astype(np.float32), SR, subtype="PCM_24")
    gr = 20 * np.log10(gs.min())
    print(f"offset {off:+.2f} dB  integrated {I:.2f} LUFS  true peak {true_peak(y):.2f} dBTP  max limiter GR {gr:.1f} dB "
          f"at {np.argmin(gs)/SR:.3f}s")


# ---------------------------------------------------------------- v2: time-varying ceiling and release
def curve(n, keys):
    """circular cosine-eased curve of values (not dB-converted) on loop time"""
    T = n / SR
    ks = sorted(keys)
    ks = [(ks[-1][0] - T, ks[-1][1])] + ks + [(ks[0][0] + T, ks[0][1])]
    t = np.arange(n) / SR
    out = np.empty(n)
    for (t0, d0), (t1, d1) in zip(ks[:-1], ks[1:]):
        sel = (t >= t0) & (t < t1)
        u = (t[sel] - t0) / max(t1 - t0, 1e-9)
        out[sel] = d0 + (d1 - d0) * (0.5 - 0.5 * np.cos(np.pi * u))
    return out


def limiter2(x, ceil_db, rel_ms, look_ms=2.0, blk=8):
    """lookahead true-peak limiter with a per-sample ceiling (dB) and release (ms), circular"""
    n = len(x)
    xx = np.concatenate([x, x, x])
    cd = np.concatenate([ceil_db] * 3); rl = np.concatenate([rel_ms] * 3)
    os_ = signal.resample_poly(xx, 4, 1, axis=0)
    pk = np.abs(os_).max(1).reshape(-1, 4).max(1)
    g = np.minimum(1.0, 10 ** (cd / 20) / np.maximum(pk, 1e-12))
    L = int(look_ms * SR / 1000)
    gm = np.minimum.reduce([np.roll(g, -j) for j in range(0, L + 1)])
    nb = len(gm) // blk
    gb = gm[:nb * blk].reshape(nb, blk).min(1)
    ab = np.exp(-blk / (rl[:nb * blk].reshape(nb, blk).mean(1) * SR / 1000))
    r = np.empty(nb); cur = 1.0
    for i in range(nb):
        cur = min(gb[i], 1 - (1 - cur) * ab[i])
        r[i] = cur
    gr = np.repeat(r, blk)
    gr = np.concatenate([gr, np.full(len(gm) - len(gr), gr[-1])])
    gr = np.minimum(gr, gm)
    gs = np.convolve(gr, np.ones(L + 1) / (L + 1))[:len(gr)]
    y = xx * gs[:, None]
    return y[n:2 * n], gs[n:2 * n]


def master2(x, gain_keys, ceil_keys, rel_keys, target=-16.5, iters=8):
    n = len(x)
    auto = 10 ** (curve(n, gain_keys) / 20)
    cd = curve(n, ceil_keys); rl = curve(n, rel_keys)
    off = 0.0
    for _ in range(iters):
        y, gs = limiter2(x * auto[:, None] * 10 ** (off / 20), cd, rl)
        I = integrated(y)
        if abs(target - I) < 0.05:
            break
        off += target - I
    return y, off, I, gs


def slow_gr(gs, exclude, win_s=0.35, smooth_s=0.25):
    """the limiter's slow (average) gain reduction, as a dB curve, circular; 0 inside the excluded spans"""
    n = len(gs)
    g = 20 * np.log10(np.maximum(gs, 1e-6))
    hop = int(0.01 * SR)
    gb = g[: n // hop * hop].reshape(-1, hop).mean(1)
    k = max(1, int(win_s / 0.01))
    gg = np.concatenate([gb[-k:], gb, gb[:k]])
    from scipy.ndimage import median_filter, uniform_filter1d
    med = median_filter(gg, size=k)
    med = uniform_filter1d(med, size=max(1, int(smooth_s / 0.01)))[k:-k]
    t = np.arange(len(med)) * 0.01
    for a, b in exclude:
        sel = (t > a) & (t < b)
        med[sel] = 0.0
    med = uniform_filter1d(np.concatenate([med[-20:], med, med[:20]]), size=20)[20:-20]
    out = np.interp(np.arange(n) / SR, t, med, period=n / SR)
    return np.minimum(out, 0.0)


def master3(x, gain_keys, ceil_keys, rel_keys, target=-17.0, exclude=((7.5, 11.2),)):
    """master2 plus a leveler: the bed's average limiting is moved into slow level automation"""
    n = len(x)
    y, off, I, gs = master2(x, gain_keys, ceil_keys, rel_keys, target)
    lev = slow_gr(gs, exclude)
    auto = 10 ** ((curve(n, gain_keys) + lev) / 20)
    cd = curve(n, ceil_keys); rl = curve(n, rel_keys)
    for _ in range(8):
        y, gs = limiter2(x * auto[:, None] * 10 ** (off / 20), cd, rl)
        I = integrated(y)
        if abs(target - I) < 0.05:
            break
        off += target - I
    return y, off, I, gs, lev
