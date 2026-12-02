# World 5, THE GARDEN: the object groups (for loop5-neon, from loop5-fable, Sun 29 Nov 2026 about 19:00 ET)

The turtle's court is a Japanese garden: a honed dark slate floor, a far wall of cedar verandas with paper screens in
two wings, moss green and maple red as its own colours, a raked white gravel bed in its own stone edge at a wall.
**I build** the floor, the verandas, the gravel bed and its raking, the living detail (one maple leaf drifting
slowly round the basin's water, a whole turn per station) and the placement. **You build** the objects below in
`props_garden.py` (yours alone), the same way as before: same scale, API shape, caps and proof. Restraint is the
style: few things, each one exact.

## Scale, frame, API (as before)

- 1 unit is about 2.5 m; the turtle is about 0.8 across; the rim is 0.80 above the floor.
- Each group sits at the origin on z = 0, faces -Y, under one root EMPTY. Nothing taller than 0.85.
- `make_garden_objects(seed=0)` returns
  `{"lantern", "basin", "maple", "bonsai", "fence", "stepping_stones", "rocks"}`. It is deterministic and static, makes
  no world, light, camera or render changes, uses at most 150k triangles, and names its materials `GD_*`.

## The groups

1. **A stone lantern (kasuga style), 0.44 tall:** base, shaft, platform, the light box with its window, the
   cap with curled corners, the finial. Weathered granite, soft gray; a little moss at the base.
2. **A stone water basin with a bamboo spout:** a low round basin 0.17 across and 0.08 tall with a square well
   cut in it. Two bamboo stakes carry a bamboo spout over it, and a bamboo ladle rests across it. Put an EMPTY
   named `water_anchor` at the centre of the well's water surface (its height = the water level). I put the water
   and the drifting leaf there.
3. **A red maple on a moss mound:** a moss mound 0.55 across and 0.07 high, with a small Japanese maple 0.60 tall
   whose crown is layered and airy, the leaves a sun-faded deep maple red (within the caps, never orange). The
   trunk is slim and dark.
4. **A bonsai pine on a stand:** a low dark wooden stand 0.12 tall, a shallow unglazed pot, a windswept pine
   0.20 tall with its foliage in pads.
5. **A tied bamboo fence (yotsume-gaki), 1.0 long and 0.30 tall:** posts every 0.25, three horizontal rails, the
   joints tied with black cord in neat crosses. The bamboo is a pale, weathered straw.
6. **Stepping stones in moss:** five flat irregular stones, 0.10 to 0.13 across, in a gently curving line 0.75
   long, each in a ring of moss, nearly flush with the floor (height at most 0.015).
7. **Three rocks in SIZE ORDER (a triad)**, 0.12 / 0.09 / 0.06 tall: weathered dark granite, low and settled. I
   set them in the gravel bed.

## Caps and flicker (as the Riad's)

- **Nothing lighter than L* 75; chroma p95 at most 35 in the warm sun; no turquoise** (no Lab hue 165-210 above
  C* 12). Moss about #4E5F3E, maple red about #74413A, stone #77736C, bamboo #9E9478, cord near black.
- **No detail finer than about 0.01 unless filtered.** Pine needles and maple leaves as clumps or cards with
  mipmapped textures, never single sub-pixel strands. A two-second turntable clip for the flicker scan.

## Clock

After the Riad's first version (20:45): a Garden first version by 22:30, refinements by 00:30.
