"""serve.py GAME LEVEL: the page of one game and the game behind it (bridge.py), at one address, for
tide. It runs in the game's image, in the folder that has the page.

The game stands at its first moment until tide says /start, and takes nothing from the page till then.
tide alone may /begin, /start and ask /state: they need $TIDE_KEY, as all that bridge.py keeps from the
page does. The page sends its steps and, loaded again, goes on with the game.

The seed of /begin is not used: every level brings its own.
"""

import mimetypes
import os
import subprocess
import sys
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

import bridge

HERE, PAGE, WORK = Path(__file__).parent, Path.cwd(), Path("/tmp/bridge-work")
PORT = int(os.environ["TIDE_PORT"])
bridge.HARNESS_KEY = os.environ["TIDE_KEY"]


class Episode(bridge.Episode):
    started = False

    def step(self, dt_ms, events, have):
        return super().step(dt_ms, events, have) if self.started else super().step(0, (), have)

    def resume(self, level):  # whichever the page names: there is this one alone
        return super().resume(self.level)


def main(game, level):
    WORK.mkdir(exist_ok=True)
    profile = bridge.load_profile(HERE / "profiles" / game / "profile.py")
    # Containers of one computer share the names of its X displays; the port is this one's alone.
    width, height = profile.SCREEN
    screen = ["Xvfb", f":{PORT}", "-screen", "0", f"{width}x{height}x24", "-nolisten", "tcp"]
    subprocess.Popen(screen, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    while not Path(f"/tmp/.X11-unix/X{PORT}").exists():
        time.sleep(0.05)
    episode = Episode(profile, WORK, f":{PORT}")

    class Handler(bridge.make_handler(episode)):
        def do_GET(self):
            file = PAGE / self.path.partition("?")[0].lstrip("/")
            if file.is_file() and file.resolve().is_relative_to(PAGE):
                return self._send(200, file.read_bytes(), mimetypes.guess_type(file.name)[0])
            return super().do_GET()

        def do_POST(self):
            if self.path not in ("/begin", "/start") or not self._harness():
                return super().do_POST()
            self._body()
            with episode.lock:
                if self.path == "/begin":
                    episode.reset(level)
                else:
                    episode.started = True
            # ?bridge=/ : the page finds the game where it came from itself.
            return self._send(200, {"path": "/index.html?bridge=/"})

    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()


main(*sys.argv[1:])
