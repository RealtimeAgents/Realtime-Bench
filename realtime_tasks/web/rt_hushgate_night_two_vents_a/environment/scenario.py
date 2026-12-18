from importlib import import_module


SCENARIO_ID = "night_two_vents_a"
KIND = "task"
LEVEL = {
    "day_bypass": True,
    "family": "night_two_vents",
    "first_open_wait": 17,
    "first_room_time": 109,
    "level": "A",
    "loft_twin": True,
    "nursery_twin": True,
    "out_of_mode": True,
    "second_room_time": 69,
    "situation": "Night is counting down. I'm opening one window in the nursery and one in the loft. Once each window shows Open, give it an automatic bypass for Night. It needs to be in effect before the exit countdown ends or the window will block arming. Keep the closed windows protected and keep the other modes as they are.",
    "static": False,
}


def build(rng, env):
    rt = import_module(".real_tasks", env.__package__)
    nursery = [rt.sensor_id("bedroom_window"), rt.sensor_id("guest_window")]
    loft = [rt.sensor_id("living_window"), rt.sensor_id("study_window")]
    names = ["Nursery Window Left", "Nursery Window Right", "Loft Window Left", "Loft Window Right"]
    chosen = [
        rng.choice(nursery) if LEVEL["nursery_twin"] else nursery[0],
        rng.choice(loft) if LEVEL["loft_twin"] else loft[0],
    ]
    first = 0 if LEVEL["static"] else rt.near(rng, LEVEL["first_open_wait"])
    cutoff = first + LEVEL["first_room_time"]
    second = cutoff - LEVEL["second_room_time"]
    modes = [rt.AWAY, rt.HOME, rt.NIGHT]
    day_bypass = {key: [rt.HOME] if LEVEL["day_bypass"] and key == nursery[0] else [] for key in nursery + loft}
    sensors = {
        key: {"name": name, "configured": True, "enabled": True, "modes": modes, "auto_bypass": day_bypass[key]}
        for key, name in zip(nursery + loft, names, strict=True)
    }
    if not LEVEL["nursery_twin"]:
        sensors[nursery[1]]["name"] = "Nursery Landing Window"
        sensors[nursery[1]]["modes"] = [rt.AWAY, rt.HOME]
    if not LEVEL["loft_twin"]:
        sensors[loft[1]]["name"] = "Loft Stairwell Window"
        sensors[loft[1]]["modes"] = [rt.AWAY, rt.HOME]
    if LEVEL["out_of_mode"]:
        already_open = chosen[1]
        sensors[already_open].update(state="on", modes=[rt.AWAY, rt.HOME])
        new_vent = rt.sensor_id("pantry_door")
        sensors[new_vent] = {
            "name": "Loft Window Middle",
            "area": "Loft",
            "type": "window",
            "configured": True,
            "enabled": True,
            "modes": modes,
        }
        chosen[1] = new_vent
        day_bypass[new_vent] = []
    setup = {
        "alarm": {"state": "arming", "mode": rt.NIGHT, "started": 0, "changed_by_id": rt.OWNER},
        "modes": {rt.NIGHT: {"exit_delay": cutoff}},
        "sensors": sensors,
        # Every upstairs window is on Overview, where its state and its Activity rows show.
        "dashboard_sensors": [
            *(rt.sensor_id(slug) for slug in ("front_door", "back_door", "garage_door")),
            *nursery,
            *loft,
            rt.sensor_id("pantry_door"),
        ],
    }
    timeline = [rt.sensor_report(at, key, "on", rt.OWNER) for at, key in zip((first, second), chosen, strict=True)]
    guards = rt.guarded_sensors(rng, env, rt.NIGHT, sensors)
    facts = {
        "cutoff": cutoff,
        "chosen": chosen,
        "day_bypass": day_bypass,
        "guards": [key for key in guards if key not in chosen],
        "modes": {key: row["modes"] for key, row in sensors.items()},
    }
    return rt.episode(setup, timeline, facts, cutoff + 12)
