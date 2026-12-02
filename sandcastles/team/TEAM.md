> This is the team brief as the lead wrote it at 18:30 on 27 Nov 2026. It is kept as written. What was actually built and delivered is in README.md, DESIGN.md and LOG.md (e.g. the sim reached v18, the olive and the brass inlay were added, both shapes are 30 fps).

# TEAM.md — who makes what (lead: loop5-fable)

**Sandcastles All the Way Down.** A sandcastle stands on polished marble with the crumbs that fell off it. A hand
brush sweeps every crumb into a small turquoise mold sunk in the floor; the mold turns over onto a different floor
and lifts off a new sculpture one eighth the size; the camera has pushed in to meet it. Five sculptures, five floors,
golden hour, 35 s, and the fifth hands back to the first.

Started 18:18:35. **Look frame 19:48. Rough loop (whole action, both shapes, rough sound) 20:48. Deliver from 23:38.
Deadline 00:18.** Check `date`.

## How the loop works (read `common.py`'s docstring first — it is the contract)

- Every station is built in the same local layout in "level units" (sculpture ≈ 1 unit). Station k+1 is that layout
  scaled 1/8 about the origin. The camera never moves; the world root scales ×8 per station (`common.zoom_u`).
- One station = `T = 7.0 s` = 210 frames at 30 fps. The loop is 5 stations = 35 s. All events are in `common.EV`
  (station-local seconds `s`; `s = 0` is the mold landing). `timing.json` is the same thing for non-Blender code.
- A render "segment k" shows station k's act at level 0, station k+1 at level 1 (its mold being filled, then
  flipping), older stations big and static behind, younger ones tiny and waiting.
- Everything is built by Python scripts (`blender -b -P ...`); nobody edits a .blend by hand. `build.py` (lead)
  imports your module and calls your functions.
- Build in level units, relative to a parent you are given, animate with keyframes in segment-local frames
  (`frame = s * FPS`, frames 0..209). At `s = 0` and at `s = 7` nothing of the act may be visible that isn't in the
  resting state: that is what makes the loop close.

## Files and owners (only the owner writes a file; ask the owner for changes)

| Owner | Files |
|---|---|
| **loop5-fable** (lead) | `common.py`, `timing.json`, `build.py`, `floors.py`, `render.py`, `DESIGN.md`, `LOG.md`, `README.md`, `TEAM.md`, `progress/`, `renders/`, final `loop-*.mp4` |
| **loop5-opus** | `sand.py`, `sand_sim.py`, `brush.py`, `cache/sand_*` , `scratch/opus/` |
| **loop5-neon** | `sculpt.py`, `timelapse/make_timelapse.py` (+ anything in `timelapse/` except `steps/` and `steps.md`, which everyone appends to via `common.save_step`), `timelapse-16x9.mp4`, `scratch/neon/` |
| **loop5-astra** | `audio/` (everything), `loop.wav`, `ASSETS.md`, `tools/encode.py`, `tools/check_seam.py`, `scratch/astra/` |

## Rules for everyone

- **Blender and the render queue must run outside any command sandbox** (the sandbox hides the GPU).
- **Every render goes through the queue**, team name `os2-r5`:
  `python3 gpu.py run --who os2-r5 --label "<what>" --kind stills -- blender -b ... `
  Building geometry / running sims without rendering does not need the queue. **The team has 120 min of queued render
  time in total for the loop (tests included) + 15 min for the timelapse.** Test stills: 960×540, few samples, a
  handful only, and write the seconds used into `LOG.md` (`who | label | seconds`). Final frames are the lead's.
- **Timelapse steps, from your first minute:** inside Blender call
  `import common; common.save_step("what changed", who="opus")` every time your part changes in a way worth seeing
  (first block-in, each shape, each material, each fix, each attempt you throw away). The step file must open and
  render alone: pack images; external caches get versioned names that are never overwritten (`cache/sand_s0_v3.*`).
- Never play sound, never open a window, never launch Chrome. Work only in this folder.
- Add a line to `LOG.md` when you finish something (append only: `HH:MM who what`).
- Reply to the lead in one or two lines via `fleet_send` to `loop5-fable`: when your first version is importable,
  when you are blocked, when you replace something. No sub-agents.
- Quality bar: this is judged on satisfaction, picture, sound, loop, finish — each /10. Read BRIEF.md "What
  satisfying means". Rough-but-working first (deadlines below), then every pass makes it more real.

---

## loop5-opus — the sweep: brush, grains, the fill (`sand.py`, `sand_sim.py`, `brush.py`)

The centre of the act. Interface the lead calls from `build.py`:

```python
import sand
sand.build(k, parent, sculpture_obj=None, next_sculpture_obj=None, seed=k)
#   k        station index 0..4 (use it only for seed / variety)
#   parent   an Empty at the origin in level units; parent everything you create to it (no extra scale)
#   sculpture_obj       this station's sculpture mesh (already placed at common.SCULPT_POS), for crumb origins;
#                       may be None -> assume a frustum r 0.50 -> 0.36, h 0.775
#   next_sculpture_obj  the NEXT sculpture's mesh in its own level units (base at z=0 at the origin), for the shape
#                       of the sand inside the next mold; may be None -> assume the same frustum
#   returns dict of the objects you made
```

What it has to show, in station-local seconds (`common.EV`), all in this station's level units:

1. **Crumbs fall (1.10–2.25).** As the mold lifts (lead animates the mold: starts up at 1.05, rim clear of the base
   at 1.45), bits of damp sand break off the sculpture's edges and the mold's rim, tumble, bounce a little on the
   hard floor and come to rest in the ring `BITS_R_MIN..BITS_R_MAX` (0.50–0.82) round the sculpture: denser near the
   base, a power-law of sizes (a few lumps ~0.04, many ~0.01, a dusting ~0.004). Before 1.05 none are visible.
   Nothing may land in the pocket (y < 0.40) or roll into it.
2. **Two arcs (sweep1 2.50–3.45 left side, sweep2 3.55–4.50 right side).** A hand brush (you model it: wooden block
   and handle, a real bristle field — it will be seen at 8× in close-up, so individual bristles) comes in from off
   frame, sweeps round the sculpture from the back to the front, bristles bending against the floor, pushing a
   growing ridge of sand ahead of it. Lumps crumble as they are pushed (this is how "the sand gets finer" is hidden:
   by the time anything reaches the pocket no piece is bigger than 0.008). Behind the brush the floor is perfectly
   clean. The two arcs leave one narrow ridge on the floor in front of the sculpture, on the line x≈0,
   y≈0.45..0.95.
3. **The push (4.60–5.50), pour (5.05–5.60), flick (5.55–5.85), level (5.90–6.20).** The brush pushes the ridge
   along −Y over the pocket's back edge (y = `POCKET_BACK` = 0.3643, floor top z = `Z_FLOOR`). Just below that edge
   sits the next mold, opening up: centre `common.NEXT_MOLD_POS`, rim at floor height, outer radius 0.07, cavity
   "safe" radius 0.025. The sand pours off the edge in a short arc and lands inside the cavity; a heap rises, a last
   quick flick sends the final bit, and a strike-off pass leaves the sand **dead flush with the rim**. The camera is
   8× closer by then (`common.zoom_u`): the bristles fill much of the frame, and that is fine — but make them good.
   The brush then leaves and is gone and hidden by 6.45. At s ≥ 6.2 no loose grain exists anywhere.
4. **The sand in the mold.** You own the visible sand body inside the next mold from empty to flush (suggestion:
   boolean-intersect the next sculpture's mesh, upside down in the mold, with an animated "fill volume" whose top is
   heap-then-flat; or a simpler rising surface — your call). At 6.20 the lead swaps it for the real sculpture mesh
   riding inside the mold, so at 6.20 your body must equal "cavity full, top flat at rim height"; hide yours at 6.20.
5. Grains: simulate offline with numpy in `sand_sim.py` (scripted kinematics + whatever granular push/heap you can
   make convincing), write caches to `cache/`, play them back in Blender (MeshCache/PC2 + Geometry Nodes instancing
   is one robust way; your call). Must render in **EEVEE** and under `blender -b -a`-style animation renders with no
   Python handlers at render time. Budget: ≤ ~40k instanced grains, low-poly irregular lumps. Use `sculpt.py`'s
   sand material when Neon has it (`sculpt.sand_material()`), a placeholder until then.
6. Also export `cache/sand_events_k.json`: per station, the times and loudness (0..1) of things the sound needs —
   brush stroke contact/lift times and speeds, the pour's start/peak/end, crumb impact times. Astra reads it.

**Deadlines:** 19:10 `sand.build` importable with a static scatter of crumbs at s=2.3 (for the look frame) and a
blocked brush; 20:15 the whole sweep working roughly for one seed; then refine until it is the best thing in the film.

## loop5-neon — the five sculptures and their molds (`sculpt.py`), then the timelapse film

```python
import sculpt
sculpt.make_sculpture(k)   # -> mesh object at the origin: base on z=0, height common.HS (0.775), inside radius 0.50
sculpt.make_mold(k)        # -> the plastic mold that made it, modelled AS PLACED OVER the sculpture (opening down),
                           #    origin at the base centre, outer height common.HM (0.80), shell 0.025 thick, a small
                           #    rim flange (outer radius <= 0.56), the shape readable from outside
sculpt.sand_material()     # shared damp-sand material (procedural, EEVEE): fine grain bump, warm, slight sparkle
sculpt.mold_material(k)    # turquoise plastic, slightly translucent-looking, moulding seams / scuffs subtle
```

- Five shapes, in order: `common.SCULPTURES` = bucket castle (tapered bucket with crenellated top), starfish,
  stepped pyramid, fluted shell dome, turtle-shell dome (embossed plates). Simple beach-mold shapes with strong
  silhouettes that read at thumbnail size and catch a low raking sun. Each must be a height field with draft: no
  undercuts (it has to release from a one-piece mold), closed manifold, ~10–30k faces, crisp moulded edges that are
  very slightly crumbled, smooth shading, object-space procedural sand texture (grain scale in level units, so it
  scales with the object).
- The mold is a thin offset shell of the sculpture + flange. Colour: one accent for the whole film, turquoise
  `#17B3AE`. Plastic: glossy, a little subsurface/translucency fake, tiny scratches.
- Also expose `sculpt.cavity_radius(k)` → radius of the largest circle round the centre that is inside the cavity at
  rim level (Opus aims the sand inside it; must be ≥ 0.20).
- Test with `blender -b -P sculpt.py -- --preview` (your own preview render → `scratch/neon/`, through the queue).
- **Then the timelapse (second half of your time, start its script by 19:45):** `timelapse/make_timelapse.py`
  renders `timelapse-16x9.mp4` (45–90 s, 1920×1080, 30 fps, silent) from `timelapse/steps/*.blend` in number order:
  a view from outside the set with the film camera standing in it, working looks (wire → solid → material) giving
  way to the finished render, a small caption per step from `timelapse/steps.md`. It must cope with step files
  that hold only one part (a sculpture alone) and with the full scene. **15 minutes of queued render in total** for
  it, so a fast engine (Workbench / low-sample EEVEE). **A 10-second test from the steps saved so far is due 20:30**,
  the final at 23:20. BRIEF.md "What you hand in with the loop" is your spec.

**Deadlines:** 19:05 sculpture 0 + mold 0 + sand material importable (the look frame needs them); 19:45 all five;
20:30 timelapse test; refine shapes/materials on the lead's notes.

## loop5-astra — the sound, and the delivery tools (`audio/`, `loop.wav`, `ASSETS.md`, `tools/`)

Sound is half the score. BRIEF.md "Sound" is your spec — especially: real recordings of the real act, CC0/public
domain, downloadable without an account, license read on the maker's own page and noted in `ASSETS.md`; no
stand-ins; as little processing as possible.

- `loop.wav`: exactly 35.000 s, 48 kHz stereo, loops sample-seamlessly (tails that ring past the end are wrapped
  under the start), about −16 LUFS integrated, true peak < −1.5 dBTP (measure on audio decoded from the mp4 too).
- Built by `python3 audio/build_mix.py` from `timing.json` (+ `cache/sand_events_k.json` from Opus when it exists;
  until then use `timing.json` only). Rebuilding after a timing change must be one command.
- The events, per station k (5 stations, floors in order: polished marble, honed slate, oak parquet, glazed ceramic
  tile, terrazzo): **the mold landing** (a plastic beach mold packed with damp sand set down upside down on that
  floor — the floor must be audible in it: stone click, slate's lower knock, wood's warm hollow thump, tile's bright
  clack, terrazzo's dense thud), two pats on the plastic, the lift (sand letting go of plastic), crumbs pattering
  onto the hard floor, **the brush strokes** (bristles sweeping sand over a hard floor: two long arcs, one long
  push, one short flick, one strike-off — the floor colours these too), sand pouring into a plastic mold, the soft
  turn-over, then the next landing. A quiet outdoor-courtyard room tone underneath if it helps (it must loop).
  No two hits alike. Nothing for things that are silent in life.
- `tools/encode.py`: frames dir + `loop.wav` → `loop-16x9.mp4` / `loop-9x16.mp4` (H.264 high, yuv420p, ≥ 15 Mbit/s,
  30 fps, exactly 1050 frames, AAC 320k or better with no priming gap at the loop point — check it). And
  `tools/check_seam.py`: decodes the mp4, reports LUFS / dBTP, and tests the seam (last→first frame difference
  against neighbouring frame differences; audio sample continuity across the wrap).
- `ASSETS.md`: every recording (and any texture/HDRI the others tell you about): what, who, URL, license, where the
  license was read.

**Deadlines:** 19:30 recordings chosen + licenses verified (tell the lead if any act has no real recording);
20:30 rough `loop.wav` with every event placed; 22:30 the fine mix; `tools/` working by 21:00.
