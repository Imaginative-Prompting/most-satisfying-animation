#!/usr/bin/env python3
"""The timelapse film, in two halves: plan what to render, then compose (CPU only: PIL frames piped to ffmpeg).

  python3 tools/timelapse_compose.py plan    [--duration 62] [--upto NNNN]   -> timelapse/schedule.json
  (render)  python3 tools/q.py --label "timelapse" --bucket timelapse -- \\
            /opt/homebrew/bin/blender -b --factory-startup --python tools/timelapse_render.py
  python3 tools/timelapse_compose.py compose [--out timelapse-16x9.mp4] [--finale loop-16x9.mp4]

The film shows every saved step in order, about a second each, each dissolving into the next:
  A  first third: Blender's solid (clay) view of the whole set from outside, the camera orbiting slowly, every frame
     rendered; both shot cameras stand in the set as proxies with their frustums (orange 16:9, blue 9:16).
     Inset: the view through the 16:9 lens, rendered.
  B  middle: the orbit comes to rest and the clay view gives way to the rendered set (EEVEE), a slow push-in.
  C  last third: the lens view takes over the frame; the set becomes the inset.
  finale (--finale): the last lens still dissolves into the finished loop itself, playing.
Caption: step number, clock time, what changed. A thin bar along the bottom is the six hours.
"""
import argparse, hashlib, json, math, os, re, subprocess, sys, textwrap
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FR = os.path.join(ROOT, "timelapse", "frames")
STEPS_DIR = os.path.join(ROOT, "timelapse", "steps")
STEPS_MD = os.path.join(ROOT, "timelapse", "steps.md")
PLAN = os.path.join(ROOT, "timelapse", "plan.json")
SCHED = os.path.join(ROOT, "timelapse", "schedule.json")
W, H = 1920, 1080
SANS = "/System/Library/Fonts/SFNS.ttf"
MONO = "/System/Library/Fonts/SFNSMono.ttf"
START, END = "15:33:08", "21:33:08"
ORANGE, BLUE = (230, 159, 0), (86, 180, 233)


# ---------------------------------------------------------------- timeline
def read_steps():
    rows = {}
    for line in open(STEPS_MD):
        m = re.match(r"\s*(\d{4})\s*\|\s*([\d:]+)\s*\|\s*([^|]*)\|\s*(.*)$", line)
        if m:
            rows[int(m.group(1))] = {"clock": m.group(2).strip(), "who": m.group(3).strip(), "what": m.group(4).strip()}
    return rows


def step_files():
    out = {}
    for f in os.listdir(STEPS_DIR):
        if f.endswith(".blend") and f[:4].isdigit():
            out[int(f[:4])] = f
    return out


class Timeline:
    """Step i occupies frames [starts[i], starts[i+1]). Phase A (the clay orbit) can be pinned in plan.json with
    "phase_a_last_step" + "phase_a_seconds": its frames then never change as later steps arrive, so its renders stay
    cached; the later steps share the rest of the duration."""

    def __init__(self, nos, duration, fps, plan):
        self.nos, self.fps = nos, fps
        self.n = len(nos)
        self.total = int(round(duration * fps))
        self.plan = plan
        last_a = plan.get("phase_a_last_step")
        if last_a:
            self.a_end = max(1, sum(1 for x in nos if x <= last_a))
            ka = int(round(plan.get("phase_a_seconds", 22.0) * fps))
            rest = self.n - self.a_end
            if rest == 0:  # only phase-A steps exist so far: the film is just phase A
                self.total = ka
            per_a = ka / self.a_end
            per_r = (self.total - ka) / max(rest, 1)
            self.starts = [int(round(i * per_a)) for i in range(self.a_end)] + \
                          [int(round(ka + j * per_r)) for j in range(rest)] + [self.total]
        else:
            self.a_end = max(1, int(round(self.n * plan.get("phase_a", 0.36))))
            per = self.total / self.n
            self.starts = [int(round(i * per)) for i in range(self.n)] + [self.total]
        rest = self.n - self.a_end
        self.c_start = min(self.n, max(self.a_end, self.a_end + int(round(rest * plan.get("phase_b_of_rest", 0.42)))))
        shortest = min(self.starts[i + 1] - self.starts[i] for i in range(self.n))
        self.xf = int(min(plan.get("xfade", 0.30) * fps, shortest * 0.45))
        self.per = self.total / self.n

    def phase(self, i):
        return "A" if i < self.a_end else ("B" if i < self.c_start else "C")

    def slot(self, i):
        return self.starts[i], self.starts[i + 1]

    def at(self, k):
        """step index shown at frame k, and the blend weight toward the next step"""
        i = max(0, min(int(np.searchsorted(self.starts, k, side="right")) - 1, self.n - 1))
        s0, s1 = self.slot(i)
        w = 0.0
        if i + 1 < self.n and k >= s1 - self.xf:
            w = (k - (s1 - self.xf) + 0.5) / self.xf
            w = w * w * (3 - 2 * w)
        return i, w

    def orbit_cam(self, k):
        """phase A: starts close on the sozu and pulls back while orbiting, coming to rest exactly on the plan's
        witness camera (the whole set, both shot cameras in it) at the end of phase A"""
        wc = self.plan["witness_cam"]
        oc = self.plan.get("orbit_start", {"target": [0.1, 0.0, 0.42], "radius": 2.3, "height": 1.15, "lens": 32.0,
                                           "deg": 60.0})
        t1 = np.array(wc["target"], float)
        end = np.array(wc["loc"], float) - t1
        r1 = math.hypot(end[0], end[1]); th1 = math.atan2(end[1], end[0]); h1 = end[2]
        ka = self.slot(self.a_end - 1)[1]
        u = min(max(k / max(ka - 1, 1), 0.0), 1.0)
        e = u * u * (3 - 2 * u)                       # ease in and out: starts and settles gently
        t0 = np.array(oc["target"], float)
        tgt = t0 + (t1 - t0) * e
        th = th1 - math.radians(oc["deg"]) * (1 - e)
        r = oc["radius"] + (r1 - oc["radius"]) * e
        h = oc["height"] + (h1 - oc["height"]) * e
        lens = oc["lens"] + (wc["lens"] - oc["lens"]) * e
        loc = tgt + np.array([r * math.cos(th), r * math.sin(th), h])
        return {"loc": [round(float(x), 5) for x in loc], "target": [round(float(x), 5) for x in tgt],
                "lens": round(float(lens), 4)}


def cam_tag(c):
    return hashlib.md5(json.dumps(c, sort_keys=True).encode()).hexdigest()[:6]


def orbit_name(k, no, cam):
    return f"orbit/k{k:05d}-s{no:04d}-{cam_tag(cam)}.webp"


WITNESS_TAG = ""


def still_name(no, view, look, scale):
    tag = f"-{WITNESS_TAG}" if view == "witness" and WITNESS_TAG else ""
    return f"stills/{no:04d}-{view}-{look}-{int(round(scale * 100))}{tag}.png"


def stills_for(tl, i):
    """(main view, inset view) stills for step i by phase"""
    no = tl.nos[i]
    ph = tl.phase(i)
    if ph == "A":
        return None, ("lens", "eevee", 0.5)
    # after phase A both views are rendered full size, so a step's renders don't depend on where the B/C split
    # finally falls: they can be rendered as the steps arrive and stay cached
    if ph == "B":
        return ("witness", "eevee", 1.0), ("lens", "eevee", 1.0)
    # the set inset beside the rendered lens view is Blender's solid (clay) view: seen from above, the rendered
    # mirror pond only reflects a white sky, while in clay the pond, the act and both camera proxies read at a glance
    return ("lens", "eevee", 1.0), ("witness", "solid", 1.0)


def make_schedule(tl, files):
    sched = {"steps": [], "duration_frames": tl.total, "fps": tl.fps, "nos": tl.nos}
    for i, no in enumerate(tl.nos):
        jobs = []
        s0, s1 = tl.slot(i)
        if tl.phase(i) == "A":
            k0 = max(0, s0 - tl.xf) if i > 0 else 0
            for k in range(k0, s1):
                cam = tl.orbit_cam(k)
                jobs.append({"kind": "orbit", "view": "witness", "look": "solid", "cam": cam, "format": "WEBP",
                             "out": orbit_name(k, no, cam)})
        for st in stills_for(tl, i):
            if st:
                v, lk, sc = st
                j = {"kind": "still", "view": v, "look": lk, "scale": sc, "out": still_name(no, v, lk, sc)}
                if v == "witness":
                    j["cam"] = tl.plan.get("witness_cam_b", tl.plan["witness_cam"])
                jobs.append(j)
        # the step before the first B step dissolves into a rendered witness still (A -> B handover)
        if i == tl.a_end - 1 and tl.a_end < tl.n:
            pass
        sched["steps"].append({"step": no, "file": files[no], "jobs": jobs})
    return sched


# ---------------------------------------------------------------- drawing
def font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


def secs(clock):
    h, m, s = (int(x) for x in clock.split(":"))
    return h * 3600 + m * 60 + s


def background():
    g = np.linspace(0, 1, H)[:, None]
    top, bot = np.array([62, 62, 64]), np.array([40, 40, 42])
    a = (top * (1 - g) + bot * g)[:, None, :].repeat(W, 1)
    return Image.fromarray(a.astype(np.uint8).squeeze(), "RGB")


BG = None
CACHE = {}


def grid_layer(grid):
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    for ln in grid:
        pts = [(x * W, y * H) for x, y in ln["pts"]]
        if ln["axis"] == "x":
            col, w = (*ORANGE, 150), 2
        elif ln["axis"] == "y":
            col, w = (*BLUE, 150), 2
        else:
            col, w = ((90, 90, 94, 255) if ln["major"] else (74, 74, 78, 255)), 1
        d.line(pts, fill=col, width=w)
    return lay


def load(rel):
    if rel in CACHE:
        return CACHE[rel]
    p = os.path.join(FR, rel)
    if not os.path.exists(p):
        return None
    im = Image.open(p)
    im.load()
    if im.size != (W, H):
        im = im.resize((W, H), Image.LANCZOS)
    if im.mode == "RGBA":  # Workbench with transparent film: Blender's backdrop + projected floor grid underneath
        base = BG.copy().convert("RGBA")
        side = os.path.splitext(p)[0] + ".json"
        if os.path.exists(side):
            base.alpha_composite(grid_layer(json.load(open(side)).get("grid", [])))
        base.alpha_composite(im)
        im = base.convert("RGB")
    else:
        im = im.convert("RGB")
    CACHE[rel] = im
    if len(CACHE) > 16:
        CACHE.pop(next(iter(CACHE)))
    return im


def push(im, s, cx=0.5, cy=0.46):
    if s <= 1.0005:
        return im
    w, h = int(round(W * s)), int(round(H * s))
    big = im.resize((w, h), Image.BICUBIC)
    x0, y0 = int((w - W) * cx), int((h - H) * cy)
    return big.crop((x0, y0, x0 + W, y0 + H))


def draw_inset(frame, im, label, color):
    iw = int(W * 0.30); ih = int(iw * 9 / 16)
    x0, y0 = W - iw - 40, 40
    sm = im.resize((iw, ih), Image.LANCZOS)
    sh = Image.new("RGBA", (iw + 40, ih + 40), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rectangle((20, 20, iw + 20, ih + 20), fill=(0, 0, 0, 130))
    sh = sh.filter(ImageFilter.GaussianBlur(10))
    frame.paste(sh, (x0 - 20, y0 - 12), sh)
    frame.paste(sm, (x0, y0))
    d = ImageDraw.Draw(frame)
    d.rectangle((x0 - 1, y0 - 1, x0 + iw, y0 + ih), outline=(235, 235, 235), width=2)
    f = font(SANS, 22)
    tw = d.textlength(label, font=f)
    d.rectangle((x0, y0 + ih - 34, x0 + tw + 26, y0 + ih), fill=(20, 20, 22))
    d.rectangle((x0, y0 + ih - 34, x0 + 5, y0 + ih), fill=color)
    d.text((x0 + 14, y0 + ih - 30), label, font=f, fill=(235, 235, 235))


SCRIM = None


def caption(frame, no, row, t_clock, marks):
    global SCRIM
    if SCRIM is None:
        a = np.linspace(0, 175, 270).astype(np.uint8)
        SCRIM = Image.fromarray(np.repeat(a[:, None], W, 1))
    frame.paste(Image.new("RGB", (W, 270), (8, 8, 10)), (0, H - 270), SCRIM)
    d = ImageDraw.Draw(frame, "RGBA")
    x = 64
    d.text((x, H - 182), f"{no:04d}", font=font(MONO, 60), fill=(245, 245, 245))
    d.text((x + 176, H - 166), row.get("clock", ""), font=font(MONO, 26), fill=(200, 200, 200))
    what = re.sub(r"^\w:\s*", "", row.get("what", ""))
    low = what.lower()
    tag = None
    if re.match(r"(attempt|try|tried)\b", low):
        tag, col = "ATTEMPT", BLUE
    elif re.match(r"(thrown away|reverted|undone|undo|rolled back|abandoned|back out)\b", low):
        tag, col = "THROWN AWAY", BLUE
    elif re.match(r"(fix|fixed)\b", low):
        tag, col = "FIX", ORANGE
    if tag:
        f = font(SANS, 20)
        tw = d.textlength(tag, font=f)
        d.rounded_rectangle((x + 176, H - 128, x + 176 + tw + 20, H - 100), radius=6, fill=(*col, 235))
        d.text((x + 186, H - 126), tag, font=f, fill=(15, 15, 18))
        what = re.sub(r"^(attempt|fix)\s*[:-]\s*", "", what, flags=re.I)
    lines = textwrap.wrap(what, 86)
    if len(lines) > 2:
        lines = lines[:2]
        lines[-1] = lines[-1].rstrip(" ,;:-") + "…"
    for i, ln in enumerate(lines):
        d.text((x + 330, H - 182 + i * 44), ln, font=font(SANS, 34), fill=(240, 240, 240))
    y = H - 46
    x0, x1 = 64, W - 64
    d.line((x0, y, x1, y), fill=(255, 255, 255, 70), width=2)
    span = secs(END) - secs(START)
    for c in marks:
        xx = x0 + (x1 - x0) * min(max((secs(c) - secs(START)) / span, 0), 1)
        d.line((xx, y - 5, xx, y + 5), fill=(255, 255, 255, 90), width=1)
    xx = x0 + (x1 - x0) * min(max((t_clock - secs(START)) / span, 0), 1)
    d.line((x0, y, xx, y), fill=(*ORANGE, 255), width=4)
    d.ellipse((xx - 7, y - 7, xx + 7, y + 7), fill=(*ORANGE, 255))
    d.text((x0, y + 10), START[:5], font=font(MONO, 20), fill=(190, 190, 190))
    d.text((x1 - 60, y + 10), END[:5], font=font(MONO, 20), fill=(190, 190, 190))


def title(frame, alpha):
    if alpha <= 0:
        return
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    f1 = font(SANS, 66); f2 = font(SANS, 30)
    t1 = "Sōzu — made in Blender"; t2 = "every saved step, in the order it happened"
    a = int(255 * alpha)
    d.text(((W - d.textlength(t1, font=f1)) / 2, H * 0.38), t1, font=f1, fill=(245, 245, 245, a))
    d.text(((W - d.textlength(t2, font=f2)) / 2, H * 0.38 + 94), t2, font=f2, fill=(215, 215, 215, a))
    frame.paste(lay, (0, 0), lay)


def main_image(tl, i, k):
    no = tl.nos[i]
    ph = tl.phase(i)
    if ph == "A":
        im = load(orbit_name(k, no, tl.orbit_cam(k)))
        if im is None:  # frame outside this step's rendered range (should not happen): nearest still
            im = load(still_name(no, "lens", "eevee", 0.5))
        return im
    v, lk, sc = stills_for(tl, i)[0]
    im = load(still_name(no, v, lk, sc))
    if im is None:
        return None
    # slow push-in across each of phases B and C
    if ph == "B":
        k0 = tl.slot(tl.a_end)[0]; k1 = tl.slot(tl.c_start - 1)[1]
    else:
        k0 = tl.slot(tl.c_start)[0]; k1 = tl.total
    g = min(max((k - k0) / max(k1 - k0, 1), 0), 1)
    return push(im, 1.0 + 0.07 * g)


def inset_image(tl, i):
    v, lk, sc = stills_for(tl, i)[1]
    return load(still_name(tl.nos[i], v, lk, sc)), v


def compose(a, tl, rows):
    marks = [rows[n]["clock"] for n in tl.nos]
    fps = tl.fps
    fin = []
    if a.finale and os.path.exists(a.finale):
        nf = int(a.finale_seconds * fps)
        # start on the same animation frame the stills show, so the last lens still dissolves into its own moving frame
        src_fps = 60.0
        try:
            r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=r_frame_rate",
                                "-of", "csv=p=0", a.finale], capture_output=True, text=True).stdout.strip().split("/")
            src_fps = float(r[0]) / float(r[1])
        except Exception:
            pass
        ss = tl.plan.get("frame", 548) / 60.0
        raw = subprocess.run(["ffmpeg", "-v", "error", "-stream_loop", "2", "-ss", f"{ss:.4f}", "-i", a.finale,
                              "-an", "-vf", f"fps={fps},scale={W}:{H}:flags=lanczos",
                              "-frames:v", str(nf), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
        fin = [Image.frombuffer("RGB", (W, H), raw[i * W * H * 3:(i + 1) * W * H * 3]) for i in range(len(raw) // (W * H * 3))]
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps),
                            "-i", "-", "-an",
                            "-vf", "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p,"
                                   "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv",
                            "-c:v", "libx264", "-preset", "slow", "-crf", str(a.crf), "-pix_fmt", "yuv420p",
                            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
                            "-movflags", "+faststart", a.out], stdin=subprocess.PIPE)
    missing = 0
    last = None
    for k in range(tl.total):
        i, w = tl.at(k)
        m = main_image(tl, i, k)
        if m is None:
            missing += 1
            m = last or BG
        ins, iv = inset_image(tl, i)
        if w > 0:
            m2 = main_image(tl, i + 1, k)
            ins2, iv2 = inset_image(tl, i + 1)
            if m2 is not None:
                m = Image.blend(m, m2, w)
            if ins is not None and ins2 is not None and iv2 == iv:
                ins = Image.blend(ins, ins2, w)
            elif w > 0.5:
                ins, iv = ins2, iv2
        fr = m.copy()
        last = m
        if ins is not None:
            draw_inset(fr, ins, "THROUGH THE LENS · 16:9" if iv == "lens" else "THE SET · camera 16:9 orange, 9:16 blue",
                       ORANGE if iv == "lens" else BLUE)
        shown = tl.nos[i + 1] if w > 0.5 else tl.nos[i]
        c0 = secs(rows[tl.nos[i]]["clock"]); c1 = secs(rows[tl.nos[min(i + 1, tl.n - 1)]]["clock"])
        s0, s1 = tl.slot(i)
        caption(fr, shown, rows[shown], c0 + (c1 - c0) * min((k - s0) / max(s1 - s0, 1), 1), marks)
        if k < fps * 2.4:
            title(fr, min(1.0, (fps * 2.4 - k) / (fps * 0.7)))
        enc.stdin.write(fr.tobytes())
    if fin:
        lens_last = load(still_name(tl.nos[-1], "lens", "eevee", 1.0)) or last
        for j, f in enumerate(fin):
            fr = Image.blend(lens_last, f, min(1.0, j / fps)) if j < fps else f.copy()
            # a quiet label for the first seconds: this is the finished loop, not another saved step
            al = min(1.0, max(0.0, (j - fps * 0.6) / (fps * 0.5))) * min(1.0, max(0.0, (fps * 4.0 - j) / (fps * 0.6)))
            if al > 0:
                lay = Image.new("RGBA", (W, 120), (0, 0, 0, 0))
                d = ImageDraw.Draw(lay)
                d.text((64, 40), "the finished loop", font=font(SANS, 40), fill=(245, 245, 245, int(235 * al)))
                g = Image.new("RGBA", (W, 120), (0, 0, 0, int(90 * al)))
                fr.paste(g, (0, H - 150), g)
                fr.paste(lay, (0, H - 150), lay)
            enc.stdin.write(fr.tobytes())
    enc.stdin.close()
    enc.wait()
    print(f"wrote {a.out}: {tl.n} steps, {tl.per / fps:.2f}s each, phases A<{tl.a_end} C>={tl.c_start}, "
          f"{tl.total / fps:.1f}s + finale {len(fin) / fps:.1f}s, missing frames {missing}")


def main():
    global BG
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["plan", "compose"])
    ap.add_argument("--out", default=os.path.join(ROOT, "timelapse-16x9.mp4"))
    ap.add_argument("--duration", type=float, default=None, help="seconds for the steps (finale extra)")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--upto", type=int, default=99999)
    ap.add_argument("--finale", default=None)
    ap.add_argument("--finale-seconds", type=float, default=12.0)
    ap.add_argument("--crf", type=int, default=14)
    ap.add_argument("--sched", default=SCHED, help="schedule file to write (plan) / read (compose)")
    a = ap.parse_args()
    plan = json.load(open(PLAN))
    global WITNESS_TAG
    WITNESS_TAG = cam_tag(plan.get("witness_cam_b", plan["witness_cam"]))  # stills re-render if the pose changes
    rows = read_steps()
    files = step_files()
    if a.mode == "plan":
        nos = sorted(n for n in rows if n in files and n <= a.upto)
        dur = a.duration or plan.get("duration", 62.0)
        tl = Timeline(nos, dur, a.fps, plan)
        sched = make_schedule(tl, files)
        sched["duration_s"] = dur
        json.dump(sched, open(a.sched, "w"), indent=0)
        nj = sum(len(s["jobs"]) for s in sched["steps"])
        no_orbit = sum(1 for s in sched["steps"] for j in s["jobs"] if j["kind"] == "orbit")
        print(f"schedule: {len(nos)} steps, {nj} renders ({no_orbit} orbit frames), A<{tl.a_end} C>={tl.c_start}")
        return
    sched = json.load(open(a.sched))
    BG = background()
    tl = Timeline(sched["nos"], sched["duration_s"], sched["fps"], plan)
    compose(a, tl, rows)


if __name__ == "__main__":
    main()
