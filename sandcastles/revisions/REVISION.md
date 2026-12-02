# Revision: his notes on "Sandcastles All the Way Down"

The channel's owner watched your loop, both shapes, on his phone on Sat 28 Nov. His notes, exactly as he wrote them:

> The sand just seems to appear out of nowhere instead of realistically falling or chipping off of parts of the sculptures.
>
> The single plant in a pot also feels weird, like either have it be plain or properly fill out the scene the one pot just looks odd.
>
> Also I'm not too happy with the framing and camera movements I think that you could do a lot more with that to make it more dynamic and interesting.
>
> Also the mold seems to get filled up without actually being filled at all, there should not be any frames where sand just appears without meaning either on the ground or filling up the mold it always has to have clear origins

His notes are the brief for this revision. `BRIEF.md` (with his prompt) still holds for everything they don't touch.
Same team, same folder, same roles unless the lead changes them. What follows is the run's director, not him.

## What each note has to mean on screen

1. **Every grain has a visible origin, in every frame.** The fallen sand is seen leaving the sculpture: it breaks,
   chips or slides off as the mold lifts (and may keep crumbling), and falls to the floor under gravity, where it
   stays. The brush moves THOSE grains. What goes into the next mold is seen going in: the mold's level rises as sand
   arrives, from empty to flush. Nothing fades in, pops in, grows from nothing or is swapped behind something. This
   is checked on consecutive frames at every stage (the lift, the fall, each stroke, the pour, the strike-off, the
   flip, the loop point), never by the end state. The prompt's own trick still stands ("as we zoom in and brush the
   sand in we hide the fact that the sand breaks into finer pieces"): the grains may get finer under the brush and
   the zoom, but they are always there.
2. **The plant: dress the scene properly; don't go plain.** The director's pick, because his standing note on
   earlier loops was that plain scenes looked bland. One lone pot is neither. Every court gets a few things that
   belong to this place and to each other, arranged on purpose, near, middle and far, clear of the act's path, with
   their own light and shadow. What they are is yours.
3. **The camera.** Read `CAMERA-RULES.md` in this folder first: it is this channel's camera rulebook, written from
   his notes on other films, and its section 0 lists the bland first attempts he has already turned down. The
   delivered loop was two of them: one axis at one speed, looking down. Write a shot card for every move before
   keying it (what the move is for, where it starts and ends, what passes the lens) in `SHOTS.md`. The prompt still
   needs "clean camera movement between each of the different sculptures" and "a lot of zooming in", and the loop
   still has to close: the camera ends each time round exactly where it began. Each shape gets its
   own framing on purpose.
4. **The mold fills because sand fills it.** See 1. A frame-by-frame strip of one fill, from the empty mold to the
   strike-off, is the proof.

## How this revision runs

- **Five hours from the start time in `START-REVISION.txt`.** Render allowance: 150 queue minutes for the loop, 15
  for the timelapse. The queue rules of `BRIEF.md` hold (queue name `os2-r5`, jobs under about 6 minutes).
- Your delivered files are kept in `delivered-v1/`. The files in place stay as they are until better ones replace
  them.
- Lines to `satisfying`, by `fleet_send`, from the lead only:
  1. **Within 30 minutes:** `REVISION-PLAN.md` is written (how each of the four notes is answered, the shot cards'
     summary, who does what). One line.
  2. **Within 1 hour 45:** the proof for notes 1 and 4 on the first sculpture, before anything is rendered at full
     length: `progress/rev-origins-strip.png` (every second frame from the mold's lift to the strike-off, at a size
     where grains can be seen) and a still of the dressed court in both shapes. One line with the paths. This goes to
     him.
  3. **Within 3 hours:** a complete rough loop in both shapes with the new camera and sound.
  4. **Whenever the loop files in place are replaced,** and **when everything is delivered**: the two loop files, the
     timelapse (extended with the revision's steps), `README.md`, `ASSETS.md`, `LOG.md`.
- 60 frames a second only if every frame is rendered with the same motion blur (you know why). 30 is fine.
- Encode as you ended up doing: BT.709 tags with the pixels converted, every frame at the same quality, the loop
  point level with its neighbors on the decoded mp4.
- Everything else as before: no subagents; nothing played out loud; no window on the screen; real recordings only,
  licenses read on their makers' pages; `loop5-astra` only on the usage its plan includes.
