"""The ``desktop_game`` task adapter: an adopted desktop game played through the desktop bridge.

A desktop game package is a game package (realtime_tasks/game/<task id>/) whose task.toml names
``[metadata.tide] adapter = "desktop_game"`` and ``[metadata] desktop_game`` (one of GAMES). Its
page (environment/) is played in Chrome exactly like any game (game/adapter.py): the page shows
the frames the bridge sends and forwards the player's input.

The game itself runs in the bridge (bridge.py), in the game's own image (image/<game>.def: the
game, Xvfb, python3, and the step clock loaded into the game, stepclock/). ``provision`` starts
that image as the lane's task container, which tide names for the trial and stops after it, and
the bridge in it on the game's bridge port plus the lane's offset (the page derives the same port
from its own). Then the page is served and opened as usual. The step clock gives the game only the
time the page grants, frame by frame, so the game follows tide's clock (README.md).
"""

from __future__ import annotations

import os
import shlex
import subprocess
import time
from dataclasses import replace
from pathlib import Path

import requests
from tide.sandbox import apptainer
from tide.sandbox.actions import isolated_task_port
from tide.sandbox.apptainer import ImageSpec
from tide.tasks.adapters import TaskSource

from realtime_tasks.game.adapter import CatalogGame, GameAdapter
from realtime_tasks.registry import TASK_CONFIG, TASK_ROOT, load_definition

_BRIDGE = TASK_ROOT / "game" / "desktop_bridge"

# Each game's bridge base port; each lane adds its offset, as for the page's port.
GAMES = {"pingus": 9600, "quadrapassel": 9650, "nibbles": 9680, "frozen_bubble": 9710}

IMAGES = {
    game: ImageSpec(
        name="game-" + game.replace("_", "-"),
        definition=_BRIDGE / "image" / f"{game}.def",
        context=TASK_ROOT.parent,
        sources=(_BRIDGE / "bridge.py", _BRIDGE / "stepclock", _BRIDGE / "profiles" / game),
        env=f"RT_GAME_{game.upper()}_IMAGE",
    )
    for game in GAMES
}

BRIDGE_START_S = 120.0
_IMAGE_BRIDGE = "/opt/desktop-bridge"


def container() -> str:
    """The lane's task container, which tide names for the trial and stops after it."""
    return os.environ.get("TIDE_TASK_CONTAINER", "tide-task")


class BridgeGame(CatalogGame):
    """One desktop game: the bridge in the lane's task container, the page in Chrome."""

    desktop_game: str = ""
    bridge_port: int = 0

    def _bridge(self, path: str, timeout: float = 2) -> requests.Response:
        return requests.get(f"http://127.0.0.1:{self.bridge_port}{path}", timeout=timeout)

    def _start_bridge(self) -> None:
        name = container()
        apptainer.start_instance(name, apptainer.build_image(IMAGES[self.desktop_game]))
        args = [
            "python3",
            f"{_IMAGE_BRIDGE}/bridge.py",
            "--profile",
            f"{_IMAGE_BRIDGE}/profiles/{self.desktop_game}/profile.py",
            "--port",
            str(self.bridge_port),
            # The bridge's own Xvfb: a display number no lane's sandbox uses (they take 99 + lane).
            "--display",
            f":{self.bridge_port}",
            "--workdir",
            "/tmp/bridge-work",
        ]
        line = f"mkdir -p /tmp/bridge-work && nohup {shlex.join(args)} </dev/null >/tmp/bridge.log 2>&1 &"
        subprocess.run(
            apptainer.exec_command(name, ["sh", "-c", line]), check=True, capture_output=True, timeout=60
        )
        deadline = time.monotonic() + BRIDGE_START_S
        last = None
        while time.monotonic() < deadline:
            try:
                if self._bridge("/health").json().get("ok"):
                    return
            except (requests.RequestException, ValueError) as error:
                last = error
            time.sleep(0.5)
        log = subprocess.run(
            apptainer.exec_command(name, ["tail", "-n", "40", "/tmp/bridge.log"]),
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
        ).stdout
        raise RuntimeError(f"the desktop bridge for {self.desktop_game} did not start: {last}\n{log}")

    def provision(self):
        self._start_bridge()
        return super().provision()


class DesktopGameAdapter(GameAdapter):
    """Builds a BridgeGame from a game package that names its desktop game."""

    task_class = BridgeGame
    # Normal speed only: moved on frame by frame, a game gets about 0.3 s in a real second, too
    # slow for a world tempo. tide has one declaration for that, so the token and pause clocks go
    # too.
    capabilities = replace(GameAdapter.capabilities, pause=False, advance=False)

    def load_task(self, source: TaskSource) -> BridgeGame:
        task = super().load_task(source)
        path = source.directory / TASK_CONFIG
        definition = load_definition(path)
        game = definition.get("desktop_game")
        if game not in GAMES:
            raise ValueError(f"{path}: [metadata] desktop_game must be one of {sorted(GAMES)}")
        if definition.get("bridge_base_port") != GAMES[game]:
            raise ValueError(f"{path}: [metadata] bridge_base_port must be {GAMES[game]} for {game}")
        task.desktop_game = game
        task.bridge_port = isolated_task_port(GAMES[game])
        return task

    def execution_sources(self) -> tuple[Path, ...]:
        return (*super().execution_sources(), Path(__file__), _BRIDGE / "bridge.py", _BRIDGE / "profiles")

    def ports(self) -> tuple[int, ...]:
        return tuple(GAMES.values())

    def images(self) -> tuple[ImageSpec, ...]:
        return tuple(IMAGES.values())
