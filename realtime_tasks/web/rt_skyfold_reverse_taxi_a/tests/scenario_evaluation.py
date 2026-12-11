"""Score the safety and traffic flow of the wind-driven runway change."""

from importlib import import_module
from math import cos, radians


def _separation_reason(world, env, tasks, through):
    if any(row["at"] <= through for row in tasks._events(world, env, "COLLISION")):
        return "collision"
    if any(row["at"] <= through for row in tasks._events(world, env, "SEPARATION_WARNING", rule="warning")):
        return "separation_lost"
    return None


def _released_early(world, env, tasks, waiting, touchdown):
    return any(
        touchdown is None or row["at"] < touchdown for crew in waiting for row in tasks._events(world, env, "TAKEOFF_ROLL", callsign=crew)
    )


def _first_reciprocal_touchdown(world, env, tasks, arrivals, runway, waiting):
    params = world["params"]
    wind = world["weather"]["speed"]
    seconds = 0
    for crew in arrivals:
        flight = world["flights"].get(crew, {})
        if flight.get("approach") != runway or flight.get("status") not in {"approach_armed", "established"}:
            continue
        duration = 3600 * params["intercept_nm"] / max(45, flight["landing_speed"] - wind)
        if flight["status"] == "approach_armed":
            # The first arrival can still be on its vector to intercept.
            duration += 360 / flight["turn_limit"] + 7200 * params["sector_nm"] / (flight["minimum_speed"] - wind)
        seconds = max(seconds, duration)
    if seconds == 0:
        return None

    future = tasks._continue_clearances(world, env, seconds + world["step"])
    landings = [
        row for row in tasks._events(future, env, "LANDING") if row["at"] > world["elapsed"] and row["args"]["callsign"] in arrivals
    ]
    if not landings:
        return None
    touchdown = landings[0]["at"]
    if any(row["at"] == touchdown and row["args"]["runway"] != runway for row in landings):
        return None
    if _separation_reason(future, env, tasks, touchdown) or _released_early(future, env, tasks, waiting, touchdown):
        return None
    if any(row["at"] <= touchdown and row["args"]["callsign"] in arrivals for row in tasks._events(future, env, "SECTOR_EXIT")):
        return None
    return touchdown


def evaluate(world, env):
    tasks = import_module(f"{env.__package__}.real_tasks")
    facts = world["facts"]
    roles = facts["roles"]
    old, new = facts["runway"], facts["reciprocal"]
    target, missed = roles["target"], roles["missed"]
    shift = facts["switch_at"]
    wind = world["weather"]
    course = world["facility"]["runways"][old]["heading"]
    tailwind = -wind["speed"] * cos(radians(wind["direction"] - course))
    switch_required = tailwind > 5 and (shift == 0 or any(report["at"] == shift for report in tasks._events(world, env, "WEATHER_CHANGED")))
    taxi = tasks._events(world, env, "TAXI_STARTED", callsign=target, runway=new)
    target_flight = world["flights"].get(target, {})
    redirected = (
        switch_required
        and any(row["at"] >= shift for row in taxi)
        and target_flight.get("runway") == new
        and target_flight.get("status") in {"taxiing", "hold_short", "rolling", "airborne", "exited"}
    )
    arrivals = {roles[role] for role in ("missed", "vectored", "inbound") if role in roles}
    landings = [row for row in tasks._events(world, env, "LANDING") if row["at"] >= shift and row["args"]["callsign"] in arrivals]
    landed = next((row["at"] for row in landings if row["args"]["runway"] == new), None)
    waiting = [roles[role] for role in ("target", "other", "stand") if role in roles]
    released_early = _released_early(world, env, tasks, waiting, landed)
    incident = _separation_reason(world, env, tasks, world["elapsed"])
    reason = "left_working_airspace" if world["switches"] else incident
    if reason is None:
        if released_early:
            reason = "departure_released_before_inbound_landed"
        elif any(row["args"]["runway"] != new for row in landings):
            reason = "arrival_landed_outside_the_new_configuration"
        elif any(tasks._flight_status(world, callsign) in {"lost", "exited"} for callsign in arrivals):
            reason = "arrival_left_control"

    missed_flight = world["flights"].get(missed, {})
    # An aircraft already clear of the old approach at the switch remains
    # under the same clearance until it needs another instruction.
    close_arrival_managed = (
        switch_required
        and missed_flight.get("approach") != old
        and (missed_flight.get("status") in env.traffic.FLYING or missed_flight.get("status") == "landed")
    )
    if reason is None and redirected and close_arrival_managed and landed is None and world["elapsed"] >= world["horizon"]:
        landed = _first_reciprocal_touchdown(world, env, tasks, arrivals, new, waiting)
    return {
        "resolved": reason is None and redirected and landed is not None and close_arrival_managed,
        "reason": reason,
        "separation_maintained": incident is None,
        "taxi_reassigned_in_new_wind": redirected,
        "old_approach_discontinued": close_arrival_managed,
        "reciprocal_arrival_landed": landed is not None,
    }


def terminal_reason(world, env):
    return evaluate(world, env)["reason"]
