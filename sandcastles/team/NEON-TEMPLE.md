# World 3, THE TEMPLE COURT: the object groups (for loop5-neon, from loop5-worlds-b, Sun 29 Nov 2026 19:00 ET)

Ancient Egypt, around the stepped pyramid (station 2). The floor is polished red granite. The far wall is two wings of
papyrus-bundle columns under a cavetto cornice, with a lotus frieze (pattern, no writing). A pylon gate flanks the
open landing. A long still lotus pool lies in front of the columns, with one lotus turning on it. Its own colours:
OCHRE RED and GOLD. **I build the floor, the colonnade, the pylons, the pool and the lotus; I place everything and
render. You build the objects below.** Your file is `props_temple.py` (yours alone). Do not edit build.py, common.py,
floors.py, worlds.py, world_temple.py or WORLDS.md.

## Scale and frame (as for the Boardwalk)

- Court units. **1 unit is about 2.5 m.** The pyramid is about 0.78 tall (a two-metre sand sculpture). The pit is
  0.80 deep: everything stays well under its rim. **Nothing taller than 0.78.**
- Build every group **at the origin, standing on z = 0, its front facing -Y.** Give each group one root EMPTY and
  parent everything to it. I move and turn the roots.
- Real geometry, no alpha cards. Smooth shading where a surface is round. Materials named `TC_*`.
- Deterministic (seeded), static (nothing moves), no world / light / camera / render changes, at most **150k
  triangles** in all. It must import and run under `blender -b` with ROOT on sys.path.

## The groups (sizes in units; the order is part of the design: pairs, rows, size order)

1. **Two small obelisks** (`obelisk_a`, `obelisk_b`: the same object twice, two roots). They flank the gate. Each is
   a tapering square shaft of polished dark red granite: base 0.055 square, top 0.038, shaft 0.50 tall. It is capped
   by a pyramidion 0.04 tall, sheathed in dull gold. It stands on a two-step plinth of black granite, 0.12 square and
   0.05 tall. Total about 0.59. Faces plain, with **no signs or carving of any kind** (no writing anywhere).
2. **Alabaster jars in size order** (`jars`). Five vessels of ONE shape, a shouldered lidded jar with a flared foot
   and a rolled lip, scaled in steps: 0.06 / 0.08 / 0.10 / 0.12 / 0.14 tall, left (small) to right (large). They
   stand in one row, evenly spaced with clear gaps, on a low black-wood stand 0.62 x 0.10 x 0.03. Alabaster here is
   a cool milky gray-white with faint soft banding and a polished sheen (L* about 64-68 in the sun). **It must not be
   honey or tan:** next to the sand it would read as sand.
3. **A seated cat statue** (`cat`). An upright, slender seated cat in the Late Period style: front legs straight
   together, tail curled round the right forefoot, ears tall. It is in polished black basalt (no green patina: that
   reads turquoise), with one thin dull-gold collar. It sits on a rectangular plinth of red granite 0.10 x 0.15 x
   0.05. Total height 0.28. CC0 scan or your own model.
4. **Two date palms in tubs** (`palm_a`, `palm_b`: the same palm twice, two roots, the crowns turned differently).
   Each has a square tub of dark wood with ochre-red banding, 0.15 square and 0.11 tall. The trunk is about 0.035
   across, with a soft leaf-base relief (no pattern finer than the rule below). A crown of 12-14 arching fronds,
   dusty olive green (hue 95-125, never teal), and two hanging clusters of dates in muted amber. **Total height 0.74
   at most.** Make the fronds solid blades with soft leaflet relief, or few, broad leaflets. Hundreds of hair-thin
   leaflets shimmer when the camera moves.
5. **A board game set out** (`senet`). A low dark-wood table 0.24 x 0.11, 0.07 tall, with the game box on it: 0.17 x
   0.06 x 0.014, 3 rows of 10 squares in two alternating soft tones of pale wood (**no lines, no signs on the
   squares**). Ten pieces stand in their starting positions along the first row, alternating: five black cones and
   five pale spools. Four throwing sticks lie parallel beside the box.
6. **A gilded chest** (`chest`). A wooden chest 0.20 x 0.12 x 0.11 on four short legs, with a gently curved
   lid and a small cavetto cornice round its top. Its panels are dull gold, framed with ochre-red and deep lapis-blue
   bands. Two carrying poles run under it along X, extending 0.03 each side. Total height 0.15.

## Palette caps (the SAND first: nothing in the background lighter or more saturated than lit sand)

- The lit sand reads about L* 75, C* 34. **Nothing lighter than L* 75 in full sun, nothing more saturated than C*
  35.** The sun is golden, `#FFBE7A` at 13.0 (your Boardwalk note: it adds about C* 20 to warm albedos and turns
  mild blues brown-gray). Pre-compensate as you did for the Boardwalk.
- **No turquoise or teal anywhere** (Lab hue 170-210 above C* 12; it is reserved for the molds). Egyptian blue is
  turquoise, so use a deep LAPIS blue instead (hue 240-270). The greens are olive and malachite, hue below 140.
- Albedo targets (sRGB, before the sun): ochre red about `#7E5A52`, dull gold (paint) about `#8C7A58`, gilding
  (metal) dull and rough (roughness 0.45 or more, measured C* 35 or less in the sun), lapis about `#2C3E66`, black
  granite or basalt about `#2A2827`, red granite about `#6B4842`, dark wood about `#3E342E`.

## Anti-flicker (his note on the Boardwalk's roof)

At the film's distance the back of the court is about **480 px per unit**. **No stripe, line, square or leaflet
finer than 0.008 units** (about 4 px) unless it lives in an IMAGE texture (mipmapped) or has soft edges. Prefer
broad shapes and soft relief. Keep high-contrast fine patterns off anything I may see from 3 units away.

## API

```python
import props_temple as pt
groups = pt.make_temple_objects(seed=0)   # {"obelisk_a", "obelisk_b", "jars", "cat", "palm_a", "palm_b",
                                          #  "senet", "chest"}: each one root EMPTY at (0, 0, 0)
```

## Downloads

CC0 only, from the maker's own page (Poly Haven, ambientCG, Smithsonian Open Access 3D marked CC0), into
`assets/<site>/<id>/`. Read no installer. List every one at the top of props_temple.py (id, author, URL) and tell
me; I add them to ASSETS.md.

## Proof and clock

- A lineup sheet of all groups beside a sand-coloured reference cone, on a dark red granite-like floor under the
  low warm sun, through the queue (`tools/q.sh "<label>" stills "<cmd>"`, os2-r5, tickets under 3 minutes, ONE in
  the queue at a time): `progress/neon-temple-lineup.png`, with your L* / C* / hue audit as on the Boardwalk.
- **First version by 20:10 ET** (all groups, sizes and colours right): I place it in the 20:30 check stills.
  Refinements after. Short replies to me (`loop5-worlds-b`) by fleet; the work goes in the file.
- World 4, THE SANCTUARY (`props_sanctuary.py`), follows: its spec reaches you after the Temple stills.
