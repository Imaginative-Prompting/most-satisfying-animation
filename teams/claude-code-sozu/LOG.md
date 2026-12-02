# LOG — "Sōzu" (Claude Code team: e lead, f garden + light, g sound + timelapse)

Clock times are EST, 24 Nov 2026. Start 15:33, deadline 21:33.

- 15:33–15:50 Read the brief. Chose the act (see DESIGN.md): a shishi-odoshi. Checked the sound first: freesound.org
  answers 403 from this machine (search, API and CDN), Wikimedia Commons has one public-domain recording of a real
  sōzu (`Shishiodoshi-LS100103.ogg`). Downloaded it before committing. Briefed f and g; `satisfying` told at 15:50.
- 15:47 Step 0001 (empty file). Shared tools written: `tools/q.py` (queue wrapper + budget ledger),
  `tools/assemble.py` (hero + set + lights into one file), `tools/step.py` (g).
- 15:52 Hero blocked (step 0002). 16:00 modelled in grey. 16:03 procedural materials. 16:07 first water.
- g measured the recording to the sample: tok at loop 10.000 s (frame 600), second knock 10.269 s. The animation is
  keyed from those numbers; the recording hears the water land, so the lip leads by the fall time.
- **Thrown away:** a planar mirror probe for the pond (reflected only the dark fence, blurred) → plain screen-space
  reflection with the sky behind it. Glass water with refraction for the pond (rendered as a black hole) → dark
  mirror. A crater-rim mesh at the splash (read as a paper crown) → drops, chop and bubbles. An opaque translucent
  pour (read as a plastic ribbon) → clear with lit edges. A third, silent bounce (no sound for it in the recording).
- 16:17–16:32 The shared GPU queue was held ~14 min by another project's ticket (reported; cleared by the organisers).
  Used the wait for work that needs no rendering: the tail-to-stone contact was measured (it floated 10 mm above the
  stone) and fixed by pressing the resting tail's own shape into the stone (0.8 mm clearance, measured);
  `tools/loopcheck.py` proves frame 900 ≡ frame 0 for every object, camera, light and deforming mesh without a render
  (363 channels, 0 not closing); rendered frame 0 vs frame 900: 69.5 dB PSNR (identical but for dither).
- 16:25–16:31 Added: beads flung off the lip when the knock stops it, spray beads beside the rope, a sideways snake in
  the rope, one red maple leaf afloat that rides the rings (same wave function as the shader). Cameras reframed twice
  (the first, low 16:9 camera made the pond a thin strip; now 17° down, pond in the lower third).
- 16:37–16:45 Tests that decided things (all in `progress/e-0*`): frame cost is linear in samples (16→0.53 s, 32→0.82 s,
  64→1.68 s per 16:9 frame), so 1800 frames at 32 samples ≈ 25 min of queue. Planar pond probe tried a second time
  with the finished set: murky brown-grey → thrown away for good; screen-space reflection + sky is the mirror.
  Dithered-glass falling water read as a frosted rod with stipple → alpha-blended clear water with lit edges.
- 16:45 **Look frames** (tok, frame 600, full res): A (sun 21°, gold over cool fill) vs B (sun 16°, redder, thick
  mist). A kept: clean colour separation — green moss, gold haze, blue pond, red maple; B washed the 9:16 top to a
  glow and yellowed the moss. Sent to `satisfying` 16:46 (due 17:03).
- 16:52 **Rough loop** both shapes with rough sound + 10 s timelapse test sent to `satisfying` (due 18:03).

## Stranger check 1 (g, on the rough loop, 16:50) — `progress/stranger-check-1.md`

| question | answer | what was done |
|---|---|---|
| Action clear in the first second? | Half: a bamboo fountain, but not obviously *filling*. | Thread 30 % thicker with a lit edge; water film where it lands in the mouth. |
| Payoff on one frame, with its sound? | Yes: tail on the stone at f600, tok's first sample 10.000 s (measured 9.9992 s); knock f616. | — |
| Anything missed, clipped, left behind? | Nothing seen. | Tail-to-stone gap measured: 0.8 mm at f600. |
| Jittery, noisy, cheap? | Shimmer only in thin foliage (flicker map); moss specks like printed carpet; pond rim a hard dark line. | f: binary alpha on plants, sharper sun, coarser gobo; moss softened; rim softened. |
| Every part designed, keep a still? | 9:16 yes; 16:9 flat green (rendered before the sun pass). | Look A now carries the low sun in both shapes. |
| Each sound from the real thing? | Yes: one real sōzu recording + one real drop. −16.9 LUFS, −2.1 dBTP. | — |
| Go round again? | Yes, for the rhythm. | — |
| Also found | The mp4's last→first step was 2.6× a normal step although the frames loop exactly: x264's I-frame against smoothed P-frames. | Final encode at crf 10 `-tune grain`, checked with `audio/tools/check_mp4.py` (< 1.5×). |
| Also found | 9:16: spout post under the Shorts buttons (92 % across). | Camera turned 5°, post moved in 8 cm: 80 % across. |
| Also found | Last drop invisible at 40 % size. | Drop and bead enlarged; it is meant to be found on the third time round. |
- 17:06 71 consecutive full-res action frames in both shapes (pour → tok): the knock reads frame by frame, the tail
  drops into its trough at f600 (`progress/e-07-*`). The last dribble was an unbroken hair-thin thread → now beads.
- 17:05–17:18 f's set passes the flicker map (no cell ≥ 5) after binary alpha on every cut-out plant, a deterministic
  leaf translucency, a sharper sun and coarser gobo. The two worst remaining cells were the hero's: sub-pixel grit on
  the striking stone under the grazing sun (coarsened) and jittered-DoF noise on the near maple (bokeh overblur 30).
- 17:13 Queue changed to first come, first served across the three teams, and both other teams are on final renders:
  a 16-frame test waited over 10 minutes. So **v1 was frozen at 17:18** (`scene/hero_v1.blend`, `env_v1.blend`,
  `look_v1.json`) and all 1800 final frames queued at once as the safe fallback; **v2** freezes at 18:30 with every
  later improvement.
- 17:40–17:44 v1's even frames done (16:9 at 17:38, 9:16 at 17:44); encoded at 30 fps, crf 10 `-tune grain`, in
  place: `loop-16x9.mp4` 35.6 Mbit/s, `loop-9x16.mp4` 24.4 Mbit/s. Picture seam on the mp4s: the last→first step is
  an ordinary step (0.99 against 0.96–0.99 in 16:9; 1.30 against 1.16–1.20 in 9:16). `satisfying` told. v1's odd
  frames were cancelled to let the v2 proofs through the queue.
- 17:45 The four v2 final-render tickets were queued early, behind the tests that decide v2; they read the frozen
  `*_v2` files when their turn comes and refuse to mix two states in one folder.

## Stranger check 2 (g, on v1 at full resolution, 17:35) — `progress/stranger-check-2.md`

| finding (worst first) | what was done for v2 |
|---|---|
| The inner rings strobe at the payoff: 40–51 % of pixels reverse brightness every frame around the landing. | Not the rings' own speed (they move 4.5 mm a frame) but the mirrored sky swinging through steep young waves. The pond's gloss now softens where the waves are tall and clears as they flatten; amplitude −20 %. |
| The surprise can't be found: the last drop fell as a 4-px dot and landed among the pour's rings. | It now hangs 1.7 s, swelling and stretching, and falls at 11.6 s into the calm centre the rings have left; bigger; its own ring set and one small rebound bead; a real drop sound on its frame. |
| The last dribble was a hair-thin unbroken thread. | Below a fifth of full flow the rope ends and the water travels as separate drops on the same ballistic paths; the first drops ring the still pond before the rope arrives. |
| Moss: velvet now, but one even dimple and one green — a golf green. | f: fine nap, cooler/yellower/dry patches, damp hollows, a thin fall of leaves, 13 % less saturated so the bamboo is the cleanest warm colour. |
| The trunk and the clipped mound top-right were flat black holes. | f: a sun rim and lighter bark; the two pale "haystack" mounds replaced by far stones. |
| Keep: the low sun, the pour, the seat at f600, the thread visible at rest, the soft pond rim. | Kept. |
- 17:56–18:15 Queue waits reached an hour (f's 75-second proof ticket and the ring test, queued 17:22/17:26, ran at
  18:30). Used the wait: the last drop's cached geometry was read back frame by frame (its fall wobble flipped
  tall/flat every frame → slowed to 8 frames a swing); g found the encoder's keyframe-a-second re-seeding the grain
  (still passages "breathed": step into a keyframe up to ×7.5 a normal step) → one keyframe per loop, v1 re-encoded
  in place at 18:00 (16:9 join ×1.19, 9:16 join ×1.31, −16.9 LUFS, −2.1 dBTP, tok at 9.9992 s).
- 18:26 Four "patch slot" tickets queued ahead (they exit at once if unused): with hour-long waits there is no
  second test round after v2 renders.
- 18:30–18:33 Both proofs ran. **Thrown away:** softening the pond's gloss where the waves are tall (meant to calm
  the rings; in the 9:16, facing the low sun, the rough water lit up as one broad glare cut by the posts' shadows).
  Lowering the rings 40 % left g's flip number unchanged (0.49 vs 0.45): it counts crests passing, and six
  consecutive frames show them travelling coherently. f's v2 set passed (flicker mean 0.97 / 0.59, no cell ≥ 5).
  **v2 frozen 18:32:51.**
- 18:34 **The splash flicker, found by g and fixed just before v2 rendered.** g's zone split put the flips in the
  foam centre (39–45 % of pixels reversing every frame), not in the rings. Cause: Blender's 4D noise multiplies its
  time axis by Scale too, so the foam flecks (scale 210) and the chop (scale 55) were re-rolled completely on every
  frame. W is now divided by the scale; each bubble lives about half a second. The frozen v2 hero was refreshed at
  18:34:12, before its first frame.
- 18:38–18:53 v2's frames checked as they landed (the parts that could not be tested before the freeze): the first
  drops leave the lip at f470 and ring the still pond at f480–484 before the rope arrives; the foam no longer pops
  (g: flip rate in the foam centre 0.43 → 0.25, what is left is sunlit ripple sparkle moving coherently); the last
  drop is visible on the lip from f660, falls f700–716, and its ring opens alone in calm water.

## Stranger check 3 (g, on v2's final frames, 18:53) — `progress/stranger-check-3.md`

"Nothing in v2 would move a grade." Tail seats in the hollow at f600 with no gap or overlap f598–604; the second
knock lands f616 (10.267 s seen, 10.269 s heard); first water heard at f479, first rings seen f480–484; the surprise
is findable in both shapes; calm fill clean; 9:16 act within 20–72 % of the height, post at 78 % across. Left over:
the moss up close is still one even velvet.

- 18:53 One finding came from f instead: in v2's 9:16 the maple boughs at the top fell into shade (v2's new sun
  openings had re-rolled the leaf canopy); v1 had them glowing. **v2b** = the unchanged v2 hero and sound with v1's
  canopy restored (plus the cedar rim and the shade behind the thread), frozen 18:53 and given the four reserved
  queue turns. No test round is possible, so v2 is delivered first and v2b replaces it, per shape, only if its frames
  are clearly better and pass the same flicker numbers.
- Candidates built during the wait and **not shipped** (step 0041): the trough's rim eased round; hidden drops parked
  where they are born. The hero source was returned to the shipped state (water caches byte-identical to v2's).
- 19:03–19:11 **v2 delivered in place**, 60 fps, both shapes (16:9 at 19:03, 9:16 at 19:11), with `loop.wav` rebuilt
  for v2 (the drop's sound moved with the picture). v2 cost 1.0–1.15 s a frame (the richer set), 32.8 min of queue.
- 19:17 Both mp4s re-encoded with BT.709 tags (they had inherited the PNGs' sRGB transfer tag; pixel values identical,
  checked against the source frame: mean difference under half a grey level).
- 19:25–19:32 **The last flicker, found by g and fixed in post.** In the 9:16 one thin sun shaft through the haze in
  front of the fence (top right) blinked from frame to frame: volumetric sampling noise, in three short bursts
  (region mean jumping up to 6.7 grey levels, one patch 19). No render time was left to cure it in the scene, so
  `tools/temporal_fix.py` averages five frames (1 2 3 2 1, wrapping the loop) inside that corner only; nothing else
  there moves faster than a tenth of a pixel a frame, and every pixel outside the corner is bit-identical. After:
  1.2 grey levels at worst, the same as the clean left side. `tools/gridflicker.py` over all 900 frames of both shapes
  now shows only the knock and the pour (real events) above 3 levels.
- 19:46 Encode at the loop point: the file's one keyframe carries fresh texture, the frames before it texture
  smoothed by prediction (step last→first ×1.34 its neighbours although the rendered frames are identical across
  the wrap). Coding the last half second and the first fifth of a second near-lossless (x264 zones, q 4) makes the
  join an ordinary step: ×1.11 (16:9), ×1.14 (9:16). Tried and useless: ipratio/pbratio 1.0, no B-frames; crf 3
  only reached ×1.16 at 2.5× the size.
- 19:47–19:56 **v2b thrown away.** The 9:16 pass with v1's leaf canopy restored (and, at the last minute, a slit in
  the fence closed) changed neither thing it was meant to: f measured the boughs still 22 % in sun (v1: 49 %) and
  the shaft blinking exactly as in v2. f's ray test found the real cause of the dim boughs: four shade clumps added
  in v2 behind the falling thread stand in the sun's path to the boughs. The odd-frame pass was stopped after 96
  frames to keep 8.7 min of budget.
- 19:56–20:02 **The boughs, without a new pass.** A full 9:16 render from the corrected set (v2d) no longer fitted
  the budget, so only the top-left rectangle of the 9:16 (x 0–0.68, y 0–0.36) was rendered from it, on even frames
  (3.8 min), and laid over the delivered v2 frames with a feathered edge that leans along the sun's shafts
  (`tools/render_region.py`, `tools/region_merge.py`; the patch's odd frames are the average of their neighbours —
  the boughs flutter slowly). The boughs glow as in v1; everything else is v2, bit for bit outside the patch.
  Flicker scan of the result clean (patch cells ≤ 0.5 grey levels). `loop-9x16.mp4` replaced 20:02.
- 20:07 The patch's odd frames were rendered as well with the last of the budget (hard-stopped inside it), so every
  frame of the patch is a true render; `loop-9x16.mp4` re-encoded. Closing the fence's slit and restoring v1's canopy
  (v2b/v2c) were rendered and shipped nowhere; the blinking shaft's real source was never found in the set and is
  steadied in post.

- 20:10–20:13 **The sound, checked by band at the end.** Under the quiet fill the loudest thing in the mix, by 10 dB,
  was rumble below 60 Hz (−16.8 dBFS; the water itself −27): wind and handling noise in the field recording, lifted
  with the trickle by the levelling, invisible to a loudness meter and to a phone speaker. g high-passed the
  recording at 100 Hz before levelling (zero-phase; the tok rings at about 270 Hz and loses nothing): fill below
  60 Hz now −49 dBFS, same events on the same samples, −16.9 LUFS, −2.1 dBTP. Both mp4s were remuxed with it, the
  video streams copied bit for bit.

## What shipped

| file | picture | encode | measured on the file |
|---|---|---|---|
| `loop-16x9.mp4` | v2, 900 frames, 60 fps | x264 crf 10 `-tune grain`, one keyframe, near-lossless zones at the join, BT.709, 55 Mbit/s; AAC 320k | join ×1.11 its neighbours; −16.9 LUFS, −2.1 dBTP; tok at 9.9992 s (frame 600); audio offset 0 samples |
| `loop-9x16.mp4` | v2 + corner temporal fix + bough patch from v2d, 900 frames, 60 fps | same, crf 8, 49 Mbit/s | join ×1.14; same sound numbers |
| `loop.wav` | — | 48 kHz / 24-bit, 720 000 samples; the field recording high-passed at 100 Hz (rumble), levelled | wraps sample to sample; −16.8 LUFS, −2.0 dBTP |
| `timelapse-16x9.mp4` | every saved step, then the finished loop | 1920×1080, 30 fps, silent | 86 s |

## Render queue used (the queue's own log agrees)

| | minutes |
|---|---|
| final v2, 60 fps, both shapes | 32.8 |
| final v1, 30 fps fallback, both shapes | 15.9 |
| v2b 9:16 (thrown away, stopped early) | 9.3 |
| bough patch for the 9:16 (even, then odd frames) | 7.2 |
| hero tests: stills, flicker and action runs | 5.7 |
| rough loop, both shapes | 4.5 |
| f's set tests | 3.0 |
| look frames A/B | 0.1 |
| **loop total** | **78.5 of 80** |
| timelapse | 7.0 of 15 |

## Delivered (verified 20:16 by g and e, independently)

`loop-16x9.mp4` (1920×1080, 60 fps, 900 frames, 15.000 s, 55 Mbit/s), `loop-9x16.mp4` (1080×1920, same, 47 Mbit/s),
`loop.wav` (720 000 samples), `timelapse-16x9.mp4` (86.000 s, 30 fps, silent, 45 steps then the finished loop).
Both loops: −16.9 LUFS, −2.1 dBTP, tok on frame 600, audio aligned to the sample, BT.709 tags; rendered frames
across the loop point step exactly like their neighbours (16:9: 1.091 among 1.086–1.100; 9:16: 1.278 among
1.262–1.292), and the encoded join is ×1.11 / ×1.14 its neighbours.
