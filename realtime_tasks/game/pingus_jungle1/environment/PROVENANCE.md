# Pingus provenance

- Game: Pingus 0.7.6, pingus 0.7.6-6+b1, pingus-data 0.7.6-6 (Debian trixie). Upstream source: <https://github.com/Pingus/pingus/tree/v0.7.6>.
- Licence: GPL-3.0-or-later (the upstream source headers and COPYING; Debian's copyright file still
  says GPL-2.0-or-later). The game and its data are not copied into this package: they are in the
  bridge's image, installed from Debian (realtime/games/pingus/pingus.def).
- Level: `jungle1` (The jungle / have fun part one), unchanged from pingus-data.
- Local files: `index.html`, `game_api.js`, `game_config.js` and `bridge_client.js` are benchmark
  integration files. They show the frames the desktop bridge sends, forward the player's input and
  report the level's result; they contain no part of Pingus.
- The step clock loaded into the game (stepclock_sdl12.so) and the bridge are this project's,
  GPL-3.0-or-later.
