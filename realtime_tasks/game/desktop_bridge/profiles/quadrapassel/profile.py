"""Quadrapassel 51.1 for the desktop bridge (../_desktop_bridge/bridge.py): how to start a game,
bring it to the start of play, which input the agent may send, and how to read the result.

Runs inside the image quadrapassel.def builds (Debian forky's quadrapassel 1:51.1-1), under the
GLib step clock (../_desktop_bridge/stepclock/stepclock_glib.c). Quadrapassel keeps no record of a
game it can be read from, so the result is read from what it shows: the Rows counter beside the
board and the "Game Over" text over it, as the step clock reports the game's labels.
"""

from __future__ import annotations

from pathlib import Path

NAME = "quadrapassel"
SCREEN = (1280, 720)
SHIM = "/opt/desktop-bridge/stepclock/stepclock_glib.so"
ENV = {
    "GDK_BACKEND": "x11",
    "GSK_RENDERER": "cairo",  # software drawing, the same pixels on every host
    "GSETTINGS_BACKEND": "keyfile",
    "GTK_A11Y": "none",
    "NO_AT_BRIDGE": "1",
    "LIBGL_ALWAYS_SOFTWARE": "1",
    "ALSOFT_DRIVERS": "null",  # OpenAL's silent output: Quadrapassel stops without a sound device
    "STEPCLOCK_EXE": "quadrapassel",  # dbus-run-session and its bus are not stepped
}

# The games a task may ask for. "difficulty" d starts the game at level d + 1 (game.vala, level)
# and fills the bottom d rows with random blocks, each row with a gap (Game (), new_game ()). "seed" is
# Quadrapassel's own fixed-seed setting (use-seed). "lines" is the number of rows to clear,
# "limit_s" the episode seconds allowed.
LEVELS = {
    "d0_seed42": {"difficulty": 0, "seed": 42, "difficult_blocks": False, "lines": 4, "limit_s": 180},
    "d5_seed7": {"difficulty": 5, "seed": 7, "difficult_blocks": False, "lines": 3, "limit_s": 120},
    "d1_difficult": {"difficulty": 1, "seed": 3, "difficult_blocks": True, "lines": 3, "limit_s": 180},
}

# X keysyms of the keys the agent may press (quadrapassel.vala, key_press_event_cb): the arrows
# move, rotate (Up) and drop faster (Down), Space drops, Q and E rotate, H holds the piece. Pause
# (P, Pause), Return (a new game once one is over), the letter aliases W, A, S, D, every
# Ctrl shortcut (new game, preferences, quit) and the function keys (help, menu) are refused.
_KEYS = {
    "ArrowLeft": 0xFF51,
    "ArrowUp": 0xFF52,
    "ArrowRight": 0xFF53,
    "ArrowDown": 0xFF54,
    " ": 0x20,
    "q": 0x71,
    "e": 0x65,
    "h": 0x68,
}
_CODES = {"Space": " ", "KeyQ": "q", "KeyE": "e", "KeyH": "h"}
RETURN = 0xFF0D


def _keyfile(level) -> str:
    """Quadrapassel's settings for the game (data/org.gnome.Quadrapassel.gschema.xml), in GLib's
    keyfile settings backend's format."""
    spec = LEVELS[level]
    w, h = SCREEN
    values = {
        "difficulty": spec["difficulty"],
        "use-seed": "true",
        "seed": f"uint32 {spec['seed']}",
        "pick-difficult-blocks": "true" if spec["difficult_blocks"] else "false",
        "do-preview": "true",
        "show-shadow": "true",
        "rotate-counter-clock-wise": "true",
        "sound": "false",
        "window-width": w,
        "window-height": h,
        "window-is-maximized": "false",
    }
    return "[org/gnome/Quadrapassel]\n" + "".join(f"{k}={v}\n" for k, v in values.items())


def command(level, userdir: Path):
    config = userdir / "config"
    (config / "glib-2.0" / "settings").mkdir(parents=True, exist_ok=True)
    (config / "glib-2.0" / "settings" / "keyfile").write_text(_keyfile(level), encoding="utf-8")
    for sub in ("data", "cache", "runtime"):
        (userdir / sub).mkdir(mode=0o700, exist_ok=True)
    return [
        "env",
        f"HOME={userdir}",
        f"XDG_CONFIG_HOME={config}",
        f"XDG_DATA_HOME={userdir / 'data'}",
        f"XDG_CACHE_HOME={userdir / 'cache'}",
        f"XDG_RUNTIME_DIR={userdir / 'runtime'}",
        "dbus-run-session",
        "--",
        "/usr/games/quadrapassel",
    ]


def blocked_rects(w, h):
    """No mouse input at all: a click on the board rotates or drops, and the header bar holds
    the pause, new game and menu buttons. The whole screen is blocked."""
    if not (w and h):
        return []
    return [{"x": 0, "y": 0, "w": w, "h": h, "why": "keyboard only"}]


def refuse_button(button, x, y, w, h):
    return "keyboard only: mouse buttons are not allowed"


def key_symbol(key, code):
    if key in _KEYS:
        return _KEYS[key]
    if isinstance(key, str) and len(key) == 1 and key.lower() in _KEYS and key.lower().isalpha():
        return _KEYS[key.lower()]
    if code in _CODES:
        return _KEYS[_CODES[code]]
    return None


def setup(episode, level):
    """From launch to the start of play, with the game's clock at the first piece.

    Quadrapassel opens with no game. The pointer goes to the middle of the window (Xvfb has no
    window manager, so the window under the pointer has the keyboard, and Quadrapassel pauses
    whenever its window loses it) and Return starts a new game with the settings above. The
    game is held there; the episode's first frame shows the first piece at the top."""
    w, h = SCREEN
    episode.run_frames(90)
    episode.run_frames(2, [f"M {w // 2} {h // 2}"])
    episode.run_frames(1, [f"K {RETURN} 1 0"])
    episode.run_frames(1, [f"K {RETURN} 0 0"])
    episode.run_frames(2)
    spec = LEVELS[level]
    return {
        "difficulty": spec["difficulty"],
        "seed": spec["seed"],
        "difficult_blocks": spec["difficult_blocks"],
        "lines_to_clear": spec["lines"],
        "time_limit_s": spec["limit_s"],
        "start_labels": dict(episode.game.labels),
    }


def _number(text):
    try:
        return int(str(text).strip())
    except (TypeError, ValueError):
        return None


def counters(labels):
    """Quadrapassel's own counters, as it shows them beside the board (quadrapassel.vala,
    update_score(): score, level and rows destroyed)."""
    return {
        "rows": _number(labels.get("Rows")),
        "score": _number(labels.get("Score")),
        "level": _number(labels.get("Level")),
        "game_over": any(text == "Game Over" for text in labels.values()),
    }


def read_result_episode(episode, level):
    """The game's result once it is decided, None while it runs: "cleared" when Quadrapassel's
    Rows counter reaches the task's count, "game_over" when Quadrapassel shows "Game Over" (the
    stack reached the top), "time_up" when the task's time ran out first."""
    spec = LEVELS[level]
    now = counters(episode.game.labels)
    game_ms = episode.game.ticks - episode.base_ticks
    status = None
    if now["rows"] is not None and now["rows"] >= spec["lines"]:
        status = "cleared"
    elif now["game_over"]:
        status = "game_over"
    elif game_ms >= spec["limit_s"] * 1000:
        status = "time_up"
    if status is None:
        return None
    return {"source": "quadrapassel labels", "status": status, **now, "lines_to_clear": spec["lines"]}
