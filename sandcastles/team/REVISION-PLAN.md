# REVISION-PLAN — "Sandcastles All the Way Down", round 2 (lead: loop5-fable)

Clock: started Sat 28 Nov 04:09:04, **deadline 09:09:04**. Plan line 04:39 · origins proof to him 05:54 · rough loop
07:09. Render allowance 150 queue-minutes (loop) + 15 (timelapse), queue name `os2-r5`, every job through `tools/q.sh`.
This file is also the team brief: read your section, then `common.py` (rewritten by 04:35 — it is the contract).

## How each of his four notes is answered

1. **"The sand appears out of nowhere."** → Every grain starts as part of the sculpture, inside the closed mold. The
   mold is twisted loose, then lifted; as its rim travels up, pieces that were stuck to it break away from the
   sculpture's edges and walls where the rim uncovers them — crust flakes off the walls, corner bits off the top
   features, a squeeze of sand at the base — and slide, tumble and fall under gravity to the floor, bounce, roll a
   little and stop. Nothing else is ever created: no dust sheet, no fade-in. The brush moves those same pieces; lumps
   crumble into smaller grains under the bristles (children leave the parent where it is; the parent shrinks by what
   leaves it). A per-grain audit (Opus) proves it: every grain's first frame is on the sculpture surface, every
   later frame continues the frame before, and no grain is removed while in view.
2. **"The single plant looks odd."** → Dress the court as a place (the director's pick): three groups of things that
   belong together — near, middle, far — arranged on purpose in every court (so the tiny court in the pocket has them
   too, and the giant court above us), clear of the act, each with its own shadow. Neon designs them.
3. **"Framing and camera."** → One continuous camera that *spirals* down through the courts: each court is turned a
   quarter-turn inside the one before (a Droste spiral: ×8 and 90° per station), so the camera orbits steadily one
   way, low and close, and never has to swing back. Shot cards in `SHOTS.md`. It starts each station low and level on
   the landing (court wall, coping and the giant parent world on the skyline), pushes in and round while the mold
   lifts and the sand falls, travels with the brush, drops over the brass lip into the pocket to watch the sand come
   over the edge into the next mold from beside it, then follows that mold as it flips past the lens and lands — which
   is the first frame of the next station. Each shape has its own lens and aim.
4. **"The mold gets filled without being filled."** → The fill is by volume and seen from beside the cup: the camera
   is in the pocket looking down into the open mold while sand comes over the lip. The level rises only by what has
   visibly landed in it (no gain, no shrinking grains); grains that land stay where they land and are buried by later
   ones; the strike-off moves the heap's top into the low places and leaves it flush. The filled mold then IS the
   next sculpture: there is no swap.

## What changes in the layout (common.py v2)

- **T = 8.0 s per station, 5 stations = 40.0 s, 30 fps, 240 frames per station, 1200 per shape.**
- **Each level is the one before scaled 1/8 AND rotated +90° about Z at the origin** (`common.THETA`).
  A point p of the next level sits at `Rz(90°)·p/8` in this station's frame.
- In a station's own frame nothing about the sculpture moves: court x ∈ [−2.72, 2.72], y ∈ [−2.40, 2.914], floor
  z = `Z_FLOOR`, sculpture at `SCULPT_POS` = (0, 1.4143). What moves:
  - the pocket is now x ∈ [−0.3643, 0.300], y ∈ [−0.34, 0.34]; **the pour edge is y = `POCKET_BACK` = 0.34**;
  - a station's own mold waits (opening up, rim flush with the floor above) **against its RIGHT wall** at
    `MOLD_WAIT_POS` = (2.135, 0), so seen from this station the next mold's mouth is at `NEXT_MOLD_POS` =
    (0, 0.26688), rim top at z = `Z_FLOOR`, right under the pour edge, as before (it was (0, 0.2912));
  - the flip goes from the right wall to the sculpture spot (lead animates it).
- No pats. The mold is **twisted** loose (0.40–0.80 s, ±4°), then lifts. `common.lift_dz(s)` and
  `common.lift_twist(s)` are the exact mold motion; use them, don't re-derive.
- Beats (station-local seconds, `common.EV`): land 0.00 · settle 0.30 · twist 0.40–0.80 · lift 0.85 (rim clears the
  base flare ≈1.25, clears the top ≈1.75) · crumble/fall 0.45–2.60 (everything at rest by 2.60) · sweep1 2.70–3.70 ·
  sweep2 3.80–4.80 · push 4.90–5.70 · pour 5.50–6.60 · flick 6.20–6.45 · strike-off 6.60–6.85 · brush gone 7.05 ·
  flush face held 6.85–7.00 · flip 7.00–8.00 (= next landing).

## Shot cards (summary; full cards in SHOTS.md)

| s | Move | For |
|---|---|---|
| 0.0–0.9 | **Landing**: low (lens at the mold's waist), level, 26 mm, a slow creep right; pocket and waiting cup in the foreground, wall + giant parent court on the skyline | weight of the placing |
| 0.9–2.6 | **Lift**: crane up 0.3 and push in while arcing right, tilting up with the rising mold then letting it leave by the top | watch the sand break off and fall |
| 2.6–4.9 | **Sweep**: travel right with the brush round the front, close to the floor, the sculpture crossing the frame, props passing near the lens | the brush moves those grains |
| 4.9–6.9 | **Pour**: lead the ridge to the lip, drop over the brass edge into the pocket, hover beside the cup looking 35°→15° down into it, sinking as the level rises | the mold fills because sand fills it |
| 6.9–8.0 | **Flip**: pull back and sink to waist height, panning left with the mold as it turns over past the lens and lands | the hand-over; ends on frame 0 |

Heading turns one way the whole time (≈ +10°/s, +90° per station); the light is fixed to the camera's world, so every
landing has the same low back-left sun.

## Who does what (same owners as TEAM.md; no subagents; append to LOG.md; save timelapse steps as you go)

### loop5-opus — notes 1 and 4: `sand_sim.py`, `sand.py`, `brush.py`, `cache/sand_*`
Your FINDINGS proposal is accepted as written. Additions and constraints:
- Use `common.py` v2 (T = 8, new EV, pour edge 0.34, `NEXT_MOLD_POS`, `lift_dz`, `lift_twist`). Tag from v20 up.
- **Size it for a close, low camera**: during the lift the lens is ≈ 2.3 units from the sculpture at waist height
  (sculpture ≈ 45 % of frame height), so a 0.02 lump is ≈ 25 px. Show clearly readable events: 6–10 corner/crust
  pieces (0.03–0.06) that visibly detach and tumble down the wall, a few dozen mid crumbs, a few hundred small
  grains shed along the rim line as it rises and from the rim as it clears the top. Total loose volume = the next
  cavity's volume, and it has to *look* like it. Sculpture-coloured, same material as the sculpture.
- **Fill = the next sculpture's own mesh, in the next mold's local frame, parented to the object I pass as
  `next_mold_obj`** (I animate that object: it waits upside-down, then flips; build nothing in station coordinates
  for the fill). Level rises from the cavity bottom to the rim by landed volume only. From `EV['flip0']` to the end
  of the segment the fill must be exactly the full next sculpture (flat base flush with the rim plane) and stay
  visible — it rides the flip; I no longer add my own sand-in-mold object. New signature:
  `sand.build(k, parent, sculpture_obj, next_sculpture_obj, next_mold_obj, seed=k)`.
- **The camera is in the pocket during the pour**: from s = 5.3 it hovers at about x 0.10–0.25, y −0.10–0.15,
  z 0.14–0.26 (station units), looking at the cup from its front-right, then leaves toward −x. So: the brush
  never goes nearer the camera than y = 0.19; the strike-off is a pull-back toward +y; after it the brush leaves
  up and back (+y, +z) and is hidden by 7.05. Sand must fall only into the cup: nothing onto the pocket floor.
- During sweeps the lens is 1.9–2.4 from the sculpture axis on the front/right side, 0.5–0.8 above the floor: keep
  the handle inside r = 1.6 of the axis.
- Deadlines: **05:20** station 0 complete in one tag (lift → fall → sweeps → pour → strike-off), with your audit
  numbers, so I can render the proof strip he is sent at 05:54; 06:20 all five; then refine on my notes.

### loop5-neon — note 2 (dressing): `props.py`; then the timelapse extension
- `props.make_dressing(seed=0)` → an Empty at the origin with children, in a station's own frame (level units,
  floor at z = `common.Z_FLOOR`; I parent one copy to every level, so it is seen at ×1, ×1/8 in the pocket and ×8,
  ×64 on the skyline). Keep `make_tree` working.
- A sunken stone court at golden hour where someone makes sand sculptures. Three groups that belong together, e.g.
  terracotta pots of three sizes (olive, lavender, a trailing herb), a weathered stool with a water jug, a brass
  lantern, a woven basket, a folded cloth — your call, but: no turquoise (the mold is the only accent), no loose
  sand, nothing that looks like it does a job in the act. Total ≤ 250k tris, real geometry, EEVEE, any sway loops
  exactly every **240** frames (T changed), no handlers.
- Zones in the station frame (court x ±2.72, y −2.40…2.914; walls 0.80 high):
  - **near** — front-left corner, x −2.6…−1.5, y −2.3…−0.9: it crops the left edge of the landing frame, 1–2 units
    from the lens; taller things here (to 1.6) are welcome;
  - **middle** — along the left wall, x −2.6…−1.9, y −0.4…1.4, below 0.9;
  - **far** — back wall both sides of the sculpture: x −2.6…−1.35, y 2.2…2.8 and x 1.45…2.6, y 2.0…2.8; the
    back-right group is the background of the fill shot (seen from inside the pocket), keep it quiet and under 1.2.
  - **Keep out**: r < 1.3 round the sculpture (0, 1.414); the lane x ±0.5, y 0…1.4; the pocket x −0.55…0.5,
    y −0.55…0.55; r < 0.8 round the mold's waiting spot (2.135, 0) and 0.8 either side of the line from there to
    the sculpture; the camera's corridor (0.6 either side of (−0.6, −1.9) → (0.9, −1.5) → (1.3, −0.9) → (0.2, 0.1));
    the front-right quadrant x > 0.6, y < −0.6 stays empty (camera).
- Deadline **05:10** `make_dressing` importable (blocked shapes are fine, final materials by 06:15). Then extend the
  timelapse (`timelapse/make_timelapse.py`: the old steps, then the revision's steps; 45–90 s total; clock order;
  BT.709 encode as before; ≤ 15 queue-minutes), final at ~08:30.

### loop5-astra — sound for T = 8.0, `audio/`, `loop.wav`, `ASSETS.md`, `tools/`
- 40.000 s. Events from `timing.json` (regenerated from common.py by 04:35) and Opus's new
  `cache/sand_events_k.json` when they exist; rough from timing.json alone until then.
- Gone: the two pats. New: the **twist** (0.40–0.80 s: a sand-packed plastic mold turned against a hard floor and
  against damp sand — two short turns), a longer more audible **fall** (0.9–2.6 s: sand and small lumps breaking
  off and landing on that station's floor — it is now a featured sound, close), a longer **pour** (5.5–6.6 s,
  sand onto plastic then onto sand as the cup fills — the pitch of a container filling), strike-off 6.60–6.85,
  landing at 0.00 as before, per floor. Real CC0 recordings only, as before.
- The camera is now close and low: closer, drier sound; the pour is heard from beside the cup.
- Tools: `tools/encode.py` 30 fps path for 1200 frames; `tools/check_seam.py` and my `tools/wrapstep.py` unchanged.
- Deadlines: 05:45 rough `loop.wav` (40 s) from timing.json; 06:50 with Opus's events for the rough loop; fine mix
  after the final sim tag.

### loop5-fable — camera, layout, floors, light, assembly, renders, checks, docs
`common.py` v2, `SHOTS.md`, the spiral layout and the far world (giant parent courts in haze), `build.py`, all
loop renders, the proof strip, stranger checks, README/LOG.

---

## How it went (written at delivery; the plan above is as it was sent at 04:20)

- **The spiral, 8-second stations, the dressed courts, the shot cards** — as planned. The camera was re-keyed three
  times after it was first rendered: closer at the lift and waiting at the lip for the heap (05:33, after the
  director's proxy saw the first rough at phone size), steeply down into the cup for the first half-second of the
  fill and round it to look along the bristles for the strike (05:52–06:06, after Astra measured that the cup's own
  wall hid the sand's surface), and one beat — the reveal — seen differently on stations 1–3 (07:40, the proxy's
  note on the rough). `SHOTS.md` has all of it.
- **The sand** went much further than planned. Opus's representation changed twice (grains → clods → crust plates
  that tip off the wall), the push had to be re-simulated when the gathered sand turned out to be squeezed to a
  twentieth of its volume (v45 → v46), the first appearances of twist-squeeze grains were fixed on three stations
  (v58), and the strike-off was changed so that it levels a loose mound (the "h" tags). What is drawn for a grain
  moved from `sand.py` into `build.py` and went through seven versions in an hour (bead → crumb → cluster → lump →
  clod → clod with a skin → clod with a gap-closing skin on the floor only).
- **The proof** (planned for 05:54) was sent at 06:34, on the sixth render of the strip. It was held on the
  proxy's instruction until the lift read at phone size and the pushed heap matched what lands; 45 minutes were
  given back for that (deadline 09:54).
- **Checks that did not exist in the plan** and carried the revision: Astra's independent tools on the cached
  paths and on the built Blender scenes (`tools/check_station.py`, `check_origins.py`, `check_fill_view.py`,
  `check_heap.py`, `check_overhang.py`), and Neon's stranger passes on every strip.
