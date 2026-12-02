"""BS.1770 loudness helpers (48 kHz): momentary profile, integrated (gated), true peak (4x oversampled).
python3 audio/tools/loud.py file.wav [--profile]"""
import sys, numpy as np, soundfile as sf
from scipy import signal

def kweight(x, sr=48000):
    assert sr == 48000
    b1 = [1.53512485958697, -2.69169618940638, 1.19839281085285]; a1 = [1.0, -1.69065929318241, 0.73248077421585]
    b2 = [1.0, -2.0, 1.0]; a2 = [1.0, -1.99004745483398, 0.99007225036621]
    return signal.lfilter(b2, a2, signal.lfilter(b1, a1, x, axis=0), axis=0)

def momentary(x, sr=48000, win=0.4, hop=0.1, circular=True):
    y = kweight(np.concatenate([x[-sr:], x]) if circular else x, sr)[sr if circular else 0:]
    p = (y ** 2).sum(1)
    n, h = int(win * sr), int(hop * sr)
    if circular:
        p2 = np.concatenate([p, p[:n]])
    else:
        p2 = p
    c = np.concatenate([[0], np.cumsum(p2)])
    starts = np.arange(0, len(p), h)
    starts = starts[starts + n <= len(p2)]
    ms = (c[starts + n] - c[starts]) / n
    return starts / sr, -0.691 + 10 * np.log10(ms + 1e-20)

def integrated(x, sr=48000):
    t, l = momentary(x, sr, 0.4, 0.1)
    l = l[l > -70]
    if not len(l): return -70
    rel = -0.691 + 10 * np.log10(np.mean(10 ** ((l + 0.691) / 10))) - 10
    g = l[l > rel]
    return -0.691 + 10 * np.log10(np.mean(10 ** ((g + 0.691) / 10)))

def true_peak(x):
    y = signal.resample_poly(np.concatenate([x[-256:], x, x[:256]]), 4, 1, axis=0)
    return 20 * np.log10(np.abs(y).max() + 1e-20)

if __name__ == "__main__":
    x, sr = sf.read(sys.argv[1], always_2d=True)
    print(f"integrated {integrated(x, sr):.2f} LUFS  true peak {true_peak(x):.2f} dBTP  sample peak {20*np.log10(np.abs(x).max()):.2f}")
    if "--profile" in sys.argv:
        t, l = momentary(x, sr)
        for i in range(0, len(t), 5):
            print(f"{t[i]:5.1f} " + " ".join(f"{v:6.1f}" for v in l[i:i+5]))
