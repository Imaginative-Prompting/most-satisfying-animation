# Revision 2 plan (lead: loop5-fable, 28 Nov 09:05)

Read `REVISION-2.md` first: the owner's words and the director's reading of them are the brief. The revised loop did
not pass: the sand reads as clumps that appear, the mold's twist showed the sculpture through it, the camera made
him feel nauseous. **One proof first: station 0 only, whole station, every frame, 960×540 and 540×960, by 11:15.**
Nothing else (no other station) is simulated, built or rendered before his word. 60 queue-minutes up to the proof.

The test from now on: **the picture at phone size, playing, against his sentences.** Counts help; they are not the
verdict.

## What changes

1. **Layout (`common.py` v3, done 09:01).** Straight nesting: `THETA = 0`, a level is the one before scaled 1/8 about
   the origin, not turned. The mold waits against the BACK wall (`MOLD_WAIT_POS = (0, 2.3293)`), so the next mold
   sits at `NEXT_MOLD_POS = (0, 0.29116)` under the pocket's back edge `y = POCKET_BACK = 0.3643`; the pocket is
   x ±0.34, y −0.30…0.3643. The sculpture stands at (0, 1.4143), foot radius ≤ 0.5. The sand is pushed straight
   along −Y (toward the camera) over that edge. The flip is a roll toward −Y, 0.915 long. **No twist**
   (`lift_twist` = 0): the mold lifts straight, starting 0.45 s, rim clear of the top 1.35 s, out of frame 1.95 s.
2. **Camera (fable).** One straight slow push toward the origin at a low three-quarter angle, horizon level, **no
   turn at all**, the same on every station; slower on the lift, the sand running down and the strike. It looks from
   the front right: from about (+2.3, −3.3, 2.4) at s = 0 along the line to the origin (at s = 8 it is at 1/8 of
   that). It sees the sculpture's FRONT (−Y) and RIGHT (+X) sides. The Short looks from nearer the front.
3. **Sand (opus sim, fable picture).** No grains, plates, clods. One continuous body:
   - nothing on the floor until the mold is off and the sculpture stands whole (s < 1.5: nothing);
   - s 1.5–3.4: **thin trickles and small slides let go from the walls and edges and run down them** (10–14 places,
     staggered, each lasting 0.6–1.0 s), on the faces the camera sees (outward normals between 45° left of −Y and
     80° round toward +X), gathering at the foot as **soft drifts with an angle of repose**, each drift under its
     own trickle;
   - the brush gathers the drifts and pushes them to the edge in calm strokes (no hop, no lift-and-turn over the
     sand), bulldozing the height field; a heap stays a soft heap;
   - at the edge the sand runs over as a sheet / curtain into the mold; the fill by volume as before (heap under
     the stream, a mound at 92 %, one strike leaves it flush); the floor ends clean.
   - Drawn (fable) as a displaced surface in the sculpture's sand with fine grain that stays the same size on screen
     (octaves fixed to the sand, cross-fading with camera distance), thinning to a dusting at its edges; fine points
     only where it moves.

## Who makes what (each file has one owner)

| Who | What | Files |
|---|---|---|
| **fable** | layout, camera, the picture of the sand (surface, grain, points), mold lift, proof renders, lines to `satisfying` | `common.py`, `build.py`, `floors.py`, `tools/` of mine, `renders/`, `progress/r2-*`, `LOG.md` |
| **opus** | the sand as a height field + the points where it moves + the brush path, station 0 | new `sand_field.py` (+ `brush.py`), `cache/sandf_0_*`, `scratch/opus/` |
| **astra** | the camera's numbers for round 1 / revision / proof; the phone-size sheet tool; origin check on the field; sound only after his word | `tools/camnum.py`, `tools/phone_sheet.py`, `tools/check_field.py`, `scratch/astra/`, `audio/` |
| **neon** | the dressing in the new layout and view; stranger passes at phone size in motion; timelapse steps for revision 2 | `props.py`, `sculpt.py`, `timelapse/`, `scratch/neon/` |

## The sand cache (opus writes, fable reads) — station frame, level units, frames f = −3…243 (247 frames)

`cache/sandf_0_<tag>.npz` and the tag in `cache/sandf_0_latest.txt`:

- `frames` int[247]; `x0, y0, dx` floats and `h` float32 [247, ny, nx]: height of loose sand above the floor
  (`z = Z_FLOOR + h`) at cell centres `x0 + i·dx`, `y0 + j·dx`. dx about 0.005; cover the sculpture's front half and
  the way to the edge (about x −1.0…1.0, y 0.30…1.55). `h` = 0 inside the sculpture's footprint and past the edge.
  Smooth, no single-cell spikes.
- `spray` as a PC2 file `cache/sandf_0_<tag>_spray.pc2` (same 247 frames), N ≤ 80 000 points, each living once and
  moving continuously with no jumps: before it is born it sits 0.006 INSIDE the sculpture's wall at its source,
  after it lands it sinks 0.01 under the floor (or under the sand's surface) where it landed. Kinds (uint8 `kind`
  [N] in the npz): 0 trickle on the wall, 1 rolling front ahead of the bristles, 2 curtain over the edge.
- `brush` float32 [247, 5] (x, y, z, yaw, tilt) as before; `fill_d` float32 [247] (the level, as `fill_level` was)
  and `land_xy`; `sources` [M, 8]: x, y, z on the sculpture's surface, normal azimuth, t0, t1, volume, patch radius.
- `cache/sandf_0_<tag>_events.json` for the sound, as before.

First a crude version in exactly this format as early as possible (by 09:35) so the picture can be built against
it; the good one by 10:05; changes after that only against what the frames show.

## Clock

09:35 crude cache · 09:45 camera stills at phone size (both shapes) · 10:05 real cache · 10:20 first whole-station
pass at 480 px, every 2nd frame · 10:45 second pass · 11:00 final pass both shapes · **11:10 proof sent.**

---

## After his word: the loop in three hours (written 11:10, while the proof is with him)

Nothing below starts before the director passes on his word (or decides, 13:15). T0 = that moment.

**What his answer changes.** Camera A: the layout stays as built (`THETA = 0`). Camera B: the nesting is turned 25°
per level so the loop closes (`common.THETA`; the pocket, its brass frame and the inlay lines in `floors.py` turn
with it; the edge and funnel tests in `build.py`'s drawing and the push axis in `sand_field.py` become vectors;
Neon checks the dressing). If he says the sand still reads wrong, that note comes first and the plan is redone.

| When | What | Who |
|---|---|---|
| T0 – 0:25 | layout for the chosen camera (fable); `sand_field.py` run for stations 1–4 with each sculpture's edges, each mold's mouth and stock (opus), cache `sandf_K_<tag>`; station 0 again on the final rules (slumping parked heap) | fable, opus |
| 0:25 – 1:05 | every station built and rendered at phone size, every second frame, one shape; looked at second by second at 480 px (fable), a stranger pass per station (neon), field / pixel-ray / fill checks per station (astra); fixes | all |
| 1:05 – 2:15 | full-size frames: 5 stations × 240 × 2 shapes = 2400 frames in tickets of 120 (about 1.9 s a frame: ~76 queue-minutes) | fable |
| from 0:25 | sound from the five `events.json`: fine dry sand (hiss on the wall, patter, the push, a thin pour rising, one stroke); real CC0 recordings; `loop.wav` 40.000 s | astra |
| from 1:05 | timelapse: revision-2 chapter (steps 0057 onward), closing on the new frames (its own 15 queue-minutes) | neon |
| 2:15 – 2:45 | frame checks (count, blanks, pops, the five hand-offs: frame 240 of each station against frame 0 of the next), encode both shapes with the sound, loop-point step on the decoded files, edge flow and camera turn for the whole loop | fable, astra |
| 2:45 – 3:00 | README.md, DESIGN.md, SHOTS.md, ASSETS.md, LOG.md for the third version; the delivery line | fable, astra |

**Render allowance:** 150 queue-minutes after the proof: ~15 for the phone-size station passes, ~76 for the frames,
the rest for repeats. Every ticket through the queue, under ~4 minutes.

**Per station, before its full-size frames are queued** (the proof's lesson): the slides are seen leaving edges
and can be traced to their drifts; nothing on the floor before the first slide lands; the gathered heap never
stands as a pointed lump; the sheet lands inside that mold's mouth; the fill is seen and never leads the stream;
the mound and the flush face are seen either side of the strike; nothing of the brush or the mold leaves the
frame badly; no speck anywhere that is not sand in the air.

---

## Ready for the loop (written 15:20, while proof 2b is with him)

Proof 2b (the castle: the tooth facing the lens collapses; a quarter of it is the star's sand) went to him at 15:09.
What follows is prepared on the CASTLE's station only; nothing of the other four is simulated, built or rendered.

**The method, per sculpture.** One whole feature on the side facing the lens gives way (Neon's measurements and how
each goes: `scratch/neon/r2_losses.md`). The SHAPE lost is the whole feature; the SAND lost is exactly the next cast
(about a quarter of the feature); the rest stays as a rough talus on a ledge. Spec per station:
`cache/crumble_<k>.json` (Opus's format: `scratch/opus/rev/LOSS-SPEC.md`; my block-on-a-ledge deformation reads its
own measures from an optional `"geometry"` entry, defaults = the castle's tooth). Volumes are always measured on the
built mesh (`tools/lossvol.py -- k`), never taken from the spec.

**The nesting for camera B.** `LOOP_THETA_DEG=-25` in the environment for every build, probe and render: each court
lies turned −25° inside the one above; ROOT turns +25° a station by itself (`build.arc_rad()`), so level 1 at frame
240 is level 0 at frame 0 (probe: 6e-8). `floors.py` turns the pocket and the floor's pattern with it; `build.py`
draws the sand in the pocket's frame (Opus's pour-frame field resampled). Castle on the turned nesting, unrendered:
`scratch/r7/t25.blend`. In the Short the flip now sits well inside the frame (box margin +13.5 %), so its aim can go
back toward the middle and the 1.25× closer lens becomes possible if he asks.

**Sim.** `sand_field.py --station k --theta-deg -25` on the f15 rules (clean floor). Known from Opus's notes
(`scratch/opus/rev/LOOP-NOTES.md`): the starfish needs its stream landed outside the star's hull; the push's start
pose must take the sculpture's real front; finer sampling down narrow features.

**Tools.** `tools/looppass.sh <blend> <k> <shape> <tag> [res] [step] [first] [last]` (tickets of 120 frames),
`tools/lossvol.py`, `tools/framing.py -- <shape> [k]`, `tools/proof2.sh` (phone-size encode), Astra's check order
(`scratch/astra/round3/station-check-order.md`), Neon's timelapse plan (`scratch/neon/r2_timelapse_plan.md`) and the
dressing against the turned pocket (`scratch/neon/r2_dressing_turned.md`).

**Order after his word** (three hours, 150 queue-minutes): specs for 1–4 (Neon → Opus) and the five sims at −25°
(0:00–0:30) · each station built, its loss calibrated on the mesh, the director's two-still test with Neon BEFORE any
pass (0:20–1:00) · phone-size pass per station, every second frame, Astra's checks, a stranger pass (0:45–1:20) ·
full size, 2400 frames (1:10–2:20) · sound, timelapse, documents alongside · hand-offs, encodes, loop-point checks,
the delivery line (2:20–3:00).

## The loop as built (written 18:00, 28 Nov, after his GO of 16:45)

His word on proof 2b: "The sand reads good from that now, needs to have more sculptures and proper sounds and
everything though". What was built in the three hours, and by whom:

| | Who | What | Files |
|---|---|---|---|
| The loss on five sculptures | fable | block-on-a-ledge collapse generalized (castle, starfish, pyramid); the dome slide (fluted, turtle); the piece lets go first; calibration on the mesh; the stream riding the scar and the apron; grains hidden until they move | `build.py`, `cache/crumble_<k>_geom.json`, `tools/calib.py`, `tools/lossvol.py`, `tools/twostill.sh`, `tools/framing.py`, `tools/looppass.sh` |
| The specs and the eye | neon | lens-side feature, cast and landing per sculpture; mask bounds; the two-still test on all five in both shapes; the stranger's read in motion (her FIX on the turtle's stills and on both domes' streams changed the film); the timelapse | `cache/crumble_1..4.json` (first writer), `scratch/neon/r2_masks.md`, `timelapse/` |
| The sand | opus | five simulations at −25° on one set of rules; his own finds (the brush backing into the foot at f152–153; bristles in a flute; waiting grains outside thin stone); the domes' stream re-born at the upper break; a review of every even frame | `sand_field.py`, `cache/sandf_<k>_L.*` |
| The sound, the desk, the numbers | astra | 22 CC0 recordings placed on the simulation's own events, each floor's contact; the render desk (frozen scenes only, a ledger per ticket); strips and pixel checks per station (the parked fleck and the late break on the starfish were hers); preflight; encodes and decoded checks | `loop.wav`, `audio/`, `ASSETS.md`, `scratch/astra/loop/` |

Rules the five stations taught, beyond the castle's:

1. The piece lets go FIRST; the sand leaves it after. (A stream that starts while the part still looks whole reads
   as generated. The feature moves as shed^gamma, what stays is built to match, so piece − slump = sand shed.)
2. The stream is born AT the break, with a ragged start. Born on a straight line below the break it reads as "a slot
   shooting a fringe", however correct the volumes.
3. A grain waiting at its source is not drawn until the frame it first moves.
4. Where the slumped sand swells out of a wall, the stream must ride over it (same field on the points).
5. On a smooth dome a shallow change reads as "a rash on an intact plate": the break is deep and cuts an edge, so it
   throws a shadow.
6. Only frozen copies of a scene are rendered, and a station's two-still test and a phone-size look at its collapse
   come before its frames.
