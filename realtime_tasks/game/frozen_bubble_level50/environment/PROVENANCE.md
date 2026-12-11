# Frozen Bubble provenance

- Game: Frozen Bubble 2.212, frozen-bubble 2.212-13+b1 (Debian trixie, snapshot 2026-12-09). Upstream source: <https://metacpan.org/release/KTHAKORE/Games-FrozenBubble-2.212>.
- Licence: GPL-2.0-only (the upstream COPYING and Debian's copyright file). The game, its
  levels and its images are not copied into this package: they are in the bridge's image,
  installed from Debian (realtime/games/frozen_bubble/frozen_bubble.def).
- Game settings: solo level 50 of the game's own level set, sound off; Frozen
  Bubble's own --level and --no-sound options, nothing changed in the game.
- Local files: `index.html`, `game_api.js`, `game_config.js` and `bridge_client.js` are benchmark
  integration files. They show the frames the desktop bridge sends, forward the player's keys and
  report the game's result; they contain no part of Frozen Bubble.
- The step clock loaded into the game (stepclock_sdl12.so) and the bridge are this project's,
  GPL-3.0-or-later.
