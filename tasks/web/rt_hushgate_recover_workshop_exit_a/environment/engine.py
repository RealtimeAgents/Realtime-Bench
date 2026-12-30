"""The shared alarm, captured configuration surface and recorder."""

from __future__ import annotations

import copy
import hashlib
import hmac
import json
import math
import re

from . import generators
from . import rtcore

ENV_ID = "hushgate"
CLOCK_FIELDS = ("clock",)
STALE_MESSAGE = "The alarm view has changed. Try again."
ALARM_ID = generators.ALARM_ID
SIREN_ID = generators.SIREN_ID
MODES = generators.MODES
TYPES = generators.TYPES
STATES = generators.STATES
FLAGS = generators.FLAGS
EVENT_LABELS = generators.EVENT_LABELS

SETTINGS = {
    "disarm_after_trigger": False,
    "ignore_blocking_on_rearm": False,
    "require_arm_code": False,
    "require_disarm_code": True,
    "require_switch_code": False,
    "code_format": "pin",
}
PHASES = ("disarmed", "arming", *MODES, "pending", "triggered")
DISARMED = "disarmed"
TIMINGS = {"exit_delay": 300, "entry_delay": 300, "trigger_time": 3600}
ALARM_PUBLIC_FIELDS = (
    "state",
    "arm_mode",
    "changed_by",
    "changed_by_id",
    "open_sensors",
    "bypassed_sensors",
    "delay",
    "started",
    "deadline",
    "last_triggered",
    "updated_at",
    "diagnostic",
)
WILDCARD = re.compile(r"{{\s*(\w+)\s*}}")
PIN = re.compile(r"[0-9]{4,64}\Z")
RECORDER_WINDOW = 460

PARAMS = {
    "time_scale": {"default": 1, "unit": "product s per es", "class": "rule", "doc": "Clock ratio."},
    "close_debounce": {"default": 5, "unit": "s", "class": "rule", "doc": "Stable close check delay."},
    "ambient": {
        "default": True,
        "choices": [True, False],
        "class": "scenario",
        "unit": "boolean",
        "doc": "Generate ordinary household sensor activity.",
    },
    "announce_notifications": {
        "default": True,
        "choices": [True, False],
        "class": "scenario",
        "unit": "boolean",
        "doc": "Show a count in the persistent notification sidebar.",
    },
}


def command(args, ui, ui_actions, doc):
    return {"args": args, "ui": ui, "ui_actions": ui_actions, "doc": doc}


DASHBOARD_SOURCE = {
    "surface": "optional alternate card: standard or detail",
    "via_overview": "optional true when the route includes the Overview sidebar click",
}

COMMANDS = {
    "arm": command(
        {
            "mode": "armed mode id",
            "code": "optional code",
            "force": "optional boolean",
            "skip_delay": "optional boolean",
            **DASHBOARD_SOURCE,
        },
        "Overview > companion arm mode",
        1,
        "Request arming in a different enabled mode.",
    ),
    "disarm": command(
        {"code": "optional code", **DASHBOARD_SOURCE},
        "Overview > Disarm (fill Code if required)",
        1,
        "Disarm any non-disarmed state and clear temporary bypasses.",
    ),
    "set_siren": command(
        {"on": "boolean", **DASHBOARD_SOURCE, "surface": "optional detail"}, "Overview > Siren switch", 1, "Switch the siren device."
    ),
    "set_setting": command(
        {"setting": "setting key", "value": "boolean or pin/password"},
        "Alarm panel > General > setting (or Codes tab > setting)",
        2,
        "Change a General or Codes setting.",
    ),
    "save_mode": command(
        {"mode": "armed mode id", "changes": "enabled and/or exit_delay, entry_delay, trigger_time"},
        "Alarm panel > mode row > edit > Save changes",
        4,
        "Save enabled status and timing for one mode.",
    ),
    "set_sensor_enabled": command(
        {"sensor": "sensor id", "enabled": "boolean"},
        "Alarm panel > Sensors > sensor switch",
        3,
        "Change participation of a configured sensor.",
    ),
    "add_sensors": command(
        {"sensors": "list of discoverable sensor ids"},
        "Alarm panel > Sensors > select sensor > Add to alarm",
        4,
        "Configure discoverable sensors.",
    ),
    "save_sensor": command(
        {"sensor": "sensor id", "changes": "type, modes, auto_bypass and/or sensor option booleans"},
        "Alarm panel > Sensors > sensor row > edit > Save",
        5,
        "Save the sensor's behavior.",
    ),
    "save_group": command(
        {"group": "group id or null", "changes": "name, members and/or timeout"},
        "Alarm panel > Sensors > sensor row > Setup groups > group row > edit > Save",
        7,
        "Save a new or existing group.",
    ),
    "set_user_enabled": command(
        {"user": "resident id", "enabled": "boolean"}, "Alarm panel > Codes > user switch", 3, "Enable or disable a resident's code."
    ),
    "save_user": command(
        {"user": "resident id or null", "changes": "name, code, can_arm and/or can_disarm"},
        "Alarm panel > Codes > user row > edit > Save",
        5,
        "Save a resident and their permissions.",
    ),
    "set_rule_enabled": command(
        {"rule": "rule id", "enabled": "boolean"}, "Alarm panel > Actions > rule switch", 3, "Enable or disable a saved rule."
    ),
    "save_rule": command(
        {"rule": "rule id or null", "kind": "notification/action", "changes": "rule fields to save"},
        "Alarm panel > Actions > rule row > edit > Save",
        5,
        "Save a notification or device rule.",
    ),
    "test_notification": command(
        {"rule": "rule id or null", "changes": "notification draft overrides"},
        "Alarm panel > Actions > notification row > Try it",
        4,
        "Send a test notification from its editor.",
    ),
    "dismiss_notification": command(
        {"notification": "active persistent notification id"},
        "Notifications > Dismiss",
        2,
        "Remove a persistent notification from the drawer.",
    ),
}


def event(source, args, doc, requires=""):
    return {"source": source, "args": args, "requires": requires, "doc": doc}


SENSOR_EVENT_ARGS = {"sensor": "sensor id", "state": "off/on/unavailable/unknown", "actor": "optional resident id"}
RESIDENT_ARGS = {
    "action": "arm/disarm",
    "user": "optional resident id",
    "mode": "arm mode for arm",
    "code": "optional input",
    "force": "optional boolean",
    "skip_delay": "optional boolean",
    "use_code": "use resident's current code",
}
FAILURE_ARGS = {
    "entity_id": "alarm entity id",
    "area_id": "alarm area id",
    "reason": "open_sensors/invalid_code/not_allowed",
    "sensors": "blocking sensor ids",
    "command": "arm mode command or disarm",
    "mode": "requested/prior mode or null",
    "message": "operator diagnostic",
    "deferred": "true if dispatched on the next advance",
}
EVENTS = {
    "SENSOR_CHANGED": event("timeline", SENSOR_EVENT_ARGS, "Receive a physical sensor report."),
    "RESIDENT_COMMAND": event("timeline", RESIDENT_ARGS, "Receive an external resident or scripted alarm request."),
    "SENSOR_UPDATE_DUE": event(
        "internal", SENSOR_EVENT_ARGS, "Apply the sensor report and check the alarm.", "Sensor state actually changed."
    ),
    "RESIDENT_REQUEST_DUE": event(
        "internal", RESIDENT_ARGS, "Apply a resident/automation request.", "The request is allowed and can arm/disarm."
    ),
    "FAILURE_REPORT_DUE": event("internal", FAILURE_ARGS, "Publish failed-attempt diagnostic and run matching configured rules."),
    "EXIT_EXPIRES": event(
        "internal", {"phase": "phase generation"}, "Check sensors at the exit deadline.", "Current phase is still Arming."
    ),
    "CLOSE_STABILIZES": event(
        "internal",
        {"phase": "phase generation", "sensor": "sensor id", "closed_at": "absolute s"},
        "Complete arming after a stable door closure.",
        "That contact has remained closed in the same arming cycle.",
    ),
    "ENTRY_EXPIRES": event("internal", {"phase": "phase generation"}, "Trigger at the end of the entry delay.", "Same Pending phase."),
    "TRIGGER_EXPIRES": event(
        "internal", {"phase": "phase generation"}, "End trigger time and resolve the re-arm policy.", "Same Triggered phase."
    ),
    "GROUP_EXPIRES": event(
        "internal",
        {"group": "group id", "sensor": "sensor id", "until": "absolute s"},
        "Expire a lone sensor pulse in its correlation group.",
        "That pulse is still the candidate.",
    ),
    "ALARM_STATE_CHANGED": event(
        "derived",
        {
            "entity_id": "alarm entity id",
            "area_id": "alarm area id",
            "from_state": "state",
            "state": "state",
            "mode": "arm mode or null",
            "sensor": "causal sensor id or null",
            "changed_by": "resident name or null",
            "user": "resident id or null",
        },
        "An alarm phase or armed mode was reached.",
    ),
    "ALARM_COMMAND_SUCCESS": event(
        "derived",
        {
            "entity_id": "alarm entity id",
            "area_id": "alarm area id",
            "action": "arm/disarm",
            "arm_mode": "arm mode or null",
            "delay": "s or null",
            "user": "resident id or null",
        },
        "An arm/disarm request was accepted.",
    ),
    "ALARM_FAILED_TO_ARM": event("derived", FAILURE_ARGS, "An alarm request failed, including disarm with a wrong code."),
    "READY_TO_ARM_UPDATED": event(
        "derived",
        {"entity_id": "alarm entity id", "area_id": "alarm area id", **{key: "boolean or null if not enabled" for key in MODES}},
        "A mode's readiness prediction changed.",
    ),
    "DEVICE_STATE_CHANGED": event(
        "derived", {"device": "actuator id", "state": "on/off", "rule": "rule id or null"}, "A configured device changed state."
    ),
    "NOTIFICATION_SENT": event(
        "derived",
        {
            "notification": "notification id",
            "target": "notifier id",
            "rule": "rule id or null",
            "event": "rule event or test",
            "title": "text",
            "message": "text",
        },
        "The product delivered a notification to a simulated target.",
    ),
}

ALARM_TRANSITIONS = []
for command_name, resident_name in (("arm", "RESIDENT_REQUEST_DUE"), ("disarm", "RESIDENT_REQUEST_DUE")):
    for cause in (command_name, resident_name):
        if command_name == "arm":
            for state in (DISARMED, *MODES):
                ALARM_TRANSITIONS.extend((state, to, cause) for to in ("arming", *MODES) if state != to)
        else:
            ALARM_TRANSITIONS.extend((state, DISARMED, cause) for state in PHASES if state != DISARMED)
ALARM_TRANSITIONS.extend((state, "triggered", "SENSOR_UPDATE_DUE") for state in PHASES if state != "triggered")
ALARM_TRANSITIONS.extend((state, "pending", "SENSOR_UPDATE_DUE") for state in MODES)
ALARM_TRANSITIONS.extend(("arming", state, cause) for state in (DISARMED, *MODES) for cause in ("EXIT_EXPIRES", "CLOSE_STABILIZES"))
ALARM_TRANSITIONS.extend(("triggered", state, "TRIGGER_EXPIRES") for state in (DISARMED, *MODES))
ALARM_TRANSITIONS.append(("pending", "triggered", "ENTRY_EXPIRES"))


def transition_table(states, transitions):
    return {
        "states": list(states),
        "transitions": [{"from": start, "to": end, "cause": cause} for start, end, cause in dict.fromkeys(transitions)],
    }


STATE_MACHINES = {
    "alarm": transition_table(PHASES, ALARM_TRANSITIONS),
    "sensor_reading": transition_table(STATES, [(a, b, "SENSOR_UPDATE_DUE") for a in STATES for b in STATES if a != b]),
    "sensor_configuration": transition_table(
        ("available", "enabled", "disabled"),
        [
            ("available", "enabled", "add_sensors"),
            ("enabled", "disabled", "set_sensor_enabled"),
            ("disabled", "enabled", "set_sensor_enabled"),
        ],
    ),
    "user": transition_table(
        ("enabled", "disabled"),
        [
            ("enabled", "disabled", "set_user_enabled"),
            ("disabled", "enabled", "set_user_enabled"),
        ],
    ),
    "rule": transition_table(
        ("enabled", "disabled"),
        [
            ("enabled", "disabled", "set_rule_enabled"),
            ("disabled", "enabled", "set_rule_enabled"),
        ],
    ),
    "mode": transition_table(
        ("enabled", "disabled"),
        [
            ("enabled", "disabled", "save_mode"),
            ("disabled", "enabled", "save_mode"),
        ],
    ),
    "device": transition_table(
        ("off", "on"), [(a, b, cause) for a, b in (("off", "on"), ("on", "off")) for cause in ("set_siren", "DEVICE_STATE_CHANGED")]
    ),
    "persistent_notification": transition_table(("active", "dismissed"), [("active", "dismissed", "dismiss_notification")]),
}


class Invalid(ValueError):
    """Validation outcome with a stable code for the command log."""

    def __init__(self, message, code="invalid_value"):
        super().__init__(message)
        self.code = code


def require(condition, message, code="invalid_value"):
    if not condition:
        raise Invalid(message, code)


def patch_keys(changes, fields):
    require(isinstance(changes, dict) and changes.keys() <= set(fields), "One or more settings are invalid.")
    return changes


def text_value(value, limit, label, blank=False):
    require(
        isinstance(value, str) and len(value.strip()) <= limit and (blank or bool(value.strip())),
        f"Enter {label} with up to {limit} characters.",
    )
    return value.strip()


def integer(value, low, high, label):
    require(type(value) is int and low <= value <= high, f"{label} must be between {low} and {high} seconds.")
    return value


def boolean(value):
    require(type(value) is bool, "Choose on or off.")
    return value


def choice(value, options, message):
    require(isinstance(value, str) and value in options, message)
    return value


def distinct_list(value, options, message):
    require(isinstance(value, list) and all(isinstance(item, str) and item in options for item in value), message)
    require(len(value) == len(set(value)), "Each item can be selected once.")
    return list(value)


def row_by_id(rows, key, label):
    require(isinstance(key, str) and key in rows, f"{label} was not found.", "not_found")
    return rows[key]


def default_modes():
    return {
        key: {
            "id": key,
            "name": label,
            "enabled": index < 3,
            "exit_delay": 60 if index in (0, 3) else 0,
            "entry_delay": 30,
            "trigger_time": 180,
        }
        for index, (key, label) in enumerate(MODES.items())
    }


def mode_patch(row, changes):
    updated = dict(row)
    for key, value in patch_keys(changes, ("enabled", *TIMINGS)).items():
        updated[key] = boolean(value) if key == "enabled" else integer(value, 0, TIMINGS[key], key.replace("_", " ").capitalize())
    return updated


def sensor_patch(row, changes):
    changes = patch_keys(changes, ("type", "modes", "auto_bypass", *FLAGS))
    updated = dict(row)
    sensor_type = changes.get("type", row["type"])
    choice(sensor_type, TYPES, "Choose a sensor type.")
    if sensor_type != row["type"]:
        updated.update(generators.type_defaults(sensor_type))
        updated["type"] = sensor_type
    if "modes" in changes:
        updated["modes"] = distinct_list(changes["modes"], MODES, "Choose valid arm modes.")
    if "auto_bypass" in changes:
        updated["auto_bypass"] = distinct_list(
            changes["auto_bypass"], updated["modes"], "Select an arm mode before configuring its bypass."
        )
    else:
        updated["auto_bypass"] = [mode for mode in updated["auto_bypass"] if mode in updated["modes"]]
    for key in FLAGS:
        if key in changes:
            updated[key] = boolean(changes[key])
    return updated


def group_row(world, group_id, changes, existing=None):
    changes = patch_keys(changes, ("name", "members", "timeout"))
    row = {"id": group_id, "name": "", "members": [], "timeout": 60, **(existing or {}), **changes}
    row["name"] = text_value(row["name"], 60, "a group name")
    configured = {key for key, sensor in world["sensors"].items() if sensor["configured"]}
    members = distinct_list(row["members"], configured, "Choose configured sensors for this group.")
    require(len(members) >= 2, "Choose at least two sensors.")
    for group in world["groups"].values():
        if group["id"] != group_id:
            require(not set(members).intersection(group["members"]), "A sensor can only be in one group.", "group_conflict")
            require(group["name"].casefold() != row["name"].casefold(), "That group name is already in use.", "name_in_use")
    row["members"] = members
    row["timeout"] = integer(row["timeout"], 1, 1800, "Time-out")
    return row


def format_for_code(code):
    return "pin" if PIN.fullmatch(code) else "password"


def good_code(code, code_format):
    return isinstance(code, str) and 1 <= len(code) <= 64 and bool(code.strip()) and (code_format != "pin" or PIN.fullmatch(code))


def user_row(world, user_id, changes, salt, at, existing=None, setup=False):
    fields = (
        {"name", "code", "enabled", "can_arm", "can_disarm", "created_at", "format"} if setup else {"name", "code", "can_arm", "can_disarm"}
    )
    changes = patch_keys(changes, fields)
    row = {"id": user_id, "name": "", "enabled": True, "can_arm": True, "can_disarm": True, "created_at": at, **(existing or {})}
    row["name"] = text_value(changes.get("name", row["name"]), 60, "a user name")
    for key in ("enabled", "can_arm", "can_disarm"):
        if key in changes:
            row[key] = boolean(changes[key])
    require(row["can_arm"] or row["can_disarm"], "Allow arming, disarming, or both.")
    for other in world["users"].values():
        require(
            other["id"] == user_id or other["name"].casefold() != row["name"].casefold(), "That user name is already in use.", "name_in_use"
        )
    if "created_at" in changes:
        row["created_at"] = timestamp(changes["created_at"], "User creation time")
    entered = changes.get("code", "")
    require(isinstance(entered, str), "Enter a valid code.")
    if entered or not existing:
        code_format = changes.get("format", world["settings"]["code_format"])
        if setup and "format" not in changes and isinstance(entered, str):
            code_format = format_for_code(entered)
        choice(code_format, ("pin", "password"), "Choose a valid code format.")
        require(
            good_code(entered, code_format), "Enter a pincode of at least four digits." if code_format == "pin" else "Enter a password."
        )
        for other in world["users"].values():
            if other["id"] != user_id:
                require(
                    not hmac.compare_digest(other["digest"], generators.digest_code(other["salt"], entered)),
                    "This code is already assigned to another user.",
                    "code_in_use",
                )
        row.update(format=code_format, salt=salt, digest=generators.digest_code(salt, entered))
    return row


def rule_row(world, rule_id, kind, changes, at, existing=None, testing=False):
    choice(kind, ("notification", "action"), "Choose a valid rule type.")
    fields = {"name", "event", "modes", "target", "title", "message", "turn_on"}
    if testing:
        fields.discard("turn_on")
    changes = patch_keys(changes, fields)
    row = {
        "id": rule_id,
        "kind": kind,
        "name": "",
        "enabled": True,
        "event": "",
        "modes": [],
        "target": "",
        "title": "",
        "message": "",
        "turn_on": True if kind == "action" else None,
        "created_at": at,
        **(existing or {}),
        **changes,
    }
    require(row["kind"] == kind, "This editor is for a different rule type.")
    row["name"] = text_value(row["name"], 60, "a rule name", blank=testing)
    choice(row["event"], EVENT_LABELS, "Choose an event.")
    row["modes"] = distinct_list(row["modes"], MODES, "Choose valid arm modes.")
    target = row_by_id(world["targets"], row["target"], "Target")
    require((target["kind"] == "notify") == (kind == "notification"), "Choose a target for this rule.")
    if kind == "notification":
        row["title"] = text_value(row["title"], 100, "a title", blank=True)
        row["message"] = text_value(row["message"], 500, "a message")
        row["turn_on"] = None
    else:
        boolean(row["turn_on"])
        row.update(title="", message="")
    return row


def setting_value(key, value):
    require(isinstance(key, str) and key in SETTINGS, "This setting is unavailable.", "not_found")
    return choice(value, ("pin", "password"), "Choose a code format.") if key == "code_format" else boolean(value)


def timestamp(value, label):
    require(type(value) in (int, float) and math.isfinite(value), f"{label} must be a finite number.")
    return float(value)


def init_alarm():
    return {
        "state": DISARMED,
        "arm_mode": None,
        "changed_by": None,
        "changed_by_id": None,
        "open_sensors": {},
        "bypassed_sensors": [],
        "delay": None,
        "started": None,
        "deadline": None,
        "last_triggered": None,
        "updated_at": -1.0,
        "diagnostic": None,
        "phase": 0,
        "candidate": None,
        "force": False,
        "ignored": [],
    }


def create_world(scenario, rng):
    try:
        return build_world(scenario, rng)
    except (AttributeError, KeyError, TypeError, OverflowError) as exc:
        raise ValueError("Invalid alarm setup or scheduled activity.") from exc


def build_world(scenario, rng):
    setup = patch_keys(
        scenario.get("setup", {}),
        (
            "modes",
            "settings",
            "sensors",
            "users",
            "groups",
            "rules",
            "alarm",
            "epoch",
            "recorder_days",
            "ambient_events",
            "dashboard_sensors",
        ),
    )
    world = {
        "alarm": init_alarm(),
        "modes": default_modes(),
        "settings": dict(SETTINGS),
        "sensors": generators.draw_sensors(rng),
        "users": {},
        "groups": {},
        "group_candidates": {},
        "rules": {},
        "targets": {},
        "activity": [],
        "notifications": {},
        "dismissed": [],
        "failure_cursor": 0,
        "next_id": 0,
        "epoch": generators.draw_epoch(rng),
        "dashboard_sensors": [generators.sensor_id(data[0]) for data in generators.FIXTURES[:8]],
        "credentials": {},
        "profile": {},
    }
    if "epoch" in setup:
        epoch = timestamp(setup["epoch"], "Display time")
        require(epoch.is_integer() and 946684800 <= epoch < 4102444800, "Choose a UTC date between 2000 and 2099.")
        world["epoch"] = int(epoch)
    for key, value in setup.get("settings", {}).items():
        world["settings"][key] = setting_value(key, value)
    for key, value in setup.get("modes", {}).items():
        world["modes"][key] = mode_patch(row_by_id(world["modes"], key, "Mode"), value)
    require(any(mode["enabled"] for mode in world["modes"].values()), "Enable at least one arm mode.")
    for key, override in setup.get("sensors", {}).items():
        sensor = row_by_id(world["sensors"], key, "Sensor")
        extra_fields = ("name", "state", "configured", "enabled", "area", "device", "labels")
        patch_keys(override, ("type", "modes", "auto_bypass", *FLAGS, *extra_fields))
        updated = sensor_patch(sensor, {name: value for name, value in override.items() if name not in extra_fields})
        for name in extra_fields:
            if name not in override:
                continue
            value = override[name]
            if name in ("configured", "enabled"):
                value = boolean(value)
            elif name == "state":
                value = choice(value, STATES, "Choose a sensor state.")
            elif name == "labels":
                require(isinstance(value, list) and all(isinstance(label, str) for label in value), "Sensor labels must be text.")
            else:
                value = text_value(value, 60, "a sensor label")
            updated[name] = value
        require(updated["configured"] or not updated["enabled"], "Enable only configured sensors.")
        world["sensors"][key] = updated
    if "dashboard_sensors" in setup:
        shown = setup["dashboard_sensors"]
        require(
            isinstance(shown, list) and len(shown) == len(set(shown)) == len(world["dashboard_sensors"]),
            "Choose eight different sensors for Overview.",
        )
        world["dashboard_sensors"] = [row_by_id(world["sensors"], key, "Sensor")["id"] for key in shown]
    user_seeds = generators.draw_users(rng)
    for key, changes in setup.get("users", {}).items():
        require(isinstance(key, str) and re.fullmatch(r"[a-z][a-z0-9_]{0,47}", key), "Invalid resident ID.")
        user_seeds[key] = {**user_seeds.get(key, {}), **changes}
    for key, data in user_seeds.items():
        world["users"][key] = user_row(world, key, data, generators.user_salt(rng), 0, setup=True)
        # A scripted resident supplies the credential it knew at the beginning of the episode.
        # It is never exposed through the public world or included in request records.
        world["credentials"][key] = world["users"][key]["digest"]
    world["profile"] = {"id": "resident_owner", "name": world["users"]["resident_owner"]["name"]}
    world["targets"] = generators.draw_targets(world["users"])
    world["rules"] = generators.draw_rules()
    for key, data in setup.get("rules", {}).items():
        require(isinstance(key, str) and re.fullmatch(r"[a-z][a-z0-9_]{0,47}", key), "Invalid rule ID.")
        current = world["rules"].get(key)
        kind = data.get("kind", current["kind"] if current else None)
        row = rule_row(world, key, kind, {name: value for name, value in data.items() if name not in ("kind", "enabled")}, 0, current)
        if "enabled" in data:
            row["enabled"] = boolean(data["enabled"])
        world["rules"][key] = row
    for key, data in setup.get("groups", {}).items():
        require(isinstance(key, str) and re.fullmatch(r"[a-z][a-z0-9_]{0,47}", key), "Invalid group ID.")
        world["groups"][key] = group_row(world, key, data)
    recorder_days = setup.get("recorder_days", 10)
    require(type(recorder_days) is int and 1 <= recorder_days <= 10, "Seed the recorder with one to ten days.")
    seed_recorder(world, setup.get("alarm", {}), rng, recorder_days)
    horizon = timestamp(scenario.get("horizon", 300), "Episode horizon")
    require(0 < horizon <= 300, "The horizon must be between 0 and 300.")
    for receipt in scenario.get("timeline", []):
        require(timestamp(receipt.get("at"), "Report time") >= 0, "Reports cannot be scheduled before the episode.")
    for trigger in scenario.get("triggers", []):
        require(timestamp(trigger.get("after", 0), "Trigger delay") >= 0, "A report delay cannot be negative.")
    rtcore.init(world, scenario, PARAMS, EVENTS)
    for name in ("ambient", "announce_notifications"):
        boolean(world["params"][name])
    require(world["params"]["time_scale"] == 1 and world["params"]["close_debounce"] == 5, "Timing rules are fixed.")
    ambient = setup.get("ambient_events")
    if ambient is None:
        ambient = generators.ambient_timeline(rng, world["sensors"]) if world["params"]["ambient"] else []
    require(isinstance(ambient, list), "Ambient events must be a list.")
    for item in ambient:
        name = item.get("type")
        require(name in ("SENSOR_CHANGED", "RESIDENT_COMMAND"), "Invalid ambient event.")
        require(timestamp(item.get("at"), "Ambient time") >= 0, "Ambient reports cannot predate the episode.")
        validate_receipt(world, name, item.get("args", {}))
        rtcore.schedule(world, item["at"], name, item.get("args", {}), origin="ambient")
    for item in world["queue"]:
        validate_receipt(world, item["type"], item["args"])
    init_scenario_alarm(world, setup.get("alarm", {}))
    return world


def seed_recorder(world, initial, rng, days):
    """Leave a coherent recorder baseline before any scenario-specific phase."""
    rows = generators.recorder_history(rng, world["sensors"], world["users"], world["targets"], days)
    initial_state = initial.get("state", DISARMED)
    if initial_state != DISARMED:
        started = timestamp(initial.get("started", 0), "Initial phase start")
        mode = initial_state if isinstance(initial_state, str) and initial_state in MODES else initial.get("mode")
        lead = 0
        if mode is not None:
            mode_row = row_by_id(world["modes"], mode, "Initial arm mode")
            if initial_state != "arming":
                lead = mode_row["exit_delay"]
            if initial_state in ("pending", "triggered"):
                lead += 42
        cutoff = started - lead - seeded_entry_span(world, initial, mode)
        rows = [row for row in rows if row["at"] < cutoff - 2]
    world["activity"] = rows
    latest = {row["entity_id"]: row for row in rows}
    if initial_state != DISARMED:
        # A scheduled opening phase supersedes late household activity. Close that previous
        # arm cycle and any remaining physical pulses before the seed-specific one begins.
        if latest[ALARM_ID]["state"] != DISARMED:
            activity(world, cutoff - 2, ALARM_ID, DISARMED, actor_id="resident_owner")
        for key, row in latest.items():
            if key != ALARM_ID and row["state"] != "off":
                activity(world, cutoff - 1, key, "off")
        latest = {row["entity_id"]: row for row in world["activity"]}
    for key, sensor in world["sensors"].items():
        if key in latest:
            sensor["updated_at"] = latest[key]["at"]
        if sensor["state"] != "off" and key != initial.get("cause"):
            activity(world, 0, key, sensor["state"])
            sensor["updated_at"] = 0
    for key, target in world["targets"].items():
        if key in latest:
            target["updated_at"] = latest[key]["at"]
    world["alarm"]["updated_at"] = latest[ALARM_ID]["at"]
    actor(world, latest[ALARM_ID]["actor_id"])
    past_triggers = [row["at"] for row in rows if row["entity_id"] == ALARM_ID and row["state"] == "triggered"]
    world["alarm"]["last_triggered"] = max(past_triggers, default=None)


def next_id(world, prefix):
    world["next_id"] += 1
    return f"{prefix}_{world['next_id']:05d}"


def unused_id(world, prefix, rows):
    index = world["next_id"] + 1
    while (key := f"{prefix}_{index:05d}") in rows:
        index += 1
    return index, key


def active(sensor):
    return sensor["state"] == "on" or (sensor["state"] == "unavailable" and sensor["trigger_unavailable"])


def friendly_state(state, kind=None):
    if state in MODES:
        return MODES[state]
    if state == "on":
        return {"door": "Open", "window": "Open", "motion": "Detected", "environmental": "Detected", "tamper": "Detected"}.get(kind, "On")
    if state == "off":
        return {"door": "Closed", "window": "Closed", "motion": "Clear", "environmental": "Clear", "tamper": "Clear"}.get(kind, "Off")
    return state.capitalize()


def activity(world, at, entity_id, state, actor_id=None, via=None, detail=None, actor=None):
    entry = world["sensors"].get(entity_id) or world["targets"].get(entity_id)
    name = entry["name"] if entry else "Hushgate"
    kind = (entry.get("type") or entry.get("kind") or "sensor") if entry else "alarm"
    world["activity"].append(
        {
            "id": next_id(world, "activity"),
            "at": at,
            "entity_id": entity_id,
            "name": name,
            "kind": kind,
            "state": state,
            "actor_id": actor_id,
            "actor": actor or world["users"].get(actor_id, {}).get("name"),
            "via": via,
            "detail": detail,
        }
    )


def source_entities(world):
    sources = {
        ALARM_ID: {
            "id": ALARM_ID,
            "name": "Hushgate",
            "kind": "alarm",
            "area": "Residence",
            "device": "Hushgate",
            "labels": ["security"],
            "integration": "Hushgate",
        },
    }
    for sensor in world["sensors"].values():
        sources[sensor["id"]] = {key: sensor[key] for key in ("id", "name", "area", "device", "labels")}
        sources[sensor["id"]].update(kind=sensor["type"] or "sensor", integration="Binary sensor")
    for target in world["targets"].values():
        if target["kind"] != "notify":
            sources[target["id"]] = {key: target[key] for key in ("id", "name", "area", "kind")}
            sources[target["id"]].update(device=target["name"], labels=["security"], integration=target["kind"].replace("_", " ").title())
    upper_areas = {"Bedroom", "Guest room", "Landing"}
    for source in sources.values():
        source["floor"] = "Upper floor" if source["area"] in upper_areas else "Ground floor"
    return sources


def allowed_sensor(sensor, mode):
    return sensor["configured"] and sensor["enabled"] and (sensor["always_on"] or mode in sensor["modes"])


def sensor_partition(world, mode, *, starting=False, delayed=False, force=False):
    alarm = world["alarm"]
    blocked, bypassed, ignored = [], [], []
    for key, sensor in world["sensors"].items():
        if not allowed_sensor(sensor, mode) or not active(sensor) or key in alarm["bypassed_sensors"]:
            continue
        if starting and delayed and sensor["exit_delay"] and not sensor["always_on"]:
            continue
        if not sensor["always_on"]:
            if mode in sensor["auto_bypass"]:
                bypassed.append(key)
                continue
            if sensor["allow_open"]:
                ignored.append(key)
                continue
            if force:
                bypassed.append(key)
                continue
        blocked.append(key)
    return blocked, bypassed, ignored


def readiness(world):
    result = {}
    alarm = world["alarm"]
    for key, mode in world["modes"].items():
        if mode["enabled"]:
            # The card reports closed-loop readiness. It can show red even when an exit-route
            # contact may be open at the start of an exit delay.
            result[key] = not any(
                active(sensor)
                and allowed_sensor(sensor, key)
                and sensor_id not in alarm["bypassed_sensors"]
                and key not in sensor["auto_bypass"]
                and not sensor["allow_open"]
                and not (sensor["type"] == "motion" and alarm["state"] == DISARMED)
                for sensor_id, sensor in world["sensors"].items()
            )
    return result


def readiness_note(world, before, at):
    ready = readiness(world)
    if before != ready:
        rtcore.note(
            world,
            at,
            "READY_TO_ARM_UPDATED",
            {
                "entity_id": ALARM_ID,
                "area_id": generators.AREA_ID,
                **{key: ready.get(key) for key in MODES},
            },
        )


def apply_device(world, target_id, on, at, rule=None):
    target = world["targets"][target_id]
    state = "on" if on else "off"
    if target["state"] == state:
        return
    target.update(state=state, updated_at=at)
    activity(
        world,
        at,
        target_id,
        state,
        via=target["kind"].replace("_", " ").title() if rule else None,
        actor_id=None if rule else world["profile"]["id"],
        actor=None if rule else world["profile"]["name"],
    )
    rtcore.note(world, at, "DEVICE_STATE_CHANGED", {"device": target_id, "state": state, "rule": rule})


def message_context(world, *, sensor_ids=None, mode=None, delay=None):
    alarm = world["alarm"]
    if sensor_ids is None:
        sensor_ids = list(alarm["open_sensors"]) or ([alarm["candidate"]] if alarm["candidate"] else [])
    if mode is None:
        mode = alarm["arm_mode"]
    if delay is None:
        delay = alarm["delay"]
    return {
        "open_sensors": ", ".join(
            f"{sensor['name']} is {friendly_state(sensor['state'], sensor['type']).lower()}"
            for key in sensor_ids
            if (sensor := world["sensors"].get(key))
        ),
        "bypassed_sensors": ", ".join(world["sensors"][key]["name"] for key in alarm["bypassed_sensors"]),
        "arm_mode": MODES.get(mode, ""),
        "changed_by": alarm["changed_by"] or "",
        "delay": str(delay) if delay is not None else "",
    }


def deliver(world, rule, at, event_name, context):
    def interpolate(value):
        return WILDCARD.sub(lambda match: context.get(match[1], match[0]), value)

    key = next_id(world, "notification")
    message = {
        "id": key,
        "target": rule["target"],
        "title": interpolate(rule["title"]) or "Hushgate",
        "message": interpolate(rule["message"]),
        "at": at,
        "rule_id": rule["id"],
    }
    world["notifications"][key] = message
    rtcore.note(
        world,
        at,
        "NOTIFICATION_SENT",
        {
            "notification": key,
            "rule": rule["id"],
            "event": event_name,
            "target": message["target"],
            "title": message["title"],
            "message": message["message"],
        },
    )


def dispatch(world, event_name, at, *, mode=None, sensor_ids=None):
    if mode is None:
        mode = world["alarm"]["arm_mode"]
    context = message_context(world, sensor_ids=sensor_ids, mode=mode)
    for rule in sorted(world["rules"].values(), key=lambda row: (row["created_at"], row["id"])):
        if not rule["enabled"] or rule["event"] != event_name or (rule["modes"] and mode not in rule["modes"]):
            continue
        if rule["kind"] == "action":
            apply_device(world, rule["target"], rule["turn_on"], at, rule["id"])
        else:
            deliver(world, rule, at, event_name, context)


def actor(world, user_id):
    user = world["users"].get(user_id)
    world["alarm"].update(changed_by=user["name"] if user else None, changed_by_id=user_id if user else None)


def phase(world, state, at, *, mode=None, duration=None, cause_sensor=None, origin_actor=None, origin_name=None, via=None, force=False):
    alarm = world["alarm"]
    old = alarm["state"]
    old_mode = alarm["arm_mode"]
    deadline = at + duration if duration else None
    alarm.update(
        state=state,
        arm_mode=mode,
        updated_at=at,
        started=at if deadline is not None else None,
        deadline=deadline,
        delay=duration if state in ("arming", "pending") else None,
        phase=alarm["phase"] + 1,
        candidate=cause_sensor,
        force=force,
        open_sensors={},
        diagnostic=None,
    )
    for name in ("EXIT_EXPIRES", "CLOSE_STABILIZES", "ENTRY_EXPIRES", "TRIGGER_EXPIRES"):
        rtcore.cancel_where(world, name)
    if state != "pending":
        world["group_candidates"].clear()
        rtcore.cancel_where(world, "GROUP_EXPIRES")
    if state == DISARMED:
        alarm.update(bypassed_sensors=[], ignored=[])
    elif state == "triggered":
        alarm["last_triggered"] = at
        if cause_sensor:
            alarm["open_sensors"] = {cause_sensor: world["sensors"][cause_sensor]["state"]}
    if deadline is not None:
        due = {"arming": "EXIT_EXPIRES", "pending": "ENTRY_EXPIRES", "triggered": "TRIGGER_EXPIRES"}[state]
        rtcore.schedule(world, deadline, due, {"phase": alarm["phase"]}, priority=10, rank=200)
    if old != state:
        activity(
            world,
            at,
            ALARM_ID,
            state,
            actor_id=origin_actor,
            via=via,
            detail=cause_sensor,
            actor=origin_name or (alarm["changed_by"] if origin_actor == alarm["changed_by_id"] else None),
        )
        rtcore.note(
            world,
            at,
            "ALARM_STATE_CHANGED",
            {
                "entity_id": ALARM_ID,
                "area_id": generators.AREA_ID,
                "from_state": old,
                "state": state,
                "mode": mode,
                "sensor": cause_sensor,
                "changed_by": alarm["changed_by"],
                "user": origin_actor,
            },
        )
        if old == "triggered":
            dispatch(world, "trigger_cleared", at, mode=old_mode)
        dispatch(world, "armed" if state in MODES else state, at, mode=old_mode if state == DISARMED else mode)


def seeded_entry_span(world, initial, mode):
    """Infer the pre-trigger entry phase when a starting snapshot supplies its cause."""
    if initial.get("state") != "triggered" or not mode or not initial.get("cause"):
        return 0
    sensor = row_by_id(world["sensors"], initial["cause"], "Initial sensor")
    return world["modes"][mode]["entry_delay"] if sensor["entry_delay"] and not sensor["always_on"] else 0


def init_scenario_alarm(world, setup):
    spec = patch_keys(setup, ("state", "mode", "started", "cause", "bypassed_sensors", "changed_by_id", "force"))
    state = choice(spec.get("state", DISARMED), PHASES, "Choose an initial alarm state.")
    if state == DISARMED:
        require(spec.keys() <= {"state"}, "A disarmed alarm has no active mode or phase data.")
        safety = next((key for key, sensor in world["sensors"].items() if allowed_sensor(sensor, None) and active(sensor)), None)
        if safety:
            begin_trigger(world, 0, safety)
        return
    if state in MODES:
        require(spec.get("mode", state) == state, "The initial mode must match the armed state.")
    mode = state if state in MODES else spec.get("mode")
    if mode is not None:
        mode_row = row_by_id(world["modes"], mode, "Initial arm mode")
        require(mode_row["enabled"], "Initial mode is disabled.")
    else:
        require(state == "triggered", "Choose the mode of the initial alarm phase.")
        mode_row = default_modes()["armed_away"]
    start = timestamp(spec.get("started", 0), "Initial phase start")
    require(-3600 <= start <= 0, "Initial phase must start within one hour before the episode.")
    sensor_id = spec.get("cause")
    if sensor_id is not None:
        row_by_id(world["sensors"], sensor_id, "Initial sensor")
        require(state in ("pending", "triggered"), "Initial cause requires Pending or Triggered.")
    require(state != "pending" or sensor_id is not None, "Pending needs an entry sensor.")
    duration = {"arming": mode_row["exit_delay"], "pending": mode_row["entry_delay"], "triggered": mode_row["trigger_time"]}.get(state)
    if state in ("arming", "pending"):
        require(duration and start + duration >= 0, "Initial phase deadline has already passed.")
    if duration:
        require(start + duration >= 0, "Initial phase deadline has already passed.")
    owner = spec.get("changed_by_id")
    if owner is not None:
        row_by_id(world["users"], owner, "Initial resident")
    actor(world, owner)
    alarm = world["alarm"]
    allowed_bypass = {key for key, sensor in world["sensors"].items() if allowed_sensor(sensor, mode) and not sensor["always_on"]}
    alarm["bypassed_sensors"] = distinct_list(spec.get("bypassed_sensors", []), allowed_bypass, "Invalid initial bypass sensor.")
    entry_span = seeded_entry_span(world, spec, mode)
    trip_at = start - entry_span
    # A phase underway at time zero has its precursor in the recorder.
    if state in MODES or state in ("pending", "triggered") and mode:
        armed_at = start if state in MODES else trip_at - 42
        if mode_row["exit_delay"]:
            activity(world, armed_at - mode_row["exit_delay"], ALARM_ID, "arming", actor_id=owner)
        if state not in MODES:
            activity(world, armed_at, ALARM_ID, mode, actor_id=owner)
            alarm.update(state=mode, arm_mode=mode)
    if sensor_id:
        sensor = world["sensors"][sensor_id]
        reading = sensor["state"] if active(sensor) else "on"
        activity(world, trip_at, sensor_id, reading, via="Binary sensor")
        sensor["updated_at"] = trip_at
        if reading != sensor["state"]:
            clear_at = min(0, trip_at + 8)
            activity(world, clear_at, sensor_id, sensor["state"], via="Binary sensor")
            sensor["updated_at"] = clear_at
    if entry_span:
        activity(world, trip_at, ALARM_ID, "pending", detail=sensor_id)
        alarm["state"] = "pending"
    phase(
        world,
        state,
        start,
        mode=mode,
        duration=duration,
        cause_sensor=sensor_id,
        origin_actor=owner if state in MODES or state == "arming" else None,
        force=boolean(spec.get("force", False)),
    )
    world["activity"].sort(key=lambda item: item["at"])


def identify(world, code, action, required, resident=None, use_code=False):
    if use_code:
        user = world["users"].get(resident)
        known = world["credentials"].get(resident, "")
        has_permission = user is not None and user["enabled"] and user[f"can_{action}"]
        if not has_permission or not known or not hmac.compare_digest(user["digest"], known):
            raise Invalid("The code is incorrect or not allowed.", "invalid_code")
        return resident
    if not code:
        if required:
            raise Invalid("A code is required.", "invalid_code")
        return None
    for key, user in world["users"].items():
        if user["enabled"] and user[f"can_{action}"] and hmac.compare_digest(user["digest"], generators.digest_code(user["salt"], code)):
            return key
    raise Invalid("The code is incorrect or not allowed.", "invalid_code")


def alarm_op(mode):
    return mode.replace("armed_", "arm_") if mode in MODES else "disarm"


def failure(world, at, reason, message, mode, op, sensors=(), deferred=False):
    args = {
        "entity_id": ALARM_ID,
        "area_id": generators.AREA_ID,
        "reason": reason,
        "sensors": list(sensors),
        "command": op,
        "mode": mode,
        "message": message,
        "deferred": deferred,
    }
    rtcore.note(world, at, "ALARM_FAILED_TO_ARM", args)
    if not deferred:
        report_failure(world, args, at)


def report_failure(world, args, at):
    alarm = world["alarm"]
    alarm["diagnostic"] = {
        "reason": args["reason"],
        "message": args["message"],
        "sensors": args["sensors"],
        "at": at,
        "command": args["command"],
    }
    if args["reason"] == "open_sensors" and alarm["state"] != "triggered":
        alarm["open_sensors"] = {key: world["sensors"][key]["state"] for key in args["sensors"]}
    dispatch(world, "failed", at, mode=args["mode"], sensor_ids=args["sensors"])


def arm_success(world, at, action, mode, user, delay):
    rtcore.note(
        world,
        at,
        "ALARM_COMMAND_SUCCESS",
        {
            "entity_id": ALARM_ID,
            "area_id": generators.AREA_ID,
            "action": action,
            "arm_mode": mode,
            "delay": delay,
            "user": user,
        },
    )


def request_attribution(world, code_user, resident, via_dashboard):
    if code_user:
        return {"origin_actor": code_user}
    if via_dashboard:
        return {"origin_actor": world["profile"]["id"], "origin_name": world["profile"]["name"]}
    return {"origin_actor": resident} if resident else {"via": "Automation"}


def request_alarm(world, action, args, at, *, deferred):
    before = readiness(world)
    alarm = world["alarm"]
    mode = args.get("mode") if action == "arm" else alarm["arm_mode"]
    try:
        code = args.get("code", "")
        require(isinstance(code, str) and len(code) <= 64, "The code is incorrect or not allowed.", "invalid_code")
        resident, use_code = args.get("user"), args.get("use_code", False)
        settings = world["settings"]
        if action == "arm":
            require(
                isinstance(mode, str) and mode in MODES and world["modes"][mode]["enabled"], "This arm mode is disabled.", "not_allowed"
            )
            require(
                alarm["state"] in (DISARMED, *MODES) and alarm["state"] != mode, "The alarm cannot change to that mode now.", "not_allowed"
            )
            required = settings["require_arm_code"] if alarm["state"] == DISARMED else settings["require_switch_code"]
            user = identify(world, code, "arm", required, resident, use_code)
            force = boolean(args.get("force", False))
            skip = boolean(args.get("skip_delay", False))
            require(
                not deferred or not (force or skip) or alarm["state"] == DISARMED,
                "Advanced arming options are available while disarmed.",
                "not_allowed",
            )
            duration = 0 if skip else world["modes"][mode]["exit_delay"]
            blocked, bypassed, ignored = sensor_partition(world, mode, starting=True, delayed=bool(duration), force=force)
            if blocked:
                message = "The alarm could not arm because sensors are open."
                failure(world, at, "open_sensors", message, mode, alarm_op(mode), blocked, deferred=deferred)
                raise Invalid(message, "open_sensors")
            actor(world, user)
            alarm["bypassed_sensors"] = list(dict.fromkeys([*alarm["bypassed_sensors"], *bypassed]))
            alarm["ignored"] = ignored
            phase(
                world,
                "arming" if duration else mode,
                at,
                mode=mode,
                duration=duration,
                force=force,
                **request_attribution(world, user, resident, deferred),
            )
            arm_success(world, at, action, mode, user, duration)
            readiness_note(world, before, at)
            return f"{'Arming' if duration else 'Alarm armed'} · {MODES[mode]}"
        require(alarm["state"] != DISARMED, "The alarm is already disarmed.", "not_allowed")
        user = identify(world, code, "disarm", settings["require_disarm_code"], resident, use_code)
        actor(world, user)
        phase(world, DISARMED, at, **request_attribution(world, user, resident, deferred))
        arm_success(world, at, action, None, user, None)
        readiness_note(world, before, at)
        return "Alarm disarmed."
    except Invalid as exc:
        if exc.code in ("not_allowed", "invalid_code"):
            operation = alarm_op(mode) if action == "arm" and isinstance(mode, str) else "disarm"
            safe_mode = mode if isinstance(mode, str) and mode in MODES else None
            failure(world, at, exc.code, str(exc), safe_mode, operation, deferred=deferred)
        raise


def exit_complete(world, at):
    alarm = world["alarm"]
    mode = alarm["arm_mode"]
    blocked, bypassed, ignored = sensor_partition(world, mode, force=alarm["force"])
    if blocked:
        actor(world, None)
        phase(world, DISARMED, at)
        failure(world, at, "open_sensors", "The alarm could not arm because sensors are open.", mode, alarm_op(mode), blocked)
        return "Arming was cancelled."
    alarm["bypassed_sensors"] = list(dict.fromkeys([*alarm["bypassed_sensors"], *bypassed]))
    alarm["ignored"] = ignored
    phase(world, mode, at, mode=mode, origin_actor=alarm["changed_by_id"])
    return f"{MODES[mode]}."


def begin_trigger(world, at, sensor_id):
    alarm = world["alarm"]
    mode = alarm["arm_mode"]
    duration = world["modes"][mode]["trigger_time"] if mode else 180
    phase(world, "triggered", at, mode=mode, duration=duration, cause_sensor=sensor_id)


def trigger_complete(world, at):
    alarm = world["alarm"]
    mode = alarm["arm_mode"]
    settings = world["settings"]
    if not mode or settings["disarm_after_trigger"]:
        actor(world, None)
        phase(world, DISARMED, at)
        return
    blocked, bypassed, ignored = sensor_partition(world, mode)
    if blocked and not settings["ignore_blocking_on_rearm"]:
        actor(world, None)
        phase(world, DISARMED, at)
        failure(world, at, "open_sensors", "The alarm could not re-arm because sensors are open.", mode, alarm_op(mode), blocked)
        return
    alarm["bypassed_sensors"] = list(dict.fromkeys([*alarm["bypassed_sensors"], *bypassed]))
    alarm["ignored"] = [*ignored, *blocked]
    phase(world, mode, at, mode=mode)


def group_sensor(world, sensor_id, at):
    group = next((item for item in world["groups"].values() if sensor_id in item["members"]), None)
    if not group:
        return sensor_id
    candidates = world["group_candidates"]
    previous = candidates.get(group["id"])
    if previous and at < previous["until"]:
        if previous["sensor"] == sensor_id:
            return None
        del candidates[group["id"]]
        rtcore.cancel_where(world, "GROUP_EXPIRES", group=group["id"])
        return previous["sensor"]
    until = at + group["timeout"]
    candidates[group["id"]] = {"sensor": sensor_id, "until": until}
    rtcore.cancel_where(world, "GROUP_EXPIRES", group=group["id"])
    rtcore.schedule(world, until, "GROUP_EXPIRES", {"group": group["id"], "sensor": sensor_id, "until": until}, priority=1, rank=10)
    return None


def monitor(world, sensor_id, was_active, at):
    sensor = world["sensors"][sensor_id]
    alarm = world["alarm"]
    mode = alarm["arm_mode"]
    state = alarm["state"]
    is_active = active(sensor)
    if not is_active and sensor_id in alarm["ignored"]:
        alarm["ignored"].remove(sensor_id)
    if state == "triggered" or not allowed_sensor(sensor, mode) or sensor_id in alarm["bypassed_sensors"]:
        return
    if state == "arming" and sensor["arm_after_closing"]:
        if is_active:
            rtcore.cancel_where(world, "CLOSE_STABILIZES", sensor=sensor_id)
        elif was_active and sensor["state"] == "off":
            stable_at = at + world["params"]["close_debounce"]
            if stable_at <= alarm["deadline"]:
                rank = list(world["sensors"]).index(sensor_id)
                rtcore.schedule(
                    world,
                    stable_at,
                    "CLOSE_STABILIZES",
                    {"phase": alarm["phase"], "sensor": sensor_id, "closed_at": at},
                    priority=10,
                    rank=rank,
                )
    if not is_active or was_active or sensor_id in alarm["ignored"]:
        return
    if not sensor["always_on"] and state not in (*MODES, "pending"):
        return
    cause = sensor_id if sensor["always_on"] else group_sensor(world, sensor_id, at)
    if cause is None:
        return
    delay = world["modes"][mode]["entry_delay"] if mode and sensor["entry_delay"] and not sensor["always_on"] else 0
    if delay:
        if state != "pending":
            phase(world, "pending", at, mode=mode, duration=delay, cause_sensor=cause)
    else:
        begin_trigger(world, at, cause)


def validate_receipt(world, event_name, args):
    if event_name == "SENSOR_CHANGED":
        patch_keys(args, SENSOR_EVENT_ARGS)
        row_by_id(world["sensors"], args.get("sensor"), "Sensor")
        choice(args.get("state"), STATES, "Unknown sensor state.")
        if args.get("actor") is not None:
            row_by_id(world["users"], args["actor"], "Resident")
    elif event_name == "RESIDENT_COMMAND":
        patch_keys(args, RESIDENT_ARGS)
        choice(args.get("action"), ("arm", "disarm"), "Unknown resident action.")
        if args["action"] == "arm":
            choice(args.get("mode"), MODES, "Unknown resident arm mode.")
        if args.get("user") is not None:
            row_by_id(world["users"], args["user"], "Resident")
        for flag in ("force", "skip_delay", "use_code"):
            if flag in args:
                boolean(args[flag])
        if "code" in args:
            require(isinstance(args["code"], str) and len(args["code"]) <= 64, "Invalid resident code input.")
        require(not args.get("use_code") or (args.get("user") and "code" not in args), "Choose the resident or supply a code.")
    else:
        raise Invalid("Unknown alarm report.")


def apply_event(world, name, args, at):
    before = readiness(world)
    alarm = world["alarm"]
    if name in ("SENSOR_CHANGED", "RESIDENT_COMMAND"):
        try:
            validate_receipt(world, name, args)
        except Invalid as exc:
            args.pop("code", None)
            return False, str(exc)
        if name == "SENSOR_CHANGED":
            sensor_rank = sorted(world["sensors"]).index(args["sensor"])
            state_rank = ("unknown", "unavailable", "on", "off").index(args["state"])
            actor_rank = sorted(world["users"]).index(args["actor"]) + 1 if args.get("actor") else 0
            rank = (sensor_rank * 4 + state_rank) * (len(world["users"]) + 1) + actor_rank
            rtcore.schedule(world, at, "SENSOR_UPDATE_DUE", args, priority=2, rank=rank)
        else:
            user_rank = sorted(world["users"]).index(args["user"]) + 1 if args.get("user") else 0
            action_rank = list(MODES).index(args["mode"]) if args["action"] == "arm" else len(MODES)
            fingerprint = hashlib.sha256(json.dumps(args, sort_keys=True).encode()).hexdigest()
            rank = ((user_rank * 10 + action_rank) << 256) | int(fingerprint, 16)
            rtcore.schedule(world, at, "RESIDENT_REQUEST_DUE", args, priority=4, rank=rank)
            args.pop("code", None)
        return True
    if name == "SENSOR_UPDATE_DUE":
        sensor = world["sensors"][args["sensor"]]
        if sensor["state"] == args["state"]:
            return False, "The sensor was already in this state."
        was_active = active(sensor)
        sensor.update(state=args["state"], updated_at=at)
        activity(world, at, sensor["id"], sensor["state"], actor_id=args.get("actor"), via=None if args.get("actor") else "Binary sensor")
        monitor(world, sensor["id"], was_active, at)
    elif name == "RESIDENT_REQUEST_DUE":
        request = dict(args)
        args.pop("code", None)
        try:
            return True, request_alarm(world, request["action"], request, at, deferred=False)
        except Invalid as exc:
            return False, str(exc)
    elif name == "FAILURE_REPORT_DUE":
        report_failure(world, args, at)
    elif name == "GROUP_EXPIRES":
        candidate = world["group_candidates"].get(args["group"])
        if candidate != {"sensor": args["sensor"], "until": args["until"]}:
            return False, "The correlation window was already cleared."
        del world["group_candidates"][args["group"]]
    else:
        if alarm["phase"] != args.get("phase"):
            return False, "The phase ended before this timer."
        if name in ("EXIT_EXPIRES", "CLOSE_STABILIZES") and alarm["state"] == "arming":
            if name == "CLOSE_STABILIZES":
                sensor = world["sensors"][args["sensor"]]
                if (
                    sensor["state"] != "off"
                    or sensor["updated_at"] != args["closed_at"]
                    or not sensor["enabled"]
                    or not sensor["arm_after_closing"]
                ):
                    return False, "The contact is no longer eligible for early arming."
            text = exit_complete(world, at)
            readiness_note(world, before, at)
            return True, text
        if name == "ENTRY_EXPIRES" and alarm["state"] == "pending":
            begin_trigger(world, at, alarm["candidate"])
        elif name == "TRIGGER_EXPIRES" and alarm["state"] == "triggered":
            trigger_complete(world, at)
        else:
            return False, "The phase timer is no longer active."
    readiness_note(world, before, at)
    return True


def advance(world, elapsed):
    # A refused command can append an audit signal but cannot change product state.
    # Consume those signals before other later work on the event clock.
    pending = []
    for record in reversed(world["log"]):
        if record["seq"] <= world["failure_cursor"]:
            break
        if record["name"] == "ALARM_FAILED_TO_ARM" and record["args"]["deferred"]:
            pending.append(record)
    for record in reversed(pending):
        rtcore.schedule(world, record["at"], "FAILURE_REPORT_DUE", record["args"], priority=1)
        world["failure_cursor"] = record["seq"]
    rtcore.run(world, elapsed, apply_event)


def change_configuration(world, name, args, at):
    alarm = world["alarm"]
    if name == "set_siren":
        apply_device(world, SIREN_ID, boolean(args.get("on")), at)
        return "Siren is on." if args["on"] else "Siren is off."
    if name == "set_setting":
        key = args.get("setting")
        value = setting_value(key, args.get("value"))
        require(
            key != "ignore_blocking_on_rearm" or not world["settings"]["disarm_after_trigger"],
            "Re-arming is disabled while Disarm after triggering is on.",
            "not_allowed",
        )
        world["settings"][key] = value
        return "Setting saved."
    if name == "save_mode":
        row = row_by_id(world["modes"], args.get("mode"), "Mode")
        updated = mode_patch(row, args.get("changes"))
        if not updated["enabled"]:
            require(alarm["arm_mode"] != row["id"], "Disarm before disabling the active mode.", "not_allowed")
            require(
                any(mode["enabled"] and mode["id"] != row["id"] for mode in world["modes"].values()),
                "Keep at least one arm mode enabled.",
                "not_allowed",
            )
        world["modes"][row["id"]] = updated
        return "Mode saved."
    if name == "add_sensors":
        options = {key for key, sensor in world["sensors"].items() if not sensor["configured"]}
        keys = distinct_list(args.get("sensors"), options, "Choose sensors available to add.")
        require(bool(keys), "Select at least one sensor.")
        for key in keys:
            world["sensors"][key].update(configured=True, enabled=True)
        return "Sensors added."
    if name in ("save_sensor", "set_sensor_enabled"):
        sensor = row_by_id(world["sensors"], args.get("sensor"), "Sensor")
        require(sensor["configured"], "Add this sensor to the alarm first.", "not_allowed")
        if name == "save_sensor":
            world["sensors"][sensor["id"]] = sensor_patch(sensor, args.get("changes"))
        else:
            sensor["enabled"] = boolean(args.get("enabled"))
        rtcore.cancel_where(world, "CLOSE_STABILIZES", sensor=sensor["id"])
        for group in world["groups"].values():
            if sensor["id"] in group["members"]:
                world["group_candidates"].pop(group["id"], None)
                rtcore.cancel_where(world, "GROUP_EXPIRES", group=group["id"])
        return "Sensor saved."
    if name == "save_group":
        key = args.get("group")
        if key is None:
            index, new_key = unused_id(world, "group", world["groups"])
            updated = group_row(world, new_key, args.get("changes"))
            world["next_id"] = index
        else:
            existing = row_by_id(world["groups"], key, "Sensor group")
            updated = group_row(world, key, args.get("changes"), existing)
        world["groups"][updated["id"]] = updated
        world["group_candidates"].pop(updated["id"], None)
        rtcore.cancel_where(world, "GROUP_EXPIRES", group=updated["id"])
        return "Sensor group saved."
    if name == "set_user_enabled":
        row = row_by_id(world["users"], args.get("user"), "Resident")
        row["enabled"] = boolean(args.get("enabled"))
        return "User updated."
    if name == "save_user":
        key = args.get("user")
        existing = row_by_id(world["users"], key, "Resident") if key is not None else None
        index, new_key = unused_id(world, "resident", world["users"]) if key is None else (world["next_id"], key)
        salt = generators.digest_code(world["seed"] or world["users"]["resident_owner"]["salt"], f"{new_key}:{world['seq']}")[:24]
        updated = user_row(world, new_key, args.get("changes"), salt, at, existing)
        world["users"][new_key] = updated
        world["next_id"] = index
        return "User saved."
    if name == "set_rule_enabled":
        row = row_by_id(world["rules"], args.get("rule"), "Rule")
        row["enabled"] = boolean(args.get("enabled"))
        return "Rule updated."
    if name in ("save_rule", "test_notification"):
        key = args.get("rule")
        existing = row_by_id(world["rules"], key, "Rule") if key is not None else None
        if name == "test_notification":
            rule = rule_row(world, key, "notification", args.get("changes"), at, existing, testing=True)
            deliver(world, rule, at, "test", message_context(world))
            return "Test notification sent."
        index, new_key = unused_id(world, "rule", world["rules"]) if key is None else (world["next_id"], key)
        rule = rule_row(world, new_key, args.get("kind"), args.get("changes"), at, existing)
        world["rules"][new_key] = rule
        world["next_id"] = index
        return "Rule saved."
    if name == "dismiss_notification":
        row = row_by_id(world["notifications"], args.get("notification"), "Notification")
        require(
            row["target"] == "notify.persistent" and row["id"] not in world["dismissed"],
            "This notification is no longer open.",
            "not_found",
        )
        world["dismissed"].append(row["id"])
        return "Notification dismissed."
    raise Invalid("That alarm command is unavailable.", "unknown_command")


def apply_command(world, command, elapsed):
    name = command.get("operation")
    at = max(world["elapsed"], elapsed)
    args = {key: value for key, value in command.items() if key != "operation"}
    log_command = copy.deepcopy(command)
    log_command.pop("code", None)
    if isinstance(log_command.get("changes"), dict):
        log_command["changes"].pop("code", None)
    before = readiness(world)
    try:
        listed = COMMANDS.get(name) if isinstance(name, str) else None
        require(listed is not None, "That alarm command is unavailable.", "unknown_command")
        patch_keys(args, listed["args"])
        if "surface" in args:
            surfaces = ("detail",) if name == "set_siren" else ("standard", "detail")
            choice(args["surface"], surfaces, "Choose an available alarm card.")
            require(not (args.get("force") or args.get("skip_delay")), "Advanced arming options are on the Hushgate card.")
        if "via_overview" in args:
            require(args["via_overview"] is True, "Choose Overview to open the alarm dashboard.")
        if name in ("arm", "disarm"):
            message = request_alarm(world, name, args, at, deferred=True)
        else:
            message = change_configuration(world, name, args, at)
            readiness_note(world, before, at)
    except Invalid as exc:
        return rtcore.command_result(world, at, log_command, False, str(exc), exc.code)
    return rtcore.command_result(world, at, log_command, True, message)


def next_state(world):
    alarm = world["alarm"]
    state = alarm["state"]
    if state == "arming":
        return alarm["arm_mode"]
    if state == "pending":
        return "triggered"
    if state == "triggered" and alarm["deadline"] is not None:
        return DISARMED if world["settings"]["disarm_after_trigger"] else alarm["arm_mode"] or DISARMED
    return state


def public_world(world):
    alarm = world["alarm"]
    visible_alarm = {key: alarm[key] for key in ALARM_PUBLIC_FIELDS}
    # A failed arming or trigger keeps its original sensor identity. Poll the latest reading.
    visible_alarm["open_sensors"] = {key: world["sensors"][key]["state"] for key in alarm["open_sensors"]}
    visible_alarm.update(next_state=next_state(world), ready=readiness(world))
    current_users = {
        key: {name: value for name, value in user.items() if name not in ("salt", "digest")} for key, user in world["users"].items()
    }
    dismissed = set(world["dismissed"])
    notifications = [
        notice
        for key, notice in reversed(world["notifications"].items())
        if notice["target"] == "notify.persistent" and key not in dismissed
    ]
    seconds, progress = None, None
    if alarm["delay"] is not None and alarm["deadline"] is not None:
        remaining = min(alarm["delay"], max(0.0, alarm["deadline"] - world["elapsed"]))
        seconds = math.ceil(remaining)
        progress = round(remaining / alarm["delay"], 4)
    # The recorder retains its full episode history. The working set of recent rows stays
    # below the interface size cap and is supplied newest first.
    activity_rows = world["activity"][-RECORDER_WINDOW:][::-1]
    return {
        "alarm": visible_alarm,
        "settings": dict(world["settings"]),
        "modes": world["modes"],
        "sensors": world["sensors"],
        "dashboard_sensors": world["dashboard_sensors"],
        "groups": world["groups"],
        "users": current_users,
        "rules": world["rules"],
        "targets": world["targets"],
        "notifications": notifications,
        "notification_count": len(notifications) if world["params"]["announce_notifications"] else 0,
        "activity": activity_rows,
        "activity_total": len(world["activity"]),
        "sources": source_entities(world),
        "profile": world["profile"],
        "epoch": world["epoch"],
        "clock": {"elapsed": world["elapsed"], "horizon": world["horizon"], "remaining": seconds, "progress": progress},
    }


def terminal_reason(world):
    return None
