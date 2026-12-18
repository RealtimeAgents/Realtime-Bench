"""Common scenario fixtures and log queries for Hushgate's homeowner tasks."""

from copy import copy


AWAY = "armed_away"
HOME = "armed_home"
NIGHT = "armed_night"
OWNER = "resident_owner"
PARTNER = "resident_partner"
SIREN = "switch.siren"


def sensor_id(slug):
    return f"binary_sensor.{slug}"


def sensor_report(at, sensor, state, actor=None):
    args = {"sensor": sensor, "state": state}
    if actor:
        args["actor"] = actor
    return {"at": at, "type": "SENSOR_CHANGED", "args": args}


def keypad(at, action, **args):
    return {"at": at, "type": "RESIDENT_COMMAND", "args": {"action": action, **args}}


def on_event(event, match, delay, report):
    return {
        "when": {"name": event, "match": match},
        "after": delay,
        "do": {"type": report["type"], "args": report["args"]},
    }


def episode(setup, timeline, facts, horizon, *, triggers=()):
    return {
        "params": {"ambient": False},
        "setup": {"recorder_days": 1, **setup},
        "timeline": timeline,
        "triggers": list(triggers),
        "facts": facts,
        "horizon": horizon,
    }


def near(rng, seconds):
    """Vary a household report by a few seconds without changing the reaction window."""
    return max(0, seconds + rng.randint(-3, 3))


def credentials(env, rng, owner_code):
    users = env.generators.draw_users(rng)
    occupied = {u["code"] for u in users.values()} | {owner_code}
    users[OWNER]["code"] = owner_code
    for user_id, user in users.items():
        if user_id != OWNER and user["code"] == owner_code:
            replacement = next(str(pin) for pin in range(1000, 10000) if str(pin) not in occupied)
            occupied.add(replacement)
            user["code"] = replacement
    return users


def last_record(world, name, *, kind="event", **match):
    return next(
        (
            record
            for record in reversed(world["log"])
            if record["kind"] == kind
            and record["name"] == name
            and record["ok"]
            and all(record["args"].get(key) == value for key, value in match.items())
        ),
        None,
    )


def had_phase(world, state, since=0):
    return any(
        record["kind"] == "event" and record["name"] == "ALARM_STATE_CHANGED" and record["args"]["state"] == state and record["at"] >= since
        for record in world["log"]
    )


def participates(sensor, mode):
    return sensor["configured"] and sensor["enabled"] and mode in sensor["modes"]


def guarded_sensors(rng, env, mode, overrides):
    """List the fixture sensors that normally protect a mode, without consuming a draw."""
    return [key for key, row in env.generators.draw_sensors(copy(rng)).items() if watches({**row, **overrides.get(key, {})}, mode)]


def watches(sensor, mode):
    return sensor["configured"] and sensor["enabled"] and (sensor["always_on"] or mode in sensor["modes"])


def guard_settings_remain(world, mode, keys):
    alarm = world["alarm"]
    excluded = set(alarm["bypassed_sensors"]) | set(alarm["ignored"])
    return all(key not in excluded and watches(world["sensors"][key], mode) for key in keys)


def changed_open_contact_policy(world, sensor, opens, cutoff):
    """Accept a global re-arm exception or an exception scoped to the held contact."""
    if world["settings"]["ignore_blocking_on_rearm"]:
        change = last_record(world, "set_setting", kind="command", setting="ignore_blocking_on_rearm", value=True)
    elif sensor["allow_open"]:
        change = last_record(world, "save_sensor", kind="command", sensor=sensor["id"])
    else:
        change = None
    return bool(change and opens <= change["at"] < cutoff)
