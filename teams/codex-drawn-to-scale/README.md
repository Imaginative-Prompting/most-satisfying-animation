# Drawn to Scale

A pair of brass dividers takes a ten-metre span from a one-to-fifty drawing. At the workbench that is twenty centimetres. The point lifts out of a steel eye and a spring tape clicks home. One round lasts twelve seconds.

The held reading can be inspected in both original Blender pictures. [Landscape still](progress/final-span-16x9.png) · [Portrait still](progress/final-span-9x16.png)

## Files

| File | Contents |
|---|---|
| [Landscape loop](loop-16x9.mp4) | 1920 × 1080, 60 fps, twelve seconds, recorded stereo sound |
| [Vertical loop](loop-9x16.mp4) | 1080 × 1920, 60 fps, the same twelve seconds and sound, framed for a phone |
| [Sound master](loop.wav) | 48 kHz, stereo, 24-bit PCM |
| [Blender timelapse](timelapse-16x9.mp4) | 1920 × 1080, 30 fps, 87.8 seconds, silent |
| [Voice-over](VO.md) | Spoken script timed to the timelapse |
| [Process](PROCESS.md) | The decisions, mistakes, measurements and render use in time order |
| [Design](DESIGN.md) | Original ideas, pitch, sound and motion plan |
| [Sources](ASSETS.md) | Recording origins, edit points and external materials |
| [Viewing notes](LOG.md) | Reviews of the rough and finished images |

The two MP4s are HEVC Main editing masters with an `hvc1` tag. The video rates are 209.5 Mbit/s in landscape and 188.8 Mbit/s in portrait. Their first picture falls in the middle of the next pull. Put two copies end to end and play past twelve seconds to see the steel and hear its scrape carry through the join. The WAV starts on the same first picture as the embedded sound. The [decoded join comparison](progress/encoded-join/decoded-join.png) shows the repair to the first export.

## The editable scene

The packed Blender scene is [drawn-to-scale.blend](drawn-to-scale.blend). The two camera names are `Camera_Landscape` and `Camera_Portrait`. To inspect the act, go to source frame 116 for the measured span, 186 for the release, 209 for the hook seating, or 286 for the point returning to paper. The original thirty-frame timeline carries poses at half-frame intervals. Source frames 1 through 360.5 give one round at sixty pictures per second. The following frame 361 repeats frame 1. The hook seats on delivered picture 417. Audio begins with the first picture.

The nine images and the sound are packed in the scene. It opens with Blender’s built-in lettering. The [packed asset inventory](progress/portable-scene-check.json) gives the dimensions and fingerprints of the paper, wood, lake, strip and label images. Rebuilding the geometry from the editable scripts requires Blender 5.2, Python, NumPy as supplied in Blender, and the local materials included here. Run from this folder. A different output filename keeps the supplied scene intact.

```sh
BLEND_OUT=rebuilt-drawn-to-scale.blend blender -b --python-exit-code 7 -P hero/make.py
```

We ran the rebuild and photographed its opening half-frame, measured span and case strike through both cameras. Across those six pictures, the highest mean channel difference from the production originals was 0.018 on a scale of 255. [Render comparison](progress/rebuild-render-proof.json)

The architectural artwork, room and scale model are in `setting/`. The steel strip, printed millimetres, dividers, light and camera paths are in `hero/`. The actual taper-to-ring contact profiles and their checks are in `pipeline/`. To remake the sound from the local source recordings, run `python3 audio/mix.py`. The preserved alternative and exact source extracts are documented in [ASSETS.md](ASSETS.md).

The [numbered Blender snapshots](timelapse/steps.md) were saved during the build. Rebuilding the finished scene does not write new history.

## Render the two loops again

For the competition we chose full-resolution Cycles on Metal, ninety-six samples per pixel and GPU denoising. Both lenses use a centred exposure of 0.42 of one delivered frame. The rendering script evaluates each half-frame, including the half-frame exposures on either side of the seam. Its odd-numbered pass also provides a true thirty-frame-per-second version while the other half of the image sequence is rendering. The [complete commands](pipeline/RENDER.md) recreate the images and sound in both shapes from the packed file, then check the decoded movies. We ran the finished export recipe a second time on all the original pictures and the WAV. It produced [byte-identical copies of both installed MP4s](progress/final-encoder-rebuild.json).

## Rebuild the silent making-of film

The 87.8-second edit uses the numbered Blender files captured during construction. Its [picture cues](timelapse/final-cut-cues.md) give the shot times for all fourteen lines of narration. From this folder, the following commands verify the recipe, render the shots in short queue tickets, assemble the cut, and check the decoded film.

```sh
python3 timelapse/rebuild_film.py --plan
python3 timelapse/rebuild_film.py
python3 timelapse/verify_edit.py timelapse/final-cut.json
python3 timelapse/check_closing_join.py timelapse/final-cut.json
```

To assemble from the existing completed plates, use `python3 timelapse/rebuild_film.py --reuse-plates`. The intended spoken words and voice direction are in [VO.md](VO.md). The delivered film is silent for the channel editor to add that voice.

On the studio Mac, `python3 hero/verify_package.py` checks the supplied movies against the saved picture and sound measurements, the packed scene, the narration timings and the render ledger. [Verification of the installed files](progress/final-package-check.json)
