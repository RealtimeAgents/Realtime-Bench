"""The launcher against a stand-in site and a stand-in agent: python3 -m unittest test_launch.py"""

import contextlib
import io
import json
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

import launch

KEY = "a" * 48
GUIDE = {"rules": "Turn the worm.", "keys": ["ArrowUp", "Tab"]}


def told(state, number=None):
    task = {"id": f"t{number}", "title": f"T{number}", "instruction": f"Do {number} for $5 {{prompt_file}}",
            "guide": GUIDE if number == 2 else None}  # fmt: skip
    shown = task if state in ("ready", "playing") else None
    return {
        "id": "0" * 16,
        "agent": "X",
        "state": state,
        "number": number,
        "total": 2,
        "task": shown,
    }


class Launch(unittest.TestCase):
    def go(self, script, agent, polls=None):
        """Play `script`: (state, number, seconds) in turn. Returns the exit code, what was said, and the run folder."""
        begun = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                begun.append(time.monotonic())
                left = time.monotonic() - begun[0]
                for state, number, seconds in script:
                    if left < seconds:
                        break
                    left -= seconds
                code = (
                    502
                    if state == "broken"
                    else 200
                    if self.headers["Authorization"] == f"Bearer {KEY}"
                    else 404
                )
                self.send_response(code)
                self.end_headers()
                self.wfile.write(json.dumps(told(state, number)).encode())

        server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder, said = Path(tmp.name) / "runs", io.StringIO()
        site = launch.Site(
            f"http://127.0.0.1:{server.server_port}/arena/run/{'0' * 16}#watch={KEY}"
        )
        config = {
            "command": [sys.executable, "-c", agent, "{prompt}", "{prompt_file}"],
            "stopped_by_user": "Esc twice",
        }
        with mock.patch.object(launch, "POLL_S", 0.05), contextlib.redirect_stdout(said):
            code = launch.play(site, config, folder)
        return code, said.getvalue(), folder

    STAYS = "import sys, time\nprint(sys.argv[1] == open(sys.argv[2]).read(), flush=True)\ntime.sleep(60)"

    def test_each_task_gets_a_new_agent_with_its_instruction(self):
        script = [("waiting", 1, 0.2), ("ready", 1, 0.5), ("playing", 1, 0.6), ("waiting", 2, 0.3), ("ready", 2, 0.5),
                  ("playing", 2, 0.6), ("finished", None, 9)]  # fmt: skip
        code, said, folder = self.go(script, self.STAYS)
        self.assertEqual(code, 0, said)
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["01-t1", "02-t2"])
        first, second = ((folder / n / "prompt.txt").read_text() for n in ("01-t1", "02-t2"))
        self.assertTrue(
            first.startswith("Do 1 for $5 {prompt_file}\n\nHow to work")
        )  # its words are left alone
        self.assertIn("How to play\nTurn the worm.\nKeys: Up arrow, Tab\n", second)
        for name in ("01-t1", "02-t2"):
            self.assertIn("True", (folder / name / "output.log").read_text())

    def test_an_agent_that_ends_early_is_not_started_again_in_its_task(self):
        script = [("ready", 1, 0.1), ("playing", 1, 1), ("finished", None, 9)]
        code, said, folder = self.go(script, "import time; time.sleep(0.4)")
        self.assertEqual((code, len(list(folder.iterdir()))), (0, 1), said)

    def test_a_task_that_never_starts_is_given_up(self):
        code, said, folder = self.go([("ready", 1, 60)], "pass")
        self.assertEqual((code, len(list(folder.iterdir()))), (1, launch.TRIES), said)

    def test_a_task_going_on_already_gets_no_agent(self):
        code, said, folder = self.go([("playing", 1, 0.3), ("finished", None, 9)], self.STAYS)
        self.assertEqual((code, folder.exists()), (0, False), said)

    def test_the_users_stop_key_stops_everything(self):
        code, said, folder = self.go([("ready", 1, 0.1), ("playing", 1, 60)], "print('Esc twice')")
        self.assertEqual((code, len(list(folder.iterdir()))), (130, 1), said)

    def test_a_short_loss_of_the_site_stops_nothing(self):
        script = [("ready", 1, 0.3), ("broken", 1, 0.4), ("playing", 1, 0.3), ("finished", None, 9)]
        code, said, folder = self.go(script, self.STAYS)
        self.assertEqual((code, len(list(folder.iterdir()))), (0, 1), said)

    def test_an_agent_that_ignores_the_interrupt_is_still_stopped(self):
        with tempfile.TemporaryDirectory() as tmp:
            agent = "import signal, time; signal.signal(signal.SIGINT, signal.SIG_IGN); print(1, flush=True); time.sleep(60)"
            a = launch.Agent(
                {"command": [sys.executable, "-c", agent, "{prompt}"]},
                told("ready", 1)["task"],
                Path(tmp) / "a",
            )
            while not a.log.read_text():
                time.sleep(0.02)
            wait = a.process.wait
            with mock.patch.object(a.process, "wait", lambda _s: wait(0.5)):
                a.stop()
            self.assertFalse(a.running())

    def test_files_and_addresses_with_mistakes_are_refused(self):
        for name in ("freefall.toml", "open-skydive.toml"):
            launch.read_config(Path(__file__).parent / name)
        with tempfile.TemporaryDirectory() as tmp:
            for text in ("command = 'x'", "command = ['x']", "command = [", "name = 'x'"):
                (Path(tmp) / "a.toml").write_text(text)
                with self.assertRaises(SystemExit):
                    launch.read_config(Path(tmp) / "a.toml")
        with self.assertRaises(SystemExit):
            launch.Site(f"https://x.org/arena/run/{'0' * 16}#{KEY}")


if __name__ == "__main__":
    unittest.main()
