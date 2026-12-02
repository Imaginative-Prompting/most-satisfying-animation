"""Build loop.wav (15.000 s, 48 kHz, stereo float) from the real sozu recording, looping by construction.

python3 audio/tools/build_loop.py [--out loop.wav] [--no-master]

Layout (L = loop seconds, R = recording seconds; tok onset R 10.41322 -> L 10.000):
  span B  R = L + 0.41322 for the whole act: steady fill, pour, tok, bounce, the thread into the empty tube.
  span A  the wrap: a passage of steady fill trickle that carries the sound across the loop point, joined to
          span B by equal-power crossfades inside the steady trickle (never near an event). Its level ramps from
          the post-tok trickle level to the pre-pour level, as a filling tube's sound does.
Everything is circular: the buffer is built on a ring, so any tail that crosses 15.000 s is already under 0.000 s.
"""
import argparse, json, os, subprocess, sys
import numpy as np, soundfile as sf
from scipy import signal

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SR, T = 48000, 15.0
N = int(SR * T)
TOK_R = 10.41322           # recording time of the tok onset (measured, audio/timing.json)
TOK_L = 10.0
OFF = TOK_R - TOK_L        # R = L + OFF inside span B

def load(path, sr=SR):
    tmp = os.path.join(ROOT, "audio", "work", os.path.basename(path) + f".{sr}.wav")
    if not os.path.exists(tmp) or os.path.getmtime(tmp) < os.path.getmtime(path):
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", path, "-ar", str(sr),
                        "-af", "aresample=resampler=soxr:precision=28" if False else "anull", "-c:a", "pcm_f32le", tmp], check=True)
    x, s = sf.read(tmp, always_2d=True)
    assert s == sr
    if x.shape[1] == 1:
        x = np.repeat(x, 2, axis=1)
    return x

def ring_add(buf, clip, at_s, gain=None):
    """add clip (n,2) into the ring buffer starting at loop time at_s; gain = per-sample array or scalar"""
    n = len(clip)
    start = int(round(at_s * SR))
    idx = (start + np.arange(n)) % N
    c = clip if gain is None else clip * (gain[:, None] if np.ndim(gain) else gain)
    np.add.at(buf, idx, c)

def eqp(n, rising=True):
    t = (np.arange(n) + 0.5) / n
    return np.sin(t * np.pi / 2) if rising else np.cos(t * np.pi / 2)

# The wrap: calm passages of the steady fill trickle (no droplet clusters, no far call), each placed far (>3 s) from
# where span B plays the same material, the loop point itself inside the calmest one (rec 2.6-4.05).
WRAP_PIECES = [(5.20, 6.15), (2.60, 4.05), (6.75, 8.05), (11.05, 12.00)]


def build(args):
    src = load(os.path.join(ROOT, "assets/audio/src/Shishiodoshi-LS100103.ogg"))
    # cleanup, not processing of the act: below ~110 Hz the field recording is wind/handling rumble (86 % of the fill's
    # power is under 60 Hz, L/R-uncorrelated); the water's body is flat from ~110 to 400 Hz and the tok rings at
    # ~270 Hz. Zero-phase 3rd-order Butterworth applied forward and back: -6 dB at the corner, 36 dB/oct.
    hp = getattr(args, "hp_hz", 100.0)
    if hp:
        b, a = signal.butter(3, hp, "high", fs=SR)
        src = signal.filtfilt(b, a, src, axis=0)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from loud import kweight
    buf = np.zeros((N, 2))
    b0, b1 = args.b0, args.b1          # span B in loop seconds (default R 2.100 .. 14.100)
    X0, X1, XP = args.xf_in, args.xf_out, args.xf_piece
    seg = lambda r0, r1: src[int(round(r0 * SR)):int(round(r1 * SR))]
    pw = lambda y: float((kweight(y) ** 2).sum(1)[SR // 8:].mean())
    B = seg(b0 + OFF, b1 + OFF).copy()
    nb = len(B); g = np.ones(nb)
    g[:int(X0 * SR)] = eqp(int(X0 * SR), True); g[nb - int(X1 * SR):] = eqp(int(X1 * SR), False)
    ring_add(buf, B, b0, g)
    # level path across the wrap: from B's last second to B's first second (K-weighted power, dB)
    lv_end = 10 * np.log10(pw(seg(b1 + OFF - 1.0, b1 + OFF)))
    lv_start = 10 * np.log10(pw(seg(b0 + OFF, b0 + OFF + 1.0)))
    L = b1 - X1                      # A begins where B starts fading out
    L_end = T + b0 + X0              # ... and must cover until B is fully in
    pieces = list(args.pieces)
    span = L_end - L
    placed = []
    for i, (r0, r1) in enumerate(pieces):
        last = i == len(pieces) - 1
        dur = (L_end - L) if last else (r1 - r0)
        if last and r0 + dur > r1 + 0.6:
            raise SystemExit(f"wrap pieces too short by {r0 + dur - r1:.2f} s")
        clip = seg(r0, r0 + dur).copy(); n = len(clip)
        gg = np.ones(n)
        xin = X1 if i == 0 else XP
        xout = X0 if last else XP
        gg[:int(xin * SR)] = eqp(int(xin * SR), True); gg[n - int(xout * SR):] = eqp(int(xout * SR), False)
        u = ((L + dur / 2) - (b1 - X1)) / span
        target = lv_end + (lv_start - lv_end) * u
        gdb = float(np.clip(target - 10 * np.log10(pw(clip)), -4, 4))
        ring_add(buf, clip, L % T, gg * 10 ** (gdb / 20))
        placed.append((round(L % T, 3), round((L + dur) % T, 3), r0, round(r0 + dur, 3), round(gdb, 2)))
        L = L + dur - xout
    print("wrap pieces (L0, L1, R0, R1, gain dB):", placed)
    return buf


def measure(path):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True)
    tail = r.stderr[r.stderr.rfind("Summary:"):]
    I = float(tail.split("I:")[1].split("LUFS")[0]); P = float(tail.split("Peak:")[1].split("dBFS")[0])
    return I, P

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "audio/out/loop_raw.wav"))
    ap.add_argument("--xf-in", type=float, default=0.4)
    ap.add_argument("--xf-out", type=float, default=0.5)
    ap.add_argument("--xf-piece", type=float, default=0.25)
    ap.add_argument("--a-src", type=float, default=4.40)
    ap.add_argument("--b0", type=float, default=1.687)
    ap.add_argument("--b1", type=float, default=13.687)
    a = ap.parse_args()
    a.pieces = WRAP_PIECES
    buf = build(a)
    sf.write(a.out, buf.astype(np.float32), SR, subtype="FLOAT")
    print("wrote", a.out, "peak", np.abs(buf).max(), "loudness/peak", measure(a.out))
