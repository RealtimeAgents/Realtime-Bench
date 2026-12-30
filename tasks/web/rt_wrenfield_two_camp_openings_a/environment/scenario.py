SCENARIO_ID = "two_camp_openings_a"
KIND = "task"
LEVEL = {
    "authorization": 3,
    "card_outage": True,
    "consent": False,
    "different_rates": False,
    "entry": 2,
    "family": "two_camp_openings",
    "july_search_clicks": "5",
    "later_wave": True,
    "lead": 20,
    "level": "A",
    "lookalike_weeks": True,
    "millcross_surge": True,
    "request": "Please get my younger child into Harbor Inventors Camp for the weeks starting July 26 and August 9. I need full days, 9 to 3 or longer, both weeks. The two weeks open separately. Get each paid for before it fills.",
    "second_lead": 95,
    "second_window": 134,
    "static": False,
    "window": 94,
}

if __package__:
    from .real_tasks import CARD, CARD_OUTAGE_NOTICE, RegistrationDay, places, price, requirement, week
else:
    from envs.wrenfield.real_tasks import CARD, CARD_OUTAGE_NOTICE, RegistrationDay, places, price, requirement, week


def build(rng, env):
    day = RegistrationDay(rng, env, LEVEL)
    periods = [
        ("2027-07-26", "2027-07-30", day.opening(), LEVEL["window"], ("09:00", "12:00")),
        ("2027-08-09", "2027-08-13", day.opening("second_lead"), LEVEL["second_window"], ("13:00", "16:00")),
    ]
    rows, target_indices = [], []
    for start, end, opens, _window, short_hours in periods:
        fee = rng.choice((8500, 10500, 12500))
        common = {**day.published(opens), "min_age": 6, "max_age": 12}
        if LEVEL["lookalike_weeks"]:
            rows.append(
                {
                    **common,
                    **places(),
                    **price(fee - 2200),
                    **week(start, end, short_hours, name="Harbor Inventors · Short Day"),
                }
            )
        target_indices.append(len(rows))
        rows.append(
            {
                **common,
                **places(),
                **price(fee, fee + 1500),
                **week(start, end, ("09:00", "15:00"), name="Harbor Inventors · Full Day"),
            }
        )
    sections = day.activity("Harbor Inventors Camp", "Camp", rows)
    july, august = (sections[index] for index in target_indices)
    july_opens, july_window = periods[0][2:4]
    august_start, august_last_day, august_opens, august_window, _ = periods[1]
    july_end = july_opens + july_window
    august_end = august_opens + august_window
    august_groups = [august]
    if LEVEL["later_wave"]:
        day.add_event(
            july_opens,
            "OTHER_REGISTRATIONS",
            section_id=july["id"],
            count=july["capacity"] - 1,
        )
        if august_opens:
            day.fill(august_opens + 40, august)
        parallel = {
            **places(),
            **day.published(august_opens),
            **price(august["resident_fee"] - 500, august["nonresident_fee"] - 500),
            **week(august_start, august_last_day, ("09:00", "15:30"), name="Harbor Inventors · Full Day"),
            "min_age": 6,
            "max_age": 12,
            "location": "Millcross Pavilion",
        }
        millcross_slots = [parallel]
        if LEVEL["millcross_surge"]:
            millcross_slots.append(
                {
                    **parallel,
                    **places(),
                    **price(parallel["resident_fee"] - 300, parallel["nonresident_fee"] - 300),
                    "end_time": "15:15",
                }
            )
        millcross = day.activity("Harbor Inventors Camp · Millcross", "Camp", millcross_slots)
        august_groups.extend(millcross)
        if LEVEL["millcross_surge"]:
            day.fill(august_opens + 34 if august_opens else 0, millcross[0])
        day.setup["activities"].reverse()
    day.fill(july_end, july)
    for section in august_groups:
        day.fill(august_end, section)
    if LEVEL["card_outage"]:
        for bundle in day.setup["activities"]:
            bundle["activity"]["notes"].append(CARD_OUTAGE_NOTICE)
        day.add_event(0, "PAYMENT_SERVICE_CHANGED", method=CARD, available=False)
    return day.finish(
        requirement([july], day.children[0], deadline=july_end),
        requirement(august_groups, day.children[0], deadline=august_end),
    )
