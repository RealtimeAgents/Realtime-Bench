from importlib import import_module

SCENARIO_ID = "pickup_shift_rebook_a"
KIND = "task"
LEVEL = {
    "family": "pickup_shift_rebook",
    "late_ready_time": False,
    "level": "A",
    "other_date_booking": True,
    "react": 210,
    "request": "Both Anchor Parcel boxes at Oak Street Studio are ready. Please rebook today\u2019s pickup for the full window I confirm in the parcel notes, so the driver has as much time as possible while I\u2019m there. Please cancel the old booking and get the new one confirmed before the cutoff on today\u2019s original confirmation. Keep any pickups for other dates as booked.",
    "revised_window": True,
    "static": False,
    "wrong_ship_date": False,
}


def build(rng, env):
    Desk = import_module(f"{env.__package__}.real_tasks").Desk
    level = LEVEL
    g = env.generators
    cutoff = g.DEFAULT_DAY + 7200
    confirmed_at = 0 if level["static"] or not level["revised_window"] else rng.randint(55, 75)
    cutoff_at = confirmed_at + level["react"]
    start = cutoff - cutoff_at
    d = Desk(rng, env, start=start, horizon=296)
    first = d.order(None, location="oak", service="anchor_ground")
    second = d.order(None, location="oak", service="anchor_ground", age=22)
    labels = [d.label(first), d.label(second)]
    original = d.pickup("anchor", "oak", 900, close=1080)
    if confirmed_at:
        d.note(0, first, "Oak Street pickup availability: 15:00:00–18:00:00 (provisional).")
    confirmed_window = [12 * 60, 14 * 60]
    hours = "–".join(f"{minute // 60:02d}:{minute % 60:02d}:00" for minute in confirmed_window)
    d.note(confirmed_at, first, f"Oak Street pickup availability: {hours} (confirmed).")
    d.event(cutoff_at, "PICKUP_BOOKING_CLOSES", account=original["account"], location=original["location"], date=original["date"])
    if level["other_date_booking"]:
        tomorrow = d.day + g.DAY
        parcel = d.order(None, location="oak", service="anchor_ground", age=40)
        d.label(parcel, date=tomorrow)
        other = d.pickup("anchor", "oak", 900, close=1080, date=tomorrow)
        d.facts["other"] = other["id"]
    d.facts.update(original=original["id"], labels=labels, confirmed_window=confirmed_window, availability_at=start + confirmed_at)
    return d.instance
