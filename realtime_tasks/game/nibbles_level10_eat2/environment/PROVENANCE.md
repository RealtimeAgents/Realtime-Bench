# GNOME Nibbles provenance

- Game: GNOME Nibbles 4.2.2, gnome-nibbles 1:4.2.2-1 (Debian trixie, snapshot 2026-12-09). Upstream source: <https://gitlab.gnome.org/GNOME/gnome-nibbles/-/tree/4.2.2>.
- Licence: GPL-3.0-or-later (the upstream COPYING and source headers). The game and its levels are
  not copied into this package: they are in the bridge's image, installed from Debian
  (realtime/games/nibbles/nibbles.def).
- Game settings: start level 10, 0 computer worms, speed 2 (the
  default), fake bonuses off; Nibbles's own settings and its --start option, nothing changed in the
  game.
- Local files: `index.html`, `game_api.js`, `game_config.js` and `bridge_client.js` are benchmark
  integration files. They show the frames the desktop bridge sends, forward the player's keys and
  report the game's result; they contain no part of GNOME Nibbles.
- The step clock loaded into the game (stepclock_glib.so) and the bridge are this project's,
  GPL-3.0-or-later.
