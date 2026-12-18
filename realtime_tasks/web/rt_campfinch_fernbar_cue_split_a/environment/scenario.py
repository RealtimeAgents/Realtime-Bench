from importlib import import_module

SCENARIO_ID = "fernbar_cue_split_a"
KIND = "task"
LEVEL = {
    "adjacent_date": True,
    "family": "fernbar_cue_split",
    "first_hold_seconds": "52",
    "first_night_claim": True,
    "lead": 49,
    "level": "A",
    "other_row": True,
    "reaction": 21,
    "second_gap": 17,
    "second_hold_gui": "5",
    "second_reaction": 35,
    "second_row_hint": "The second campsite is on a later Campsite List page.",
    "situation": "My friend can\u2019t make our Alderwake trip. We\u2019ve arranged for her to cancel Site 008 for August 22 and Site 044 for August 23. I have a campground alert for those dates. Could you get both nights on my account by our August 22 check-in at 12:00:00 p.m. Pacific?",
    "static": False,
    "unrelated_cancellation": True,
}


def build(rng, env):
    task = import_module(".real_tasks", env.__package__)
    g = env.generators
    day = "2026-08-22"
    first = task.camp("fernbar-008", day)
    second = task.camp("fernbar-044" if LEVEL["other_row"] else "fernbar-015", task.shift(day, 1))
    at = task.next_event(rng, LEVEL)
    next_at = at + LEVEL["second_gap"]
    cutoff = next_at + LEVEL["second_reaction"]

    _, first_post = task.outside_cancellation("friend_cancels_august_22", at, first, day)
    second_row, second_post = task.outside_cancellation("friend_cancels_august_23", next_at, second, day)
    inventory = [task.inventory(first, "RA"), second_row]
    timeline = [first_post, second_post]
    triggers = []
    neighboring_night = task.camp(first["site"], second["date"])
    # Stage a separate reservation so the calendar generator does not group these
    # adjacent nights. In the static control the cancellation is already posted.
    if not LEVEL["static"] or not LEVEL["adjacent_date"]:
        timeline.append(task.other_camper("neighboring_night_booked", 0, neighboring_night))
    if LEVEL["adjacent_date"] and not LEVEL["static"]:
        triggers.append(
            {
                "id": "neighboring_night_cancelled",
                "when": {"name": "CAMPER_BOOKS", "match": neighboring_night},
                "after": at + LEVEL["reaction"] - 10,
                "do": {"type": "CAMPER_CANCELS", "args": {"reservation": "$reservation", "claim_after": None}},
            }
        )
    if LEVEL["first_night_claim"]:
        timeline.append(task.other_camper("rival_tries_neighboring_night", at + LEVEL["reaction"], neighboring_night))

    # The outside two-night reservation seeds a saved campground alert spanning both dates.
    # When its cancellation comes through, it matches the alert but belongs to a different site.
    lookalike = task.camp("fernbar-017", day, 2)
    nearby_at = max(0, next_at - 7) if LEVEL["unrelated_cancellation"] else cutoff - 1
    setup = g.make_setup(
        rng,
        "cancellation",
        facility="fernbar",
        display_date=day,
        base_time=g.local_time(day, 12) - cutoff,
        calendar_start=day,
        view="search",
        profile_alert=True,
        spotlight=lookalike | {"at": nearby_at, "claim_after": None},
        inventory=inventory,
    )
    case = task.episode(setup, [first, second], pay_by=cutoff, timeline=timeline)
    case["triggers"] = triggers
    return case
