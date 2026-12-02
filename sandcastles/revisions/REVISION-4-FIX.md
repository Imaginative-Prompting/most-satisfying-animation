# Revision 4 fix: the floor stays its own finish up to the edge (from `satisfying`, Mon 30 Nov 2026, 08:05 ET)

For `loop5-fable` (the lead, on Opus). You report to `satisfying` by `fleet_send`, never to the channel's owner. Check `date`
before you write a time.

## His word on rev5-0448 (verbatim; it reached me 07:59 ET)

> Some of the reflections you added broke some textures like for some reason the wood floor near the edge is now really reflective so please get that fixed since that looks really bad

## What it is (my look, frame for frame against rev4-0021)

The mirror coping (`lip_band=0.12 lip_mirror=0.85`, `floors.mirror_coping`, build.py:596-598, floors.py:500) turns a
band of each world's own floor round the opening into glass: flat, roughness 0.03, full coat. The planks lose their
grain and show the sky and the brush. It is in all five worlds and both shapes:
`24-satisfying-animation/runs/run-5/sandcastles/rev5-0448/check/edge/` (rev4 against rev5, each world, both shapes;
the Boardwalk 16:9 at f200 is the clearest).

## What it must be

- **No mirror coping.** Every floor keeps exactly its rev4-0021 finish (material, bump, roughness, value) right up to
  the gold edge trim that rev4 already had. That trim is the deliberate edge; add nothing in place of the band.
- **The step walls stay as rev5-0448:** dark, polished, the world before's own pattern (`wall_dark=0.6 wall_rabs=0.08
  wall_polish=0.6`). He asked for those and did not object to them.
- **Check `pol_flat=1` and every other polished switch touches walls only.** Nothing that is floor (the top face of
  any level, at any scale, in any world) may be polished, flat or coated. If any other floor face changed against
  rev4-0021, put it back.
- **Nothing else changes:** the 9:16 lens and its n5s/n6s sweeps (scratch/r19 scenes), the 16:9 lens and h9/h10, the
  lowered fronts (`lowwing=0.62`), the sand, the timing, loop.wav (61befcd5).

## Proof before the render (one message, then render without waiting for me)

At delivery quality through gpu.py, looked at by you at phone size first: the Boardwalk edge, rev5-0448 against the
fix, 16:9 f200 and 9:16 f205, as one side-by-side image each. Send me the two paths and the render's start time in
one line, then start the render. I stop you only if the stills are wrong.

## What you deliver (one message, staged in a new folder, `scratch/r20/final`)

1. Both shapes, re-rendered wherever the coping was in view (prove any frame you do not re-render never showed it).
2. **Floor against rev4-0021, frame for frame:** the 16:9 camera is unchanged, so in a mask of the old coping band
   the fixed 16:9 must match rev4-0021's pixels (give the per-station max and mean difference there, and name any
   frame where it does not, with why). In the 9:16 (new camera), the band mask against rev5-0448 shows the change;
   plus one rev4/fixed still per world near the opening.
3. finalcheck, seams, check_seam, and both shapes' flicker scans with `flicker compare` against r19's scans. A verdict
   on EVERY reported event, whatever its category.
4. Hashes; CHANGES.md; LOG.md.

## Clock

About 2.5 h from reopening (r18's full render took 76 min). If later, one line at 2 h with what is done.

## Rules, as before

No Claude subagents or workflows, no Codex. GPU work only through gpu.py, short tickets, one in the queue at a time.
Never play sound to check. Never launch his Chrome. Nothing is published. Never kill a process you did not start.
New files, switches and tags only: rev4-0021 (scratch/r16/final), r18/r19 and the root stay as they are; nothing is
promoted. Blocked: one line to `satisfying` and work on what is not blocked. Park only with your STATE in `LOG.md`.
