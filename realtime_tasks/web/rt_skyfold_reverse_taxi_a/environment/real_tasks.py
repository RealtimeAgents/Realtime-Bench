"""Skyfold real-task fixtures and outcome checks, using the frozen traffic model."""

from copy import deepcopy
from itertools import combinations
from math import cos, hypot, radians, sin


HORIZON = 295


def _home(rng, env):
    return env.function_fixtures.home(rng, env)


def _flight(rng, env, airport, category, runway, *, model=None, **fields):
    flight = env.generators.make_flight(rng, airport, category, runway=runway, **fields)
    if model is not None:
        operators = [code for code, (_, _, fleet) in env.generators.OPERATORS.items() if model in fleet]
        operator = rng.choice(operators)
        wake, minimum, maximum, landing, vertical, acceleration, turn = env.generators.TYPES[model]
        flight.update(
            model=model,
            operator=operator,
            callsign=f"{operator}{rng.randrange(100, 9900)}",
            wake=wake,
            minimum_speed=minimum,
            maximum_speed=maximum,
            landing_speed=landing,
            vertical_rate=vertical,
            acceleration=acceleration,
            turn_limit=turn,
        )
    return flight


def _arrival(rng, env, airport, runway, model, distance, **fields):
    """An established arrival on the glideslope, with a constant final speed unless assigned otherwise."""
    end = airport["runways"][runway]
    x, y = env.generators.runway_point(end, distance)
    flare = env.generators.TYPES[model][3]
    defaults = {
        "x": x,
        "y": y,
        "heading": end["heading"],
        "target_heading": end["heading"],
        "status": "established",
        "approach": runway,
        "route_mode": "heading",
        "altitude": airport["elevation"] + 318 * distance,
        "target_altitude": None,
        "speed": flare,
        "target_speed": flare,
    }
    return _flight(rng, env, airport, "arrival", runway, model=model, **(defaults | fields))


def _base(rng, env, airport, runway, distance, window, side, **fields):
    """A stable intercept aimed to reach the localizer after window seconds."""
    end = airport["runways"][runway]
    angle = rng.randint(32, 40)
    speed = rng.randint(179, 188)
    lateral = side * speed * sin(radians(angle)) * window / 3600
    along = speed * cos(radians(angle)) * window / 3600
    heading = (end["heading"] - side * angle) % 360
    x, y = env.generators.runway_point(end, distance + along, lateral)
    defaults = {
        "x": x,
        "y": y,
        "heading": heading,
        "target_heading": heading,
        "speed": speed,
        "target_speed": speed,
        "target_altitude": None,
        "altitude": max(2000, round(airport["elevation"] + 318 * distance)),
        "route_mode": "heading",
    }
    return _flight(rng, env, airport, "arrival", runway, model="T96", **(defaults | fields))


def _ground(rng, env, airport, runway, status, **fields):
    defaults = {"status": status, "target_altitude": 3000}
    return _flight(rng, env, airport, "departure", runway, model="T96", **(defaults | fields))


def _transit(rng, env, airport, x, y, heading, altitude, speed, **fields):
    defaults = {
        "x": x,
        "y": y,
        "heading": heading,
        "target_heading": heading,
        "speed": speed,
        "target_speed": speed,
        "altitude": altitude,
        "target_altitude": altitude,
        "route_mode": "heading",
    }
    return _flight(rng, env, airport, "overflight", "28R", model="T96", **(defaults | fields))


def _spawn(at, flight, *, announce=False, when_clear=False):
    args = {"flight": flight, "announce": announce, **({"when_clear": True} if when_clear else {})}
    return {"id": f"hand_in_{flight['callsign']}", "type": "AIRCRAFT_SPAWN", "at": at, "args": args}


def _weather(at, direction, speed):
    return {"id": "wind_reversal", "type": "WEATHER_CHANGED", "at": at, "args": {"direction": direction, "speed": speed}}


def _episode(rng, env, task, opening, *, roles, timeline=(), weather=None, params=None, **facts):
    # Keeping names unique matters for tasks with both starting traffic and later hand-ins.
    all_flights = [*opening, *(event["args"]["flight"] for event in timeline if event["type"] == "AIRCRAFT_SPAWN")]
    env.function_fixtures.distinct(rng, *all_flights)
    return env.function_fixtures.episode(
        opening,
        weather=weather,
        params=params,
        timeline=timeline,
        facts={"task": task, "roles": {role: flight["callsign"] for role, flight in roles.items()}, **facts},
        horizon=HORIZON,
    )


def late_base_slot(rng, env, level):
    airport = _home(rng, env)
    at = 0 if level["static"] else rng.randint(19, 28)
    window = level["intercept_window"]
    lead = _arrival(rng, env, airport, "28L", "E29", rng.uniform(2.8, 3.2))
    base = _base(rng, env, airport, "28L", rng.uniform(7.2, 7.45), window, -1)
    opening = [lead, base] if level["static"] else [lead]
    timeline = [] if level["static"] else [_spawn(at, base, announce=not level["quiet_handoff"])]
    return _episode(
        rng,
        env,
        "sequence",
        opening,
        roles={"leader": lead, "near": base},
        timeline=timeline,
        runway="28L",
        captures={"near": -1},
    )


def opposing_base_feeds(rng, env, level):
    airport = _home(rng, env)
    at = 0 if level["static"] else rng.randint(15, 23)
    offset = 0 if level["static"] else rng.randint(12, 16)
    near_window, far_window = level["near_window"], level["far_window"]
    near = _base(rng, env, airport, "28R", rng.uniform(4.35, 4.55), near_window, 1)
    feeds = [("near", near, at, near_window)]
    if level["crossing_feed"]:
        far_altitude = {"altitude": 4100, "target_altitude": 4100} if level["high_base"] else {}
        far = _base(rng, env, airport, "28R", rng.uniform(7.95, 8.2), far_window, -1, **far_altitude)
        feeds.append(("far", far, at + offset, far_window))
    return _episode(
        rng,
        env,
        "sequence",
        [flight for _, flight, _, _ in feeds] if level["static"] else [],
        roles={role: flight for role, flight, _, _ in feeds},
        timeline=[] if level["static"] else [_spawn(start, flight) for _, flight, start, _ in feeds],
        runway="28R",
        captures={"near": 1, **({"far": -1} if level["crossing_feed"] else {})},
    )


def _rolling_departure(rng, env, airport, runway, at, *, outbound_altitude=5000):
    end = airport["runways"][runway]
    # An observed roll has already covered enough ground to be moving at takeoff speed.
    x, y = env.generators.runway_point(end, -0.08)
    return _ground(
        rng,
        env,
        airport,
        runway,
        "rolling",
        x=x,
        y=y,
        speed=40.0,
        action_at=at,
        target_heading=end["heading"],
        target_altitude=outbound_altitude,
    )


def _airborne_departure(rng, env, airport, runway, distance, altitude, *, speed=167, altitude_target=5000):
    end = airport["runways"][runway]
    x, y = env.generators.runway_point(end, -distance)
    return _flight(
        rng,
        env,
        airport,
        "departure",
        runway,
        model="T96",
        status="airborne",
        airborne_since=-70.0,
        x=x,
        y=y,
        heading=end["heading"],
        target_heading=end["heading"],
        speed=speed,
        target_speed=speed,
        altitude=altitude,
        target_altitude=altitude_target,
        route_mode="heading",
    )


def back_to_back_gap(rng, env, level):
    airport = _home(rng, env)
    at = 0 if level["static"] else rng.randint(32, 37)
    window = level["release_window"]
    speed = env.generators.TYPES["E29"][3]
    trailer = _arrival(rng, env, airport, "28L", "E29", 2 + speed * (at + window - 0.4) / 3600)
    lead = _airborne_departure(rng, env, airport, "28L", 2.9, 1900) if level["static"] else _rolling_departure(rng, env, airport, "28L", at)
    wait = _ground(rng, env, airport, "28L", "hold_short", target_altitude=None)
    roles = {"departure": wait, "prior": lead, "arrival": trailer}
    if level["adjacent_departure"]:
        roles["other"] = _ground(rng, env, airport, "28R", "parked")
    return _episode(
        rng,
        env,
        "gap",
        list(roles.values()),
        roles=roles,
        runway="28L",
        opening_ready=level["static"],
        open_event="LIFTOFF",
        climb_cap=3000,
    )


def taxi_ready_gap(rng, env, level):
    airport = _home(rng, env)
    at = 0 if level["static"] else rng.randint(36, 46)
    runway = airport["runways"]["1R"]
    entry_x, entry_y = env.generators.runway_point(runway, 0.07, 0.09)
    wait = _ground(
        rng,
        env,
        airport,
        "1R",
        "hold_short" if level["static"] else "taxiing",
        x=entry_x - (25 * at / 3600),
        y=entry_y,
        action_at=at if at else None,
        target_altitude=None if level.get("climb_unassigned") else 3000,
    )
    runway_clear_at = at + 6 if level["occupied_by_leader"] and not level["static"] else at
    window = level["ready_window"]
    speed = env.generators.TYPES["T96"][3]
    inbound_distance = 2 + speed * (runway_clear_at + window - 0.4) / 3600
    approach_speed = speed + 6 if level["fast_approach"] else speed
    trailer = _arrival(rng, env, airport, "1R", "T96", inbound_distance, speed=approach_speed, target_speed=approach_speed)
    roles = {"departure": wait, "arrival": trailer}
    if level["second_departure"]:
        roles["other"] = _ground(rng, env, airport, "1R", "parked", x=-0.62, y=0.29)
    if level["occupied_by_leader"]:
        if level["static"]:
            prior = _airborne_departure(rng, env, airport, "1R", 2.35, 3500, speed=220, altitude_target=5000)
        else:
            prior = _rolling_departure(rng, env, airport, "1R", runway_clear_at)
            prior.update(target_speed=220, expedite=True)
        roles["prior"] = prior
    return _episode(
        rng,
        env,
        "gap",
        list(roles.values()),
        roles=roles,
        runway="1R",
        opening_ready=level["static"],
        open_event="RUNWAY_READY",
        preserve_parked=True,
    )


def overtake_on_final(rng, env, level):
    airport = _home(rng, env)
    at = 0 if level["static"] else rng.randint(18, 24)
    window = level["compression_window"]
    lead_speed = env.generators.TYPES["X42"][3]
    fast_speed = rng.randint(175, 180)
    lead_dist = rng.uniform(5.65, 5.85)
    gap = 3 + (fast_speed - lead_speed) * window / 3600
    lead = _arrival(rng, env, airport, "28L", "X42", lead_dist + lead_speed * at / 3600)
    follower = _arrival(
        rng,
        env,
        airport,
        "28L",
        "T96",
        lead_dist + gap,
        speed=fast_speed,
        target_speed=fast_speed,
    )
    roles = {"leader": lead, "breakout": follower}
    opening = [lead, follower] if level["static"] else [lead]
    if level["parallel_arrival"]:
        other = _arrival(rng, env, airport, "28R", "E29", rng.uniform(1.65, 1.85))
        roles["other"] = other
        opening.append(other)
    return _episode(
        rng,
        env,
        "breakout",
        opening,
        roles=roles,
        timeline=[] if level["static"] else [_spawn(at, follower)],
        runway="28L",
        appeared_role="breakout",
        handoff_at=at,
        must_break_before_capture=False,
    )


def blocked_merge(rng, env, level):
    airport = _home(rng, env)
    at = 0 if level["static"] else rng.randint(19, 26)
    window = level["merge_window"]
    intercept = rng.uniform(8.25, 8.45)
    base = _base(
        rng,
        env,
        airport,
        "1L",
        intercept,
        at + window,
        1,
        status="approach_armed",
        approach="1L",
        altitude=3180,
    )
    lead_speed = env.generators.TYPES["X42"][3]
    lead = _arrival(rng, env, airport, "1L", "X42", intercept - 2.65 + lead_speed * window / 3600)
    roles = {"leader": lead, "breakout": base}
    opening = [base, lead] if level["static"] else [base]
    if level["parallel_decoy"]:
        # The parallel arrival is much closer in, clear of the merge farther out.
        other = _arrival(rng, env, airport, "1R", "X42", rng.uniform(1.85, 2.0))
        roles["other"] = other
        opening.append(other)
    return _episode(
        rng,
        env,
        "breakout",
        opening,
        roles=roles,
        timeline=[] if level["static"] else [_spawn(at, lead)],
        runway="1L",
        appeared_role="leader",
        handoff_at=at,
        must_break_before_capture=True,
    )


def _missed_opening(rng, env, airport, runway, *, high=False):
    end = airport["runways"][runway]
    return _arrival(
        rng,
        env,
        airport,
        runway,
        "T96",
        0,
        status="airborne",
        approach=None,
        speed=150,
        altitude=1200 if high else airport["elevation"],
        target_heading=end["heading"],
        target_speed=185,
        target_altitude=airport["elevation"] + 3000,
    )


def missed_behind_roll(rng, env, level):
    airport = _home(rng, env)
    runway = "19R"
    at = 0 if level["static"] else rng.randint(8, 12)
    window = level["liftoff_window"]
    dep = _rolling_departure(rng, env, airport, runway, at + window, outbound_altitude=4000)
    missed = (
        _missed_opening(rng, env, airport, runway)
        if level["static"]
        else _arrival(rng, env, airport, runway, "T96", 150 * (at - 0.4) / 3600)
    )
    roles = {"departure": dep, "missed": missed}
    if level["queued_departure"]:
        roles["queue"] = _ground(rng, env, airport, runway, "hold_short")
    return _episode(
        rng,
        env,
        "missed",
        list(roles.values()),
        roles=roles,
        runway=runway,
        opening_missed=level["static"],
        end_event="LIFTOFF",
    )


def missed_with_trailer(rng, env, level):
    airport = _home(rng, env)
    runway = "19L"
    at = 0 if level["static"] else rng.randint(12, 18)
    window = level["trailer_window"]
    departure_speed = rng.choice([138, 140, 142])
    arrival_speed = env.generators.TYPES["T96"][3]
    missed_speed = arrival_speed + 35
    acceleration = env.generators.TYPES["T96"][5]
    accelerating_distance = (missed_speed - arrival_speed) ** 2 / (2 * acceleration)
    # At the trailer's gate the unturned missed track is just outside three
    # miles from the slower climb-out and is still catching it.
    gap_at_miss = 3.12 + ((missed_speed - departure_speed) * window - accelerating_distance) / 3600
    departure_at_start = gap_at_miss - departure_speed * at / 3600
    dep = _airborne_departure(
        rng,
        env,
        airport,
        runway,
        departure_at_start,
        2950,
        speed=departure_speed,
        altitude_target=3000,
    )
    missed = (
        _missed_opening(rng, env, airport, runway, high=True)
        if level["static"]
        else _arrival(
            rng,
            env,
            airport,
            runway,
            "T96",
            150 * (at - 0.4) / 3600,
            altitude=1200 + (1700 / 35) * at,
        )
    )
    roles = {"departure": dep, "missed": missed, "queue": _ground(rng, env, airport, runway, "hold_short")}
    if level["following_arrival"]:
        speed = env.generators.TYPES["T96"][3]
        roles["trailer"] = _arrival(rng, env, airport, runway, "T96", 2 + speed * (at + window - 0.4) / 3600)
    return _episode(
        rng,
        env,
        "missed",
        list(roles.values()),
        roles=roles,
        runway=runway,
        opening_missed=level["static"],
        end_event="FINAL_GATE_CROSSED",
    )


def _taxi_in_progress(rng, env, airport, runway, at, side):
    end = airport["runways"][runway]
    x, y = env.generators.runway_point(end, 0.07, 0.09 + side * (25 * at / 3600))
    return _ground(rng, env, airport, runway, "taxiing", x=x, y=y, action_at=at)


def reverse_taxi(rng, env, level):
    airport = _home(rng, env)
    runway = "10R"
    at = 0 if level["static"] else rng.randint(35, 47)
    window = level["taxi_window"]
    speed = rng.randint(18, 22)
    before, after = {"direction": 100, "speed": 8}, {"direction": 280, "speed": speed}
    taxiing = _taxi_in_progress(rng, env, airport, runway, at + window, 1)
    roles = {"target": taxiing}
    if level["adjacent_departure"]:
        roles["other"] = _taxi_in_progress(rng, env, airport, "1R", rng.randint(87, 98), -1)
    return _episode(
        rng,
        env,
        "wind_taxi",
        list(roles.values()),
        roles=roles,
        weather=after if level["static"] else before,
        timeline=[] if level["static"] else [_weather(at, **after)],
        runway=runway,
        switch_at=at,
    )


def reverse_arrival_bank(rng, env, level):
    airport = _home(rng, env)
    runway = "19R"
    static = level["static"]
    at = 0 if static else rng.randint(35, 46)
    window = level["landing_window"]
    wind = rng.randint(18, 23)
    speed = env.generators.TYPES["T96"][3]
    before, after = {"direction": 190, "speed": 9}, {"direction": 10, "speed": wind}
    before_shift = (speed - before["speed"]) * at
    timeline = [] if static else [_weather(at, **after)]
    if level["variable_tailwind"] and not static:
        # The first report swings toward the crosswind before the wind
        # actually crosses the old runway's heading.
        interim = {"direction": 272, "speed": 17}
        interim_seconds = 14
        headwind = interim["speed"] * cos(radians(interim["direction"] - airport["runways"][runway]["heading"]))
        before_shift += (before["speed"] - headwind) * interim_seconds
        timeline.insert(0, {**_weather(at - interim_seconds, **interim), "id": "wind_veers"})
    distance = (before_shift + (speed + wind) * (window - 0.4)) / 3600
    close = _arrival(rng, env, airport, runway, "T96", distance)
    roles = {"close": close}
    opening = [close]
    outer_fix = None
    if level["outer_arrival"]:
        procedure = airport["procedures"]["AUVEN2"]
        previous, outer_fix = procedure["fixes"][-2:]
        fx, fy = airport["fixes"][outer_fix]
        course = env.traffic.bearing(*airport["fixes"][previous], fx, fy)
        radians_course = radians(course)
        # Start on the last leg so the new runway can replace the old STAR while it is still active.
        outer_speed = 205
        along_wind = wind * cos(radians(course - after["direction"]))
        remaining = 0.11 + (outer_speed - along_wind) * level["outer_window"] / 3600
        outer = _flight(
            rng,
            env,
            airport,
            "arrival",
            runway,
            model="E29",
            x=fx - sin(radians_course) * remaining,
            y=fy - cos(radians_course) * remaining,
            altitude=6600,
            target_altitude=6600,
            heading=course,
            target_heading=course,
            procedure=procedure["id"],
            route=[outer_fix],
            route_mode="route",
            filed_procedure=procedure["id"],
            filed_route=list(procedure["fixes"]),
            legs_completed=procedure["fixes"][:-1],
            speed=outer_speed,
            target_speed=outer_speed,
        )
        roles["far"] = outer
        if static:
            opening.append(outer)
        else:
            timeline.append(_spawn(at + rng.randint(12, 18), outer, announce=True))
    if level["departures_on_old_end"]:
        departure = _taxi_in_progress(rng, env, airport, runway, rng.randint(87, 96), 1)
        roles["old_taxi"] = departure
        opening.append(departure)
    if level.get("parallel_climbout"):
        parallel = airport["runways"]["19L"]
        x, y = env.generators.runway_point(parallel, -1.8)
        opening.append(
            _flight(
                rng,
                env,
                airport,
                "departure",
                parallel["id"],
                model="K80",
                x=x,
                y=y,
                heading=parallel["heading"],
                target_heading=parallel["heading"],
                altitude=1150,
                target_altitude=1900,
                speed=80,
                target_speed=80,
                status="airborne",
                airborne_since=-65.0,
                route_mode="heading",
            )
        )
    return _episode(
        rng,
        env,
        "wind_arrival",
        opening,
        roles=roles,
        weather=after if static else before,
        timeline=timeline,
        runway=runway,
        switch_at=at,
        outer_fix=outer_fix,
    )


def same_route_closure(rng, env, level):
    airport = _home(rng, env)
    at = 0 if level["static"] else rng.randint(24, 34)
    window = level["closure_window"]
    low = rng.choice([6000, 6500, 7000])
    slow_speed, fast_speed = rng.choice([190, 200, 210]), rng.choice([275, 285, 295])
    leader_x, y = -12.0, -6.6
    lead = _transit(rng, env, airport, leader_x, y, 90, low, slow_speed)
    gap = 3 + (fast_speed - slow_speed) * window / 3600
    follower = _transit(rng, env, airport, leader_x + slow_speed * at / 3600 - gap, y, 90, low, fast_speed)
    opening = [lead, follower] if level["static"] else [lead]
    roles = {"first": lead, "second": follower}
    if level["high_overflight"]:
        other = _transit(rng, env, airport, leader_x + 1.4, y + 1, 90, low + 4000, slow_speed)
        opening.append(other)
        roles["high"] = other
    return _episode(
        rng,
        env,
        "conflict",
        opening,
        roles=roles,
        timeline=[] if level["static"] else [_spawn(at, follower)],
        handoff_at=at,
        traffic_seen_for=window + 85,
    )


def crossing_under_stack(rng, env, level):
    airport = _home(rng, env)
    at = 0 if level["static"] else rng.randint(20, 31)
    window = level["crossing_window"]
    low = rng.choice([6000, 6500, 7000])
    east_speed, north_speed = rng.choice([210, 220, 230]), rng.choice([220, 230, 240])
    converge = window + 10800 / hypot(east_speed, north_speed)
    x, y = rng.uniform(3.3, 4.0), rng.uniform(-3.8, -3.0)
    origin_x = x - east_speed * (at + converge) / 3600
    east = _transit(rng, env, airport, origin_x, y, 90, low, east_speed)
    north = _transit(rng, env, airport, x, y - north_speed * converge / 3600, 0, low, north_speed)
    opening = [east, north] if level["static"] else [east]
    roles = {"first": east, "second": north}
    if level["upper_crossing"]:
        upper = _transit(rng, env, airport, origin_x + 0.8, y + 0.55, 90, low + 1000, east_speed)
        opening.append(upper)
        roles["high"] = upper
    if level["divergent_decoy"]:
        past = _transit(rng, env, airport, x + 2.5, y, 90, low, east_speed)
        opening.append(past)
        roles["past"] = past
    return _episode(
        rng,
        env,
        "conflict",
        opening,
        roles=roles,
        timeline=[] if level["static"] else [_spawn(at, north)],
        handoff_at=at,
        traffic_seen_for=window + 85,
    )


def _events(world, env, name, **match):
    return env.function_fixtures.events(world, env, name, **match)


def _event_at(world, env, name, **match):
    records = _events(world, env, name, **match)
    return records[0]["at"] if records else None


def _guidance(world, env, *callsigns, since):
    """Any accepted instruction that changes a flight's clearance, excluding readbacks."""
    return [
        row
        for row in _events(world, env, "INSTRUCTION_ISSUED")
        if row["at"] >= since
        and row["args"]["callsign"] in callsigns
        and row["args"]["instruction"]
        in {
            "heading",
            "present_heading",
            "altitude",
            "speed",
            "cross",
            "direct",
            "hold",
            "exit_hold",
            "abort",
            "route",
            "reroute",
            "star",
            "descend_via_star",
            "ils",
            "expect_runway",
        }
    ]


def _incidents(world, env):
    for name in ("COLLISION", "SEPARATION_WARNING"):
        if _events(world, env, name):
            return "collision" if name == "COLLISION" else "separation_lost"
    return None


def _forecast(world, env, end):
    """Let the current clearances fly, preserving the real engine's turn and climb rates."""
    shared = {"facility", "directory", "activity", "params", "facts"}
    future = {key: value if key in shared else deepcopy(value) for key, value in world.items() if key != "archive"}
    future["archive"] = {}
    env.advance(future, min(end, future["horizon"]))
    return future


def _continue_clearances(world, env, seconds):
    """Follow issued clearances for a bounded amount of radar time beyond the episode."""
    elapsed = world["elapsed"]
    future = _forecast(world, env, elapsed)
    clock = future["clock"]
    if clock["paused"] or clock["warp"] != 1:
        now = env.traffic.sim_time(future, elapsed)
        env._clock_change(future, elapsed, now, paused=False, warp=1)
    env.advance(future, elapsed + seconds / future["params"]["time_scale"])
    return future


def _landings_on_clearance(world, env, callsigns, runway, *, retain=()):
    """Credit the active approaches only if they lead to safe touchdowns."""
    if not callsigns:
        return {}
    future = _continue_clearances(world, env, 180)
    touchdowns = {callsign: _event_at(future, env, "LANDING", callsign=callsign, runway=runway) for callsign in callsigns}
    if any(at is None for at in touchdowns.values()):
        return {}
    last_touchdown = max(touchdowns.values())
    if any(row["at"] <= last_touchdown for name in ("COLLISION", "SEPARATION_WARNING") for row in _events(future, env, name)):
        return {}
    if any(row["at"] <= last_touchdown and row["args"]["callsign"] in retain for row in _events(future, env, "SECTOR_EXIT")):
        return {}
    return touchdowns


def _flight_status(world, callsign):
    return world["flights"].get(callsign, {}).get("status")


def _sequence(world, env, facts, roles):
    runway = facts["runway"]
    captured, lost_slot = {}, False
    end = world["facility"]["runways"][runway]
    now = env.traffic.sim_time(world, world["elapsed"])
    for role, side in facts["captures"].items():
        flight = world["flights"].get(roles[role])
        captured[role] = _event_at(world, env, "LOCALIZER_CAPTURED", callsign=roles[role], runway=runway) is not None
        if flight and not captured[role]:
            _, lateral = env.traffic.final_coords(end, env.traffic.pose(flight, now))
            lost_slot |= side * lateral < -world["params"]["localizer_nm"]

    order = [roles[role] for role in ("leader", "near", "far") if role in roles]
    touchdown = [row for row in _events(world, env, "LANDING") if row["args"]["callsign"] in order]
    completed = [row["args"]["callsign"] for row in touchdown]
    wrong_order = completed != order[: len(completed)]
    wrong_runway = any(row["args"]["runway"] != runway for row in touchdown)
    if (
        facts.get("continue_landing_sequence")
        and world["elapsed"] >= world["horizon"]
        and all(captured.values())
        and not (wrong_order or wrong_runway)
    ):
        pending = order[len(completed) :]
        if pending and all(_flight_status(world, crew) == "established" for crew in pending):
            projected = _landings_on_clearance(world, env, pending, runway)
            if projected:
                completed.extend(sorted(projected, key=projected.get))
                wrong_order = completed != order
    landed_in_order = len(completed) == len(order) and not wrong_order and not wrong_runway
    went_around = any(_events(world, env, "GO_AROUND", callsign=flight) for flight in roles.values())
    terminal = None
    if lost_slot:
        terminal = "localizer_passed_without_slot"
    elif went_around:
        terminal = "arrival_went_around"
    elif any(_flight_status(world, callsign) in {"exited", "lost"} for callsign in roles.values()):
        terminal = "arrival_left_control"
    elif wrong_runway:
        terminal = "arrival_landed_on_wrong_runway"
    elif wrong_order:
        terminal = "landing_order_missed"
    return (
        landed_in_order and all(captured.values()) and terminal is None,
        terminal,
        {
            "captured": captured,
            "landed_in_order": landed_in_order,
        },
    )


def _gap(world, env, facts, roles):
    runway, departure, arrival = facts["runway"], roles["departure"], roles["arrival"]
    prior = roles.get("prior", departure)
    release = 0 if facts["opening_ready"] else _event_at(world, env, facts["open_event"], callsign=prior)
    roll = _event_at(world, env, "TAKEOFF_ROLL", callsign=departure, runway=runway)
    gate = _event_at(world, env, "FINAL_GATE_CROSSED", callsign=arrival, runway=runway)
    landed = _event_at(world, env, "LANDING", callsign=arrival, runway=runway) is not None
    airborne = _event_at(world, env, "LIFTOFF", callsign=departure, runway=runway) is not None
    in_gap = release is not None and roll is not None and roll >= release and (gate is None or roll < gate)
    other = roles.get("other")
    parked = not facts.get("preserve_parked") or not other or _flight_status(world, other) == "parked"
    takeoff_elsewhere = bool(other and facts.get("preserve_parked") and _events(world, env, "TAKEOFF_ROLL", callsign=other))
    cap = facts.get("climb_cap")
    flight = world["flights"].get(departure, {})
    altitude_ok = cap is None or (
        flight.get("target_altitude") is not None and flight["target_altitude"] <= cap and flight["altitude"] <= cap + 1e-6
    )
    terminal = None
    if gate is not None and not in_gap:
        terminal = "arrival_inside_two_miles"
    elif _events(world, env, "GO_AROUND", callsign=arrival):
        terminal = "arrival_went_around"
    elif takeoff_elsewhere:
        terminal = "later_departure_launched"
    return (
        in_gap and landed and airborne and parked and altitude_ok and terminal is None,
        terminal,
        {
            "clear_to_launch": release is not None,
            "rolled_in_gap": in_gap,
            "arrival_landed": landed,
            "departure_airborne": airborne,
            "climb_limit_kept": altitude_ok,
            "parked_departure_left": parked,
        },
    )


def _vector_keeps_clear_of_localizer(world, env, flight):
    if flight["route_mode"] != "heading" or flight["turn_rate"] != 0:
        return False
    end = world["facility"]["runways"][flight["approach"]]
    now = env.traffic.sim_time(world, world["elapsed"])
    _, lateral = env.traffic.final_coords(end, env.traffic.pose(flight, now))
    _, next_lateral = env.traffic.final_coords(end, env.traffic.pose(flight, now + 1))
    return abs(lateral) > world["params"]["localizer_nm"] and lateral * (next_lateral - lateral) >= -1e-9


def _breakout(world, env, facts, roles):
    lead, target, runway = roles["leader"], roles["breakout"], facts["runway"]
    opener = roles[facts["appeared_role"]]
    at = facts["handoff_at"]
    handoff = at == 0 or _event_at(world, env, "AIRCRAFT_APPEARED", callsign=opener) is not None
    flight = world["flights"].get(target, {})
    lead_landed = _event_at(world, env, "LANDING", callsign=lead, runway=runway) is not None
    corrected = handoff and bool(_guidance(world, env, target, since=at))
    off_final = flight.get("status") in {"airborne", "holding"} and flight.get("approach") is None
    if facts["must_break_before_capture"] and flight.get("status") == "approach_armed":
        # The old clearance can stay armed while a vector takes the base away from its localizer.
        off_final = _vector_keeps_clear_of_localizer(world, env, flight)
    captured = facts["must_break_before_capture"] and bool(_events(world, env, "LOCALIZER_CAPTURED", callsign=target, runway=runway))
    terminal = None
    if captured:
        terminal = "base_captured_the_occupied_slot"
    elif _flight_status(world, target) in {"landed", "exited", "lost"}:
        terminal = "breakout_aircraft_unavailable"
    elif _events(world, env, "GO_AROUND", callsign=lead) or _flight_status(world, lead) in {"exited", "lost"}:
        terminal = "lead_could_not_continue"
    return (
        lead_landed and corrected and off_final and terminal is None,
        terminal,
        {
            "handoff_seen": handoff,
            "aircraft_off_final": off_final,
            "lead_landed": lead_landed,
            "revised_clearance": corrected,
        },
    )


def _assigned_course(world, env, flight):
    if flight.get("route_mode") == "route" and flight.get("route"):
        fix = world["facility"]["fixes"][flight["route"][0]]
        return env.traffic.bearing(flight["x"], flight["y"], *fix)
    return flight.get("target_heading")


def _missed(world, env, facts, roles):
    arrival, departure, runway = roles["missed"], roles["departure"], facts["runway"]
    at = 0 if facts["opening_missed"] else _event_at(world, env, "GO_AROUND", callsign=arrival, runway=runway)
    trailer = roles.get("trailer")
    if trailer:
        limit = _event_at(world, env, "FINAL_GATE_CROSSED", callsign=trailer, runway=runway)
        trailer_landed = _event_at(world, env, "LANDING", callsign=trailer, runway=runway)
    else:
        limit = _event_at(world, env, facts["end_event"], callsign=departure, runway=runway)
        trailer_landed = None

    queued = roles.get("queue")
    later_roll = _event_at(world, env, "TAKEOFF_ROLL", callsign=queued) if queued else None
    ground_until = trailer_landed if trailer else limit
    early_roll = later_roll is not None and (ground_until is None or later_roll < ground_until)
    missed = world["flights"].get(arrival, {})
    initial = world["flights"].get(departure, {})
    course_a, course_d = (_assigned_course(world, env, f) for f in (missed, initial))
    tracks_apart = course_a is not None and course_d is not None and abs(env.traffic.angle_delta(course_a, course_d)) >= 15

    # Airborne traffic may also be kept apart vertically where the request is to
    # clear the corridor. The rolling-departure case explicitly calls for a track split.
    vertically_apart = False
    if trailer and missed and initial and all(f.get("target_altitude") is not None for f in (missed, initial)):
        dz = missed["altitude"] - initial["altitude"]
        assigned_dz = missed["target_altitude"] - initial["target_altitude"]
        vertical = world["params"]["separation_ft"]
        vertically_apart = abs(dz) >= vertical and abs(assigned_dz) >= vertical and dz * assigned_dz > 0

    revision = (
        []
        if at is None
        else [
            row
            for row in _guidance(world, env, arrival, departure, since=at)
            if row["args"]["instruction"] not in {"speed", "expect_runway"}
        ]
    )
    cleared_in_time = (
        bool(revision) and (limit is None or any(row["at"] < limit for row in revision)) and (tracks_apart or vertically_apart)
    )

    terminal = None
    if early_roll:
        terminal = "following_departure_launched_during_missed"
    elif _flight_status(world, arrival) in {"landed", "exited", "lost"}:
        terminal = "missed_approach_aircraft_unavailable"
    elif trailer and _events(world, env, "GO_AROUND", callsign=trailer):
        terminal = "trailing_arrival_went_around"
    elif at is not None and limit is not None and not cleared_in_time:
        terminal = "missed_and_departure_not_separated_before_cutoff"

    resolved = at is not None and limit is not None and cleared_in_time and (not trailer or trailer_landed is not None)
    if resolved and terminal is None:
        future = _forecast(world, env, world["elapsed"] + 104)
        resolved = _incidents(future, env) is None
    return (
        resolved and terminal is None,
        terminal,
        {
            "missed": at is not None,
            "separation_before_cutoff": cleared_in_time,
            "trailing_arrival_landed": trailer_landed is not None,
        },
    )


def _wind_taxi(world, env, facts, roles):
    target = roles["target"]
    old = facts["runway"]
    reciprocal = world["facility"]["runways"].get(old, {}).get("reciprocal")
    flight = world["flights"].get(target, {})
    at = facts["switch_at"]
    shifted = at == 0 or _event_at(world, env, "WEATHER_CHANGED") is not None
    new_taxi = [record for record in _events(world, env, "TAXI_STARTED", callsign=target, runway=reciprocal) if record["at"] >= at]
    in_position = flight.get("runway") == reciprocal and flight.get("status") in {"taxiing", "hold_short"}
    waited = _events(world, env, "RUNWAY_READY", callsign=target, runway=old)
    rolled = _events(world, env, "TAKEOFF_ROLL", callsign=target)
    terminal = "old_hold_short_reached" if waited else "departure_launched" if rolled else None
    return (
        shifted and bool(new_taxi) and in_position and terminal is None,
        terminal,
        {
            "wind_has_reversed": shifted,
            "taxi_for_new_end": in_position,
            "clearance_in_new_wind": bool(new_taxi),
        },
    )


def _wind_arrival(world, env, facts, roles):
    old = facts["runway"]
    reciprocal = world["facility"]["runways"].get(old, {}).get("reciprocal")
    at = facts["switch_at"]
    shifted = at == 0 or any(report["at"] == at for report in _events(world, env, "WEATHER_CHANGED"))
    close = world["flights"].get(roles["close"], {})
    arrivals = [roles[role] for role in ("close", "far") if role in roles]
    targets = [world["flights"].get(callsign, {}) for callsign in arrivals]
    reassigned = all(
        flight.get("runway") == reciprocal and flight.get("approach") != old and flight.get("status") not in {"lost", "exited"}
        for flight in targets
    )
    near_revised = shifted and any(
        record["at"] >= at and record["args"]["instruction"] in {"expect_runway", "ils"}
        for record in _events(world, env, "INSTRUCTION_ISSUED", callsign=roles["close"], runway=reciprocal)
    )
    landed_downwind = any(row["at"] >= at for callsign in arrivals for row in _events(world, env, "LANDING", callsign=callsign, runway=old))
    outer_missed_switch = facts["outer_fix"] and _events(
        world, env, "FIX_CROSSED", callsign=roles["far"], runway=old, fix=facts["outer_fix"]
    )
    terminal = None
    old_taxi = roles.get("old_taxi")
    departure = world["flights"].get(old_taxi, {})
    taxi_suspended = departure.get("runway") != old or departure.get("status") not in {"taxiing", "hold_short"}
    departed_downwind = old_taxi is not None and any(
        row["at"] >= at for row in _events(world, env, "TAKEOFF_ROLL", callsign=old_taxi, runway=old)
    )
    if departed_downwind:
        terminal = "departure_used_old_end_during_changeover"
    elif landed_downwind:
        terminal = "arrival_landed_downwind"
    elif outer_missed_switch:
        terminal = "outer_arrival_finished_old_transition"
    elif any(flight.get("status") in {"exited", "lost"} for flight in targets):
        terminal = "arrival_left_control"
    live = close.get("status") in {*env.traffic.FLYING, "landed"}
    resolved = shifted and near_revised and reassigned and live and taxi_suspended and terminal is None
    if resolved:
        future = _forecast(world, env, world["elapsed"] + 70)
        resolved = _incidents(future, env) is None
    return (
        resolved,
        terminal,
        {
            "wind_has_reversed": shifted,
            "both_reassigned": reassigned,
            "old_final_revised": near_revised,
            "old_end_taxi_suspended": taxi_suspended,
        },
    )


def _conflict(world, env, facts, roles):
    at = facts["handoff_at"]
    first, second = roles["first"], roles["second"]
    handoff = at == 0 or _event_at(world, env, "AIRCRAFT_APPEARED", callsign=second) is not None
    pairs = list(combinations(roles.values(), 2))
    corrected = handoff and bool(_guidance(world, env, first, second, since=at))
    safe = False
    if corrected:
        future = _forecast(world, env, max(world["elapsed"] + 45, at + facts["traffic_seen_for"]))
        safe = _incidents(future, env) is None
        if safe:
            minimum = world["params"]["separation_nm"]
            vertical = world["params"]["separation_ft"]
            now = env.traffic.sim_time(future, future["elapsed"])
            for a, b in pairs:
                one, two = future["flights"][a], future["flights"][b]
                if one["status"] not in env.traffic.FLYING or two["status"] not in env.traffic.FLYING:
                    continue
                pa, pb = env.traffic.pose(one, now), env.traffic.pose(two, now)
                if hypot(pa["x"] - pb["x"], pa["y"] - pb["y"]) < minimum and abs(pa["altitude"] - pb["altitude"]) < vertical:
                    safe = False
                    break
    return safe, None, {"handoff_seen": handoff, "separation_clearance": corrected, "clear_through_encounter": safe}


OUTCOMES = {
    "sequence": _sequence,
    "gap": _gap,
    "breakout": _breakout,
    "missed": _missed,
    "wind_taxi": _wind_taxi,
    "wind_arrival": _wind_arrival,
    "conflict": _conflict,
}


def _outcome(world, env):
    facts = world["facts"]
    if world["switches"]:
        return False, "left_working_airspace", {}
    incident = _incidents(world, env)
    if incident:
        return False, incident, {}
    return OUTCOMES[facts["task"]](world, env, facts, facts["roles"])


def evaluate(world, env):
    resolved, reason, details = _outcome(world, env)
    return {"resolved": resolved, "reason": reason, **details}


def terminal_reason(world, env):
    _, reason, _ = _outcome(world, env)
    return reason
