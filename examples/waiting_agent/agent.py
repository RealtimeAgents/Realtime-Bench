"""A scripted agent that only waits: it connects to an episode's interface, reads the task sheet
and answers every turn-based decision with a one-second wait, until the episode ends. It calls no
model and costs nothing, so it checks that a task sets up, runs and is scored; it never solves
one (reward 0).

    uv run tide run --agent-card examples/waiting_agent/card.yaml \
      --agent-command "python examples/waiting_agent/agent.py --env {address} --token {token}" \
      -i nibbles_level1_eat3

It uses only the standard library and speaks Tide's environment protocol (tide/protocol,
tide/interface/server.py) over HTTP.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
import uuid

PROTOCOL_VERSION = "0.1.0"


class Interface:
    def __init__(self, address: str, token: str):
        self.address = address.rstrip("/")
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Realtime-Protocol-Version": PROTOCOL_VERSION,
            "Content-Type": "application/json",
        }

    def call(self, path: str, body: dict | None = None) -> dict:
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(
            self.address + path,
            data=data,
            headers=self.headers,
            method="GET" if data is None else "POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=300) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            raise SystemExit(f"{path}: HTTP {error.code} {error.read().decode(errors='replace')}")


def play(interface: Interface) -> int:
    sheet = interface.call("/sheet")
    # The same major.minor plays together.
    if sheet["protocol_version"].split(".")[:2] != PROTOCOL_VERSION.split(".")[:2]:
        raise SystemExit(f"the environment speaks protocol {sheet['protocol_version']}")
    rules = sheet["rules"]
    if rules["mode"] != "turn_based":
        raise SystemExit(f"this agent plays turn-based episodes, not {rules['mode']}")
    print(f"task: {sheet['task'].get('category')} on the {rules['clock']} clock", flush=True)
    waits = 0
    look = interface.call("/look", {})  # the first look starts the clock
    while look["kind"] == "frame":
        interface.call(
            "/act",
            {
                "action_id": uuid.uuid4().hex,
                "action": {"type": "wait", "parameters": {"duration": 1.0}},
                "frame_id": look["frame_id"],
            },
        )
        waits += 1
        look = interface.call("/look", {"after": look["cursor"]})  # the next frame, or the end
    print(f"ended: {look.get('reason', look['cause'])} after {waits} waits")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--env", required=True, help="the episode interface's address")
    parser.add_argument("--token", required=True, help="the episode interface's token")
    args = parser.parse_args()
    return play(Interface(args.env, args.token))


if __name__ == "__main__":
    sys.exit(main())
