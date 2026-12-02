# World 1, THE BOARDWALK: the seven object groups (for loop5-neon, from loop5-fable, Sun 29 Nov 2026 about 17:52 ET)

The look frame for his morning: the castle at f112 in both shapes, at delivery quality. **You build the objects; I
build the floor, the cabanas, the pool and the rope rail's line, place everything and render.** Your file is
`props_boardwalk.py` (yours alone). Do not edit build.py, common.py, floors.py, props.py or WORLDS.md.

## Scale and frame (one scale for the whole world)

- Court units. **1 unit is about 2.5 m.** The castle is 0.775 tall (a two-metre sand sculpture). The court is a pit
  0.80 deep: the cabanas fit under its rim (about 0.75 tall).
- Build every group **at the origin, standing on z = 0, its front facing -Y** (toward the lenses). One root EMPTY per
  group; everything else parented to it. I move and turn the roots.
- **Nothing taller than 0.85.** Real geometry, no alpha cards. Smooth shading where it is round.

## The groups (sizes in units; the order he asked for is part of the design: rows, size order, colour order)

1. **Folded deck chairs, a row of 4.** Each one is folded flat and stands leaning back about 10 deg (as they lean on
   a rail). It is 0.44 tall, 0.24 wide and 0.06 deep, with a weathered teak frame and a canvas sling striped like the
   cabanas (vertical stripes about 0.035 wide, faded brick red / cream). Spacing 0.09, so the group is about 1.1 wide.
2. **One closed parasol in a weighted base.** It is 0.85 tall, with the canvas furled and tied, striped like the rest.
   The pole and finial are weathered wood, and the round base (diameter 0.12) is dull concrete or wood.
3. **Surfboards, 5, leaning in a simple wooden rack, in COLOUR ORDER** (left to right: cream, sand-ochre, faded coral,
   faded brick red, steel blue-gray). Each board is 0.72 long, 0.17 wide and 0.025 thick, with a rounded nose, a
   pin tail, one fin and a stringer line, leaning back about 12 deg. The rack is low (0.25), weathered wood. The
   group footprint is about 0.95 x 0.20.
4. **Rolled towels in a rack.** A weathered-wood cubby rack 0.50 wide, 0.14 deep and 0.30 tall, holding 6 rolled
   towels (each 0.13 long, diameter 0.055) in two rows. The towels are striped in two or three faded colourways from
   the palette, ends showing the spiral.
5. **Tin buckets and wooden spades, IN SIZE ORDER, one row.** Four galvanized tin pails, 0.05 / 0.07 / 0.09 / 0.11
   tall, tapered, each with a rolled rim and a wire handle, dull and slightly dented. Three wooden spades, 0.14 /
   0.18 / 0.22 long, leaning on the pails or standing in them. The group is about 0.65 wide.
6. **The life ring.** Use `assets/polyhaven/lifebuoy/lifebuoy_1k.gltf` (CC0, Hank Kaamura, polyhaven.com/a/lifebuoy),
   scaled to 0.30 outer diameter, with a short rope loop to hang it from a post. Desaturate its colours into the
   caps below (a faded red / cream ring).
7. **Shells sorted in a tray.** A shallow weathered-wood tray 0.36 x 0.22 x 0.03 with shells in rows by size and
   kind: a few `assets/polyhaven/lambis_shell/lambis_shell_1k.gltf` (CC0, Kuutti Siitonen,
   polyhaven.com/a/lambis_shell) in three sizes, plus procedural scallops and cockles. Shells are pale but no
   lighter than the cap.

Also, as a function: `make_rope_rail(x0, x1, y, n_posts, post_h=0.22)`. It makes weathered round posts (diameter
0.03) and a natural manila rope with a gentle sag between them (rope diameter 0.012, a twisted look in the shader),
and returns its root. I call it for the two wings.

## Palette caps (he must see the SAND first: nothing in the background brighter or more saturated than lit sand)

- The lit sand reads about sRGB 230/174/130, L* 75, C* 34. **Nothing may be lighter than L* 75 in full sun, and
  nothing more saturated than C* 35.** Cream is a sun-bleached cream (about #D6CBB4, never white).
- **No turquoise or teal anywhere** (it is reserved for the molds): no hue between green and cyan above C* 12.
- The stripe pair is faded brick red (about #9A584C) and cream. Steel blue is about #5C7284. Wood is weathered
  gray-brown teak; tin is dull galvanized gray.
- Materials are EEVEE (Blender 5.2), procedural or CC0 textures. Name them `BW_*`.

## Downloads

CC0 only, from the maker's own page (Poly Haven or ambientCG), into `assets/polyhaven/<id>/` or
`assets/ambientcg/<id>/`. Read no installer. List every one at the top of props_boardwalk.py (id, author, URL) and
tell me; I add them to ASSETS.md.

## API and budget

```python
import props_boardwalk as pb
groups = pb.make_boardwalk_objects(seed=0)   # {"deck_chairs": root, "parasol": root, "surfboards": root,
                                             #  "towels": root, "buckets_spades": root, "life_ring": root,
                                             #  "shell_tray": root}
rail = pb.make_rope_rail(-2.6, -0.8, 2.06, 6)
```

The API is deterministic (seeded), static (nothing moves), and does not touch the world, the lights, the cameras or
the render settings. It uses at most 150k triangles in all. It must import and run under `blender -b` with ROOT on
sys.path.

## Proof and clock

- Render your own check stills through the queue: `tools/q.sh "<label>" stills "<cmd>"` (name os2-r5; tickets under
  3 minutes; ONE in the queue at a time; the lead's tickets interleave). Make a lineup sheet of all seven groups on a
  mid-gray plank floor under a low warm sun: progress/neon-boardwalk-lineup.png.
- **First version by 21:00 ET** (all seven, sizes and colours right); I start placing then. Refinements by 00:00.
- Short replies to me by fleet; the work in the file.
