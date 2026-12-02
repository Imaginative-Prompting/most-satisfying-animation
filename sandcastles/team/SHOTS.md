# SHOTS — fourth version (revision 2 as delivered, 28 Nov): camera B, one slow push with one slow arc

> The owner on the revision: "the camera is way over done now and just makes me feel nauseous how much it moves".
> On the proof that showed two cameras: "Camera b ...". Camera B is the camera. Everything below this section (the
> eight moves, the varied reveals) is the first revision's camera, kept only as the record of 28 Nov 08:50.

**One move, the same on every sculpture.** In the picture's own space the lens does not move and does not turn:
position, heading and pitch are constants. The world grows eightfold about the nesting's fixed point and turns 25°
about it over the eight seconds of a station, so in a station's own frame the lens travels toward that point on a
slow arc with the horizon level. Each court lies turned 25° the other way inside the one above (`common.THETA`,
`LOOP_THETA_DEG=-25`), so at the end of a station the next court stands exactly as this one stood at its start:
the arc closes into the loop by construction (probe: 6e-8). The turn is tied to the push (`arc * u`): 2.8°/s on
average, 5.4°/s at most, never reversing; pitch unchanged. The only thing designed is the push's SPEED, `U_KEYS`
in `build.py` (render scale = 8^u):

| seconds | what is on screen | speed (× the mean rate) |
|---|---|---|
| 0.0–1.4 | the mold has landed; it lifts straight off; the sculpture stands whole | 0.5 |
| 1.4–3.3 | the crack; the part gives; its sand runs down the wall facing us to one pile | 0.4 |
| 3.3–3.9 | the brush comes in | easing up |
| 3.9–5.5 | the lens follows the heap to the edge (the heap stays in the middle of the frame) | 2.0 |
| 5.5–6.0 | sand goes over the edge into the mold | easing down |
| 6.0–6.9 | the fill, the mound, the strike | 0.6 |
| 6.9–8.0 | the mold turns over and lands where the first one stood | 1.45, easing to 0.5 |

| | 16:9 | 9:16 |
|---|---|---|
| lens | 42 mm, f/4 | 42 mm, f/4 |
| aims at (station units, s = 0) | (0, 1.45, 0.64) | (−0.21, 1.15, 0.50) |
| looks down | 27° | 29° |
| stands | 35° right of front, drifting to 10° | 12° right of front, drifting to −13° |
| distance at s = 0 | 3.7 (the sculpture is 44 % of the frame's height as the mold clears) | 4.5 |

Every sculpture's lost part faces this lens (azimuth −45° to −75° in the sculpture's own frame), so the break, the
stream down the wall and the pile at the foot are all on the side we see. The part leaves the top of the frame at
about 3.9 s (16:9) and 4.4 s (Short) as the lens goes down to the heap. Of the giant sculpture standing behind the
next station only the foot is ever in frame, below the lost part (by projection at the hand-off, both shapes:
`scratch/r8/giant.py`), so what is seen behind is the same sand before and after the hand-off.

Checks: `tools/camturn.py` (turn against the scene, on the built scene), Astra's `tools/camnum.py` (the picture's
own motion at the frame's edge, on the mp4) beside round 1 and the revision, and `tools/framing.py` (where the part,
the pile and the mold's mouth sit in the frame, by projection); numbers in `LOG.md` and `README.md`.

---

# SHOTS — the camera of "Sandcastles All the Way Down", round 2

One continuous camera, no cuts, 8.0 s per station, the same path for every station. Written before keying, kept
current with `build.py` (`CAM_KEYS`); `blender -b -P build.py -- --seg 0 --probe` prints the table the numbers below
come from (station position, heading, pitch, speed, turn rate, where the subject sits in each shape).

## What v1 did, and what this replaces

v1's camera was two entries of CAMERA-RULES §0: **one axis at one speed** (a straight push toward the pocket) and
**looking down** (35° onto the act for 35 seconds), from the middle distance with a mid lens. Nothing passed the
lens; the subject sat in the middle; every frame was the same size.

## The idea: a spiral dive

Each court is the one before at 1/8 size **turned a quarter-turn**. So the camera can go on turning the same way for
ever: +90° of heading per station, never swinging back (§1.13), while it drops from the height of the mold's waist in
one court to the height of the mold's waist in the next, eight times smaller. Heading, distance and scale each change
one way only. The light belongs to the camera's world (the sun stays 68° left of the lens axis, 21° up), so every
landing is lit the same way and the shadows turn slowly across the floors as we go round.

Lens: 26 mm (16:9, horizontal fit of a 36 mm sensor; 69° × 42°) — wide and close (§1.5). The Short: 26 mm fitted to
the height (43° × 69°), with its own framing: it stands a fifth nearer at the landing (the mold is small in a tall
frame otherwise) and is turned 9° left there, so the mold sits just left of centre with the bench beside it, clear
of the bottom fifth.

**Second version (05:30), after the director's proxy saw the first rough at phone size.** Two things did not read:
the sand leaving the castle at the lift (the camera was 2.3 units away: the pieces were specks), and the swept sand
against what landed in the cup (seen from 1.3 units on the marble and 0.3 at the cup: "a thin trail of specks, then
a heap of big balls"). So the path changed in two places: the camera now **leaps in with the lift** to 1.7 units and
stays on the wall's lower half while the pieces let go and fall; and it **gets to the pocket's corner before the
push and waits at the lip**, so the heap is brought to the lens by the brush and is seen at one scale from the
marble, over the brass edge, into the cup.

## Waypoints (the frames the moves aim at)

| | s | Serves | Subject, size | Place (16:9) | Angle | Fore / mid / back | Edges |
|---|---|---|---|---|---|---|---|
| **W0 landing** | 0.00 | the mold set down: weight | the mold, WS (34 % of height; 23 % in the Short) | right of centre (x 0.60), base on the lower third | lens at its waist, level (0°), from front-left | pocket with the waiting cup and its tiny court / mold / court wall, brass coping, the giant court's jars and stool in haze, sky | the near group (lantern, basket, olive) crops the left edge; pocket cut by the bottom edge |
| **W1 lift** | 1.55 | the sand breaks off the sculpture as the rim passes | the whole sculpture, MS (59 → 64 % of height) | centre | 0.43 above the floor, 1–4° down, from the front, 12° further round | marble with the pocket's corner / wall and the pieces coming down it / terrazzo wall, pots, soft | the mold leaves by the top edge; the battlements stay in frame until the last piece has left them (2.4 s) |
| **W2 fallen** | 2.45 | it has fallen and lies there | the sculpture and what lies round its foot (64 %) | foot on the lower third | 0.36 above the floor, 4° down | fallen pieces / foot / wall | clean; after this the camera sinks to the foot and the top leaves the frame |
| **W3 flank** | 3.90 | the brush comes round with it | the right flank's foot, the brush arriving | brush right of centre, coming at the lens | 0.17 above the floor (lens at brush-block height), 8° down, from the right-front | floor, close / brush and sand / sculpture's flank, far group | sculpture cropped top and left |
| **W4 heap** | 4.95 | one heap, pushed to the edge | the heap in front of the bristles, from 0.48 away (the fill is seen from 0.37: the same sand at nearly the same size) | centre, coming toward the lens; cup lower left | 0.23 above the floor, **28 → 36° down onto it** (so its footprint on the marble is seen, as it will be seen in the cup), from over the pocket's corner | brass lip and cup / heap and bristles / sculpture, soft | brush block cut by the top edge |
| **W5 fill** | 5.80–6.05 | the mold fills because sand fills it | the cup, CU, its whole inside | centre | over the lip, **57° down into it** — the one deliberate look down (§0), held half a second while the level is low, because from any flatter angle the near wall hides the sand's surface (Astra measured it: 1 % of the surface visible at 39°, 44 % at 55°) | brass lip and the stream coming over it / the cup's inside and the level / the pocket court's floor | the giant bristles at the top edge |
| **W6 flush** | 6.85 | levelled: flush with the rim | the cup's flat top, CU | centre | sunk to 0.9 cup-heights above the rim, 16° down, and 41° further round (heading 177°): looking along the bristle rows, so the strip of bristles is seen from its end, crossing the face | rim / flat sand / the brush's end, pocket wall | clean |
| **W7 = W0** | 8.00 | the next landing | the next mold, WS | as W0 | as W0, one court down | as W0 | as W0 |

Variety (§2.12): W0→W1 distance halved, subject changes (mold → wall); W1→W2 height −0.1, tilt, the subject drops
from the wall to the floor; W2→W3 side (front → right-front), height −0.16 (to the floor), a new subject enters;
W3→W4 direction of travel reverses in depth (we retreat, it advances), height +0.1, angle 10° → 28° down, subject
(brush → heap); W4→W5 angle 36° → 57° down, we go over the edge with the sand; W5→W6 angle 57° → 16°, height,
41° of orbit; W6→W7 size, subject.

## The moves

1. **Landing creep (0.0–0.9 s).** *From W0, creep right along the floor so the mold's weight settles in a nearly
   still frame, landing on the twist.* Axes: truck right (lead), heading +4°. Passes: the near group slides out of
   the left edge. Speed: slow in from the flip's follow (0.2 → 0.6 units/s), never zero.
2. **Leap (0.9–1.55 s).** *Go in with the mold's rise — 1.3 units in 0.65 s — so that we are close on the wall when
   its pieces let go, landing on W1 as the rim clears the middle of the wall.* Axes: push (lead, the fastest
   station-frame move: 2.4 units/s) + truck right. Something big changes: the distance halves, the mold leaves by
   the top (§1.8: blocked, then open). Passes: the pocket and its brass corner go under the lens.
3. **Fall (1.55–2.45 s).** *Sink and drift right with the falling pieces, slowly, so each one is seen to leave the
   wall, slide and stop, landing on W2 as the last comes to rest.* Axes: crane down (lead) + orbit 8°. Speed 0.4.
4. **Sweep (2.45–3.9 s).** *Travel right and down to the floor against the brush's way round the castle, so that we
   are low on the right flank when it comes round with the sand, landing on W3 as it appears.* Axes: truck right
   0.4 (lead) + descent 0.16 + orbit 11°. The brush goes out of sight behind the castle and is revealed again
   (§1.8); the sculpture's wall slides across the whole frame.
5. **Lead (3.9–4.95 s).** *Retreat ahead of the brush to the pocket's corner, then rise over the heap as the brush
   sets it down in front of its bristles, landing on W4 as the push starts.* Axes: pull back and left 0.5 (lead) +
   pan 9°, then crane up 0.06 + tilt down 18°. Passes: the brush block and its handle, 0.26 from the lens.
6. **Tip (4.95–5.8 s).** *Stay over the heap at one distance as it is pushed to the brass edge and go over the
   edge with it, tilting down as it falls, so the sand that was pushed is the sand that falls, landing on W5 as
   the stream starts.* Axes: truck with the heap (lead) + tilt down 29° + creep in over the lip.
7. **Fill (5.8–6.85 s).** *Hold the look into the cup while its level is low, then come down beside it and round
   it as the level rises, so the level is seen from the bottom to the rim and the strip of bristles is seen from
   its end, levelling it, landing on W6 as the strike ends.* Axes: crane down 0.21 (lead) + tilt up 41° + orbit
   41° (≤ 60°/s).
8. **Flip follow (6.85–8.0 s).** *Pull back along one straight line and sink to the mold's waist as it rises out of
   the pocket, rolls its filled face past the lens and comes down, landing on W0 as it touches.* Axes: pull back
   0.3 (lead) + descent + pan 12°. Passes: the mold itself, half a mold-width from the lens. One rise in speed, one
   fall, into the landing creep.

By the numbers (§1.14, `scratch/r2/smooth.py` on the built file): heading 88° → 178°, monotone (never less than
+0.5°/s); turn rate ≤ 60°/s (round the cup), ≤ 14°/s before the fill; speed relative to the world ≤ 3.4 units/s
(the rise over the heap at 4.7 s; the leap is 2.5), never below 0.17; no reversal of heading or scale; the speed
across the loop point is continuous (0.76, 0.35, 0.24, 0.23 units/s over the four frames round it). Two places
are deliberately brisk and were looked at frame by frame: the leap (0.9–1.5 s) and the rise over the heap
(4.5–4.9 s, the brush's handle passing 0.26 from the lens). Lens-to-brush clearance (`scratch/r2/clear.py` against the sim's
brush poses): ≥ 0.18 station units everywhere.

## One beat seen differently on each station (07:40)

The director's proxy, on the rough loop: "the five stations are the same eight seconds of camera five times." So
the **reveal** — the two keys while the mold lifts and the pieces fall (1.55 s and 2.45 s) — differs per station
(`build.py`, `CAM_VAR`, built with `--set camvar=1`); the landing, everything from the low pass at 3.9 s on, and
therefore every hand-over, are the same path (frame 0 and its velocity do not change; frames 1–117 do).

| Station | Reveal | Lens at 1.55 → 2.45 s | Why this one |
|---|---|---|---|
| 0 castle on marble | level, at its waist | 0.43 above the floor, 1–4° down, 1.7 → 1.5 away | the reference: the whole castle, battlements in frame |
| 1 starfish on slate | **from low on the floor, looking up** | 0.13 → 0.11 above the floor, 8° → 4° up, 1.6 → 1.45 away | the star's points against the sky; the pieces land at the lens's height on the dark slate |
| 2 pyramid on oak | **from above its shoulder** | 0.89 → 0.80 above the floor, 16° → 19° down, 1.8 → 1.6 away | the steps and the floor round them: the pieces are seen landing |
| 3 fluted dome on the checker | **close on the wall** | 0.41 → 0.31 above the floor, level, 1.3 → 1.22 away | the dome fills the frame (78 % of its height); its flakes are the largest of the five |
| 4 turtle dome on terrazzo | level, as station 0 | as station 0 | the last station hands back to the first on the same framing |

Checked per varied station: heading still monotone, acceleration unchanged, lens-to-brush ≥ 0.39 (station 3, the
brush's first entry), a sheet of each (scratch/r4/var_check.png). The uniform frames are kept
(renders/r3_uniform/).

## Checks

- The loop: frame 240 of a station against frame 0 of the next, rendered: 78.2 dB (16:9), 77.9 dB (9:16) — identical
  (second version of the path; re-measured on the delivered frames, see LOG.md).
- Probe table for both shapes before every render; a frame sheet every 4th frame; the waypoints judged full size.
