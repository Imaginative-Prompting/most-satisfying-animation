# DESIGN — fifth version (revision 3 as delivered, 29 Nov 2026)

> The owner on revision 2 (29 Nov 03:33): "sand grains seem to disappear ... they should just bounce and spread out
> realistically then all of that gets brushed up but you chose to have a set amount on the ground". This section is
> what changed for revision 3. Everything it does not name (sculptures, losses, floors, molds, camera, the flip, the
> sound recordings) is revision 2 as described below, unchanged.

**The grains.** The sand that leaves each sculpture is one population of real grains, every one the castle's size
(radius 0.00111 of a station): castle 40,000, starfish 38,158, pyramid 143,000, fluted dome 86,935, turtle 77,698.
They are born at the break after the piece lets go (from frame 56), run down the face, fall, hit the floor (first
contacts from frame 69-73), bounce, spread and come to rest before the brush reaches them (Opus's position-based
grain solver, `sand_grains.py`). Each grain keeps its identity from the break until the heap takes it: nothing
appears, fades, sinks or is culled, and nothing lies on a floor that was not seen to arrive there.

**The floors' bounce.** Each floor has its own restitution: marble 0.50, slate 0.45, oak 0.35, glazed ceramic 0.50,
terrazzo 0.45 (the sculptures' sand walls do not bounce). The grains are drawn in the sculpture's sand, each with
its own tone, so the lying sand stands out from every floor at phone size (measured at frame 120: marble 24,
slate 41, oak 25, checker 39, terrazzo 24 CIE76 units against the floor under it).

**The engulf rule.** From the brush's first touch the swept sand is ONE heap (the delivered height field: bulldozed
at repose, pushed, poured over the lip into the mold, levelled, struck) that starts EMPTY and grows only by taking
grains in. A grain stops being drawn only on the frame the heap over its last drawn place stands at least as high as
its top, and never under the bristles on that frame; until then the bristles carry it. The heap is drawn as packed
grains of the same size and tone, so grains and heap read as one sand. The bristles never go into a sculpture: their
ends splay into the foot's hollows only while the head sweeps within about 0.1 of the foot, and are straight over
open floor.

**The talus.** Grains that come to rest ON a sculpture stay there to the end of the station: 43,058 on the pyramid's
treads under the lost corner, 27 on the starfish, 139 on the fluted dome, 122 on the turtle. The brush leaves one
grain on the starfish's floor and a few in the fluted dome's flute valleys; they stay too.

**The hand-off carry.** At a hand-off the sculpture becomes the giant behind the next one (eight times larger on
screen). Every resting grain still inside either picture at the last frame is drawn in the next station at the
same place until it has left the picture, so not one grain blinks at the cut (in the Short: two of the starfish's
and eight of the fluted dome's; none in 16:9).

# DESIGN — fourth version (revision 2 as delivered, 28 Nov 2026), kept as record

> The owner on the revision: the sand "should be much less clumpy and actually look like the fine sand that would
> fall from the sides of the sculptures"; "the sand shouldn't just appear it should actually fall off of the
> sculpture"; the camera "makes me feel nauseous". On the first proof: "Camera b and sand is closer but it still
> feels like it generates rather than actually seeing missing bits from the sculpture". On the second: "The sand
> reads good from that now, needs to have more sculptures and proper sounds and everything though". This section
> is the design as delivered. The sections below it are the first revision (28 Nov 08:50) and round 1, kept as record.

**One sentence.** A mold lifts straight off a sand sculpture; one part of the sculpture, on the side facing us,
cracks and gives way; a quarter of it runs down the wall as fine sand and lies at the foot, the rest slumps where it
stood; a brush sweeps the fallen sand to the edge of the floor, where it pours into a mold one eighth the size and
is struck flush; that mold turns over and is the next sculpture, on a different floor; five times, and the fifth
hands back to the first; filmed by a lens that only, slowly, pushes in and drifts a little round.

**The loss.** One whole feature a sculpture, on the lens's side, big enough to point at on a phone: a battlement
tooth (castle), the point of an upper arm (starfish), the corner between the two stairways, two tiers high
(pyramid), one rib slid away (fluted dome), a chunk of the front plate through the lip of the cap (turtle). The
order on screen is always: the crack, the piece letting go, the sand leaving it, the gap. The SHAPE that goes is
two to four times the next cast, so it can be seen; the SAND that leaves is exactly the next cast (the next
sculpture is 1/8 the size, its sand 1/512); what does not leave lies where it fell, as a talus on the ledge under
a block or as a low apron under a slide. Nothing heals: the sculpture stands to the end of its station with the
part missing, and the next one comes out of its mold whole.

**The sand is one body.** No grains, plates, clods or beads anywhere. Loose sand is a height field with a 32° angle
of repose (`sand_field.py`, Opus): it lies in one soft pile under the place it fell from, is bulldozed by the
brush, runs to the edge. It is drawn (`build.py`) as a surface in the sculpture's own sand, its grain as fine on
screen beside the small mold as beside the big sculpture (the prompt: "we hide the fact that the sand breaks into
finer pieces"). Points are drawn only where sand moves: the stream down the wall (born at the break, in rivulets),
the front ahead of the bristles, the sheet into the mold.

**The mold and what is in it are one.** No twist, no wobble. It lands, settles with its sculpture, lifts straight.

**To the mold.** One calm arc of the brush gathers the pile; one push takes it to the floor's edge above the next
mold; the sand leaves the edge as a sheet into the mold's mouth. The mold is seen filling; the last of the sand
stands as a mound above its rim; one stroke pulled back across it leaves it flush. The floor is clean. No brass
lines, no kerbs: the brush alone gathers.

**The place.** Five hard floors (polished white marble, honed dark slate, smoked oak parquet, glazed checker tile,
cream terrazzo) and the dressed courts of the revision. Each court is the one before at 1/8 about one fixed point
and turned 25°, so that the camera's slow arc closes into the loop.

**The camera** is in `SHOTS.md`: "camera B", the one he chose. A fixed lens, 27° down from the front right; the
world grows eightfold and turns 25° a station; the push is slow on the lift, the collapse and the strike and faster
while it follows the heap. The same move for every sculpture.

**Sound** (`ASSETS.md`, Astra): the mold set down on each floor with that floor's own recorded contact, the lift,
a short shear in sand for the break, an hourglass hiss with the stream, the patter of sand on that floor, the
brush on that floor, the push, sand into a plastic bucket for the fill, the strike, the flip; quiet outdoor air
through the loop point. 22 CC0 recordings, nothing synthesized, each cue on the frame the simulation reports.

---

# Sandcastles All the Way Down

> **Round 2 (28 Nov) changed the design.** This first section is the film as it now is; the round-1 design follows
> below it, unchanged, for the record. The owner's four notes and how each is answered: `REVISION-PLAN.md`. The
> camera, shot by shot: `SHOTS.md`.

## Round 2 — the film as revised

**Pitch.** A sandcastle is lifted out of its mold on a marble court at golden hour; pieces of it break off and fall;
a hand brush gathers exactly those pieces and sweeps them over a brass lip into a small mold sunk in the floor, where
you watch the level rise to the rim — and that mold turns over on a new floor as the next sculpture, one eighth the
size, a quarter-turn round. One camera spirals down through five courts and arrives where it began.

**The spiral.** Each court is the one before at 1/8 size *turned 90°* about the same point (`common.py` v2). So the
world is a Droste spiral: the camera's heading can increase for ever (+90° per station) and the loop still closes.
A station's mold waits against its right wall, is filled from above by the parent's brush, and rolls over to the
middle of its own court.

**Stations.** As before — bucket castle / marble, starfish / slate, stepped pyramid / oak, fluted dome / ceramic
checker, turtle dome / terrazzo — 8.0 s each, 40.0 s in all, 30 fps, 1200 frames.

**The sand (his notes 1 and 4).** All the loose sand exists from the first frame of a station as grains that are
part of the sculpture inside its mold: crust plates on the walls (one grain thick, 0.07–0.11 across), chunks on the
top corners, a squeeze at the foot. The mold is twisted loose and lifted; each piece lets go as the rim passes its
top edge, tips away from the wall, falls and breaks on the floor, 0.03–0.26 out from the foot. Nothing is created
after that. The brush gathers the pieces into one heap that keeps its volume (grains pile up, they never pass
through each other), pushes it to the pour edge, and it falls as a stream into the next mold, whose level rises by
exactly the volume that has landed — heaped under the stream and spreading to the walls, never a level sheet — to
92 % with the last sand as a loose mound on it; one pass of the bristles presses the mound in and leaves it flush. The filled mold *is* the next
sculpture. What is drawn for a grain: an irregular clod of the sculpture's own material at the sculpture's own
grain size, and on the floor a skin that closes the gaps inside a broken-off piece, so a flake is a solid clod and
the heap is a heap. Audited per grain (Opus: none appears, teleports or vanishes in view), and independently on
the cached paths and the built scene (Astra: every first appearance is attached to the sculpture, the mold or
other sand; the sand in the cup never exceeds what has crossed its rim; the heap's drawn volume against what
lands).

**The place (his note 2).** A sunken stone court dressed as somebody's working corner: terracotta pots with an olive
and lavender, a stool with a water jug and a folded cloth, a brass lantern, a basket, a stone bench with a bowl —
three groups, near / middle / far (Neon, `props.make_dressing`). Every court has them, so they stand tiny in the
pocket beside the next mold and giant in the haze beyond the wall: the same things at three scales in one frame.

**Colour.** Unchanged in intent: sand gold dominant; the five floors as supports; cool shadow; turquoise for the mold
only (the dressing has none). New: warm haze — every material fades with distance into the sky's own colour, so the
giant parent courts dissolve (and the level beyond them vanishes completely, which is what lets the loop close).

**Light.** One low sun, 21° up, always 68° to the left of the lens — it belongs to the camera's world, so as the
camera goes round, the shadows turn across the floors like a sundial and every landing is lit the same way: a lit
side, a shadow side, a long shadow toward the lens's right. f/1.2: the near props and the far giants fall soft.
(Three versions were tried: progress/rev-look-ABC.png.)

**Camera (his note 3).** `SHOTS.md`. In one line: low and level on the landing; a leap in with the mold's rise, to
half the distance, while the pieces let go; down to the floor against the brush's way round; back to the pocket's
corner ahead of the heap and up over it; over the brass lip with the sand and steeply down into the cup while its
level is low; round the cup as it fills, to look along the bristles for the strike; out along one line with the
flipping mold to the next landing. One beat, the reveal, is seen differently on stations 1–3 (low / from above /
close). 26 mm in both shapes; the Short stands a fifth nearer at the landing.

**Beats (station-local seconds).** land 0.00 · settle 0.30 · twist 0.40–0.80 · lift from 0.85 (rim clears the top
1.75) · pieces break off and fall 0.9–2.6 · sweep 2.7–3.7 and 3.8–4.8 · push 4.9–5.7 · pour and fill 5.5–6.6 ·
strike-off 6.6–6.85 · flush face held · flip 7.0–8.0 = the next landing.

**How the loop closes.** By construction, in "render space": everything hangs from one root that scales ×8 and turns
−90° over a station, so at frame 240 the next court sits exactly where this one sat at frame 0; the camera path,
focus, sun and haze are periodic in that space. Shadow casting is decided by a thing's scale, not its level, so the
seam is self-consistent. Checked by rendering frame 240 of a segment against frame 0 of the next: 76 dB / 82 dB.

**Sound.** Re-timed to 8 s stations; no pats; new and featured: the twist, the sand breaking off and landing on each
floor, a longer pour heard from beside the cup (Astra; `ASSETS.md`).

**Render plan.** EEVEE, 32 samples, ≈ 1.2 s per frame at full size with the dressing, the far levels and the sand.
150 queue-minutes: tests and the proof strips ≈ 57 (the proof was rendered six times), the rough loop = the even
frames of every station at full size (24), the final = the odd frames of the same builds (24), the rest reserve
for re-rendering stations whose sim changes after the rough.

---

## Round 1 — the design as delivered on 27 Nov (kept as written)

**Pitch.** A sandcastle stands on polished marble among the crumbs that fell off it; a hand brush sweeps every
crumb into a small turquoise mold sunk in the floor, the mold turns over onto a different stone and lifts off a new
sculpture one eighth the size — five sculptures, five floors, one unbroken push-in at golden hour, and the fifth
hands back to the first.

## The act (one sentence)

Sweep the fallen sand into the little mold in the floor, flip it, lift it: a new, smaller sculpture.

## Sculptures and floors, in order

| # | Sculpture (from a simple beach mold) | Floor it stands on | What the landing sounds like |
|---|---|---|---|
| 0 | bucket castle (tapered, crenellated) | polished white marble, grey veins, thin joints | hard bright stone click |
| 1 | starfish | honed dark slate tiles | lower, duller stone knock |
| 2 | stepped pyramid | smoked oak herringbone parquet | warm hollow wooden thump |
| 3 | fluted shell dome | glazed ceramic checker tile (ivory / deep navy) | bright glassy clack |
| 4 | turtle-shell dome | cream terrazzo with chips | dense dry thud |

Each is exactly 1/8 the size of the one before (`common.SCALE`); after #4 comes #0 again at 1/32768.

## Where this is

A sunken stone court at golden hour. Every floor is a shallow rectangular court cut into the floor before it: the
court's walls are the cut edge of the bigger floor, and above the back wall the previous floor runs away to the
previous sculpture, eight times bigger, soft and out of focus. So **near**: the pocket in the floor with the next
turquoise mold waiting in it (and, tiny inside that, the one after); **the act**: the sculpture, its crumbs, the
brush; **far**: the court's walls (the cut edge of the bigger floor, clad in it), the upper floor beyond, and a
potted olive in the corner whose leaves move. The place *is* the idea: you are always standing in the
mold-pocket of a bigger world — and a 1/8 olive already stands in the pocket beside the next mold.

*(Changed while building, 19:20–19:50: the giant ancestor sculpture never enters either frame, so it is not built;
levels −1…4 only. The lifted mold leaves by the top of frame. The two pats are given by the brush's wooden back.
A mirrored sun (from back-right) was tried at 19:45 and dropped: flatter, and the lit wall out-shouted the sand.)*

## Colour (designed before building)

| Role | Colour | Where |
|---|---|---|
| Dominant | sand gold `#C9A46B` (sunlit `#E8C88E`, shadow side `#7A5A3A`) | sculptures, crumbs — the most saturated warm in frame |
| Support 1 | stone neutrals: marble `#ECE8E1`/vein `#A7ABB0`, slate `#2E343A`, smoked oak `#5A3E2B`, tile ivory `#EFE6D2` + navy `#1F3044`, terrazzo `#E6DCCB` | the floor of each station |
| Support 2 | cool shadow blue `#2F4A5E` (sky fill in every shadow) | shadows, reflections, far distance |
| Accent | turquoise `#17B3AE` | the mold, and only the mold |
| Brush | beech `#C89B6A`, dark horsehair `#2A2420`, a copper band `#B87333` | the tool |

Warm = light and the sand; cool = shadow and distance. The act's change is a colour event: speckled, crumb-strewn
floor → clean gleaming stone, and empty turquoise cup → cup filled flush with gold.

## Light

One low sun (elevation ≈ 22°, from back-left, warm `#FFD9A8`) so every sculpture gets a rim of light and throws a
long shaped shadow toward camera-right; cool sky fill from a gradient/HDRI world; polished floors carry a moving
reflection of the sculpture and the sky. **Quiet life:** the sun's azimuth swings ±5° and its strength breathes a few
percent on a 35 s sine, so the long shadows slowly sweep like a sundial and return; a sun is scale-free, so it loops
exactly. Second: the olive's leaves sway on an exact 7 s loop.

## Camera — one move, in both shapes

The camera never cuts and never turns. The world scales about one fixed point (the middle of the pocket) by ×8 per
station, which is exactly a straight dolly along the line from the lens to that point, eased: nearly still through
the landing and the reveal, pushing in through the sweep, settling as the next mold lands (`common.zoom_u`:
6 % constant creep + a smootherstep push from 2.3 s to 6.9 s, so velocity is continuous across every station and
across the loop point). Depth of field is constant in camera units, so it looks the same at every scale.

- **16:9:** three-quarter view from front-right (camera at (2.85, −2.95, 2.75) looking at (0.10, 0.80, 0.44), 44 mm,
  f/0.8 in level units): sculpture right of centre, pocket and mold lower centre, the olive and the walls' corner
  upper left, brass coping across the top.
- **9:16:** its own camera, same world ((0.95, −2.45, 3.55) → (0, 0.80, 0.34), 40 mm on the long side): steeper, the
  sculpture in the upper-middle, the pocket below it (above the bottom fifth), the olive at the left edge, clear of
  the right edge where the Short's buttons sit.
- The push holds the wide view longer than a plain ease (x^1.35 inside the smootherstep) so both brush arcs are seen
  round the whole sculpture before the camera goes in.

## One time round (35.0 s = 5 × 7.0 s, 30 fps, 1050 frames). Station-local seconds:

| s | Beat |
|---|---|
| 0.00 | The full mold lands upside down on the new floor, one edge first, and rocks flat by 0.28 — the placing sound, coloured by the floor. |
| 0.46, 0.74 | The brush comes down bristles-up and pats the mold twice with its wooden back, then leaves upward. |
| 1.05–2.00 | The mold lifts straight up, a hair of stick then release; the sculpture is revealed; crumbs break off and a film of dust settles round the clean ring where the flange stood (1.10–2.25). |
| 2.0–2.3 | Held instant: the finished sculpture, the mess round it. The mold leaves by the top of frame; the brush returns from the right. |
| 2.33–3.43 | Brush arc 1: front → left → back. The wide view is still held. |
| 3.55–4.50 | Brush arc 2: back → right → front. A narrow ridge is left in front; the push-in begins. |
| 4.60–5.50 | The long push: the ridge goes over the pocket's brass edge and streams into the next mold (pour 5.13–5.95, peak 5.3). |
| 5.55–5.80 | One quick flick — the last bit that held on (the change of rhythm). |
| 5.80–6.02 | Strike-off, a pull-back from the mold's front edge: the sand is left dead flush with the rim; the brush lifts away. |
| 6.02–6.20 | The flush gold top sits still, in the clear. Nothing loose anywhere. |
| 6.20–7.00 | The filled mold rises, turns over toward the lens (the flush face shows), and comes down on the next floor at 7.00 = 0.00. |

The small surprise: inside every pocket you can already see the next pocket and its mold, and the next inside that.

## How the loop closes

By construction. All five stations share one layout in "level units"; station k+1 is that layout scaled 1/8 about
the origin, and the root's scale is `8^(k + u)`. Frame 1050 would be frame 0 with every level index shifted by 5,
and the level stack is periodic in 5, so the pictures are identical. Each 7 s segment is rendered in units
normalised to its own station (numbers stay near 1; nothing drifts). **Sand getting finer** is hidden four ways: the
crumbs are a power-law of sizes so there is always smaller stuff to see as we close in; lumps visibly crumble under
the bristles; the pour drops out of sight into the cup; and the last strokes put the bristles themselves across the
close-up. What is left in the cup is a flush surface of fine sand at the new scale.

## Sound (owner: loop5-astra; full list with sources and licenses in `ASSETS.md`)

Real CC0/public-domain recordings of the acts themselves, used as recorded, different passages per station:
a plastic mold of damp sand set down on stone / slate / wood / ceramic tile / terrazzo-concrete; pats on a plastic
bucket; sand releasing from plastic; grains pattering on a hard floor; a hand brush sweeping sand on a hard floor
(long strokes, a short flick, a strike-off); sand pouring into a plastic container; a quiet outdoor room tone.
35.000 s, events on their frames from `timing.json` (+ `cache/sand_events_k.json`), tails wrapped under the start,
−16 LUFS, < −1.5 dBTP.

## Timelapse (owner: loop5-neon)

Every member calls `common.save_step()` from inside Blender whenever its part changes (numbered atomically into
`timelapse/steps/`, logged in `timelapse/steps.md`), and the lead saves the assembled scene at each integration.
The film (45–90 s) is rendered from those files in order: an outside three-quarter view of the set with the film
camera standing in it, wire → solid → material → the final frame, a caption per step. Workbench/low-sample EEVEE,
inside its own 15-minute allowance.

## Render plan against the limits

EEVEE (Blender 5.2, M5 Ultra), 32 samples, light motion blur, no noise by construction. 1050 frames × 2 shapes at
30 fps. The 120 queued minutes, as they went (≈118 used): look-dev and tests ≈ 24; rough loop 11 (half-res, every
2nd frame); a first final of station 0 with the damp-sand skin (11, at 1.40–1.77 s/frame — superseded); the last pass
on sim v18 with the skin off (≈ 34, at 0.73–1.2 s/frame); the pour frames again with the grain-bed fill (11);
previews and proofs of the sims in between; and 17 on the 16:9's in-between frames for a 60 fps version that was
withdrawn (see README: the in-betweens lacked motion blur). Finals went out as 1–5-minute tickets per segment and
shape, so a late fix re-rendered one frame range, not the film. Delivered: 30 fps, both shapes.

## Hours

18:18 design + briefs · 18:45 block-in · 19:48 look frame (two light/colour versions) · 20:48 rough loop + rough
sound + timelapse test · 20:50–22:00 passes: timing, sand, light/colour, camera, surroundings · 22:00–23:20 finals
by segment, sound fine mix · 23:38 encode, seam checks, README/ASSETS · 00:18 done.

## Who makes what

- **loop5-fable (lead):** design, layout and timing (`common.py`), floors and courts, light, cameras, mold
  choreography, assembly (`build.py`), all loop renders, integration, delivery.
- **loop5-opus:** the sweep — brush, grain simulation, crumble, pour, the sand rising flush in the mold.
- **loop5-neon:** the five sculptures and their molds, sand and plastic materials; the timelapse film.
- **loop5-astra:** all sound, `ASSETS.md`, encode and seam-check tools.
