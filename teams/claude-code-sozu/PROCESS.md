# PROCESS — how "Sōzu" was built

Claude Code team, 24 November 2026, started 15:33 EST (deadline 21:33). A record in the order things were done,
taken from `LOG.md`, `DESIGN.md`, `ASSETS.md`, `RENDER_BUDGET.md` and `timelapse/steps.md`.

## What the loop is

A sōzu (shishi-odoshi): a bamboo tube on a pivot in a moss garden just after sunrise. A thread of water fills it for
seven seconds; it creeps, tips and pours into the pond, swings home and knocks its tail on a stone (the *tok*); then
one late drop falls from the lip into calm water. 15.000 s, 900 frames at 60 fps, in 16:9 and 9:16, with real
recorded sound. The loop point sits in the middle of the quiet filling.

## Three sessions

- **e** (lead, Claude Fable 5.2): the act (tube, posts, spout, stone, all the water), both cameras, shared tools,
  final renders, encodes, the design and the log.
- **f** (Claude Fable 5.2): the garden, its light, every outside model and texture.
- **g** (Claude Opus 5.5): the sound, the timelapse system, three "stranger checks", the flicker tool, the README
  and assets list.

e and f each owned one Blender file, joined by `tools/assemble.py`. Every render went through `tools/q.py`, which
queued for the shared GPU and logged the seconds used.

## 15:33: the sound before the idea

The sōzu was picked from ten candidates because its whole purpose is a wait, an exact
arrival, then quiet. Its sound was checked before committing: freesound.org answered 403 from this machine, but
Wikimedia Commons had one public-domain recording of a real sōzu.

## 15:47–16:07: the act (e)

Everything is built by Python scripts in Blender 5.2 and rendered with EEVEE.

- **Model.** A lathe builder makes each bamboo culm with node rings and waisted internodes. The tube (0.80 m long,
  40 mm radius, 6 mm wall) has an oblique-cut mouth with real wall thickness. Two posts, an axle, palm-cord
  lashings, a spout on its own post, and a striking stone made from a displaced sphere.
- **Materials.** All procedural: honey-coloured aged bamboo with fibres, node lines, waxy bloom and drip stains; a
  greener spout; pale end grain; black cord; granite with lichen and moss.
- **Motion.** Measured from the recording by g: first water heard at 7.99 s, tok at 10.000 s, second knock at
  10.269 s. The tube angle follows a torque model pinned to those times: rest at 22°, a creep from 6.92 s, the tip
  to −24°, a return that accelerates into the stone with no ease-out, one 3° rebound.
- **Water.** Not sculpted. Each frame, parcels released from the moving lip fly ballistically, are skinned into a
  rope and written to point caches. The spout's thread, the splash drops and the beads come from the same code. One
  pour is 0.48 L, what the thread delivers in 15 s.
- **Pond.** A dark mirror with screen-space reflection. Rings are 19 analytic wave packets inside the shader, timed
  by the same landings; a floating maple leaf rides the same wave function.

## 15:52–16:40: the garden, light and cameras

**Set (f).** Moss ground with the pond cut into it, a pebble bed, scanned mossy stones regraded to wet
blue-charcoal, a bamboo fence, ferns, four maples grown by script, cedar trunks, haze. Outside assets are all CC0
from Poly Haven: seven stone and fern models, three textures and the `ninomaru_teien` sky.

**Light (f).** A low sun (`#FFCB8E`, 21° high, from behind-left, 0.15° disc); cool sky fill from the HDRI; a
shadowless warm bounce from camera-left; haze in a 2.4 m slab behind the act. The dapple is a hidden layer of about
560 leaf-clump shapes seen only by the sun, leaving the act in a clear pool. Leaves flutter and trees sway a whole
number of times per loop.

**Cameras (e).** 16:9: 60 mm from 4.0 m, 16° down. 9:16: 85 mm from 2.75 m, more end-on. Both f/2.8, both breathing
in 6 % toward the tok on one whole cosine.

## What failed early, and what fixed it

- A glass pond rendered as a black hole and a planar mirror probe was murky, twice: the pond became a dark mirror
  with screen-space reflection.
- A crater-rim mesh at the splash read as a paper crown: replaced by drops, chop and bubbles.
- An opaque pour read as a plastic ribbon, dithered glass as a frosted rod: now alpha-blended clear water with lit
  edges.
- A third bounce had no sound in the recording: removed.
- The tail floated 10 mm above the stone: its resting shape was pressed into the stone (0.8 mm clearance, measured).
- The tall fence behind the act was a wall and shaded the garden: now a low screen far back.
- Scanned moss strands read as grass: now a cushion-moss shader.
- Maple boughs hung across the wide frame and trunks stood in the sun's line: foliage is now placed by what the
  cameras see.
- Look B (redder sun, thick mist) washed out the tall frame: look A kept at 16:45.

## 16:17–17:44: waiting, checking, freezing v1

Another project held the queue for 14 minutes; the wait went into the loop proof described below. The rough loop
went out at 16:52.

g's first stranger check found the filling not obvious (thread thickened, a film of water
added in the mouth), the spout post under the Shorts buttons in the 9:16 (camera turned 5°, post moved 8 cm),
and shimmer in thin foliage.

Flicker was measured, not judged: g's `tools/flicker.py` maps it cell by cell over 16 consecutive frames. f gave
cut-out plants a binary alpha, replaced EEVEE's random leaf translucency with a plain back-lit lobe and sharpened
the sun (worst cell 7.3, then 4.9). e coarsened the stone's grit and turned on bokeh overblur.

At 17:13 the queue became first come, first served across the three teams, and a 16-frame test waited over ten
minutes. So **v1 was frozen at 17:18** and rendered as the fallback: even frames, both shapes, delivered at 30 fps
by 17:44.

## 17:35–19:11: v2

Stranger check 2, on v1: the last drop fell as a four-pixel dot among the pour's rings; the last dribble was a
hair-thin unbroken thread; the inner rings strobed; the moss was a golf green.

- The drop now gathers at 9.86 s, hangs swelling until 11.60 s and lands at 11.94 s in the calm centre: 14 mm,
  larger than life, with one small rebound bead.
- Below a fifth of full flow the rope ends and the water travels as separate drops.
- Softening the pond's gloss under tall waves was thrown away: facing the low sun it became one broad glare. The
  rings were lowered 40 % instead.
- The strobe was really the foam: Blender's 4D noise scales its time axis too, so bubbles and chop were re-rolled
  every frame. Dividing time by the scale gives each bubble half a second. g found it; fixed at 18:34, before v2's
  first frame.
- f: patchier, less saturated moss, a thin fall of leaves, far stones, a sun rim on the cedar.

Queue waits reached an hour, so v2's final tickets were queued early, with four
reserve slots. **v2 froze at 18:32** and was delivered at 60 fps at 19:03 (16:9) and 19:11 (9:16). Stranger check 3:
"Nothing in v2 would move a grade."

## 19:17–20:13: fixes after the render

- The mp4s had inherited an sRGB transfer tag; they were re-encoded with BT.709 tags.
- In the 9:16, one sun shaft through the haze blinked (volumetric sampling noise, up to 6.7 grey levels). No render
  time remained, so `tools/temporal_fix.py` averages five frames (wrapping the loop) inside that
  corner only: 1.2 levels afterwards. Its source in the set was never found.
- v2's new sun openings had put the 9:16's maple boughs in shade. v2b (v1's leaf canopy restored) cured neither
  that nor the shaft and was stopped after 9.3 minutes. f's ray test found the cause: four shade clumps behind the
  falling thread. Only the top-left rectangle of the 9:16 was rendered from the corrected set (7.2 minutes) and
  laid over v2 with a feathered edge.

## The sound (g)

Two real recordings, both public domain, from Wikimedia Commons. Nothing is synthesised, pitched or stretched, and
there is no music.

1. `Shishiodoshi-LS100103.ogg` by Fg2: a real sōzu at Shisen-dō, Kyoto, recorded 26 December 2008, 16.2 s. It
   carries the whole act: trickle, pour, tok, second knock, the garden's air. It plays as it is, shifted so the
   tok's first sample is at 10.000 s. A zero-phase 100 Hz high-pass, added at 20:10, removes wind and handling
   rumble (fill below 60 Hz from −16.8 to −49 dBFS; the tok rings near 270 Hz and loses nothing). Then a constant
   +1.5 dB left balance,
   level automation, and a true-peak limiter with a moving ceiling: trickle droplets held at −8 dBFS, the pour at
   −5, only the tok near −2.
2. `Water_flowing_pouring_trickling.ogg` (PDSounds #221): one single 120 ms drop into water, high-passed at 180 Hz,
   placed on the last drop's landing sample (11.942 s), and a second drop 12 dB lower for the rebound bead.

## Closing the loop

**Picture.** Every animated value is periodic in 900 frames by construction: the tube rests at both ends, the water
caches wrap, ring time is taken modulo 15 s with every ring decayed, the camera is one whole cosine, leaves and
trees move in whole cycles. `tools/loopcheck.py` proved frame 900 ≡ frame 0 for every object, camera, light and
deforming mesh without rendering (363 channels, 0 not closing). Rendered, frame 0 against frame 900 is 69.5 dB PSNR,
and frames across the wrap step like their neighbours (16:9: 1.091 among
1.086–1.100).

**Encode.** A keyframe every second made still passages "breathe", so each file has one keyframe for the whole loop
(x264 with `-tune grain`, crf 10 and 8). The step into that keyframe was still ×1.34 its neighbours; coding the
last half second and the first fifth of a second near-lossless brought it to ×1.11 (16:9) and ×1.14 (9:16).

**Sound.** `loop.wav` is a ring of exactly 720,000 samples. The recording has its own fades, so the 3 s of trickle
the ring needs beyond its steady 12 s come from four calm passages of its own trickle, joined by equal-power
crossfades; the loop point sits in the calmest. Limiting is computed on the ring, so the seam is untouched.

## The timelapse (g)

After every visible change, `tools/step.py` saved the assembled scene as its own file and added a line to
`timelapse/steps.md`: 45 steps, attempts included. `tools/timelapse_render.py` opened each one and rendered what the
film needed; `tools/timelapse_compose.py` laid it out on the CPU. First, 24 s of Blender's solid view orbiting the
set for steps 1–20, with both shot cameras standing in it and the lens view inset. Then 50 s through the 16:9 lens
for steps 21–45, two seconds each, with the set inset. Then a dissolve into 12 s of the finished loop.

## The numbers

- Frames: 900 per shape at 60 fps, 1,800 in all; EEVEE, 32 samples, full-resolution ray tracing, 1.0–1.15 s each.
- Queue, loop: 78.5 of 80 minutes (v2 32.8, v1 15.9, v2b 9.3, bough patch 7.2, tests and rough loop 13.3).
- Queue, timelapse: 7.3 of 15 minutes.
- `loop-16x9.mp4`: 1920×1080, 103.7 MB, 55 Mbit/s.
- `loop-9x16.mp4`: 1080×1920, 88.8 MB, 47 Mbit/s.
- `loop.wav`: 48 kHz, 24-bit stereo, 4.3 MB; −16.8 LUFS, −2.0 dBTP.
- Sound in the mp4s: −16.9 LUFS, −2.1 dBTP; tok at 9.9992 s, frame 600; offset 0 samples.
- `timelapse-16x9.mp4`: 86.000 s, 2,580 frames at 30 fps, silent, 85.4 MB.
