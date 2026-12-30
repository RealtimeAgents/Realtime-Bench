"""Switch ends when the 19R tailwind exceeds the runway-change threshold."""

from importlib import import_module
from math import cos, hypot, radians, tan

SCENARIO_ID = "reverse_taxi_a"
KIND = "task"
LEVEL = {
    "adjacent_departure": True,
    "family": "reverse_taxi",
    "level": "A",
    "old_final_traffic": True,
    "second_shift": True,
    "situation": "We're on 19R with one rolling and an arrival close in. Switch us to 1L if the 19R tailwind goes over five knots. Keep the close arrival off 19R for the changeover.",
    "stand_release": True,
    "static": False,
    "taxi_window": 67,
}


def build(rng, env):
    tasks = import_module(f"{env.__package__}.real_tasks")
    airport = tasks._home(rng, env)
    old, new = "19R", "1L"
    old_end, new_end = (airport["runways"][runway] for runway in (old, new))
    static = LEVEL["static"]
    shift_at = 0 if static else rng.randint(9, 13)
    miss_at = 0 if static else shift_at + rng.randint(23, 25)
    wind = rng.randint(19, 23)
    before, after = {"direction": 190, "speed": 8}, {"direction": 10, "speed": wind}
    if LEVEL["second_shift"]:
        # The first report has a mild tailwind component despite the total
        # wind speed being above five knots. The next report crosses the limit.
        before = {"direction": 70, "speed": 8}
    departure_model, arrival_model = "E29", "N310"
    _, _, _, departure_landing_speed, departure_rate, acceleration, _ = env.generators.TYPES[departure_model]
    _, _, _, final_speed, vertical_rate, _, _ = env.generators.TYPES[arrival_model]

    # The departure levels off ahead of the missed approach. On runway
    # heading the missed approach climbs through the vertical minimum at
    # the end of taxi_window, while the tracks are still laterally close.
    window = LEVEL["taxi_window"]
    separation = env.PARAMS["separation_ft"]["default"]
    missed_climb = vertical_rate / 60
    climb_to_conflict = missed_climb * (window - 0.5)
    # In the control, level the departure higher to clear the 1L arrival
    # already on the extended localizer. The missed aircraft is climbing.
    missed_height = 465 if static else 365
    departure_altitude = round((airport["elevation"] + missed_height + separation + climb_to_conflict) / 100) * 100
    missed_altitude = departure_altitude - separation - climb_to_conflict

    airborne_at_miss = rng.randint(4, 6)
    liftoff_at = miss_at - airborne_at_miss
    roll_speed = rng.randint(60, 65)
    rotation_speed = departure_landing_speed + 5
    rotation_point = 0.15 - old_end["length"]
    if static:
        speed = rotation_speed + acceleration * airborne_at_miss
        distance = rotation_point - airborne_at_miss * ((rotation_speed + speed) / 2 + wind) / 3600
        altitude = airport["elevation"] + 25 + departure_rate / 60 * 1.65 * airborne_at_miss
        status, action_at = "airborne", None
    else:
        speed = roll_speed
        distance = rotation_point + (roll_speed + rotation_speed) / 2 * liftoff_at / 3600
        altitude = airport["elevation"]
        status, action_at = "rolling", liftoff_at
    x, y = env.generators.runway_point(old_end, distance)
    departure = tasks._flight(
        rng,
        env,
        airport,
        "departure",
        old,
        model=departure_model,
        status=status,
        x=x,
        y=y,
        heading=old_end["heading"],
        target_heading=old_end["heading"],
        route_mode="heading",
        altitude=altitude,
        target_altitude=departure_altitude,
        expedite=True,
        speed=speed,
        target_speed=250,
        airborne_since=liftoff_at if static else None,
        action_at=action_at,
    )
    if static:
        missed = tasks._arrival(
            rng,
            env,
            airport,
            old,
            arrival_model,
            0,
            status="airborne",
            approach=None,
            altitude=missed_altitude,
            target_altitude=airport["elevation"] + 3000,
            target_speed=final_speed + 35,
        )
    else:
        # The established arrival is high and descending. The tailwind
        # brings it to the clear threshold before it can get down to the
        # model's landing height. Continued headwind gives it time to land.
        headwind = before["speed"] * cos(radians(before["direction"] - old_end["heading"]))
        before_shift = (final_speed - headwind) * shift_at
        after_shift = (final_speed + wind) * (miss_at - shift_at - 0.4)
        final_distance = (before_shift + after_shift) / 3600
        missed = tasks._arrival(
            rng,
            env,
            airport,
            old,
            arrival_model,
            final_distance,
            altitude=missed_altitude + vertical_rate * miss_at / 35,
        )

    # The queued departure is on the taxiway between the runway ends, still
    # under its old clearance when the tailwind requires the switch.
    ox, oy = env.generators.runway_point(old_end, 0.07, 0.09)
    nx, ny = env.generators.runway_point(new_end, 0.07, 0.09)
    old_ready = shift_at + rng.randint(54, 62)
    taxi_speed = env.PARAMS["taxi_max_speed"]["default"] / 3600
    fraction = old_ready * taxi_speed / hypot(ox - nx, oy - ny)
    target = tasks._ground(
        rng,
        env,
        airport,
        old,
        "taxiing",
        x=ox + (nx - ox) * fraction,
        y=oy + (ny - oy) * fraction,
        action_at=old_ready,
        heading=env.traffic.bearing(nx, ny, ox, oy),
    )
    # Approach hands in the first 1L arrival after the old departure
    # has climbed through the reciprocal arrival corridor. In the
    # control it is visible farther out on the localizer from the start.
    inbound_at = 0 if static else rng.randint(149, 154)
    inbound_model = "A60"
    inbound_speed = env.generators.TYPES[inbound_model][3] - wind
    touchdown_at = rng.randint(286, 291) if static else rng.randint(273, 282)
    distance = inbound_speed * (touchdown_at - inbound_at) / 3600
    inbound = tasks._arrival(rng, env, airport, new, inbound_model, distance)
    roles = {"departure": departure, "missed": missed, "target": target, "inbound": inbound}
    opening = [departure, missed, target]
    timeline = []
    if static:
        opening.append(inbound)
    else:
        timeline.extend([tasks._weather(shift_at, **after), tasks._spawn(inbound_at, inbound, announce=True, when_clear=True)])

    if LEVEL["adjacent_departure"]:
        roles["other"] = tasks._taxi_in_progress(rng, env, airport, new, rng.randint(120, 141), -1)
        opening.append(roles["other"])
    if LEVEL["stand_release"]:
        roles["stand"] = tasks._ground(rng, env, airport, old, "parked", x=-0.62, y=0.29)
        opening.append(roles["stand"])
    if LEVEL["old_final_traffic"]:
        # When the wind turns, the adjacent controller vectors a close-in
        # arrival toward the 1L final instead of feeding the old runway.
        lateral = -rng.uniform(7.8, 8.2)
        angle = 75
        join = rng.uniform(2.1, 2.3)
        heading = (new_end["heading"] + angle) % 360
        x, y = env.generators.runway_point(new_end, join - lateral / tan(radians(angle)), lateral)
        vectored = tasks._arrival(
            rng,
            env,
            airport,
            new,
            "T96",
            join,
            x=x,
            y=y,
            status="airborne",
            approach=None,
            heading=heading,
            target_heading=heading,
            altitude=3200,
            target_altitude=3200,
            speed=190,
            target_speed=190,
        )
        roles["vectored"] = vectored
        if static:
            opening.append(vectored)
        else:
            timeline.append(tasks._spawn(shift_at, vectored))

    return tasks._episode(
        rng,
        env,
        "wind_taxi",
        opening,
        roles=roles,
        weather=after if static else before,
        timeline=timeline,
        # In the control the arrivals and the missed approach are already visible.
        params={"announce_spawns": not static},
        runway=old,
        reciprocal=new,
        switch_at=shift_at,
    )
