from datetime import datetime, timezone
from importlib import import_module


SCENARIO_ID = "recover_workshop_exit_a"
KIND = "task"
LEVEL = {
    "depart_time": 52,
    "family": "recover_workshop_exit",
    "initial_exit_left": 21,
    "invalid_pin": False,
    "irrelevant_motion": True,
    "level": "A",
    "offline_contact": True,
    "second_blocker": False,
    "situation": "Away is counting down. If it drops back to Disarmed, check the failure and get Away armed. You can bypass the stuck Workshop Hatch if it's the one that blocked it. Keep the rest protected. I leave through the garden gate at 07:42:00, and Away has to be fully armed by then, not still counting down.",
    "static": False,
}


def build(rng, env):
    rt = import_module(".real_tasks", env.__package__)
    hatch = rt.sensor_id("garage_door")
    gate = rt.sensor_id("side_gate")
    fail_at = 0 if LEVEL["static"] else rt.near(rng, LEVEL["initial_exit_left"])
    leave_at = fail_at + LEVEL["depart_time"]
    exit_delay = 43
    epoch = int(datetime(2026, 11, 18, 7, 42, tzinfo=timezone.utc).timestamp()) - leave_at
    sensors = {
        hatch: {"name": "Workshop Hatch", "state": "on", "exit_delay": True},
        gate: {"name": "Garden Gate"},
    }
    if LEVEL["irrelevant_motion"]:
        sensors[rt.sensor_id("living_motion")] = {"state": "on", "modes": [rt.HOME]}
    if LEVEL["offline_contact"]:
        sensors[rt.sensor_id("bedroom_window")] = {"state": "unavailable", "trigger_unavailable": False}
    setup = {"epoch": epoch, "modes": {rt.AWAY: {"exit_delay": exit_delay}}, "sensors": sensors}
    setup["alarm"] = {"state": "arming", "mode": rt.AWAY, "started": fail_at - exit_delay, "changed_by_id": rt.OWNER}
    timeline = [
        rt.sensor_report(leave_at, gate, "on", rt.OWNER),
        rt.sensor_report(leave_at + 4, gate, "off", rt.OWNER),
    ]
    guards = rt.guarded_sensors(rng, env, rt.AWAY, sensors)
    facts = {"hatch": hatch, "gate": gate, "leave_at": leave_at, "guards": [key for key in guards if key != hatch]}
    return rt.episode(setup, timeline, facts, leave_at + 12)
