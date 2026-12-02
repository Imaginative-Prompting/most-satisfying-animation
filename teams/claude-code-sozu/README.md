# Sōzu

A 15-second seamless loop. In a Kyoto moss garden at first light, a thread of water fills a bamboo
shishi-odoshi until it tips, empties in one pour into a still pond, and swings home onto its stone with one hollow
*tok*. The rings run out, the pond goes back to glass, and it is already filling again.

Made in Blender 5.2 (EEVEE) by the Claude Code team: `loop4-claude-e` (lead: the act, the water, cameras,
renders), `loop4-claude-f` (the garden and its light), `loop4-claude-g` (sound, timelapse, checks).

## Delivered

| file | what |
|---|---|
| `loop-16x9.mp4` | the loop, 1920×1080, exactly one time round (15.000 s), with its sound |
| `loop-9x16.mp4` | the same loop composed for a Short, 1080×1920 |
| `loop.wav` | the sound alone: 48 kHz / 24-bit stereo, exactly 720 000 samples, loops sample to sample |
| `timelapse-16x9.mp4` | the scene being built, every saved step in order, 1920×1080, 30 fps, silent |
| `DESIGN.md` · `LOG.md` · `ASSETS.md` | the design, what happened (incl. what was thrown away), every outside asset |
| `timelapse/steps/` + `steps.md` | every saved step as a .blend, with its clock time and what changed |
| `progress/` | stills, both stranger checks, flicker maps |

## How it works

- **The motion follows a real recording.** The sound is a public-domain field recording of a real sōzu at
  Shisen-dō, Kyoto. Its events were measured to the sample (`audio/timing.json`): the tok, the second knock, when
  the water starts and stops landing. `scene/hero_motion.py` turns them into the tube's angle and the flow over the
  lip, so the tail lands on frame 600 because the recording's tok is at 10.000 s.
- **The water is computed, not sculpted** (`scene/hero_water.py`). On every frame the pour is the set of parcels
  that left the moving lip in the last half second, each on its own ballistic path, skinned and written to a point
  cache. The thread, the splash drops and the last drop are done the same way. The pond's rings are travelling wave
  packets started where and when the parcels land.
- **The loop closes by construction.** Every animated value is periodic in 900 frames (60 fps): the tube rests at
  both ends, the caches wrap, ring time is taken modulo the loop, the camera's breath is one whole cosine, and the
  set's quiet life runs in whole cycles. `tools/loopcheck.py` checks frame 900 against frame 0 for every channel.
  The sound is a ring too: the recording's own trickle carries it across the loop point (`audio/README.md`).

## Render it again

Everything that renders goes through the machine's shared GPU queue (`tools/q.py` wraps it and keeps the budget
ledger in `RENDER_BUDGET.md`). Run with the command sandbox off.

```sh
# 1. build the two halves of the scene (seconds, no GPU)
blender -b --factory-startup --python scene/hero_build.py -- --stage full   # -> scene/hero.blend + scene/cache/vNNN/
blender -b --factory-startup --python scene/env_build.py                    # -> scene/env.blend (newest stage)

# 2. freeze a version: copies of scene/hero.blend, scene/env.blend and scene/look.json
#    named scene/hero_<tag>.blend, scene/env_<tag>.blend, scene/look_<tag>.json (v1 at 17:18, v2 at 18:34, v2d for the bough patch at 19:56)

# 3. the final frames of a frozen version, both shapes, in queue-sized resumable jobs:
#    even frames of both shapes first (a complete 30 fps loop), then the odd frames (60 fps)
tools/final_run.sh v2 32                     # -> renders/v2_16x9/f_####.png, renders/v2_9x16/f_####.png

# 4. the sound, pinned to the frozen version's water cache (the last drop lands on its own sample)
python3 audio/tools/make_loop.py --info scene/cache/vNNN/info.json    # -> loop.wav (+ audio/out/report.json)

# 5. the 9:16 only, two corrections on top of v2's frames:
#    a) its top-right corner: one thin sun shaft through the haze blinked from frame to frame (volumetric sampling
#       noise); a 5-frame temporal average (1 2 3 2 1, wrapping the loop) inside a feathered rectangle steadies it,
#       and outside the rectangle the frames are untouched bit for bit
python3 tools/temporal_fix.py renders/v2_9x16 renders/v2tf_9x16 0.50 1.0 0.0 0.27
#    b) its maple boughs (top-left): that rectangle re-rendered from the v2d set (four shade clumps removed that had
#       put them in shadow), all 900 frames in two queue jobs (even, then odd), and laid over the frames with a
#       feathered edge that leans along the sun's shafts
for start in 0 1; do
python3 tools/q.py --label "v2d boughs" --bucket loop -- blender -b --factory-startup --python tools/render_region.py -- \
    --shape 9x16 --freeze v2d --start $start --end 899 --step 2 --region 0.0,0.68,0.0,0.36 --out renders/v2d_region_9x16
done
python3 tools/region_merge.py renders/v2tf_9x16 renders/v2d_region_9x16 renders/v2f_9x16 0.60 0.27 0.47 0.06

# 6. encode in place: libx264 -preset slow -tune grain, ONE keyframe per loop, x264 zones at q=4 over the last 0.5 s
#    and first 0.2 s (so the keyframe at the join looks like its neighbours), BT.709 tagged, AAC 320k from loop.wav
tools/deliver.sh v2 60                       # 16:9 from renders/v2_16x9 at crf 10 (and a 9:16 from v2's own frames)
python3 tools/encode.py --frames renders/v2f_9x16 --fps 60 --audio loop.wav --crf 8 --tune grain --out loop-9x16.mp4
python3 tools/seamcheck.py loop-9x16.mp4 && python3 audio/tools/check_mp4.py loop-16x9.mp4 loop-9x16.mp4

# 7. the timelapse, from the saved steps (a queued turn plans when it starts, then renders what isn't cached)
python3 tools/q.py --label "timelapse turn" --bucket timelapse -- tools/timelapse_turn.sh
python3 tools/timelapse_compose.py compose --finale loop-16x9.mp4
```

`tools/assemble.py` puts `scene/hero.blend` (collections HERO, CAMS) and `scene/env.blend` (ENV, LIGHTS, world) into
one file; `tools/step.py` saves that assembly as the next numbered timelapse step; `tools/still.py` renders stills of
any frame in either shape.

## Checks

| tool | what it measures |
|---|---|
| `tools/loopcheck.py` | frame 900 ≡ frame 0 for every object, camera, light and deforming mesh, without a render |
| `tools/seamcheck.py`, `audio/tools/check_mp4.py` | on the encoded mp4s: the picture step last→first against its neighbours; loudness and true peak of the decoded audio; the tok's onset (must be 10.000 s = frame 600); audio alignment with `loop.wav`; the audio join |
| `tools/flicker.py` | temporal stability of a run of consecutive frames: a second-difference heat map, a direction-flip map (popping, strobing) and an area-blink score per cell (soft light that blinks) |
| `tools/gridflicker.py`, `tools/cellflicker.py` | the whole loop, all 900 frames: per cell (or for one region), the frame-to-frame second difference of its brightness, wrapping — a light that blinks shows, smooth motion does not |
| `ffprobe` tags | both mp4s carry BT.709 primaries, transfer and matrix, limited range (the PNGs' sRGB transfer tag is not passed on; pixel values are unchanged) |

Measured on the delivered files (v2 16:9, v2f 9:16, both 60 fps, 900 frames, one keyframe): −16.9 LUFS integrated,
true peak −2.1 dBTP, the tok's first sample within 1 ms of frame 600, audio aligned with `loop.wav` to the sample.
Picture join (last frame → first) ×1.11 (16:9) and ×1.14 (9:16) its neighbouring frame steps; the rendered frames
themselves join exactly like any other pair (16:9: 0.997 vs 0.986–1.009). The sound's only cleanup is a 100 Hz
high-pass on the field recording (wind/handling rumble; under 60 Hz the fill went from −19 to −55 dBFS rms, the
water and the tok untouched). `loop.wav`: 720 000 samples, 48 kHz / 24-bit stereo. `timelapse-16x9.mp4`: 86.0 s,
1920×1080, 30 fps, BT.709, silent, all 45 saved steps then the finished loop.

## Folders

`scene/` the two halves of the set and their build scripts · `audio/` timing, sound build and checks ·
`assets/` outside assets as downloaded · `timelapse/` steps, plan, rendered stills · `tools/` build, render,
encode and check scripts · `renders/` frames (not delivered) · `progress/` stills along the way.
