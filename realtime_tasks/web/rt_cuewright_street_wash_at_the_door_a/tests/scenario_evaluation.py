"""Score the cue and playback outcomes from the engine's effects."""

from importlib import import_module


def evaluate(world, env):
    tasks = import_module(f"{env.__package__}.real_tasks")
    result = tasks.assess_takes(world)
    if result["loss"]:
        return result
    records, _ = tasks._records(world)
    mark = next((record for record in records if record["origin"] == "threshold"), None)
    if mark:
        audible = False
        for record in records:
            if record["seq"] >= mark["seq"]:
                break
            if record["args"].get("cue") != world["facts"]["street"]:
                continue
            if record["name"] in ("CUE_STARTED", "CUE_RESUMED"):
                audible = True
            elif record["name"] in ("CUE_PAUSED", "CUE_ENDED"):
                audible = False
        if not audible:
            return tasks._result("street_wash_silent_at_threshold", street_audible_at_threshold=False)
    return result


def terminal_reason(world, env):
    return evaluate(world, env)["loss"]
