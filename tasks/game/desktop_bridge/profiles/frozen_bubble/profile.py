"""Frozen Bubble 2.212 for the desktop bridge (../_desktop_bridge/bridge.py): how to start a level,
bring it to the start of play, which input the agent may send, and how to read the result.

Runs inside the image frozen_bubble.def builds (Debian trixie's frozen-bubble 2.212-13+b1, Perl with
SDL 1.2), under the SDL 1.2 step clock in its SDL_Delay mode (../_desktop_bridge/stepclock/).
Frozen Bubble writes nothing when a solo level ends; it draws its own panel over the board: the
"win" panel when the last bubble is gone, the "lose" panel when the bubbles reach the bottom
(bin/frozen-bubble, verify_if_end and update_lost). The result is read from the frame: the board's
centre panel is compared with those two images from the game's own data.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

NAME = "frozen_bubble"
SCREEN = (640, 480)
GFX = Path("/usr/share/games/frozen-bubble/gfx")
READS_PIXELS = True  # read_result_episode looks at every frame
ENV = {
    "SDL_VIDEODRIVER": "dummy",
    "STEPCLOCK_DELAY": "advance",  # Frozen Bubble paces its frames with SDL_Delay (fbdelay)
    "PERL_HASH_SEED": "0",  # the same hash order in every episode
    "PERL_PERTURB_KEYS": "0",
}

# The levels a task may ask for: Frozen Bubble's own levels (the default level set, share/levels),
# and the episode seconds allowed.
LEVELS = {
    "level1": {"level": 1, "limit_s": 120},
    "level2": {"level": 2, "limit_s": 120},
    "level20": {"level": 20, "limit_s": 180},
    "level50": {"level": 50, "limit_s": 180},
}

# SDL 1.2 key symbols of the keys the agent may press: Frozen Bubble's own keys for player 1
# (bin/frozen-bubble: left, right, fire = Up, center = Down). Escape (quit to the menu), Pause, P,
# F11 (full screen) and Print (record) are refused.
_KEYS = {"ArrowLeft": 276, "ArrowRight": 275, "ArrowUp": 273, "ArrowDown": 274}
# Frozen Bubble looks at which keys are down once per 20 ms frame, so a program's instant tap would be
# lost (Up would not shoot). Every press lasts two of its frames at least, like a person's short tap.
MIN_PRESS_MS = 40

# Where Frozen Bubble draws the panel in a solo game ($POS{centerpanel}, lib/Games/FrozenBubble/Stuff.pm).
PANEL_XY = (149, 190)
_panels = {}


def command(level, userdir: Path):
    return [
        "env",
        f"HOME={userdir}",
        "/usr/games/frozen-bubble",
        "--no-sound",
        "--no-fullscreen",
        "--level",
        str(LEVELS[level]["level"]),
    ]


def blocked_rects(w, h):
    """No mouse input: the game is played with the keyboard only."""
    return []


def refuse_button(button, x, y, w, h):
    return "keyboard only: mouse buttons are not allowed"


def key_symbol(key, code):
    return _KEYS.get(key)


def setup(episode, level):
    """From launch to the start of play. With --level Frozen Bubble starts the level directly;
    the setup runs it until the board is drawn and holds it there: episode time 0."""
    episode.run_frames(60)
    spec = LEVELS[level]
    return {"level_number": spec["level"], "time_limit_s": spec["limit_s"]}


def _panel(name):
    """One of Frozen Bubble's panel images as RGB and its opaque mask."""
    if name not in _panels:
        from PIL import Image

        image = Image.open(GFX / name).convert("RGBA")
        data = np.asarray(image)
        _panels[name] = (data[:, :, :3].astype(np.int16), data[:, :, 3] == 255)
    return _panels[name]


def panel_match(rgb, name):
    """The share of the panel's opaque pixels the frame shows (within a small tolerance)."""
    ref, opaque = _panel(name)
    x, y = PANEL_XY
    h, w = opaque.shape
    region = rgb[y : y + h, x : x + w].astype(np.int16)
    if region.shape[:2] != (h, w) or not opaque.any():
        return 0.0
    close = (np.abs(region - ref) <= 8).all(axis=2)
    return float(close[opaque].mean())


def read_result_episode(episode, level):
    """The level's result once it is decided, None while it runs: "won" when Frozen Bubble shows
    its win panel, "lost" when it shows its lose panel, "time_up" when the task's time ran out."""
    spec = LEVELS[level]
    game = episode.game
    if game.frame is None:
        return None
    rgb = game.rgb()
    status = None
    if panel_match(rgb, "win_panel_1player.png") >= 0.9:
        status = "won"
    elif panel_match(rgb, "lose_panel.png") >= 0.9:
        status = "lost"
    elif game.ticks - episode.base_ticks >= spec["limit_s"] * 1000:
        status = "time_up"
    if status is None:
        return None
    return {"source": "frozen bubble panel", "status": status, "level_number": spec["level"]}
