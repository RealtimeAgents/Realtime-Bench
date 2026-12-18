from importlib import import_module


def evaluate(world, env):
    rt = import_module(".real_tasks", env.__package__)
    facts = world["facts"]
    latch_failure = rt.last_record(world, "ALARM_FAILED_TO_ARM", mode=rt.AWAY, reason="open_sensors", sensors=[facts["hatch"]])
    armed = rt.last_record(world, "ALARM_STATE_CHANGED", state=rt.AWAY)
    protected = (
        world["alarm"]["state"] == rt.AWAY
        and set(world["alarm"]["bypassed_sensors"]) == {facts["hatch"]}
        and not world["alarm"]["ignored"]
        and rt.participates(world["sensors"][facts["hatch"]], rt.AWAY)
        and rt.guard_settings_remain(world, rt.AWAY, facts["guards"])
    )
    in_time = bool(latch_failure and armed and latch_failure["seq"] < armed["seq"] and armed["at"] < facts["leave_at"])
    return {"resolved": protected and in_time, "away_with_only_hatch_bypassed": protected, "armed_before_leaving": in_time}


def terminal_reason(world, env):
    rt = import_module(".real_tasks", env.__package__)
    if rt.last_record(world, "SENSOR_UPDATE_DUE", sensor=world["facts"]["gate"], state="on", actor=rt.OWNER):
        return "the homeowner left before Away protection was restored"
    return None
