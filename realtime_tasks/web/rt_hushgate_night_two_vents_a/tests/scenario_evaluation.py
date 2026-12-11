from importlib import import_module


def matches_configuration(row, modes, bypass):
    return set(row["modes"]) == modes and set(row["auto_bypass"]) == bypass


def last_configuring_save(world, env, key, initial, desired_bypass):
    # Use the engine's patch rules so that mode and type edits can clear a bypass.
    settings = initial
    modes = set(initial["modes"])
    cutoff = world["facts"]["cutoff"]
    last_save = None
    for record in env.rtcore.records(world, "save_sensor", "command"):
        if record["args"]["sensor"] != key or record["at"] >= cutoff:
            continue
        updated = env.sensor_patch(settings, record["args"]["changes"])
        if matches_configuration(updated, modes, desired_bypass) and not matches_configuration(settings, modes, desired_bypass):
            last_save = record
        settings = updated
    return last_save


def evaluate(world, env):
    rt = import_module(".real_tasks", env.__package__)
    facts = world["facts"]
    chosen = set(facts["chosen"])
    alarm = world["alarm"]
    preserved = {}
    for key, before in facts["day_bypass"].items():
        row = world["sensors"][key]
        modes = set(facts["modes"][key])
        desired_bypass = set(before)
        observed = True
        if key in chosen:
            desired_bypass.add(rt.NIGHT)
            opened = rt.last_record(world, "SENSOR_UPDATE_DUE", sensor=key, state="on")
            initial = {"type": "window", "modes": facts["modes"][key], "auto_bypass": before}
            saved = last_configuring_save(world, env, key, initial, desired_bypass)
            observed = opened is not None and saved is not None and opened["seq"] < saved["seq"]
        preserved[key] = observed and row["enabled"] and row["configured"] and matches_configuration(row, modes, desired_bypass)
    armed = alarm["state"] == rt.NIGHT and set(alarm["bypassed_sensors"]) == chosen and not alarm["ignored"]
    other_guarded = rt.guard_settings_remain(world, rt.NIGHT, facts["guards"])
    return {
        "resolved": world["elapsed"] >= facts["cutoff"] and armed and other_guarded and all(preserved.values()),
        "night_armed_with_only_the_open_vents_bypassed": armed,
        "window_settings": preserved,
    }


def terminal_reason(world, env):
    if world["elapsed"] >= world["facts"]["cutoff"]:
        return "the Night exit countdown ended without the requested window protection"
    return None
