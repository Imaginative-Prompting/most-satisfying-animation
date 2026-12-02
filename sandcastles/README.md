# The fourth loop: Sandcastles All the Way Down

After the three teams' loops were in, the channel's owner wrote a prompt for a loop himself, to set what a team makes
from his prompt beside what the teams came up with on their own.

**It is not a fair comparison with the three, and the video says so.** The three teams had six hours and no feedback.
This team got his notes on every version and kept working for three more days.

## The idea

His prompt is in [`PROMPT.md`](PROMPT.md), exactly as he wrote it. In short: a sand sculpture stands on a hard floor.
The loose sand around it is swept into a smaller mold set into the floor, the mold flips over into the next
sculpture at about an eighth of the size, and the camera follows it down. Five sculptures on five different floors,
then it loops.

What he finds satisfying about it, as he says in the video:

> What I find satisfying about it is that nothing just appears. You can see where every grain comes from: it breaks
> off the sculpture, it falls, and it lies there until the brush sweeps it up.

> And for it to loop, the sand has to keep getting finer without you ever seeing it happen. That's what I mean by a
> loop that's clever about how it's hidden.

> It even fakes the loop along the way. Every new floor looks like it has started over, but it only really loops
> after the fifth.

## The team

One session each of Claude Fable 5.2, Claude Opus 5.5, Gemini 4 Neon and GPT-6.2 Astra, working in one folder with
one deadline and one render allowance. The Fable session led. For the five settings a second builder session joined.
Who made what is in [`team/TEAM.md`](team/TEAM.md) and, hour by hour, in [`team/LOG.md`](team/LOG.md).

## From the prompt to the version in the video

The first version took six hours, like the three teams' loops. Then came his notes. Each file in
[`revisions`](revisions) is what the team got: his words exactly as he wrote them, then the instructions of the
session that ran the project.

| When | His note, in short | File |
|---|---|---|
| Fri 27 Nov, evening | The prompt. First version handed in after six hours | [`BRIEF.md`](BRIEF.md) |
| Sat 28 Nov, morning | The sand appears out of nowhere; the single plant pot looks odd; the camera should do more; the mold fills without being filled | [`REVISION.md`](revisions/REVISION.md) |
| Sat 28 Nov | The sand still reads wrong and clumpy; a jiggle makes the sculpture clip through its mold; the camera now moves far too much | [`REVISION-2.md`](revisions/REVISION-2.md) |
| Sun 29 Nov, night | Grains bounce and disappear when they should spread out, lie there and be brushed up | [`REVISION-3.md`](revisions/REVISION-3.md) |
| Sun 29 Nov, afternoon | Mostly good; the falling-sand sound needs work, and loose sand turns darker than packed sand | [`REVISION-3-NOTES.md`](revisions/REVISION-3-NOTES.md) |
| Sun 29 Nov, evening | Each of the five floors should be its own deliberately designed setting | [`WORLDS.md`](revisions/WORLDS.md), [`WORLDS-BUILD.md`](revisions/WORLDS-BUILD.md) |
| Mon 30 Nov, night | The 9:16 travels too far between sculptures; bring back the reflective step walls | [`REVISION-4.md`](revisions/REVISION-4.md) |
| Mon 30 Nov, morning | The new reflections made the wood floor near the edge shiny | [`REVISION-4-FIX.md`](revisions/REVISION-4-FIX.md) |

The version in the video is the one of Monday 30 November, 09:22.

## What is in this folder

| Path | What it is |
|---|---|
| [`PROMPT.md`](PROMPT.md) | His prompt |
| [`BRIEF.md`](BRIEF.md) | The whole brief the team got: his prompt, then the same text the three teams worked from |
| [`revisions`](revisions) | His notes on each version, as the team got them |
| [`team/DESIGN.md`](team/DESIGN.md) | The team's design: the sculptures, the floors, the camera's path, how the loop closes, how the sand getting finer is hidden |
| [`team/TEAM.md`](team/TEAM.md), [`team/LOG.md`](team/LOG.md) | Who made what, and the log of all four sessions |
| [`team/SHOTS.md`](team/SHOTS.md), `team/REVISION-PLAN.md`, `team/REVISION-2-PLAN.md` | The camera's shots, and the team's plans for the first two revisions |
| `team/NEON-*.md` | The object lists for the five settings: boardwalk, garden, riad, sanctuary, temple |
| [`team/ASSETS.md`](team/ASSETS.md) | Every recording and texture, with its source and license |
| [`code`](code) | The Python that builds the scene, simulates the sand and makes the sound |
