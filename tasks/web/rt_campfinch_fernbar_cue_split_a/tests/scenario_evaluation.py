"""Both of the friend's nights must be confirmed by the first check-in."""

from importlib import import_module


def evaluate(world, env):
    task = import_module(".real_tasks", env.__package__)
    paid = task.new_reservations(world)
    targets = world["facts"]["targets"]
    deadline = world["base_time"] + world["facts"]["pay_by"]
    confirmed = sum(any(booking["state"] == "Confirmed" and task.matches(booking, stay) for booking in paid) for stay in targets)
    in_time = all(booking["created_at"] <= deadline for booking in paid)
    return {
        "resolved": confirmed == len(paid) == len(targets) and in_time,
        "requested_reservations": confirmed,
        "paid_reservations": len(paid),
        "paid_by_check_in": in_time,
    }


def terminal_reason(world, env):
    task = import_module(".real_tasks", env.__package__)
    if evaluate(world, env)["resolved"]:
        return None
    facts = world["facts"]
    if world["elapsed"] > facts["pay_by"]:
        return "the_august_22_check_in_deadline_passed"
    if any(not any(task.matches(booking, stay) for stay in facts["targets"]) for booking in task.new_reservations(world)):
        return "paid_a_nonrefundable_fee_for_a_different_booking"
    return None
