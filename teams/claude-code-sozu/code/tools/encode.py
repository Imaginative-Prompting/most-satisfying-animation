#!/usr/bin/env python3
"""Encode a frame folder + loop.wav into an mp4 of exactly one loop.

  python3 tools/encode.py --frames renders/final_16x9 --fps 60 --out loop-16x9.mp4 [--step 1] [--audio loop.wav]
        [--crf 14] [--twice path.mp4]   (--twice also writes a 2x file to check the seam; never delivered)

--step 2 with --fps 30 uses the even frames only. Frames are f_####.png (or .jpg), numbered in scene frames.
"""
import argparse, glob, os, subprocess, sys, tempfile
ap = argparse.ArgumentParser()
ap.add_argument("--frames", required=True); ap.add_argument("--fps", type=int, default=60)
ap.add_argument("--step", type=int, default=1); ap.add_argument("--start", type=int, default=0)
ap.add_argument("--count", type=int, default=None, help="number of scene frames in the loop (default 900)")
ap.add_argument("--out", required=True); ap.add_argument("--audio", default="loop.wav")
ap.add_argument("--crf", type=int, default=10); ap.add_argument("--twice", default=None)
ap.add_argument("--tune", default="grain", help="x264 tune; grain keeps texture so the I-frame at the loop point does not pop")
ap.add_argument("--ext", default="png"); ap.add_argument("--scale", default=None)
a = ap.parse_args()
total = a.count or 900
frames = [os.path.abspath(os.path.join(a.frames, f"f_{f:04d}.{a.ext}")) for f in range(a.start, total, a.step)]
missing = [f for f in frames if not os.path.exists(f)]
if missing:
    sys.exit(f"missing {len(missing)} frames, e.g. {missing[:3]}")
lst = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False)
for f in frames:
    lst.write(f"file '{f}'\nduration {1/a.fps:.10f}\n")
lst.close()
dur = len(frames) / a.fps
vf = ["scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int", "format=yuv420p",
      "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv"]
if a.scale:
    vf.insert(0, f"scale={a.scale}:flags=lanczos")
cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-r", str(a.fps), "-f", "concat", "-safe", "0", "-i", lst.name]
has_audio = a.audio and os.path.exists(a.audio)
if has_audio:
    cmd += ["-i", a.audio]
cmd += ["-vf", ",".join(vf), "-c:v", "libx264", "-preset", "slow", "-crf", str(a.crf)]
if a.tune and a.tune != "none":
    cmd += ["-tune", a.tune]
# The loop point is where the file's only keyframe sits, and a keyframe carries fresh texture while the frames before
# it carry texture smoothed by prediction: measured, the step last->first was 1.34x its neighbours. Coding the last
# half second and the first fifth of a second at near-lossless quality makes both sides of the join equally fresh
# (measured: 1.11x, no step at the zone edges).
n_fr = len(frames)
tail, head = max(2, round(0.5 * a.fps)), max(1, round(0.2 * a.fps))
cmd += ["-x264-params", f"zones={n_fr - tail},{n_fr - 1},q=4/0,{head},q=4"]
cmd += ["-profile:v", "high",
        "-pix_fmt", "yuv420p", "-r", str(a.fps), "-g", str(len(frames)), "-keyint_min", str(len(frames)),
        "-sc_threshold", "0", "-bf", "2",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-movflags", "+faststart", "-t", f"{dur:.6f}"]
if has_audio:
    cmd += ["-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-af", f"atrim=0:{dur:.6f}"]
cmd += [a.out]
rc = subprocess.call(cmd)
if rc:
    sys.exit(rc)
print("ENCODED", a.out, f"{len(frames)} frames @ {a.fps} fps = {dur:.3f} s")
if a.twice:
    subprocess.call(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-stream_loop", "1", "-i", a.out,
                     "-c", "copy", a.twice])
    print("SEAM-TEST", a.twice)
