# Quadrapassel provenance

- Game: Quadrapassel 51.1, quadrapassel 1:51.1-1 (Debian forky, snapshot 2026-12-09). Upstream source: <https://gitlab.gnome.org/GNOME/quadrapassel/-/tree/51.1>.
- Licence: GPL-3.0-or-later (the upstream COPYING and source headers). The game is not copied into
  this package: it is in the bridge's image, installed from Debian
  (realtime/games/quadrapassel/quadrapassel.def).
- Game settings: difficulty 5, fixed seed 7, difficult blocks
  off; Quadrapassel's own settings, nothing changed in the game.
- Local files: `index.html`, `game_api.js`, `game_config.js` and `bridge_client.js` are benchmark
  integration files. They show the frames the desktop bridge sends, forward the player's keys and
  report the game's result; they contain no part of Quadrapassel.
- The step clock loaded into the game (stepclock_glib.so) and the bridge are this project's,
  GPL-3.0-or-later.
