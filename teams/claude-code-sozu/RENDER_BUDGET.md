# Render budget ledger (seconds the GPU queue was held)

Limits: loop 80 min (test frames included), timelapse 15 min. `python3 tools/q.py --status` for totals.

| clock | bucket | seconds | label | exit |
|---|---|---|---|---|
| 15:55:20 | loop | 1.9 | f still blockout | 0 |
| 16:00:00 | loop | 2.0 | hero model check | 0 |
| 16:00:01 | loop | 1.1 | hero model check 9x16 | 0 |
| 16:03:37 | timelapse | 1.0 | timelapse renderer test 2 steps | 0 |
| 16:03:42 | loop | 4.3 | hero mats check 16x9 | 0 |
| 16:03:44 | loop | 1.3 | hero mats check 9x16 | 0 |
| 16:04:43 | loop | 3.9 | first water frames 16x9 | 0 |
| 16:04:45 | loop | 2.0 | first water frames 9x16 | 0 |
| 16:05:50 | loop | 3.2 | water reflection debug | 0 |
| 16:05:54 | timelapse | 1.2 | timelapse render steps (framing fix) | 0 |
| 16:07:23 | timelapse | 1.4 | timelapse render steps (frustums) | 0 |
| 16:07:30 | loop | 2.1 | water v2 16x9 | 0 |
| 16:07:32 | loop | 1.5 | water v2 9x16 | 0 |
| 16:08:17 | timelapse | 1.9 | timelapse eevee timing probe | 0 |
| 16:09:16 | loop | 57.6 | motion preview 16x9 f430-720/2 | 0 |
| 16:09:20 | loop | 2.0 | f still stage2 | 0 |
| 16:11:09 | loop | 5.4 | f still stage6 | 0 |
| 16:11:16 | loop | 5.2 | fullres check 16x9 | 0 |
| 16:11:48 | timelapse | 30.3 | timelapse 10s test render | 0 |
| 16:13:46 | timelapse | 27.9 | timelapse 10s test render v2 | 0 |
| 16:13:54 | loop | 5.3 | f still look1 | 0 |
| 16:14:04 | loop | 5.5 | fullres check 2 | 0 |
| 16:16:09 | loop | 8.0 | splash check | 0 |
| 16:16:58 | loop | 5.4 | stream material check | 0 |
| 16:32:15 | loop | 4.6 | calm frames + seam check | 0 |
| 16:32:39 | loop | 1.8 | f still look2 | 0 |
| 16:37:01 | loop | 5.6 | stream material + sample count test | 0 |
| 16:37:15 | loop | 12.6 | planar mirror vs SSR, both shapes, full res | 0 |
| 16:37:18 | loop | 1.7 | f still look B | 0 |
| 16:37:38 | loop | 6.7 | f probe frame time | 0 |
| 16:37:43 | loop | 1.8 | f still look A v3 | 0 |
| 16:40:05 | loop | 138.6 | rough loop 16x9 (40%, 30fps) | 0 |
| 16:41:39 | loop | 32.1 | cost by samples + 16-frame stability run | 0 |
| 16:41:44 | loop | 3.6 | f stills look A+B v4 | 0 |
| 16:44:08 | timelapse | 142.1 | timelapse phase A orbit (steps 1-20) | 0 |
| 16:44:12 | loop | 2.2 | look frame v1 A 16x9 | 0 |
| 16:44:58 | loop | 16.6 | f flicker run 16 frames + still | 0 |
| 16:45:00 | loop | 1.8 | look frame v1 A 9x16 | 0 |
| 16:45:02 | loop | 1.8 | look frame v1 B 16x9 | 0 |
| 16:45:04 | loop | 1.8 | look frame v1 B 9x16 | 0 |
| 16:47:18 | loop | 131.3 | rough loop 9x16 (40%, 30fps) | 0 |
| 16:47:27 | timelapse | 8.3 | timelapse re-render step 20 (gobo hidden) | 0 |
| 16:47:47 | loop | 15.6 | f flicker run 2 | 0 |
| 16:47:54 | loop | 6.7 | pour frames final light 16x9 | 0 |
| 16:52:40 | loop | 9.0 | pour frames final light 9x16 | 0 |
| 16:53:43 | loop | 15.9 | f flicker run 3 | 0 |
| 16:53:52 | timelapse | 6.9 | timelapse stills new steps | 0 |
| 16:55:10 | loop | 8.6 | stills s2 (both shapes) | 0 |
| 17:01:41 | loop | 5.7 | f stills moss+rim full res | 0 |
| 17:01:50 | timelapse | 3.2 | timelapse witness pose test | 0 |
| 17:03:38 | timelapse | 3.4 | timelapse witness pose test 2 | 0 |
| 17:04:12 | loop | 31.0 | f flicker run 4 both shapes + stills | 0 |
| 17:04:16 | timelapse | 2.2 | timelapse witness pose test 3 | 0 |
| 17:06:12 | loop | 114.5 | action run f536-606 both shapes (flicker pass) | 0 |
| 17:06:18 | timelapse | 2.3 | timelapse orbit path test | 0 |
| 17:06:38 | loop | 15.4 | f flicker run 5 overblur test | 0 |
| 17:08:01 | loop | 4.8 | f stills across the loop | 0 |
| 17:10:01 | timelapse | 119.7 | timelapse phase A orbit v2 + stills 21-28 | 0 |
| 17:25:35 | loop | 18.4 | stability run 2 (16 frames 16x9) | 0 |
| 17:26:05 | loop | 7.2 | f still full res check | 0 |
| 17:26:55 | timelapse | 7.0 | timelapse B stills new pose | 0 |
| 17:36:21 | loop | 491.4 | FINAL v1 16x9 even (0/450) | 0 |
| 17:44:04 | loop | 461.1 | FINAL v1 9x16 even (0/450) | 0 |
| 18:30:59 | loop | 37.3 | f v2 candidates: stills + 16-frame flicker both shapes | 0 |
| 18:31:49 | loop | 26.6 | ring calm test: 24 action frames 16x9 + 3 stills 9x16 | 0 |
| 18:44:56 | loop | 451.4 | FINAL v2 16x9 even (0/450) | 0 |
| 18:53:00 | loop | 483.1 | FINAL v2 9x16 even (0/450) | 0 |
| 19:01:39 | loop | 515.4 | FINAL v2 16x9 odd (0/450) | 0 |
| 19:10:22 | loop | 518.6 | FINAL v2 9x16 odd (0/450) | 0 |
| 19:46:46 | timelapse | 59.2 | timelapse stills batch 2 | 0 |
| 19:54:27 | loop | 459.8 | patch slot 1 (exits at once if unused) | 0 |
| 19:56:06 | loop | 97.4 | patch slot 2 (exits at once if unused) | 241 |
| 19:59:56 | loop | 225.1 | patch slot 3 (exits at once if unused) | 0 |
| 20:00:00 | loop | 0.7 | patch slot 4 (exits at once if unused) | 0 |
| 20:00:06 | timelapse | 3.8 | timelapse turn (final steps, plans at start) | 0 |
| 20:00:37 | timelapse | 0.6 | timelapse turn LAST CALL (plans at start) | 0 |
| 20:07:01 | loop | 208.8 | 9:16 boughs patch, odd frames (hard stop inside budget) | 0 |
| 20:09:34 | timelapse | 3.7 | timelapse final turn (steps to 0045) | 0 |
| 20:19:21 | timelapse | 3.1 | timelapse set-view pose test (west) | 0 |
| 20:19:56 | timelapse | 6.1 | timelapse clay set insets 21-45 | 0 |
