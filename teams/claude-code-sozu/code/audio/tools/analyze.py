"""Spectrogram + band envelopes of a wav, drawn with PIL (no matplotlib here). Usage: analyze.py in.wav out.png [t0 t1]"""
import sys, numpy as np, soundfile as sf
from scipy import signal
from PIL import Image, ImageDraw
path, out = sys.argv[1], sys.argv[2]
x, sr = sf.read(path); m = x.mean(1) if x.ndim > 1 else x
t0 = float(sys.argv[3]) if len(sys.argv) > 3 else 0; t1 = float(sys.argv[4]) if len(sys.argv) > 4 else len(m)/sr
m = m[int(t0*sr):int(t1*sr)]
W, H1, H2 = 1800, 420, 360
f, t, S = signal.spectrogram(m, sr, nperseg=1024, noverlap=1024-max(8, int(len(m)/W)))
db = 10*np.log10(S+1e-14); fmax = 12000; db = db[f <= fmax]
img = np.clip((db+120)/90, 0, 1)
img = (np.flipud(img)*255).astype(np.uint8)
spec = Image.fromarray(img).resize((W, H1)).convert("RGB")
canvas = Image.new("RGB", (W, H1+H2+30), (20, 20, 24)); canvas.paste(spec, (0, 0))
d = ImageDraw.Draw(canvas)
hop = max(1, int(sr*0.004))
def env(sig):
    n = len(sig)//hop; return np.sqrt((sig[:n*hop].reshape(n, hop)**2).mean(1))
bands = [(m, (230, 230, 230)), ]
for (lo_, hi_), col in (((60, 400), (230, 159, 0)), ((400, 2000), (86, 180, 233)), ((2000, None), (0, 158, 115))):
    b, a = signal.butter(4, [lo_, hi_] if hi_ else lo_, btype="band" if hi_ else "high", fs=sr)
    bands.append((signal.filtfilt(b, a, m), col))
for s_, col in bands:
    e = 20*np.log10(env(s_)+1e-9); n = len(e)
    pts = [(i*W/n, H1 + H2*(1-np.clip((v+90)/90, 0, 1))) for i, v in enumerate(e)]
    d.line(pts, fill=col, width=1)
dur = len(m)/sr
step = 0.5 if dur > 4 else 0.1 if dur > 1 else 0.02
k = 0
while k*step <= dur:
    xx = k*step*W/dur; d.line([(xx, 0), (xx, H1+H2)], fill=(70, 70, 80) if k % (2 if step==0.5 else 5) else (120, 120, 130))
    if k % (2 if step == 0.5 else 5) == 0: d.text((xx+2, H1+H2+8), f"{t0+k*step:.2f}", fill=(220, 220, 220))
    k += 1
for dbl in (-20, -40, -60, -80):
    yy = H1 + H2*(1-(dbl+90)/90); d.line([(0, yy), (W, yy)], fill=(60, 60, 60)); d.text((2, yy), str(dbl), fill=(160, 160, 160))
canvas.save(out); print("peak", float(np.abs(x).max()), "dur", len(x)/sr, "sr", sr)
