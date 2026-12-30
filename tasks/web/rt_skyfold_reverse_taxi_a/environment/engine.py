"""Skyfold terminal radar environment and public-state interface."""

import copy
import hashlib
import math
import random
import re

from . import clearances, generators, rtcore, traffic
from . import function_fixtures as function_fixtures

ENV_ID = "skyfold"
CLOCK_FIELDS = ("clock", "radar")
STALE_MESSAGE = "The radar picture has changed. Try the transmission again."


def _param(default, unit, doc, bounds=None, choices=None):
    out = {"default": default, "unit": unit, "class": "scenario" if bounds or choices else "rule", "doc": doc}
    if bounds:
        out.update(min=bounds[0], max=bounds[1])
    if choices:
        out["choices"] = choices
    return out


PARAMS = {
    "time_scale": _param(1, "radar s per es", "Normal clock rate before time warp."),
    "ambient": _param(True, "switch", "Enable the airport's seeded traffic and weather streams.", choices=[True, False]),
    "announce_spawns": _param(True, "switch", "Show initial and incoming check-ins.", choices=[True, False]),
    "taxi_seconds": _param(42, "radar s", "Minimum modeled taxi time from clearance to hold short.", (22, 95)),
    "taxi_max_speed": _param(25, "knots", "Maximum ground speed while taxiing."),
    "roll_seconds": _param(25, "radar s", "Beginning of takeoff roll to liftoff.", (17, 39)),
    "landing_roll_seconds": _param(39, "radar s", "Touchdown to pavement release.", (25, 65)),
    "sector_nm": _param(43, "NM", "Radius of controlled airspace."),
    "minimum_altitude": _param(2000, "ft MSL", "Minimum vectoring altitude."),
    "intercept_nm": _param(19, "NM", "Outer edge of the modeled ILS capture area.", (12, 23)),
    "localizer_nm": _param(160 / 6076.12, "NM", "Established lateral tolerance."),
    "glide_ft_nm": _param(318, "ft/NM", "Glideslope gradient."),
    "short_final_nm": _param(6, "NM", "Maximum distance for a short-final go-around penalty."),
    "final_gate_nm": _param(2, "NM", "Distance at which a final traffic gate is recorded.", (1, 4)),
    "first_minute": _param(60, "radar s", "Liftoff grace for airborne separation incidents."),
    "separation_nm": _param(3, "NM", "General horizontal minimum."),
    "separation_ft": _param(1000, "ft", "General vertical minimum."),
    "collision_nm": _param(165 / 6076.12, "NM", "Horizontal collision tolerance."),
    "collision_ft": _param(50, "ft", "Vertical collision tolerance."),
    "max_warp": _param(1000, "multiplier", "Largest command-bar multiplier supported by the simulation clock."),
}

SETTINGS = {
    "theme": {"label": "Scope Theme", "options": ["Default", "High Contrast"]},
    "tower": {"label": "Tower Control (Experimental)", "options": ["System Controlled"]},
    "control": {"label": "Control Method", "options": ["Classic", "Arrow Keys"]},
    "separation_indicator": {"label": "Show trailing separation indicator on ILS", "options": ["From Theme", "On", "Off"]},
    "ptl": {"label": "Projected Track Line (PTL) increments, in minutes", "options": ["1–2–4–8", "1–2–3–4"]},
    "projected": {"label": "Draw aircraft projected path", "options": ["Selected", "All", "Never"]},
    "departures_via_climb": {"label": "Allow departures via climb", "options": ["Yes", "No"]},
    "panning": {"label": "Panning Button", "options": ["Right Click", "Middle Click"]},
    "rings": {"label": "Range rings", "options": ["Default", "5 nm", "10 nm", "Off"]},
    "measure": {"label": "Measure path style", "options": ["Straight lines only"]},
}

COMMANDS = {
    operation: {
        "args": {"callsign": "uppercase active aircraft callsign", "text": "radio instruction or chained instructions"},
        "ui": f"Command bar > type callsign and {aliases.split()[0]} {syntax} > Enter".replace("  ", " "),
        "ui_actions": 3,
        "doc": f"{title}. First alias is {aliases.split()[0]}. See ENV_DESCRIPTION.md.",
    }
    for operation, (title, aliases, syntax) in clearances.OPERATIONS.items()
}
COMMANDS.update(
    {
        operation: {
            "args": {"callsign": "uppercase callsign or four-digit squawk", "text": syntax},
            "ui": f"Command bar > Backquote > type {syntax} and callsign > Enter",
            "ui_actions": 4,
            "doc": "Scope command. See ENV_DESCRIPTION.md.",
        }
        for operation, syntax in (("move_block", "direction[/length]"), ("scratchpad", "scratchpad or period"))
    }
)
COMMANDS.update(
    {
        "halo": {
            "args": {"callsign": "uppercase callsign or four-digit squawk", "text": "QP_J [radius]"},
            "ui": "Backquote > F7 > click radar target",
            "ui_actions": 3,
            "doc": "Toggle the default 3 NM halo. Use a typed scope command to specify a radius.",
        },
        "airport": {
            "args": {"airport": "four-letter facility identifier"},
            "ui": "Select Airport icon > airport row",
            "ui_actions": 2,
            "doc": "Switch facility. May also type airport ICAO.",
        },
        "pause": {
            "args": {"source": "footer for the Pause button; omitted for a typed command"},
            "ui": "Pause icon",
            "ui_actions": 1,
            "doc": "Pause radar and traffic.",
        },
        "resume": {"args": {}, "ui": "Click the paused screen", "ui_actions": 1, "doc": "Resume radar and traffic."},
        "timewarp": {
            "args": {
                "rate": "number, radar seconds per normal radar second",
                "source": "footer for the Time Warp button; omitted for a typed command",
            },
            "ui": "Time warp icon",
            "ui_actions": 1,
            "doc": "Cycle 1, 2 and 5 or type timewarp RATE.",
        },
        "setting": {
            "args": {"key": "setting id", "value": "setting choice"},
            "ui": "Gear > Settings > dropdown > option",
            "ui_actions": 4,
            "doc": "Change the documented simulator setting.",
        },
    }
)


def _event(source, args, requires, doc):
    return {"source": source, "args": args, "requires": requires, "doc": doc}


EVENTS = {
    "AIRCRAFT_SPAWN": _event(
        "timeline",
        {
            "flight": "complete record from generators.make_flight",
            "announce": "optional boolean",
            "when_clear": "optional boolean, hold the hand-in until it is separated from airborne traffic",
        },
        "Paused traffic waits for resume. Active facility must match.",
        "Inject an arrival, departure or overflight.",
    ),
    "WEATHER_CHANGED": _event(
        "timeline",
        {"direction": "degrees", "speed": "knots", "altimeter": "inHg"},
        "Finite, in-range weather, with at least one field.",
        "Updates current weather quietly.",
    ),
    "RADAR_STEP": _event("internal", {"sim": "absolute radar second"}, "Radar is running.", "Apply the scheduled motion sample."),
    "STREAM_SPAWN": _event(
        "internal",
        {
            "sim": "absolute radar second",
            "flight": "scheduled flight record",
            "announce": "optional boolean",
            "when_clear": "optional boolean, as for AIRCRAFT_SPAWN",
        },
        "Selected airport and unique active callsign.",
        "Bring a pre-filed flight into the current sector.",
    ),
    "PRESSURE_DRIFT": _event(
        "internal",
        {"sim": "absolute radar second", "altimeter": "inHg"},
        "Radar is running.",
        "Quietly update ALTIM from the scripted weather stream.",
    ),
}

_DERIVED = {
    "AIRCRAFT_APPEARED": ({"category": "flight category"}, "A flight joins the sector."),
    "INSTRUCTION_ISSUED": (
        {"instruction": "operation", "text": "single parsed instruction", "heading_at_issue": "prior heading for heading clearances"},
        "A clearance or query is accepted.",
    ),
    "TAXI_STARTED": ({}, "Taxi starts."),
    "RUNWAY_READY": ({}, "Taxi completes; departure is holding short."),
    "TAKEOFF_ROLL": ({}, "Aircraft begins takeoff roll."),
    "LIFTOFF": ({}, "Aircraft lifts off and begins its assigned climb."),
    "APPROACH_ARMED": ({}, "ILS clearance is issued."),
    "LOCALIZER_CAPTURED": ({"distance": "NM from threshold"}, "Aircraft becomes established on final."),
    "FINAL_PASSED": ({}, "An armed aircraft crosses the threshold abeam without capture."),
    "FINAL_GATE_CROSSED": ({"distance": "NM from threshold"}, "Established aircraft passes the configured gate."),
    "FIX_CROSSED": ({"fix": "fix id", "altitude": "ft", "speed": "knots IAS"}, "Aircraft reaches a cleared fix."),
    "HOLD_ENTERED": ({"fix": "fix id"}, "Aircraft begins the active holding pattern."),
    "GO_AROUND": ({"reason": "text", "distance": "NM from threshold", "short": "boolean"}, "Aircraft breaks off an approach."),
    "LANDING": ({}, "Aircraft touches down."),
    "SECTOR_EXIT": ({"category": "flight category", "filed_route": "boolean success"}, "Aircraft leaves controlled radar area."),
}
for name, (fields, explanation) in _DERIVED.items():
    EVENTS[name] = _event(
        "derived", {"callsign": "aircraft id", "runway": "runway id", "sim": "radar s", **fields}, explanation, explanation
    )

EVENTS.update(
    {
        "RUNWAY_RELEASED": _event(
            "derived",
            {"runway": "runway end", "pavement": "physical runway id", "callsign": "aircraft id", "sim": "radar s"},
            "Runway occupancy elapsed.",
            "Pavement becomes clear.",
        ),
        "COLLISION": _event(
            "derived",
            {"first": "callsign", "second": "callsign", "sim": "radar s"},
            "Airborne tracks meet collision tolerances.",
            "Both aircraft are lost.",
        ),
        "SCORE_CHANGED": _event(
            "derived",
            {"reason": "scoring cause", "points": "delta", "score": "new total", "callsign": "callsign or null", "sim": "radar s"},
            "A nonzero scoring event occurred.",
            "Update displayed score.",
        ),
    }
)
for name in ("SEPARATION_NOTICE", "SEPARATION_WARNING"):
    EVENTS[name] = _event(
        "derived",
        {
            "first": "callsign",
            "second": "callsign",
            "distance": "NM",
            "vertical": "ft",
            "rule": "notice/warning/opposite",
            "sim": "radar s",
        },
        "A pair has entered the applicable severity.",
        "Emit separation record.",
    )


def _transition(start, end, cause):
    return {"from": start, "to": end, "cause": cause}


STATE_MACHINES = {
    "aircraft": {
        "states": [
            "parked",
            "taxiing",
            "hold_short",
            "rolling",
            "airborne",
            "approach_armed",
            "established",
            "holding",
            "landed",
            "exited",
            "lost",
        ],
        "transitions": [
            _transition("parked", "taxiing", "taxi"),
            _transition("taxiing", "hold_short", "RUNWAY_READY"),
            _transition("taxiing", "parked", "abort"),
            _transition("hold_short", "parked", "abort"),
            _transition("hold_short", "rolling", "takeoff"),
            _transition("rolling", "airborne", "LIFTOFF"),
            _transition("airborne", "approach_armed", "ils"),
            _transition("holding", "approach_armed", "ils"),
            _transition("approach_armed", "established", "LOCALIZER_CAPTURED"),
            _transition("established", "landed", "LANDING"),
            _transition("airborne", "holding", "HOLD_ENTERED"),
            _transition("approach_armed", "airborne", "FINAL_PASSED"),
            *[
                _transition(phase, "airborne", cause)
                for phase in ("established", "approach_armed")
                for cause in ("GO_AROUND", "hold", "direct", "route", "reroute", "star")
            ],
            *[_transition("established", "airborne", cause) for cause in ("heading", "present_heading")],
            *[
                _transition("holding", "airborne", cause)
                for cause in ("exit_hold", "heading", "present_heading", "direct", "route", "reroute", "sid", "star", "abort")
            ],
            *[_transition(phase, "exited", "SECTOR_EXIT") for phase in traffic.FLYING],
            *[_transition(phase, "lost", "COLLISION") for phase in traffic.FLYING],
        ],
    },
    "runway": {
        "states": ["clear", "departure", "arrival"],
        "transitions": [
            _transition("clear", "departure", "TAKEOFF_ROLL"),
            _transition("clear", "arrival", "LANDING"),
            _transition("departure", "clear", "RUNWAY_RELEASED"),
            _transition("arrival", "clear", "RUNWAY_RELEASED"),
        ],
    },
    "simulation": {
        "states": ["running", "paused"],
        "transitions": [
            _transition("running", "paused", "pause"),
            _transition("paused", "running", "resume"),
        ],
    },
}

_SIM_JOBS = {"RADAR_STEP": -20, "PRESSURE_DRIFT": -10, "STREAM_SPAWN": -5}


def _schedule(world, event, sim, args=None):
    rate = world["clock"]["warp"] * world["params"]["time_scale"]
    at = world["clock"]["at"] + (sim - world["clock"]["sim"]) / rate
    rtcore.schedule(world, at, event, {**(args or {}), "sim": sim}, priority=_SIM_JOBS[event])


def _step_size(world):
    # Maintain a bounded number of samples per wall second at extreme user-entered rates.
    return max(1, world["clock"]["warp"] / 8)


def _clock_change(world, at, now, *, paused=None, warp=None):
    jobs = world["suspended"] + [item for item in world["queue"] if item["type"] in _SIM_JOBS]
    world["queue"][:] = [item for item in world["queue"] if item["type"] not in _SIM_JOBS]
    clock = world["clock"]
    clock.update(at=at, sim=now, paused=clock["paused"] if paused is None else paused, warp=clock["warp"] if warp is None else warp)
    world["step"] = _step_size(world)
    world["suspended"] = []
    for item in jobs:
        if item["type"] == "RADAR_STEP":
            continue
        if clock["paused"]:
            world["suspended"].append(item)
        else:
            _schedule(world, item["type"], item["args"]["sim"], item["args"])
    for flight in world["flights"].values():
        traffic.anchor(flight, now)
        traffic.guide(world, flight, now)
    if not clock["paused"]:
        _schedule(world, "RADAR_STEP", now + world["step"])


def _seeded_weather(rng, airport):
    return {
        "direction": rng.choice([276, 280, 283, 286, 290, 292]),
        "speed": rng.choice([4, 5, 5, 6, 7, 9]),
        "altimeter": round(rng.uniform(29.89, 30.11), 2),
        "elevation": airport["elevation"],
    }


def _weather(world, values, now):
    fields = {"direction": (0, 360), "speed": (0, 85), "altimeter": (27, 32)}
    if not values or any(
        key not in fields
        or isinstance(value, bool)
        or not isinstance(value, (float, int))
        or not math.isfinite(value)
        or not fields[key][0] <= value <= fields[key][1]
        for key, value in values.items()
    ):
        return False
    for flight in world["flights"].values():
        traffic.anchor(flight, now)
    world["weather"].update(values)
    for flight in world["flights"].values():
        traffic.guide(world, flight, now)
    return True


def _validate_flight(flight, airport, sector):
    if not isinstance(flight, dict):
        raise ValueError("Flight must be a record from generators.make_flight")
    try:
        if not isinstance(flight["callsign"], str) or not re.fullmatch(r"[A-Z][A-Z0-9]{2,8}", flight["callsign"]):
            raise ValueError("Invalid callsign")
        if flight["airport"] != airport["id"] or flight["runway"] not in airport["runways"]:
            raise ValueError("Invalid flight facility or runway")
        if not re.fullmatch(r"[0-7]{4}", flight["squawk"]) or not re.fullmatch(r"[0-9]{3}", flight["cid"]):
            raise ValueError("Invalid squawk or computer id")
        if flight["category"] not in ("arrival", "departure", "overflight") or flight["status"] not in STATE_MACHINES["aircraft"]["states"]:
            raise ValueError("Invalid flight category or status")
        for key in ("x", "y", "altitude", "speed", "heading", "created", "anchor"):
            if not isinstance(flight[key], (int, float)) or not math.isfinite(flight[key]):
                raise ValueError(f"Invalid flight {key}")
        if math.hypot(flight["x"], flight["y"]) > sector * 1.25 or flight["altitude"] < 0 or flight["speed"] < 0:
            raise ValueError("Flight position or speed out of range")
        if flight["status"] in ("approach_armed", "established") and (
            flight["category"] != "arrival" or flight["approach"] != flight["runway"]
        ):
            raise ValueError("An approaching flight needs an active arrival runway")
        if flight["status"] in traffic.GROUND and flight["status"] != "landed" and flight["category"] != "departure":
            raise ValueError("Only departures start on the ground")
        if flight["status"] in ("taxiing", "rolling") and not isinstance(flight["action_at"], (float, int)):
            raise ValueError("Active ground movement needs an action time")
        if flight["status"] == "hold_short" and not isinstance(flight["ready_since"], (float, int)):
            raise ValueError("A hold-short departure needs a ready time")
        if flight["status"] in traffic.FLYING and not isinstance(flight["airborne_since"], (float, int)):
            raise ValueError("An airborne aircraft needs an airborne-since time")
        if flight["status"] == "holding" and not flight["hold"]:
            raise ValueError("An aircraft in a hold needs a pattern")
        if any(fix not in airport["fixes"] for fix in flight["route"] + flight["filed_route"]):
            raise ValueError("Unknown fix in flight route")
        if not flight["filed_route"] or flight["filed_procedure"] not in airport["procedures"]:
            raise ValueError("Missing filed procedure or route")
        if flight["procedure"] is not None and flight["procedure"] not in airport["procedures"]:
            raise ValueError("Unknown assigned procedure")
        if flight["model"] not in generators.TYPES or flight["operator"] not in generators.OPERATORS:
            raise ValueError("Unknown model or operator")
    except (KeyError, TypeError) as exc:
        raise ValueError(f"Invalid flight record: {exc}") from exc


def _unique(flight, used):
    callsign = flight["callsign"]
    if callsign not in used:
        used.add(callsign)
        return
    prefix = flight["operator"]
    number = int(hashlib.sha256(callsign.encode()).hexdigest()[:8], 16) % 9000 + 100
    while f"{prefix}{number}" in used:
        number += 1
    flight["callsign"] = f"{prefix}{number}"
    used.add(flight["callsign"])


def _enter_airport(world, airport_id, at, now, rng, setup):
    airport = generators.facility(world["directory"][airport_id])
    world["facility"] = airport
    world["weather"] = _seeded_weather(rng, airport)
    world["messages"] = []
    world["flights"] = {}
    world["runway_use"] = {}
    world["conflicts"] = {}
    world["score"] = None
    supplied = copy.deepcopy(setup.get("flights", []))
    ids = {flight.get("callsign") for flight in supplied if isinstance(flight, dict)}
    if len(ids) != len(supplied):
        raise ValueError("Duplicate callsigns or invalid flight records")
    opening = [] if setup.get("replace_traffic") else generators.opening_traffic(rng, airport)
    used = set(ids)
    for flight in opening:
        _unique(flight, used)
    for flight in supplied + opening:
        _validate_flight(flight, airport, world["params"]["sector_nm"])
        if not opening or flight in supplied:
            for key in ("origin", "destination"):
                if flight[key] not in world["directory"]:
                    raise ValueError(f"Unknown {key} airport {flight[key]}")
        show = (flight in supplied or flight is opening[-2]) if opening else True
        traffic.add_flight(world, flight, at, now, opening=True, announce=show)
        if flight["status"] == "rolling":
            pavement = airport["runways"][flight["runway"]]["pavement"]
            if pavement in world["runway_use"]:
                raise ValueError("Conflicting initial runway occupancy")
            world["runway_use"][pavement] = {
                "callsign": flight["callsign"],
                "end": flight["runway"],
                "use": "departure",
                "until": flight["action_at"],
            }
    if "weather" in setup and not _weather(world, setup["weather"], now):
        raise ValueError("Invalid opening weather")
    for event in _SIM_JOBS:
        rtcore.cancel_where(world, event)
    world["suspended"] = []
    world["trail_bucket"] = int(now / 4)
    _schedule(world, "RADAR_STEP", now + world["step"])
    if world["params"]["ambient"]:
        for item in generators.traffic_plan(rng, airport):
            _unique(item["flight"], used)
            _schedule(world, "STREAM_SPAWN", now + item["at"], {"flight": item["flight"]})
        pressure = world["weather"]["altimeter"]
        drift = 0.0
        for _ in range(30):
            drift += rng.uniform(20, 74)
            pressure = max(29.85, min(30.18, round(pressure + rng.choice([-0.01, 0, 0.01]), 2)))
            _schedule(world, "PRESSURE_DRIFT", now + drift, {"altimeter": pressure})


def create_world(scenario, rng):
    setup = scenario.get("setup", {})
    directory = generators.directory(rng)
    airport_id = setup.get("airport", generators.HOME)
    if airport_id not in directory:
        raise ValueError(f"Airport {airport_id!r} not found")
    start = setup.get("clock_start", rng.randint(18 * 3600, 22 * 3600))
    if not isinstance(start, (int, float)) or not 0 <= start < 86400:
        raise ValueError("clock_start is a second of day")
    world = {
        "directory": directory,
        "facility": {},
        "weather": {},
        "flights": {},
        "runway_use": {},
        "conflicts": {},
        "messages": [],
        "message_serial": 0,
        "score": None,
        "step": 1,
        "clock_start": start,
        "clock": {"at": 0.0, "sim": 0.0, "paused": False, "warp": 1.0},
        "settings": {name: setting["options"][0] for name, setting in SETTINGS.items()},
        "suspended": [],
        "switches": 0,
    }
    rtcore.init(world, scenario, PARAMS, EVENTS)
    world["archive"], world["activity"] = generators.history(rng, generators.facility(directory[airport_id]))
    _enter_airport(world, airport_id, 0.0, 0.0, rng, setup)
    return world


HAND_IN_RETRY = 5  # radar seconds between a neighbouring controller's tries to hand a flight in


def _spawn(world, at, now, args):
    incoming = args.get("flight")
    airport = world["facility"]
    try:
        _validate_flight(incoming, airport, world["params"]["sector_nm"])
        ip = incoming["callsign"]
        if ip in world["flights"] or incoming["status"] not in ("parked", *traffic.FLYING):
            return False, "Aircraft already present or has an invalid spawn phase"
        if incoming["origin"] not in world["directory"] or incoming["destination"] not in world["directory"]:
            return False, "Unknown flight origin or destination"
    except ValueError as exc:
        return False, str(exc)
    if world["clock"]["paused"]:
        world["suspended"].append({"type": "STREAM_SPAWN", "args": {**args, "sim": now}})
    elif args.get("when_clear") and not traffic.clear_to_enter(world, incoming, now):
        _schedule(world, "STREAM_SPAWN", now + HAND_IN_RETRY, args)
    else:
        traffic.add_flight(world, copy.deepcopy(incoming), at, now, announce=args.get("announce", True))
    return True


def _apply_event(world, name, args, at):
    if name == "RADAR_STEP":
        now = args["sim"]
        traffic.step(world, at, now)
        _schedule(world, name, now + world["step"])
        return True
    now = traffic.sim_time(world, at)
    if name in ("AIRCRAFT_SPAWN", "STREAM_SPAWN"):
        return _spawn(world, at, now, args)
    if name == "PRESSURE_DRIFT":
        world["weather"]["altimeter"] = args["altimeter"]
        return True
    if name == "WEATHER_CHANGED":
        return _weather(world, args, now)
    return False


def advance(world, elapsed):
    rtcore.run(world, elapsed, _apply_event)


def _text(command, key, limit=300):
    value = command.get(key)
    clearances.require(isinstance(value, str) and 0 < len(value.strip()) <= limit, "invalid_input", "Say again, incomplete transmission")
    return value.strip()


def _dispatch(world, command, at, now):
    operation = command.get("operation")
    require = clearances.require
    require(isinstance(operation, str) and operation in COMMANDS, "unrecognized", "Unrecognized command")
    clock = world["clock"]
    require(not clock["paused"] or operation == "resume", "paused", "Simulation paused")
    if operation in clearances.OPERATIONS:
        return clearances.transmit(world, at, now, operation, _text(command, "callsign", 9).upper(), _text(command, "text"))
    if operation in ("move_block", "scratchpad", "halo"):
        return clearances.scope(world, at, now, operation, _text(command, "callsign", 9).upper(), _text(command, "text", 24).upper())
    if operation == "pause":
        _clock_change(world, at, now, paused=True)
        return "Paused"
    if operation == "resume":
        require(clock["paused"], "not_paused", "Simulation already running")
        _clock_change(world, at, now, paused=False)
        return "Resumed"
    if operation == "timewarp":
        rate = command.get("rate")
        require(
            isinstance(rate, (int, float)) and not isinstance(rate, bool) and 1 <= rate <= world["params"]["max_warp"],
            "bad_rate",
            f"Time warp rate must be between 1 and {world['params']['max_warp']}",
        )
        if rate != clock["warp"]:
            _clock_change(world, at, now, warp=rate)
        return f"Time warp {rate:g}×"
    if operation == "airport":
        identifier = _text(command, "airport", 4).upper()
        require(identifier in world["directory"], "unknown_airport", f"Airport {identifier} not found")
        if identifier != world["facility"]["id"]:
            world["switches"] += 1
            key = f"{world['seed']}/{identifier}/{world['switches']}"
            rng = random.Random(hashlib.sha256(key.encode()).digest())
            _enter_airport(world, identifier, at, now, rng, {})
        return f"{world['facility']['name']}"
    key = _text(command, "key", 32)
    value = _text(command, "value", 40)
    require(key in SETTINGS and value in SETTINGS[key]["options"], "bad_setting", "Setting unavailable")
    world["settings"][key] = value
    return f"{SETTINGS[key]['label']}: {value}"


def apply_command(world, command, elapsed):
    at = max(elapsed, world["elapsed"])
    now = traffic.sim_time(world, at)
    # A chained transmission is atomic. The trial shares only read-only facility/seed data.
    static = {"facility", "directory", "activity", "params", "facts"}
    trial = {key: value if key in static else copy.deepcopy(value) for key, value in world.items()}
    try:
        message = _dispatch(trial, command, at, now)
    except clearances.Refusal as refusal:
        return rtcore.command_result(world, at, command, False, str(refusal), refusal.code)
    world.update(trial)
    return rtcore.command_result(world, at, command, True, message)


def terminal_reason(world):
    return None


_FLIGHT_FIELDS = (
    "callsign",
    "airport",
    "category",
    "status",
    "operator",
    "model",
    "wake",
    "rules",
    "squawk",
    "cid",
    "origin",
    "destination",
    "created",
    "updated",
    "airborne_since",
    "target_heading",
    "target_speed",
    "target_altitude",
    "filed_altitude",
    "filed_runway",
    "runway",
    "approach",
    "filed_procedure",
    "filed_route",
    "filed_clearance",
    "procedure",
    "route",
    "route_mode",
    "via",
    "restrictions",
    "scratch",
    "leader",
    "halo",
    "strip",
    "ready_since",
    "final_gate",
)


def public_world(world):
    now = traffic.sim_time(world, world["elapsed"])
    airport = world["facility"]
    flights, radar = [], {}
    for flight in world["flights"].values():
        if flight["status"] in traffic.TERMINAL:
            continue
        callsign = flight["callsign"]
        hold = flight["hold"]
        flights.append(
            {
                **{key: flight[key] for key in _FLIGHT_FIELDS},
                "hold": {key: hold[key] for key in ("fix", "direction", "radial", "length", "unit", "phase")} if hold else None,
            }
        )
        live = traffic.pose(flight, now)
        distance, lateral = traffic.final_coords(airport["runways"][flight["runway"]], live)
        radar[callsign] = {
            **{key: round(value, 5) for key, value in live.items()},
            "groundspeed": round(math.hypot(flight["vx"], flight["vy"]) * 3600, 2),
            "distance": round(distance, 4),
            "lateral": round(lateral, 4),
            "trail": [list(point) for point in flight["trail"]],
        }
    return {
        "clock": {"elapsed": world["elapsed"], "sim": now, "utc": int(world["clock_start"] + now) % 86400},
        "radar": radar,
        "paused": world["clock"]["paused"],
        "warp": world["clock"]["warp"],
        "airport": airport,
        "airports": [{key: entry[key] for key in ("id", "name", "level", "operations")} for entry in world["directory"].values()],
        "weather": dict(world["weather"]),
        "flights": flights,
        "runway_use": world["runway_use"],
        "conflicts": world["conflicts"],
        "score": world["score"],
        "messages": world["messages"][-60:],
        "settings": dict(world["settings"]),
        "setting_options": SETTINGS,
        "setting_order": list(SETTINGS),
        "syntax": {
            name: {"label": title, "aliases": aliases.split(), "arguments": args}
            for name, (title, aliases, args) in clearances.OPERATIONS.items()
        },
    }
