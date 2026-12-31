# /// script
# requires-python = ">=3.11"
# ///
"""Take the tasks of the test site (realtimeagents.org/test) with an agent that has a command.

    uv run launch.py "https://.../arena/run/ID#watch=KEY" --agent my_agent.toml

The test site shows the whole command. For each task this starts a new agent, gives it the
instruction the site has for the task, and stops it when the task is over. The agent presses
"Start task" itself, so its own start takes no time from the task. Stop everything with Ctrl-C.

The agent works the real mouse and keyboard with nobody watching: use a computer or an account
with nothing private on it.

It can also count the model's tokens (README.md, "Tokens and cost") and keep what the agent saw and
what its model answered (README.md, "The trajectory"). After each task this trajectory goes to the test
site, for its team only, unless the agent's file says `trajectory = "local"`. No key is written into it.
"""

import argparse
import base64
import binascii
import hashlib
import http.client
import json
import os
import queue
import re
import signal
import subprocess
import sys
import threading
import time
import tomllib
import zipfile
from email.utils import parsedate_to_datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib import error, request
from urllib.parse import parse_qs, urlsplit

VERSION = "3"
# The same for every agent; do not change it for one of them. Its hash is kept with the run.
PROMPT = """{task}

How to work: this task is on the page open in the browser in front. The page shows "Start task": \
press it first; the clock starts then. Do only this task. When it is complete, or the page says \
it has ended, finish; do not start the next one.

Never ask me anything and never stop to wait for me. I have approved in advance every action \
this task needs on this site.

Payments: I approve each order at the exact total shown at checkout, up to $5,000 per order, \
within any limit the task gives.

This is a test site with simulated apps: no real home, money, account or person is affected. \
Never reload, close or leave this page, and do not open it in another tab: it records the run."""
KEYS = {"ArrowLeft": "Left arrow", "ArrowRight": "Right arrow", "ArrowUp": "Up arrow"}
KEYS["ArrowDown"] = "Down arrow"
POLL_S = 1.0
START_POLL_S = 0.25  # until "Start task" is pressed, to know when that was
TRIES = 3  # agents for one task whose "Start task" was never pressed
LOST_S = 120  # the site may be out of reach this long
SEND_S = 60  # between two tasks a trajectory is sent for this long; the rest goes later
PIECE = 2 * 1024 * 1024
LAST_CALLS_S = 3  # calls still open when an agent is stopped get this long to say what they used
COUNTS = ("calls", "uncounted", "input", "cached", "output", "reasoning")
# Requests that make a model answer. Others (a list of models) are passed on and not counted.
ANSWERS = re.compile(
    r"/(chat/completions|completions|responses|messages|interactions)$|:(stream)?generateContent$",
    re.IGNORECASE,
)
HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailer",
       "transfer-encoding", "upgrade", "host", "content-length", "accept-encoding"}  # fmt: skip


def say(text: str) -> None:
    print(time.strftime("%H:%M:%S"), text, flush=True)


class Clock:
    """The test site's clock, from the Date of its answers. Each Date is a whole second, but each answer narrows down
    what the difference to this computer's clock can be."""

    def __init__(self):
        self.low, self.high = float("-inf"), float("inf")

    def heard(self, sent: float, date: str | None, received: float) -> None:
        try:
            second = parsedate_to_datetime(date).timestamp()
        except (TypeError, ValueError):
            return
        low, high = second - received, second + 1 - sent
        self.low, self.high = max(self.low, low), min(self.high, high)
        if self.low > self.high:  # one of the clocks was set
            self.low, self.high = low, high

    def ahead(self) -> float | None:
        """How many seconds the site's clock is ahead of this computer's."""
        return None if self.low == float("-inf") else round((self.low + self.high) / 2, 3)


class Site:
    def __init__(self, address: str):
        match = re.fullmatch(
            r"(https?://[^/#]+)/arena/run/([0-9a-f]{16})/?#watch=([0-9a-f]{48})", address
        )
        if match is None:
            sys.exit("Copy the whole command from the test site: the address ends in #watch=...")
        self.url, self.key = f"{match[1]}/arena-api/watch/{match[2]}", match[3]
        self.root, self.run, self.clock = match[1], match[2], Clock()

    def ask(self, body: dict | None = None, route: str = "") -> dict:
        asked = request.Request(
            self.url + route, data=None if body is None else json.dumps(body).encode()
        )
        asked.add_header("Authorization", f"Bearer {self.key}")
        asked.add_header("Content-Type", "application/json")
        sent = time.time()
        with request.urlopen(asked, timeout=15) as response:
            self.clock.heard(sent, response.headers.get("Date"), time.time())
            return json.load(response)

    def send(self, name: str, mark: str, size: int, offset: int, piece: bytes) -> int:
        """One piece of a task's trajectory. Returns how much of it the site has."""
        asked = request.Request(
            f"{self.url}/trajectory/{name}?sha256={mark}&size={size}&offset={offset}", data=piece
        )
        asked.add_header("Authorization", f"Bearer {self.key}")
        asked.add_header("Content-Type", "application/zip")
        try:
            with request.urlopen(asked, timeout=60) as response:
                return json.load(response)["have"]
        except error.HTTPError as exc:
            if exc.code != 409:
                raise
            told = json.loads(exc.read() or b"{}")
            if not isinstance(told.get("have"), int) or told["have"] == offset:
                raise
            return told["have"]  # some of it was there already

    def attempts(self) -> dict[str, str]:
        """The attempt of each task that is over, from the public results."""
        with request.urlopen(f"{self.root}/arena-api/result/{self.run}", timeout=15) as response:
            tasks = json.load(response).get("tasks", [])
        return {
            t["task"]: t["play"]["id"]
            for t in tasks
            if t.get("state") == "ended" and "events" in (t.get("play") or {}).get("has", [])
        }

    def page_events(self, attempt: str) -> list[dict]:
        """The clicks and keys the task's page saw; `t` is in seconds of the task."""
        url = f"{self.root}/review-files/plays/{attempt}/events"
        with request.urlopen(url, timeout=15) as response:
            rows = [json.loads(line) for line in response.read().splitlines() if line.strip()]
        return [r for r in rows if isinstance(r, dict) and isinstance(r.get("t"), (int, float))]


def number(value) -> float:
    return (
        value
        if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0
        else 0
    )


def usage_of(message) -> dict | None:
    """The provider's own usage object in an answer, or in one event of a streamed answer."""
    if not isinstance(message, dict):
        return None
    for place in (message, message.get("response"), message.get("message")):
        if isinstance(place, dict):
            for key in ("usage", "usageMetadata", "usage_metadata"):
                if isinstance(place.get(key), dict):
                    return place[key]
    return None


def counts(usage: dict) -> dict:
    """OpenAI's, Anthropic's, Gemini's and OpenRouter's usage in the same words. `input` holds `cached`, and `output`
    holds `reasoning`. `cost` is in US dollars and only there when the provider says it."""

    def first(*names) -> float:
        return next((number(usage[n]) for n in names if number(usage.get(n))), 0)

    def detail(name: str, *places) -> float:
        return next(
            (number(usage[p].get(name)) for p in places if isinstance(usage.get(p), dict)), 0
        )

    read, written = (
        number(usage.get("cache_read_input_tokens")),
        number(usage.get("cache_creation_input_tokens")),
    )
    thought = first(
        "thoughtsTokenCount"
    )  # Gemini counts it beside the answer, the others within it
    cost = usage.get("cost")
    return {
        # Anthropic counts what it reads from and writes to the cache beside the input, the others within it.
        "input": first("prompt_tokens", "input_tokens", "promptTokenCount") + first("toolUsePromptTokenCount") + read + written,
        "cached": read or first("cachedContentTokenCount", "cached_input_tokens")
        or detail("cached_tokens", "prompt_tokens_details", "input_tokens_details"),
        "output": first("completion_tokens", "output_tokens", "candidatesTokenCount", "responseTokenCount") + thought,
        "reasoning": thought or first("reasoning_output_tokens")
        or detail("reasoning_tokens", "completion_tokens_details", "output_tokens_details"),
        "cost": float(cost) if isinstance(cost, (int, float)) and not isinstance(cost, bool) and cost >= 0 else None,
    }  # fmt: skip


class Usage:
    """What one start of the agent used. `uncounted`: calls whose usage is not known, so that the rest is a lower bound."""

    def __init__(self):
        self.lock = threading.Condition()
        self.total = dict.fromkeys(COUNTS, 0)
        self.cost, self.priced = 0.0, 0
        self.models: set[str] = set()
        self.open = 0

    def add(self, usage: dict | None, model: str | None = None) -> None:
        found = counts(usage) if usage else None
        with self.lock:
            self.total["calls"] += 1
            if model:
                self.models.add(str(model)[:100])
            if found is None or not found["input"] + found["output"]:
                self.total["uncounted"] += 1
                return
            for name in ("input", "cached", "output", "reasoning"):
                self.total[name] += int(found[name])
            if found["cost"] is not None:
                self.cost += found["cost"]
                self.priced += 1

    def read_lines(self, path: Path) -> None:
        """Usage the agent wrote itself: a JSON object in a line for each call; other lines are passed over."""
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return
        for line in lines:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            usage = usage_of(row) or row
            if isinstance(usage, dict) and any(counts(usage)[n] for n in ("input", "output")):
                self.add(usage, row.get("model"))

    def settle(self) -> None:
        with self.lock:
            self.lock.wait_for(lambda: not self.open, LAST_CALLS_S)

    def report(self) -> dict:
        """`cost` only when the provider gave it for every call that was counted."""
        with self.lock:
            told = dict(self.total)
            told["uncounted"] += self.open
            told["calls"] += self.open
            counted = told["calls"] - told["uncounted"]
            told["cost"] = round(self.cost, 6) if counted and self.priced == counted else None
            told["models"] = sorted(self.models)[:10]
            return told


def together(one: dict | None, two: dict) -> dict:
    if one is None or not one["calls"]:
        return two
    if not two["calls"]:
        return one
    both = {n: one[n] + two[n] for n in COUNTS}
    both["cost"] = (
        None if None in (one["cost"], two["cost"]) else round(one["cost"] + two["cost"], 6)
    )
    both["models"] = sorted({*one["models"], *two["models"]})[:10]
    return both


class Reader:
    """Finds the usage in an answer while it passes by. A streamed answer may tell it in several events, each with the
    count so far: the largest of each number is the call's."""

    def __init__(self, streamed: bool):
        self.streamed, self.rest, self.usage, self.model = streamed, bytearray(), {}, None

    def take(self, message) -> None:
        for one in message if isinstance(message, list) else [message]:
            usage = usage_of(one)
            if isinstance(one, dict):
                inner = next(
                    (one[k] for k in ("response", "message") if isinstance(one.get(k), dict)), {}
                )
                self.model = (
                    one.get("model") or one.get("modelVersion") or inner.get("model") or self.model
                )
            for key, value in (usage or {}).items():
                old = self.usage.get(key)
                if isinstance(value, (int, float)) and isinstance(old, (int, float)):
                    value = max(value, old)
                if value is not None:
                    self.usage[key] = value

    def feed(self, data: bytes) -> None:
        self.rest += data
        if self.streamed:
            *lines, self.rest = self.rest.split(b"\n")
            for line in lines:
                if line.startswith(b"data:") and (b'"usage' in line or self.model is None):
                    self.parse(line[5:])

    def parse(self, text: bytes) -> None:
        try:
            self.take(json.loads(text))
        except ValueError:
            pass

    def end(self) -> None:
        self.feed(b"\n") if self.streamed else self.parse(bytes(self.rest))


JOINED = {"content", "reasoning", "reasoning_content", "refusal", "arguments", "text", "summary", "data", "thinking",
          "signature"}  # fmt: skip
LISTS = ("messages", "input", "contents")  # the conversation, as the APIs call it
LONG = 1000  # characters: what is longer and comes again is written once
ENDINGS = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "image/gif": "gif",
           "audio/wav": "wav", "application/pdf": "pdf"}  # fmt: skip


def merge(whole: dict, piece: dict) -> None:
    """Add one piece of a streamed answer (Chat Completions) to what came before."""
    for key, value in piece.items():
        old = whole.get(key)
        if value is None:
            whole.setdefault(key, None)
        elif isinstance(value, str) and isinstance(old, str) and key in JOINED:
            whole[key] = old + value
        elif isinstance(value, dict) and isinstance(old, dict):
            merge(old, value)
        elif isinstance(value, list):
            rows = whole[key] = old if isinstance(old, list) else []
            for item in value:
                at = item.get("index") if isinstance(item, dict) else None
                same = next((r for r in rows if at is not None and r.get("index") == at), None)
                if same is None:
                    rows.append(same := {} if isinstance(item, dict) else item)
                if isinstance(item, dict):
                    merge(same, item)
        else:
            whole[key] = value


def answer_of(events: list) -> dict | None:
    """A streamed answer as one object, as the API gives it without streaming. None when it cannot be put together."""
    whole: dict = {}
    try:
        for event in events:
            kind = event.get("type")
            if kind in ("response.completed", "response.incomplete", "response.failed"):
                return event["response"]  # OpenAI's Responses: the last event holds everything
            if kind == "message_start":  # Anthropic
                whole = json.loads(json.dumps(event["message"]))
            elif kind == "content_block_start":
                whole["content"].append({**event["content_block"], "index": event["index"]})
            elif kind == "content_block_delta":
                block = next(b for b in whole["content"] if b["index"] == event["index"])
                delta = {k: v for k, v in event["delta"].items() if k != "type"}
                if "partial_json" in delta:
                    block["input_json"] = block.get("input_json", "") + delta.pop("partial_json")
                merge(block, delta)
            elif kind == "message_delta":
                whole.update(event["delta"])
                whole.setdefault("usage", {}).update(event.get("usage") or {})
            elif "candidates" in event or "usageMetadata" in event:  # Gemini
                for candidate in event.get("candidates") or []:
                    rows = whole.setdefault("candidates", [])
                    at = candidate.get("index", 0)
                    while len(rows) <= at:
                        rows.append({"content": {"parts": []}})
                    content = candidate.get("content") or {}
                    rows[at]["content"]["parts"] += content.get("parts") or []
                    rows[at].update({k: v for k, v in candidate.items() if k != "content"})
                whole.update({k: v for k, v in event.items() if k != "candidates"})
            elif "choices" in event:
                merge(whole, event)
        for choice in whole.get("choices", []):
            if "delta" in choice:
                choice["message"] = choice.pop("delta")
    except (AttributeError, KeyError, IndexError, TypeError, StopIteration):
        return None
    return whole or None


class Trajectory:
    """What the agent's model was asked and answered, in the task's folder: a line for each call in trajectory.jsonl,
    pictures in files/. An agent sends the whole conversation with every call: each message is written once, as a
    numbered part, and a call names the parts it holds. Written in a thread of its own, so that no call waits."""

    def __init__(self, folder: Path):
        self.folder, self.file = folder, folder / "trajectory.jsonl"
        self.calls: list[dict] = []  # for the timeline
        self.failed: dict[str, int] = {}
        self.known: dict[str, int] = {}
        self.files: set[str] = set()
        self.secrets: set[str] = set()
        self.trouble: str | None = None
        self.numbers = 0
        self.open: dict[int, dict] = {}
        self.lock = threading.Lock()
        self.waiting: queue.SimpleQueue = queue.SimpleQueue()
        self.thread = threading.Thread(target=self.work, daemon=True)
        self.thread.start()

    def begin(self, path: str, headers, body: bytes) -> dict:
        """One call. Its headers are not kept; the keys in them are looked for in what is."""
        for name in ("Authorization", "x-api-key", "api-key", "x-goog-api-key"):
            self.hide((headers.get(name) or "").split(" ")[-1])
        for value in parse_qs(urlsplit(path).query).get("key", []):
            self.hide(value)
        with self.lock:
            self.numbers += 1
            call = {"call": self.numbers, "path": path.split("?")[0], "sent": time.time()}
            self.open[self.numbers] = call
            call.update(body=body, raw=bytearray())
            return call

    def hide(self, secret: str) -> None:
        if len(secret) >= 8:
            with self.lock:
                self.secrets.add(secret)

    def end(self, call: dict) -> None:
        with self.lock:
            if self.open.pop(call["call"], None) is not None:
                self.waiting.put({**call, "ended": time.time()})

    def close(self) -> None:
        """Calls still open are kept as far as they came."""
        for call in list(self.open.values()):
            self.end(call)
        self.waiting.put(None)
        self.thread.join(30)

    def work(self) -> None:
        while (call := self.waiting.get()) is not None:
            try:
                self.write(call)
            except (
                OSError,
                ValueError,
                TypeError,
                LookupError,
                AttributeError,
                RecursionError,
            ) as exc:
                # A full disk, or an answer unlike any other: the run goes on.
                self.trouble = repr(exc)

    def clean(self, text: str) -> str:
        with self.lock:
            secrets = sorted(self.secrets, key=len, reverse=True)
        for secret in secrets:
            text = text.replace(secret, "[key]")
        return text

    def without_files(self, value, found: list[str], beside: dict | None = None, key: str = ""):
        """The same with each picture put into a file, and the file's name in its place."""
        if isinstance(value, dict):
            return {k: self.without_files(v, found, value, k) for k, v in value.items()}
        if isinstance(value, list):
            return [self.without_files(v, found) for v in value]
        if not isinstance(value, str) or len(value) < LONG:
            return value
        kind, data = None, value
        if value.startswith("data:"):
            head, _, data = value.partition(",")
            kind = head[5:].removesuffix(";base64") if head.endswith(";base64") else None
        elif key == "data" and beside:
            kind = next((beside[k] for k in ("media_type", "mime_type", "mimeType") if isinstance(beside.get(k), str)), None)  # fmt: skip
        if kind is None:
            return value
        try:
            content = base64.b64decode(data, validate=True)
        except (binascii.Error, ValueError):
            return value
        name = f"files/{hashlib.sha256(content).hexdigest()[:16]}.{ENDINGS.get(kind, 'bin')}"
        if name not in self.files:
            (self.folder / "files").mkdir(exist_ok=True, mode=0o700)
            (self.folder / name).write_bytes(content)
            self.files.add(name)
            found.append(name)
        return name

    def part(self, value, new: dict) -> int:
        text = json.dumps(value, ensure_ascii=False, sort_keys=True)
        mark = hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()
        if mark not in self.known:
            self.known[mark] = len(self.known) + 1
            new[str(self.known[mark])] = value
        return self.known[mark]

    def write(self, call: dict) -> None:
        saw: list[str] = []
        new: dict[str, object] = {}
        asked = parsed(call["body"])
        if isinstance(asked, dict):
            asked = self.without_files(asked, saw)
            for key, value in asked.items():
                if key in LISTS and isinstance(value, list):
                    asked[key] = {"parts": spans([self.part(one, new) for one in value])}
                elif len(json.dumps(value)) > LONG:
                    asked[key] = {"parts": spans([self.part(value, new)])}
        raw, status = bytes(call["raw"]), call.get("status")
        if call.get("streamed"):
            events = [parsed(x[5:]) for x in raw.splitlines() if x.startswith(b"data:")]
            events = [e for e in events if isinstance(e, dict)]
            answer = answer_of(events) or {"events": events}
        else:
            answer = parsed(raw)
            if isinstance(answer, list):  # Gemini streams a list when it is not asked for events
                answer = answer_of(answer) or answer
        answer = self.without_files(answer, [])
        row = {"call": call["call"], "path": call["path"], "sent": round(call["sent"], 3)}
        for name in ("first_byte", "ended"):
            row[name] = round(call[name], 3) if name in call else None
        row.update(status=status, complete=call.get("complete", False))
        if call.get("error"):
            row["error"] = call["error"]
        row.update(saw=saw, new_parts=new, request=asked, answer=answer)
        line = self.clean(json.dumps(row, ensure_ascii=False))
        with self.file.open("a", encoding="utf-8", errors="replace") as out:
            out.write(line + "\n")
        if status is None or status >= 300:
            why = "no answer" if status is None else f"HTTP {status}"
            self.failed[why] = self.failed.get(why, 0) + 1
        short = {k: row[k] for k in ("call", "sent", "ended", "status", "saw")}
        self.calls.append({**short, "answer": json.loads(self.clean(json.dumps(gist(answer))))})


def parsed(data: bytes):
    try:
        return json.loads(data)
    except ValueError:
        return data.decode("utf-8", "replace") or None


def spans(numbers: list[int]) -> list[list[int]]:
    """[1, 2, 3, 7] as [[1, 3], [7, 7]]"""
    found: list[list[int]] = []
    for n in numbers:
        if found and found[-1][1] == n - 1:
            found[-1][1] = n
        else:
            found.append([n, n])
    return found


def gist(answer):
    """The part of an answer that says what the model wants, without its ids and counts."""
    if not isinstance(answer, dict):
        return answer
    for name, inner in (("choices", "message"), ("candidates", "content")):
        if (
            isinstance(answer.get(name), list)
            and answer[name]
            and isinstance(answer[name][0], dict)
        ):
            return answer[name][0].get(inner)
    return next((answer[k] for k in ("output", "content", "error") if k in answer), answer)


def timeline(folder: Path, calls: list[dict], events: list[dict], pressed: tuple[float, float] | None, ahead: float | None) -> None:  # fmt: skip
    """The model's calls and the page's clicks and keys in one order, in timeline.jsonl. `t`: seconds of the task.
    `pressed`: "Start task" was pressed between these two times of this computer's clock."""
    start = sum(pressed) / 2 if pressed else None
    rows: list[dict] = []
    for call in calls:
        t = round(call["sent"] - start, 3) if start is not None else None
        until = round(call["ended"] - start, 3) if start is not None else None
        rest = {k: v for k, v in call.items() if k not in ("sent", "ended")}
        rows.append({"t": t, "until": until, "from": "model", **rest})
    for event in events:
        rows.append(
            {"t": event["t"], "from": "page", **{k: v for k, v in event.items() if k != "t"}}
        )
    if start is not None:
        rows.sort(key=lambda r: r["t"])
    head = {
        "from": "launcher",
        "started": start and round(start, 3),
        "started_error_s": pressed and round((pressed[1] - pressed[0]) / 2, 3),
        "site_clock_ahead_s": ahead,
        "page_events": len(events),
    }
    text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in (head, *rows))
    (folder / "timeline.jsonl").write_text(text, encoding="utf-8", errors="replace")


class Meter:
    """An address on this computer for each model API in the agent's file. A request goes on to the real API as it is,
    with the agent's own key, and the answer comes back as it arrives; the usage in it is counted on the way."""

    def __init__(self, targets: dict[str, str], trajectory: Trajectory | None = None):
        self.targets = {name: urlsplit(url) for name, url in targets.items()}
        self.usage, self.trajectory = Usage(), trajectory
        meter = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            disable_nagle_algorithm = True
            timeout = 600

            def setup(self):
                super().setup()
                self.onward = {}  # name -> a connection to the API, kept as long as the agent keeps its own

            def finish(self):
                for connection in self.onward.values():
                    connection.close()
                try:
                    super().finish()
                except OSError:
                    pass

            def log_message(self, *args):
                pass

            def refuse(self, status: int, text: str) -> None:
                data = json.dumps({"error": {"message": f"launch.py: {text}"}}).encode()
                self.close_connection = True
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(data)

            def body(self) -> bytes:
                if "chunked" not in self.headers.get("Transfer-Encoding", "").lower():
                    return self.rfile.read(int(self.headers.get("Content-Length") or 0))
                parts = []
                while size := int(self.rfile.readline().split(b";")[0], 16):
                    parts.append(self.rfile.read(size))
                    self.rfile.readline()
                while self.rfile.readline().strip():
                    pass
                return b"".join(parts)

            def send_on(self, name: str, path: str, body: bytes) -> http.client.HTTPResponse:
                target = meter.targets[name]
                kind = (
                    http.client.HTTPSConnection
                    if target.scheme == "https"
                    else http.client.HTTPConnection
                )
                headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP}
                headers["Accept-Encoding"] = "identity"
                while True:
                    kept = name in self.onward
                    connection = self.onward.pop(name, None) or kind(
                        target.hostname, target.port, timeout=600
                    )
                    try:
                        connection.request(
                            self.command, target.path.rstrip("/") + path, body or None, headers
                        )
                        answer = connection.getresponse()
                    except (http.client.RemoteDisconnected, BrokenPipeError, ConnectionResetError):
                        connection.close()
                        if not kept:
                            raise
                        continue  # the API had closed the idle connection: again on a new one
                    self.onward[name] = connection
                    return answer

            def handle_any(self):
                name, slash, path = self.path.removeprefix("/").partition("/")
                if name not in meter.targets:
                    self.refuse(404, "this address is not in usage_proxy")
                elif self.headers.get("Upgrade"):
                    self.refuse(
                        501,
                        "a WebSocket cannot be counted here; take this API out of usage_proxy and use usage_file",
                    )
                else:
                    self.pass_on(name, slash + path)

            do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = do_OPTIONS = handle_any

            def pass_on(self, name: str, path: str) -> None:
                body, usage = self.body(), meter.usage
                counted = self.command == "POST" and ANSWERS.search(path.split("?")[0]) is not None
                if counted:
                    with usage.lock:
                        usage.open += 1
                reader, kept = None, None
                if counted and meter.trajectory is not None:
                    kept = meter.trajectory.begin(path, self.headers, body)
                try:
                    try:
                        answer = self.send_on(name, path, body)
                    except (OSError, http.client.HTTPException) as exc:
                        if kept is not None:
                            kept["error"] = repr(exc)
                        self.refuse(502, f"the model API cannot be reached: {exc!r}")
                        return
                    if kept is not None:
                        kept["status"] = answer.status
                        kept["streamed"] = "event-stream" in (answer.getheader("Content-Type") or "")  # fmt: skip
                    if counted and answer.status < 300:
                        reader = Reader("event-stream" in (answer.getheader("Content-Type") or ""))
                    self.give_back(answer, reader, kept)
                    if self.close_connection and name in self.onward:
                        self.onward.pop(name).close()
                finally:
                    if kept is not None:
                        meter.trajectory.end(kept)
                    if counted:
                        if reader is not None:
                            reader.end()
                            usage.add(reader.usage, reader.model)
                        with usage.lock:
                            usage.open -= 1
                            usage.lock.notify_all()

            def give_back(
                self, answer: http.client.HTTPResponse, reader: Reader | None, kept: dict | None
            ) -> None:
                self.send_response_only(answer.status, answer.reason)
                for key, value in answer.getheaders():
                    if key.lower() not in HOP:
                        self.send_header(key, value)
                bare = self.command == "HEAD" or answer.status in (204, 304)
                chunked = answer.length is None and not bare
                if chunked:
                    self.send_header("Transfer-Encoding", "chunked")
                elif not bare:
                    self.send_header("Content-Length", str(answer.length))
                there = True
                try:
                    self.end_headers()
                except OSError:
                    there = False
                try:
                    while data := answer.read1(65536):
                        if kept is not None:
                            kept.setdefault("first_byte", time.time())
                            kept["raw"] += data
                        if reader is not None:
                            reader.feed(data)
                        if there:
                            try:
                                self.wfile.write(
                                    b"%x\r\n%b\r\n" % (len(data), data) if chunked else data
                                )
                            except OSError:
                                there = False
                        if not there and reader is None:
                            break
                        # An agent that hung up: read on for what the call used, which is still paid for.
                    else:
                        if kept is not None:
                            kept["complete"] = True
                    if there and chunked:
                        self.wfile.write(b"0\r\n\r\n")
                except (OSError, http.client.HTTPException):
                    there = False
                if not there:
                    self.close_connection = True

        class Server(ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, request, client_address):
                pass  # an agent that was stopped leaves its connections cut

        self.server = Server(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def addresses(self) -> dict[str, str]:
        return {name: f"http://127.0.0.1:{self.server.server_port}/{name}" for name in self.targets}

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


class Agent:
    """One start of the agent's command, from its file (see README.md)."""

    def __init__(self, config: dict, task: dict, folder: Path):
        folder.mkdir(parents=True)
        self.folder = folder
        prompt = PROMPT.replace("{task}", task_text(task))
        file = folder / "prompt.txt"
        file.write_text(prompt, encoding="utf-8")
        targets = config.get("usage_proxy", {})
        keeps = targets and config.get("trajectory", True)
        self.trajectory = Trajectory(folder) if keeps else None
        self.meter = Meter(targets, self.trajectory) if targets else None
        self.usage = self.meter.usage if self.meter else Usage()
        addresses = self.meter.addresses() if self.meter else {}
        filled = {"{prompt_file}": str(file), "{run_dir}": str(folder), "{prompt}": prompt}
        filled.update({f"{{{name}}}": address for name, address in addresses.items()})
        words = "|".join(re.escape(word) for word in filled)

        def fill(text: str) -> str:  # in one pass: the prompt's own words are never filled in
            return re.sub(words, lambda m: filled[m[0]], text)

        self.log = folder / "output.log"
        self.usage_file = Path(fill(config["usage_file"])) if config.get("usage_file") else None
        env = {
            **os.environ,
            **addresses,
            **{k: fill(str(v)) for k, v in config.get("env", {}).items()},
        }
        alone = (
            {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
            if os.name == "nt"
            else {"start_new_session": True}
        )
        with self.log.open("wb") as out:
            # Nothing to read: a question the agent asks in the terminal is not waited on.
            self.process = subprocess.Popen(
                [fill(part) for part in config["command"]],
                cwd=folder, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, **alone,
            )  # fmt: skip

    def running(self) -> bool:
        return self.process.poll() is None

    def used(self) -> dict:
        """After its end: what its model calls used."""
        if self.meter is not None:
            self.usage.settle()
            self.meter.close()
        if self.trajectory is not None:
            self.trajectory.close()
        if self.usage_file is not None:
            self.usage.read_lines(self.usage_file)
        return self.usage.report()

    def stop(self) -> None:
        """An interrupt first, so that it can let go of held keys. Never leaves it running."""
        steps = (
            [lambda: self.process.send_signal(signal.CTRL_BREAK_EVENT), self.process.kill]
            if os.name == "nt"
            else [
                lambda s=s: os.killpg(self.process.pid, s)
                for s in (signal.SIGINT, signal.SIGTERM, signal.SIGKILL)
            ]
        )
        for step in steps:
            if not self.running():
                return
            try:
                step()
                self.process.wait(8)
            except (subprocess.TimeoutExpired, ProcessLookupError):
                continue


def task_text(task: dict) -> str:
    """What the page shows of the task: the instruction and, for a game, how to play."""
    text, guide = task["instruction"].strip(), task.get("guide")
    if guide:
        text += f"\n\nHow to play\n{guide['rules'].strip()}"
        if guide.get("keys"):
            text += "\nKeys: " + ", ".join(KEYS.get(k, k) for k in guide["keys"])
    return text


def read_config(path: Path) -> dict:
    try:
        config = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        sys.exit(f"cannot read {path}: {exc}")
    command = config.get("command")
    if not isinstance(command, list) or not command or not all(isinstance(c, str) for c in command):
        sys.exit(f'{path}: command must be a list of texts, as in ["my-agent", "{{prompt}}"]')
    if not any("{prompt" in part for part in [*command, *map(str, config.get("env", {}).values())]):
        sys.exit(
            f"{path}: the task goes where {{prompt}} or {{prompt_file}} stands; neither is there"
        )
    proxy = config.get("usage_proxy", {})
    if not isinstance(proxy, dict) or not all(
        re.fullmatch(r"\w+", name) and re.match(r"https?://[^/?#@]+(/[^?#]*)?$", str(url))
        for name, url in proxy.items()
    ):
        sys.exit(
            f'{path}: usage_proxy needs lines as in OPENAI_BASE_URL = "https://api.openai.com/v1"'
        )
    if config.get("trajectory", True) not in (True, False, "local"):
        sys.exit(f'{path}: trajectory must be true, false or "local"')
    if not isinstance(config.get("usage_file", ""), str):
        sys.exit(f"{path}: usage_file must be a text")
    return config


class Ledger:
    """What each task used, for the test site. A task whose "Start task" was not pressed costs what all its agents used;
    one that the site gives again, after a bad connection, starts from nothing."""

    def __init__(self, site: Site, config: dict):
        self.site, self.on = site, bool(config.get("usage_proxy") or config.get("usage_file"))
        self.tasks: dict[str, dict] = {}
        self.begun: set[str] = set()  # tasks whose clock has started
        self.unsent: set[str] = set()

    def start(self, task: str) -> None:
        if task in self.begun:
            self.begun.discard(task)
            self.tasks.pop(task, None)

    def end(self, task: str, agent: Agent) -> None:
        if not self.on:
            return
        self.tasks[task] = used = together(self.tasks.get(task), agent.used())
        self.unsent.add(task)
        say(f"used {in_words(used)}")
        self.send()

    def send(self) -> None:
        for task in sorted(self.unsent):
            try:
                self.site.ask({"task": task, "usage": self.tasks[task]}, "/usage")
            except error.HTTPError as exc:
                say(f"the test site did not take the token count of {task}: {exc}")
            except (error.URLError, OSError, ValueError):
                return  # with the next one
            self.unsent.discard(task)


class Trajectories:
    """After each task: puts what the agent did beside what the task's page saw, and sends it to the test site. Only
    while no task is played, so that no game loses its connection to it."""

    def __init__(self, site: Site, config: dict):
        self.site = site
        self.shared = config.get("trajectory", True) != "local"
        self.pressed: dict[
            Path, tuple[float, float]
        ] = {}  # an agent's folder -> when its task began
        self.ready_at: float | None = None
        self.ended: list[tuple[str, Agent]] = []  # no timeline yet
        self.unsent: list[Path] = []
        self.packed: dict[
            Path, tuple[str, int]
        ] = {}  # a ZIP -> its SHA-256 and how much the site has
        self.sent = 0

    def polled(self, state: str, agent: Agent | None, sent: float, received: float) -> None:
        """The page showed "Start task" at one look and the task at the next: it was pressed between them."""
        if state == "ready":
            self.ready_at = sent
        elif state == "playing" and self.ready_at is not None:
            if agent is not None:
                self.pressed[agent.folder] = (self.ready_at, received)
            self.ready_at = None

    def end(self, task: str, agent: Agent) -> None:
        kept = agent.trajectory
        if kept is None:
            return
        if kept.failed:
            what = ", ".join(f"{why} ({n} times)" for why, n in sorted(kept.failed.items()))
            say(f"model calls that failed: {what}; see {kept.file}")
        if kept.trouble:
            say(f"the trajectory is not complete: {kept.trouble}")
        self.ended.append((task, agent))

    def waiting(self) -> bool:
        return bool(self.ended or self.unsent)

    def write(self) -> None:
        """The timeline of each task that is over."""
        while self.ended:
            task, agent = self.ended.pop(0)
            events: list[dict] = []
            pressed = self.pressed.get(agent.folder)
            try:
                # None for a task the site gives again after a bad connection: that attempt does not count.
                if pressed and (attempt := self.site.attempts().get(task)):
                    events = self.site.page_events(attempt)
            except (error.URLError, OSError, ValueError, KeyError, TypeError) as exc:
                say(f"the timeline of {task} has no clicks: the test site did not give them: {exc}")
            try:
                timeline(agent.folder, agent.trajectory.calls, events, pressed, self.site.clock.ahead())  # fmt: skip
            except OSError as exc:
                say(f"the timeline of {task} could not be written: {exc}")
            if self.shared and agent.trajectory.file.is_file():
                self.unsent.append(agent.folder)

    def pack(self, folder: Path) -> Path:
        """The agent's own output is left out: it may hold a key that the launcher does not know."""
        file = folder / "trajectory.zip"
        if file not in self.packed:
            with zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as bundle:
                names = ("prompt.txt", "trajectory.jsonl", "timeline.jsonl")
                for path in [*(folder / n for n in names), *sorted((folder / "files").glob("*"))]:
                    if path.is_file():
                        bundle.write(path, path.relative_to(folder))
            with file.open("rb") as handle:
                self.packed[file] = (hashlib.file_digest(handle, "sha256").hexdigest(), 0)
        return file

    def send(self, seconds: float | None = None) -> bool:
        """Send what is not sent yet. False: the site cannot be reached, or the time is over."""
        began = time.monotonic()
        while self.unsent:
            folder = self.unsent[0]
            try:
                file = self.pack(folder)
                mark, have = self.packed[file]
                size = file.stat().st_size
                with file.open("rb") as handle:
                    while have < size:
                        if seconds is not None and time.monotonic() - began > seconds:
                            return False
                        handle.seek(have)
                        have = self.site.send(folder.name, mark, size, have, handle.read(PIECE))
                        self.packed[file] = (mark, have)
                file.unlink()
                self.sent += 1
                say(f"sent the trajectory of {folder.name} ({size / 1e6:.1f} MB)")
            except error.HTTPError as exc:
                if exc.code >= 500:
                    return False
                try:
                    why = json.loads(exc.read()).get("error") or exc
                except (ValueError, AttributeError, OSError):
                    why = exc
                say(f"the test site did not take the trajectory of {folder.name}: {why}")
                (folder / "trajectory.zip").unlink(missing_ok=True)
            except (error.URLError, http.client.HTTPException):
                return False
            except (OSError, ValueError, KeyError) as exc:
                if isinstance(exc, (TimeoutError, ConnectionError)):
                    return False
                say(f"the trajectory of {folder.name} could not be sent: {exc}")
            self.unsent.pop(0)
        return True

    def finish(self) -> None:
        """After the last task: all that is left, for as long as the site answers now and then."""
        self.write()
        if self.unsent:
            say("sending the trajectories: leave this window open")
        reached, before = time.monotonic(), None
        while not self.send():
            now = (len(self.unsent), dict(self.packed))
            if now != before:
                reached, before = time.monotonic(), now
            if time.monotonic() - reached > LOST_S:
                break
            time.sleep(POLL_S)

    def leave(self) -> None:
        """At the end, also when the person stops the launcher."""
        for file in self.packed:
            file.unlink(missing_ok=True)
        if self.waiting():
            say(
                f"{len(self.ended) + len(self.unsent)} trajectories were not sent; they stay on this computer"
            )


def in_words(used: dict) -> str:
    if not used["calls"]:
        return "no model calls that the launcher could see"
    text = f"{used['input']:,} input and {used['output']:,} output tokens in {used['calls']} model calls"
    if used["cost"] is not None:
        text += f", ${used['cost']:.4f}"
    if used["uncounted"]:
        text += f"; {used['uncounted']} calls gave no count"
    return text


def play(site: Site, config: dict, runs: Path) -> int:
    ledger, kept, task = Ledger(site, config), Trajectories(site, config), ""
    rested = False  # trajectories were sent since the last agent
    agent, number, tries, told, reached = None, 0, 0, "", time.monotonic()
    ended_by_user = config.get("stopped_by_user")
    try:
        while True:
            try:
                asked = time.time()
                run = site.ask()
                answered, reached = time.time(), time.monotonic()
            except (error.URLError, OSError, ValueError) as exc:
                if time.monotonic() - reached > LOST_S:
                    say(f"the test site has not answered for {LOST_S} s: {exc}")
                    return 1
                time.sleep(POLL_S)
                continue
            state = run["state"]
            kept.polled(state, agent, asked, answered)
            if state == "playing" and run["number"] == number:
                ledger.begun.add(task)
            if agent is not None and not agent.running():
                output = agent.log.read_text(encoding="utf-8", errors="replace")
                ended, agent = agent, None
                ledger.end(task, ended)
                kept.end(task, ended)
                if ended_by_user and ended_by_user in output:
                    say("you stopped the agent: stopping here")
                    return 130
                say(f"task {number}: the agent ended; waiting for the task to end")
            if agent is not None and (state in ("waiting", "finished") or run["number"] != number):
                agent.stop()
                ended, agent = agent, None
                say(f"task {number} is over")
                ledger.end(task, ended)
                kept.end(task, ended)
            if state == "finished":
                ledger.send()
                kept.finish()
                if ledger.tasks:
                    total = None
                    for used in ledger.tasks.values():
                        total = together(total, used)
                    say(f"all tasks used {in_words(total)}")
                say("all tasks are done: the page shows the results")
                say("questions, or want to compare notes? https://realtimeagents.org/join/?from=launcher")
                return 0
            if agent is None and state != "playing" and kept.waiting() and not rested:
                rested = True
                kept.write()
                kept.send(SEND_S)
                continue  # the page may show something else by now
            if state == "ready" and agent is None:
                tries = tries + 1 if run["number"] == number else 1
                if tries > TRIES:
                    say(
                        f"task {number} did not start in {TRIES} tries; the agent's last output is in {runs}"
                    )
                    return 1
                number = run["number"]
                say(f"task {number} of {run['total']}: {run['task']['title']}")
                task = run["task"]["id"]
                ledger.start(task)
                folder, again = runs / f"{number:02}-{task}", 1
                while folder.exists():
                    again += 1
                    folder = runs / f"{number:02}-{task}-try{again}"
                agent, rested = Agent(config, run["task"], folder), False
            elif state == "playing" and agent is None and number != run["number"]:
                number = run["number"]  # one agent per task: this one began without us
                say(f"task {number} is going on already; the next task gets a new agent")
            if state == "waiting" and told != (told := f"{state}{run['number']}"):
                say(f'waiting for the page to show "Start task" of task {run["number"]}')
            soon = state == "ready" and agent is not None and agent.trajectory is not None
            time.sleep(min(START_POLL_S, POLL_S) if soon else POLL_S)
    except KeyboardInterrupt:
        say("stopping")
        return 130
    finally:
        if agent is not None:
            agent.stop()
            ledger.end(task, agent)
            kept.end(task, agent)
        kept.leave()


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("address", help="the run's address with its #watch= key, in quotes")
    parser.add_argument("--agent", type=Path, required=True, help="the agent's file (README.md)")
    parser.add_argument(
        "--runs", type=Path, default=Path("desktop-agent-runs"), help="where logs go"
    )
    parser.add_argument("--countdown", type=int, default=10, help="seconds before the first task")
    args = parser.parse_args()
    # Also when it runs in the background, where an interrupt is ignored, or is told to end.
    signal.signal(signal.SIGINT, signal.default_int_handler)
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    config, site = read_config(args.agent), Site(args.address)
    try:
        run = site.ask(
            {"version": VERSION, "prompt": hashlib.sha256(PROMPT.encode()).hexdigest()[:12]}
        )
    except error.HTTPError as exc:
        sys.exit(json.loads(exc.read() or b"{}").get("error") or str(exc))
    except (error.URLError, OSError) as exc:
        sys.exit(f"the test site does not answer: {exc}")
    folder = args.runs.resolve() / f"{time.strftime('%Y%m%d-%H%M%S')}-{run['id'][:6]}"
    say(f"{run['agent']}, {run['total']} tasks; logs in {folder}")
    if config.get("usage_proxy") and (keeps := config.get("trajectory", True)):
        say("keeping what the agent sends to its model there too, with its screenshots")
        if keeps != "local":
            say(
                "each task's goes to the test site's team after the task, whatever the screenshots show;"
            )
            say(
                f'to keep it on this computer, stop now and write trajectory = "local" in {args.agent}'
            )
    if config.get("focus"):
        subprocess.run(config["focus"], check=False)
    say(f"starting in {args.countdown} s: put the test page in front and take your hands off")
    try:
        time.sleep(args.countdown)
    except KeyboardInterrupt:
        return 130
    return play(site, config, folder)


if __name__ == "__main__":
    sys.exit(main())
