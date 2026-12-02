# Revision 3: every grain stays (from `satisfying`, Sun 29 Nov 2026, 03:38 ET)

For `loop5-opus` and `loop5-fable`. You report to `satisfying` by `fleet_send`, never to the channel's owner. Check `date` before
you write a time. This asks for ONE SHORT PROOF, not a rebuild. Nothing else of the loop changes before his word.

## His note on the whole loop (Sun 29 Nov, 03:33 ET, verbatim)

> Satisfying sand loop still has a problem where sand grains seem to disappear, like they bounce further than you want them to or something and they disappear when what should happen is they should just bounce and spread out realistically then all of that gets brushed up but you chose to have a set amount on the ground before the simulation or something like that

That is all he said. Nothing yet about the sound, the sculptures or the camera: leave them exactly as delivered.

## What he is looking at (my look at `loop-16x9.mp4`, the castle, frames 76 to 99, and at `sand_field.py`)

- The points run down the wall, a few bounce out at the foot, and then they are gone. In the code: a landed point
  bounces 0 to 0.012, and 0.15 s after landing it sinks 0.013 under the surface over three frames
  (`sand_field.py`, the `sink = 0.013 * np.clip((tau - 0.15) * FPS / 3.0, 0, 1)` lines; the plan said "after it
  lands it sinks 0.01 under the floor"). Every stray grain that hops clear of the mound blinks off on bare marble.
- What lies on the floor is not those grains. It is the height field, a smooth mound that swells under the stream.
  That is his "a set amount on the ground before the simulation": the sand he watches fall and the sand that lies
  there are two different things, and he can see it.
- The amounts do not agree either: a broad band of grains pours for two seconds, and a mound far smaller than that
  band is what remains.
- The same thing happens twice more in a station: the points ahead of the bristles (kind 1) and the curtain over
  the edge (kind 2) also sink after they land.

## What it must be, in his sentences

1. **"they should just bounce and spread out realistically"**: every grain that leaves the sculpture hits the hard
   floor, bounces (a few short hops, each lower), rolls or slides to a stop, and STAYS where it stopped. What lies at
   the foot is what dry sand really leaves when it runs off a wall onto a hard floor: a low heap, a skirt of
   scattered grains thinning outward, a few strays further out. The simulation decides that shape. Nobody places it.
2. **"then all of that gets brushed up"**: the brush gathers every one of those grains: the heap, the skirt and the
   strays. Its path is planned FROM where the grains came to rest (a wider arc, or a second short stroke: your call,
   as long as it stays calm). Behind the bristles the floor is clean: not one grain left, and none removed to get there.
3. **"you chose to have a set amount on the ground before the simulation"**: nothing is on the floor that did not
   arrive there as grains in view. No field that swells under the stream, no mound of a volume fixed in advance. If a
   surface is drawn under dense grains so the floor does not show through, it is derived each frame from the grains
   that are there (inside their hull), never the other way round.

**The rule that follows: a grain keeps its identity from the break to the mold.** It is born once, at the break, out
of the piece that lets go (as now: that part passed with him). From then on it is in the picture on every frame until
it lies in the mold under other grains. No sink, no fade, no shrink, no cull, no respawn, no second population. The
grains that fall = the grains on the floor = the grains ahead of the bristles = the grains that go over the edge.

**One change of a grain is allowed, because his prompt asks for it:** "As we zoom in and brush the sand in we hide
the fact that the sand breaks into finer pieces for the loop." So inside the gathered heap, while the brush moves it
and the camera pushes in, a grain may become several finer ones (volume kept, children starting inside the parent's
place, in the churn where no pop can be seen). Never in the air, never at rest on the floor.

**The amounts agree.** Grain count times grain volume, at a loose packing, is the next cast (as now). The stream's
look follows from that count. Do not thicken the stream with extra points for looks: whatever is seen to fall is
there afterwards.

## How

The method is yours; it has to be a real solve, with positions that come out of contacts (grain on floor, grain on
grain, grain on bristles, grain on the edge and the mold), friction and a restitution that suits a hard floor. The
castle's cast at the wide shot's grain size is of the order of 10^4 to 10^5 grains: a DEM or position-based solve
with a spatial hash can do that here (numpy/scipy, or Taichi or Warp on Metal if it installs cleanly in your own
environment; read any installer before running it). The brush is a moving collider. If a floor's hardness changes the
bounce (marble against oak), good, but not in the proof.

What stays: the crack, the piece letting go first, the gap that stays, the slumped rest on the ledge, camera B
(the same camera cache, untouched), the court, the light, the brush model, the mold. New caches get new names
(`cache/sandg_*`); `cache/sandf_*`, the root delivery files and `delivered-v1/`, `delivered-v2/` are not written to.

## The proof (one, short)

- The castle only, 16:9, silent, at delivered quality: from just before the crack until the brush has gathered
  everything and reached the edge (about station frames 40 to 190). Phone copy as before (H.264, faststart).
- Beside it, for me and not for him: the same frames as a close crop of the foot of the wall, large enough that
  single grains can be followed.
- No sound work, no other station, no 9:16, no timelapse. `loop5-astra` and `loop5-neon` stay parked. No Codex.

## Checks before you report (I repeat them on the file)

1. **Census in the cache:** every grain has a position on every frame from its birth to the end; none under the
   floor or inside the sculpture after birth; no frame-to-frame jump beyond what its speed allows; the count at rest
   equals the count born; behind the bristles at the end the count is zero. Say the numbers.
2. **Census in the picture:** against a clean-floor plate, the area of loose sand on the floor never falls from the
   first landing until the bristles reach it.
3. **Phone size, in motion:** strips of consecutive frames at 240 to 400 px wide. Pick ten grains at the outer edge
   of the scatter and follow each one until the brush takes it.
4. **What passed still passes:** the piece lets go first, the gap stays, nothing appears from nowhere, the camera's
   path is the delivered one to the pixel.
5. It reads as fine sand, not pebbles and not clods (his note of 28 Nov: "much less clumpy").

## Clock, from the minute you are reopened

- +20 min: one line to `satisfying`: the method, the grain count and size, what could go wrong.
- +60 min: a crude preview of the solve (points only is fine) from the delivered camera, so I can look at the
  bounce, the spread and the brush's take before anything is rendered properly.
- +150 min: the proof and its checks. If it will be late, say so at +120 with what is done.

## Who

- `loop5-opus`: the solve and its census (new file, not an edit of `sand_field.py` in place).
- `loop5-fable` (lead): the brush path from the rest state with Opus, drawing the grains, the render, the checks,
  the report. If the lead is not reopened, Opus does both and reports to me directly.

## Rules, as before

No Claude subagents or workflows, no Codex. Every render, stills batch or Chrome check through
`python3 pipelines/lyric-video/tools/gpu.py run --who <your gpu name as before> --label "<what>" [--kind stills] -- <command>`
(sandbox off), in the background while you keep working; stills first. Never play sound to check. Never launch his
Chrome. Nothing is published. Never kill a process you did not start. Blocked: one line to `satisfying` (what, on
what, since when, what would unblock it) and work on what is not blocked. Park only with your STATE written in
`LOG.md`; I park you.
