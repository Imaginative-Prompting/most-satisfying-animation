#!/usr/bin/env python3
"""Check the sound of a finished loop mp4 the way the viewer gets it: decode its audio and measure.

    python3 audio/tools/check_mp4.py loop-16x9.mp4 [loop-9x16.mp4 ...]

For each file: video and audio durations, integrated loudness + true peak (ffmpeg ebur128 on the decoded audio),
the tok's onset time in the decoded audio (must be 10.000 s, i.e. frame 600 at 60 fps), alignment against loop.wav,
and the seam: the decoded audio played twice in a row, the level/spectral jump across the join compared with every
other point in the loop (a join that is louder or brighter than the loop's own moment-to-moment change shows).
"""
import json, os, subprocess, sys
import numpy as np, soundfile as sf
from scipy import signal

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SR = 48000


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,duration,r_frame_rate,"
                        "nb_frames,sample_rate,bit_rate,width,height", "-of", "json", path], capture_output=True, text=True)
    return json.loads(r.stdout)["streams"]


def decode(path):
    out = os.path.join(ROOT, "audio", "work", os.path.basename(path) + ".decoded.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-vn", "-ac", "2", "-ar", str(SR), "-c:a", "pcm_f32le", out],
                   check=True)
    x, sr = sf.read(out, always_2d=True)
    return x


def ebur(path_or_wav):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path_or_wav, "-vn", "-af", "ebur128=peak=true",
                        "-f", "null", "-"], capture_output=True, text=True)
    s = r.stderr[r.stderr.rfind("Summary:"):]
    return float(s.split("I:")[1].split("LUFS")[0]), float(s.split("Peak:")[1].split("dBFS")[0])


def tok_onset(x):
    """the loudest impact in 9.9-10.1 s; its onset = the steepest rise of the 0.5 ms envelope in the 15 ms before
    the peak, walked back to where that rise begins (envelope within 3 dB of its level 2 ms earlier)"""
    m = x.mean(1)
    i0, i1 = int(9.9 * SR), int(10.1 * SR)
    pk = i0 + int(np.argmax(np.abs(m[i0:i1])))
    h = int(0.0005 * SR)
    a = pk - int(0.015 * SR)
    seg = m[a - 4 * h:pk + h]
    env = 20 * np.log10(np.sqrt(np.convolve(seg ** 2, np.ones(h) / h, "same")) + 1e-9)
    d = env[2 * h:] - env[:-2 * h]                       # rise over 1 ms
    j = int(np.argmax(d))
    while j > 0 and d[j - 1] > 3.0:
        j -= 1
    return (a - 4 * h + j + h) / SR


def seam(x):
    """spectral-flux + level change per 10 ms hop over the loop played twice; report the join vs the rest"""
    y = np.concatenate([x, x]).mean(1)
    n = 1024; hop = 480
    f, t, S = signal.stft(y, SR, nperseg=n, noverlap=n - hop, boundary=None)
    A = np.log(np.abs(S) + 1e-7)
    flux = np.sqrt((np.diff(A, axis=1) ** 2).mean(0))
    lvl = 10 * np.log10((np.abs(S) ** 2).sum(0) + 1e-12)
    dl = np.abs(np.diff(lvl))
    tt = t[1:]
    L = len(x) / SR
    j = np.argmin(np.abs(tt - L))
    win = slice(max(0, j - 3), j + 4)
    rest = (np.abs(tt - L) > 0.2) & (tt > 0.2) & (tt < 2 * L - 0.2)
    rank = lambda v, ref: float((ref < v).mean() * 100)
    return dict(join_flux=float(flux[win].max()), flux_pct=rank(flux[win].max(), flux[rest]),
                join_dlevel_db=float(dl[win].max()), dlevel_pct=rank(dl[win].max(), dl[rest]),
                sample_step=float(np.abs(x[0] - x[-1]).max()), median_step=float(np.median(np.abs(np.diff(x, axis=0)))))


def video_seam(path):
    """picture seam: mean |last frame - first frame| (luma) against the loop's own consecutive frame steps"""
    st = [s for s in probe(path) if s["codec_type"] == "video"]
    if not st:
        return None
    w, h = int(st[0]["width"]), int(st[0]["height"])
    sc = max(1, w // 960)
    w2, h2 = w // sc, h // sc
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", f"scale={w2}:{h2}:flags=area", "-f", "rawvideo",
                          "-pix_fmt", "gray", "-"], capture_output=True).stdout
    v = np.frombuffer(raw, np.uint8).reshape(-1, h2, w2).astype(np.int16)
    d = np.array([np.abs(v[i + 1] - v[i]).mean() for i in range(len(v) - 1)])
    seam = float(np.abs(v[0] - v[-1]).mean())
    local = float(np.mean(np.concatenate([d[-3:], d[:3]])))
    return dict(frames=len(v), seam=seam, median_step=float(np.median(d)), ratio=seam / float(np.median(d)),
                local_ratio=seam / local,
                rank=float((d < seam).mean() * 100), end_steps=[round(float(x), 2) for x in d[-3:]],
                start_steps=[round(float(x), 2) for x in d[:3]])


def main():
    ref, _ = sf.read(os.environ.get("LOOP_WAV", os.path.join(ROOT, "loop.wav")), always_2d=True)
    for p in sys.argv[1:]:
        print(f"== {p}")
        for s in probe(p):
            print("  ", {k: v for k, v in s.items() if k != "codec_type"}, s["codec_type"])
        x = decode(p)
        print(f"   decoded audio: {len(x)} samples = {len(x) / SR:.4f} s")
        I, TP = ebur(p)
        print(f"   loudness {I:.1f} LUFS, true peak {TP:.1f} dBTP  ({'OK' if abs(I + 16) <= 1.0 and TP < -1.5 else 'CHECK'})")
        t = tok_onset(x)
        print(f"   tok onset in the mp4's audio: {t:.4f} s  (frame {t * 60:.2f} @60) {'OK' if t and abs(t - 10) < 0.004 else 'OFF'}")
        n = min(len(x), len(ref))
        c = signal.correlate(x[:n, 0], ref[:n, 0], mode="full", method="fft")
        lag = np.argmax(c) - (n - 1)
        print(f"   offset vs loop.wav: {lag} samples ({lag / SR * 1000:.2f} ms)")
        vs = video_seam(p)
        if vs:
            print(f"   picture seam: last->first {vs['seam']:.2f} = x{vs['local_ratio']:.2f} its 6 neighbouring steps "
                  f"({'OK' if vs['local_ratio'] < 1.3 else 'VISIBLE'}; x{vs['ratio']:.2f} the loop's median step); steps before "
                  f"{vs['end_steps']} after {vs['start_steps']}  [{vs['frames']} frames]")
        sm = seam(x[:len(ref)] if len(x) >= len(ref) else x)
        print(f"   seam: flux at join {sm['join_flux']:.3f} (higher than {sm['flux_pct']:.1f}% of the loop), level jump "
              f"{sm['join_dlevel_db']:.2f} dB (higher than {sm['dlevel_pct']:.1f}%), sample step {sm['sample_step']:.4f} "
              f"vs median {sm['median_step']:.4f}")


if __name__ == "__main__":
    main()
