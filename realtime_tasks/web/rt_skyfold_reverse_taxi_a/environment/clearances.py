"""Radio syntax and clearance rules. The command bar submits one transmission at a time."""

import re
from itertools import pairwise

from . import generators, traffic

OPERATIONS = {
    "cleared_as_filed": ("Cleared As Filed", "caf", ""),
    "climb_via_sid": ("Climb Via SID", "cvs", "[altitude]"),
    "takeoff": ("Takeoff", "cto to takeoff /", ""),
    "taxi": ("Taxi", "taxi wait w", "runway"),
    "expect_runway": ("Expect Runway", "e", "runway"),
    "descend_via_star": ("Descend via STAR", "dvs", "[altitude]"),
    "ils": ("ILS", "i ils *", "runway"),
    "hold": ("Hold", "hold", "fix [left/right] [min/nm] [radial]"),
    "exit_hold": ("Exit Hold", "xh cancelhold continue exithold nohold", "[fix]"),
    "direct": ("Proceed Direct", "pd direct dct", "fix"),
    "route": ("Route", "route", "route"),
    "reroute": ("Reroute", "rr reroute", "route"),
    "sid": ("SID", "sid", "procedure"),
    "star": ("STAR", "star", "transition.procedure.airport"),
    "altitude": ("Altitude", "c d a altitude climb descend", "altitude [expedite]"),
    "present_heading": ("Fly Present Heading", "fph", ""),
    "heading": ("Heading", "fh h t heading turn", "[left/right] heading"),
    "speed": ("Speed", "sp + - speed slow", "knots"),
    "cross": ("Cross", "x cr cross", "fix [aALT] [sSPD]"),
    "say_altitude": ("Say Altitude", "sa", ""),
    "say_assigned_altitude": ("Say Assigned Altitude", "saa", ""),
    "say_heading": ("Say Heading", "sh", ""),
    "say_assigned_heading": ("Say Assigned Heading", "sah", ""),
    "say_speed": ("Say Indicated Airspeed", "si", ""),
    "say_assigned_speed": ("Say Assigned Speed", "sas", ""),
    "abort": ("Abort", "abort", ""),
    "squawk": ("Squawk", "sq squawk", "code"),
}
ALIASES = {alias: name for name, (_, options, _) in OPERATIONS.items() for alias in options.split()}
QUERIES = {
    "say_altitude": ("altitude", "{:.0f} feet"),
    "say_assigned_altitude": ("target_altitude", "assigned {:.0f} feet"),
    "say_heading": ("heading", "heading {:03d}"),
    "say_assigned_heading": ("target_heading", "assigned heading {:03d}"),
    "say_speed": ("speed", "{:.0f} knots indicated"),
    "say_assigned_speed": ("target_speed", "assigned {:.0f} knots indicated"),
}
DIRECTIONS = {"L": "left", "LEFT": "left", "R": "right", "RIGHT": "right"}


class Refusal(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def require(condition, code, message):
    if not condition:
        raise Refusal(code, message)


def _integer(text, low, high, what):
    require(bool(re.fullmatch(r"[0-9]{1,4}", text)) and low <= int(text) <= high, f"bad_{what}", f"Invalid {what}: {text}")
    return int(text)


def altitude_value(text, world, *, published=None):
    altitude = 100 * _integer(text, 1, 450, "altitude")
    require(
        altitude == published or altitude >= world["params"]["minimum_altitude"],
        "below_msa",
        f"Unable, minimum safe altitude {world['params']['minimum_altitude']:,} feet",
    )
    return altitude


def _exact(arguments, count):
    require(len(arguments) == count, "arguments", "Say again, check the command arguments")


def _runway(airport, text):
    identifier = text.lstrip("0")
    require(identifier in airport["runways"], "unknown_runway", f"Runway {text} unavailable")
    return identifier


def _fix(airport, text):
    require(text in airport["fixes"], "unknown_fix", f"Fix {text} not found")
    return text


def _proc(airport, text, kind, runway=None):
    procedure = airport["procedures"].get(text)
    require(procedure is not None and procedure["kind"] == kind, "unknown_procedure", f"{kind} {text} not found")
    if runway:
        require(
            airport["runways"][runway]["group"] in procedure["groups"], "procedure_runway", f"{text} is unavailable for runway {runway}"
        )
    return procedure


def _hold_pattern(airport, tokens):
    require(bool(tokens), "hold_requires_fix", "Unable, specify a holding fix")
    fix = None
    values = {}
    for token in tokens:
        if token in DIRECTIONS:
            key, value = "direction", DIRECTIONS[token]
        elif match := re.fullmatch(r"(\d{1,2}(?:\.\d)?)(MIN|NM)", token):
            require(0.1 <= float(match[1]) <= 49.9, "bad_leg", "Hold leg must be 0.1 to 49.9 min or nm")
            key, value = "leg", (float(match[1]), match[2].lower())
        elif re.fullmatch(r"\d{3}", token):
            key, value = "radial", _integer(token, 1, 360, "radial")
        else:
            key, value = "fix", _fix(airport, token)
            fix = value
        require(key not in values, "arguments", "Duplicate holding pattern argument")
        values[key] = value
    require(fix is not None, "hold_requires_fix", "Unable, specify a holding fix")
    length, unit = values.get("leg", (1.0, "min"))
    return {"fix": fix, "direction": values.get("direction", "right"), "radial": values.get("radial"), "length": length, "unit": unit}


def _route_string(airport, text):
    path, holds, heading = [], {}, None
    for part in text.split(".."):
        require(bool(part), "bad_route", "Invalid route")
        require(heading is None, "bad_route", "A heading must be the final leg")
        if re.fullmatch(r"#\d{3}", part):
            heading = _integer(part[1:], 1, 360, "heading")
            continue
        if part.startswith("@"):
            fix = _fix(airport, part[1:])
            holds[fix] = {"fix": fix, "direction": "right", "radial": None, "length": 1.0, "unit": "min"}
            fixes = [fix]
        elif "." in part:
            bits = part.split(".")
            _exact(bits, 3)
            entry, name, exit_fix = bits
            if name in airport["airways"]:
                airway = airport["airways"][name]
                require(entry in airway and exit_fix in airway, "bad_route", f"Invalid airway segment for {name}")
                if airway.index(entry) > airway.index(exit_fix):
                    airway = airway[::-1]
                fixes = airway[airway.index(entry) : airway.index(exit_fix) + 1]
                for fix in fixes:
                    if not path or path[-1] != fix:
                        path.append(fix)
                continue
            procedure = airport["procedures"].get(name)
            require(procedure is not None, "unknown_procedure", f"Procedure {name} not found")
            fixes = list(procedure["fixes"])
            if procedure["kind"] == "SID":
                require(entry == airport["id"] and exit_fix in fixes, "bad_route", f"Invalid transition for {name}")
                fixes = fixes[: fixes.index(exit_fix) + 1]
            else:
                require(exit_fix == airport["id"] and entry in fixes, "bad_route", f"Invalid transition for {name}")
                fixes = fixes[fixes.index(entry) :]
        else:
            fixes = [_fix(airport, part)]
        for fix in fixes:
            if not path or path[-1] != fix:
                path.append(fix)
    require(len(path) <= 40, "bad_route", "Route has too many fixes")
    return path, holds, heading


def _takeoff(world, at, now, flight):
    identifier = flight["runway"]
    require(flight["status"] == "hold_short", "not_ready", f"Unable, holding short of runway {identifier} required")
    require(flight["target_altitude"] is not None, "altitude_required", "Say altitude assignment")
    require(
        world["facility"]["runways"][identifier]["pavement"] not in world["runway_use"],
        "runway_occupied",
        f"Runway {identifier} occupied, holding short",
    )
    if flight["procedure"] and flight["route_mode"] == "route":
        _proc(world["facility"], flight["procedure"], "SID", identifier)
    queue = [other for other in world["flights"].values() if other["status"] == "hold_short" and other["runway"] == identifier]
    first = min(queue, key=lambda other: (other["ready_since"], other["callsign"]))
    require(first["callsign"] == flight["callsign"], "not_first", f"Unable, number two or later for runway {identifier}")
    traffic.start_roll(world, at, now, flight)
    return f"cleared for takeoff runway {identifier}"


def _departure(world, at, now, flight, operation, args):
    require(flight["category"] == "departure", "not_departure", "Unable, we are not a departure")
    airport = world["facility"]
    if operation == "taxi":
        _exact(args, 1)
        runway = _runway(airport, args[0])
        require(flight["status"] == "parked", "not_parked", "Unable to taxi, cancel the previous taxi first")
        traffic.start_taxi(world, at, now, flight, runway)
        return f"taxi to and hold short runway {runway}"
    if operation == "takeoff":
        _exact(args, 0)
        return _takeoff(world, at, now, flight)
    if operation == "cleared_as_filed":
        _exact(args, 0)
        procedure = _proc(airport, flight["filed_procedure"], "SID", flight["runway"])
        flight.update(
            procedure=procedure["id"], route=list(flight["filed_route"]), route_mode="route", filed_clearance=True, route_end_heading=None
        )
        return "cleared as filed"
    require(len(args) <= 1, "arguments", "Specify one altitude")
    require(world["settings"]["departures_via_climb"] == "Yes", "climb_via_disabled", "Climb via SID unavailable")
    _proc(airport, flight["procedure"], "SID", flight["runway"])
    assigned = altitude_value(args[0], world) if args else flight["filed_altitude"]
    flight.update(via="SID", target_altitude=assigned, expedite=False)
    return f"climb via {flight['procedure']}, {assigned:,} feet"


def _arrival(world, at, now, flight, operation, args):
    require(flight["category"] == "arrival", "not_arrival", "Unable, we are not an arrival")
    airport = world["facility"]
    if operation == "descend_via_star":
        require(len(args) <= 1, "arguments", "Specify one altitude")
        procedure = _proc(airport, flight["procedure"], "STAR", flight["runway"])
        published = min(restriction["altitude"] for restriction in procedure["restrictions"].values())
        assigned = altitude_value(args[0], world, published=published) if args else published
        flight.update(via="STAR", target_altitude=assigned, expedite=False, route_mode="route")
        return f"descend via {procedure['id']}, {assigned:,} feet"
    _exact(args, 1)
    runway = _runway(airport, args[0])
    if operation == "expect_runway":
        require(flight["approach"] is None, "already_cleared", "Unable, approach clearance is active")
        flight["runway"] = runway
        if flight["procedure"] and flight["route"] and flight["route_mode"] == "route":
            # Opposite configurations continue via the transition appropriate to that quadrant.
            procedure = airport["procedures"][flight["procedure"]]
            if airport["runways"][runway]["group"] not in procedure["groups"]:
                alternative = generators.procedure_for(airport, "STAR", runway)
                flight.update(procedure=alternative["id"], route=list(alternative["fixes"]))
            elif runway == "28R" and flight["route"][-1] == "AVENN":
                flight["route"][-1] = "MERIT"
            elif runway == "28L" and flight["route"][-1] == "MERIT":
                flight["route"][-1] = "AVENN"
        return f"expect runway {runway}"
    if flight["status"] == "established":
        require(flight["approach"] == runway, "already_established", "Unable, already established")
        return f"established runway {runway}"
    traffic.abandon_hold(flight, now, resume=False)
    traffic.fly_heading(flight, flight["target_heading"])
    flight.update(approach=runway, runway=runway, final_gate=False)
    traffic.transition(flight, "approach_armed", now)
    traffic.mark(world, at, "APPROACH_ARMED", flight, sim=now)
    return f"cleared ILS runway {runway}"


def _route(world, now, flight, operation, args):
    airport = world["facility"]
    airborne = flight["status"] in traffic.FLYING
    if operation in ("hold", "exit_hold", "direct"):
        require(airborne, "not_airborne", "Unable, aircraft is on the ground")
    if operation == "hold":
        pattern = _hold_pattern(airport, args)
        traffic.cancel_approach(flight, now)
        traffic.enter_hold(world, now, flight, pattern)
        return f"hold at {pattern['fix']}, {pattern['direction']} turns"
    if operation == "exit_hold":
        require(len(args) <= 1, "arguments", "Specify one holding fix")
        requested = _fix(airport, args[0]) if args else None
        if flight["hold"] and requested in (None, flight["hold"]["fix"]):
            fix = flight["hold"]["fix"]
            traffic.abandon_hold(flight, now, resume=True)
        else:
            fix = requested or next((fix for fix in flight["route"] if fix in flight["holds"]), None)
            require(fix in flight["holds"], "no_hold", "No holding clearance to cancel")
            del flight["holds"][fix]
        return f"continue flight plan, hold at {fix} cancelled"
    _exact(args, 1)
    text = args[0]
    if operation == "direct":
        fix = _fix(airport, text)
        old = flight["route"]
        new = old[old.index(fix) :] if fix in old else [fix]
        traffic.cancel_approach(flight, now)
        traffic.abandon_hold(flight, now, resume=False)
        flight.update(route=new, route_mode="route", route_end_heading=flight["route_end_heading"] if fix in old else None)
        return f"direct {fix}"
    if operation in ("sid", "star"):
        kind = operation.upper()
        require(
            flight["category"] == ("departure" if kind == "SID" else "arrival"),
            "wrong_category",
            f"Unable, {kind} does not apply to this flight",
        )
        if kind == "SID":
            procedure = _proc(airport, text, kind, flight["runway"])
            new = list(procedure["fixes"])
        else:
            pieces = text.split(".")
            _exact(pieces, 3)
            entry, name, airport_id = pieces
            require(airport_id == airport["id"], "wrong_airport", f"STAR must end at {airport['id']}")
            procedure = _proc(airport, name, kind, flight["runway"])
            require(entry in procedure["fixes"], "bad_transition", f"{entry} is not a transition for {name}")
            new = procedure["fixes"][procedure["fixes"].index(entry) :]
        traffic.cancel_approach(flight, now)
        traffic.abandon_hold(flight, now, resume=False)
        flight.update(
            route=new,
            procedure=procedure["id"],
            route_mode="route",
            via=None,
            route_end_heading=None,
            filed_clearance=flight["filed_clearance"] or (kind == "SID" and procedure["id"] == flight["filed_procedure"]),
        )
        return f"cleared {procedure['id']}"
    new, holds, heading = _route_string(airport, text)
    if operation == "route" and flight["route"]:
        join = next((fix for fix in reversed(new) if fix in flight["route"]), None)
        require(join is not None, "discontinuous_route", "Unable to connect route to flight plan, use reroute")
        remaining = flight["route"][flight["route"].index(join) + 1 :]
        new += remaining
        holds = {**{k: v for k, v in flight["holds"].items() if k in remaining}, **holds}
    traffic.cancel_approach(flight, now)
    traffic.abandon_hold(flight, now, resume=False)
    flight.update(
        route=new,
        holds=holds,
        route_mode="route" if new else "heading",
        procedure=None if operation == "reroute" else flight["procedure"],
        via=None,
    )
    if heading is not None:
        flight["route_end_heading"] = heading % 360
        if not new:
            traffic.fly_heading(flight, heading % 360)
    else:
        flight["route_end_heading"] = None
    return "cleared via " + text


def _basic(world, now, flight, operation, args):
    if operation in ("heading", "present_heading"):
        if operation == "present_heading":
            _exact(args, 0)
            target, direction = flight["heading"], None
        else:
            direction = DIRECTIONS.get(args[0]) if args else None
            if direction:
                args = args[1:]
            _exact(args, 1)
            value = _integer(args[0], 1, 360, "heading")
            if len(args[0]) < 3:
                require(direction is not None, "bad_heading", "Use a three-digit heading")
                value = flight["heading"] + value * (1 if direction == "right" else -1)
            target = value % 360
        if flight["status"] == "established":
            flight["target_altitude"] = max(world["params"]["minimum_altitude"], round(flight["altitude"] / 100) * 100)
        # An assigned vector before localizer capture can still intercept the cleared approach.
        if flight["status"] == "established":
            traffic.cancel_approach(flight, now)
        traffic.abandon_hold(flight, now, resume=False)
        traffic.fly_heading(flight, target, direction)
        return f"fly heading {round(target) % 360 or 360:03d}"
    if operation == "altitude":
        expedite = bool(args and args[-1] in ("EX", "EXPEDITE"))
        if expedite:
            args = args[:-1]
        _exact(args, 1)
        target = altitude_value(args[0], world)
        flight.update(target_altitude=target, expedite=expedite, via=None)
        return f"{'expedite ' if expedite else ''}{'climb' if target >= flight['altitude'] else 'descend'} to {target:,}"
    if operation == "speed":
        _exact(args, 1)
        require(
            flight["status"] in traffic.FLYING or flight["category"] == "departure", "not_airborne", "Unable, aircraft is on the ground"
        )
        speed = _integer(args[0], 1, 999, "speed")
        bounded = max(flight["minimum_speed"], min(speed, flight["maximum_speed"]))
        flight["target_speed"] = bounded
        return f"{bounded} knots" if speed == bounded else f"unable {speed}, maintaining {bounded} knots"
    require(2 <= len(args) <= 3, "arguments", "Specify a fix and altitude or speed")
    fix = _fix(world["facility"], args[0])
    require(fix in flight["route"], "fix_not_on_route", f"{fix} is not on our route")
    values = {}
    for item in args[1:]:
        require(
            bool(re.fullmatch(r"[AS]\d{1,3}", item)) and item[0] not in values, "cross_restriction", "Use A for altitude and S for speed"
        )
        values[item[0]] = altitude_value(item[1:], world) if item[0] == "A" else _integer(item[1:], 1, 999, "speed")
    if "S" in values:
        require(flight["minimum_speed"] <= values["S"] <= flight["maximum_speed"], "unsafe_speed", "Unable to meet crossing speed")
    flight["restrictions"][fix] = {name: values[key] for name, key in (("altitude", "A"), ("speed", "S")) if key in values}
    return f"cross {fix}" + (f" at {values['A']:,} feet" if "A" in values else "") + (f" at {values['S']} knots" if "S" in values else "")


def _abort(world, at, now, flight):
    if flight["status"] in ("approach_armed", "established"):
        traffic.go_around(world, at, now, flight, "as instructed")
        return None
    if flight["status"] in ("taxiing", "hold_short"):
        flight.update(action_at=None, ready_since=None)
        traffic.transition(flight, "parked", now)
        traffic.score(world, at, now, "aborted_taxi", -2, flight["callsign"])
        return "taxi cancelled"
    require(flight["route_mode"] == "route" and flight["status"] in traffic.FLYING, "nothing_to_abort", "Unable, no operation to abort")
    traffic.abandon_hold(flight, now, resume=False)
    traffic.fly_heading(flight)
    return "navigation cancelled, flying present heading"


def _instruction(world, at, now, flight, operation, args):
    if operation in ("taxi", "takeoff", "cleared_as_filed", "climb_via_sid"):
        return _departure(world, at, now, flight, operation, args)
    if operation in ("expect_runway", "ils", "descend_via_star"):
        return _arrival(world, at, now, flight, operation, args)
    if operation in ("hold", "exit_hold", "direct", "route", "reroute", "sid", "star"):
        return _route(world, now, flight, operation, args)
    if operation in ("heading", "present_heading", "altitude", "speed", "cross"):
        return _basic(world, now, flight, operation, args)
    if operation in QUERIES:
        _exact(args, 0)
        field, fmt = QUERIES[operation]
        value = flight[field]
        if value is None:
            return "no assignment received"
        if field.endswith("heading"):
            value = round(value) % 360 or 360
        return fmt.format(value)
    if operation == "squawk":
        _exact(args, 1)
        require(bool(re.fullmatch(r"[0-7]{4}", args[0])), "invalid_squawk", "Squawk must be four digits, 0 through 7")
        flight["squawk"] = args[0]
        return f"squawk {args[0]}"
    _exact(args, 0)
    return _abort(world, at, now, flight)


def find_target(world, callsign, scope=False):
    flight = world["flights"].get(callsign)
    if flight is None and scope:
        flight = next(
            (flight for flight in world["flights"].values() if flight["squawk"] == callsign and flight["status"] not in traffic.TERMINAL),
            None,
        )
    require(flight is not None, "unknown_aircraft", f"No radar contact with {callsign}")
    require(flight["status"] not in traffic.TERMINAL, "aircraft_gone", f"Lost radar contact with {flight['callsign']}")
    return flight


def transmit(world, at, now, operation, callsign, text):
    flight = find_target(world, callsign)
    parts = text.upper().split()
    require(bool(parts) and ALIASES.get(parts[0].lower()) == operation, "unrecognized", "Unrecognized aircraft command")
    # Aliases terminate the prior instruction. The single R and L are hold/turn arguments.
    boundaries = [index for index, token in enumerate(parts) if token.lower() in ALIASES]
    boundaries.append(len(parts))
    traffic.anchor(flight, now)
    replies = []
    for start, end in pairwise(boundaries):
        name = ALIASES[parts[start].lower()]
        args = parts[start + 1 : end]
        details = {"instruction": name, "text": " ".join(parts[start:end]), "sim": now}
        if name in ("heading", "present_heading"):
            details["heading_at_issue"] = flight["heading"]
        reply = _instruction(world, at, now, flight, name, args)
        traffic.mark(world, at, "INSTRUCTION_ISSUED", flight, **details)
        if reply:
            replies.append(reply)
    flight["updated"] = now
    traffic.guide(world, flight, now)
    if replies:
        response = f"{callsign}, " + "; ".join(replies)
        traffic.report(world, now, response, callsign=callsign)
        return response
    return f"{callsign}, roger"


def scope(world, at, now, operation, callsign, text):
    flight = find_target(world, callsign, scope=True)
    if operation == "move_block":
        match = re.fullmatch(r"([1-9])?(?:/([0-6]))?", text)
        require(
            match is not None and (match[1] is not None or match[2] is not None),
            "invalid_leader",
            "Use direction 1–9 and leader length 0–6",
        )
        direction, length = flight["leader"]
        flight["leader"] = [int(match[1]) if match[1] else direction, int(match[2]) if match[2] else length]
    elif operation == "scratchpad":
        require(bool(re.fullmatch(r"(?:[A-Z0-9]{2,3}|\.)", text)), "invalid_scratchpad", "Scratchpad needs two or three letters or digits")
        flight["scratch"] = "" if text == "." else text
    else:
        parts = text.split()
        require(len(parts) in (1, 2) and parts[0] == "QP_J", "invalid_halo", "Enter QP_J with an optional halo radius")
        radius = 3
        if len(parts) == 2:
            radius = _integer(parts[1], 1, 60, "radius")
        flight["halo"] = None if flight["halo"] == radius else radius
    flight["updated"] = now
    return f"{flight['callsign']} data block updated"
