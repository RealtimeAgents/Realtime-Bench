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

It can also count the model's tokens (README.md, "Tokens and cost"). Only the counts go to the
test site: no key, no prompt and no answer.
"""

import argparse
import hashlib
import http.client
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
import tomllib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib import error, request
from urllib.parse import urlsplit

VERSION = "2"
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
TRIES = 3  # agents for one task whose "Start task" was never pressed
LOST_S = 120  # the site may be out of reach this long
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


class Site:
    def __init__(self, address: str):
        match = re.fullmatch(
            r"(https?://[^/#]+)/arena/run/([0-9a-f]{16})/?#watch=([0-9a-f]{48})", address
        )
        if match is None:
            sys.exit("Copy the whole command from the test site: the address ends in #watch=...")
        self.url, self.key = f"{match[1]}/arena-api/watch/{match[2]}", match[3]

    def ask(self, body: dict | None = None, route: str = "") -> dict:
        asked = request.Request(
            self.url + route, data=None if body is None else json.dumps(body).encode()
        )
        asked.add_header("Authorization", f"Bearer {self.key}")
        asked.add_header("Content-Type", "application/json")
        with request.urlopen(asked, timeout=15) as response:
            return json.load(response)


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


class Meter:
    """An address on this computer for each model API in the agent's file. A request goes on to the real API as it is,
    with the agent's own key, and the answer comes back as it arrives; the usage in it is counted on the way."""

    def __init__(self, targets: dict[str, str]):
        self.targets = {name: urlsplit(url) for name, url in targets.items()}
        self.usage = Usage()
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
                reader = None
                try:
                    try:
                        answer = self.send_on(name, path, body)
                    except (OSError, http.client.HTTPException) as exc:
                        self.refuse(502, f"the model API cannot be reached: {exc!r}")
                        return
                    if counted and answer.status < 300:
                        reader = Reader("event-stream" in (answer.getheader("Content-Type") or ""))
                    self.give_back(answer, reader)
                    if self.close_connection and name in self.onward:
                        self.onward.pop(name).close()
                finally:
                    if counted:
                        if reader is not None:
                            reader.end()
                            usage.add(reader.usage, reader.model)
                        with usage.lock:
                            usage.open -= 1
                            usage.lock.notify_all()

            def give_back(self, answer: http.client.HTTPResponse, reader: Reader | None) -> None:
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
        prompt = PROMPT.replace("{task}", task_text(task))
        file = folder / "prompt.txt"
        file.write_text(prompt, encoding="utf-8")
        targets = config.get("usage_proxy", {})
        self.meter = Meter(targets) if targets else None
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
    ledger, task = Ledger(site, config), ""
    agent, number, tries, told, reached = None, 0, 0, "", time.monotonic()
    ended_by_user = config.get("stopped_by_user")
    try:
        while True:
            try:
                run = site.ask()
                reached = time.monotonic()
            except (error.URLError, OSError, ValueError) as exc:
                if time.monotonic() - reached > LOST_S:
                    say(f"the test site has not answered for {LOST_S} s: {exc}")
                    return 1
                time.sleep(POLL_S)
                continue
            state = run["state"]
            if state == "playing" and run["number"] == number:
                ledger.begun.add(task)
            if agent is not None and not agent.running():
                output = agent.log.read_text(encoding="utf-8", errors="replace")
                ended, agent = agent, None
                ledger.end(task, ended)
                if ended_by_user and ended_by_user in output:
                    say("you stopped the agent: stopping here")
                    return 130
                say(f"task {number}: the agent ended; waiting for the task to end")
            if agent is not None and (state in ("waiting", "finished") or run["number"] != number):
                agent.stop()
                ended, agent = agent, None
                say(f"task {number} is over")
                ledger.end(task, ended)
            if state == "finished":
                ledger.send()
                if ledger.tasks:
                    total = None
                    for used in ledger.tasks.values():
                        total = together(total, used)
                    say(f"all tasks used {in_words(total)}")
                say("all tasks are done: the page shows the results")
                return 0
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
                agent = Agent(config, run["task"], folder)
            elif state == "playing" and agent is None and number != run["number"]:
                number = run["number"]  # one agent per task: this one began without us
                say(f"task {number} is going on already; the next task gets a new agent")
            if state == "waiting" and told != (told := f"{state}{run['number']}"):
                say(f'waiting for the page to show "Start task" of task {run["number"]}')
            time.sleep(POLL_S)
    except KeyboardInterrupt:
        say("stopping")
        return 130
    finally:
        if agent is not None:
            agent.stop()
            ledger.end(task, agent)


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
