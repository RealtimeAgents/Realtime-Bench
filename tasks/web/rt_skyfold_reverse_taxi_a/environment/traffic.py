"""Radar motion, flight phases, runway occupancy and separation."""

import itertools
import math

from . import rtcore
from .generators import runway_point

GROUND = ("parked", "taxiing", "hold_short", "rolling", "landed")
TERMINAL = ("landed", "exited", "lost")
FLYING = ("airborne", "approach_armed", "established", "holding")


def angle_delta(target, current):
    return (target - current + 180) % 360 - 180


def bearing(x, y, east, north):
    return (math.degrees(math.atan2(east - x, north - y)) + 360) % 360


def toward(value, target, limit):
    return min(target, value + limit) if target >= value else max(target, value - limit)


def sim_time(world, at):
    clock = world["clock"]
    rate = 0 if clock["paused"] else clock["warp"] * world["params"]["time_scale"]
    return round(clock["sim"] + (at - clock["at"]) * rate, 8)


def pose(flight, now):
    dt = max(0.0, now - flight["anchor"])
    return {
        "x": flight["x"] + flight["vx"] * dt,
        "y": flight["y"] + flight["vy"] * dt,
        "altitude": flight["altitude"] + flight["vz"] * dt,
        "heading": (flight["heading"] + flight["turn_rate"] * dt) % 360,
        "speed": max(0, flight["speed"] + flight["speed_rate"] * dt),
    }


def anchor(flight, now):
    flight.update(pose(flight, now), anchor=now)


def report(world, now, text, tone="radio", callsign=None):
    world["message_serial"] += 1
    world["messages"].append({"id": world["message_serial"], "at": now, "text": text, "tone": tone, "callsign": callsign})
    del world["messages"][:-160]


def mark(world, at, event, flight, **details):
    rtcore.note(world, at, event, {"callsign": flight["callsign"], "runway": flight["runway"], **details})


def transition(flight, state, now):
    flight["status"] = state
    flight["updated"] = now


def score(world, at, now, reason, points, callsign=None):
    if points:
        world["score"] = round((world["score"] or 0) + points, 2)
        rtcore.note(
            world, at, "SCORE_CHANGED", {"reason": reason, "points": points, "score": world["score"], "callsign": callsign, "sim": now}
        )


def wind_vector(world):
    angle = math.radians(world["weather"]["direction"])
    speed = world["weather"]["speed"]
    return -math.sin(angle) * speed, -math.cos(angle) * speed


def score_wind(world, at, now, flight, runway):
    angle = math.radians(angle_delta(world["weather"]["direction"], runway["heading"]))
    # Linear penalty by angle from direct headwind toward direct tailwind.
    penalty = -0.5 * world["weather"]["speed"] * abs(angle) / math.pi
    score(world, at, now, "wind", round(penalty, 2), flight["callsign"])


def final_coords(runway, point):
    radians = math.radians(runway["heading"])
    x, y = point["x"] - runway["x"], point["y"] - runway["y"]
    return (-x * math.sin(radians) - y * math.cos(radians), x * math.cos(radians) - y * math.sin(radians))


def clear_motion(flight):
    flight.update(vx=0.0, vy=0.0, vz=0.0, turn_rate=0.0, speed_rate=0.0)


def fly_heading(flight, heading=None, direction=None):
    flight.update(
        route_mode="heading", target_heading=flight["heading"] if heading is None else heading, turn_direction=direction, hold=None
    )


def cancel_approach(flight, now):
    if flight["status"] in ("approach_armed", "established"):
        transition(flight, "airborne", now)
    flight.update(approach=None, final_gate=False)


def go_around(world, at, now, flight, reason):
    airport = world["facility"]
    runway = airport["runways"][flight["approach"] or flight["runway"]]
    distance, _ = final_coords(runway, flight)
    short = -0.15 <= distance <= world["params"]["short_final_nm"]
    distance = max(0, distance)
    cancel_approach(flight, now)
    fly_heading(flight, runway["heading"])
    flight.update(
        target_altitude=max(airport["elevation"] + 3000, flight["altitude"]),
        target_speed=max(flight["landing_speed"] + 35, flight["speed"]),
    )
    mark(world, at, "GO_AROUND", flight, reason=reason, distance=round(distance, 3), short=short, sim=now)
    report(
        world, now, f"{flight['callsign']} going around, {reason}", "warning" if reason != "as instructed" else "radio", flight["callsign"]
    )
    if short:
        score(world, at, now, "short_final_go_around", -5, flight["callsign"])


def abandon_hold(flight, now, *, resume):
    if flight["status"] == "holding":
        transition(flight, "airborne", now)
    if flight["hold"] and resume:
        saved = flight["hold"]["resume"]
        flight["route"] = list(saved)
        if saved:
            flight["route_mode"] = "route"
        else:
            fly_heading(flight)
    flight["hold"] = None


def _set_guidance(world, flight, now, dt):
    if flight["status"] in TERMINAL or flight["status"] in ("parked", "hold_short"):
        clear_motion(flight)
        return
    airport = world["facility"]
    runway = airport["runways"][flight["runway"]]
    if flight["status"] == "taxiing":
        east, north = runway_point(runway, 0.07, 0.09)
        seconds = max(dt, flight["action_at"] - now)
        flight.update(vx=(east - flight["x"]) / seconds, vy=(north - flight["y"]) / seconds, vz=0.0, turn_rate=0.0, speed_rate=0.0)
        return
    if flight["status"] == "rolling":
        seconds = max(dt, flight["action_at"] - now)
        acceleration = max(0.0, (flight["landing_speed"] + 5 - flight["speed"]) / seconds)
        angle = math.radians(runway["heading"])
        ground_speed = (flight["speed"] + acceleration * dt / 2) / 3600
        flight.update(vx=math.sin(angle) * ground_speed, vy=math.cos(angle) * ground_speed, vz=0.0, turn_rate=0.0, speed_rate=acceleration)
        return
    if flight["status"] == "established":
        runway = airport["runways"][flight["approach"]]
        distance, _ = final_coords(runway, flight)
        assigned = flight["target_speed"]
        flare = flight["landing_speed"]
        commanded_speed = max(flare, min(assigned or 180, flare + max(0, distance - 0.4) * 14))
        speed = toward(flight["speed"], commanded_speed, flight["acceleration"] * dt)
        angle = math.radians(runway["heading"])
        east_wind, north_wind = wind_vector(world)
        along = east_wind * math.sin(angle) + north_wind * math.cos(angle)
        ground_speed = max(45, (flight["speed"] + speed) / 2 + along) / 3600
        next_altitude = airport["elevation"] + max(0, distance - ground_speed * dt) * world["params"]["glide_ft_nm"]
        altitude = toward(flight["altitude"], next_altitude, flight["vertical_rate"] / 35 * dt)
        flight.update(
            vx=math.sin(angle) * ground_speed,
            vy=math.cos(angle) * ground_speed,
            vz=(altitude - flight["altitude"]) / dt,
            turn_rate=0.0,
            speed_rate=(speed - flight["speed"]) / dt,
        )
        return

    target_heading = flight["target_heading"] if flight["target_heading"] is not None else flight["heading"]
    direction = flight["turn_direction"]
    target_alt = flight["target_altitude"]
    target_speed = flight["target_speed"] if flight["target_speed"] is not None else flight["speed"]
    hold = flight["hold"]
    next_fix = flight["route"][0] if flight["route"] and flight["route_mode"] == "route" else None
    if hold:
        next_fix = hold["fix"]
        if hold["phase"] in ("turn", "outbound"):
            next_fix = None
            target_heading = hold["radial"]
            direction = hold["direction"]
    if next_fix:
        x, y = airport["fixes"][next_fix]
        target_heading = bearing(flight["x"], flight["y"], x, y)
        direction = None
        restrictions = flight["restrictions"].get(next_fix, {})
        if flight["via"] and flight["procedure"] in airport["procedures"] and next_fix not in flight["restrictions"]:
            restrictions = airport["procedures"][flight["procedure"]]["restrictions"].get(next_fix, {})
        if restrictions.get("altitude") is not None:
            if flight["via"] == "SID" and next_fix not in flight["restrictions"]:
                target_alt = min(target_alt, restrictions["altitude"]) if target_alt is not None else restrictions["altitude"]
            elif flight["via"] == "STAR" and next_fix not in flight["restrictions"]:
                target_alt = max(target_alt, restrictions["altitude"]) if target_alt is not None else restrictions["altitude"]
            else:
                target_alt = restrictions["altitude"]
        if restrictions.get("speed") is not None:
            target_speed = (
                min(target_speed, restrictions["speed"])
                if flight["via"] and next_fix not in flight["restrictions"]
                else restrictions["speed"]
            )
    delta = angle_delta(target_heading, flight["heading"])
    if abs(delta) > 0.01:
        if direction == "right" and delta < 0:
            delta += 360
        elif direction == "left" and delta > 0:
            delta -= 360
    turn = max(-flight["turn_limit"] * dt, min(delta, flight["turn_limit"] * dt))
    angle = math.radians(flight["heading"] + turn / 2)
    bounded_speed = max(flight["minimum_speed"], min(flight["maximum_speed"], target_speed))
    speed = toward(flight["speed"], bounded_speed, flight["acceleration"] * dt)
    east_wind, north_wind = wind_vector(world)
    air_speed = (flight["speed"] + speed) / 2
    climb_rate = flight["vertical_rate"] / 60 * (1.65 if flight["expedite"] else 1)
    altitude = toward(flight["altitude"], target_alt, climb_rate * dt) if target_alt is not None else flight["altitude"]
    flight.update(
        vx=(math.sin(angle) * air_speed + east_wind) / 3600,
        vy=(math.cos(angle) * air_speed + north_wind) / 3600,
        vz=(altitude - flight["altitude"]) / dt,
        turn_rate=turn / dt,
        speed_rate=(speed - flight["speed"]) / dt,
    )


def guide(world, flight, now):
    _set_guidance(world, flight, now, world["step"])


def clear_to_enter(world, incoming, now):
    """Whether a flight handed in now has more than the notice distance, or the vertical minimum, to all airborne traffic."""
    limits = world["params"]
    for flight in world["flights"].values():
        if flight["status"] not in FLYING:
            continue
        there = pose(flight, now)
        distance = math.hypot(there["x"] - incoming["x"], there["y"] - incoming["y"])
        if distance < limits["separation_nm"] + 1 and abs(there["altitude"] - incoming["altitude"]) < limits["separation_ft"]:
            return False
    return True


def add_flight(world, flight, at, now, *, opening=False, announce=True):
    flight["anchor"] = now
    if not opening:
        flight["created"] = now
        flight["updated"] = now
        if flight["status"] in FLYING:
            # An inbound hand-in has already been airborne outside the simulated area.
            flight["airborne_since"] = now - 900
    world["flights"][flight["callsign"]] = flight
    guide(world, flight, now)
    if flight["status"] in FLYING and not flight["trail"]:
        flight["trail"] = [[flight["x"] - flight["vx"] * lag, flight["y"] - flight["vy"] * lag] for lag in (25, 20, 15, 10, 5)]
    if not opening:
        mark(world, at, "AIRCRAFT_APPEARED", flight, category=flight["category"], sim=now)
    if announce and flight["category"] == "arrival" and world["params"]["announce_spawns"]:
        airport = world["facility"]
        report(
            world,
            now,
            f"{airport['radio']}, {flight['callsign']} with you descending through "
            f"{round(flight['altitude'] / 100) * 100} for {int(flight['target_altitude'] or flight['altitude'])}",
            callsign=flight["callsign"],
        )
    elif announce and flight["category"] == "overflight" and world["params"]["announce_spawns"]:
        report(
            world,
            now,
            f"{world['facility']['radio']}, {flight['callsign']} with you at {int(flight['altitude'])}",
            callsign=flight["callsign"],
        )


def start_taxi(world, at, now, flight, runway_id):
    runway = world["facility"]["runways"][runway_id]
    east, north = runway_point(runway, 0.07, 0.09)
    distance = math.hypot(east - flight["x"], north - flight["y"])
    limits = world["params"]
    duration = max(limits["taxi_seconds"], 3600 * distance / limits["taxi_max_speed"])
    flight.update(runway=runway_id, action_at=now + duration, ready_since=None)
    transition(flight, "taxiing", now)
    mark(world, at, "TAXI_STARTED", flight, sim=now)


def start_roll(world, at, now, flight):
    airport = world["facility"]
    runway = airport["runways"][flight["runway"]]
    flight.update(x=runway["x"], y=runway["y"], heading=runway["heading"], speed=20.0, action_at=now + world["params"]["roll_seconds"])
    transition(flight, "rolling", now)
    world["runway_use"][runway["pavement"]] = {
        "callsign": flight["callsign"],
        "end": runway["id"],
        "use": "departure",
        "until": flight["action_at"],
    }
    mark(world, at, "TAKEOFF_ROLL", flight, sim=now)
    score_wind(world, at, now, flight, runway)


def _ground_step(world, at, now, flight):
    if flight["action_at"] is None or now + 1e-7 < flight["action_at"]:
        return
    runway = world["facility"]["runways"][flight["runway"]]
    if flight["status"] == "taxiing":
        flight["x"], flight["y"] = runway_point(runway, 0.07, 0.09)
        flight.update(heading=runway["heading"], speed=0.0, action_at=None, ready_since=now)
        transition(flight, "hold_short", now)
        mark(world, at, "RUNWAY_READY", flight, sim=now)
    elif flight["status"] == "rolling":
        transition(flight, "airborne", now)
        if flight["target_heading"] is None and flight["route_mode"] != "route":
            flight["target_heading"] = runway["heading"]
        flight.update(
            airborne_since=now,
            action_at=None,
            target_speed=flight["target_speed"] or min(250, flight["maximum_speed"]),
            altitude=world["facility"]["elevation"] + 25,
        )
        mark(world, at, "LIFTOFF", flight, sim=now)
        report(world, now, f"{flight['callsign']} airborne, runway {flight['runway']}", callsign=flight["callsign"])


def _finish(world, at, now, flight, status):
    transition(flight, status, now)
    clear_motion(flight)
    world["archive"][f"{flight['callsign']}/{flight['created']}"] = {
        **{
            key: flight[key]
            for key in (
                "callsign",
                "operator",
                "category",
                "airport",
                "origin",
                "destination",
                "runway",
                "procedure",
                "model",
                "status",
                "created",
                "updated",
            )
        },
        "id": f"{flight['callsign']}/{flight['created']}",
        "score": None,
    }


def _land(world, at, now, flight, runway):
    if runway["pavement"] in world["runway_use"]:
        go_around(world, at, now, flight, "runway occupied")
        return
    if flight["altitude"] > world["facility"]["elevation"] + 270:
        go_around(world, at, now, flight, "approach not stabilized")
        return
    flight.update(x=runway["x"], y=runway["y"], altitude=world["facility"]["elevation"], speed=0.0)
    _finish(world, at, now, flight, "landed")
    world["runway_use"][runway["pavement"]] = {
        "callsign": flight["callsign"],
        "end": runway["id"],
        "use": "arrival",
        "until": now + world["params"]["landing_roll_seconds"],
    }
    mark(world, at, "LANDING", flight, sim=now)
    score(world, at, now, "landing", 10, flight["callsign"])
    score_wind(world, at, now, flight, runway)
    report(world, now, f"{flight['callsign']} landed runway {runway['id']}", callsign=flight["callsign"])


def _approach_step(world, at, now, flight, previous):
    airport = world["facility"]
    runway = airport["runways"][flight["approach"]]
    distance, lateral = final_coords(runway, flight)
    old_distance, old_lateral = final_coords(runway, previous)
    if flight["status"] == "approach_armed":
        delta = abs(angle_delta(runway["heading"], flight["heading"]))
        at_localizer = abs(lateral) <= world["params"]["localizer_nm"] or old_lateral * lateral < 0
        altitude_window = airport["elevation"] + distance * world["params"]["glide_ft_nm"] + 700
        if at_localizer and 0.45 < distance <= world["params"]["intercept_nm"] and delta <= 65 and flight["altitude"] <= altitude_window:
            flight["x"], flight["y"] = runway_point(runway, distance)
            flight["heading"] = runway["heading"]
            transition(flight, "established", now)
            mark(world, at, "LOCALIZER_CAPTURED", flight, distance=round(distance, 3), sim=now)
        elif old_distance > 0 >= distance and abs(lateral) < 2:
            mark(world, at, "FINAL_PASSED", flight, sim=now)
            cancel_approach(flight, now)
    else:
        if old_distance > world["params"]["final_gate_nm"] >= distance and not flight["final_gate"]:
            flight["final_gate"] = True
            mark(world, at, "FINAL_GATE_CROSSED", flight, distance=round(distance, 3), sim=now)
        if distance <= 0:
            _land(world, at, now, flight, runway)


def _reached(flight, previous, fix):
    x, y = fix
    dx, dy = flight["x"] - previous["x"], flight["y"] - previous["y"]
    span = dx * dx + dy * dy
    fraction = ((x - previous["x"]) * dx + (y - previous["y"]) * dy) / span if span else 0
    fraction = min(1, max(0, fraction))
    return math.hypot(x - previous["x"] - fraction * dx, y - previous["y"] - fraction * dy) < 0.11


def _hold_step(world, at, now, flight, previous):
    hold = flight["hold"]
    if hold["phase"] in ("entry", "inbound"):
        location = world["facility"]["fixes"][hold["fix"]]
        if _reached(flight, previous, location):
            if flight["status"] != "holding":
                transition(flight, "holding", now)
                mark(world, at, "HOLD_ENTERED", flight, fix=hold["fix"], sim=now)
            hold.update(phase="turn", until=None, from_point=None)
    elif hold["phase"] == "turn" and abs(angle_delta(hold["radial"], flight["heading"])) < 1:
        hold.update(
            phase="outbound", until=now + hold["length"] * 60 if hold["unit"] == "min" else None, from_point=[flight["x"], flight["y"]]
        )
    elif hold["phase"] == "outbound":
        distance = math.hypot(flight["x"] - hold["from_point"][0], flight["y"] - hold["from_point"][1])
        if (hold["until"] is not None and now >= hold["until"]) or (hold["unit"] == "nm" and distance >= hold["length"]):
            hold["phase"] = "inbound"


def enter_hold(world, now, flight, pattern):
    location = world["facility"]["fixes"][pattern["fix"]]
    radial = pattern["radial"]
    flight["hold"] = {
        **pattern,
        "radial": radial if radial is not None else (bearing(flight["x"], flight["y"], *location) + 180) % 360,
        "phase": "entry",
        "until": None,
        "from_point": None,
        "resume": list(flight["route"]),
    }
    flight["updated"] = now


def _route_step(world, at, now, flight, previous):
    if flight["hold"]:
        _hold_step(world, at, now, flight, previous)
        return
    if flight["route_mode"] != "route" or not flight["route"]:
        return
    airport = world["facility"]
    fix = flight["route"][0]
    if not _reached(flight, previous, airport["fixes"][fix]):
        return
    flight["route"].pop(0)
    flight["legs_completed"].append(fix)
    flight["updated"] = now
    mark(world, at, "FIX_CROSSED", flight, fix=fix, altitude=round(flight["altitude"]), speed=round(flight["speed"]), sim=now)
    if fix in flight["holds"]:
        enter_hold(world, now, flight, flight["holds"].pop(fix))
    if not flight["route"] and not flight["hold"]:
        fly_heading(flight, flight["route_end_heading"])
        if flight["via"] == "STAR":
            flight["target_speed"] = flight["speed"]
        flight["via"] = None


def _exit(world, at, now, flight):
    category = flight["category"]
    success = category == "overflight" or (
        category == "departure" and flight["filed_clearance"] and flight["filed_route"][-1] in flight["legs_completed"]
    )
    _finish(world, at, now, flight, "exited")
    mark(world, at, "SECTOR_EXIT", flight, category=category, filed_route=bool(success), sim=now)
    points = (10 if success else -10) if category == "departure" else (-20 if category == "arrival" else 0)
    score(world, at, now, "sector_exit", points, flight["callsign"])
    report(world, now, f"{flight['callsign']} leaving controlled airspace", "radio" if success else "warning", flight["callsign"])


def _diverging(a, b):
    dh = abs(angle_delta(a["heading"], b["heading"]))
    if dh < 15:
        return False
    dx, dy = b["x"] - a["x"], b["y"] - a["y"]
    if dx * (b["vx"] - a["vx"]) + dy * (b["vy"] - a["vy"]) <= 0:
        return False
    if dh > 165:
        return True
    cross = a["vx"] * b["vy"] - a["vy"] * b["vx"]
    if abs(cross) < 1e-10:
        return False
    ta = (dx * b["vy"] - dy * b["vx"]) / cross
    tb = (dx * a["vy"] - dy * a["vx"]) / cross
    return ta < 0 or tb < 0


def _lateral_minimum(world, a, b):
    minimum = world["params"]["separation_nm"]
    if a["status"] == b["status"] == "established" and a["approach"] != b["approach"]:
        runways = world["facility"]["runways"]
        left, right = runways[a["approach"]], runways[b["approach"]]
        if left["heading"] == right["heading"]:
            _, lateral = final_coords(left, right)
            feet = round(abs(lateral) * 6076.12)
            if 2500 <= feet <= 3600:
                return 1.0
            if 3600 < feet <= 4300:
                return 1.5
            if 4300 < feet <= 9000:
                return 2.0
    return minimum


def _collision_path(a, b, start_a, start_b, lateral, vertical):
    dx, dy = start_a["x"] - start_b["x"], start_a["y"] - start_b["y"]
    dz = start_a["altitude"] - start_b["altitude"]
    end_x, end_y = a["x"] - b["x"], a["y"] - b["y"]
    end_z = a["altitude"] - b["altitude"]
    delta_z = end_z - dz
    if delta_z:
        crossings = sorted(((-vertical - dz) / delta_z, (vertical - dz) / delta_z))
        start, end = max(0, crossings[0]), min(1, crossings[1])
        if start > end:
            return False
    else:
        if abs(dz) > vertical:
            return False
        start, end = 0, 1
    ux, uy = end_x - dx, end_y - dy
    squared = ux * ux + uy * uy
    closest = max(start, min(end, -(dx * ux + dy * uy) / squared)) if squared else start
    return math.hypot(dx + ux * closest, dy + uy * closest) <= lateral


def _separation(world, at, now, flights, previous):
    current = {}
    params = world["params"]
    runways = world["facility"]["runways"]
    for a, b in itertools.combinations(flights, 2):
        if a["status"] in TERMINAL or b["status"] in TERMINAL:
            continue
        both_flying = a["status"] in FLYING and b["status"] in FLYING
        comparable = both_flying and all(now - p["airborne_since"] >= params["first_minute"] for p in (a, b))
        opposite = runways[a["runway"]]["reciprocal"] == b["runway"] and all(
            p["status"] in ("approach_armed", "established", "rolling") for p in (a, b)
        )
        if not comparable and not opposite:
            continue
        distance = math.hypot(a["x"] - b["x"], a["y"] - b["y"])
        vertical = abs(a["altitude"] - b["altitude"])
        pair = sorted([a["callsign"], b["callsign"]])
        key = "/".join(pair)
        if comparable and _collision_path(
            a, b, previous[a["callsign"]], previous[b["callsign"]], params["collision_nm"], params["collision_ft"]
        ):
            rtcore.note(world, at, "COLLISION", {"first": pair[0], "second": pair[1], "sim": now})
            report(world, now, f"{pair[0]} collided with {pair[1]}", "warning")
            for flight in (a, b):
                _finish(world, at, now, flight, "lost")
                report(world, now, f"Lost radar contact with {flight['callsign']}", "warning", flight["callsign"])
            score(world, at, now, "collision", -1000)
            continue
        minimum = _lateral_minimum(world, a, b)
        severity = None
        if opposite and distance < 6:
            severity = "opposite"
        elif comparable and vertical < params["separation_ft"] and not _diverging(a, b):
            if distance < minimum:
                severity = "warning"
            elif distance < minimum + 1:
                severity = "notice"
        if severity:
            current[key] = severity
        if severity != world["conflicts"].get(key) and severity:
            event = "SEPARATION_NOTICE" if severity == "notice" else "SEPARATION_WARNING"
            rtcore.note(
                world,
                at,
                event,
                {
                    "first": pair[0],
                    "second": pair[1],
                    "distance": round(distance, 3),
                    "vertical": round(vertical),
                    "rule": severity,
                    "sim": now,
                },
            )
            if severity != "notice":
                report(
                    world,
                    now,
                    f"{pair[0]} / {pair[1]}, " + ("opposite-direction runway use" if severity == "opposite" else "loss of separation"),
                    "warning",
                )
                score(world, at, now, severity, -5)
    world["conflicts"] = current


def step(world, at, now):
    live = [flight for flight in world["flights"].values() if flight["status"] not in TERMINAL]
    previous = {}
    for flight in live:
        previous[flight["callsign"]] = {key: flight[key] for key in ("x", "y", "altitude")}
        anchor(flight, now)
    for pavement, use in list(world["runway_use"].items()):
        if use["until"] <= now + 1e-7:
            del world["runway_use"][pavement]
            rtcore.note(world, at, "RUNWAY_RELEASED", {"runway": use["end"], "pavement": pavement, "callsign": use["callsign"], "sim": now})
    for flight in sorted(live, key=lambda f: f["callsign"]):
        old = previous[flight["callsign"]]
        if flight["status"] in GROUND:
            _ground_step(world, at, now, flight)
        elif flight["approach"]:
            _approach_step(world, at, now, flight, old)
        else:
            _route_step(world, at, now, flight, old)
        if flight["status"] in FLYING:
            distance = math.hypot(flight["x"], flight["y"])
            if distance > world["params"]["sector_nm"]:
                _exit(world, at, now, flight)
            elif distance < 31.5:
                flight["strip"] = True
        if flight["status"] in FLYING and int(now / 4) > world["trail_bucket"]:
            flight["trail"].append([round(flight["x"], 5), round(flight["y"], 5)])
            del flight["trail"][:-5]
    world["trail_bucket"] = int(now / 4)
    _separation(world, at, now, live, previous)
    for flight in live:
        guide(world, flight, now)
