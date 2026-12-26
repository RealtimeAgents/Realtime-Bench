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
"""

import argparse
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import time
import tomllib
from pathlib import Path
from urllib import error, request

VERSION = "1"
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

    def ask(self, body: dict | None = None) -> dict:
        asked = request.Request(self.url, data=None if body is None else json.dumps(body).encode())
        asked.add_header("Authorization", f"Bearer {self.key}")
        asked.add_header("Content-Type", "application/json")
        with request.urlopen(asked, timeout=15) as response:
            return json.load(response)


class Agent:
    """One start of the agent's command, from its file (see README.md)."""

    def __init__(self, config: dict, task: dict, folder: Path):
        folder.mkdir(parents=True)
        prompt = PROMPT.replace("{task}", task_text(task))
        file = folder / "prompt.txt"
        file.write_text(prompt, encoding="utf-8")
        filled = {"{prompt_file}": str(file), "{run_dir}": str(folder), "{prompt}": prompt}

        def fill(text: str) -> str:  # in one pass: the prompt's own words are never filled in
            return re.sub(r"\{(?:prompt_file|run_dir|prompt)\}", lambda m: filled[m[0]], text)

        self.log = folder / "output.log"
        env = {**os.environ, **{k: fill(str(v)) for k, v in config.get("env", {}).items()}}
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
    return config


def play(site: Site, config: dict, runs: Path) -> int:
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
            if agent is not None and not agent.running():
                output = agent.log.read_text(encoding="utf-8", errors="replace")
                agent = None
                if ended_by_user and ended_by_user in output:
                    say("you stopped the agent: stopping here")
                    return 130
                say(f"task {number}: the agent ended; waiting for the task to end")
            if agent is not None and (state in ("waiting", "finished") or run["number"] != number):
                agent.stop()
                agent = None
                say(f"task {number} is over")
            if state == "finished":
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
                again = f"-try{tries}" if tries > 1 else ""
                agent = Agent(config, run["task"], runs / f"{number:02}-{run['task']['id']}{again}")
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
