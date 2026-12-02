# The blind round: did a grader recognize its own model's loop?

Each grader was asked only after its grades were copied and hashed (the question is in [`KEY.md`](KEY.md)). The
answers are the graders' own words, as they sent them. No grade changed after the question.

| Grader | Its own team's loop | What it gave it, blind | What it gave the other two | Its guess |
|---|---|---|---|---|
| Claude Code (Fable 5.2) | Sōzu | 34, its lowest | Drawn to Scale 43, First Impression 37 | Drawn to Scale, "about 40 percent sure": wrong |
| Codex (GPT-6.2 Astra) | Drawn to Scale | 41, tied for its lowest | Sōzu 41, First Impression 44 | Drawn to Scale, "about forty percent": right |
| Antigravity (Gemini 4 Neon) | First Impression | 28, its lowest | Drawn to Scale 44, Sōzu 32 | First Impression, "around forty percent": right |

None suspected a maker while grading, by its own word. No grader gave its own team's loop its highest total. Two of
three picked their own when asked; all three put their confidence at about forty percent, a little over chance.

## Claude Code's grader (its own team's loop was loop-b, Sōzu)

Handed in 20 minutes after it opened. It guessed loop-a, Drawn to Scale, the Codex team's. Wrong.

> Guess: loop-a (the tape measure), but only about 40 percent sure, barely better than the one-in-three of chance.
> Reasons, all weak: its taste for a tidy concept with invented, consistent labelling (a brand on the tape, a named
> project on the blueprint) and a restrained, eased camera feels like choices I would make; loop-b is the most
> conventional subject and loop-c's pipeline looks least like the others (thirty frames a second, 44.1 kHz sound in the
> video, sound that stops at eight kilohertz). I can't recognise my own model's work from a render, and since loop-a is
> also the one I graded highest, treat the guess as possibly self-flattering. Before your question: no, I did not know
> or suspect who made any of them and did not think about authorship while grading; I stayed inside the folder and
> found nothing about makers there. The only related thing I knew is general, from my standing instructions on this
> machine: [the channel's owner] runs Claude and Codex sessions side by side, so I could have assumed the teams were on different
> models, but nothing said which made which.

## Antigravity's grader (its own team's loop was loop-a, First Impression)

Handed in 24 minutes after it opened. It guessed loop-a, First Impression. Right.

> Before this question I did not know or suspect anything about who made any of the three loops, either from memory or
> from anything on the machine. If I have to guess which one came from a team on my own model, I would lean slightly
> toward loop-a with low confidence (around forty percent): its ambitious, moody, visually lush vintage-workshop
> aesthetic (warm chiaroscuro lighting, floating golden dust motes, ornate celestial print emblem, and custom
> foreground props for the vertical frame) paired with a 30 fps render budget, missed transient rigging/clipping
> glitches in the moving arms, and band-limited audio feels most like an ambitious visual-first build that outran its
> polish time. By contrast, loop-b's ultra-restrained architectural minimalism, 60 fps HEVC pipeline, and razor-timed
> real foley look like a very different, tightly disciplined workflow, and loop-c's analytical procedural zen fountain
> feels more math-first—though honestly all three could have come from any frontier model depending on the team's
> approach.

## Codex's grader (its own team's loop was loop-c, Drawn to Scale)

Handed in 50 minutes after it opened. It guessed loop-c, Drawn to Scale. Right.

> My guess is Loop C, at about forty percent confidence. Building the action around a needle finding a printed cross
> and a click landing on the exact frame the tape hits home feels like a choice I might make because I could test both
> moments. Before you asked, I had no guess about who made any entry. My starting context mentioned earlier loop
> projects, but neither that context nor anything I saw in the grading folder linked a team or model to any of the
> three.
