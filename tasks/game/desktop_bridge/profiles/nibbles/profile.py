"""GNOME Nibbles 4.2.2 for the desktop bridge (../_desktop_bridge/bridge.py): how to start a game,
bring it to the start of play, which input the agent may send, and how to read the result.

Runs inside the image nibbles.def builds (Debian trixie's gnome-nibbles 1:4.2.2-1), under the GLib
step clock (../_desktop_bridge/stepclock/stepclock_glib.c). Nibbles shows the score and lives but
not how many bonuses a worm ate, so the result is read from the game's own event: the step clock
reports each emission of Nibbles's ``bonus-applied`` signal (nibbles-game.vala, emitted when a
worm eats a bonus) with the bonus's type and the worm's number.
"""

from __future__ import annotations

import re
from pathlib import Path

NAME = "nibbles"
SCREEN = (1280, 720)
SHIM = "/opt/desktop-bridge/stepclock/stepclock_glib.so"
# The session bus's address without the random guid dbus-run-session adds: GLib staggers its
# one-second timers (the countdown) by a hash of this address, so it must be the same in every
# episode. The user folder is /work/user in the bridge (serve.sh).
BUS = "unix:path=/work/user/bus"
ENV = {
    "GDK_BACKEND": "x11",
    "GSK_RENDERER": "cairo",  # software drawing, the same pixels on every host
    "GSETTINGS_BACKEND": "keyfile",
    "GTK_A11Y": "none",
    "NO_AT_BRIDGE": "1",
    "LIBGL_ALWAYS_SOFTWARE": "1",
    "STEPCLOCK_EXE": "gnome-nibbles",  # dbus-run-session and its bus are not stepped
    "STEPCLOCK_SIGNALS": "bonus-applied",
}

# The games a task may ask for: Nibbles's start level, the number of computer worms, the regular
# bonuses the player's worm must eat, and the episode seconds allowed. With --start Nibbles plays
# the levels in order from the start level (its "progress" setting is applied only through its
# setup screens), so a level ends when all its regular bonuses are eaten, by any worm.
LEVELS = {
    "l1_solo": {"start_level": 1, "ai": 0, "eat": 3, "limit_s": 120},
    "l10_solo": {"start_level": 10, "ai": 0, "eat": 2, "limit_s": 120},
    "l1_ai2": {"start_level": 1, "ai": 2, "eat": 3, "limit_s": 120},
}
SPEED = 2  # Nibbles's default ("4 for slow")

# X keysyms of the keys the agent may press: the player's worm's own keys (the arrows, the
# defaults of org.gnome.Nibbles.worm0). Pause (Ctrl+P, Pause), new game (Ctrl+N), back (Escape),
# the menu (F10, Menu), help (F1) and quit (Ctrl+Q) are refused.
_KEYS = {"ArrowLeft": 0xFF51, "ArrowUp": 0xFF52, "ArrowRight": 0xFF53, "ArrowDown": 0xFF54}

# Bonus.eType (boni.vala): REGULAR is 0.
REGULAR = 0
# The text Nibbles shows when a level's regular bonuses are all eaten (nibbles-window.vala).
_LEVEL_DONE = re.compile(r"Level \d+ Completed!")


def _keyfile(level) -> str:
    """Nibbles's settings for the game (data/org.gnome.Nibbles.gschema.xml), in GLib's keyfile
    settings backend's format."""
    spec = LEVELS[level]
    w, h = SCREEN
    values = {
        "first-run": "false",
        "start-level": spec["start_level"],
        "speed": SPEED,
        "players": 1,
        "ai": spec["ai"],
        "fakes": "false",
        "sound": "false",
        "three-dimensional-view": "false",
        "window-width": w,
        "window-height": h,
        "window-is-maximized": "false",
    }
    return "[org/gnome/nibbles]\n" + "".join(f"{k}={v}\n" for k, v in values.items())


def command(level, userdir: Path):
    config = userdir / "config"
    (config / "glib-2.0" / "settings").mkdir(parents=True, exist_ok=True)
    (config / "glib-2.0" / "settings" / "keyfile").write_text(_keyfile(level), encoding="utf-8")
    for sub in ("data", "cache", "runtime"):
        (userdir / sub).mkdir(mode=0o700, exist_ok=True)
    bus_config = userdir / "bus.conf"
    bus_config.write_text(
        "<!DOCTYPE busconfig PUBLIC '-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN'\n"
        " 'http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd'>\n"
        f"<busconfig><type>session</type><listen>{BUS}</listen><auth>EXTERNAL</auth>\n"
        '<policy context="default"><allow send_destination="*" eavesdrop="true"/>'
        '<allow eavesdrop="true"/><allow own="*"/></policy></busconfig>\n',
        encoding="utf-8",
    )
    return [
        "env",
        f"HOME={userdir}",
        f"XDG_CONFIG_HOME={config}",
        f"XDG_DATA_HOME={userdir / 'data'}",
        f"XDG_CACHE_HOME={userdir / 'cache'}",
        f"XDG_RUNTIME_DIR={userdir / 'runtime'}",
        "dbus-run-session",
        f"--config-file={bus_config}",
        "--",
        "env",
        f"DBUS_SESSION_BUS_ADDRESS={BUS}",
        "/usr/games/gnome-nibbles",
        "--start",
        "--mute",
    ]


def blocked_rects(w, h):
    """No mouse input: the worm is steered with the keyboard, and the header bar holds the new
    game, pause and menu buttons. The page drops every click (refuse_button)."""
    return []


def refuse_button(button, x, y, w, h):
    return "keyboard only: mouse buttons are not allowed"


def key_symbol(key, code):
    return _KEYS.get(key)


def setup(episode, level):
    """From launch to the start of play. With --start Nibbles opens on the game and counts down
    3, 2, 1 (one-second timers); the worms start moving when it reaches 0. The setup runs the
    game through the countdown and holds it at the first moment of play: episode time 0. The
    pointer rests in the middle of the window (Xvfb has no window manager; the window under the
    pointer has the keyboard)."""
    w, h = SCREEN
    episode.run_frames(30)
    episode.run_frames(2, [f"M {w // 2} {h // 2}"])
    for _ in range(40):  # 4 s of game time, in frames, through the countdown
        episode.jump(100)
    episode.game.signals.clear()
    spec = LEVELS[level]
    return {
        "start_level": spec["start_level"],
        "ai_worms": spec["ai"],
        "bonuses_to_eat": spec["eat"],
        "time_limit_s": spec["limit_s"],
    }


def _props(arg):
    """'Bonus x=3 etype=0 fake=0' -> ('Bonus', {'x': 3, 'etype': 0, 'fake': 0})."""
    name, *pairs = arg.split()
    out = {}
    for pair in pairs:
        key, _, value = pair.partition("=")
        try:
            out[key] = int(value)
        except ValueError:
            continue
    return name, out


def eaten(signals):
    """Bonuses eaten, from Nibbles's bonus-applied signals: (player's regular bonuses, all
    bonuses by worm number)."""
    mine, by_worm = 0, {}
    for record in signals:
        if record[0] != "bonus-applied" or len(record) < 3:
            continue
        _, bonus = _props(record[1])
        _, worm = _props(record[2])
        wid = worm.get("id")
        by_worm[wid] = by_worm.get(wid, 0) + 1
        if wid == 0 and bonus.get("etype") == REGULAR and not bonus.get("fake"):
            mine += 1
    return mine, by_worm


def live_state(episode):
    """What the page shows while the game runs: the regular bonuses the player's worm has eaten."""
    mine, by_worm = eaten(episode.game.signals)
    return {"eaten": mine, "eaten_by_worm": {str(k): v for k, v in by_worm.items()}}


def read_result_episode(episode, level):
    """The game's result once it is decided, None while it runs: "eaten" when the player's worm
    has eaten the task's number of regular bonuses, "game_over" when Nibbles shows "Game Over!"
    (the player's worm has no lives left), "level_completed" when Nibbles ends the level (its
    regular bonuses are all eaten, by the computer worms too), "time_up" when the task's time ran
    out first."""
    spec = LEVELS[level]
    mine, by_worm = eaten(episode.game.signals)
    labels = episode.game.labels
    game_ms = episode.game.ticks - episode.base_ticks
    status = None
    if mine >= spec["eat"]:
        status = "eaten"
    elif any(text in ("Game Over!", "Congratulations!") for text in labels.values()):
        status = "game_over"
    elif any(_LEVEL_DONE.fullmatch(text) for text in labels.values()):
        status = "level_completed"  # the level's bonuses ran out before the player ate enough
    elif game_ms >= spec["limit_s"] * 1000:
        status = "time_up"
    if status is None:
        return None
    return {
        "source": "nibbles bonus-applied",
        "status": status,
        "eaten": mine,
        "bonuses_to_eat": spec["eat"],
        "eaten_by_worm": {str(k): v for k, v in by_worm.items()},
    }
