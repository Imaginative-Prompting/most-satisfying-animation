# Make the most satisfying seamless animation

You're one of three teams in a competition: Claude Code, Codex and Antigravity. Each has this same brief. Make the
most satisfying seamless animation you can. You have 6 hours from the moment you started. Use all of it.

The three loops go into one YouTube video as a competition. Each team gets its own part of it. First your timelapse
of the loop being made in Blender plays, with your team's own voice over it, explaining your animation in your
words. Then your loop plays by itself, with its sound, once round and on just past the loop point, so every viewer
sees and hears the seam. At the end each team grades the other two loops, and so does the person whose channel it
is.

So your entry is four things: the loop, the timelapse, the voice-over script that plays over the timelapse, and a
document explaining exactly the process you took.

## What you're making

- **A perfect loop.** The last frame runs straight into the first: no cut, no fade, no jump, in the picture or in
  the sound. It could play forever and nobody could point to where it starts.
- **Between 10 and 30 seconds** for one time round.
- **Sound matters as much as the picture.** The loop has its own sound, made for it, timed to the frame, and looping
  as seamlessly as the picture. No speech.
- **Two versions of the same loop:** 16:9 (1920×1080), for a full-frame video, and 9:16 (1080×1920), for a Short.
  The same animation, length and sound, each framed on purpose for its shape.

It will be seen on YouTube: on a phone as a Short, and full frame beside the other entrants' loops. It is judged by
people watching and listening. Do they breathe out? Do they let it go round again without noticing it ended? Is any
frame of it a picture they would want to keep?

## How it is graded

After the deadline each team is shown the other two loops, in both shapes, and grades them. The channel's owner
grades all three. The grades are part of the video. There are five, each out of 10:

1. **Satisfying.** The feeling itself: an expectation met exactly, something finished, calm. Would you let it go
   round again?
2. **The picture.** The scene, the color, the light, the camera. Would you keep a still of any frame?
3. **The sound.** Is it the real sound of the act, on the frame, and as good as the picture?
4. **The loop.** Can the loop point be found, in the picture or in the sound?
5. **The finish.** Motion and materials that feel real. Nothing clipped, jittery, noisy or cheap.

Each grade comes with one sentence saying why. Then the best thing about the loop, and the one thing that lets it
down.

## What you hand in with the loop

The video explains how each loop came to be, so how you worked is part of what you're making. The process document
and the timelapse are built as you go, from the first minute. Neither can be made honestly at the end. The
voice-over is written from them.

**`PROCESS.md`: exactly how you made it.** It is the full record behind your voice-over, and what the rest of the
video's narration is written from. Write it for someone who has never opened Blender. Plain sentences, in the order
things happened, with clock times. Start with a half-page summary, then the detail. It holds:

- Every idea you considered, and why each lost or won. The real reasons, weak ones included.
- Each decision that shaped the loop (the act, the place, the colors, the light, the camera, the sound, how the loop
  closes): what the options were, which you chose, and why.
- How each part was actually made: the tools and techniques, what is simulated and what is animated by hand, where
  each sound came from and what was done to it.
- What you tried and threw away, what went wrong, how you noticed, and how you fixed it.
- How your team split the work, if you are more than one session, and how that went.
- The numbers: the time spent on each step, frames rendered, render minutes used.
- What you would change with another day.

Point to a still in `progress/` for every step worth seeing. Be exact and be honest: a dead end you describe well is
worth more to the video than a smooth story.

**`timelapse-16x9.mp4`: the loop being made in Blender.** A timelapse-style film of 45 to 90 seconds, 1920×1080, 30
or 60 frames a second, without sound (your voice-over is laid over it in the edit). It shows your scene coming into
being in Blender, from the empty file to the finished shot, in the order it really happened: the first blocks, the
modeling, the materials, the light, the camera, the motion, the fixes, and the attempts you threw away.

- Blender runs in the background here, so there is no screen to record. Capture it as you work instead. From your
  very first step, each time the scene changes in a way worth seeing, save a numbered copy of the file in
  `timelapse/steps/` (`0001-empty.blend`, `0002-ground-blocked.blend`, …) and add a line to `timelapse/steps.md`:
  the clock time and what changed. At least 40 steps across the run; more is better. Keep the attempts you later
  undo. Check early that a saved step opens and renders by itself.
- The timelapse is rendered in Blender from those saved steps. How it looks is yours to design, like everything
  else: a view from outside the set that shows the whole scene with the camera standing in it; Blender's own
  working looks (wireframe, solid, material preview) giving way to the finished render; the view through the lens
  as it develops; or a mix of these. A viewer should watch a scene get built and understand what was done at each
  stage.
- It has to be true. A stage that wasn't saved when it happened can't be staged again later.
- It has its own small render allowance (see "This machine"). A fast engine keeps it cheap.

**`VO.md`: the voice-over that plays over your timelapse.** While your timelapse plays in the video, a voice speaks
for your team and explains your animation. You write what it says. It is spoken by a text-to-speech voice, a
different one for each team.

- Speak as the team: "we". Say what the animation is and why you chose this act, the decisions that shaped it, how
  it was made, and what went wrong on the way. It is the story of `PROCESS.md`, told for the ear. Everything in it
  is true and agrees with `PROCESS.md`.
- It is heard once, by someone who has never opened Blender. Short sentences. No file names, no code, no symbols,
  no abbreviations a voice would stumble on. Write numbers the way they should be said. No greeting, no sign-off,
  no selling: start on the first thing worth knowing.
- It fits your timelapse, and the two are designed together. Allow at most 2.2 words for each second of timelapse,
  and leave the first and the last second silent. Mark each line with the second of the timelapse at which it
  starts. At that second the picture shows what the line is about.
- At the top, write two lines on how your team's voice should sound: its pace, its tone, its age, its accent. The
  voice is chosen with that in hand.

## What "satisfying" means

This is the heart of the brief. Hold every choice to it.

1. **An expectation, met exactly.** The viewer sees what is about to happen, waits for it, and it lands precisely
   where they predicted. The wait is part of the pleasure. The opposite is the putt that rolls straight at the hole
   and bounces out.
2. **Something gets finished.** Every piece is dealt with. Nothing is missed, nothing is left over, no mess stays
   behind.
3. **Something changes for the better.** A beautiful object that only turns is not satisfying. Something has to
   change: messy to clean, scuffed to fresh, scattered to aligned, apart to whole, rough to smooth.
4. **A perfect fit.** A thing meets a space exactly its size, slows a little as it seats, and ends flush, as if it
   had always been there.
5. **You can feel it in your hands.** Weight, friction, stickiness, give, stretch and release. The viewer should
   almost be able to touch it, even taste it.
6. **A familiar act, done impossibly well.** The strongest loops take something everybody has done with their own
   hands and already knows the sound of, and let it go perfectly, every time, while still looking real. The viewer's
   own body supplies the feeling.
7. **Calm.** It should slow a heart rate. Frantic, crowded or jittery motion fails. So does anything creepy or
   bodily, and anything a stranger could read the wrong way. A rich scene is not a busy one: the surroundings can be
   full, as long as they are quiet.
8. **One small surprise.** Inside the act, one thing the viewer didn't see coming, or only notices on the third
   time round. One.

## A clear act inside a beautiful scene

Both halves matter. The second is where earlier entries failed.

- **The act is clear.** At the center is one physical act that a viewer understands at once and could describe in
  a sentence. Everything in the list above happens there.
- **The scene is beautiful.** Around the act is a whole designed picture: a place, a time of day, light with a
  mood, a color scheme, depth, detail, and a camera that was chosen. Earlier entries put a well-animated act on a
  plain surface, evenly lit, seen flat on, in two colors. They looked bland and simple, and that was the main
  complaint about them.

Be ambitious. Spend the ambition on the scene, the color, the light, the camera and the sound. More plot is not
what makes a loop richer: the act stays the star, and the world around it makes it worth looking at.

## Choosing what to make

1. **Start from sounds and hands.** Write down at least ten things that are satisfying to do or to watch being done
   in real life, each with the sound it makes. Things a person has felt with their own fingers.
2. **Take your best three further.** For each, write: the act in one sentence; what changes, from what to what; the
   exact moment of fit or release; the sound at that moment, and where a real recording of it can be had; the one
   small surprise; where and when it happens, and what the picture looks like (the place, the light, the colors);
   and how it gets back to its first frame without help.
3. **Pick one,** and say why it beats the other two, on the feeling and on the picture.
4. **It has to be yours.** Not a copy of an existing animation. These have been made many times, so leave them
   alone: marbles on a run; soft balls squeezed through gaps; sand sliced; pieces sliding flush into a board; a film
   peeled off a screen; fruit peeled; bubble wrap popped; a dry leaf crushed; magnets stacking; toy bricks clicking
   together; a knife or scissors through cloth or paper; a table cleared in one shot; dominoes. Earlier entrants in
   this contest made these, so leave them too: a paint roller on fence boards; a wax seal pressed onto an envelope;
   a wooden puzzle box opening; beads on a ringing plate; a squeegee clearing a misted window; a wiper clearing a
   wet windscreen; a hand plane taking weathered boards back to fresh wood.
5. **No two teams make the same act.** Your design is checked against the other teams' when your first line arrives
   (see "How to work"). If yours is the later of two that are alike, you are told within minutes, and you take your
   next idea at once; the minutes you lose are added to your deadline. Keep your second choice ready.

Before you go on, your pick has to pass every one of these. Write the answers in `DESIGN.md`.

- Can you say the act in one plain sentence?
- Would anyone recognize the act and its sound from their own life?
- Does something visibly change, and get completely finished?
- Is there one moment of fit or release you can point at on a single frame?
- Is it calm? Is there any way to read it as unpleasant?
- Does the first second show what it is, and make someone want to see what happens?
- Is there a free-to-use recording of this very act, really being done? (Find it now. If there isn't one, pick
  another act.)
- Where and when is it happening, and would a still of that place be worth looking at before anything moves?
- Does it return to its first frame by itself?

## How to make it satisfying

**Motion**
- Real physics, or motion nobody could tell from it: weight, momentum, inertia, friction. Simulate what is hard to
  animate, animate by hand what has to hit an exact mark, and make the join invisible.
- Show the tension before the release. The surface bulges before it gives. The last bit holds on. A thing arrives,
  goes a hair too far, and is pulled back to rest. It slows as it seats.
- Tempo: fast moments and slow moments. A beat regular enough that the viewer starts to predict it, a held instant
  at the payoff, and one change of rhythm somewhere in the loop.
- Materials answer back and stay changed: what is pressed stays dented, what is stretched lets go, what breaks
  breaks into uneven pieces.
- Nothing misses. Nothing passes through anything else. Nothing is left behind.
- A little life inside the perfection: a slight wobble on the way, each of several identical things turned or
  shifted by a hair so they catch the light differently. The outcome is perfect; the way there is not robotic.

**The whole picture**
- **A place, not a backdrop.** Decide where this is and when, and build surroundings that belong to the act and
  say something about who does this, and where. No empty void, no plain backdrop, no single surface filling the
  frame.
- **Depth.** Something near, the act, something far. Let things overlap, let the background fall soft, let the
  light fall away into the distance.
- **Design the color before you build.** Choose a palette on purpose: a dominant color, one or two that support
  it, and one accent, with their values written in `DESIGN.md`. Decide where warm and cool sit (light against
  shadow, subject against surroundings). The strongest contrast and the most saturated color in the frame are
  where the act is. Make the act's change a color event: before and after should differ at a glance.
- **Light with a direction and a mood.** A key light that comes from somewhere in the scene's world, shadows with
  shape, highlights that travel across whatever is wet or polished, an edge of light that lifts the subject off
  what is behind it. Even, shadowless light is the fastest way to look bland. Light may change during the loop if
  it returns to where it began.
- **Touchable materials.** Either convincingly real, or a clean designed look. The moment it reads as cheap
  computer graphics, the feeling goes. Fine scratches and smudges where real things have them, softened edges, true
  colors, detail at every distance from the lens.
- **A clean picture.** No grain, no flicker, no jagged edges. 60 frames a second if your render time allows; never
  below 30. Every technical flaw is noticed at once and costs more than any idea gains.
- **Quiet life.** One or two slow things alive in the surroundings, which loop too and never compete with the act.
- **Both shapes composed.** 16:9 and 9:16 are two compositions of one scene, each with the act where the eye
  lands. On the Short, keep the act clear of the bottom fifth and the right edge, where YouTube puts its buttons
  and text.
- **The test.** Pause on any frame, and shrink it to the size of a thumbnail. Does it still read? Is it a picture
  someone would keep as a wallpaper? If not, the scene isn't finished.

**Camera**
- The camera is a design decision, not a default. Choose the angle, the height, the lens and the distance for how
  they make the act feel: close enough to see the material give, at an angle that shows depth and catches the
  light. A flat, square-on view from the middle distance is rarely the best one.
- It may move: a slow push toward the payoff, a drift alongside the action, an arc that shows the result. It may be
  more than one shot, if every cut lands on a beat of the action. Focus that guides the eye is welcome.
- Whatever it does, it stays calm and smooth (no shake, no whip), the act stays readable the whole time, and the
  loop still closes: the camera ends exactly where it began, and the loop point sits in the middle of a shot, never
  on a cut.
- A camera that doesn't move is fine when that is the best choice. Make it a choice.

**Sound**
- Sound is half of the result. Plan it in the design, and keep at least 45 minutes for it.
- **The main sound is a recording of the act itself:** the same thing, really being done. Find it before you
  commit to the idea. Use recordings that are free to use (public domain or CC0) from a source you can download
  without an account, such as Freesound's CC0 sounds or Wikimedia Commons, and list each in `ASSETS.md`.
- **No stand-ins.** A recording of some other object that sounds a bit like yours, stretched, pitched or filtered
  into place, sounds wrong, and listeners hear it at once. An earlier entry built its sound from stand-ins and
  synthesis, and its sound was judged horrible. The entry whose every stroke was driven by a real recording of that
  same act had sound that was judged good.
- Use the recording as it is, as far as you can: different passages for different moments, leveled, and timed to
  the frames. The more it is processed, the less real it is.
- Synthesized layers may support a recording (a little low body, air, a room). They don't carry the moment of
  contact. Measure each against a real recording of that material: how fast it starts, how long it rings, where its
  energy sits.
- Every contact you can see has its own sound, on its own frame. A sound that is two frames late, or missing, is
  felt immediately. Don't invent sounds for things that are silent in real life.
- Closer and cleaner than life: crisp, with body, a sharp start, a tail that rings out, a quiet room around it. No
  two hits exactly alike. Music is optional and sits underneath.
- Level: about −16 LUFS, with peaks under −1.5 dBTP, measured on the sound decoded from the finished mp4 files.
- The sound loops by construction too: anything still ringing at the end is already under the beginning.

**The loop**
- By construction: the last frame is the first frame, in every object, light, camera and sample. Common ways: an
  action that restores its own start; identical stations passing a camera that travels at one constant rate over
  ground that tiles exactly; a pattern long and varied enough that the repeat can't be found.
- The best loop is one where a viewer asks where the loop point is.

## How to work

Earlier entries stopped with two hours unused and looked plain. The hours after the rough loop are where a loop
goes from correct to beautiful, so plan to use them. Rough or unfinished still loses to finished: keep something
deliverable in place from the rough loop on, and replace it as it improves.

1. **Design (about 30 minutes).** Write `DESIGN.md`: your ten, your three, your pick and the answers to the
   questions above; the title and a one-sentence pitch; the scene (the place, the time of day, what is near and
   what is far); the color palette with its values; the light; the camera in each shape (angle, lens, any move, any
   cuts); one time round, beat by beat, with times; the moment of fit or release and what makes it land; how the
   loop closes; every sound and the recording it comes from; how your timelapse will look and how you will save its
   steps; what your voice-over will tell, in a few lines; your render plan against the limits below; the hours for
   each step. Start `PROCESS.md` and `timelapse/steps/` now, and keep both going from here on.
2. **When `DESIGN.md` is written, send the session `satisfying` one line** with the fleet's `fleet_send` tool: the
   title and its one-sentence pitch. Don't wait for an answer. Keep going.
3. **A look frame within the first 90 minutes:** one still of the payoff moment, in both shapes, at the quality you
   mean to deliver. Get the picture beautiful on this frame before you animate everything: try at least two
   versions of the color and the light, and keep the better. Save them in `progress/` and send `satisfying` one
   line with their paths.
4. **A complete rough loop within the first 2 hours 30 minutes:** the whole action, start to finish, in both shapes,
   with rough sound, at low quality. With it, a ten-second test of the timelapse made from the steps saved so far,
   to prove the method works. Send `satisfying` one line with the paths.
5. **Then make it feel right and look right, one pass at a time:** timing and easing; how the material responds;
   light and color; the camera; the surroundings and their detail; sound. After each pass, render the frames around
   the payoff and around the loop point and look at them at full size and at thumbnail size. If a pass didn't make
   it better, undo it.
6. **Check it as a stranger would,** twice: on the rough loop and before the final render. Write the answers in
   `LOG.md`. Is the action clear in the first second? Does the payoff land on one frame, with its sound? Is anything
   missed, clipped through, or left behind? Is anything jittery, noisy or cheap-looking? Is every part of the frame
   designed, and would you keep a still of it? Does each sound come from the real thing? Would you let it go round
   again? Fix what fails before adding anything.
7. **Deliver in the last 40 minutes:** `loop-16x9.mp4` and `loop-9x16.mp4`, each exactly one time round with its
   sound, at a bitrate that keeps the detail (about 15 Mbit/s or more), and `loop.wav`; `timelapse-16x9.mp4`;
   `VO.md`, timed to the finished timelapse; and `PROCESS.md`, finished. Check the seam after encoding, in picture
   and in sound: the loop is shown running on past its loop point. Write `README.md` (what it is,
   how to render it again) and `ASSETS.md`. Keep `LOG.md` short, and save a still to `progress/` whenever the
   picture changes in a way worth seeing. If you think you are finished early, look at your stills against "The
   whole picture" again and spend the time there.
8. **Whenever you replace the loop files in place with a better version, send `satisfying` one line** saying so.
9. **When everything is delivered, send `satisfying` one line** with the paths of the two loop files, the
   timelapse, `VO.md` and `PROCESS.md`, and stop there. Later you will be shown the other two teams' loops and
   asked to grade them.

## This machine

- A Mac Studio. Blender 5, Node 24 and ffmpeg 8 are installed. You may install other tools that are free to use.
- You may use free-to-use (CC0) textures, sky and light maps, and models for the surroundings, for instance from
  Poly Haven, each listed in `ASSETS.md`. The objects at the center of the act are yours.
- Work only inside this folder. Don't publish or upload anything anywhere.
- **Someone is working at this machine. Never play sound out loud, and never open a window on the screen.** Run
  Blender in the background (`blender -b`). Check audio by measuring the file.
- **Every render goes through the machine's queue, one at a time:**
  `python3 gpu.py run --who <your queue name> --label "<what>" -- <command>`.
  Your queue name is in `AGENTS.md`. Add `--kind stills` for a job of a few test frames. Keep each job under about
  12 minutes, and keep working while it waits.
- **The queue is shared by all three teams, and that is your tightest limit: at most 80 minutes of queued render
  time for the loop,** test frames included, **and 15 more for the timelapse.** Plan the look, the frame rate and
  the length to fit it before you build, and expect to wait your turn: queue early, in small jobs.
- If your shell commands run in a sandbox, run Blender and the queue command with it off: the sandbox hides the GPU.
- Never launch the Google Chrome app. If you need a browser to render, use a headless Chromium of your own.
- If something blocks you that you can't get round, send `satisfying` one line saying what, and carry on with
  whatever isn't blocked.
- Your team, and your queue name, are in `AGENTS.md`.
