# First Impression — Seamless Satisfying Loop

**Team:** Antigravity (`loop4-agy-lead`, `loop4-agy-b`, `loop4-agy-c`, `loop4-agy-d`)
**Length:** 14.00 seconds (420 frames @ 30 fps) — mathematically seamless loop in picture and sound
**Formats:** `loop-16x9.mp4` (1920×1080, >= 15 Mbit/s), `loop-9x16.mp4` (1080×1920, >= 15 Mbit/s), `loop.wav` (48 kHz 24-bit stereo), `timelapse-16x9.mp4` (1920×1080, 30 fps, silent)

## What It Is

In a quiet heritage letterpress printshop bathed in late-afternoon golden window light, a vintage cast-iron platen printing press rolls wet oxblood-vermilion ink over an acid-etched copper botanical plate, swings shut with heavy toggle-lock tonnage to press a deeply 3D-debossed vermilion sun-and-fern emblem (with an un-inked blind-debossed inner compass star) into a thick 600gsm cotton rag card, opens into the raking light, and uses constant-length articulated brass gripper arms to stack the finished print and feed a fresh blank cotton card flush against gleaming brass gauge pins.

Every sound comes from real, unstretched (`1.000x`) CC0 archival recordings of an old mechanical printing press (recorded without motor noise), precision metal clicks, and cotton cardstock handling, timed to within `±2 ms` of physical contact and mastered to `-16 LUFS` / `< -1.5 dBTP` with zero AAC post-encode seam dropout.

## Project Structure

- `DESIGN.md` — Concept brainstorm, top-3 deep dive, gate checklist, palette, lighting, camera, timing, and render plan.
- `PROCESS.md` — Plain-English chronological record of how the loop was built, including every dead end and fix.
- `VO.md` — Timestamped voice-over script synced to `timelapse-16x9.mp4`.
- `ASSETS.md` — Complete list of CC0 audio recordings and Poly Haven CC0 environment assets with licenses and URLs.
- `LOG.md` — Production log and Stranger Checks #1 & #2.
- `modules/spec.py` — Shared physical coordinates, color palette, and 14.0-second beat timing contract.
- `modules/hero_plate_art.py` — Procedural 2048×2048 botanical copper relief & 3D deboss map generator (`assets/hero_plate/`).
- `modules/hero_letterpress.py` — Hero cast-iron platen press modeling, materials, and cyclic 14s animation.
- `modules/env_printshop.py` — Printshop workbench, walls, California job-case cabinet, props, and looping quiet life.
- `modules/lighting.py` — Cycles Metal + GPU OpenImageDenoise + AgX lighting presets (`Look A` winning golden-hour shafts, `Look B` blue-hour lamp pool, `Look A_mist`).
- `modules/cameras.py` — Purpose-composed `Cam_16x9` and `Cam_9x16` (YouTube Shorts safe-zone framing) with periodic breathing push-in.
- `modules/patch_spatula_and_grade.py` — Cropped Cycles border-region spatula removal + linear-space `G1` Subtle Cinema Lift with TPDF dithering (`renders/final-{16x9,9x16}-v2/`).
- `audio/` — Audio slicing (`slice_catalog.py`), circular stereo mix & mastering (`build_audio.py`), seamless 44.1 kHz circular-bridge AAC muxer (`mux_seamless_mp4.py`), and post-encode QA (`verify_audio_full.py`).
- `scene/assemble.py` — Master Blender scene assembler.
- `scripts/` — `gpu_render.py`, `render_stills.py`, `render_anim.py`, `encode_and_verify.py`, `timelapse_capture.py`, `timelapse_verify.py`, `check_audio.py`, `make_contact_sheet.py`.
- `timelapse/` — Genuine chronological `.blend` steps (`timelapse/steps/`), `steps.md`, and multi-look renderer (`render_timelapse.py`).

## How to Reproduce / Render Again

1. **Generate high-res copper plate & 3D deboss maps (if regenerating):**
   ```bash
   python3 modules/hero_plate_art.py
   ```
2. **Build the complete animated Blender scene (`scene/main.blend`):**
   ```bash
   blender -b --factory-startup --python scene/assemble.py -- \
     --mode build --look A --fps 30 --animate --save-blend scene/main.blend
   ```
3. **Rebuild the mastered seamless soundtrack (`loop.wav`):**
   ```bash
   python3 audio/slice_catalog.py
   python3 audio/build_audio.py --out loop.wav
   python3 audio/verify_audio_full.py loop.wav --test-mp4
   ```
4. **Render 16:9 and 9:16 frame sequences (chunked cleanly through the GPU queue in 140-frame jobs under 10 min each):**
   ```bash
   python3 scripts/gpu_render.py --bucket loop --kind render --label "final-16x9-c1" -- \
     blender -b scene/final_master.blend --python scripts/render_anim.py -- \
     --shape 16x9 --start 1 --end 140 --res-scale 1.0 --samples 112 --adaptive-threshold 0.018 --motion-blur --shutter 0.36 --out-dir renders/final-16x9
   # Repeat for 141..280 and 281..420, then repeat with --shape 9x16 --out-dir renders/final-9x16
   ```
5. **Apply cropped Cycles spatula border patch + `G1` Subtle Cinema Lift (`renders/final-{shape}-v2/`):**
   ```bash
   python3 scripts/gpu_render.py --bucket loop --kind render --label "spatula-border-both" -- \
     blender -b scene/final_master.blend --python modules/patch_spatula_and_grade.py -- --render-border-both
   python3 modules/patch_spatula_and_grade.py --composite-and-grade --shapes both
   ```
6. **Encode delivery MP4s (single-GOP constant-QP H.264 `--seamless-qp 2` + seamless AAC, zero interior keyframe pulses) and verify visual & post-encode audio seams:**
   ```bash
   python3 scripts/encode_and_verify.py --frames-dir renders/final-16x9-v2 --audio loop.wav --out loop-16x9.mp4 --fps 30 --seamless-qp 2 --preset slow
   python3 scripts/encode_and_verify.py --frames-dir renders/final-9x16-v2 --audio loop.wav --out loop-9x16.mp4 --fps 30 --seamless-qp 2 --preset slow
   python3 audio/make_seam_crossover.py loop-16x9.mp4 --out-dir renders/verify-16x9-v2
   python3 audio/make_seam_crossover.py loop-9x16.mp4 --out-dir renders/verify-9x16-v2
   ```
7. **Render and compose the 70.8-second silky 24–30 fps multi-look timelapse (`timelapse-16x9.mp4`):**
   ```bash
   python3 scripts/timelapse_verify.py
   python3 timelapse/build_final_manifest.py --final-frames renders/final-16x9-v2 --out timelapse/manifest_final_v2.json
   python3 scripts/gpu_render.py --bucket timelapse --label "tl-final-silky-30fps" -- \
     blender -b --factory-startup --python timelapse/render_timelapse.py -- \
     --render --manifest timelapse/manifest_final_v2.json --work-dir timelapse/work_final
   python3 timelapse/render_timelapse.py --compose \
     --manifest timelapse/manifest_final_v2.json --work-dir timelapse/work_final --out timelapse-16x9.mp4
   ```
