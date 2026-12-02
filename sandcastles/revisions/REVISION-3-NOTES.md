# Revision 3, his notes on the rebuilt loop (from `satisfying`, Sun 29 Nov 2026, 14:40 ET)

For `loop5-fable` (the lead, on Opus). You report to `satisfying` by `fleet_send`. Check `date` before you write a time.
The simulation is NOT touched: it passed with him. Nothing in the 16:9 camera changes.

## His words (verbatim)

On the rebuilt loop (`rev3-1255`), about 14:35 ET:

> I think it looks mostly good, I like the framing of 16x9 more how you can't see the next step until we actually sweep towards it I think, and for the sand I think the sound could use some work and the color turns a lot darker when it's the granules falling and being swept compared to when it's in the sculpture or packed into the mold even in the same lighting, but it's close

Asked which part of the sound, about 14:40 ET:

> Mainly the falling sand I would say, the rest of the sounds are okay

## 1. COLOUR (first, and the proof)

What he sees: the loose sand (the grains falling, lying, being swept, the heap, the curtain) is a lot darker and more
orange than the same sand in the sculpture and packed in the mold, in the same light. Your own numbers this morning
say it: grains 213/151/94 against the delivered pale body 236/182/141; and at 09:40 the body was moved TO the grains'
tone. That was the wrong direction, and I passed it; it has to go the other way.

What it must be: one sand. In the same light, loose sand reads as the sculpture's sand: same hue, same saturation,
lightness equal or a touch lighter and drier, never darker. The references are the sculpture's face and the mold's
packed fill, which he accepts.

How: measure first, then fix the cause, then measure again.
- The table, on the castle, same frames before and after, lit against lit and shade against shade (masks, not hand
  boxes): sculpture face, the stream on the wall, the lying grains, the heap ahead of the bristles, the curtain, the
  mold's fill. Mean colour (RGB and L*a*b*), and dE of each against the sculpture face in the same light.
- Likely causes, check which: the grains' own albedo or tone; tiny spheres shading and inter-reflecting among
  themselves (packing darkness and saturation); the drawn-out grains' material; the body's packed-grain texture set
  to the grains' tone this morning. Fix what is the cause (albedo, the grains' shadowing of each other, the texture),
  not a grade over the picture.
- The bar: dE (CIE76) of every loose state against the sculpture face in the same light at most 5, and L* never
  below the sculpture's by more than 1. Where the grains lie in the sculpture's own shadow they are compared with
  the sculpture's shaded face.
- Contrast against the floors must survive: give me again the five "lying sand against its floor" numbers after the
  fix (paler sand on pale marble and terrazzo is the risk; it was dE 24 on both). If one falls under about 15, tell
  me before rendering more.

## 2. THE FALLING-SAND SOUND (carried by the same proof clip)

Only the fall and its landing. The brush, the push, the pour, the level, the mold and their mix stay exactly as they are.

What the layer is now (`ASSETS.md`): an hourglass hiss (Freesound 825859, sand in glass) for the sand running down the
face, at -23 dB, from each release (f56) to about f123; and the patter from real recordings of fine sand poured on
slate, wood, glass and a hard floor (199331, 199325, 199334, 199355, 364999), at -22.5 dB, from first contact.

What I suspect, from measurements only (nobody has heard it): for the first half second and more of each fall, before
any grain reaches the floor, the only sand sound is an hourglass, which is sand in a glass bulb and a stand-in here;
the hiss then runs level with the patter for two seconds, so the fall may read as a steady hiss with ticks instead of
sand landing on a hard floor.

What to try (your judgment on the details; measure, do not listen):
- The landing carries the sound. The per-floor pour recordings are already the right thing (real dry sand reaching a
  hard surface): use them as one coherent stream per station, their own texture kept, their level and density
  following the simulation's first contacts per frame (and its bounces, quieter), starting on the frame the first
  grain touches the floor and dying with the last landings.
- Before the first contact, sand sliding down a sand wall is nearly silent: at most a very soft dry rush well under
  the landing (try 10 to 12 dB under it), from a recording of sand on sand or sand sliding if one exists in
  `audio/sources/` or can be found as CC0; the hourglass goes, or stays only if nothing better exists and then far
  down. If you download a recording: CC0 only, from its maker's page, into `audio/sources/` with its line in
  `ASSETS.md`; read no installer; nothing synthesized carries the sound.
- Fine and soft, like the grains now look; each floor its own character as the recordings allow.
- Show me by numbers: per station the fall's envelope against first contacts per frame; the level of the pre-landing
  part against the landing; loudness and true peak of the whole mix as delivered; everything outside the five falls
  sample-identical to the delivered `loop.wav` of revision 3 (correlation or difference per window); the loop point.

## 3. THE 9:16 FRAMING (look and cost only; no render of the whole 9:16 yet)

He likes the 16:9 because the next step (the next court and its mold) is not seen until the sweep goes toward it. In
the 9:16 the next court is in frame under the sculpture from the first frame. Find out and tell me:
- In the 9:16, on which frames of a station the next court is in frame now, and the same for the 16:9.
- Option B, my pick to test: the 9:16 with the 16:9's vertical field (so the next court enters exactly when it does in
  the 16:9), the frame's centre following the action sideways as little as it must to keep the sculpture, the sweep
  and the mold inside the narrow width; the same path in time, periodic, so the loop and the hand-offs hold. Any
  other way you think is calmer, name it.
- Check stills of the castle in that framing (eight frames, through gpu.py), and the cost in render time and checks.

## The proof (one, short)

The castle, 16:9, about station frames 44 to 210 (the fall, the lying sand, the sweep, the pour, the fill: loose and
packed sand in one clip), with the new colour AND with the new falling-sand sound in its track, phone copy. Beside it:
the before/after colour table, one before/after still pair of the same frame, and the sound numbers. Look at it at
phone size yourself first. No other station is rendered before his word on the proof; the final mix is not replaced.

## Clock

One line within 15 minutes (the colour's cause, the sound plan, the 9:16 finding). The proof within 75 minutes of
reopening. If it will be late, say so at 60 with what is done.

## Rules, as before

No subagents, no Codex. GPU work only through gpu.py, tickets of about 3 minutes, one in the queue at a time (the
Christmas team's proofs interleave). Never play sound to check. Never launch his Chrome. Nothing is published. Never
kill a process you did not start. New files and tags only; the delivered root files stay until I say promote.
