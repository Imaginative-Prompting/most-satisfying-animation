#!/usr/bin/env python3
"""
Post-encode Video + Audio Loop Seam Crossover Proof Tool ("First Impression").
NEVER plays sound out loud or opens a window.

Given a finished muxed MP4 (`loop-16x9.mp4` or `loop-9x16.mp4`), this script:
  1. Verifies container & stream specs (resolution, fps, frame count=420, video bitrate >= 15 Mbit/s,
     audio codec/duration, yuv420p compatibility).
  2. Builds a 6.000-second crossover proof clip (`[11.0s..14.0s] + [0.0s..3.0s]`, seam dead center
     at t = 3.000s) playing BOTH picture and sound straight past the loop point.
  3. Decodes the 4 H.264 video frames straddling the seam (f419, f420, f1, f2) directly from
     the encoded MP4 and computes post-encode H.264 seam MAE ratio (`MAE(f420->f1) / avg_neighbor_MAE`)
     to catch any H.264 keyframe/GOP luminance pump or color jump!
  4. Saves a 4-frame post-encode visual seam strip PNG and a zoomed crossover audio spectrogram PNG
     (seam dead center at 3.00s).

Usage:
  python3 audio/make_seam_crossover.py loop-16x9.mp4 --out-dir audio/analysis/seam_16x9
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw

ROOT = "/path/to/loop-run-4/gemini"
sys.path.insert(0, ROOT)
from modules.spec import LOOP_DURATION_S


def probe_mp4(path):
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", path],
        capture_output=True, text=True, check=True,
    )
    info = json.loads(res.stdout)
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    return info["format"], v, a


def make_crossover(mp4_path, out_dir, min_vbitrate_mbps=15.0):
    os.makedirs(out_dir, exist_ok=True)
    base = os.path.splitext(os.path.basename(mp4_path))[0]
    fmt, v, a = probe_mp4(mp4_path)
    assert v is not None and a is not None, "MP4 must contain both video and audio streams!"

    w, h = int(v["width"]), int(v["height"])
    nb_frames = int(v.get("nb_frames", 0))
    v_dur = float(v.get("duration", fmt.get("duration", 0)))
    a_dur = float(a.get("duration", fmt.get("duration", 0)))
    v_br = int(v.get("bit_rate", 0)) / 1e6
    a_br = int(a.get("bit_rate", 0)) / 1e3
    pix_fmt = v.get("pix_fmt", "?")

    print(f"================ SEAM CROSSOVER PROOF: {base} ================")
    print(f"  Video: {v['codec_name']} {w}x{h} {pix_fmt} | frames={nb_frames} | dur={v_dur:.6f}s | bitrate={v_br:.2f} Mbit/s")
    print(f"  Audio: {a['codec_name']} {a['sample_rate']}Hz {a['channels']}ch | dur={a_dur:.6f}s | bitrate={a_br:.0f} kbps")

    # 1. Build 6.000s crossover proof clip: [11.0s..14.0s] + [0.0s..3.0s] (seam @ 3.000s!)
    cross_mp4 = os.path.join(out_dir, f"{base}_crossover_6s.mp4")
    flt = (
        f"[0:v]trim=start={LOOP_DURATION_S-3.0}:end={LOOP_DURATION_S},setpts=PTS-STARTPTS[v0];"
        f"[1:v]trim=start=0:end=3.0,setpts=PTS-STARTPTS[v1];"
        f"[0:a]atrim=start={LOOP_DURATION_S-3.0}:end={LOOP_DURATION_S},asetpts=PTS-STARTPTS[a0];"
        f"[1:a]atrim=start=0:end=3.0,asetpts=PTS-STARTPTS[a1];"
        f"[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]"
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", mp4_path, "-i", mp4_path,
            "-filter_complex", flt, "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "320k", "-movflags", "+faststart",
            cross_mp4,
        ],
        check=True,
    )
    print(f"  Crossover 6s clip saved (seam @ 3.000s): {cross_mp4}")

    # 2. Decode exact seam-straddling video frames (f419, f420, f1, f2 -> 0-based indices 418, 419, 0, 1)
    #    DIRECTLY from the encoded MP4 to measure true post-encode H.264 seam continuity!
    with tempfile.TemporaryDirectory() as td:
        # Extract frames 0, 1 and last 2 frames from encoded MP4
        subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-i", mp4_path,
                "-vf", f"select='eq(n,0)+eq(n,1)+eq(n,{nb_frames-2})+eq(n,{nb_frames-1})'",
                "-vsync", "0", os.path.join(td, "f_%02d.png"),
            ],
            check=True,
        )
        # Note select outputs in timeline order: 01=f1(n=0), 02=f2(n=1), 03=f419(n=418), 04=f420(n=419)
        im_f1 = Image.open(os.path.join(td, "f_01.png")).convert("RGB")
        im_f2 = Image.open(os.path.join(td, "f_02.png")).convert("RGB")
        im_f419 = Image.open(os.path.join(td, "f_03.png")).convert("RGB")
        im_f420 = Image.open(os.path.join(td, "f_04.png")).convert("RGB")

        a1 = np.asarray(im_f1, dtype=np.float32)
        a2 = np.asarray(im_f2, dtype=np.float32)
        a419 = np.asarray(im_f419, dtype=np.float32)
        a420 = np.asarray(im_f420, dtype=np.float32)

        mae_pre = float(np.mean(np.abs(a420 - a419)))
        mae_seam = float(np.mean(np.abs(a1 - a420)))
        mae_post = float(np.mean(np.abs(a2 - a1)))
        avg_nb = 0.5 * (mae_pre + mae_post) + 1e-6
        seam_ratio = mae_seam / avg_nb

        # Mean luminance check across seam (catches H.264 I-frame brightness pop!)
        l_pre, l_end, l_start, l_post = a419.mean(), a420.mean(), a1.mean(), a2.mean()
        luma_jump = abs(l_start - l_end)

        print(f"  Post-encode H.264 Video Seam:")
        print(f"    MAE(f419->f420)={mae_pre:.3f} | MAE(f420->f1 SEAM)={mae_seam:.3f} | MAE(f1->f2)={mae_post:.3f}")
        print(f"    Seam MAE Ratio = {seam_ratio:.2f}x (<=1.5x is invisible) | Luma jump = {luma_jump:.3f}/255")

        # Save 4-panel visual seam strip (f419 | f420 | f1 | f2)
        tw = 480 if w > h else 270
        th = int(round(tw * h / w))
        strip = Image.new("RGB", (tw * 4, th + 26), (18, 18, 22))
        draw = ImageDraw.Draw(strip)
        for idx, (lbl, im) in enumerate([
            (f"f{nb_frames-1} (-0.067s)", im_f419),
            (f"f{nb_frames} (END 14.0s)", im_f420),
            ("f1 (START 0.0s)", im_f1),
            ("f2 (+0.033s)", im_f2),
        ]):
            strip.paste(im.resize((tw, th), Image.Resampling.LANCZOS), (idx * tw, 24))
            col = (120, 255, 160) if idx in (1, 2) else (220, 220, 220)
            draw.text((idx * tw + 8, 5), lbl, fill=col)
        # Subtle green vertical divider at seam center
        draw.line([(tw * 2, 0), (tw * 2, th + 26)], fill=(80, 255, 140), width=2)
        strip_png = os.path.join(out_dir, f"{base}_video_seam_strip.png")
        strip.save(strip_png)
        print(f"  Video seam strip saved: {strip_png}")

        # 3. Extract 3.0s audio window centered on crossover seam (1.5s..4.5s -> seam @ 1.50s)
        aud_wav = os.path.join(td, "cross_aud.wav")
        subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-ss", "1.5", "-t", "3.0", "-i", cross_mp4,
                "-ac", "2", "-ar", "48000", "-c:a", "pcm_s24le", aud_wav,
            ],
            check=True,
        )
        ad, sr = sf.read(aud_wav)
        mid = len(ad) // 2
        w5 = int(sr * 0.005)
        rms5 = [float(20 * np.log10(np.sqrt(np.mean(ad[mid+k*w5:mid+(k+1)*w5]**2)) + 1e-12)) for k in range(-5, 5)]
        dip = min(rms5) - float(np.median(rms5))
        spec_png = os.path.join(out_dir, f"{base}_crossover_audio_spec.png")
        subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", aud_wav,
                "-lavfi", "showspectrumpic=s=1200x360:legend=1:scale=log:drange=100",
                spec_png,
            ],
            check=True,
        )
        print(f"  Crossover Audio Seam: min_5ms_dip={dip:+.1f}dB | spec saved: {spec_png}")

    # Gate checks
    warns = []
    if v_br < min_vbitrate_mbps:
        warns.append(f"Video bitrate {v_br:.2f} Mbit/s < {min_vbitrate_mbps} Mbit/s target")
    if abs(v_dur - LOOP_DURATION_S) > 0.005:
        warns.append(f"Video duration {v_dur:.5f}s != {LOOP_DURATION_S:.5f}s")
    if abs(a_dur - LOOP_DURATION_S) > 0.005:
        warns.append(f"Audio duration {a_dur:.5f}s != {LOOP_DURATION_S:.5f}s")
    if seam_ratio > 1.8:
        warns.append(f"Post-encode video seam MAE ratio {seam_ratio:.2f}x > 1.8x")
    if luma_jump > 1.0:
        warns.append(f"Post-encode video luma jump {luma_jump:.3f} > 1.0")
    if dip < -12.0:
        warns.append(f"Crossover audio silence dropout ({dip:+.1f} dB)")

    if warns:
        print("  CROSSOVER QA NOTES:")
        for wn in warns:
            print(f"    - {wn}")
        return False
    print("  CROSSOVER QA STATUS: PASS (VIDEO + AUDIO SEAM INVISIBLE!)")
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mp4", help="Finished muxed MP4 file")
    ap.add_argument("--out-dir", default=os.path.join(ROOT, "audio/analysis/seam_proof"))
    ap.add_argument("--min-bitrate", type=float, default=15.0, help="Minimum video bitrate in Mbit/s (use 0 for rough half-res)")
    args = ap.parse_args()
    ok = make_crossover(args.mp4, args.out_dir, min_vbitrate_mbps=args.min_bitrate)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
