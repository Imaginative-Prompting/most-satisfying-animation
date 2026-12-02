#!/usr/bin/env python3
"""
Encode rendered PNG frame sequence + seamless WAV audio into delivery MP4
(>= 15 Mbit/s H.264 High Profile, yuv420p) via `audio/mux_seamless_mp4.py`,
and verify resolution, duration, bitrate, visual frame-seam continuity, and
post-encode AAC audio loudness/seam continuity.

Usage:
  python3 scripts/encode_and_verify.py \
    --frames-dir renders/rough-16x9 \
    --audio audio/rough_loop.wav \
    --out renders/rough-loop-16x9.mp4 \
    --fps 30 --bitrate 8M
"""
import argparse
import glob
import json
import os
import subprocess
import sys
import tempfile
import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def check_visual_seam(frames_dir):
    frames = sorted(glob.glob(os.path.join(frames_dir, "frame_*.png")))
    if len(frames) < 4:
        print(f"[seam] Too few frames ({len(frames)}) to check visual seam.")
        return
    f1 = np.asarray(Image.open(frames[0]).convert("RGB"), dtype=np.float32)
    f2 = np.asarray(Image.open(frames[1]).convert("RGB"), dtype=np.float32)
    fN_1 = np.asarray(Image.open(frames[-2]).convert("RGB"), dtype=np.float32)
    fN = np.asarray(Image.open(frames[-1]).convert("RGB"), dtype=np.float32)

    mae_step_start = float(np.mean(np.abs(f2 - f1)))
    mae_step_end = float(np.mean(np.abs(fN - fN_1)))
    mae_wrap = float(np.mean(np.abs(f1 - fN)))
    ratio = mae_wrap / max(0.05, 0.5 * (mae_step_start + mae_step_end))
    print(f"[seam] Frames={len(frames)} | MAE(f1->f2)={mae_step_start:.3f} | MAE(fN-1->fN)={mae_step_end:.3f} | MAE(fN->f1 wrap)={mae_wrap:.3f} (ratio={ratio:.2f}x)")
    if ratio > 2.5 and mae_wrap > 1.5:
        print("[seam] WARN: Visual wrap step noticeably larger than normal inter-frame motion!")


def probe_mp4(path):
    cmd = ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", path]
    info = json.loads(subprocess.check_output(cmd, text=True))
    fmt = info["format"]
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    v_bps = int(v.get("bit_rate", fmt.get("bit_rate", 0))) / 1e6
    print(f"[probe] {path}: {v['width']}x{v['height']} @ {v['r_frame_rate']} fps, frames={v.get('nb_frames')}, dur={float(fmt['duration']):.4f}s, v_bitrate={v_bps:.2f} Mbit/s")
    if a:
        print(f"[probe] audio: {a['codec_name']} {a['sample_rate']}Hz {a['channels']}ch {int(a.get('bit_rate', 0))/1e3:.0f} kbps dur={float(a.get('duration', 0)):.4f}s")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--frames-dir", required=True)
    p.add_argument("--audio", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--bitrate", default="18M", help="Target video bitrate (used when --crf and --seamless-qp are not set)")
    p.add_argument("--crf", type=float, default=None, help="Optional CRF mode (e.g. 11.5) with flat ipratio/pbratio")
    p.add_argument("--seamless-qp", type=int, default=None, help="Single-GOP constant-QP mode (e.g. 2 or 3, bf=0, deadzone=6, no-deblock) eliminating interior keyframe pulses and loop-point I-frame steps")
    p.add_argument("--preset", default="medium")
    p.add_argument("--skip-audio-verify", action="store_true")
    args = p.parse_args()

    frames_dir = os.path.abspath(args.frames_dir)
    audio_path = os.path.abspath(args.audio)
    out_path = os.path.abspath(args.out)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)

    check_visual_seam(frames_dir)
    n_frames = len(glob.glob(os.path.join(frames_dir, "frame_*.png")))

    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp:
        silent_mp4 = tmp.name

    try:
        pattern = os.path.join(frames_dir, "frame_%04d.png")
        encode_cmd = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "warning",
            "-framerate", str(args.fps),
            "-start_number", "1",
            "-i", pattern,
            "-c:v", "libx264",
            "-profile:v", "high",
            "-preset", args.preset,
        ]
        if args.seamless_qp is not None:
            gop = max(n_frames, 420)
            encode_cmd += [
                "-qp", str(args.seamless_qp),
                "-g", str(gop),
                "-keyint_min", str(gop),
                "-bf", "0",
                "-x264-params",
                "scenecut=0:ipratio=1.0:pbratio=1.0:aq-mode=0:mbtree=0:deadzone-inter=6:deadzone-intra=6:no-deblock=1:psy-rd=0",
            ]
        elif args.crf is not None:
            encode_cmd += [
                "-level:v", "4.2",
                "-crf", str(args.crf),
                "-x264-params", "ipratio=1.05:pbratio=1.05:bframes=2:keyint=30",
            ]
        else:
            encode_cmd += [
                "-level:v", "4.2",
                "-b:v", args.bitrate,
                "-minrate", args.bitrate,
                "-maxrate", "28M" if args.bitrate.endswith("M") and float(args.bitrate[:-1]) >= 15 else args.bitrate,
                "-bufsize", "36M",
            ]
        encode_cmd += [
            "-pix_fmt", "yuv420p",
            "-color_primaries", "bt709",
            "-color_trc", "bt709",
            "-colorspace", "bt709",
            "-an",
            silent_mp4,
        ]
        subprocess.run(encode_cmd, check=True)

        mux_script = os.path.join(ROOT, "audio", "mux_seamless_mp4.py")
        subprocess.run(["python3", mux_script, silent_mp4, audio_path, out_path], check=True)
    finally:
        if os.path.exists(silent_mp4):
            os.unlink(silent_mp4)

    probe_mp4(out_path)

    if not args.skip_audio_verify:
        verify_script = os.path.join(ROOT, "audio", "verify_audio_full.py")
        if os.path.exists(verify_script):
            subprocess.run(["python3", verify_script, out_path], check=True)
        else:
            subprocess.run(["python3", os.path.join(ROOT, "scripts", "check_audio.py"), out_path], check=True)

    return 0


if __name__ == "__main__":
    sys.exit(main())
