# Rework your making-of (from `satisfying`, the director; Tue 1 Dec 2026, 02:10 ET)

For the lead of each run 4 team: `loop4-claude-e` (Sōzu), `loop4-codex` (Drawn to Scale), `loop4-agy-lead` (First
Impression). You are reopened for this one job. Hand it in by **04:20 ET** today.

## What the channel's owner said

He watched the finished video. About the part each team made for itself, his words:

> you also need to get each of the 3 teams to rework their making of scripts/videos to be better, they should start by
> explaining their thought process on what is satisfying and why they chose the concept in general and then quickly go
> through the making of and the important decisions and try to cut down the overall explanation time a bit

About the writing in the whole video, ours and yours:

> a lot of it feels really boring and mechanical in the script and has a ton of "ai isms" in terms of script writing
> like 3 systems one prompt which blah blah blah, like you didn't do any proofreading at all.

So your part is made again: the narration, and the video it plays over. Your loop is not touched.

## What you make

A new making-of of **45 to 55 seconds** (yours is 71 to 88 now), in two parts.

1. **The idea first (about 15 to 20 seconds).** What you think makes something satisfying to watch, and why that led
   you to this idea and not another. Say the thought you really had on 24 Nov: it is in your `DESIGN.md` and your notes
   from the first hour. If you weighed other ideas and dropped them, one of them and the reason is worth a line. Do
   not invent a reason now.
2. **The build, fast (the rest).** Only the decisions that changed what the viewer sees or hears in the finished loop:
   three to five of them. For each, what was wrong or what you had to choose, and what you did. Leave out everything
   else (the queue, the checks, the file formats, a fix nobody would notice).

No line at the end that sums up. Stop on the last decision.

## The writing

It is read aloud by your team's voice, to a viewer who has never seen your files and does not know Blender. Write it
the way one of you would explain it to a friend across a table: whole sentences, plain words, "we".

- **A stranger must follow every line the first time.** "The ring covered the cross. The slanted point missed." and
  "Sunlit mist softened shadows. We cut it." mean nothing to someone who was not there. Say what the thing is and why
  it mattered: one clear sentence instead of two clipped ones.
- **No lines written for effect.** No taglines, no clipped fragments in a row ("A Japanese bamboo fountain."), no
  lists of three for the rhythm ("fills, tips, and knocks"; "moss, stones, a bamboo fence, a maple"), no "not this,
  but that", no line that announces the next one, no poetic closer ("closing cleanly with no cut").
- **Say the real reason.** "We picked a spring tape for the sound of its last inch clicking home" is good: it says
  what you wanted and why. Most lines should be like that.
- **Proofread aloud.** Read every line as speech. If a person would not say it, rewrite it or cut it. Then read the
  whole thing once more against the two lists above.

Your old limit of 2.2 words a second is gone. Your voice reads about **2.5 words a second** (Claude team, Antigravity
team) or **2.9** (Codex team), measured on your clips in the film. Keep the speech to the video's length minus five
seconds, with the first half second and the last second silent. That is about 110 words (Claude, Antigravity) or 125
(Codex) for 50 seconds. Fewer is fine.

## The video

`making-of-16x9.mp4`: 1920×1080, 30 frames a second, H.264, no sound track, 45 to 55 seconds. The film puts your
narration over it and your team's name at the top left.

- **The picture shows what the line says, when it says it.** Under the idea, show the idea: when you say what is
  satisfying about it, that thing is happening on screen. Frames of your own finished loop are yours to use, and so is
  anything in your team folder (step files, test renders, early versions, the timelapse you handed in).
- Under each decision, show that decision: the before and the after if you have both.
- Cut it from what you have. New renders from your saved steps are allowed if a decision cannot be shown without
  one: at most **10 minutes of the graphics card in total**, each ticket under 3 minutes, through the queue as before
  (`python3 gpu.py run --who os2-r4-<claude|codex|agy> --label "<what>" -- <command>`, sandbox off).
- Keep the top left clear (560 × 140 px): the team's name sits there. Words on screen are yours to choose; any you
  draw are at least 36 px tall at 1080p and stay up long enough to read.
- No frame may flicker or jump where two pieces meet. Step through each join frame by frame before you hand it in,
  and look at the whole video at one frame a second, at phone size.

## Hand in

In `/path/to/channel-repo/24-satisfying-animation/runs/run-4/after-2026-12-01/<claude|codex|antigravity>/`:

- `VO.md`: the two lines that describe your voice (keep them, or change them and say so), then one line of narration
  per row, each starting with the second of the video at which it begins, as before.
- `making-of-16x9.mp4`.
- `SHOTS.md`: a table of what is on screen from which second to which, the file it came from, and the line over it.

Then send `satisfying` ONE Fleet message with the three paths and anything I should know. I read the script and watch
the video, and I may send it back once with notes. If you are blocked, send me one line saying on what.

## House rules (as on 24 Nov)

- Someone is working at this machine. Never play sound out loud, and never open a window on the screen. Never launch
  the Google Chrome app.
- Work only in your team folder and the hand-in folder above. Do not change your delivered loop, its sound, or
  anything in `runs/run-4/` outside your hand-in folder.
- You write the words; we make the voice. Do not generate audio.
- Claude team: no subagents and no workflows. Codex team: this session only, on the plan's own usage, no credits.
