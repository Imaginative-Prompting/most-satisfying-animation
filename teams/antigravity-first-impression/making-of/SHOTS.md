# Shot List — *First Impression* Making-Of (`making-of-16x9.mp4`, 52.00s @ 30fps, silent)

All shots keep the top-left `560 × 140 px` zone clear for the team name overlay. All on-screen labels are `>= 36 px` (`36–42 px` DIN Alternate Bold) anchored in the lower-right safe area.

## Picture-Event Word Anchors (for edit placement)

Where a narration line must hit a specific picture beat, align the named word to the exact video second below (other lines start at the second given in `VO.md`):

| Line | Anchor Word | Video Second | Picture Event |
|---|---|---|---|
| Line 1 (`00.6s`) | `one` | `03.05s` | Press platen breaks open into golden afternoon light, revealing the newly printed red emblem on the blank card. |
| Line 4 (`20.8s`) | `darkened` | `24.15s` | Midpoint of the `23.00s`–`25.30s` diagonal wipe from the washed-out first test into darkened oiled wood and low sun. |
| Line 5 (`29.0s`) | `hinged` | `33.55s` | Slow-motion peak (`frame_0355`, right after the `31.90s`–`32.63s` wipe) where the rebuilt hinged brass arm lifts the blank card cleanly over the iron platen edge. |
| Line 6 (`36.7s`) | `shortened` | `40.00s` | Center of the `38.90s`–`40.90s` diagonal wipe replacing the tall elbows blocking the ink disc with the shortened arms folded along the sides. |
| Line 7 (`43.8s`) | `blended` | `48.20s` | Completion of the `47.20s`–`48.20s` waveform wipe replacing the 16 ms silent gap with the continuous bridged audio seam. |

*(Lines 2 and 3 carry continuous visuals rather than a single-frame hit and start directly at `07.8s` and `13.4s` as listed in `VO.md`.)*

---

## Shot-by-Shot Table

| Start | End | What Is On Screen | Source File(s) | Narration Line Over It |
|---:|---:|---|---|---|
| `00.00s` | `07.80s` | Finished Cycles letterpress loop playing in real time: rollers finish inking the copper plate, heavy iron platen clamps shut onto the blank cream card (`2.60s`), breaks open into afternoon sunlight (`3.05s`) revealing the printed red botanical emblem, and lifts the finished print toward the stack. | `renders/final-16x9-v2/frame_0095.png`–`frame_0328.png` | `00.6s:` We love a steady rhythm, then one heavy moment where blank paper becomes a print. *(Anchor: `one` at `03.05s`.)* |
| `07.80s` | `13.40s` | Same continuous finished loop feeding the next blank card and starting the rollers downward, while a vertical phone preview smoothly fades in on the right (`08.15s`–`12.95s`, `PHONE SCREEN VIEW` badge) playing the vertical reveal to show how boldly the print reads on a phone. | `renders/final-16x9-v2/frame_0329.png`–`frame_0420.png`, `frame_0001.png`–`frame_0076.png`; `renders/final-9x16-v2/frame_0195.png`–`frame_0339.png` | `07.8s:` We considered a hand loom, but thin threads disappear on a phone. |
| `13.40s` | `20.40s` | Fast continuous Workbench clay orbit showing the printshop and letterpress assembling piece by piece (workbench, walls, type cabinet, props, cast-iron frame, flywheel, copper plate, ink rollers, platen, trays, grippers), dissolving at `17.80s` into the 4-degree 3D parallax camera-frustum clay-to-materials workshop reveal. | `timelapse/work_final/s02/`–`s13/f_*.png`, `timelapse/work_final/s14/a_*.png`, `timelapse/work_final/s14/b_*.png` | `13.4s:` A letterpress pushes the design into paper, and we found a recording of a real old press. |
| `20.40s` | `28.70s` | Before-and-after diagonal wipe (`23.00s`–`25.30s`) from the bright, flat first lighting test (glaring red ink disc, pale wood, washed-out card; `BEFORE: FIRST LIGHTING TEST`) into the darkened oiled-walnut shop and low afternoon sun casting real shadows across the pressed print (`AFTER: DARK WOOD + LOW SUN`). | `progress/look-a-v1-16x9.png`, `progress/look-a-v2-16x9.png` | `20.8s:` Our first test looked washed out, so we darkened the wood and lowered the sun to cast shadows. *(Anchor: `darkened` at `24.15s`.)* |
| `28.70s` | `36.50s` | Matched close-up slow-motion comparison on the left feed tray and platen corner: early rough-loop animation showing the rising blank card cutting straight through the dark iron edge (`BEFORE: CARD CLIPS IRON` with coral ring highlight at the clip point), wiping (`31.90s`–`32.63s`) directly into the rebuilt hinged brass arms lifting each card cleanly over the edge (`AFTER: HINGED ARMS LIFT CLEAR`). | `renders/rough-16x9/frame_0334.png`–`frame_0375.png`; `renders/final-16x9-v2/frame_0334.png`–`frame_0405.png` | `29.0s:` Early on, the card cut through the iron edge. We built hinged arms to lift it clear. *(Anchor: `hinged` at `33.55s`.)* |
| `36.50s` | `43.60s` | Before-and-after diagonal wipe (`38.90s`–`40.90s`) from the first hinged-arm pass where tall brass elbows rested directly across the red ink disc and copper plate (`BEFORE: ARMS BLOCK INK DISC`) into the shortened arms folded snugly down along the press sides (`AFTER: TUCKED ALONG SIDES`). | `progress/p4-pass1-f0235-16x9.png`, `renders/final-16x9-v2/frame_0235.png` | `36.7s:` Those arms blocked the ink disc, so we shortened them to fold along the sides. *(Anchor: `shortened` at `40.00s`.)* |
| `43.60s` | `52.00s` | Finished Cycles loop playing seamlessly past its own loop point (`f385`–`f420`–`f001`–`f216`) and opening onto the sunlit print for the silent last second, while a lower-right measured waveform panel (`44.00s`–`51.10s`) wipes (`47.20s`–`48.20s`) from the real 16 ms silent dropout of standard 48 kHz AAC encoding (`BEFORE: 16 MS SILENT GAP`) to our delivered continuous bridged audio waveform (`AFTER: BRIDGED SEAM`). | `renders/final-16x9-v2/frame_0385.png`–`frame_0420.png`, `frame_0001.png`–`frame_0216.png`; real measured seam waveforms decoded from `loop.wav` (naive 48 kHz AAC) and `loop-16x9.mp4` | `43.8s:` Video compression left a silent gap where the loop restarts. We blended the end into the start. *(Anchor: `blended` at `48.20s`; last 1.4s silent.)* |
