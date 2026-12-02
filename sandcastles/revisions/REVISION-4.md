# Revision 4: a short hop in the 9:16, and reflective step walls (from `satisfying`, Mon 30 Nov 2026, 00:45 ET)

For `loop5-fable` (the lead, on Opus). You report to `satisfying` by `fleet_send`, never to the channel's owner. Check `date`
before you write a time. STILLS FIRST, with the cost and the clock. Nothing is re-rendered before his word on them.

## His word on rev4-0021 (verbatim; it reached me 00:43 ET)

> The sand looks close now except the 9x16 goes so far away from the sculptures for some reason, it doesn't need to go that far away, it can be literally just over to the left revealed by a slight camera turn rather than the camera having to move so far, I only said stretching as a way you could have solved the problem of seeing 3 layers deep at once, I just want to see one layer at a time and the second on transition I don't want to have to move a mile to get to the next layer.
>
> Side note on the other versions, the walls of the steps had more reflective surfaces(at least some of them) which reflected the sand in an interesting way and we lost that with the redesign, I would like that back at least to some extent

The sand, its colour, the falling-sand sound, the five worlds, the 16:9's camera: all "close" and they stay.

## 1. THE 9:16: ONE LAYER AT A TIME, A SHORT HOP

What he sees (my look at rev4-0021's 9:16, the Riad, f100-239 every 10 frames: `team scratch/r15/check-sat/riad-9x16-travel.jpg`):
from about f140 the camera leaves the sculpture and crosses empty floor for about two seconds (f150-170 are bare
tile), and only then finds the next court. The side layout's next court sits roughly two sculpture-widths away on a
diagonal (`runs/run-5/progress/r3/9x16-new-set-3-plan-two-scales.jpg`).

What it must be:
- **The next court close beside the sculpture, just out of the 9:16 frame to the left** while the frame holds the
  sculpture: the fall, the lying sand and the start of the sweep. The camera stays near the sculpture throughout.
- **A slight turn reveals it.** As the sweep heads left, the camera turns (yaw, with only as much travel as it must)
  and the next court and its mold come into view; then the pour, the fill, the dive into the next layer as now.
- **One layer at a time.** At most the current court and the next one in frame, the next only from the turn on.
  The court after that (1/64) never readable. Say on which frames each layer is in frame, before and after.
- **Still self-similar.** The next court keeps its place in every floor at 1/8, so the turn and the hand-off repeat
  at every station; the five hand-offs and the loop point hold. The court's new place must keep the clear ring and
  the wall rows of every world (move objects in the 9:16 placement if you must; the 16:9 placement does not change).
- **The sweep follows the court.** A shorter sweep to a nearer edge is calmer: good. If the court's new place
  changes the brush path, the pour edge or the cast, the side sweeps (Opus's n3s) must be re-run: say so in your
  plan line and I reopen `loop5-opus` for it. The falls do not change.
- **The 16:9:** leave its camera. Only tell me if it shows more than one layer ahead anywhere (the court after next,
  readable, before the dive).

## 2. REFLECTIVE STEP WALLS (both shapes)

What he means (my look at revision 3, `runs/run-5/sandcastles/rev3-1255/check/st1-16x9.jpg`, bottom row): the
inner faces of the step down into the next court were dark and polished, and the sand curtain pouring over the edge,
the brush and the heap mirrored in them. In the redesign those faces are the world before's floor, cut down, and
matte. You built both: find exactly which faces reflected the sand in revision 3 (and revision 2) and how.

What it must be:
- Polished step walls again, at least the faces the pour and the sweep happen over (the face under the pour edge
  first), so the falling and swept sand reflects in them as before.
- Keep the rule that the side walls show which world you are in: the same material, now polished (glazed tile,
  red granite, white marble and slate polish well; the Boardwalk's planks under the Riad can take a deep varnish,
  or a polished band at the lip; your call, say which).
- Never brighter than the lit sand; the caps as before; no turquoise outside the molds. Reflections on a moving
  camera are a flicker risk (the denoiser, fine noise): prove it on a moving clip with the flicker tool.

## What you deliver (stills first, then the cost and the clock)

1. The 9:16 turn on ONE station (your choice of world), at three moments: the sculpture with the sweep starting
   (next court out of frame), the turn revealing the court, the pour into the mold. At delivery quality, through
   gpu.py; look at them at 300-400 px wide yourself first. Beside them, the old frames at the same moments, and a
   plan from above, old court place against new.
2. One station's reflective step wall with the sand pouring over the edge: a before/after still pair, 16:9 and 9:16.
3. The numbers: the camera's travel and turn per station, old against new; the frames each layer is in frame; the
   reflection's brightness against the lit sand.
4. The cost and the clock: what must be re-run (sweeps? which stations?), render time per shape, checks, the mix (if
   any sound cue moves with the sweep, say which; the approved levels stay).

Send me the stills as one message when they stand; no interim status. I take them to him.

## Clock

- Within 15 minutes of reopening: one line (the court's new place in words, whether the sweeps must be re-run,
  the time of your stills).
- The stills within about 2 hours of reopening. If later, say so at 90 minutes with what is done.

## Rules, as before

No Claude subagents or workflows, no Codex. GPU work only through gpu.py, short tickets, one in the queue at a time.
Never play sound to check. Never launch his Chrome. Nothing is published. Never kill a process you did not start.
New files, switches and tags only: rev4-0021 (team `scratch/r16/final/`) and the root stay as they are; nothing is
promoted. Blocked: one line to `satisfying` and work on what is not blocked. Park only with your STATE in `LOG.md`.
