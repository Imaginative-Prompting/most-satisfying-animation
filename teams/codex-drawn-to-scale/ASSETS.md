# Assets for Drawn to Scale

## Instrument and printed artwork

The team modeled the measuring tape, its eye and stop, and the brass dividers. It drew the blade markings, the pavilion plan, the elevation and the witness marks for this shot. The blade artwork requests Arial. The blueprint uses the installed macOS Arial Narrow faces. Blender supplies the lettering modeled directly on the instrument. The timelapse captions use the machine’s Helvetica Neue and SF Mono, rendered into the picture. Its waveform comes from the credited ThunderQuads recording.

## Recordings in the soundtrack

Each recording below was published under Creative Commons Zero. We downloaded the high-quality MP3 preview directly from Freesound without logging in on November 24, 2026. The links give both the creator's page and the public audio file. The mix uses real recorded sound throughout. [Creative Commons Zero](https://creativecommons.org/publicdomain/zero/1.0/)

| Recording | What it contributes | Source |
| --- | --- | --- |
| **Tape Measure** by aunrea | A medium tape drawn and returned both slowly and freely. The recordist used a Tascam DR-100MKIII and an Audio-Technica AT875R shotgun microphone. Different portions of this recording supply the long outward stroke, the end of the second pull and the short guided return. Local copy `audio/sources/495668-aunrea.mp3`. | [Recording and license](https://freesound.org/people/aunrea/sounds/495668/) · [Public audio](https://cdn.freesound.org/previews/495/495668_7932944-hq.mp3) |
| **Tape Measure.wav** by ThunderQuads | Three real openings and closures in stereo. Three portions of their outward movement supply most of the second draw. The third return, including its original case strike and tail, supplies the main release. Local copy `audio/sources/467207-thunderquads.mp3`. | [Recording and license](https://freesound.org/people/ThunderQuads/sounds/467207/) · [Public audio](https://cdn.freesound.org/previews/467/467207_9871357-hq.mp3) |
| **compass.wav** by Ches_Bar | A pencil compass drawing a circle on paper. We used a brief contact with the sheet when the points come home. The recording includes the compass as a whole, so the credit applies to the tool touching paper. Local copy `audio/sources/650360-ches-bar.mp3`. | [Recording and license](https://freesound.org/people/Ches_Bar/sounds/650360/) · [Public audio](https://cdn.freesound.org/previews/650/650360_14288100-hq.mp3) |
| **Room tone medium sized apartment room with open window** by jmbphilmes | Room air with very distant outdoor sound. Two AKG C3000 microphones recorded the space through a Tascam HD-P2 at seven in the morning. We used the steady section beginning at seven minutes and forty-eight seconds. Local copy `audio/sources/129442-jmbphilmes.mp3`. | [Recording and license](https://freesound.org/people/jmbphilmes/sounds/129442/) · [Public audio](https://cdn.freesound.org/previews/129/129442_2322692-hq.mp3) |

The recording excerpts play at their recorded pitch and speed. The long pulls contain short crossfades between sound from moving steel. The spring runs in one uninterrupted take. The steel's level follows the speed of the dividers as they open through 61 percent of the span, then take the remaining 39 percent to find the mark. During the camera's approach we raise the direct sound by up to 1.15 decibels and hold the room steady. We lowered the upper hiss of the sliding sound by less than two decibels. The room has a low-frequency roll-off and a separate overlap for its repeat. The delivery mix has a stereo-linked peak limiter.

To rebuild the approved stereo WAV from the credited recordings, run `python3 audio/mix.py` from the project folder. It writes `loop.wav` at 48 kHz, 24-bit PCM. Its SHA-256 is `f36b1186871d44b0310908e5bceb2584d2e7c9013c3edd6d14d6947403fe84f5`. To check an encoded film against the source and picture contact, run `python3 audio/check_motion.py --seam-source-seconds 8.583333333 loop-16x9.mp4 loop-9x16.mp4`. The earlier 46.8/53.2 mix is preserved in `audio/refined-c.wav`. Its rebuild command is `python3 audio/mix.py --version native --output audio/refined-c.wav`.

## Edit points

The table uses the original thirty-frame-per-second animation timeline, counted from frame one. The hook seats at 6.93333 seconds and the drawing point comes home at 9.500 seconds. Source times are seconds in the downloaded recordings, before the joins and end trims.

| Picture | Recorded material |
| --- | --- |
| Frame 309 through the loop point to frame 45, first draw | Aunrea, in order from 17.900–18.630, 22.550–22.940, 6.320–6.980, 8.330–9.080, 0.850–1.520 and 16.190–16.920. Each join overlaps one tenth of a second. The join between exported loops falls inside the original at 8.58333. |
| Frames 49–116, second draw | ThunderQuads at 9.330–10.000, 4.700–5.460 and 0.545–1.250, then aunrea at 14.730–15.200. Each join overlaps 0.110 second. |
| Frames 155–186, guided return | Aunrea at 10.420–11.470. Its level follows the small movement as tension comes off the blade. |
| Frames 186–227, free return and ring | ThunderQuads at 10.750–12.130. The native maximum at 11.51975 lands 11.5 milliseconds into frame 209. The first distinct crest arrives near the start of that frame. |
| Frames 286–287, point returns | Ches_Bar at 0.899–0.962, taken from the beginning of a separate contact with the drawing paper. |
| All frames, studio air | Jmbphilmes at 468.000–481.400. The room overlaps for 1.4 seconds. We moved that overlap away from the film's file boundary. |

## Development recordings

- **Soft Room Tone** by callmethefoo. A Zoom H5 recorded the inside of a quiet cabin. It supplies the air in the first rough mix. We replaced it after measuring a large component around nine hertz. Local copy `audio/sources/744447-callmethefoo.mp3`. [Recording and CC0 license](https://freesound.org/people/callmethefoo/sounds/744447/) · [Public audio](https://cdn.freesound.org/previews/744/744447_14793871-hq.mp3)
- **Small tape measure being extended and retracted** by ThabzMalik. A Rode NTG2 and a Zoom H6 captured this small tape sliding and snapping. We compared its two stops with the release used in the film. Local copy `audio/sources/767047-thabzmalik.mp3`. [Recording and CC0 license](https://freesound.org/people/ThabzMalik/sounds/767047/) · [Public audio](https://cdn.freesound.org/previews/767/767047_15764451-hq.mp3)
- **Tape Measure.wav** by dster777. A shorter outward and inward stroke we considered for the soundtrack. Local copy `audio/sources/344556-dster777.mp3`. [Recording and CC0 license](https://freesound.org/people/dster777/sounds/344556/) · [Public audio](https://cdn.freesound.org/previews/344/344556_5048307-hq.mp3)
- **2017 09 tape measure retracting.flac** by arseniiv. A small self-retracting tape wound in on a table, recorded on a Sony Xperia C5305. We compared its more irregular oscillation with the other takes. Local copy `audio/sources/459689-arseniiv.mp3`. [Recording and CC0 license](https://freesound.org/people/arseniiv/sounds/459689/) · [Public audio](https://cdn.freesound.org/previews/459/459689_1951924-hq.mp3)

The two reserve concepts also had real CC0 recordings. OwlStorm opened and closed a bag zipper. dslrguide recorded the two clicks of a retractable pen. [Bag zipper](https://freesound.org/people/OwlStorm/sounds/212180/) · [Retractable pen](https://freesound.org/people/dslrguide/sounds/321484/)

## Set materials

- **American Walnut Veneer** by Jenelle van Heerden, via Poly Haven. The table uses the 2,048-pixel color photograph and 1,024-pixel roughness map at the scale of the wood grain, with a warm walnut stain. The files are `setting/textures/american_walnut_veneer_diff_2k.jpg` and `setting/textures/american_walnut_veneer_rough_1k.jpg`. [Material](https://polyhaven.com/a/american_walnut_veneer) · [CC0 license](https://polyhaven.com/license)
- **Shudu Lake** by Alex Radosnov, via Poly Haven. The photograph PuDaCuo_20161010_05 appears through the modeled studio sash. The set builder cropped off a deck, reduced the color intensity and cooled the distant view. The downloaded photograph is `setting/textures/shudu-lake-photograph-05.jpg`. Its window crop is `setting/textures/shudu-lake-window-grade.jpg`. Other set geometry and finishes were made for this entry. [Photograph](https://polyhaven.com/a/shudu_lake) · [CC0 license](https://polyhaven.com/license)
- **Paper 001** by ambientCG. The displacement map gives the original blueprint a fine paper relief in the finished close views. The provider describes the material technique as an approximation. The local map is `hero/finishes/Paper001_2K-JPG_Displacement.jpg`. [Material and CC0 license](https://ambientcg.com/view?id=Paper001) · [2K package](https://ambientcg.com/get?file=Paper001_2K-JPG.zip)
