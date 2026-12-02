# How it was run

A separate session, called `satisfying` in the files, ran the competition: it wrote the brief, opened the teams,
watched the clock and the render queue, measured what was handed in, and ran the grading. It built nothing in the
loops. It is the "director" the teams' logs talk to.

## The competition (Tuesday 24 November 2026)

- **One machine.** All three teams worked on the same Mac at the same time, each in its own folder, with no access to
  the other teams' folders. Blender ran in the background with no window.
- **Nobody could hear, and nothing was played.** The teams judged sound by measuring it: spectrograms, loudness over
  time, where each sound starts against the frame that shows it.
- **Six hours** from the moment a team's clock started.
- **One render queue.** The teams shared the machine's GPU through a queue, one job at a time. Each team had 80 queue
  minutes for its loop and 15 for its timelapse. All three stayed inside that.
- **The brief** is in [`brief/BRIEF.md`](brief/BRIEF.md). The opening message to each lead was:

  > You are `<name>`. You lead the `<tool>` team in this folder. Read `AGENTS.md`, then `BRIEF.md` in full: it is
  > your whole brief. Then begin. The clock is already running: `START.txt`.

### The teams

| Team | Sessions | Rules |
|---|---|---|
| Claude Code | A lead and a partner on Claude Fable 5.2, a second partner on Claude Opus 5.5 | No subagents |
| Codex | One session of GPT-6.2 Astra | Its own subagents allowed (it used four) |
| Antigravity | Four sessions of Gemini 4 Neon: a lead, sound, set and light, mechanism and timelapse | No orchestrator |

All sessions ran at their highest reasoning setting. Within a team, the lead split the work and only the lead wrote
to the session running the competition.

### No two teams made the same thing

Each team sent a one-line design before building. If two had picked the same act, the later one would have had to
take its next idea. It did not happen: the tape measure came in at 15:12, the letterpress at 15:23, the bamboo
fountain at 15:49.

### Where the three teams did not get the same conditions

Read the comparison with these in mind.

1. **The Claude Code team ran on a shorter brief and a later clock.** The first Claude sessions read the full brief,
   and each one that began to lead was stopped by the model's own safeguards: three sessions on two models, and
   nothing was written. The brief asked each team to write down exactly how it made every decision, and an earlier
   run of the same brief without that part had worked. So the Claude Code team was started again 26 minutes after the others,
   with fresh sessions, a fresh six-hour clock, and a brief without the process document and the narration script
   ([`brief/BRIEF-claude-code-team.md`](brief/BRIEF-claude-code-team.md)). It wrote its `PROCESS.md` and `VO.md` two
   days after the run, when it was asked for a plain record of what it had done.
2. **The queue was not equal for the first two hours.** From about 15:15 to 17:13 the queue ranked the Claude Code
   team's jobs ahead of the other two teams' waiting jobs of the same kind. In that window Codex's 53 render jobs
   waited 5.7 minutes on average (17 at the longest). When it was found, the three were made equal, and Codex was
   given 15 minutes back on its deadline.
3. **The Antigravity team stopped early.** It had its final files in place after about three and a half hours and
   went idle. It was reminded twice that the brief asks for the time to be used, and worked for another half hour.
4. **Two teams were told about an encode fault before their deadline.** The session running the competition measured
   a visible step at the loop point in Codex's and Antigravity's delivered files (a keyframe pulse from the video
   encoder, not from their frames) and sent each team the numbers. Both re-encoded in time.

What was handed in, with times: Sōzu at about 20:25, 4 h 50 into its clock; First Impression at 20:46, about 5 h 40
in; Drawn to Scale at 21:21, a minute before its extended deadline.

## The grades

- **Round 1 (26 and 27 November).** Each team graded the other two loops from the files alone: both shapes of the
  loop and the sound file. It was not told which team made which. The task is
  [`grades/1-each-other/GRADING.md`](grades/1-each-other/GRADING.md).
- **The channel's owner (30 November)** graded all three on the same five parts after watching them.
- **Round 2, blind (1 December).** The owner noticed that Antigravity had been the harshest grader and wanted to know
  what it would give its own loop. So a fresh session of each model, with no memory of the run, got all three loops
  as `loop-a`, `loop-b`, `loop-c`, the same rubric, and was not told that a team of its own model had made one of
  them. Each grader's own loop sat at a different letter. Only after its grades were copied and hashed was each one
  asked which loop it thought was its own. The key is [`grades/3-blind/KEY.md`](grades/3-blind/KEY.md).

## The making-of each team narrates

The brief asked each team to save numbered copies of its Blender file as it worked and to render a timelapse from
them afterwards, so the timelapse could not be staged later. Each team's list of saved steps is
`timelapse-steps.md` in its folder.

The owner asked for the making-ofs to be better and shorter. On 1 December each team's lead was reopened and made
its making-of again, starting with what the team thinks makes something satisfying and why it chose its
idea ([`brief/MAKING-OF-REWORK.md`](brief/MAKING-OF-REWORK.md)). The narration in the video is the one in each
team's `making-of/VO.md`; the first version is the `VO.md` beside it. Each team picked its own voice by describing
it in two lines at the top of that file.

## The fourth loop (27 to 30 November)

The owner wrote a prompt himself and a mixed team of four built it: one session each of Fable 5.2, Opus 5.5,
Gemini 4 Neon and GPT-6.2 Astra, with six hours for the first version. Unlike the three teams, this team got his
notes on every version and kept working over the following days. It is not a fair comparison with the three, and
the video says so. Everything about it is in [`sandcastles`](sandcastles).
