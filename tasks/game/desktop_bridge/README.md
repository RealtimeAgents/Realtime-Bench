# Desktop games: the server of page and game

Plays an adopted desktop game (a native Linux program, not a web page) in a page. The game keeps its real name, and each task's goal is the game's own. Four games use it: Pingus 0.7.6, Quadrapassel 51.1 (GTK 4), GNOME Nibbles 4.2.2 and Frozen Bubble 2.212.

| Path | What |
| --- | --- |
| `serve.py` | What a task's `serve` starts in the game's image: the page and the bridge at one address |
| `bridge.py` | The bridge: the game behind an HTTP interface, stepped by the page |
| `stepclock/stepclock_sdl12.c` | The step clock loaded into an SDL 1.2 game (Pingus, Frozen Bubble) |
| `stepclock/stepclock_glib.c` | The step clock loaded into a GLib/GTK game on X11 (Quadrapassel, GNOME Nibbles) |
| `profiles/<game>/profile.py` | What the bridge needs of each game: command line, setup to the start of play, allowed input, result reader |
| `image/<game>.def` | Each game's image: the game (pinned Debian packages), Xvfb, python3, the server, the game's profile and its compiled step clock. tide builds it, also on a Mac |
| `page/bridge_client.js` | The page side: frames, input, the clock. Each task has a copy in `environment/` |

## A task

Its `environment/` holds the page (`index.html`, `game_api.js`, `game_config.js`, `bridge_client.js`), which shows the frames the bridge sends and forwards the player's input; it contains no part of the game. Its `desktop.yaml` names the image, the game and the level:

```yaml
serve:
  image: ../../desktop_bridge/image/pingus.def
  command: [python3, /opt/desktop-bridge/serve.py, pingus, jungle1]
  begin: /begin
```

`../grade.py` judges all five by the game's own count, which the server tells tide alone.

## How an episode runs

1. tide starts the image beside the machine with the browser (`tide/tasks/serve.py`), and in it `serve.py`.
2. `POST /begin` starts the game on the task's level and runs the profile's setup to the start of play. There it stands: the page shows it, and its steps move nothing and bring no input until `POST /start`, when the player has got the sentence.
3. Each animation frame of the page posts the page time since its previous frame (`POST /step`); the bridge grants the game exactly that time, frame by frame, and answers the tiles that changed. When a step covers several frames of the game, only the last one's pixels are read.

A page that is loaded again goes on with the game where it stands (`POST /resume`); only `/begin` begins a new one. A second page takes the game over, and the first one is then broken.

### When the connection breaks

The page numbers its steps and sends one at a time. When a step gets no answer (no connection, a gateway's error, a time-out), the page cannot know whether the bridge ran it, so it sends the same step again under the same number until the answer comes. The bridge runs each number once and gives a number that comes again the answer it gave before: neither time nor a key press is lost or doubled. The first request of a step is synchronous as always; the repeats are not, so that each can be given up after 10 s and the page lives meanwhile. A browser gives a synchronous request no time limit: while a first request hangs, the page stands, and only the bridge can say so.

- **The time of an interruption is not given to the game.** It stands still and goes on from there. Otherwise it would leap ahead by all that time in one step, past a player who saw a still picture and whose keys did not arrive. An answer more than 3 s late counts the same. A page that was hidden is no interruption: its next frame carries all the time that passed, as before.
- **After 30 s the episode is broken**, which is no failure of the player. That is long enough for a Wi-Fi, a tunnel or a proxy to come back, and little beside the two or three minutes of a game, as a still picture is time to think.
- **Who says so.** The bridge's `GET /state` has `stood_still_ms` (in all) and `broken` (the reason, or null), also while the page cannot be reached; `gameAPI.getState()` has the same as `stood_still_s` and `broken`. From the bridge a page that was closed or hidden looks like a lost connection. The grade sees the browser and tells them apart: an episode whose page is there and in front is broken and does not count, any other is lost.

`tests/test_connection.py` breaks real games in each of these ways.

### Who may ask what

The page needs its files, `/resume` and `/step`. `/begin`, `/start`, `/state`, `/reset` and `/frame.ppm` answer only a request with `Authorization: Bearer $TIDE_KEY`. `/step` cannot be closed to a program beside the browser that imitates the page, but the page's own next step no longer fits then, and the page says so.

### The clock

The step clock takes the game's clock away. For an SDL 1.2 game it replaces `SDL_GetTicks` with a virtual clock, makes `SDL_Delay` return at once, and at every frame boundary sends the frame's pixels to the bridge and blocks until the bridge grants the next frame: some input events, then the new clock value. Input is injected at `SDL_PollEvent`; the X server's own input is dropped. For a GLib/GTK game `stepclock_glib.c` does the same at GLib's main loop (a virtual `clock_gettime`, input through XTest, the game's labels and named GObject signals reported with each frame).

So the game follows the page's time, and a page that stands is a game that stands.

- Game clock = the page's time since the first frame after the start, rounded to the millisecond at every frame (the rounding does not accumulate).
- Game frames fall on the page's 60 Hz frame grid. Input sent while the page is paused reaches the game at the next frame.
- Starting the game and reaching the level is not part of the episode.

## Licences

The step clocks (`stepclock/*.c`) are loaded into the game's process, so they are GPL-2.0-or-later: that combines with Frozen Bubble (GPL-2.0-only) and with the GPL-3.0-or-later games. `profiles/pingus/controller.scm` is derived from Pingus and keeps Pingus's GPL-3.0-or-later. The bridge, the other profile files and the page files run apart from the game (a socket, HTTP) and are MIT, like the repository. Each game is installed in its image from Debian under its own licence (the image's labels and `/opt/desktop-bridge/packages.txt` record the versions). Apart from `controller.scm`, no game file is copied into this repository or into a task package. See `../../../THIRD_PARTY_NOTICES.md`.
