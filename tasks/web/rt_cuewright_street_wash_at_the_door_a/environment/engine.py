"""Cuewright's JSON world, documented workspace commands, and episode interface."""

from __future__ import annotations

import copy
import math
import re

from . import generators, rtcore, transport

ENV_ID = "cuewright"
CLOCK_FIELDS = ("clock", "live")
STALE_MESSAGE = "The workspace changed. Review the current state and try again."

PARAMS = {
    "time_scale": {"default": 1, "unit": "product s per es", "class": "rule", "doc": "Product time runs in real seconds."},
    "ambient_calls": {
        "default": True,
        "choices": [True, False],
        "unit": "boolean",
        "class": "scenario",
        "doc": "Include the seeded stage-management calls in the excerpt.",
    },
    "relay_visible": {
        "default": True,
        "choices": [True, False],
        "unit": "boolean",
        "class": "scenario",
        "doc": "Render the external booth relay. Playback changes have no toast.",
    },
}

DEFAULT_SETTINGS = {
    "minimum_go": 0,
    "require_key_up": True,
    "panic_seconds": 1,
    "auto_number": True,
    "number_increment": 1,
    "auto_load_new": False,
    "lock_playhead": False,
    "reverse_active": False,
}
SETTING_NUMBERS = {"minimum_go": (0, 60), "panic_seconds": (0, 60), "number_increment": (0.001, 1000)}
DEFAULT_SHORTCUTS = {
    "go": "Space",
    "load_selected": "L",
    "panic_selected": "S",
    "pause_selected": "P",
    "pause_all": "[",
    "resume_all": "]",
    "edit_number": "N",
    "edit_name": "Q",
    "edit_notes": "O",
    "edit_target": "T",
    "edit_pre_wait": "E",
    "edit_duration": "D",
    "edit_post_wait": "W",
    "edit_continue": "C",
    "flag_cue": "F",
}

CONTINUE_MODES = ("none", "auto_continue", "auto_follow")
CHOICE_FIELDS = {
    "continue_mode": CONTINUE_MODES,
    "color": generators.COLORS,
    "color2": generators.COLORS,
    "retrigger": ("ignore", "panic"),
    "fade_scope": ("peers", "list", "workspace"),
}
EDITABLE = (
    "number",
    "name",
    "target",
    "duration",
    "pre_wait",
    "post_wait",
    "continue_mode",
    "notes",
    "color",
    "color2",
    "flagged",
    "auto_load",
    "armed",
    "skip_disarmed",
    "retrigger",
    "stop_target",
    "fade_others",
    "fade_scope",
    "fade_seconds",
)
TEXT_LIMITS = {"number": 16, "name": 92, "notes": 320}
TIMING_LIMITS = {"duration": (0, 3600), "pre_wait": (0, 3600), "post_wait": (0, 3600), "fade_seconds": (0, 60)}
BOOLEAN_FIELDS = ("flagged", "auto_load", "armed", "skip_disarmed", "stop_target", "fade_others")
SETUP_FIELDS = ("production", "variant", "settings", "shortcuts", "active_list", "playheads", "selected", "active", "loaded", "mode")

COMMANDS = {
    "go": {"args": {}, "ui": "Masthead → GO", "ui_actions": 1, "doc": "Start standby and advance to the next cue or sequence."},
    "move_playhead": {
        "args": {"cue": "cue id"},
        "ui": "Cue list → status column",
        "ui_actions": 1,
        "doc": "Set standby; the selection follows when locked.",
    },
    "select_cue": {
        "args": {"cue": "cue id"},
        "ui": "Cue list → cue name",
        "ui_actions": 1,
        "doc": "Select a cue; standby follows when locked.",
    },
    "activate_list": {
        "args": {"list": "cue list id"},
        "ui": "Sidebar → Lists and Carts → list",
        "ui_actions": 2,
        "doc": "Make that list the one GO controls.",
    },
    "load_selected": {
        "args": {},
        "ui": "With a cue selected, press its Load Last Selected key",
        "ui_actions": 1,
        "doc": "Load the most recent selection and place the playhead on it.",
    },
    "panic_cue": {
        "args": {"cue": "active cue id"},
        "ui": "Active Cues → X on that cue",
        "ui_actions": 1,
        "doc": "Fade just that cue; a repeated panic during the fade is a hard stop.",
    },
    "pause_cue": {
        "args": {"cue": "active cue id"},
        "ui": "Active Cues → pause/resume on that cue",
        "ui_actions": 1,
        "doc": "Pause or resume the matching playback.",
    },
    "panic_all": {"args": {}, "ui": "Sidebar → Panic", "ui_actions": 1, "doc": "Panic all cues; already fading cues hard-stop."},
    "pause_all": {"args": {}, "ui": "Sidebar → Pause All", "ui_actions": 1, "doc": "Pause running cues across all lists."},
    "resume_all": {"args": {}, "ui": "Sidebar → Resume All", "ui_actions": 1, "doc": "Resume paused cues across all lists."},
    "reset": {"args": {}, "ui": "Sidebar → Reset", "ui_actions": 1, "doc": "Hard stop all; return each list to its first cue and load it."},
    "set_mode": {
        "args": {"mode": "'edit' or 'show'"},
        "ui": "Footer → Edit or Show",
        "ui_actions": 1,
        "doc": "Show mode disables authoring while keeping playback available.",
    },
    "set_general": {
        "args": {"changes": "mapping of settings keys to typed values"},
        "ui": "Gear → General → field → Done",
        "ui_actions": 3,
        "doc": "Save all changed workspace settings atomically.",
    },
    "set_shortcut": {
        "args": {"action": "keyboard action id", "key": "key string, or null to clear"},
        "ui": "Gear → Controls → Keyboard assignment → press key or clear → Done",
        "ui_actions": 4,
        "doc": "Set one supported keyboard assignment or clear it.",
    },
    "edit_cue": {
        "args": {"cue": "cue id", "field": "editable cue field", "value": "typed field value"},
        "ui": "Inspector → checkbox or field",
        "ui_actions": 1,
        "doc": "Edit an active-list cue. Timing edits apply on its next run.",
    },
    "add_cue": {
        "args": {"kind": "supported cue kind"},
        "ui": "Masthead → cue type",
        "ui_actions": 1,
        "doc": "Insert after the selected cue or group; initialize with workspace defaults.",
    },
}

EVENTS = {
    "STANDBY_CALL": {
        "source": "timeline",
        "args": {"cue": "cue id", "text": "optional spoken text"},
        "requires": "The cue exists.",
        "doc": "The stage manager calls standby.",
    },
    "GO_CALL": {
        "source": "timeline",
        "args": {"cue": "cue id", "text": "optional spoken text"},
        "requires": "The cue exists.",
        "doc": "The stage manager places a GO call; it does not operate playback.",
    },
    "STAGE_ACTION": {
        "source": "timeline",
        "args": {"cue": "optional cue id", "text": "description of the actual action"},
        "requires": "Stage action has text.",
        "doc": "A physical action, line, or scene change takes place.",
    },
    "PLAYHEAD_SHIFTED": {
        "source": "timeline",
        "args": {"cue": "cue id"},
        "requires": "The cue exists.",
        "doc": "A console action puts that list on a different standby, quietly.",
    },
    "EXTERNAL_CUE_START": {
        "source": "timeline",
        "args": {"cue": "cue id", "advance": "optional boolean"},
        "requires": "The cue exists.",
        "doc": "A cue-specific trigger or handoff outside the user's GO.",
    },
    "CONSOLE_UPDATE": {
        "source": "internal",
        "args": {"cue": "cue id", "action": "shift or start", "advance": "boolean"},
        "doc": "Apply an external console action with stable ordering at a tie.",
    },
    "CUE_ACTION": {
        "source": "internal",
        "args": {"cue": "cue id", "run": "run number"},
        "requires": "Same run waiting.",
        "doc": "Pre-wait expires and the cue begins its action.",
    },
    "CUE_COMPLETED": {
        "source": "internal",
        "args": {"cue": "cue id", "run": "run number"},
        "requires": "Same run playing.",
        "doc": "Action time elapses and the cue ends naturally.",
    },
    "PANIC_COMPLETED": {
        "source": "internal",
        "args": {"cue": "cue id", "run": "run number"},
        "requires": "Same run fading.",
        "doc": "The panic fade ends and stops that playback.",
    },
    "CONTINUE_CUE": {
        "source": "internal",
        "args": {"cue": "source cue id", "run": "run number", "next": "following cue id"},
        "requires": "The continuation is pending and unfrozen.",
        "doc": "Trigger the next cue in the sequence.",
    },
    "GO_REARMED": {
        "source": "internal",
        "args": {"until": "absolute deadline s"},
        "requires": "The same GO protection is active.",
        "doc": "The documented minimum time between GOs has elapsed.",
    },
    "CUE_TRIGGERED": {
        "source": "derived",
        "args": {"cue": "cue id", "run": "run number", "source": "trigger source"},
        "doc": "A playback instance was created, including a possible pre-wait.",
    },
    "CUE_STARTED": {
        "source": "derived",
        "args": {"cue": "cue id", "run": "run number", "source": "trigger source"},
        "doc": "The run began its actual armed action.",
    },
    "CUE_PAUSED": {
        "source": "derived",
        "args": {"cue": "cue id", "run": "run number", "phase": "waiting or playing"},
        "doc": "The run froze in its current playback phase.",
    },
    "CUE_RESUMED": {
        "source": "derived",
        "args": {"cue": "cue id", "run": "run number", "phase": "waiting or playing"},
        "doc": "The run resumed the phase it was paused in.",
    },
    "CUE_ENDED": {
        "source": "derived",
        "args": {"cue": "cue id", "run": "run number", "reason": "completion or stop cause"},
        "doc": "The playback instance ended.",
    },
    "CUE_LOADED": {
        "source": "derived",
        "args": {"cue": "cue id", "source": "load source"},
        "doc": "A cue has been loaded at its start position.",
    },
    "PLAYHEAD_MOVED": {
        "source": "derived",
        "args": {"list": "list id", "cue": "cue id or null", "source": "movement cause"},
        "doc": "The list's standby changed.",
    },
}


def _edges(sources, target, cause):
    return [{"from": source, "to": target, "cause": cause} for source in sources]


_STOP_PHASES = ("Waiting", "Playing", "Paused", "Fading")

STATE_MACHINES = {
    "playback": {
        "states": ["Idle", "Loaded", "Waiting", "Playing", "Paused", "Fading"],
        "transitions": [
            *_edges(("Idle",), "Loaded", "CUE_LOADED"),
            *_edges(("Loaded", "Idle"), "Waiting", "CUE_TRIGGERED"),
            *_edges(("Waiting",), "Playing", "CUE_ACTION"),
            *_edges(("Waiting", "Playing"), "Paused", "pause_cue"),
            *_edges(("Waiting", "Playing"), "Paused", "pause_all"),
            *_edges(("Waiting", "Playing"), "Paused", "CUE_ACTION"),
            *[
                item
                for phase in ("Waiting", "Playing")
                for cause in ("resume_all", "pause_cue")
                for item in _edges(("Paused",), phase, cause)
            ],
            *[
                item
                for cause in ("panic_cue", "panic_all", "CUE_ACTION")
                for item in _edges(("Waiting", "Playing", "Paused"), "Fading", cause)
            ],
            *_edges(_STOP_PHASES, "Idle", "CUE_ENDED"),
            *_edges(("Loaded",), "Idle", "reset"),
            *_edges(("Loaded",), "Idle", "CUE_ACTION"),
        ],
    },
    "go_guard": {
        "states": ["Ready", "Protected"],
        "transitions": [
            *_edges(("Ready",), "Protected", "go"),
            *_edges(("Protected",), "Ready", "GO_REARMED"),
            *_edges(("Protected",), "Ready", "reset"),
        ],
    },
    "workspace_mode": {
        "states": ["Edit", "Show"],
        "transitions": [*_edges(("Edit",), "Show", "set_mode"), *_edges(("Show",), "Edit", "set_mode")],
    },
    "list_activation": {
        "states": ["Inactive", "Active"],
        "transitions": [*_edges(("Inactive",), "Active", "activate_list"), *_edges(("Active",), "Inactive", "activate_list")],
    },
    "arm": {
        "states": ["Armed", "Disarmed", "Skipped"],
        "transitions": [
            *_edges(("Disarmed", "Skipped"), "Armed", "edit_cue"),
            *_edges(("Armed", "Skipped"), "Disarmed", "edit_cue"),
            *_edges(("Disarmed",), "Skipped", "edit_cue"),
        ],
    },
}


class CommandError(ValueError):
    """A product refusal with a matching code for log readers."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _number(value, limits):
    return type(value) in (int, float) and limits[0] <= value <= limits[1] and math.isfinite(value)


def _in_map(key, mapping):
    return isinstance(key, str) and key in mapping


def _require(condition, code, message):
    if not condition:
        raise CommandError(code, message)


def _validate_settings(changes):
    _require(isinstance(changes, dict), "invalid_setting", "Enter valid workspace settings.")
    for field, value in changes.items():
        _require(_in_map(field, DEFAULT_SETTINGS), "invalid_setting", "This workspace setting does not exist.")
        if field in SETTING_NUMBERS:
            low, high = SETTING_NUMBERS[field]
            _require(_number(value, (low, high)), "invalid_value", f"Enter a value from {low:g} to {high:g}.")
        else:
            _require(type(value) is bool, "invalid_value", "Choose an on or off setting.")


def _validate_shortcuts(shortcuts):
    _require(isinstance(shortcuts, dict), "invalid_key", "Enter valid keyboard shortcuts.")
    for name, key in shortcuts.items():
        _require(_in_map(name, DEFAULT_SHORTCUTS), "invalid_key", "This keyboard shortcut is fixed.")
        allowed = isinstance(key, str) and (key == "Space" or len(key) == 1 and key.isascii() and key.isprintable() and key != " ")
        _require(key is None or allowed, "invalid_key", "Choose a letter, digit, punctuation key or Space.")


def _compatible_target(world, cue, value):
    kind = cue["kind"]
    if value is None:
        return True
    if kind in generators.MEDIA_KINDS:
        return _in_map(value, world["assets"]) and world["assets"][value]["kind"] == kind
    if kind in generators.CUE_TARGET_KINDS:
        return _in_map(value, world["cues"]) and value != cue["id"]
    return False


def _validate_cue_value(world, cue, field, value):
    if field in TEXT_LIMITS:
        _require(
            isinstance(value, str) and len(value) <= TEXT_LIMITS[field],
            "invalid_value",
            f"Enter no more than {TEXT_LIMITS[field]} characters.",
        )
        if field != "notes":
            _require(not any(ord(ch) < 32 for ch in value), "invalid_value", "Enter a single line.")
        if field == "number" and value:
            _require(
                not any(other["number"] == value and other["id"] != cue["id"] for other in world["cues"].values()),
                "number_in_use",
                "Another cue is already using that number.",
            )
    elif field in TIMING_LIMITS:
        low, high = TIMING_LIMITS[field]
        _require(_number(value, (low, high)), "invalid_value", f"Enter a duration from {low:g} to {high:g} seconds.")
    elif field in CHOICE_FIELDS:
        _require(value in CHOICE_FIELDS[field], "invalid_value", "Choose one of the available options.")
    elif field in BOOLEAN_FIELDS:
        _require(type(value) is bool, "invalid_value", "Choose an on or off setting.")
    elif field == "target":
        _require(_compatible_target(world, cue, value), "invalid_target", "Choose a compatible target.")


def _validate_production(world):
    _require(isinstance(world["lists"], dict) and bool(world["lists"]), "invalid_setup", "The workspace needs a cue list.")
    linked = set()
    for list_id, sheet in world["lists"].items():
        _require(
            sheet["id"] == list_id and isinstance(sheet["name"], str) and isinstance(sheet["cue_ids"], list),
            "invalid_setup",
            "Invalid cue list record.",
        )
        seen = set()
        for cid in sheet["cue_ids"]:
            _require(_in_map(cid, world["cues"]) and cid not in linked, "invalid_setup", "Each cue must occur in exactly one list.")
            cue = world["cues"][cid]
            _require(
                cue["id"] == cid and cue["list_id"] == list_id and cue["kind"] in generators.CUE_KINDS,
                "invalid_setup",
                "Cue identity, list or kind is invalid.",
            )
            parent = cue["parent_id"]
            _require(
                parent is None or isinstance(parent, str) and parent in seen and world["cues"][parent]["kind"] == "group",
                "invalid_setup",
                "A parent must be a preceding group in the same list.",
            )
            if parent:
                prior = world["cues"][sheet["cue_ids"][len(seen) - 1]]
                active_ancestors = [prior["id"]]
                while prior["parent_id"]:
                    active_ancestors.append(prior["parent_id"])
                    prior = world["cues"][prior["parent_id"]]
                _require(parent in active_ancestors, "invalid_setup", "Group children must be contiguous.")
            for field in EDITABLE:
                _validate_cue_value(world, cue, field, cue[field])
            _require(
                cue["kind"] not in generators.INSTANT_KINDS or cue["duration"] == 0,
                "invalid_setup",
                "An instantaneous cue must have zero duration.",
            )
            seen.add(cid)
            linked.add(cid)
    _require(linked == set(world["cues"]), "invalid_setup", "Each cue must belong to a list.")
    for ident, asset in world["assets"].items():
        _require(
            asset["id"] == ident
            and asset["kind"] in generators.MEDIA_KINDS
            and isinstance(asset["name"], str)
            and _number(asset["duration"], (0, 3600)),
            "invalid_setup",
            "Invalid media asset.",
        )


def _validate_opening_run(world, spec):
    cid = spec.get("cue")
    _require(_in_map(cid, world["cues"]) and cid not in world["runs"], "invalid_setup", "Invalid or duplicate opening playback.")
    cue = world["cues"][cid]
    _require(not transport.cue_issue(cue) and not transport.skipped(cue), "invalid_setup", "An unavailable cue cannot be playing.")
    phase = spec.get("status", "playing")
    position = spec.get("position", 0)
    suspended = spec.get("paused_from", "playing")
    ordinary = suspended if phase == "paused" else phase
    maximum = (
        60
        if ordinary == "fading"
        else cue["pre_wait"]
        if ordinary == "waiting"
        else cue["duration"] - position
        if _number(position, (0, 3600))
        else -1
    )
    _require(
        phase in ("waiting", "playing", "paused", "fading")
        and suspended in ("waiting", "playing")
        and _number(position, (0, cue["duration"]))
        and _number(spec.get("triggered_at", -position), (-3600, 0))
        and _number(spec.get("remaining", cue["duration"] - position), (0, maximum)),
        "invalid_setup",
        "Invalid phase, time or position in opening playback.",
    )
    return cue


def _order(world):
    world["cue_order"] = {cid: i for i, cid in enumerate(cid for sheet in world["lists"].values() for cid in sheet["cue_ids"])}


def create_world(scenario, rng):
    setup = scenario.get("setup", {})
    if not isinstance(setup, dict) or any(key not in SETUP_FIELDS for key in setup):
        raise ValueError("Unknown workspace setup field.")
    try:
        return _build_world(scenario, setup, rng)
    except (KeyError, TypeError, ArithmeticError) as exc:
        raise ValueError(f"Invalid workspace setup: {exc}") from exc


def _build_world(scenario, setup, rng):
    supplied = setup.get("production")
    production = copy.deepcopy(supplied) if supplied is not None else generators.production(rng, setup.get("variant", 0))
    world = {key: production[key] for key in ("workspace", "lists", "cues", "assets", "editors", "rehearsal")}
    _validate_production(world)
    rtcore.init(world, scenario, PARAMS, EVENTS)
    _require(_number(world["horizon"], (0.001, 300)), "invalid_setup", "The session horizon must be between 0 and 300 seconds.")
    world["list_order"] = list(world["lists"])
    world.update(
        active_list=setup.get("active_list", production["active_list"]),
        mode=setup.get("mode", "edit"),
        last_go=None,
        go_until=None,
        loaded={},
        runs={},
        continuations={},
        run_number=0,
        relay=None,
        next_cue_number=1,
    )
    _require(
        _in_map(world["active_list"], world["lists"]) and world["mode"] in ("edit", "show"),
        "invalid_setup",
        "The opening list or workspace mode is invalid.",
    )
    settings = setup.get("settings", {})
    shortcuts = setup.get("shortcuts", {})
    _validate_settings(settings)
    _validate_shortcuts(shortcuts)
    world["settings"] = DEFAULT_SETTINGS | settings
    world["shortcuts"] = DEFAULT_SHORTCUTS | shortcuts
    shortcuts_live = [key for key in world["shortcuts"].values() if key is not None]
    _require(len(shortcuts_live) == len(set(shortcuts_live)), "invalid_setup", "Opening keyboard assignments must be distinct.")
    heads = production.get("playheads", {}) | setup.get("playheads", {})
    selections = production.get("selected", {}) | setup.get("selected", {})
    _require(
        all(key in world["lists"] for key in (*heads, *selections)), "invalid_setup", "Unknown list in opening playheads or selection."
    )
    for list_id, sheet in world["lists"].items():
        first = next(iter(transport.eligible(world, sheet["cue_ids"])), None)
        head, selected = heads.get(list_id, first), selections.get(list_id, first)
        _require(
            all(key is None or key in sheet["cue_ids"] for key in (head, selected)),
            "invalid_setup",
            "The opening selection must belong to its list.",
        )
        sheet.update(playhead=head, selected=head if world["settings"]["lock_playhead"] else selected)
    _order(world)
    if world["params"]["ambient_calls"]:
        for item in generators.relay_timeline(rng, production.get("ambient_cues", [])):
            _require(item["args"]["cue"] in world["cues"], "invalid_setup", "The booth relay refers to an unknown cue.")
            rtcore.schedule(world, item["at"], item["type"], item["args"], origin=item["id"])
    for spec in setup.get("active", production.get("active", [])):
        transport.seed_run(world, _validate_opening_run(world, spec), spec)
    for cid, offset in setup.get("loaded", {}).items():
        _require(
            _in_map(cid, world["cues"]) and cid not in world["runs"] and _number(offset, (0, world["cues"][cid]["duration"])),
            "invalid_setup",
            "Invalid opening load position.",
        )
        world["loaded"][cid] = offset
    for cid, cue in world["cues"].items():
        if cue["auto_load"] and cid not in world["runs"] and cue["armed"] and not transport.cue_issue(cue):
            world["loaded"].setdefault(cid, 0.0)
    return world


def _external(world, name, args, at):
    cid = args.get("cue")
    if cid is not None and not _in_map(cid, world["cues"]):
        return False, "This cue no longer exists."
    if name in ("PLAYHEAD_SHIFTED", "EXTERNAL_CUE_START"):
        if cid is None:
            return False, "Choose a cue."
        shift = name == "PLAYHEAD_SHIFTED"
        advance = args.get("advance", False)
        if type(advance) is not bool:
            return False, "Invalid console action."
        rtcore.schedule(
            world,
            at,
            "CONSOLE_UPDATE",
            {"cue": cid, "action": "shift" if shift else "start", "advance": advance},
            priority=15 if shift else 10,
            rank=world["cue_order"][cid],
        )
        return True
    text = args.get("text")
    if text is not None and (not isinstance(text, str) or len(text) > 220):
        return False, "Invalid booth message."
    if name != "STAGE_ACTION":
        if cid is None:
            return False, "The call needs a cue."
        cue = world["cues"][cid]
        label = " · ".join(part for part in (cue["number"], cue["name"]) if part) or "Untitled cue"
        text = text or (f"Standby {label}" if name == "STANDBY_CALL" else f"{label} — GO")
    elif not text or not text.strip():
        return False, "The stage action needs a description."
    rank = {"STANDBY_CALL": 1, "GO_CALL": 2, "STAGE_ACTION": 3}
    last = world["relay"]
    current_key = (at, rank[name], world["cue_order"].get(cid, -1), text)
    if not last or current_key >= (last["at"], rank[last["event"]], world["cue_order"].get(last["cue"], -1), last["text"]):
        world["relay"] = {"at": at, "event": name, "cue": cid, "text": text}
    return True


def _event(world, name, args, at):
    if name == "CONSOLE_UPDATE":
        cue = world["cues"][args["cue"]]
        if args["action"] == "shift":
            transport.set_head(world, cue["list_id"], cue["id"], at, "external")
        else:
            if args["advance"]:
                transport.set_head(world, cue["list_id"], transport.next_manual(world, cue), at, "external")
            transport.trigger(world, cue["id"], at, "external")
        return True
    if name in transport.PRIORITIES:
        return transport.apply_timer(world, name, args, at)
    return _external(world, name, args, at)


def advance(world, elapsed):
    rtcore.run(world, elapsed, _event)


def _get_active_list_cue(world, cid):
    _require(
        _in_map(cid, world["cues"]) and world["cues"][cid]["list_id"] == world["active_list"],
        "cue_not_visible",
        "Choose a cue in the current cue list.",
    )
    return world["cues"][cid]


def _go(world, at):
    _require(world["go_until"] is None, "go_protected", "GO ignored. Double-GO protection is active.")
    sheet = world["lists"][world["active_list"]]
    head = sheet["playhead"]
    standby = transport.at_or_next(world, world["cues"][head]) if head else None
    _require(standby is not None, "no_standby", "No cue is standing by.")
    cue = world["cues"][standby]
    transport.set_head(world, world["active_list"], transport.next_manual(world, cue), at, "go")
    transport.trigger(world, standby, at, "go")
    world["last_go"] = at
    interval = world["settings"]["minimum_go"]
    if interval:
        world["go_until"] = at + interval
        rtcore.schedule(world, at + interval, "GO_REARMED", {"until": world["go_until"]}, priority=transport.PRIORITIES["GO_REARMED"])
    return "GO."


def _navigation(world, op, args, at):
    list_id = world["active_list"]
    sheet = world["lists"][list_id]
    if op == "activate_list":
        _require(_in_map(args["list"], world["lists"]), "missing_list", "This cue list is missing.")
        world["active_list"] = args["list"]
        return "Cue list opened."
    if op == "load_selected":
        cid = sheet["selected"]
        _require(cid is not None, "no_selection", "Select a cue to load.")
        _require(cid not in world["runs"], "cue_active", "This cue is already active.")
        cue = world["cues"][cid]
        _require(not transport.cue_issue(cue) and not transport.skipped(cue), "cannot_load", "This cue cannot be loaded.")
        transport.load(world, cid, at, "selected")
        transport.set_head(world, list_id, cid, at, "load")
        return "Cue loaded."
    cid = _get_active_list_cue(world, args["cue"])["id"]
    if op == "select_cue":
        sheet["selected"] = cid
    if op == "move_playhead" or world["settings"]["lock_playhead"]:
        transport.set_head(world, list_id, cid, at, "status" if op == "move_playhead" else "selection")
    return "Playhead moved." if op == "move_playhead" else "Cue selected."


def _playback_control(world, op, args, at):
    if op in ("panic_cue", "pause_cue"):
        cid = args["cue"]
        _require(_in_map(cid, world["runs"]), "cue_inactive", "This cue is no longer active.")
        if op == "panic_cue":
            transport.panic(world, cid, at, world["settings"]["panic_seconds"])
            return "Cue panicked."
        if transport.resume(world, cid, at):
            return "Cue resumed."
        _require(transport.pause(world, cid, at), "cue_fading", "This cue is fading and cannot be paused.")
        return "Cue paused."
    ids = list(world["runs"])
    if op == "panic_all":
        for cid in ids:
            transport.panic(world, cid, at, world["settings"]["panic_seconds"], descendants=False)
        for link in list(world["continuations"].values()):
            transport.finish(world, link["cue"], at, "panic", descendants=False)
        return "Panic All."
    if op == "pause_all":
        for cid in ids:
            transport.pause(world, cid, at)
        return "Pause All."
    if op == "resume_all":
        for cid in ids:
            transport.resume(world, cid, at)
        return "Resume All."
    for cid in ids:
        transport.finish(world, cid, at, "reset", descendants=False)
    for link in list(world["continuations"].values()):
        rtcore.cancel(world, link["timer"])
    world["continuations"].clear()
    world["loaded"].clear()
    rtcore.cancel_where(world, "GO_REARMED")
    world.update(last_go=None, go_until=None)
    for list_id, sheet in world["lists"].items():
        first = next(iter(transport.eligible(world, sheet["cue_ids"])), None)
        transport.set_head(world, list_id, first, at, "reset")
        if first and not transport.cue_issue(world["cues"][first]):
            transport.load(world, first, at, "reset")
    return "Workspace reset."


def _touch(world, at, cue=None):
    world["workspace"]["revision"] += 1
    world["workspace"]["updated_at"] = at
    if cue is not None:
        cue["updated_at"] = at
        cue["revision"] += 1
        world["lists"][cue["list_id"]]["updated_at"] = at


def _settings(world, op, args, at):
    if op == "set_mode":
        mode = args["mode"]
        _require(mode in ("edit", "show"), "invalid_mode", "Choose Edit or Show.")
        world["mode"] = mode
        return "Edit mode." if mode == "edit" else "Show mode."
    if op == "set_shortcut":
        action = args["action"]
        key = args["key"]
        _require(isinstance(action, str), "invalid_key", "This keyboard shortcut is fixed.")
        key = key.upper() if isinstance(key, str) and len(key) == 1 and key.isascii() else key
        _validate_shortcuts({action: key})
        _require(
            key is None or all(other == action or existing != key for other, existing in world["shortcuts"].items()),
            "key_in_use",
            "This key is already assigned.",
        )
        world["shortcuts"][action] = key
        _touch(world, at)
        return "Keyboard shortcut updated."
    changes = args["changes"]
    _validate_settings(changes)
    _require(
        "number_increment" not in changes or changes.get("auto_number", world["settings"]["auto_number"]),
        "invalid_setting",
        "Enable Auto-number before setting the increment.",
    )
    if changes.get("lock_playhead") and not world["settings"]["lock_playhead"]:
        for sheet in world["lists"].values():
            sheet["selected"] = sheet["playhead"]
    world["settings"].update(changes)
    _touch(world, at)
    return "Workspace settings saved."


def _edit(world, args, at):
    cue = _get_active_list_cue(world, args["cue"])
    field, value = args["field"], args["value"]
    kind = cue["kind"]
    _require(field in EDITABLE, "invalid_field", "This cue field cannot be edited.")
    _require(
        field != "target" or kind in (*generators.MEDIA_KINDS, *generators.CUE_TARGET_KINDS),
        "invalid_field",
        "This cue type has no target.",
    )
    _require(field != "duration" or kind not in generators.INSTANT_KINDS, "invalid_field", "This cue has no editable duration.")
    _require(field != "post_wait" or cue["continue_mode"] != "auto_follow", "invalid_field", "Auto-follow uses the cue duration.")
    _require(field != "stop_target" or kind == "fade", "invalid_field", "Only a Fade cue can stop its target when done.")
    _require(field != "skip_disarmed" or not cue["armed"], "invalid_field", "Disarm the cue before enabling Skip if disarmed.")
    _require(
        field not in ("fade_scope", "fade_seconds") or cue["fade_others"], "invalid_field", "Enable Fade & Stop Others Over Time first."
    )
    _validate_cue_value(world, cue, field, value)
    cue[field] = value
    if field == "target":
        cue["issue"] = None
        cue["warning"] = None
        if value is not None and kind in generators.MEDIA_KINDS:
            cue["duration"] = world["assets"][value]["duration"]
    if field == "armed" and value:
        cue["skip_disarmed"] = False
    if field in ("auto_load", "armed", "target") and cue["id"] not in world["runs"]:
        if cue["auto_load"] and cue["armed"] and not transport.cue_issue(cue):
            transport.load(world, cue["id"], at, "auto_load")
        elif field != "target" or transport.cue_issue(cue):
            world["loaded"].pop(cue["id"], None)
    _touch(world, at, cue)
    return "Cue updated."


def _automatic_number(world, sheet, insert_at):
    if not world["settings"]["auto_number"]:
        return ""
    prior = next(
        (
            world["cues"][cid]["number"]
            for cid in reversed(sheet["cue_ids"][:insert_at])
            if re.fullmatch(r"[0-9]{1,10}(?:\.[0-9]{1,5})?", world["cues"][cid]["number"])
        ),
        "0",
    )
    base = float(prior)
    step = world["settings"]["number_increment"]
    used = {cue["number"] for cue in world["cues"].values()}
    for i in range(1, len(used) + 2):
        number = f"{base + i * step:.6f}".rstrip("0").rstrip(".")
        if number not in used and len(number) <= TEXT_LIMITS["number"]:
            return number
    return ""


def _add(world, kind, at):
    _require(kind in generators.CUE_KINDS, "invalid_kind", "This cue type is unavailable.")
    list_id = world["active_list"]
    sheet = world["lists"][list_id]
    selection = sheet["selected"]
    parent = world["cues"][selection]["parent_id"] if selection else None
    index = sheet["cue_ids"].index(selection) + 1 if selection else len(sheet["cue_ids"])
    subtree = {selection}
    while index < len(sheet["cue_ids"]) and world["cues"][sheet["cue_ids"][index]]["parent_id"] in subtree:
        subtree.add(sheet["cue_ids"][index])
        index += 1
    cid = f"cue_{world['workspace']['id'].split('_', 1)[-1]}_{world['next_cue_number']:04x}"
    while cid in world["cues"]:
        world["next_cue_number"] += 1
        cid = f"cue_{world['workspace']['id'].split('_', 1)[-1]}_{world['next_cue_number']:04x}"
    title = kind.replace("_", " ").title()
    cue = {
        "id": cid,
        "list_id": list_id,
        "parent_id": parent,
        "number": _automatic_number(world, sheet, index),
        "name": title,
        "kind": kind,
        "target": None,
        "duration": 5 if kind == "fade" else 0,
        "pre_wait": 0,
        "post_wait": 0,
        "continue_mode": "none",
        "notes": "",
        "color": "",
        "color2": "",
        "flagged": False,
        "auto_load": world["settings"]["auto_load_new"],
        "armed": True,
        "skip_disarmed": False,
        "retrigger": "ignore",
        "stop_target": False,
        "fade_others": False,
        "fade_scope": "peers",
        "fade_seconds": 1,
        "issue": None,
        "warning": None,
        "created_at": at,
        "updated_at": at,
        "editor": world["workspace"]["editors"][0],
        "revision": 0,
    }
    world["next_cue_number"] += 1
    world["cues"][cid] = cue
    sheet["cue_ids"].insert(index, cid)
    sheet["selected"] = cid
    if world["settings"]["lock_playhead"] or sheet["playhead"] is None:
        transport.set_head(world, list_id, cid, at, "new_cue")
    if cue["auto_load"] and not transport.cue_issue(cue):
        transport.load(world, cid, at, "auto_load")
    _order(world)
    _touch(world, at, cue)
    return f"{title} cue added."


def apply_command(world, command, elapsed):
    op = command.get("operation")
    at = max(world["elapsed"], elapsed)
    args = {name: value for name, value in command.items() if name != "operation"}
    try:
        _require(_in_map(op, COMMANDS), "unknown_command", "This workspace command is unavailable.")
        _require(args.keys() == COMMANDS[op]["args"].keys(), "invalid_arguments", "This workspace command is incomplete.")
        if op == "go":
            text = _go(world, at)
        elif op in ("move_playhead", "select_cue", "activate_list", "load_selected"):
            text = _navigation(world, op, args, at)
        elif op in ("panic_cue", "pause_cue", "panic_all", "pause_all", "resume_all", "reset"):
            text = _playback_control(world, op, args, at)
        elif op in ("set_mode", "set_general", "set_shortcut"):
            text = _settings(world, op, args, at)
        else:
            _require(world["mode"] == "edit", "show_mode", "Switch to Edit mode to change cues.")
            text = _edit(world, args, at) if op == "edit_cue" else _add(world, args["kind"], at)
    except CommandError as exc:
        return rtcore.command_result(world, at, command, False, str(exc), exc.code)
    return rtcore.command_result(world, at, command, True, text)


_PUBLIC_CUE = ("id", "list_id", "parent_id", "kind", *EDITABLE, "issue", "warning")
_PUBLIC_LIST = ("id", "name", "cue_ids", "playhead", "selected")
_PUBLIC_ASSET = ("id", "name", "kind", "duration")
_PUBLIC_ACTIVE = ("cue", "run", "status", "paused_from", "triggered_at", "action_started")


def public_world(world):
    at = world["elapsed"]
    cues = {cid: {name: cue.get(name) for name in _PUBLIC_CUE} | {"issue": transport.cue_issue(cue)} for cid, cue in world["cues"].items()}
    active = [{key: run[key] for key in _PUBLIC_ACTIVE} for run in world["runs"].values()]
    live = {}
    for cid, run in world["runs"].items():
        pos = transport.position(run, at)
        pending = run["status"] == "waiting" or run["paused_from"] == "waiting"
        left = transport.phase_left(run, at)
        duration = run["duration"]
        live[cid] = {
            "position": round(-left if pending else pos, 3),
            "remaining": round(duration if pending else left, 3),
            "progress": round(min(1, max(0, pos / duration)), 5) if duration else 0,
        }
    return {
        "workspace": {key: world["workspace"][key] for key in ("id", "name", "revision")},
        "mode": world["mode"],
        "active_list": world["active_list"],
        "list_order": list(world["list_order"]),
        "lists": {
            lid: {name: list(sheet[name]) if name == "cue_ids" else sheet[name] for name in _PUBLIC_LIST}
            for lid, sheet in world["lists"].items()
        },
        "cues": cues,
        "assets": {aid: {name: item[name] for name in _PUBLIC_ASSET} for aid, item in world["assets"].items()},
        "settings": dict(world["settings"]),
        "shortcuts": dict(world["shortcuts"]),
        "loaded": dict(world["loaded"]),
        "active": active,
        "relay": dict(world["relay"]) if world["relay"] and world["params"]["relay_visible"] else None,
        "relay_visible": world["params"]["relay_visible"],
        "counts": {"cues": len(cues), "lists": len(world["lists"])},
        "go_protected": world["go_until"] is not None,
        "clock": {"elapsed": at, "horizon": world["horizon"]},
        "live": {"cues": live, "go_in": round(max(0, world["go_until"] - at), 3) if world["go_until"] is not None else 0},
    }


def terminal_reason(world):
    return None
