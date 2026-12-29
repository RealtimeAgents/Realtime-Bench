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
    if sheet["rules"] != "turn_based":
        raise SystemExit(f"this agent plays turn-based episodes, not {sheet['rules']}")
    print(f"task: {sheet.get('category')} on the {sheet['clock']} clock", flush=True)
    acknowledge = None
    waits = 0
    while True:
        look = interface.call("/look", {"acknowledge": acknowledge} if acknowledge else {})
        if look["kind"] == "ended":
            print(f"ended: {look.get('cause')} {look.get('reason', '')} after {waits} waits")
            return 0
        if look["kind"] == "turn_settled":
            acknowledge = look["decision"]["decision_id"]
            continue
        receipt = interface.call(
            "/act",
            {
                "action_id": uuid.uuid4().hex,
                "action": {"type": "wait", "parameters": {"duration": 1.0}},
                "seat_id": sheet["seat_id"],
                "basis_frame_id": look["frame_id"],
                "decision_id": look["decision_id"],
                "status": "normal",
            },
        )
        waits += 1
        if receipt["kind"] == "ended":
            print(f"ended: {receipt.get('cause')} {receipt.get('reason', '')} after {waits} waits")
            return 0
        if receipt["kind"] == "rejected":
            # The decision stays open: the next look returns its frame again.
            print(f"rejected: {receipt['error']}", flush=True)
            acknowledge = None
        else:
            # The settled decision, acknowledged by the next look, which opens the next one.
            acknowledge = receipt["decision"]["decision_id"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--env", required=True, help="the episode interface's address")
    parser.add_argument("--token", required=True, help="the episode interface's token")
    args = parser.parse_args()
    return play(Interface(args.env, args.token))


if __name__ == "__main__":
    sys.exit(main())
