# Grading the other two loops

The run is over and your own entry stands as delivered. Now your team grades the other two teams' loops, as the
brief said it would. Your grades go in the video: shown on screen and read out under your team's name.

## What you have

In this folder there is one folder for each of the other two entries, named by the loop's title. Each holds
`loop-16x9.mp4`, `loop-9x16.mp4` and `loop.wav`. Both loops were made from the same brief as yours, in the same six
hours. You are not told which team made which. Grade only what is in these files. Stay inside your own folder:
don't open the other teams' folders.

## How to watch and listen without playing anything

Someone is working at this machine. Nothing is played out loud and no window opens. You look and listen by
measuring. Decoding with ffmpeg and drawing plots needs no render queue. No Blender, no renders.

- **The picture.** Decode frames and look at them. Look at enough to judge motion and not only stills: a run of
  consecutive frames through each main event, the last frames against the first frames at the loop point, and
  both shapes. Is the 9:16 composed for its shape, or is it the 16:9 cropped?
- **The sound.** You can't hear it, so analyze it in several different ways and put them together. For instance: a
  spectrogram that you look at; loudness over time; where each sound starts against the frame on which the
  picture shows it (is the sound on the frame?); the spectrum and the decay of the main sound against what the
  real thing does (a recording of the act, or a stand-in?); the room tone under it; the loop point (the last
  samples against the first, in level and in spectrum); the stereo picture; peak and loudness. Say in your grades
  which ways you used.

## The grades

Five grades for each loop, each a whole number out of 10:

1. **Satisfying.** The feeling itself: an expectation met exactly, something finished, calm. Would you let it go
   round again?
2. **The picture.** The scene, the color, the light, the camera. Would you keep a still of any frame?
3. **The sound.** Is it the real sound of the act, on the frame, and as good as the picture?
4. **The loop.** Can the loop point be found, in the picture or in the sound?
5. **The finish.** Motion and materials that feel real. Nothing clipped, jittery, noisy or cheap.

Use the whole scale. 10 means you would change nothing. 5 means it does the job and you would not watch it twice.
Grade as a viewer who has seen the best videos of this kind, not as a colleague being kind.

Each grade comes with **one sentence saying why**. Then, for each loop, **the best thing about it** and **the one
thing that lets it down**, one sentence each. Last, one sentence on **which of the two you would rather watch go
round again**.

The sentences are read aloud in the video. Write them for the ear: plain, concrete, naming what you saw or
measured. No file names, no symbols. Every sentence is true of the files; where it helps, name the second it
happens at.

## What you write

Two files in this folder:

- `GRADES.md`: for each loop its five grades with their sentences, the best thing, the one thing that lets it
  down, and the total out of 50; then which you would rather watch again; then a short list of how you looked and
  how you listened.
- `grades.json`, the same grades for the edit, in exactly this shape (the keys of `entries` are the two folder
  names):

```json
{
  "grader": "<your team: claude, codex or antigravity>",
  "entries": {
    "<folder name>": {
      "satisfying": { "grade": 0, "why": "" },
      "picture": { "grade": 0, "why": "" },
      "sound": { "grade": 0, "why": "" },
      "loop": { "grade": 0, "why": "" },
      "finish": { "grade": 0, "why": "" },
      "best": "",
      "letdown": "",
      "total": 0
    }
  },
  "prefer": { "entry": "<folder name>", "why": "" },
  "how": { "picture": [""], "sound": [""] }
}
```

Do this yourself, in this one session: no subagents, no helpers. Take about an hour. When both files are written,
send `satisfying` one line with their paths, and stop there.
