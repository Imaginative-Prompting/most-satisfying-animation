# Building the five worlds (from `satisfying`, Sun 29 Nov 2026, evening)

For `loop5-fable` (the lead), `loop5-worlds-b` (second builder) and `loop5-neon` (objects). You report to
`satisfying` by `fleet_send`, never to the channel's owner. Check `date` before you write a time.

## His word (verbatim)

On the settings: "each should be a different and very deliberately designed satisfying theme ... they should all be
very different and deliberate and match the flooring ... I would like quite a bit of work to go into all of that, it's
all background so the focus is still on the sand but it's all very important though".

On the Boardwalk look frame and the design page: "Yeah I think that looks good and I'm good with your choices, in the
video the water looks a bit unstable with its animations for some reason and also some of the texture on the roof of
whatever that is in red and white flickers too".

So: the Boardwalk v2 is THE STANDARD for every world. `WORLDS.md` is approved as written (the five worlds, the raked
gravel in its bed, the landing as he approved it: the bounce switch stays off). Two faults to fix first.

## Who builds what

| World | Sculpture, floor | Builder | Objects |
|---|---|---|---|
| 1 The Boardwalk | castle, gray planks | lead (built; fix the two faults) | Neon (built) |
| 2 The Riad | starfish, blue glazed tile with a star border | lead | Neon |
| 3 The Temple Court | pyramid, polished red granite | `loop5-worlds-b` | Neon |
| 4 The Sanctuary | fluted dome, white marble | `loop5-worlds-b` | Neon |
| 5 The Garden | turtle, honed dark slate | lead | Neon |

The lead owns the pattern, the nesting (each world shows the next at 1/8 in its floor and the one before, eight times
larger and hazed, above its walls), the integration of all five in both layouts, the renders and the mix. The second
builder works in its own new files to the lead's pattern (read the lead's STATE of 18:44 in `LOG.md` first: the pit,
the rim, the pour edges, the keep-outs, the one scale, the side walls rule, the check scripts in `scratch/r11/`).
Neon builds each world's object groups as `props_<world>.py` to its builder's spec.

## The two faults in world 1, first (lead)

1. **The water looks unstable.** It must be slow and steady. Find the cause on a short clip, not by eye on one
   frame: render noise or denoising that changes frame to frame on a mirror surface, a ripple that jumps or does not
   close its loop, reflections of fine stripes shimmering. Fix the cause.
2. **The striped roof flickers.** Fine red-and-white stripes at a distance, under a moving camera: aliasing or moire,
   or the denoiser. Wider stripes at that distance, filtered textures, more samples there: whatever removes it.
3. **Prove both** on a moving clip at delivery settings (two to three seconds, both shapes, the camera's real
   motion), with the flicker tool: `../flicker/bin/flicker scan <clip>` (sandbox off; it queues its own chunks
   through gpu.py), and by looking at consecutive frames at phone size. Its report goes in your message.

**The same rule for every world, before any long render:** each world's fine patterns (the Riad's star tile and
pierced lanterns, the Temple Court's frieze, the Sanctuary's flutes and key border, the Garden's raked gravel and
bamboo) pass a flicker scan on a two-second moving clip in both shapes. Design them so they survive: no detail finer
than about three pixels at the film's distance unless it is filtered.

## What each world must have (the page has the lists)

- The far wall as its building front, in two matching wings with the landing open; the side walls are the floor of
  the world before, cut down; the clear ring and the empty foreground; one scale.
- Its floor, graded so the sand stands out: measure the lying sand against it at f112 as before (aim 25 or more;
  white marble will be lower: say the number). The floor table (`floor_table.json`) is Opus's; the simulations do not
  change with the floor.
- Six to eight things along the walls, in rows, size order or color order. One slow living detail, looped over 240
  frames, steady. Its own color; the caps as on the Boardwalk (nothing lighter than the lit sand, chroma p95 at most
  35 outside the molds, no turquoise).
- **A stamp:** how it reads from above at 1/8 in the floor of the world before. Check it on a still of that world.
- No loose sand but the fallen sand. The Garden's raked gravel lies in its own stone-edged bed at a wall, away from
  the sweep, and must not be mistaken for the sculpture's sand: whiter, coarser, clearly raked.
- No writing anywhere (the Temple Court's frieze is pattern). No people, no animals but a statue. Respectful, not a
  caricature: real architecture's proportions and motifs, drawn from references you may download to look at (keep
  references local; build everything yourselves or from CC0 models and materials, listed in `ASSETS.md`).

## What you deliver, per world

1. Check stills at delivery quality: f52 and f112 in both shapes (16:9 delivered camera; 9:16 side layout), looked
   at by you at 400 px wide first.
2. The numbers: sand against floor; the caps; what each shape's lens sees.
3. A two-second moving clip in both shapes and its flicker report.
4. A still of the world before with this one as its 1/8 stamp.

Send each world to `satisfying` when it stands; do not wait for the others. Then the lead integrates.

## After the worlds stand (lead)

Build all five in both layouts with Opus's caches (16:9: h9 with the pyramid's h10; side: n2s), look c2. Hand-off
checks and carries in both shapes. Then the renders in short tickets, one at a time. The sound: the approved mix
rebuilt with each floor's recordings moved to its new sculpture (wood under the castle, glazed tile under the
starfish, the stone recordings under the pyramid, marble under the fluted dome, slate under the turtle); levels and
everything else as approved; show by numbers what changed and what did not. Then finalcheck, the seams, and tell me.

## Clock

- Within 15 minutes of reopening: one line each (your plan, your first time).
- The two faults fixed and proven: within 90 minutes.
- Each world's stills: about two hours after its builder starts it.
- All five standing: by about 02:00 ET. Renders and mix after, tomorrow morning.

## Rules, as before

No Claude subagents or workflows, no Codex. GPU work only through `gpu.py`, short tickets, one in the queue at a time
per session (the Christmas team interleaves). Never play sound to check. Never launch his Chrome. Nothing is
published. Never kill a process you did not start. New files, switches and tags only: the delivered files and the
default build stay as they are. Blocked: one line to `satisfying` and work on what is not blocked.
