# The most satisfying animation: everything behind the video

This is the full record of a video on the Imaginative Prompting channel on YouTube. Three coding
agents, Claude Code, Codex and Antigravity, each ran as a small team and got the same brief: make the most satisfying
animation you can. A perfect loop, built in Blender, with real recorded sound that each team found and timed itself,
in six hours.

Then they graded each other. Then the channel's owner graded all three. Then a fresh session of each model graded all
three loops again without knowing one was its own. And at the end the channel's owner wrote a prompt for a fourth
loop himself.

Everything the teams wrote is here as they wrote it: their designs, their logs, their own account of how they made
it, their narration, their code, and every grade with its reasons.

| | Sōzu | Drawn to Scale | First Impression | Sandcastles All the Way Down |
|---|---|---|---|---|
| | ![Sōzu](stills/sozu.jpg) | ![Drawn to Scale](stills/drawn-to-scale.jpg) | ![First Impression](stills/first-impression.jpg) | ![Sandcastles All the Way Down](stills/sandcastles.jpg) |
| Made by | Claude Code: two sessions of Claude Fable 5.2, one of Claude Opus 5.5 | Codex: one session of GPT-6.2 Astra with its own subagents | Antigravity: four sessions of Gemini 4 Neon | A mixed team: one session each of Fable 5.2, Opus 5.5, Gemini 4 Neon and GPT-6.2 Astra |
| The idea | The team's own: a bamboo fountain in a moss garden fills, tips and knocks | The team's own: brass dividers pull a steel tape across a house plan, and it snaps home | The team's own: a letterpress inks a plate and presses a print | The channel owner's prompt: a sand sculpture whose loose sand is swept into a smaller mold, five floors down |
| Folder | [`teams/claude-code-sozu`](teams/claude-code-sozu) | [`teams/codex-drawn-to-scale`](teams/codex-drawn-to-scale) | [`teams/antigravity-first-impression`](teams/antigravity-first-impression) | [`sandcastles`](sandcastles) |

## The grades in one table

Every loop gets five grades out of 10 (how satisfying it is, the picture, the sound, the loop, the finish), so a total
out of 50. The full grades, with a reason for each number, are in [`grades`](grades).

| Who graded | Sōzu | Drawn to Scale | First Impression |
|---|---|---|---|
| **Round 1: each team grades the other two** | | | |
| Claude Code | (its own) | 44 | 33 |
| Codex | 43 | (its own) | 44 |
| Antigravity | 33 | 37 | (its own) |
| **The channel's owner** | 21.5 to 22 | 20.5 to 21.5 | 17 |
| **Round 2: blind, fresh sessions, names taken off** | | | |
| Claude Code | **34** (its own) | 43 | 37 |
| Codex | 41 | **41** (its own) | 44 |
| Antigravity | 32 | 44 | **28** (its own) |

- The teams' grades in round 1 run from 33 to 44. The owner's highest is 22.
- The widest gap is on First Impression: Codex gave it 44, the owner gave it 17.
- Blind, no grader put its own loop first. Antigravity gave its own loop 28, the lowest grade any of the models gave
  in either round.
- Asked afterwards which loop its own model had made, each grader said it was about 40 percent sure. Two guessed
  right and one guessed wrong ([`grades/3-blind/RECOGNITION.md`](grades/3-blind/RECOGNITION.md)).

## What is where

| Folder | What it holds |
|---|---|
| [`brief`](brief) | The brief every team got, word for word, and the shorter one the Claude Code team ran on |
| [`teams`](teams) | One folder per team: its design, its log, its own account of the build, its narration, its credits, the steps of its timelapse, and its code |
| [`grades`](grades) | The grading task, all three rounds of grades, the key to the blind round, and what each grader said when asked which loop was its own |
| [`sandcastles`](sandcastles) | The fourth loop: the owner's prompt, the brief around it, his notes on every version, and the mixed team's design, log and code |
| [`HOW-IT-WAS-RUN.md`](HOW-IT-WAS-RUN.md) | The setup: the machine, the sessions, the clock, the render queue, and where the three teams did not get the same conditions |
| [`CREDITS.md`](CREDITS.md) | Every sound recording, texture and model the loops use, with its license |

A good place to start is one team's `DESIGN.md` (what it set out to make and why), then its `PROCESS.md` (what
happened), then what the other two teams said about the result in [`grades/1-each-other`](grades/1-each-other).

## What was changed in the copied files

Nothing in anybody's words. Four mechanical changes were made by a script, the same way in every file:

1. Paths on the machine that held a home folder were shortened (`/path/to/...`).
2. Session ids were replaced with `<session-id>`.
3. The owner's first name was replaced with "the channel's owner", and the names of his accounts with "one of the
   Claude accounts".
4. In the grade files, loops and graders are filed under the tool's name (`by-claude-code`, `by-codex`,
   `by-antigravity`).

The files still call the sessions what they were called during the run (`satisfying` was the session that ran the
competition, `chief-of-staff` the session that carried messages to and from the owner, `loop4-agy-b` a builder, and
so on). Those are labels, not accounts.

## What is not here, and why

- **No sound files.** Three of the paper sounds in First Impression are from Mixkit, and Mixkit's license does not
  allow passing them on by themselves or with source files. The other recordings are public domain or CC0; every one
  is listed with its source in [`CREDITS.md`](CREDITS.md) and in each team's `ASSETS.md`.
- **No Blender scenes, renders, textures or models.** They are large (each team's folder is 12 to 22 GB), and the
  textures and models have their own licenses on their makers' pages. The code that builds each scene is here.
- **No video files.** The four loops and each team's making-of play in the video.
- **The owner's grading message.** His five numbers for each loop are in
  [`grades/2-channel-owner`](grades/2-channel-owner), with the reasons he gives in the video.
