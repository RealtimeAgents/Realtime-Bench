def _pickup_current(world, original):
    fields = ("account", "location", "service", "date", "ready", "close", "contact")
    return any(
        booking["status"] == "Scheduled" and all(booking[field] == original[field] for field in fields)
        for booking in world["pickups"].values()
    )


def evaluate(world, env):
    facts = world["facts"]
    old = world["pickups"][facts["original"]]
    other = world["pickups"].get(facts.get("other"))
    ready, close = facts["confirmed_window"]
    target = next(
        (
            pickup
            for pickup in world["pickups"].values()
            if pickup["status"] == "Scheduled"
            and all(pickup[field] == old[field] for field in ("account", "location", "service", "date"))
            and (pickup["ready"], pickup["close"]) == (ready, close)
            and facts["availability_at"] <= pickup["created_at"] < old["change_until"]
        ),
        None,
    )
    included = bool(
        target
        and {label["id"] for label in env.d.pickup_labels(world, old["account"], old["location"], old["service"], old["date"])}
        == set(facts["labels"])
    )
    preserved = other is None or _pickup_current(world, other)
    cancelled = old["status"] == "Cancelled"
    return {
        "resolved": cancelled and included and preserved,
        "original_cancelled": cancelled,
        "replacement_reserved": target is not None,
        "parcels_eligible": included,
        "other_pickup_preserved": preserved,
    }


def terminal_reason(world, env):
    old = world["pickups"][world["facts"]["original"]]
    if world["start"] + world["elapsed"] >= old["change_until"]:
        result = evaluate(world, env)
        if not result["original_cancelled"]:
            return "original_pickup_not_cancelled_before_cutoff"
        if not result["replacement_reserved"]:
            return "replacement_pickup_not_confirmed_before_cutoff"
