# Shots — Sōzu making-of, reworked 1 Dec 2026 (second cut, after the director's notes)

`making-of-16x9.mp4`: 53.0 s, 1920×1080, 30 frames a second, H.264, no sound track. Source paths are inside the team
folder `/path/to/loop-run-4/claude/`. Built by `tools/makingof_compose.py` there.

## Where each line has to land

The picture is fixed. Place each clip so the named word starts on the named second.

| line | word | second | what is on screen at that second |
|---|---|---|---|
| 1 | "expect" | 5.8 | The bamboo is swinging home; it knocks on its stone at 6.5 s, as "expect it" ends. "and then quiet" then falls on the still pond. |
| 2 | "That" (of "That is what we built") | 12.4 | The build is going up in Blender's grey solid view (on screen from 11.4 s to 16.0 s). The words before it, "A Japanese bamboo fountain does that all day and resets itself", go over the finished fountain filling again (to 11.0 s). |
| 3 | "typewriter" | 17.0 | The caption "Also considered: a typewriter, a hand loom" is up (15.0 s to 19.5 s), over the build. No tighter than that. |
| 4 | "it" (the last word) | 27.4 | The bamboo knocks at 27.6 s, with the orange marker on the knock in the waveform. |
| 5 | "until" | 31.2 | The tall fence melts into the low one (31.1 s to 31.7 s). |
| 6 | "so" | 38.2 | The first water melts into the finished pour (38.2 s to 38.6 s). |
| 7 | "falls" (the last word) | 51.0 | The drop lets go of the lip at 50.9 s and lands at 51.6 s. If this clip can take a second anchor, "Now" at 47.0 s is where the first version melts into the final one (46.8 s to 47.2 s); "falls" is the one that matters. |

## What is on screen

| from (s) | to (s) | on screen | cut from | line over it |
|---|---|---|---|---|
| 0.0 | 11.2 | The finished loop in real time, opened three seconds before it starts to tip: it tips from 3.4 s, pours, and knocks on its stone at 6.5 s. Then the quiet: the last drop falls at 8.1 s and the bamboo is filling again. | `renders/v2_16x9/` (the frames of `loop-16x9.mp4`), frames 210 to 882, every second frame | "What we find satisfying is a wait that ends right when you expect it, and then quiet." then "A Japanese bamboo fountain does that all day and resets itself." |
| 11.2 | 16.2 | The build, fast: the empty file, the fountain as blocks and then modelled, the ground, fence, plants and maple going up around it, with our two shot cameras standing in the set. It opens on the empty file (11.2 s to 11.5 s) and the first blocks come up out of it by 12.0 s. Saved steps 1 to 20 in Blender's solid view, 24 s of our timelapse in 4.5 s, three source frames averaged into each frame so a new step arrives over a few frames. Caption to 14.6 s: "Our saved steps, in order"; from 15.0 s: "Also considered: a typewriter, a hand loom". | `timelapse/frames/orbit/` (the clay frames `timelapse-16x9.mp4` was made from), through `tools/timelapse_compose.py` | "That is what we built." then the start of "We also thought about a typewriter," |
| 16.2 | 19.7 | The build goes on through the lens: six saved steps (23, 25, 27, 31, 34, 38), each melting slowly into the next, the light and the garden settling into the finished picture. The same caption stays up to 19.5 s. | `timelapse/frames/stills/NNNN-lens-eevee-100.png` for those six steps | "but forty key strikes a line felt nervous." |
| 19.7 | 28.3 | Back to the finished loop for the first time, with the recording's waveform across the bottom and an orange marker moving through it. The bamboo starts to tip at 24.5 s and knocks at 27.6 s as the marker reaches the knock in the waveform. Caption: "A real one, recorded in Kyoto in 2008". | `renders/v2_16x9/` frames 126 to 642, every second frame; waveform drawn from `loop.wav` | "Someone had recorded a real one in a Kyoto garden, so we timed our bamboo to it." |
| 28.3 | 31.4 | Still: the garden as saved at 4:16 pm on 24 Nov, a tall fence right behind the fountain and the garden in shade. Caption: "Before: a tall fence right behind it". | `renders/makingof/0015-lens-100.png`, rendered 1 Dec from `timelapse/steps/0015-splash-rim-attempt.blend` | "A tall fence kept the garden in shade" |
| 31.4 | 35.1 | Still: the next saved step, same camera, the fence low and further back, sun on the moss. Caption: "After: a low fence, further back". | `renders/makingof/0016-lens-100.png`, rendered 1 Dec from `timelapse/steps/0016-env-deeper-garden.blend` | "until we lowered it and moved it back." |
| 35.1 | 38.4 | Close on the water in the "before" still: a milky ribbon with a white crown where it lands. Caption: "First try". | a crop of `renders/makingof/0015-lens-100.png` | "Our first water looked like a plastic ribbon," |
| 38.4 | 43.0 | The finished pour, close, at half speed. Caption: "Finished, at half speed". | `renders/v2_16x9/` frames 468 to 618, every frame, cropped | "so we made it clear and lit its edges." |
| 43.0 | 47.0 | The first full render, close on the pond, real time: the knock at 43.4 s, then ripples; the last drop falls among them and cannot be picked out. Caption: "First version". | `renders/v1_16x9/` frames 564 to 828 (even frames), cropped | "The last drop used to get lost in the ripples." |
| 47.0 | 53.0 | The final version, same framing, at half speed: the knock at 47.7 s, the drop hangs on the bamboo's lip while the ripples run out, lets go at 50.9 s, lands at 51.6 s, and its one ring opens in still water. The video ends there. Caption: "Final version, at half speed". | `renders/v2_16x9/` frames 573 to 759, every frame, cropped | "Now it waits until the pond is still before it falls." |

Each piece dissolves into the next over 0.4 s (0.6 s between the two fence stills): at 11.0, 16.0, 19.5, 28.1, 31.1,
34.9, 38.2, 42.8 and 46.8 s. The build holds still while it dissolves in and out. The first 0.4 s comes up from black. The top left 560 × 140 px carries no words.

Checked on the finished file: every frame-to-frame step measured (the largest anywhere is the fade up from black),
all nine joins looked at frame by frame, and the whole video looked at one frame a second at 320 px wide. The knock
is on frame 195 (6.5 s) and frame 828 (27.6 s); the drop leaves the lip on frame 1527 (50.9 s).

New rendering: one ticket through the queue (in the first cut) for the two fence stills, about six seconds of the
graphics card. Nothing was rendered for the second cut.
