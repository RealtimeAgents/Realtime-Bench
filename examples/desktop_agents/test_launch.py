"""The launcher against a stand-in site and a stand-in agent: python3 -m unittest test_launch.py"""

import contextlib
import io
import json
import sys
import tempfile
import threading
import time
import unittest
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer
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
    def go(self, script, agent, polls=None, **more):
        """Play `script`: (state, number, seconds) in turn. Returns the exit code, what was said, and the run folder."""
        begun, self.sent = [], []
        sent = self.sent

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                sent.append((self.path, json.loads(body)))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"{}")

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
            **more,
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

    WRITES = """import json, os, sys, time
with open(os.environ["U"], "w") as f:
    print("noise", file=f)
    print(json.dumps({"model": "m", "usage": {"input_tokens": 100, "output_tokens": 7, "cost": 0.5}}), file=f)
time.sleep(60)"""

    def test_the_usage_of_each_task_goes_to_the_site(self):
        script = [("ready", 1, 0.3), ("playing", 1, 0.6), ("waiting", 2, 0.2), ("ready", 2, 0.3),
                  ("playing", 2, 0.6), ("finished", None, 9)]  # fmt: skip
        code, said, _ = self.go(
            script, self.WRITES, usage_file="{run_dir}/u", env={"U": "{run_dir}/u"}
        )
        self.assertEqual(code, 0, said)
        used = {"calls": 1, "uncounted": 0, "input": 100, "cached": 0, "output": 7, "reasoning": 0,
                "cost": 0.5, "models": ["m"]}  # fmt: skip
        self.assertEqual(
            [b for _, b in self.sent], [{"task": t, "usage": used} for t in ("t1", "t2")]
        )
        self.assertTrue(all(path.endswith("/usage") for path, _ in self.sent))
        self.assertIn(
            "all tasks used 200 input and 14 output tokens in 2 model calls, $1.0000", said
        )

    def test_a_task_given_again_starts_from_nothing_and_one_not_started_adds_up(self):
        again = [("ready", 1, 0.3), ("playing", 1, 0.6), ("waiting", 1, 0.2), ("ready", 1, 0.3),
                 ("playing", 1, 0.6), ("finished", None, 9)]  # fmt: skip
        settings = {"usage_file": "{run_dir}/u", "env": {"U": "{run_dir}/u"}}
        code, said, _ = self.go(again, self.WRITES, **settings)
        self.assertEqual((code, [b["usage"]["calls"] for _, b in self.sent]), (0, [1, 1]), said)
        ends = self.WRITES.replace("time.sleep(60)", "")
        self.go([("ready", 1, 60)], ends, **settings)
        self.assertEqual([b["usage"]["calls"] for _, b in self.sent], [1, 2, 3])

    def test_without_usage_settings_nothing_is_sent(self):
        self.go([("ready", 1, 0.3), ("playing", 1, 0.3), ("finished", None, 9)], self.STAYS)
        self.assertEqual(self.sent, [])


def sse(*events):
    return (
        b"".join(b"data: " + json.dumps(e).encode() + b"\n\n" for e in events) + b"data: [DONE]\n\n"
    )


class Metering(unittest.TestCase):
    """The meter between an agent and a stand-in for the model's API."""

    def setUp(self):
        self.seen, self.answer, self.gate = [], (200, "application/json", b"{}"), threading.Event()
        self.gate.set()
        test = self

        class Api(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                test.seen.append((self.path, dict(self.headers), body, self.client_address))
                status, kind, data = test.answer
                self.send_response(status)
                self.send_header("Content-Type", kind)
                if "stream" not in kind:
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
                self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()
                half = len(data) // 2
                for part in (data[:half], data[half:]):
                    self.wfile.write(b"%x\r\n%b\r\n" % (len(part), part))
                    self.wfile.flush()
                    test.gate.wait(5)
                self.wfile.write(b"0\r\n\r\n")

            do_GET = do_POST

        api = ThreadingHTTPServer(("127.0.0.1", 0), Api)
        api.daemon_threads = True
        threading.Thread(target=api.serve_forever, daemon=True).start()
        self.addCleanup(api.server_close)
        self.addCleanup(api.shutdown)
        self.meter = launch.Meter({"BASE": f"http://127.0.0.1:{api.server_port}/api/v1/"})
        self.addCleanup(self.meter.close)
        self.port = self.meter.server.server_port

    def call(self, path="/chat/completions", method="POST", headers=None, connection=None):
        if connection is None:
            connection = HTTPConnection("127.0.0.1", self.port, timeout=5)
            self.addCleanup(connection.close)
        connection.request(method, "/BASE" + path, b'{"secret": "prompt"}', headers or {})
        answer = connection.getresponse()
        return answer.status, answer.read()

    def used(self, answer, path="/chat/completions", kind="application/json"):
        self.meter.usage = launch.Usage()
        data = answer if isinstance(answer, bytes) else json.dumps(answer).encode()
        self.answer = (200, kind, data)
        self.assertEqual(self.call(path), (200, data))
        self.meter.usage.settle()
        told = self.meter.usage.report()
        return [
            told[k]
            for k in ("calls", "uncounted", "input", "cached", "output", "reasoning", "cost")
        ]

    def test_the_usage_of_each_provider_in_the_same_words(self):
        stream = "text/event-stream"
        chat = {"model": "a/b", "usage": {"prompt_tokens": 90, "completion_tokens": 9, "cost": 0.01,
                "prompt_tokens_details": {"cached_tokens": 40}, "completion_tokens_details": {"reasoning_tokens": 5}}}  # fmt: skip
        self.assertEqual(self.used(chat), [1, 0, 90, 40, 9, 5, 0.01])
        self.assertEqual(
            self.used(sse({"choices": []}, chat), kind=stream), [1, 0, 90, 40, 9, 5, 0.01]
        )
        done = {"type": "response.completed", "response": {"model": "m", "usage": {"input_tokens": 80, "output_tokens": 8,
                "input_tokens_details": {"cached_tokens": 30}, "output_tokens_details": {"reasoning_tokens": 2}}}}  # fmt: skip
        self.assertEqual(self.used(sse(done), "/responses", stream), [1, 0, 80, 30, 8, 2, None])
        # Anthropic: the cache is beside the input, and the output's count grows.
        start = {"message": {"model": "c", "usage": {"input_tokens": 10, "cache_read_input_tokens": 60,
                 "cache_creation_input_tokens": 5, "output_tokens": 1}}}  # fmt: skip
        parts = sse(start, {"usage": {"output_tokens": 4}}, {"usage": {"output_tokens": 12}})
        self.assertEqual(self.used(parts, "/messages", stream), [1, 0, 75, 60, 12, 0, None])
        gemini = {
            "modelVersion": "g",
            "usageMetadata": {
                "promptTokenCount": 70,
                "candidatesTokenCount": 6,
                "thoughtsTokenCount": 3,
            },
        }
        self.assertEqual(
            self.used([gemini, gemini], "/models/g:streamGenerateContent?key=K"),
            [1, 0, 70, 0, 9, 3, None],
        )

    def test_the_call_goes_on_as_it_was_and_only_counts_are_kept(self):
        self.answer = (200, "application/json", b'{"model": "m", "usage": {"prompt_tokens": 1}}')
        connection = HTTPConnection("127.0.0.1", self.port, timeout=5)
        for _ in range(2):
            self.call(
                "/chat/completions?x=1",
                headers={"Authorization": "Bearer KEY"},
                connection=connection,
            )
        path, headers, body, _ = self.seen[0]
        self.assertEqual(
            (path, headers["Authorization"], body),
            ("/api/v1/chat/completions?x=1", "Bearer KEY", b'{"secret": "prompt"}'),
        )
        self.assertEqual(
            self.seen[0][3], self.seen[1][3]
        )  # one connection for both: no new handshake for each call
        told = json.dumps(self.meter.usage.report())
        self.assertNotIn("KEY", told)
        self.assertNotIn("secret", told)

    def test_a_stream_arrives_as_it_is_written(self):
        self.gate.clear()
        self.answer = (200, "text/event-stream", sse({"a": 1}, {"usage": {"prompt_tokens": 5}}))
        connection = HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request("POST", "/BASE/chat/completions", b"{}")
        self.assertTrue(connection.getresponse().read1(10))  # the API has not finished
        connection.close()  # stopped in the middle: what the call used still counts
        self.gate.set()
        self.meter.usage.settle()
        self.assertEqual(self.meter.usage.report()["input"], 5)

    def test_what_gives_no_count_is_said(self):
        self.assertEqual(self.used({"choices": []})[:3], [1, 1, 0])
        self.assertEqual(self.used({"data": []}, "/models")[:2], [0, 0])  # not a model's answer
        self.answer = (429, "application/json", b'{"error": 1}')
        self.assertEqual(self.call()[0], 429)
        self.assertEqual(
            self.call(headers={"Connection": "Upgrade", "Upgrade": "websocket"})[0], 501
        )

    def test_an_address_in_the_command_and_mistakes_in_the_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = "import os, sys; print(sys.argv[1] == os.environ['BASE_URL'], sys.argv[1])"
            config = {
                "command": [sys.executable, "-c", script, "{BASE_URL}", "{prompt}"],
                "usage_proxy": {"BASE_URL": "https://x.org/v1"},
            }
            agent = launch.Agent(config, told("ready", 1)["task"], Path(tmp) / "a")
            agent.process.wait(10)
            self.assertIn("True http://127.0.0.1:", agent.log.read_text())
            self.assertEqual(agent.used()["calls"], 0)
            for bad in ('A = "x.org"', '"A B" = "https://x.org"', "A = 1"):
                (Path(tmp) / "a.toml").write_text(
                    f'command = ["x", "{{prompt}}"]\n[usage_proxy]\n{bad}'
                )
                with self.assertRaises(SystemExit):
                    launch.read_config(Path(tmp) / "a.toml")


if __name__ == "__main__":
    unittest.main()
