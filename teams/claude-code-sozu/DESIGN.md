# DESIGN — "Sōzu"

**Pitch.** In a Kyoto moss garden at first light, a thread of water fills a bamboo sōzu until it tips, empties in
one clean pour, and swings home onto its stone with a single hollow *tok* — and the pond goes back to glass.

Team: `loop4-claude-e` (lead: act, water, cameras, renders), `-f` (the garden and its light), `-g` (sound, timelapse).

## 1. Ten things that are satisfying to do or watch, with their sound

1. A shishi-odoshi (sōzu) filling, tipping and knocking home — trickle, gush, hollow bamboo *tok* on stone.
2. Weaving on a hand loom, the reed pressing each new thread flush — shuttle slide, wooden double thump.
3. Typing a line to the bell and throwing the carriage back — clack, *ding*, zzzip-clunk.
4. Levering the crown cap off a cold glass bottle — psst, clink of the cap landing.
5. Toast springing up golden — the lever clack, the pop.
6. Snapping a sheet out flat over a bed — the crack of cloth, the soft settling.
7. Zipping a tent door shut — the long rising zzzip.
8. Sweeping red leaves off a stone path — broom bristles on stone.
9. A gas ring lighting, tick-tick-tick-whoomp, the flame closing its circle.
10. A spirograph line meeting its own beginning — pen scratch, plastic gear rattle.
11. One drop swelling on a tap and falling into still water — plink.
12. Raking a gravel garden into parallel lines — the gravel hiss.

## 2. The best three, taken further

**A. Sōzu (bamboo deer-scarer).**
Act: a bamboo tube fills from a thread of water, tips, empties, and knocks back onto its stone.
Change: the pond goes from perfect mirror to broken rings and back to mirror; the tube from heavy to empty.
Moment: the tail seats in its worn hollow in the stone — one frame, one *tok*.
Sound: trickle → gush → tok. A real one, public domain: Wikimedia Commons `Shishiodoshi-LS100103.ogg`
(Shisen-dō, Kyoto), downloaded before committing.
Surprise: the last drop. One bead holds on the lip through the swing home and the knock, hangs while the rings
run out, and lets go last of all, landing dead centre of the water the rings have just left calm.
Place: a Kyoto moss garden, first sun, low and gold through maple; moss, wet stone, a dark pond, a bamboo fence.
Return: gravity. The empty tube is tail-heavy; the water never stops running; it is filling again.

**B. Hand loom.** Act: a shuttle crosses and the reed beats the new thread flush into the cloth. Change: loose
yarn to patterned cloth. Moment: the beat. Sound: real hand-loom recordings (Commons has several). Surprise: one
pick of a bright colour. Place: a sunlit weaving shed, cones of dyed wool. Return: the cloth advances exactly one
pattern repeat per loop, so the picture tiles.

**C. Typewriter.** Act: a line typed to the bell, then the carriage return. Change: blank line to type, flush at the
margin. Moment: the carriage seating at the left stop. Sound: abundant real recordings. Surprise: what is typed.
Place: a desk by a rainy window at dusk. Return: line feed tiles the page.

## 3. The pick: A, the sōzu

- **On the feeling:** it is the only one of the three whose whole purpose, for four hundred years, has been the
  thing this brief asks for: a wait, an exact arrival, then quiet. The wait is audible (the trickle), the arrival is
  one frame, and the reset is free — it needs no hand and no cut. B never finishes anything (cloth goes on for
  ever) and its rhythm is busy; C is forty hammer blows a line and reads as nervous, and a page of identical lines
  can read as unsettling.
- **On the picture:** moss, wet stone, lit bamboo and still water at first light is a picture worth keeping before
  anything moves, and it looks like neither of the other teams' worlds (a tape measure on a blueprint, a letterpress
  and paper). C would have put a third desk-and-paper scene in the same video.
- **On the sound:** a public-domain recording of this exact act exists and the animation can simply follow it.
- **Risk accepted:** water in a fast engine. Handled by computing the pour ballistically (see §9) rather than
  sculpting it by eye.

## 4. The checks

- **One plain sentence?** A bamboo tube fills with water, tips, empties, and knocks back onto its stone.
- **Recognised, with its sound?** The garden fountain itself is widely known; its parts are universal — water poured
  from a height, hollow wood knocked on stone. Everybody has filled a jug until it was suddenly too heavy.
- **Something changes and is finished?** The tube empties completely, to the last drop. The pond is broken and then
  comes all the way back to a mirror: rough to smooth, every ring gone, before the next pour.
- **One moment on a single frame?** Frame 600 (10.000 s): the tail lands in the hollow of the stone.
- **Calm? Any unpleasant reading?** It is a device built for calm. Nothing bodily, nothing startling; the knock is
  one soft wooden note.
- **First second?** A thread of water falling into a tilted bamboo tube over a mirror-still pond: it is obviously
  filling, and obviously going to do something.
- **A free recording of this very act?** Yes — public domain, Wikimedia Commons, no account (see §8).
- **Where and when, worth a still?** A Kyoto moss garden a few minutes after sunrise. Yes.
- **Returns by itself?** Yes: the tube is tail-heavy when empty, and the water keeps running.

## 5. The scene

- **Place / time:** a corner of a temple moss garden, autumn, a few minutes after sunrise. Someone tends this: the
  moss is brushed, the bamboo fence is tied with black cord, the bamboo of the spout is newer and greener than the
  tube, which has gone the colour of honey.
- **Near:** out-of-focus maple leaves and a fern frond at the frame edge; the dark pond filling the foreground with
  reflection.
- **The act:** the sōzu on its two posts, the spout (kakei) above its mouth, the striking stone, the pour.
- **Far:** moss mounds and rocks rising behind, a bamboo fence, trunks, haze with slanting light.
- **Quiet life:** one red maple leaf afloat on the pond, rocking on the rings and coming to rest; leaves stirring;
  motes in the light. All loop in 15 s.

## 6. Colour (decided before building)

| role | colour | value |
|---|---|---|
| dominant | deep moss green | `#3E5A2B` (lit), `#2A3D22` (shadow) |
| support | wet stone, blue charcoal | `#3A4148` |
| support | aged bamboo, honey | `#C8A65A` (lit rim `#E9CF8A`) |
| accent | maple red-orange (a few leaves only) | `#D5451E` |
| light | low sun | `#FFD9A0` |
| shadow fill | sky | `#8FB3C9` |

Warm sits in the light and on the bamboo and falling water; cool sits in shadow, stone and pond. The brightest,
most saturated, highest-contrast thing in the frame is the lit bamboo tube and the water leaving it, against the
darkest part of the background. **The colour event:** before, the pond is a dark mirror holding one warm
reflection; at the pour a white-gold rope of water and its sparkle break it; after, the rings carry the light out to
the banks and it returns to dark glass.

## 7. Light

Key: the sun, low, from behind-left of the subject toward the lens (a back three-quarter key), warm `#FFD9A0`,
broken by maple leaves into dapple that moves a little. It rims the tube, lights the water from behind so the pour
glows, and lays long shadows toward camera. Fill: cool sky from above and camera side, two to three stops under.
An edge light on the tube separates it from the dark fence. Thin haze shows the shafts. The light does not change
over the loop apart from the dapple's own 15 s cycle.

## 8. Sound — every sound and its recording

| sound | source |
|---|---|
| the whole act — trickle, first spill, gush, **tok**, bounce | `Shishiodoshi-LS100103.ogg`, Wikimedia Commons, **public domain** (Fg2, recorded at Shisen-dō, Kyoto). Used as it is: levelled and timed, not pitched or stretched. |
| the thread of water (close, continuous) | a real PD/CC0 recording of a thin stream of water, Wikimedia Commons (chosen by g, listed in `ASSETS.md`) |
| garden air, a far bird | PD/CC0 field recording, Wikimedia Commons, very low |
| the last drop | a real PD/CC0 single water-drop recording |

The animation follows the recording, not the other way round: `audio/timing.json` holds the measured times of the
first spill, the gush, the tok and the bounce, and the keyframes are set from it. No synthesis on any contact. No
music. Loop by construction: one real cycle of the recording wrapped onto itself inside the steady trickle, with
the tok's tail already under the head. −16 LUFS, peaks under −1.5 dBTP, measured from the mp4s.

## 9. One time round, beat by beat (15.000 s, 60 fps, frames 0–899)

The loop point is in the middle of the quiet filling, where nothing is happening.

| time | frame | what |
|---|---|---|
| 0.0 – 6.9 | 0–415 | Filling. The thread falls into the mouth. The last rings die and the pond becomes a mirror; the leaf stops rocking. Camera drifts in. |
| 6.92 – 7.72 | 415–463 | It is nearly full: the mouth creeps down, slowly, then faster. The last bit holds on. |
| 7.72 | 463 | First water crosses the lip (heard landing at 7.99, as in the recording). |
| 7.72 – 8.9 | 463–534 | The tip runs away. A first surge, a lull, as heard. The thread now falls into the tipped mouth. |
| 8.9 – 9.5 | 534–570 | Full tip: the main dump, a rope of lit water into the pond; rings bloom; the leaf starts to ride them. |
| 9.5 – 10.0 | 570–600 | Empty: the tube swings home, accelerating all the way. The last dribbles land. |
| **10.000** | **600** | **Tok.** The tail seats in its hollow in the stone. A few beads fly off the stopped lip. |
| 10.269 | 616 | The one small rebound lands: the second, softer knock in the recording. |
| 9.86 → 11.60 | 592 → 696 | One bead gathers on the lip, rides the swing home and the knock, and hangs there, swelling, while the rings run out. |
| 11.60 → 11.94 | 696 → 716 | It stretches, lets go, and lands in the calm centre the rings have left: plink, one small ring of its own. (First planned for 10.76 s; there it was lost among the pour's rings.) |
| 10.3 – 15.0 | 618–899 | The thread is already filling it again. Rings run out to the banks and thin. Camera drifts back. |

All times are taken from `audio/timing.json` (measured to the sample from the recording). Tempo: long slow wait, a fast two seconds, one held
instant, a long exhale. **Change of rhythm:** the creep before the tip.

**Why the tok lands.** The return is a true pendulum fall of a tail-heavy tube (accelerating into the stone, no
ease-out), the stone has a worn hollow exactly the tube's radius, the contact frame and the sound's first sample
are the same frame, and the camera is at its closest. Then everything stops but the water.

**Motion method.** The tube angle is integrated from a simple torque model (water mass and centre of mass in the
front chamber against the tail weight), then pinned to the recording's times. The pour is not sculpted: every frame,
the water surface is the set of ballistic particles released from the moving lip over the last half second
(position + velocity + gravity), skinned as a tube and written to a point cache. Drops, the splash crown and the
rings are computed from the same particles. Rings on the pond are analytic travelling wavelets in the water
shader, all fully decayed before frame 899.

## 10. Camera

- **16:9** — 60 mm, 3.7 m away, 17° down, three-quarters from the front (58° off the tube's axis), f/2.8, focus
  on the tube. The tube is a long diagonal see-saw in the upper half; the spout's lip sits just under the top edge;
  the pour lands at 59 % across, 69 % down; the pond and its reflection take the lower third; the striking stone is
  at the left third. Higher than first planned (it began 40 cm above the water): from low down the pond was a thin
  strip and the rings could not be read. Move: one slow breath — in by 6 % toward the tok, back out — a single
  cosine over 15 s, so the camera ends exactly where it began with no speed change at the loop point.
- **9:16** — 85 mm, 2.6 m away, 15° down, more end-on (35° off the axis) so the act is tall rather than wide:
  maple and light above, the spout lip at 28 % down, the tube, the pour landing at 63 % across and 71 % down,
  pond and reflection below. Nothing of the act in the bottom fifth or at the right edge. Same breath move.
- No cuts. The loop point is mid-shot, mid-wait.

## 11. How the loop closes

Every animated value is periodic in 900 frames by construction: tube angle (rest at both ends), stream and noise
scroll by whole tiles, pour particles all landed and rings fully decayed by frame ~860, camera a whole cosine,
foliage sway and dapple in whole cycles, leaf turn one whole revolution, sound a wrapped real cycle. Frame 900 ≡
frame 0 is checked by rendering both and differencing.

## 12. Timelapse

Every visible change is saved through `tools/step.py` as `timelapse/steps/NNNN-slug.blend` (a fresh assembly of
hero + set + lights, so each opens and renders by itself) with a line in `timelapse/steps.md`. The film: a fixed
three-quarter view from outside the set, showing the whole garden with the two cameras standing in it, in solid/
wire shading for the early steps and the real materials as they arrive; an inset of the view through the 16:9 lens;
a caption with the step number and what changed; the last seconds dissolve into the finished frame. 45–90 s, 30
fps, rendered with a fast engine inside its 15-minute allowance.

## 13. Render plan against the limits

Planned before building:

- EEVEE (Blender 5.2), 1080p, AgX. Scene at 60 fps, 900 frames. Two shapes = 1800 frames.
- 80 min for the loop: tests and look frames ≤ 14 min; rough loop ≤ 5 min; final ≈ 56 min, so the final frame must
  cost ≤ 1.8 s. If it does not fit, samples come down before frame rate does.
- Final renders as **even frames first** (a complete 30 fps deliverable in half the time), then odd frames to reach
  60 fps, in jobs of ≤ 10 min, queued early because the other teams render their finals at the same time.
- Timelapse: 15 min, owned by g.

Measured (16:41): a 16:9 frame costs 0.53 s at 16 samples, 0.82 s at 32, 1.68 s at 64 — linear in samples; full-
resolution ray tracing costs nothing extra; the garden set is 0.23 s of that. So the whole 60 fps loop in both shapes
at 32 samples is about 25 min of queue. That leaves room for two complete finals: **v1** as soon as the set is frozen
(even frames first, so a finished 30 fps loop is in place early), and **v2** with every later polish, started by
19:20, replacing v1 only if it is better.

## 14. Hours

| clock | what |
|---|---|
| 15:33 – 16:05 | design, tools, team briefed, first steps saved |
| 16:05 – 17:00 | hero built and rigged; set blocked; **look frame, both shapes, two light/colour versions (by 17:03)** |
| 17:00 – 18:00 | full motion, water, rings, rough sound; **rough loop both shapes + 10 s timelapse test (by 18:03)** |
| 18:00 – 19:15 | passes: timing and easing → water → light and colour → camera → surroundings; stranger check 1 |
| 19:15 – 20:30 | final renders (even frames, then odd), sound mix final, stranger check 2 |
| 20:30 – 21:25 | timelapse render, encode, seam checks on the mp4s, README/ASSETS/LOG, deliver |

## 15. As built — where the finished loop differs from the plan above

**Light (f).** Sun `#FFCB8E` ×18 from azimuth 150°, elevation 21°, with a 0.15° disc (a softer disc made noisy patch
edges); sky fill from the `ninomaru_teien` HDRI ×0.65 tinted `#8FB3C9`; a shadowless warm bounce from camera-left
for the near side of the tube; haze in a 2.4 m slab starting 1.6 m behind the act. The dapple is a hidden layer of
about 560 leaf-clump shapes 6–10 m up-sun, seen by the sun only: it leaves the act in a clear pool of sun, opens
twelve chosen patches on the moss, and keeps the ground behind the falling thread in shade so the water reads.
Nothing tall may stand in the sun's line to the act (the build script refuses it). Look A (this) was chosen over
look B (sun 16°, redder, thick mist).

**The set (f).** A low bamboo fence (0.95 m) far back instead of a tall one behind the act (it was a wall and shaded
the garden); cushion moss by shader instead of scanned strands (they read as grass and sparkled); four maples grown
by script; cedar trunks, far stones and a thin fall of leaves. No motes and no stone lantern: bright sub-pixel points
under jittered depth of field would sparkle, and the 16:9 only sees the lowest 0.4 m above the moss back there.

In the tall shape's top-left the frames come from the same set without the four thread-shade clumps: the sun's rays
to that ground pass through the maple's boughs first, and shading it had put them out (49 % of those leaves in sun
without the clumps, 22 % with).

**Quiet life (f).** Every maple leaf flutters (3, 4 or 5 whole cycles per loop), each tree sways (2 and 3 cycles), the
hidden canopy drifts 2 cm (2 and 3 cycles) so the sun patches breathe; one red leaf afloat on the pond rides the
rings (e). All proven closed over 900 frames without rendering (`scene/env_loopcheck.py`, `tools/loopcheck.py`).

**The pond (e).** Not glass with refraction (it rendered as a black hole) and not a planar mirror probe (murky,
twice): a dark mirror with screen-space reflection and the sky behind it. Rings are analytic wave packets in the
shader, 40 % lower than first built. A try at softening the gloss under tall waves was thrown away (facing the low
sun it became one broad glare).

**Water in the air (e).** Alpha-blended, with a mirror sheen and two plain diffuse lobes for the light it carries
(dithered glass was a frosted rod; EEVEE's translucent shader is sampled at random). Below a fifth of full flow the
rope ends and the water travels as separate drops on the same ballistic paths. Pour volume 0.48 L, what the thread
delivers in 15 s.

**The surprise (e).** The last drop was first let go at 10.42 s and was lost among the pour's rings. It now gathers
at 9.86 s, rides the swing home and the knock, hangs swelling until 11.60 s, and lands at 11.94 s in the calm
centre, with one small rebound bead and a real drop sound on its frame. It is larger than life (14 mm) on purpose.

**Cameras (e).** 16:9: 60 mm from 4.0 m, 16° down, 58° off the tube's axis. 9:16: 85 mm from 2.75 m, 15° down, 40°
off the axis, spout post at 80 % across (out of the Shorts button band). Both breathe in 6 % toward the tok.

**Render.** 32 samples, full-resolution ray tracing, bokeh overblur 30, AgX Medium High Contrast at +0.3 exposure;
1.0–1.15 s a frame with the final set. Encoded with one keyframe for the whole loop (a keyframe a second made the
still passages breathe), x264 `-tune grain`, BT.709 tags, AAC 320k. One post step: in the 9:16, a five-frame average
confined to the top-right corner steadies a sun shaft that blinked (`tools/temporal_fix.py`). And one patch: the 9:16's
top-left rectangle (the maple boughs) is rendered from the same set with four shade clumps removed, which had put
the boughs in shadow, and composited in with a feathered edge (`tools/render_region.py`, `tools/region_merge.py`).
