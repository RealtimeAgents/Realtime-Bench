"""Seeded flight fixtures and evaluation helpers for Skyfold's function scenarios."""

from random import Random


def case_rng(rng, scenario_id):
    """Give each fixture its own stream even when every task uses the same episode seed."""
    return Random(f"{scenario_id}/{rng.getrandbits(128)}")


def home(rng, env):
    return env.generators.facility(env.generators.directory(rng)[env.generators.HOME])


def episode(flights, *, target=None, facts=None, params=None, weather=None, timeline=(), triggers=(), horizon=80):
    known = dict(facts or {})
    if target is not None:
        known["target"] = target["callsign"]
    return {
        "params": {"ambient": False, **(params or {})},
        "setup": {"flights": flights, "replace_traffic": True, "weather": weather or {"direction": 280, "speed": 0}},
        "timeline": list(timeline),
        "triggers": list(triggers),
        "facts": known,
        "horizon": horizon,
    }


def inbound(rng, env, airport, **overrides):
    fields = {
        "runway": "28L",
        "x": rng.uniform(-16.7, -15.5),
        "y": rng.uniform(10.9, 11.6),
        "altitude": rng.randrange(9100, 11001, 100),
        "heading": 125,
        "speed": 220,
        "target_altitude": None,
        "filed_procedure": "ARVON3",
        "filed_route": list(airport["procedures"]["ARVON3"]["fixes"]),
        "procedure": "ARVON3",
        "route": ["HAVIK", "KORAL", "AVENN"],
    }
    return env.generators.make_flight(rng, airport, "arrival", **(fields | overrides))


def near_fix(rng, env, airport, fix, *, distance, **overrides):
    """Place an inbound track west of a fix, aimed directly at it."""
    x, y = airport["fixes"][fix]
    return inbound(rng, env, airport, **({"x": x - distance, "y": y, "heading": 90, "target_heading": 90} | overrides))


def departure(rng, env, airport, **overrides):
    x, y = env.generators.runway_point(airport["runways"]["28L"], rng.uniform(0.17, 0.23), rng.uniform(0.06, 0.12))
    procedure = airport["procedures"]["WEXON2"]
    fields = {"runway": "28L", "x": x, "y": y, "filed_procedure": procedure["id"], "filed_route": list(procedure["fixes"])}
    return env.generators.make_flight(rng, airport, "departure", **(fields | overrides))


def on_final(rng, env, airport, *, distance, status="airborne", **overrides):
    runway = airport["runways"]["28L"]
    x, y = env.generators.runway_point(runway, distance)
    altitude = round(airport["elevation"] + distance * 318)
    fields = {
        "x": x,
        "y": y,
        "heading": runway["heading"],
        "target_heading": runway["heading"],
        "altitude": altitude,
        "target_altitude": altitude,
        "speed": rng.randint(169, 180),
        "route_mode": "heading",
        "status": status,
        "approach": "28L" if status in ("established", "approach_armed") else None,
    }
    return inbound(rng, env, airport, **(fields | overrides))


def distinct(rng, *flights):
    used = set()
    for flight in flights:
        while flight["callsign"] in used:
            flight["callsign"] = f"{flight['operator']}{rng.randint(26, 9879)}"
        used.add(flight["callsign"])
    return list(flights)


def after(name, delay, event, args, **match):
    return {"when": {"name": name, "match": match}, "after": delay, "do": {"type": event, "args": args}}


def target_flight(world):
    return world["flights"].get(world["facts"]["target"], {})


def target_lost(world, env):
    flight = target_flight(world)
    if not flight or flight.get("status") in env.traffic.TERMINAL:
        return "target_unavailable"
    return None


def events(world, env, name, **match):
    return [
        record
        for record in env.rtcore.records(world, name, "event")
        if all(record["args"].get(key) == value for key, value in match.items())
    ]


def target_events(world, env, name, **match):
    return events(world, env, name, callsign=world["facts"]["target"], **match)


def refusals(world, env, name, code):
    return [record for record in env.rtcore.records(world, name, "command", ok=False) if record["code"] == code]


def response(world, callsign, readback):
    prefix = f"{callsign}, "
    return any(
        message["callsign"] == callsign and message["text"].startswith(prefix) and readback in message["text"][len(prefix) :].split("; ")
        for message in world["messages"]
    )
