#!/usr/bin/env python3
"""Making-of, reworked 1 Dec 2026 (second cut, after the director's notes): the idea with the knock up front, the
build going up fast, then four decisions. CPU only (PIL + ffmpeg), no sound track.

    python3 tools/makingof_compose.py <out.mp4> [--frames a:b] [--stills <dir> <k,k,k>]

Everything is cut from files already in this folder: the finished loop's frames (renders/v2_16x9), the first full
render (renders/v1_16x9, even frames), the timelapse's own clay-view frames and lens stills (timelapse/frames, through
tools/timelapse_compose.py), and two stills through the 16:9 lens from saved steps 15 and 16 (renders/makingof,
rendered by tools/makingof_stills.py). The sound's waveform is drawn from loop.wav."""
import os, sys, json, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import timelapse_compose as tc

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H, FPS = 1920, 1080, 30
DUR = 53.0
N = int(DUR * FPS)
SANS = "/System/Library/Fonts/SFNS.ttf"
ORANGE = (230, 159, 0)          # Okabe-Ito orange: reads for every kind of colour vision on a dark band


def font(size):
    return ImageFont.truetype(SANS, size)


_cache = {}


def png(path):
    """load a frame once and keep the last few (dissolves ask for the same ones twice)"""
    if path not in _cache:
        if len(_cache) > 6:
            _cache.pop(next(iter(_cache)))
        _cache[path] = Image.open(os.path.join(HERE, path)).convert("RGB")
    return _cache[path]


def v2(n):
    return png(f"renders/v2_16x9/f_{n % 900:04d}.png")


def v1(n):
    n = (n // 2 * 2) % 900          # only the even frames of the first version were rendered
    return png(f"renders/v1_16x9/f_{n:04d}.png")


def crop(im, box, push=0.0):
    """box = (x0, y0, x1, y1) in source pixels, 16:9; push 0..1 tightens it a little toward its centre"""
    x0, y0, x1, y1 = box
    cx, cy, w, h = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0), (y1 - y0)
    s = 1.0 - 0.05 * push
    w, h = w * s, h * s
    return im.resize((W, H), Image.LANCZOS, box=(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2))


def label(im, text, alpha=1.0, y=944, size=62):
    """a caption at the bottom left on a soft dark plate; the top left 560 x 140 is never drawn on"""
    if alpha <= 0:
        return im
    f = font(size)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    bb = d.textbbox((0, 0), text, font=f)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    x = 64
    d.rounded_rectangle((x - 22, y - 16, x + tw + 26, y + th + 30), radius=16, fill=(0, 0, 0, int(150 * alpha)))
    d.text((x, y - bb[1] + 4), text, font=f, fill=(250, 248, 240, int(255 * alpha)))
    out = im.convert("RGBA")
    out.alpha_composite(lay)
    return out.convert("RGB")


# ---- the recording's waveform (drawn once) -------------------------------------------------------------
WX0, WX1, WY0, WY1 = 64, W - 64, 868, 1040


def make_wave():
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", os.path.join(HERE, "loop.wav"), "-ac", "1", "-f", "f32le", "-"],
                         capture_output=True).stdout
    x = np.abs(np.frombuffer(raw, np.float32))
    cols = WX1 - WX0
    env = np.array([np.sqrt((x[int(i * len(x) / cols):int((i + 1) * len(x) / cols)] ** 2).mean()) for i in range(cols)])
    env = (env / env.max()) ** 0.6                      # loudness per column, eased so the quiet trickle still shows
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    d.rounded_rectangle((WX0 - 22, WY0 - 14, WX1 + 22, WY1 + 14), radius=16, fill=(0, 0, 0, 165))
    mid, half = (WY0 + WY1) // 2, (WY1 - WY0) // 2 - 6
    for i, e in enumerate(env):
        hh = max(1, int(e * half))
        d.line((WX0 + i, mid - hh, WX0 + i, mid + hh), fill=(250, 248, 240, 235))
    return lay


WAVE = None


def wave_overlay(im, loop_t, alpha):
    global WAVE
    if alpha <= 0:
        return im
    if WAVE is None:
        WAVE = make_wave()
    lay = WAVE.copy()
    d = ImageDraw.Draw(lay)
    x = WX0 + (loop_t % 15.0) / 15.0 * (WX1 - WX0)
    d.rectangle((x - 3, WY0 - 10, x + 3, WY1 + 10), fill=ORANGE + (255,))
    if alpha < 1:
        lay.putalpha(lay.getchannel("A").point(lambda v: int(v * alpha)))
    out = im.convert("RGBA")
    out.alpha_composite(lay)
    return label(out.convert("RGB"), "A real one, recorded in Kyoto in 2008", alpha, y=758)


def ramp(t, a, b):
    """0 before a, 1 after b, smooth between"""
    if t <= a:
        return 0.0
    if t >= b:
        return 1.0
    u = (t - a) / (b - a)
    return u * u * (3 - 2 * u)


# ---- the timelapse's own pictures: the clay view of saved steps 1-20, and the lens stills of steps 22-45 ------
TL = None


def timeline():
    global TL
    if TL is None:
        plan = json.load(open(tc.PLAN))
        tc.WITNESS_TAG = tc.cam_tag(plan.get("witness_cam_b", plan["witness_cam"]))
        tc.BG = tc.background()
        sched = json.load(open(os.path.join(HERE, "timelapse", "schedule_compose.json")))
        TL = tc.Timeline(sched["nos"], sched["duration_s"], sched["fps"], plan)
    return TL


def clay1(k):
    """frame k (0..719) of the timelapse's first 24 s: Blender's solid view of the set as each saved step arrives"""
    tl = timeline()
    i, w = tl.at(k)
    m = tc.main_image(tl, i, k)
    if w > 0 and i + 1 < tl.a_end:                       # never into the next phase's lens still
        m2 = tc.main_image(tl, i + 1, k)
        if m2 is not None:
            m = Image.blend(m, m2, w)
    return m


def clay(kf, spread=1.8):
    """the same, sped up: three source frames averaged around kf, so the orbit has motion blur and a new step
    arrives over a few frames, never in one"""
    ks = [int(round(min(max(kf + d, 0), 719))) for d in (-spread, 0.0, spread)]
    a = np.mean([np.asarray(clay1(k), np.float32) for k in ks], axis=0)
    return Image.fromarray(np.clip(a + 0.5, 0, 255).astype(np.uint8), "RGB")


# the lens stills that differ visibly and get steadily closer to the finished picture (steps 23, 25, 27, 31, 34, 38)
LENS = [f"timelapse/frames/stills/{n:04d}-lens-eevee-100.png" for n in (23, 25, 27, 31, 34, 38)]

# ---- the pieces: each takes the video time in seconds and returns (frame, caption or None) ------------------
FENCE_BEFORE = "renders/makingof/0015-lens-100.png"
FENCE_AFTER = "renders/makingof/0016-lens-100.png"
BOX_FULL = (0, 0, W, H)
BOX_WATER_BEFORE = (500, 330, 1780, 1050)       # the pour in step 15's frame
BOX_WATER_AFTER = (420, 300, 1700, 1020)        # the pour in the finished frame
BOX_DROP = (380, 190, 1660, 910)                # the lip and where the drop lands, same camera in both versions


def seg_open(t):
    """the finished loop in real time, opened 3 s before it starts to tip: the knock is at 6.5 s, then the quiet"""
    return v2(int(round(t * FPS)) * 2 + 210), None


def seg_clay(t):
    """saved steps 1-20 in Blender's solid view: 24 s of the timelapse in 4.6 s. It holds on the empty file while it
    dissolves in and on the last frame while it dissolves out, so nothing pops inside a dissolve"""
    if t <= 11.5:
        return clay1(0), None                            # the empty file
    kf = 45 + min((t - 11.5) / 4.5, 1.0) * (719 - 45)    # from the first blocks to the whole garden
    im = clay(kf)
    if t < 12.0:                                         # the first blocks come up out of the empty file slowly
        im = Image.blend(clay1(0), im, ramp(t, 11.5, 12.0))
    return im, None


def seg_lens(t):
    """the build goes on through the 16:9 lens: six saved steps, each melting slowly into the next"""
    p = min(max((t - 16.45) / (19.4 - 16.45), 0.0), 1.0) * (len(LENS) - 1)
    i = min(int(p), len(LENS) - 2)
    u = p - i
    return Image.blend(png(LENS[i]), png(LENS[i + 1]), u * u * (3 - 2 * u)), None


def montage_caption(im, t):
    """the two captions over the build, by the clock, so the second is up for the whole typewriter line"""
    im = label(im, "Our saved steps, in order", ramp(t, 11.3, 11.6) * (1 - ramp(t, 14.5, 14.8)))
    return label(im, "Also considered: a typewriter, a hand loom", ramp(t, 15.0, 15.3) * (1 - ramp(t, 19.3, 19.6)))


def seg_recording(t):
    """back to the finished loop for the first time, with the recording under it: the knock is at 27.6 s"""
    im = v2(int(round(t * FPS)) * 2 - 1056)
    return wave_overlay(im, t - 17.6, ramp(t, 20.0, 20.5)), None


def seg_fence_before(t):
    return crop(png(FENCE_BEFORE), BOX_FULL, ramp(t, 28.1, 35.3)), "Before: a tall fence right behind it"


def seg_fence_after(t):
    return crop(png(FENCE_AFTER), BOX_FULL, ramp(t, 28.1, 35.3)), "After: a low fence, further back"


def seg_water_before(t):
    return crop(png(FENCE_BEFORE), BOX_WATER_BEFORE, ramp(t, 34.9, 38.6)), "First try"


def seg_water_after(t):
    n = 468 + int(round((t - 38.2) * FPS))               # every rendered frame, so the pour plays at half speed
    return crop(v2(n), BOX_WATER_AFTER), "Finished, at half speed"


def seg_drop_before(t):
    n = int(round((9.6 + (t - 43.0)) * 60))              # real time: the knock at 43.4 s, the drop lost by 44.2 s
    return crop(v1(n), BOX_DROP), "First version"


def seg_drop_after(t):
    n = 696 + int(round((t - 50.9) * FPS))               # every rendered frame (half speed): knock 47.7 s, lets go 50.9 s, lands 51.6 s
    return crop(v2(n), BOX_DROP), "Final version, at half speed"


# (piece, from second, to second); neighbours overlap, and the overlap is the dissolve
PIECES = [
    (seg_open, 0.0, 11.4),
    (seg_clay, 11.0, 16.4),
    (seg_lens, 16.0, 19.9),
    (seg_recording, 19.5, 28.5),
    (seg_fence_before, 28.1, 31.7),
    (seg_fence_after, 31.1, 35.3),
    (seg_water_before, 34.9, 38.6),
    (seg_water_after, 38.2, 43.2),
    (seg_drop_before, 42.8, 47.2),
    (seg_drop_after, 46.8, DUR + 1),
]


def frame(k):
    t = k / FPS
    live = [(f, a, b) for f, a, b in PIECES if a <= t < b]
    im, txt = live[0][0](t)
    if len(live) > 1:                                    # inside an overlap: dissolve to the later piece
        f2, a2, _ = live[1]
        b1 = live[0][2]
        im2, txt2 = f2(t)
        im = Image.blend(im, im2, ramp(t, a2, b1))
        u = (t - a2) / (b1 - a2)                         # captions change one after the other, never on top of each other
        if txt:
            im = label(im, txt, 1 - ramp(u, 0.0, 0.4))
        if txt2:
            im = label(im, txt2, ramp(u, 0.6, 1.0))
    elif txt:
        im = label(im, txt, 1.0)
    if 11.0 < t < 20.0:
        im = montage_caption(im, t)
    if t < 0.4:                                          # up from black
        im = Image.blend(Image.new("RGB", (W, H), (0, 0, 0)), im, ramp(t, 0.0, 0.4))
    return im


def main():
    out = sys.argv[1]
    if "--stills" in sys.argv:                           # single frames for checking, no video
        i = sys.argv.index("--stills")
        d, ks = sys.argv[i + 1], [int(x) for x in sys.argv[i + 2].split(",")]
        os.makedirs(d, exist_ok=True)
        for k in ks:
            frame(k).save(os.path.join(d, f"k{k:04d}.png"))
        return
    a, b = 0, N
    if "--frames" in sys.argv:
        a, b = [int(x) for x in sys.argv[sys.argv.index("--frames") + 1].split(":")]
    enc = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
         "-an", "-vf", "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p,"
                       "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv",
         "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p", "-r", str(FPS),
         "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
         "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    for k in range(a, b):
        enc.stdin.write(frame(k).tobytes())
        if k % 150 == 0:
            print(f"frame {k}/{b}", flush=True)
    enc.stdin.close()
    enc.wait()
    print("wrote", out, f"{(b - a) / FPS:.2f}s")


if __name__ == "__main__":
    main()
