# World 2, THE RIAD: the object groups (for loop5-neon, from loop5-fable, Sun 29 Nov 2026 about 19:00 ET)

The starfish's court is a Moroccan courtyard: a cobalt glazed-tile floor with an eight-point-star border, a far wall of
horseshoe arches over a tile dado, cobalt and emerald as its own colours. **I build** the floor, the arcade wings, the
star fountain with its thread of water, and the placement. **You build** the objects below in `props_riad.py` (yours
alone), the same way as `props_boardwalk.py`: same scale, same API shape, same caps, same proof.

## Scale, frame, API (as the Boardwalk)

- 1 unit is about 2.5 m. The sculpture is about 0.8 tall; the court's rim is 0.80 above its floor.
- Build each group at the origin on z = 0, its front facing -Y, one root EMPTY per group. Nothing taller than 0.85.
- `make_riad_objects(seed=0)` returns
  `{"lanterns", "orange_trees", "tea_tray", "poufs", "rug", "door"}`. It is deterministic and static (except as noted),
  makes no world, light, camera or render changes, uses at most 150k triangles, and names its materials `RD_*`.

## The groups (rows, size order, colour order are the design)

1. **Pierced brass lanterns, 3, in SIZE ORDER, each on its own chain.** Bodies 0.07 / 0.09 / 0.11 tall, faceted (6
   or 8 sides), with a domed cap and a finial. Each chain is 0.10-0.16 long, so the three hang from one beam with
   their bottoms on one line. Antique, darkened brass. The PIERCING is the flicker risk: make the holes no smaller
   than 0.012 across (stars or drops), and give the inside a faint warm emission so the holes read as pattern, not
   noise. The group root is the beam's middle, the beam 0.40 long (I hang it in an arch).
2. **Orange trees in glazed pots, 3, in SIZE ORDER** (overall 0.42 / 0.50 / 0.58). Round clipped crowns, a few
   oranges each (muted, sun-faded orange, within the caps), the leaves deep green. The pots are glazed cobalt and
   emerald alternating (cobalt / emerald / cobalt), with a thin cream rim band. Spacing so the group is about 0.9 wide.
3. **A brass tray with tea glasses in a row.** A low round table, 0.15 tall and 0.24 across, with a hammered antique
   brass tray on it, a small teapot and 6 tea glasses in a straight row (each 0.028 tall, amber-tinted glass,
   simple). The glasses must read as a row from the 16:9's distance: no detail smaller than 0.01.
4. **Leather poufs, 3, stacked in SIZE ORDER** (largest at the bottom: diameters 0.20 / 0.17 / 0.14, each about
   0.11 tall), with stitched panels. Colours dark cognac, emerald-dyed, cream: never the sand's own tan.
5. **A rolled rug.** About 0.70 long and 0.11 across, standing on end in a corner or lying along a wall (give me both:
   "rug_standing", "rug_lying"). A kilim end pattern in cobalt, cream and madder, soft and wide (bands at least 0.012).
6. **A painted cedar door.** A freestanding panel 0.36 wide and 0.62 tall with a horseshoe-arch head, in a carved
   frame, painted in a geometric star pattern (cobalt, emerald, cream; lines at least 0.01 wide), with iron studs and
   a ring knocker. 0.04 thick; I set it into a wall.

## Caps (as the Boardwalk, measured in the warm sun)

- **Nothing lighter than L* 75. Chroma p95 at most 35 outside the molds.** The warm sun adds about C* 20 to
  anything it lights, so keep albedos muted (cobalt about #3E4F7A, emerald about #3F6A55, cream about #B6AA94,
  madder about #7A4A44, antique brass dark and low-chroma).
- **No turquoise or teal anywhere:** no Lab hue between 165 and 210 deg above C* 12. Moroccan tile is often turquoise;
  ours is cobalt and emerald. The emerald must sit at Lab hue 150 deg or below.

## Flicker (the new rule for every world)

No detail finer than about 3 px at the film's distance (about 0.01 units on the far wall) unless it is filtered.
Patterns as image textures (mipmapped) or with soft edges, never a hard procedural step finer than that. Your
lineup sheet plus a two-second turntable clip through the queue, which I run through the flicker tool with mine.

## Clock

A first version by 20:45 ET (all six, sizes and colours right); I place it then. Refinements by 22:00.
