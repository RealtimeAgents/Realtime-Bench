"""The launcher against a stand-in site and a stand-in agent: python3 -m unittest test_launch.py"""

import base64
import contextlib
import hashlib
import io
import json
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qsl, urlsplit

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
        begun, self.sent, self.arrived = [], [], []
        self.site_has = getattr(self, "site_has", {})
        test, sent, site_has = self, self.sent, self.site_has

        def state_now():
            left = time.monotonic() - begun[0]
            for state, number, seconds in script:
                if left < seconds:
                    break
                left -= seconds
            return state, number

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                if "/trajectory/" not in self.path:
                    sent.append((self.path, json.loads(body)))
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b"{}")
                    return
                url = urlsplit(self.path)
                name, query = url.path.rpartition("/")[2], dict(parse_qsl(url.query))
                have = site_has.setdefault(name, bytearray())
                follows = len(have) == int(query["offset"])
                if follows:
                    have += body
                if len(have) == int(query["size"]):
                    test.assertEqual(hashlib.sha256(have).hexdigest(), query["sha256"])
                test.arrived.append((state_now()[0], name, follows))
                self.send_response(200 if follows else 409)
                self.end_headers()
                self.wfile.write(json.dumps({"have": len(have)}).encode())

            def do_GET(self):
                if "/watch/" in self.path:
                    begun.append(time.monotonic())
                left = time.monotonic() - begun[0]
                state, number = script[-1][:2]
                for state, number, seconds in script:
                    if left < seconds:
                        break
                    left -= seconds
                code = (
                    502
                    if state == "broken"
                    else 200
                    if "/watch/" not in self.path
                    or self.headers["Authorization"] == f"Bearer {KEY}"
                    else 404
                )
                self.send_response(code)
                self.end_headers()
                answer = json.dumps(told(state, number)).encode()
                if "/result/" in self.path:
                    plays = [("t1", "ended", "p1"), ("t2", "running", "p2")]
                    tasks = [{"task": t, "state": s, "play": {"id": p, "has": ["events"]}} for t, s, p in plays]  # fmt: skip
                    answer = json.dumps({"tasks": tasks}).encode()
                elif "/review-files/plays/p1/" in self.path:
                    answer = b'{"t": 0.0, "type": "click", "on": "Buy"}\n{"t": 99, "type": "key"}\n'
                self.wfile.write(answer)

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

    def kept(self, folder):
        return [json.loads(x) for x in (Path(folder) / "trajectory.jsonl").read_text().splitlines()]

    def test_a_trajectory_holds_each_message_and_picture_once_and_no_key(self):
        picture = b"\x89PNG" + bytes(2000)
        code = base64.b64encode(picture).decode()
        shots = [
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{code}"}},
            {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": code}},
        ]  # fmt: skip
        talk = [{"role": "user", "content": [shot]} for shot in shots]
        with tempfile.TemporaryDirectory() as tmp:
            self.meter.trajectory = launch.Trajectory(Path(tmp))
            self.answer = (
                200,
                "application/json",
                b'{"choices": [{"message": {"content": "KEY-12345678"}}]}',
            )
            for n in (1, 2):
                body = json.dumps(
                    {"model": "m", "messages": talk[:n], "tools": ["t" * 2000]}
                ).encode()
                connection = HTTPConnection("127.0.0.1", self.port, timeout=5)
                self.addCleanup(connection.close)
                headers = {"Authorization": "Bearer KEY-12345678"}
                connection.request(
                    "POST", "/BASE/chat/completions?key=OTHER-87654321", body, headers
                )
                self.assertEqual(json.loads(connection.getresponse().read())["choices"][0]["message"],
                                 {"content": "KEY-12345678"})  # fmt: skip
            self.assertEqual(self.seen[1][2], body)  # what goes on to the API is untouched
            self.meter.usage.settle()
            self.meter.trajectory.close()
            one, two = self.kept(tmp)
            text = (Path(tmp) / "trajectory.jsonl").read_text()
            self.assertNotIn("KEY-12345678", text)
            self.assertNotIn("OTHER-87654321", text)
            self.assertEqual((len(one["saw"]), two["saw"]), (1, []))
            self.assertEqual((Path(tmp) / one["saw"][0]).read_bytes(), picture)
            self.assertEqual(one["request"]["messages"], {"parts": [[1, 1]]})
            self.assertEqual(one["request"]["tools"], two["request"]["tools"])
            self.assertEqual(two["request"]["messages"], {"parts": [[1, 1], [3, 3]]})
            self.assertEqual((list(one["new_parts"]), list(two["new_parts"])), (["1", "2"], ["3"]))
            self.assertEqual((one["status"], one["complete"]), (200, True))
            self.assertLessEqual(one["sent"], one["first_byte"])

    def test_failed_and_cut_calls_are_in_the_trajectory(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.meter.trajectory = kept = launch.Trajectory(Path(tmp))
            self.answer = (429, "application/json", b'{"error": "slow down"}')
            self.call()
            self.meter.usage.settle()
            self.gate.clear()
            self.answer = (200, "text/event-stream", sse({"choices": [{"index": 0, "delta": {"content": "Hel"}}]}, {"a": "b" * 200}))  # fmt: skip
            connection = HTTPConnection("127.0.0.1", self.port, timeout=5)
            connection.request("POST", "/BASE/chat/completions", b"{}")
            connection.getresponse().read1(10)
            kept.close()  # the task is over while the model still answers
            self.gate.set()
            connection.close()
            failed, cut = self.kept(tmp)
            self.assertEqual((failed["status"], failed["answer"]), (429, {"error": "slow down"}))
            self.assertEqual(kept.failed, {"HTTP 429": 1})
            self.assertEqual((cut["status"], cut["complete"]), (200, False))
            self.assertEqual(cut["answer"]["choices"][0]["message"]["content"], "Hel")

    def test_a_streamed_answer_becomes_one(self):
        def piece(**delta):
            return {"id": "x", "choices": [{"index": 0, "delta": delta}]}

        def call(text, **more):
            return {"index": 0, **more, "function": {"arguments": text}}

        chat = launch.answer_of([
            piece(role="assistant", content="Cl"), piece(role="assistant", content="ick"),
            piece(tool_calls=[call('{"x"', id="c", type="function")]), piece(tool_calls=[call(": 1}")]),
        ])  # fmt: skip
        message = chat["choices"][0]["message"]
        self.assertEqual((message["role"], message["content"]), ("assistant", "Click"))
        self.assertEqual(message["tool_calls"], [call('{"x": 1}', id="c", type="function")])
        claude = launch.answer_of([
            {"type": "message_start", "message": {"content": [], "usage": {"input_tokens": 3}}},
            {"type": "content_block_start", "index": 0, "content_block": {"type": "tool_use", "name": "click", "input": {}}},
            {"type": "content_block_delta", "index": 0, "delta": {"type": "input_json_delta", "partial_json": '{"x"'}},
            {"type": "content_block_delta", "index": 0, "delta": {"type": "input_json_delta", "partial_json": ": 1}"}},
            {"type": "message_delta", "delta": {"stop_reason": "tool_use"}, "usage": {"output_tokens": 9}},
        ])  # fmt: skip
        self.assertEqual(claude["content"][0]["input_json"], '{"x": 1}')
        self.assertEqual(claude["usage"], {"input_tokens": 3, "output_tokens": 9})
        done = launch.answer_of([{"type": "response.output_text.delta", "delta": "a"}, {"type": "response.completed", "response": {"output": [1]}}])  # fmt: skip
        self.assertEqual(done, {"output": [1]})
        part = {"candidates": [{"content": {"parts": [{"text": "a"}]}}]}
        parts = launch.answer_of([part, part])["candidates"][0]["content"]["parts"]
        self.assertEqual(parts, [{"text": "a"}, {"text": "a"}])
        self.assertIsNone(launch.answer_of([{"type": "content_block_delta", "index": 0}]))


class Timeline(unittest.TestCase):
    go = Launch.go

    ASKS = """import json, os, sys, time, urllib.request
time.sleep(0.5)
urllib.request.urlopen(os.environ["BASE"] + "/chat/completions", b'{"messages": [{"role": "user"}]}').read()
time.sleep(60)"""

    def api(self):
        class Api(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(
                    b'{"choices": [{"message": {"content": "hi"}}], "usage": {"prompt_tokens": 1}}'
                )

        api = ThreadingHTTPServer(("127.0.0.1", 0), Api)
        threading.Thread(target=api.serve_forever, daemon=True).start()
        self.addCleanup(api.server_close)
        self.addCleanup(api.shutdown)
        return {"BASE": f"http://127.0.0.1:{api.server_port}"}

    def test_calls_and_clicks_are_in_one_order(self):
        script = [("ready", 1, 0.3), ("playing", 1, 1.2), ("finished", None, 9)]
        code, said, folder = self.go(script, self.ASKS, usage_proxy=self.api())
        self.assertEqual(code, 0, said)
        rows = [
            json.loads(x) for x in (folder / "01-t1" / "timeline.jsonl").read_text().splitlines()
        ]
        self.assertEqual([r["from"] for r in rows], ["launcher", "page", "model", "page"], said)
        self.assertEqual((rows[1]["on"], rows[2]["answer"]), ("Buy", {"content": "hi"}))
        self.assertLess(rows[0]["started_error_s"], 0.2)
        self.assertLessEqual(abs(rows[0]["site_clock_ahead_s"]), 0.6)
        with zipfile.ZipFile(io.BytesIO(self.site_has["01-t1"])) as sent:
            self.assertEqual(sent.namelist(), ["prompt.txt", "trajectory.jsonl", "timeline.jsonl"])
            self.assertEqual(
                sent.read("timeline.jsonl"), (folder / "01-t1" / "timeline.jsonl").read_bytes()
            )
        self.assertFalse((folder / "01-t1" / "trajectory.zip").exists())

    def test_each_task_is_sent_after_it_and_never_while_one_is_played(self):
        script = [
            ("ready", 1, 0.3),
            ("playing", 1, 1),
            ("waiting", 2, 0.5),
            ("ready", 2, 0.5),
            ("playing", 2, 1),
            ("finished", None, 9),
        ]
        self.site_has = {"01-t1": bytearray()}
        with mock.patch.object(launch, "PIECE", 100):
            code, said, _ = self.go(script, self.ASKS, usage_proxy=self.api())
        self.assertEqual(code, 0, said)
        self.assertEqual(sorted(self.site_has), ["01-t1", "02-t2"])
        self.assertNotIn("playing", {state for state, _, _ in self.arrived})
        self.assertEqual({n for s, n, _ in self.arrived if s in ("waiting", "ready")}, {"01-t1"})
        self.assertGreater(len(self.arrived), 4)

    def test_what_did_not_fit_between_two_tasks_goes_later(self):
        script = [
            ("ready", 1, 0.3),
            ("playing", 1, 1),
            ("ready", 2, 0.5),
            ("playing", 2, 1),
            ("finished", None, 9),
        ]
        with mock.patch.object(launch, "SEND_S", -1):
            code, said, _ = self.go(script, self.ASKS, usage_proxy=self.api())
        self.assertEqual((code, {s for s, _, _ in self.arrived}), (0, {"finished"}), said)
        self.assertEqual(sorted(self.site_has), ["01-t1", "02-t2"])

    def test_a_cut_upload_goes_on_where_it_stopped(self):
        class Halting:
            clock, have, offsets = launch.Clock(), 0, []

            def send(self, name, mark, size, offset, piece):
                self.offsets.append(offset)
                if len(self.offsets) == 2:
                    raise launch.error.URLError("gone")
                self.have = offset + len(piece)
                return self.have

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(launch, "PIECE", 100):
            (Path(tmp) / "trajectory.jsonl").write_bytes(bytes(range(256)) * 2)
            kept = launch.Trajectories(site := Halting(), {})
            kept.unsent.append(Path(tmp))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertFalse(kept.send())
                self.assertTrue(kept.send())
            self.assertEqual(site.offsets[:3], [0, 100, 100])
            self.assertFalse(kept.waiting())

    def test_a_trajectory_stays_here_when_the_agents_file_says_so(self):
        script = [("ready", 1, 0.3), ("playing", 1, 1), ("finished", None, 9)]
        proxy = self.api()
        code, said, folder = self.go(script, self.ASKS, usage_proxy=proxy, trajectory="local")
        self.assertTrue((folder / "01-t1" / "timeline.jsonl").exists(), said)
        self.assertEqual((code, self.arrived), (0, []))
        code, said, folder = self.go(script, self.ASKS, usage_proxy=proxy, trajectory=False)
        self.assertEqual(
            {p.name for p in (folder / "01-t1").iterdir()}, {"prompt.txt", "output.log"}
        )
        self.assertEqual((code, self.arrived), (0, []))


if __name__ == "__main__":
    unittest.main()
