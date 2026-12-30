# Licences and third-party notices

This repository is MIT-licensed (`LICENSE`), except for the files listed below. The full texts of
the other licences are in `LICENSES/`. Where a task package's `PROVENANCE.md` says otherwise about
this project's own files, this notice applies: the packages of release 1.5 are kept byte for byte
so that its `suite_hash` stays the same.

`tasks/web/` and `tasks/game/` have the same tasks once more, as task folders. What is said here of a file
under `realtime_tasks/web/` or `realtime_tasks/game/` holds for the one of the same name there, too.

## This project's files under another licence

| Files | Licence | Why |
| --- | --- | --- |
| `realtime_tasks/game/desktop_bridge/stepclock/stepclock_glib.c`, `stepclock_sdl12.c` | GPL-2.0-or-later (`LICENSES/GPL-2.0.txt`, `LICENSES/GPL-3.0.txt`) | The step clock is loaded into the game's process (`LD_PRELOAD`). GPL-2.0-or-later combines with Frozen Bubble (GPL-2.0-only) and with the GPL-3.0-or-later games |
| `realtime_tasks/game/desktop_bridge/profiles/pingus/controller.scm` | GPL-3.0-or-later (`LICENSES/GPL-3.0.txt`) | Derived from Pingus 0.7.6's `data/controller/default.scm` (copyright the Pingus authors, <https://github.com/Pingus/pingus>), with five key bindings removed |

The rest of the desktop bridge (`bridge.py`, `adapter.py`, the profiles' Python files, the page
files) and each game task's `index.html`, `game_api.js`, `game_config.js` and `bridge_client.js` run
apart from the game, over a socket or HTTP, and are MIT. The task packages' `PROVENANCE.md` call them
GPL-3.0-or-later and name the image definitions `realtime/games/<game>/<game>.def`. Those
definitions are `realtime_tasks/game/desktop_bridge/image/<game>.def`.

## Games

No file of these games is in this repository. `uv run tide setup --env linux` installs each game from Debian
into the game's own image, under the game's own licence. The image's labels and
`/opt/desktop-bridge/packages.txt` record the package versions. Debian's source packages give the
corresponding source.

| Game | Tasks | Version | Licence | Upstream |
| --- | --- | --- | --- | --- |
| Frozen Bubble | `frozen_bubble_level50` | 2.212 (Debian 2.212-13+b1) | GPL-2.0-only | <https://metacpan.org/release/KTHAKORE/Games-FrozenBubble-2.212> |
| Pingus | `pingus_jungle1` | 0.7.6 (Debian 0.7.6-6+b1) | GPL-3.0-or-later | <https://github.com/Pingus/pingus/tree/v0.7.6> |
| GNOME Nibbles | `nibbles_level1_eat3`, `nibbles_level10_eat2` | 4.2.2 (Debian 1:4.2.2-1) | GPL-3.0-or-later | <https://gitlab.gnome.org/GNOME/gnome-nibbles/-/tree/4.2.2> |
| Quadrapassel | `quadrapassel_difficulty5_clear3` | 51.1 (Debian 1:51.1-1) | GPL-3.0-or-later | <https://gitlab.gnome.org/GNOME/quadrapassel/-/tree/51.1> |

The games' names identify the games. This project is not affiliated with their authors or with the
GNOME Foundation.

## Fonts

| Files (under `realtime_tasks/web/`) | Font | Copyright | Licence |
| --- | --- | --- | --- |
| `rt_campfinch_fernbar_cue_split_a/environment/assets/NotoSans-Regular.ttf`, `NotoSans-Bold.ttf` | Noto Sans 2.004 | Copyright 2015 Google LLC | SIL Open Font License 1.1 (`LICENSES/OFL-1.1.txt`) |
| `rt_campfinch_fernbar_cue_split_a/environment/assets/CampfinchSans-Semibold.ttf` | Modified version of Noto Sans 2.004 (a semibold made from its regular and bold faces, renamed) | Copyright 2015 Google LLC | SIL Open Font License 1.1 |
| `rt_wrenfield_two_camp_openings_a/environment/fonts/office-regular.ttf`, `office-bold.ttf` | Noto Sans 2.004 | Copyright 2015 Google LLC | SIL Open Font License 1.1 |
| `rt_hushgate_night_two_vents_a/environment/fonts/*.woff2`, `rt_hushgate_recover_workshop_exit_a/environment/fonts/*.woff2` | Roboto (Regular, Medium, Bold) | Copyright 2011 Google Inc. | Apache License 2.0 (`LICENSES/Apache-2.0.txt`) |
| `rt_skyfold_reverse_taxi_a/environment/scope-mono.ttf` | DejaVu Sans Mono | Copyright (c) 2003 Bitstream, Inc.; DejaVu changes are in the public domain | Bitstream Vera Fonts licence, in full in `rt_skyfold_reverse_taxi_a/environment/FONT-LICENSE.css` |

## Pictures and video

`rt_rushvale_blind_playthrough_spoiler_a/environment/media/` holds stills (`NAME.jpg`) and short
clips (`NAME.js`, a base64 WebM) taken from these Wikimedia Commons videos. Each was trimmed to the
time span shown, scaled, and stripped of audio; the stills are frames of the clips. The stills and
clips are under the licence of their source.

| Files | Source | Author | Licence | Trimmed (s) |
| --- | --- | --- | --- | --- |
| `justchatting.*` | [Wikimedia Hackathon 2016 video message from Wes Moran](https://commons.wikimedia.org/wiki/File:Wikimedia_Hackathon_2016_video_message_from_Wes_Moran.webm) | VGrigas (WMF) | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0) | 6.00–21.00 |
| `kart.*` | [Benchmark SuperTux Kart Base Profile 2025.07.04](https://commons.wikimedia.org/wiki/File:Benchmark_SuperTux_Kart_Base_Profile_2025.07.04_-_10.19.10.02.webm) | SuperTux Kart-Autoren | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | 29.00–43.80 (debug FPS line cropped) |
| `platformer.*` | [SuperTux – Have I been here before? (Bonus Island I)](https://commons.wikimedia.org/wiki/File:SuperTux_-_Have_I_been_here_before%3F_(Bonus_Island_I,_Walkthrough_by_PantheraLeo1359531)_2023.02.17_-_13.06.17.01.webm) | Game: SuperTux Development Team; level: Jason W. Thompson; video: PantheraLeo1359531 | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0) | 10.02–26.02 |
| `sandbox.*` | [Minetest 5.6.1, first 8 minutes, part 1 of 2](https://commons.wikimedia.org/wiki/File:Minetest_5.6.1_2022.12.27_-_18.35.07.05,_erste_8_Minuten,_Teil_1_von_2.webm) | Game: Perttu Ahola and others (the Minetest team); video: PantheraLeo1359531 | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0) | 121.98–138.98 |
| `shooter.*` | [Red Eclipse 1.5 gameplay 1](https://commons.wikimedia.org/wiki/File:Red_Eclipse_1,5_Gameplay_1.webm) | Premitre | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0) | 52.00–68.00 |
| `strategy.*` | [0 A.D. gameplay test 15052019](https://commons.wikimedia.org/wiki/File:0_A.D._-_Gameplay-Test_15052019_Full-HD.webm) | PantheraLeo1359531 | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | 100.02–116.02 |

### README recordings

The clips in `docs/readme_assets/task-*.webp` and `case-*.webp` are screen recordings of the tasks.
The games, fonts and photographs they show stay under their own licences, as listed on this page.

### Other photographs

The photographs in `rt_campfinch_fernbar_cue_split_a/environment/assets/*.webp` and
`rt_wrenfield_two_camp_openings_a/environment/images/*.jpg` are not covered by this repository's
licence.
