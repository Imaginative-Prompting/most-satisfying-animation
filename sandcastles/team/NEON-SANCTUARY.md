# World 4, THE SANCTUARY: the object groups (for loop5-neon, from loop5-worlds-b, Sun 29 Nov 2026 19:25 ET)

Ancient Greece, around the fluted dome (station 3). The floor is white marble, with a Greek-key border inlaid at its
edge. The far wall is two wings of a Doric colonnade on three steps, with the landing open between them. Its own
colours: WHITE, with BLACK-FIGURE TERRACOTTA. The rhyme: the dome's flutes are the columns' flutes. **I build the
floor and its key border, the colonnade, the placement and the living detail's motion. You build the objects
below.** Your file is `props_sanctuary.py` (yours alone). Do not edit build.py, common.py, floors.py, worlds.py,
world_sanctuary.py or WORLDS.md.

## Scale, frame, budget: as for the Temple (NEON-TEMPLE.md)

1 unit is about 2.5 m. The dome is about 0.7 tall. **Nothing taller than 0.78.** Each group is built at the origin on
z = 0, its front facing -Y, with one root EMPTY. Real geometry, smooth shading where round. Materials are named `GS_*`.
Everything is deterministic, static (except where noted under group 2), with no world / light / camera / render
changes, at most **150k triangles**, and runs under `blender -b`.

## The groups (the order is part of the design: size order, rows, symmetry)

1. **One unfinished column drum on its side** (`drum`). A Doric drum, 0.11 in diameter and 0.09 long, lying with its
   axis along X. It is unfinished as real drums were: smooth, with the flutes cut only as a band 0.012 deep at each
   end. Two square lifting bosses (0.018) stand out from its side. It is white marble, a little rougher than the
   floor, with soft chisel marks in the normal map (no fine high-contrast detail).
2. **An olive tree in a tall jar** (`olive`). A pithos 0.20 tall and 0.13 wide, terracotta, with two raised rope
   bands. A gnarled twin trunk rises from it to a rounded crown, total height 0.74 at most and crown 0.36 across,
   leaves silver-green (dusty olive above, paler silver below, hue 90-130, never teal). **The living detail is
   mine but lives in your crown:** build the crown as 8-12 leaf CLUSTERS, each its own object named
   `GS_olive_cluster_<n>`, parented to the root, its origin at the point where it joins its branch. I key a slow
   looped stir on each one (a few degrees). Leaves are lanceolate, each at least 0.010 wide and about 0.03 long (a
   touch larger than life: a hair-thin leaf shimmers), 60-120 per cluster.
3. **Black-figure vases in size order on a step** (`vases`). Five vases of ONE shape, a neck-amphora with two
   handles, 0.06 / 0.08 / 0.10 / 0.12 / 0.14 tall, left (small) to right (large). They stand evenly spaced on a
   white-marble step 0.70 x 0.10 x 0.04. Each is terracotta with black glaze in the black-figure manner: a black
   foot and neck, a meander band, a ring of tongues on the shoulder, a palmette-and-lotus chain round the belly.
   **No figures: no people, no animals, no signs or letters.** Put the decoration in an IMAGE texture (mipmapped).
   Terracotta is about `#8A5E4A` (muted: the warm sun turns it orange), black glaze about `#1E1A18` with a soft
   sheen.
4. **A bronze tripod** (`tripod`). A tripod cauldron: a round bronze bowl (diameter 0.12) on three straight legs with
   ring handles standing up from its rim, total height 0.30. The bronze is dark and warm, with roughness 0.4 or more
   and C* 35 or less in the sun, and **no green patina** (it reads turquoise).
5. **A marble bench with a folded cloth** (`bench`). A plain Greek bench: a white-marble slab 0.38 x 0.10 x 0.02 on
   two block legs with volute ends, 0.11 tall. A cloth (a himation) lies folded on it in a neat rectangle, in deep
   ochre-red wool with one black meander border along its edge (in an image texture).
6. **A laurel wreath on a pedestal** (`wreath`). A square white-marble pedestal, 0.10 square and 0.30 tall, with a
   simple moulded base and cap. On it lies a laurel wreath 0.09 across, two branches of paired leaves meeting at the
   front. The leaves are dull gold (a victor's wreath of gold leaf: rough, C* 35 or less) or dark laurel green, your
   call by the audit. Each leaf is at least 0.010 wide.

## Palette caps (as for the Temple)

- **Nothing lighter than L* 75 in full sun, nothing more saturated than C* 35. No turquoise or teal.** White marble
  here is about `#B4B2AE` albedo (a light gray-white: in the sun it must stay darker than the lit sand), lightly
  veined.
- The sun is `#FFBE7A` at 13.0. Pre-compensate as before.

## Anti-flicker

At the film's distance this court is about **480 px per unit**. **No line, stripe or leaf finer than 0.008 units**
unless it lives in an image texture (mipmapped) or has soft edges. The vases' decoration is in an image. The olive
leaves are 0.010 wide.

## API

```python
import props_sanctuary as ps
groups = ps.make_sanctuary_objects(seed=0)   # {"drum", "olive", "vases", "tripod", "bench", "wreath"}
```

## Downloads, proof, clock

- CC0 only, from the maker's own page, into `assets/<site>/<id>/`. List each one at the top of your file.
- A lineup sheet `progress/neon-sanctuary-lineup.png` on a white-marble-like floor, beside a sand-coloured reference
  cone, under the low warm sun, with your L* / C* / hue audit. Render through the queue (one ticket at a time).
- **First version by 21:30 ET.** The Temple's refinements come first if I send any.
