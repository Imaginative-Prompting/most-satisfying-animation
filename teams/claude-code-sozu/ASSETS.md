# ASSETS — everything in "Sōzu" that we did not make ourselves

Every outside asset is public domain or CC0, downloaded without an account, and listed here with its source.
The objects at the centre of the act — the bamboo sōzu, its posts and axle, the spout, the cord lashings, the
striking stone, the pond water and all the water in the air — are our own geometry and procedural materials
(`scene/hero_*.py`); no outside model or texture is used on them.

## Sound

Every sound in `loop.wav` is a real recording, public domain, from Wikimedia Commons (downloaded without an account).
Nothing is synthesized. Files are kept as downloaded in `assets/audio/src/`.

| file | what it is | used for | author | license | source |
|---|---|---|---|---|---|
| `Shishiodoshi-LS100103.ogg` | a real sōzu (shishi-odoshi) at Shisen-dō, Kyoto, recorded 2008-12-26; 16.2 s, 44.1 kHz stereo: the thread of water filling the tube, the spill and pour, the *tok* on the stone, the second knock | the whole act: trickle, pour, tok, knock, the garden around it | Fg2 | Public domain (author's release) | https://commons.wikimedia.org/wiki/File:Shishiodoshi-LS100103.ogg |
| `Water_flowing_pouring_trickling.ogg` | water poured from a small basin into a bucket from 0.5 m, finger-thick stream thinning to drips; PDSounds #221 | one single drop into water (rec 18.2598 s, 120 ms) for the last drop that falls from the lip after the tok | stephan (pdsounds.org) | Public domain | https://commons.wikimedia.org/wiki/File:Water_flowing_pouring_trickling.ogg |

Downloaded and checked, not used:

| file | why not |
|---|---|
| `Flowing-water-100019.ogg` (Fg2, PD) | a broad stream, not a thin thread into a tube: it would be a stand-in |
| `SND_4458a.ogg` (Fg2, PD, Japanese bush warbler) | 11 kHz mono, and a spring song in an autumn garden; the sōzu recording already carries its own garden |

Rejected without download (license not PD/CC0): `Shishi-odoshi Portland Japanese Garden.wav` (CC BY-SA 4.0),
`Shishi odoshi 2017-02-28.webm` (CC BY 3.0), `Shishi odosci film.ogg` (CC BY-SA 3.0).

How the recordings are used (`audio/tools/make_loop.py`, details in `audio/README.md`): the sōzu recording plays as
it is, shifted so its tok's first sample is loop 10.000 s. The file has its own 2 s fade-in and fade-out, so the 3 s
of trickle the 15 s ring needs beyond its steady 12 s come from four calm passages of its own fill trickle, each
joined by equal-power crossfades inside the trickle, level-matched, and placed at least 3 s from where the same
material plays elsewhere; the loop point sits in the calmest of them. Cleanup (noise, not the act): a zero-phase 100 Hz high-pass (36 dB/oct) on the field recording before anything else, because below ~110 Hz it carries wind/handling rumble from the recorder (86 % of the fill's power is under 60 Hz and uncorrelated between the channels), while the water's body is flat from 110 to 400 Hz and the tok rings at ~270 Hz. Processing: a constant stereo balance
(+1.5 dB left) so the thread sits near centre and the tok at the stone, as in the 16:9 frame; level automation and a
true-peak limiter with a time-varying ceiling (the trickle's droplets held at −8 dBFS, the pour −5, only the tok
reaches −2 dBTP), all computed on the ring so the seam is untouched; a 180 Hz high-pass on the drop. Nothing is pitched, stretched or synthesized,
and the act itself is not EQ'd.

## Picture: sky, textures, models for the surroundings

All from Poly Haven, licence CC0 (https://polyhaven.com/license), downloaded without an account by
`scene/env_fetch.py` into `assets/`. The sozu, spout, striking stone and water are self-made and not listed
here. Everything else in the set is built by `scene/env_build.py` from nothing: the ground and its moss, the
pond's banks, the bamboo fence, the maples and every leaf, the fallen leaves, the cedar trunks, the bamboo
grove, the clipped mounds, the haze, and the leaf-canopy that dapples the sun.

In the delivered picture:

| Asset | Kind | Res | Page | Licence | Used for |
|---|---|---|---|---|---|
| fern_02 | model | 1k | https://polyhaven.com/a/fern_02 | CC0 | the ferns between the stones (cut-out alpha made binary, back-lit lobe added) |
| rock_moss_set_01 | model | 2k | https://polyhaven.com/a/rock_moss_set_01 | CC0 | garden and pond-rim stones (regraded to wet blue-charcoal, moss added on top faces) |
| rock_moss_set_02 | model | 2k | https://polyhaven.com/a/rock_moss_set_02 | CC0 | garden and pond-rim stones (same regrade) |
| boulder_01 | model | 1k | https://polyhaven.com/a/boulder_01 | CC0 | the boulder behind the sozu's tail (LOD2, same regrade) |
| stone_01 | model | 1k | https://polyhaven.com/a/stone_01 | CC0 | small stones along the waterline (LOD3, decimated) |
| rock_07 | model | 1k | https://polyhaven.com/a/rock_07 | CC0 | small stones along the waterline (LOD3, decimated) |
| rock_09 | model | 1k | https://polyhaven.com/a/rock_09 | CC0 | small stones along the waterline (LOD3, decimated) |
| ninomaru_teien | HDRI | 2k | https://polyhaven.com/a/ninomaru_teien | CC0 | sky light and what the pond reflects: a Kyoto garden (Ninomaru, Nijo castle) with a low sun at the same bearing as the scene's key |
| river_small_rocks | texture | 1k | https://polyhaven.com/a/river_small_rocks | CC0 | the pond bed (diffuse, roughness, normal) |
| trident_maple_bark | texture | 1k | https://polyhaven.com/a/trident_maple_bark | CC0 | maple trunks and limbs (box-projected) |
| japanese_cedar_bark | texture | 1k | https://polyhaven.com/a/japanese_cedar_bark | CC0 | the old cedar trunks behind (box-projected) |

Built into the scene during the run and then thrown away (they appear in the timelapse, and its saved
steps need the files):

| Asset | Kind | Res | Page | Licence | What happened |
|---|---|---|---|---|---|
| moss_01 | model | 1k | https://polyhaven.com/a/moss_01 | CC0 | moss strands scattered on the banks: at this distance they read as coarse grass and sparkled; replaced by the procedural cushion-moss shader |
| shrub_02 | model | 1k | https://polyhaven.com/a/shrub_02 | CC0 | bushes by and beyond the fence: sparse, read as pale palm cut-outs in the haze |
| shrub_03 | model | 1k | https://polyhaven.com/a/shrub_03 | CC0 | small plants beside the act: twiggy weeds, removed for calm |
| shrub_04 | model | 1k | https://polyhaven.com/a/shrub_04 | CC0 | small plants beside the act: removed with shrub_03 |

Downloaded while choosing, never put in the scene:

| Asset | Kind | Res | Page | Licence | Why not |
|---|---|---|---|---|---|
| jacaranda_tree | model | 1k | https://polyhaven.com/a/jacaranda_tree | CC0 | considered for a background tree; 1.8 M triangles, never placed |
| mossy_forest | HDRI | 2k | https://polyhaven.com/a/mossy_forest | CC0 | considered as the sky for look B; B used the same sky as A in the end |
| ganges_river_pebbles | texture | 1k | https://polyhaven.com/a/ganges_river_pebbles | CC0 | second choice for the pond bed |
| forest_ground_04 | texture | 1k | https://polyhaven.com/a/forest_ground_04 | CC0 | considered for bare earth under the moss |
| mossy_rock | texture | 1k | https://polyhaven.com/a/mossy_rock | CC0 | meant for a stone lantern that was not built |
