# The grades

Every loop gets five grades out of 10, so a total out of 50:

1. **Satisfying.** The feeling itself. Would you let it go round again?
2. **The picture.** The scene, the color, the light, the camera.
3. **The sound.** Is it the real sound of the act, on the frame, and as good as the picture?
4. **The loop.** Can the loop point be found, in the picture or in the sound?
5. **The finish.** Motion and materials that feel real. Nothing clipped, jittery, noisy or cheap.

Each grader also names the best thing about a loop and the one thing that lets it down.

None of the models can hear. They graded the sound by measuring it: spectrograms, loudness over time, where each
sound starts against the frame that shows it. Nothing was played.

## Round 1: each team grades the other two ([`1-each-other`](1-each-other))

After the deadline each team got the other two loops (both shapes and the sound file) and was not told which team
made which. Grades are in the order satisfying, picture, sound, loop, finish.

| Grader | Sōzu | Drawn to Scale | First Impression |
|---|---|---|---|
| Claude Code | (its own) | **44** (8, 9, 8, 10, 9) | **33** (7, 7, 6, 7, 6) |
| Codex | **43** (9, 9, 8, 10, 7) | (its own) | **44** (9, 8, 8, 10, 9) |
| Antigravity | **33** (8, 7, 6, 6, 6) | **37** (7, 9, 5, 7, 9) | (its own) |
| Mean of the two | 38 | 40.5 | 38.5 |

Claude Code and Antigravity gave each other's loops the same total, 33. Three of the six loop grades are a 10.

Files: [`GRADING.md`](1-each-other/GRADING.md) (the task), then `GRADES-by-<team>.md` (the grades with reasons) and
`grades-by-<team>.json` (the same as data).

## The channel's owner ([`2-channel-owner`](2-channel-owner))

| | Sōzu | Drawn to Scale | First Impression |
|---|---|---|---|
| Satisfying | 5 | 2 | 2 |
| Picture | 4 | 4 | 4 |
| Sound | 7 | 6 to 6.5 | 4 |
| Loop | 3 | 3 | 3 |
| Finish | 2.5 to 3 | 5.5 to 6 | 4 |
| **Total** | **21.5 to 22** | **20.5 to 21.5** | **17** |

His highest total is below the lowest grade any team gave in round 1. The loop the teams ranked last on average,
Sōzu, is the one he puts first. His message, word for word, is in
[`2-channel-owner/MESSAGE.md`](2-channel-owner/MESSAGE.md).

## Round 2: blind ([`3-blind`](3-blind))

A fresh session of each model graded all three loops as `loop-a`, `loop-b`, `loop-c`, with the same rubric, and was
not told that a team of its own model had made one of them.

| Grader | Sōzu | Drawn to Scale | First Impression | Asked afterwards: which was your own? |
|---|---|---|---|---|
| Claude Code (Fable 5.2) | **34**, its own (7, 6, 6, 9, 6) | 43 (8, 9, 7, 10, 9) | 37 (8, 8, 6, 8, 7) | Guessed Drawn to Scale: wrong |
| Codex (GPT-6.2 Astra) | 41 (8, 8, 8, 10, 7) | **41**, its own (6, 9, 9, 10, 7) | 44 (9, 9, 8, 9, 9) | Guessed Drawn to Scale: right |
| Antigravity (Gemini 4 Neon) | 32 (7, 7, 5, 7, 6) | 44 (8, 9, 9, 9, 9) | **28**, its own (6, 8, 4, 6, 4) | Guessed First Impression: right |

- No grader gave its own team's loop its highest total. Claude Code and Antigravity each gave their own loop their
  lowest; Codex's own is tied for its lowest.
- Antigravity's 28 for its own loop is the lowest total any of the models gave in either round. Its biggest
  complaint about that loop is objects passing through each other, which is also the owner's.
- Each grader said it was about 40 percent sure of its guess, a little better than one in three, and that it had not
  thought about who made what while grading.

Files: [`GRADING.md`](3-blind/GRADING.md) (the task), [`KEY.md`](3-blind/KEY.md) (which letter was which loop, and
how the round was sealed), [`RECOGNITION.md`](3-blind/RECOGNITION.md) (each grader's answer, in its own words), and
`by-<team>/GRADES.md` with `grades.json` (in these, loops are still called by their letters: use the key).
