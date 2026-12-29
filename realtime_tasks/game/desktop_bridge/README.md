# Desktop games: the `desktop_game` adapter and the desktop bridge

Plays an adopted desktop game (a native Linux program, not a web page) in Realtime-Bench's browser harness. The game keeps its real name, and each task's goal is the game's own. Four games use it: Pingus 0.7.6, Quadrapassel 51.1 (GTK 4), GNOME Nibbles 4.2.2 and Frozen Bubble 2.212.

| Path | What |
| --- | --- |
| `adapter.py` | The `desktop_game` task adapter (entry point in `pyproject.toml`) |
| `bridge.py` | The bridge server, run in the game's image |
| `stepclock/stepclock_sdl12.c` | The step clock loaded into an SDL 1.2 game (Pingus, Frozen Bubble) |
| `stepclock/stepclock_glib.c` | The step clock loaded into a GLib/GTK game on X11 (Quadrapassel, GNOME Nibbles) |
| `profiles/<game>/profile.py` | What the bridge needs of each game: command line, setup to the start of play, allowed input, result reader |
| `image/<game>.def` | Each game's image: the game (pinned Debian packages), Xvfb, python3, the bridge, its profile and its compiled step clock. `tide setup` builds it |
| `page/bridge_client.js` | The page side: frames, input, the clock. Each packed task carries a copy in `environment/` |

## A task

A desktop game task is a game package, `realtime_tasks/game/<task id>/`, like any game. Its `task.toml` differs in three lines:

```toml
[metadata]
desktop_game = "pingus"          # one of adapter.GAMES
bridge_base_port = 9600          # that game's bridge port (adapter.GAMES)

[metadata.tide]
adapter = "desktop_game"
```

The page (`environment/`: `index.html`, `game_api.js`, `game_config.js`, `bridge_client.js`) shows the frames the bridge sends and forwards the player's input; it contains no part of the game. The score is read through `window.gameAPI` and judged by `tests/evaluation.py`, as for every game.

## How a trial runs

1. `provision` starts the game's image as the lane's task container (`TIDE_TASK_CONTAINER`, which tide stops after the trial) and the bridge in it, on the game's bridge port plus the lane's offset (`isolated_task_port`), with its own Xvfb on display `:<bridge port>` (a lane's sandbox takes 99 + lane). It waits for `GET /health`.
2. Then the page is served and opened in Chrome as for any game (`game/adapter.py`). The page derives the bridge's port from its own, so both carry the same lane offset.
3. `POST /reset` restarts the game on the task's level and runs the profile's setup to the start of play; the bridge holds the game there.
4. Each animation frame of the page posts the page time since its previous frame (`POST /step`); the bridge grants the game exactly that time, frame by frame, and answers the tiles that changed.

### The clock

The desktop games run on the wall clock only for now: the adapter declares that their world cannot be paused and advanced, so tide refuses a world tempo, the token clock and the pause clock before the episode. What follows is how the bridge keeps the page's clock.

The step clock takes the game's clock away. For an SDL 1.2 game it replaces `SDL_GetTicks` with a virtual clock, makes `SDL_Delay` return at once, and at every frame boundary sends the frame's pixels to the bridge and blocks until the bridge grants the next frame: some input events, then the new clock value. Input is injected at `SDL_PollEvent`; the X server's own input is dropped. For a GLib/GTK game `stepclock_glib.c` does the same at GLib's main loop (a virtual `clock_gettime`, input through XTest, the game's labels and named GObject signals reported with each frame).

So under tide's token clock the game advances only inside the harness's advance and by the same amount, and a paused page is a paused game. On the wall clock the page's frames are native and the game follows real time.

- Game clock = the page's virtual time since the first frame of the token clock, rounded to the millisecond at every frame (the rounding does not accumulate).
- Game frames fall on the page's 60 Hz frame grid. Input sent while the page is paused reaches the game at the next frame.
- The reset (start the game, reach the level) is not part of the episode.
- On the token clock a game second costs about two wall seconds (software rendering, pixel transfer, Chrome's frame stepping). It does not change what the agent sees.

## Licences

The step clocks (`stepclock/*.c`) are loaded into the game's process, so they are GPL-2.0-or-later: that combines with Frozen Bubble (GPL-2.0-only) and with the GPL-3.0-or-later games. `profiles/pingus/controller.scm` is derived from Pingus and keeps Pingus's GPL-3.0-or-later. The bridge, the other profile files and the page files run apart from the game (a socket, HTTP) and are MIT, like the repository. Each game is installed in its image from Debian under its own licence (the image's labels and `/opt/desktop-bridge/packages.txt` record the versions). Apart from `controller.scm`, no game file is copied into this repository or into a task package. See `../../../THIRD_PARTY_NOTICES.md`.
