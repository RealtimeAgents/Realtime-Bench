"""Pingus 0.7.6 for the desktop bridge (../_desktop_bridge/bridge.py): how to start a level, bring
it to the start of play, which input the agent may send, and how to read the level's result.

Runs inside the image pingus.def builds (Debian trixie's pingus 0.7.6-6+b1).
"""

from __future__ import annotations

import re
from pathlib import Path

NAME = "pingus"
SCREEN = (1280, 720)
DATA = Path("/usr/share/games/pingus/data")
HERE = Path(__file__).resolve().parent
# The controller without the pause, fast-forward, single-step, armageddon and escape bindings.
CONTROLLER = HERE / "controller.scm"
ENV = {"SDL_VIDEODRIVER": "dummy"}  # the step clock takes the picture from the surface; nobody looks at a window

# The levels a task may ask for: task level id -> file under data/levels.
LEVELS = {
    "jungle1": "jungle/jungle1.pingus",
    "digger-tutorial-grumbel": "xskat/ok/digger-tutorial-grumbel.pingus",
    "crystal1": "crystal/crystal1.pingus",
    "stone2-marcotte": "xskat/new/stone2-marcotte.pingus",
}

# Pingus counts world time in ticks of globals::game_speed milliseconds (20 by default).
TICK_MS = 20

# SDL 1.2 key symbols of the keys the agent may press: the arrow keys scroll, 1 to 0 pick an
# action, Tab picks the next action. Pause (P), fast-forward (F, Space), single step (S),
# armageddon (A), Escape, the keypad speed keys and the debug keys are refused.
_KEYS = {
    "ArrowUp": 273,
    "ArrowDown": 274,
    "ArrowRight": 275,
    "ArrowLeft": 276,
    "Tab": 9,
    **{str(d): 48 + d for d in range(10)},
}
# Mouse buttons: 1 primary (apply the action, press buttons), 3 secondary, 4 and 5 the wheel
# (previous and next action).
_BUTTONS = {1, 3, 4, 5}


def command(level, userdir: Path):
    return [
        "/usr/lib/games/pingus/pingus",
        "--datadir", str(DATA),
        "--window",
        "--geometry", f"{SCREEN[0]}x{SCREEN[1]}",
        "--disable-sound",
        "--disable-music",
        "--software-cursor",
        "--no-auto-scrolling",
        "--no-cfg-file",
        "--userdir", str(userdir),
        "--controller", str(CONTROLLER),
        str(DATA / "levels" / LEVELS[level]),
    ]  # fmt: skip


def blocked_rects(w, h):
    """The pause, fast-forward and armageddon buttons: three 40-pixel buttons at the bottom right,
    from (w - 120, h - 62) (game_session.cpp)."""
    if not (w and h):
        return []
    return [{"x": w - 120, "y": h - 62, "w": 120, "h": 62, "why": "pause, fast-forward, armageddon"}]


def refuse_button(button, x, y, w, h):
    if button not in _BUTTONS:
        return "mouse button not allowed"
    for r in blocked_rects(w, h):
        if r["x"] <= x < r["x"] + r["w"] and r["y"] <= y < r["y"] + r["h"]:
            return "blocked button: " + r["why"]
    return None


def key_symbol(key, code):
    if key in _KEYS:
        return _KEYS[key]
    if isinstance(code, str) and code.startswith("Digit") and code[5:] in _KEYS:
        return _KEYS[code[5:]]
    return None


def level_head(level):
    """The level file's head: its name, pingus, the number to save, the time limit, the actions."""
    text = (DATA / "levels" / LEVELS[level]).read_text(encoding="utf-8", errors="replace")
    head = text.split("(objects", 1)[0]

    def number(field):
        m = re.search(rf"\({field}\s+(-?\d+)\)", head)
        return int(m.group(1)) if m else None

    name = re.search(r'\(levelname\s+"([^"]*)"', head)
    actions = {}
    block = re.search(r"\(actions(.*?)\)\s*\)", head, re.S)
    if block:
        actions = {k: int(v) for k, v in re.findall(r"\((\w+)\s+(\d+)", block.group(1))}
    limit = number("time")
    return {
        "level_name": name.group(1) if name else level,
        "pingus": number("number-of-pingus"),
        "to_save": number("number-to-save"),
        "time_limit_ticks": limit,
        "time_limit_s": None if limit in (None, -1) else limit * TICK_MS / 1000,
        "actions": actions,
    }


def setup(episode, level):
    """From launch to the start of play, with the level's world at time 0.

    Let the level's start screen come up and press its Play button (start_screen.cpp: x = w/2 +
    245, y = h/2 + 150). The game then fades into the level for 0.5 s of its clock, and its main
    loop would hand the fade's time to the world at the first update (screen_manager.cpp). So the
    clock jumps 1.1 s instead: the fade ends at once, and the main loop drops a frame that took
    more than one second ("ignoring and doing frameskip"). The next frame updates the world by 0
    ms and is the episode's first; the bridge holds the game there."""
    w, h = SCREEN
    episode.run_frames(60)
    episode.click(w // 2 + 245 + 30, h // 2 + 150 + 10)
    episode.jump(1100)
    episode.jump(1100)
    return level_head(level)


_ENTRY = re.compile(
    r'\(filename\s+"([^"]*)"\)\s*\(status\s+"([^"]*)"\)\s*\(time\s+(-?\d+)\)\s*'
    r"\(saved-pingus\s+(-?\d+)\)",
    re.S,
)


def read_result(userdir: Path, level):
    """The level's result, once Pingus has written it at the level's end
    (game_session.cpp: Savegame(resname, FINISHED if saved >= needed else ACCESSIBLE, used time,
    saved)); None while the level runs. The user folder is new for every episode."""
    path = userdir / "savegames" / "savegames.scm"
    try:
        text = path.read_text(encoding="utf-8")
    except (FileNotFoundError, UnicodeDecodeError):
        return None
    match = _ENTRY.search(text)
    if not match:
        return None
    filename, status, used, saved = match.groups()
    return {
        "source": "savegames.scm",
        "filename": filename,
        "status": status,
        "time_ticks": int(used),
        "saved": int(saved),
    }
