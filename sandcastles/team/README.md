# Sandcastles All the Way Down

A 40-second seamless loop (os2-r5; first delivered 27 Nov 2026, revised 28 Nov 08:50 and 28 Nov 19:50, **revised a
third time 29 Nov 12:56**: the sand is real grains that fall, bounce, spread and rest, and the brush takes them all)
made from the channel owner's own prompt: a sand sculpture on a hard floor, the sand that falls off it
swept into a smaller mold sunk in the floor, the mold turned over into a new sculpture one eighth the size, on a
different floor; five times, and then the fifth hands back to the first.

| File | What |
|---|---|
| `loop-16x9.mp4` | the loop, 1920×1080, 30 fps, 1200 frames, 40.000 s, with sound |
| `loop-9x16.mp4` | the same loop composed for a Short, 1080×1920, 30 fps, 1200 frames, 40.000 s, same sound |
| `loop.wav` | the loop's sound alone, 40.000 s, 48 kHz stereo, loops on the sample |
| `timelapse-16x9.mp4` | the scene being made in Blender, from the saved steps in `timelapse/steps/`: round 1, the revision, revision 2 |
| `REVISION-3.md` | his note on revision 2 ("sand grains seem to disappear"): this version's brief |
| `REVISION-2.md` | his words on the revision and on the two proofs: revision 2's brief |
| `REVISION-2-PLAN.md` | how each sentence is answered, and who made what |
| `SHOTS.md`, `DESIGN.md` | the camera and the design (this version first, the earlier ones below it, kept) |
| `ASSETS.md` | every recording used, its maker, license and where the license was read |
| `LOG.md` | what was made and when, the looks, the checks, the render-queue ledger |
| `progress/` | the proofs he saw (`r2-`, `r2b-`, `r2c-`), the rough loop, stills along the way |
| `delivered-v1/`, `delivered-v2/`, `delivered-v3-before/` | round 1, the first revision and revision 2, as they were delivered |

## His words, and what each became

The first revision was rejected: "It should be much less clumpy and actually look like the fine sand that would fall
from the sides of the sculptures ... the sand shouldn't just appear it should actually fall off of the sculpture ...
the camera is way over done now and just makes me feel nauseous". On the first proof: "Camera b and sand is closer but
it still feels like it generates rather than actually seeing missing bits from the sculpture". On the second: "The
sand reads good from that now, needs to have more sculptures and proper sounds and everything though".

1. **A part of the sculpture is seen to go, and stays missing.** Every sculpture loses ONE whole feature on the side
   facing the lens. It cracks, leans or sags, and gives; about a quarter of it pours down the wall facing us as fine
   sand; the rest lies where it fell as a rough slump. Nothing heals. The castle loses a battlement tooth; the
   starfish the point of one upper arm; the pyramid the corner between its two stairways, two tiers high; the fluted
   dome one rib, slid away; the turtle a chunk of its front plate through the lip of the cap.
2. **The amounts agree.** What the sculpture has lost, measured on its mesh, is what the stream sheds, what lies on
   the floor, and what the next mold holds: 0.99 to 1.00 of the next cast on every station (table below). On every
   frame the piece is ahead of or level with the sand that has left it: the piece lets go first.
3. **Fine sand.** The loose sand is one continuous body with fine grain in its shading and a spray of fine points
   where it moves (leaving the sculpture, ahead of the bristles, over the lip into the mold). No clods, no plates.
   A grain is drawn from the frame it first moves to the frame it comes to rest in the body.
4. **A calm camera, the same for every sculpture ("camera B").** One slow push with a 25° arc tied to it, level
   horizon, nothing else. Each court lies turned 25° inside the one above, so the arc closes into the loop by
   itself. Edge motion, median / 95th percentile / peak in pixels a frame at 1080p on the castle's station:
   16:9 3.85 / 8.34 / 11.12 (round 1: 4.07 / 12.11 / 19.61; the rejected revision: 12.51 / 29.49 / 50.66); Short
   4.98 / 11.34 / 14.71 (6.82 / 18.97 / 38.25; 25.59 / 53.23 / 80.25).
5. **The mold and what is in it move as one**; it lifts straight. The fill is seen (a mound under the stream, struck
   flush by the brush); the filled mold is the next sculpture, there is no swap. The flipped mold is PLACED: it
   comes straight down, touches one edge first at frame 233.4 of its station, is flat at 235 and stands still from
   238 through the hand-off until it lifts.
6. **Proper sound, from real recordings, on its frame.** The mold set down on each floor with that floor's own
   contact (marble, slate, oak, glazed tile, terrazzo), the lift, the break, the fine sand running and its patter on
   that floor, the brush on that floor, the push, the pour into the plastic mold, the strike, the flip. The
   set-down is on the frame the mold's edge meets the floor (7.780 s of each station), not on the loop point,
   which lies in the quiet after it. 22 CC0 recordings (`ASSETS.md`); nothing synthesized; about -16 LUFS; the
   sound in the mp4s decodes to exactly 1,920,000 samples and loops on the sample.

| Station | Floor | Sculpture | What it loses (lens side) | Shape that goes, in next casts | Sand that leaves, in next casts |
|---|---|---|---|---:|---:|
| 0 | polished white marble | bucket castle | one battlement tooth | 4.4 | 0.990 |
| 1 | honed dark slate | starfish | the point of one upper arm | 3.5 | 0.994 |
| 2 | smoked oak parquet | stepped pyramid | the corner between the stairs, tiers 5 and 4 | 2.4 | 1.003 |
| 3 | glazed checker tile | fluted shell dome | one rib, slid away | 2.2 | 1.004 |
| 4 | cream terrazzo | turtle-shell dome | a chunk of the front plate and the cap's lip | 3.5 | 0.999 |

## How it works

- **The nesting.** `common.py` is the contract: a court is the one before scaled 1/8 about the same point and
  turned by `LOOP_THETA_DEG` (−25 for this loop; set it in the environment for every build, probe and render).
  A station's own mold waits upside-down in the pocket under the pour edge of the court above.
- **Render space and camera B.** `build.py --seg k` builds levels −3…4 round station k and hangs them from one root
  that scales ×8 and turns +25° over the station's 240 frames; the lens is fixed. So frame 240 of segment k is
  frame 0 of segment k+1 by construction (probe: 6e-8). 16:9: 42 mm, f/4, aim (0, 1.45, 0.64), 35° right of front,
  27° down, 3.7 away; Short: aim (−0.21, 1.15, 0.50), 12°, 29°, 4.5.
- **The loss.** `cache/crumble_<k>.json` names the feature, the times and the cast (Neon measured, Opus's simulation
  reads it and writes the per-frame volume it has shed); `cache/crumble_<k>_geom.json` holds the mesh side.
  `build.crumble_slump` (castle, starfish, pyramid): the feature comes down onto a talus on the ledge under it, outer
  side first, and the ledge rises to the talus; `build.crumble_scoop` (the two domes): inside a mask the surface
  sinks along the dome's normal and a low apron swells below it. In both the piece moves as shed^gamma (it lets go
  first) and what stays is built in step, so piece minus slump equals the sand shed on every frame. Calibrated on
  the evaluated mesh, never taken from the spec: `tools/calib.py` (sculpture alone), `tools/lossvol.py` (built scene).
- **The sand.** `sand_field.py` (Opus; numpy, no GPU): a height field for the body on the floor, the brush, the
  pour and the fill, plus the spray's points; caches `cache/sandf_<k>_L.*` for stations 0 and 1 and
  `cache/sandf_<k>_L2.*` for stations 2, 3 and 4 (the same rules plus the lip: with 2.3 times the castle's sand
  the heap held at the pocket's edge stood as a rounded loaf; in L2 it lies at the angle of repose, never past the
  brink, never above 0.052, and the pour starts earlier). `build.py` resamples the field into the
  turned pocket's frame, draws the points (hidden until they first move and once they rest), lets the stream ride
  over a dome's apron, and cuts the next sculpture's mesh at the landed volume for the fill.
- **Sound.** `audio/` (Astra): each cue is placed from the simulation's own events (`cache/sandf_<k>_L_events.json`).
- Parts: `floors.py` (five procedural floors, nested turned courts), `sculpt.py` (five sculptures and their molds),
  `props.py` (the dressing), `brush.py`, `timelapse/make_timelapse.py`, `tools/` (queue wrapper, passes, checks).

## Render it again

Revision 3 (the grains): Opus's `sand_grains.py` writes each station's grains (`cache/sandg_<k>_<tag>`) and its
swept body (`cache/sandf_<k>_<tag>`); his recipe is in `scratch/opus/rev/STATE-R3.md`. Then, per station:

```sh
export LOOP_THETA_DEG=-25
CARRYTAG=h9 tools/r3loop.sh build 2 h10 L3     # build + freeze + engulf check + bristle check (no GPU);
                                               # CARRYTAG = the PREVIOUS station's grain tag (its resting grains)
tools/r3loop.sh render 2 16x9 h10              # through the queue, 120-frame tickets, renders/r3loop_h10/16x9
blender -b scratch/r9/frozen_loop_st1_h9.blend -P tools/handoff_grains.py -- 1 h9 h10   # hand-off counts
sh scratch/r9/final/mix.sh                     # the sound from the grains (audio/field_mix.py --grains)
scratch/r9/final/assemble.sh                   # link the frames, finalcheck, encode, check_seam (outside the sandbox)
```

Revision 2, as it was made:

```sh
export LOOP_THETA_DEG=-25
# 1. the five simulations (numpy, no GPU); a new bake always goes to a NEW tag, never over one a saved scene reads
for k in 0 1; do python3 sand_field.py --station $k --theta-deg -25 --tag L; done
for k in 2 3 4; do python3 sand_field.py --station $k --theta-deg -25 --tag L2; done
# 2. build each station and check its loss on the mesh (no GPU)
blender -b -P build.py -- --seg 2 --sandtag L2 --save scratch/r8/st2.blend
blender -b scratch/r8/st2.blend -P tools/lossvol.py -- 2        # lost / shed per frame, final ratio
tools/twostill.sh 2                                             # whole beside missing, both shapes (queue)
# 3. the frames, through the machine's queue (tools/q.sh), tickets of 120 frames
tools/looppass.sh scratch/r8/st2.blend 2 16x9 loop 100 2        # even frames
tools/looppass.sh scratch/r8/st2.blend 2 16x9 loop 100 1        # the rest (existing frames are kept)
# 4. sound, encode, checks (outside any sandbox: macOS AudioToolbox is used for AAC)
python3 tools/encode.py renders/loop/16x9 loop-16x9.mp4 --audio loop.wav
python3 tools/check_seam.py loop-16x9.mp4 --audio loop.wav
```

Blender 5.2 (EEVEE, motion blur), ffmpeg 8, Python 3 with numpy. Blender must run outside any command sandbox (it
hides the GPU). The camera's numbers: `blender -b -P build.py -- --seg 0 --nosand --probe`.

## What was delivered, exactly (revision 3, 29 Nov 2026)

His note on revision 2 (29 Nov 03:33): "sand grains seem to disappear ... they should just bounce and spread out
realistically then all of that gets brushed up but you chose to have a set amount on the ground". Now every grain
that leaves a sculpture is a real grain from the break to the brush: it falls, bounces on that floor, spreads and
rests; from the brush's first touch the swept sand is one heap that starts empty and grows ONLY by taking grains in
(each grain is drawn until the heap stands over it); the heap goes to the mold as before. Grains that the brush
never reaches (the talus on the pyramid's treads, grains caught on the star and on both domes, one on the star's
floor and eight in the fluted dome's flute valleys) stay where they lie, and those still in the picture at a hand-off are drawn in the next
station until they leave it. Nothing appears, fades or is culled.

- **Files as checked** (`LOG.md` 12:53, the director's own checks 12:56):
  - `loop-16x9.mp4` SHA-256 `8183b27bc5b4e0871d2b30e6114a25671007057efcc558e35e50aad5d80ada07`: 206,743,753 bytes,
    1920×1080, 1200 frames, 30 fps, 40.000 s, H.264 yuv420p, BT.709 limited range; AAC 48 kHz stereo, 1,920,000
    presented samples, −16.07 LUFS, −2.58 dBTP.
  - `loop-9x16.mp4` SHA-256 `733ff07950c8b421e346a8b1bc0108d13370e0605b09dd559ee0244b4063f62b`: 204,772,868 bytes,
    1080×1920, otherwise the same.
  - `loop.wav` SHA-256 `4e09bb78c32edffbad7825cac050293aaf52f91d8709ee1f96cb737f06898c42`: 1,920,000 stereo sample
    frames, 48 kHz, 24-bit, 40.000 s, −16.03 LUFS, −2.40 dBTP; `python3 audio/build_mix.py` rebuilds it byte for
    byte from `audio/mix-report.json` (SHA-256 `e7587c1d…`).
  - `timelapse-16x9.mp4`: unchanged from revision 2 (`edc8885b…`).
- **Picture.** 5 stations × 240 frames a shape, none blank; the only frame-to-frame jumps are the brush lifting out
  of the top of the frame (f208) and the star's strike stroke starting (9:16 f190). The change across the five
  hand-offs on the decoded files, as a multiple of the changes beside it (4→0 first): 16:9 0.999 / 0.998 / 1.000 /
  1.000 / 0.998; 9:16 1.039 / 1.016 / 1.027 / 1.031 / 1.015; `tools/check_seam.py` no warnings.
- **Sims in the frames**: grains and heap `cache/sandg_<k>_h9` + `cache/sandf_<k>_h9` for stations 0, 1, 3, 4 and
  `cache/sandg_2_h10` + `cache/sandf_2_h10` for the pyramid (its h9 left a thin film at the right face: superseded).
  The wall's own track still comes from the revision 2 sims (`sandf_0_L`, `sandf_1_L`, `sandf_2..4_L3`).
- **Frozen scenes and frames**: `scratch/r9/frozen_loop_st<k>_h9.blend` (st2: `_h10`); every frame from one scene
  per station: `renders/r3loop_h9/<shape>` (st0, 1, 3, 4) and `renders/r3loop_h10/<shape>` (st2), linked in order
  in `renders/r3final/<shape>`.
- **Checks** (scripts in `tools/` and `scratch/r9/`): the engulf rule (at its frame the heap over a grain's last drawn
  place stands at least its top: at most 24 grains a station short, by at most 0.0057, none on bare floor); the drawn
  bristles never inside a sculpture (every point, f124–158; the pyramid's first tread touched 0.4 mm on f151–153);
  the hand-off counts (resting grains in either frame at f239 = grains drawn at f0 of the next: 16:9 none; 9:16
  star→pyramid 2, pyramid→fluted 0, fluted→turtle 8, turtle→castle 0, castle→star 0; seen in the rendered frames);
  the pyramid's film checked gone by rendering with and without the heap.
- **Sound**: same 22 CC0 recordings and levels; the fall's hiss, the floor patter and the sand under the bristles now
  follow the grains (`audio/grain_cues.py`); shell, crack, strike and air are identical to revision 2.
- **Looks**: every station's eight check stills and phone-size sheets in both shapes (Fable); the director's sheets
  of every station in both shapes and the star's pile-up frame by frame: PASS 12:56.
- **Render queue** (`os2-r5`): 20 tickets of 3–4 minutes, 11:17–12:51, never more than two waiting, interleaved
  with os3-style's proofs.

## What was delivered, exactly (revision 2, 28 Nov 2026)

- **Files as checked** (Astra's delivery checks on the root files; `LOG.md` has every number):
  - `loop-16x9.mp4` SHA-256 `f5460796e1ca28dd01ae6e102dfb45865afe258ab3f35c6ceba0bfa2c3695e2d`: 206,586,239 bytes,
    1920×1080, 1200 frames, 30 fps, 40.000 s, BT.709 primaries / transfer / matrix, limited range, yuv420p; sound
    1,920,000 decoded samples a channel at 48 kHz (ffmpeg and Apple's decoder), −16.09 LUFS, −2.60 dBTP.
  - `loop-9x16.mp4` SHA-256 `22fe0be1b977c37d5a8dbaa41691764033aed70ff71c22f6b1e83b97072716cf`: 204,651,420 bytes,
    1080×1920, otherwise the same.
  - `loop.wav` SHA-256 `2d5a5849dac1410300d8b072c9da0ba5febcf83e692c03faf76c0d19afe3b510`: 1,920,000 stereo sample
    frames, 48 kHz, 24-bit, 40.000 s, −16.06 LUFS, −2.40 dBTP; the default recipe rebuilds it byte for byte.
  - `timelapse-16x9.mp4` SHA-256 `edc8885b6569f1666ef98c7b38def15fcf5a917db1b47d4e9193c442f3fd2f82`: 72,836,898
    bytes, 1920×1080, 2492 frames, 30 fps, 83.07 s, silent, BT.709 (Neon): round 1, the first revision, then
    revision 2 (the two proofs, the turned nesting for camera B, the four new stations) and ten seconds of the film.
- **Picture.** 5 stations × 240 frames = 1200 frames a shape; frame 240 of station k is frame 0 of station k+1.
  All 1200 source frames of each file identified in the encode, none blank. The frame-to-frame change across the
  five hand-offs on the decoded files, as a multiple of the changes beside it (station 4→0, the loop point, first):
  16:9 0.984 / 0.984 / 0.989 / 0.980 / 0.993; 9:16 1.022 / 0.999 / 1.010 / 1.015 / 1.005.
- **Sims in the delivered frames**: `cache/sandf_0_L`, `sandf_1_L`, `sandf_2_L3`, `sandf_3_L3`, `sandf_4_L3`
  (`L3` = the lip as described above, without the one-frame sheet the first lip fix, `L2`, produced).
- **Which frames came from which frozen scene** (`scratch/r8/frozen_st*.blend`, first 8 hex of the SHA-256; all on
  the same camera, sims as above; the patches were needed for the landing, each station's own brush, and the lip):
  station 0: `6fe30450` f11–230, `3103e414` f0–10 and f231–239 · station 1: `3e2317af` f11–99 and f219–230,
  `41687237` f100–218, `07085d55` f0–10 and f231–239 · stations 2 / 3 / 4: `b8ce92f0` / `2bb6cba3` / `d37863cc`
  f11–99 and f219–230; `c2ad7b0c` / `4d3f9def` / `a9664d71` f100–149, f201–218, f0–10 and f231–239;
  `267b0b2a` / `94bd0859` / `a335d703` f150–200. Frames: `renders/loop/16x9`, `renders/loop/9x16`.
- **Looks, in the order they were made.** The director's two-still test (whole beside missing, lens held) on all five
  in both shapes: Neon, PASS (the turtle after one FIX). Every station's collapse at phone size in motion: Neon
  (both domes FIXed once: "a slot halfway down shooting a fringe", then PASS). Every frame of all five: Opus (the
  sand) and Astra (pixels and numbers). The rough loop: Neon's full stranger pass, PASS on all five in both shapes;
  the director's three points (the placing sound late, the loaf at the lip, station 4's edge motion) and what was
  done about each are in `LOG.md` at 18:05–18:56. The final files: Neon's last read, PASS on all five in both
  shapes (every frame 150–200 on stations 2–4); the director's own measure: loop point 1.00 and 1.03 of its
  neighbours, each landing sound starting at frame 233.1–233.4 and differing per floor, no doubled heap.
- **Render queue** (`os2-r5`): 114 min 40 s of the 150 allowed for the loop since the go, and 5 min 27 s of the 15
  for the timelapse.

Known, and named to the director with the files: the streams merge into one band at their peak; two or three small
crumbs lie beside the heap for a few frames at the end of the brush's turn on the starfish and the pyramid (frames
150–155; they are in the simulation and are swept in by 156); the lost part leaves the top of the frame at about
3.9 s (16:9) and 4.4 s (Short) while the lens goes down to the heap; on the starfish and the pyramid the mesh's net
loss runs up to 20 points of a cast ahead of or behind the stream mid-collapse (the eye sees the piece go first).
