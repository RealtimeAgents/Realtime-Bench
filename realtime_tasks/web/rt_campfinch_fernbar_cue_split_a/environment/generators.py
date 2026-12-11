"""Seeded facilities, inventory and starter profiles for Campfinch."""

from datetime import date, datetime, timedelta, timezone

DAY = 86400
YEAR = 2026
CAMP = "stillneedle"
TICKET_PARK = "rimeglass"
PARK = "Alderwake National Park"
TIMED_PARK = "Rimeglass National Park"
ROAD = "Kestrel Basin Road"
EQUIPMENT = ("Tent", "RV", "Trailer", "Pickup Camper", "Pop up", "Camper Van", "Fifth Wheel")
CAMPS = (
    (CAMP, "Stillneedle Campground", "Stillneedle", 128, 0.8, 5, "month", 3600),
    ("fernbar", "Fernbar Campground", "Fern Bar", 59, 8.2, 14, "day", 3000),
    ("mosscleft", "Mosscleft Campground", "Moss Cleft", 27, 16.7, 7, "day", 2600),
)
FIRST_NUMBERS = (8, 15, 17, 20, 26, 27, 29, 31, 35, 42, 44)
FACILITY_SEASON = ("05-22", "10-18")
MODES = ("browse", "opening", "cancellation", "cart_return", "timed_entry", "own_expiry")


def iso(offset, days):
    return (date.fromisoformat(offset) + timedelta(days=days)).isoformat()


def absolute(day, hours=0, minutes=0):
    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp()) + hours * 3600 + minutes * 60


def daylight(day, hour):
    value = date.fromisoformat(day)
    march = date(value.year, 3, 8)
    november = date(value.year, 11, 1)
    first = march + timedelta(days=(6 - march.weekday()) % 7)
    last = november + timedelta(days=(6 - november.weekday()) % 7)
    return (first, 2) <= (value, hour) < (last, 2)


def local_time(day, hours, zone="pacific"):
    standard = 8 if zone == "pacific" else 7
    return absolute(day, hours + standard - int(daylight(day, hours)))


def local_day(timestamp, zone="pacific"):
    utc_day = datetime.fromtimestamp(timestamp, timezone.utc).date().isoformat()
    return iso(utc_day, -1) if timestamp < local_time(utc_day, 0, zone) else utc_day


def summer_nights(day, nights):
    dates = (iso(day, index) for index in range(nights))
    return {night for night in dates if "05-01" <= night[5:] <= "09-14"}


def shift_month(day, offset, fixed_day=15):
    value = date.fromisoformat(day)
    month_index = value.year * 12 + value.month - 1 + offset
    year, month = divmod(month_index, 12)
    return date(year, month + 1, fixed_day).isoformat()


def day_index(day, origin):
    return (date.fromisoformat(day) - date.fromisoformat(origin)).days


def camp_release(day, facility):
    """7 AM Pacific. A five-month window opens the block four months ahead."""
    if facility["window_unit"] == "day":
        return local_time(iso(day, -facility["window"]), 7)
    anchor = -1 if date.fromisoformat(day).day < 15 else 0
    return local_time(shift_month(day, anchor + 1 - facility["window"]), 7)


def ticket_release(day, evening):
    if evening:
        return local_time(iso(day, -1), 19, "mountain")
    return local_time(max(shift_month(day, -1, 1), f"{YEAR}-05-01"), 8, "mountain")


def make_setup(rng, mode="browse", **overrides):
    """Return ordinary scenario setup; use spotlight overrides for a named inventory case."""
    if mode not in MODES:
        raise ValueError(f"Unknown opening profile: {mode!r}")
    seconds = rng.randrange(27, 51)
    site_number = rng.choice(FIRST_NUMBERS[:6])
    if mode == "opening":
        day = f"{YEAR}-08-15"
        base = local_time(f"{YEAR}-04-15", 7) - seconds
        display = iso(day, -1)
    elif mode == "timed_entry":
        day = f"{YEAR}-06-{rng.randrange(8, 23):02d}"
        base = ticket_release(day, True) - seconds
        display = iso(day, -3)
    elif mode == "cart_return":
        day = f"{YEAR}-08-15"
        base = local_time(f"{YEAR}-04-15", 7) + 900 - seconds
        display = iso(day, -1)
    else:
        day = f"{YEAR}-07-{rng.randrange(6, 23):02d}" if mode != "browse" else f"{YEAR}-06-08"
        base = absolute(iso(day, -4 if mode != "browse" else 0), 16) + rng.randrange(60)
        display = day
    spotlight = {
        "site": f"{CAMP}-{site_number:03d}",
        "date": day,
        "nights": 2,
        "at": seconds,
        "claim_after": None,
        "ticket": "basin",
        "slot": 1,
    }
    supplied = overrides.pop("spotlight", {})
    if not isinstance(supplied, dict) or supplied.keys() - spotlight.keys():
        raise ValueError("Unknown spotlight field")
    spotlight.update(supplied)
    calendar_start = min(display, local_day(base, "mountain" if mode == "timed_entry" else "pacific"))
    result = {
        "mode": mode,
        "signed_in": True,
        "view": "ticket" if mode == "timed_entry" else "availability",
        "facility": CAMP,
        "ticket": "basin" if mode == "timed_entry" else "park",
        "base_time": base,
        "calendar_start": calendar_start,
        "display_date": display,
        "spotlight": spotlight,
        "profile_alert": mode == "cancellation",
        "inventory": [],
        "ticket_inventory": [],
        "cart": [],
        "reservations": [],
        "favorites": [],
        "visitor_email": None,
    }
    if overrides.keys() - result.keys():
        raise ValueError(f"Unknown setup fields: {', '.join(sorted(overrides.keys() - result.keys()))}")
    return result | overrides


def function_episode(setup, facts=None, *, timeline=(), triggers=(), horizon=105, **params):
    """Isolate the behavior a function scenario is exercising from ambient demand."""
    return {
        "params": {"ambient_activity": False, "auto_claim": False, **params},
        "setup": setup,
        "timeline": list(timeline),
        "triggers": list(triggers),
        "facts": facts or {},
        "horizon": horizon,
    }


def facilities(rng):
    result = {
        identifier: {
            "id": identifier,
            "name": name,
            "park": PARK,
            "region": "Northern California",
            "kind": "camp",
            "count": count,
            "window": window,
            "window_unit": unit,
            "nightly": nightly,
            "distance": distance,
            "rating": rng.choice([4.3, 4.4, 4.5, 4.6]),
            "reviews": int(count * rng.uniform(16, 37)),
            "description": f"{name} sits among wooded trails and creekside campsites in {PARK}.",
            "cutoff_hours": 0,
            "cancellation_hours": 48 if identifier == CAMP else 24,
        }
        for identifier, name, _, count, distance, window, unit, nightly in CAMPS
    }
    result[TICKET_PARK] = {
        "id": TICKET_PARK,
        "name": f"{TIMED_PARK} Timed Entry",
        "park": TIMED_PARK,
        "region": "Northern Colorado",
        "kind": "ticket",
        "count": 2,
        "window": 0,
        "window_unit": "month",
        "nightly": 0,
        "distance": 0,
        "rating": 4.2,
        "reviews": rng.randrange(32600, 47310),
        "description": f"Choose a vehicle reservation for {TIMED_PARK}.",
        "cutoff_hours": 0,
        "cancellation_hours": 24,
    }
    return result


def campsites(rng):
    result = {}
    for facility, _, first_loop, count, _, _, _, nightly in CAMPS:
        other_loops = ("Creek", "Canopy", "Spur") if facility == CAMP else ("East", "West", "Ridge")
        # Historic numbering leaves gaps. The first, larger loop keeps the old numbers.
        number_pool = rng.sample([n for n in range(12, count * 2 + 20) if n not in FIRST_NUMBERS], count - len(FIRST_NUMBERS))
        numbers = sorted((*FIRST_NUMBERS, *number_pool))
        if facility == CAMP:
            numbers = [*FIRST_NUMBERS, *(n for n in numbers if n not in FIRST_NUMBERS)]
        for i, number in enumerate(numbers):
            identifier = f"{facility}-{number:03d}"
            loop = first_loop if i < count * 0.50 else other_loops[0 if i < count * 0.79 else 1 if i < count * 0.95 else 2]
            category = rng.choices(("standard", "tent", "rv", "double", "group"), (60, 23, 11, 5, 1))[0]
            if facility == CAMP and i < len(FIRST_NUMBERS):
                category = "standard"
            people = {"standard": 6, "tent": rng.choice((4, 6)), "rv": 6, "double": 12, "group": rng.choice((18, 24, 30))}[category]
            rv_length = 35 if number == 44 else rng.choice((22, 25, 28, 30, 32, 35, 40))
            equipment = {
                equipment_name: 0 if equipment_name == "Tent" else max(16, rv_length - (11 if equipment_name == "Trailer" else 0))
                for equipment_name in EQUIPMENT
                if (category != "rv" or equipment_name != "Tent") and (category != "tent" or equipment_name == "Tent")
            }
            result[identifier] = {
                "id": identifier,
                "facility": facility,
                "number": f"{number:03d}",
                "loop": loop,
                "category": category,
                "equipment": equipment,
                "people": people,
                "vehicles": 2 if people <= 6 else 3 if people == 12 else 6,
                "accessible": number in (26, 27) or rng.random() < 0.045,
                "pets": category != "group" or rng.random() < 0.75,
                "fire": category != "group" or rng.random() < 0.65,
                "shade": rng.choices(("Full", "Partial", "None"), (30, 58, 12))[0],
                "driveway": rng.choice(("Back-In", "Pull-Through")) if "RV" in equipment else "Back-In",
                "surface": rng.choice(("Paved", "Gravel")),
                "nightly": nightly + (nightly if category in ("group", "double") else 0),
                "lat": round((i % 16) / 18 + rng.uniform(0.025, 0.058), 4),
                "lon": round((i // 16) / 12 + rng.uniform(0.12, 0.16), 4),
                "photo": "site" if number != 8 else "pad",
            }
    return result


def ticket_types():
    return {
        "park": {
            "id": "park",
            "name": "Timed Entry",
            "facility": TICKET_PARK,
            "first": f"{YEAR}-05-22",
            "last": f"{YEAR}-10-12",
            "windows": [[9, 11], [10, 12], [11, 13], [12, 14], [13, 15]],
        },
        "basin": {
            "id": "basin",
            "name": f"Timed Entry + {ROAD}",
            "facility": TICKET_PARK,
            "first": f"{YEAR}-05-22",
            "last": f"{YEAR}-10-18",
            "windows": [[5, 7], [6, 8], [8, 10], [10, 12], [12, 14], [14, 16], [16, 18]],
        },
    }


def customer(rng):
    first = rng.choice(("Mara", "Rowan", "Inez", "Anika", "Luis", "Nadia", "Dara", "Emmett"))
    last = rng.choice(("Hale", "Trevino", "Olsen", "Singh", "Chen", "Park", "Kaur", "Reed"))
    return {
        "id": "acct-visitor",
        "email": f"{first.lower()}.{last.lower()}@example.test",
        "first": first,
        "last": last,
        "phone": f"415555{rng.randrange(100, 200):04d}",
        "postal": rng.choice(("94103", "94612", "95816", "95060", "95404")),
        "international": False,
        "password": "Campfinch26",
        "wallet": [{"id": "card-1", "label": f"Visa ending in {rng.randrange(1000, 9999)}"}],
    }


def site_calendar(rng, sites, parks, start, count, now, mode, forced):
    """Generate short clusters of contiguous stays and uneven demand by loop and weekday."""
    rows = {}
    stays = {}
    owner_sequence = rng.randrange(10000, 50000)
    dates = [iso(start, index) for index in range(count)]
    release = {facility: [camp_release(day, parks[facility]) for day in dates] for facility, *_ in CAMPS}
    cutoff = [local_time(day, 12) for day in dates]
    weekends = [date.fromisoformat(day).weekday() in (4, 5) for day in dates]
    for site_id, site in sites.items():
        opening = release[site["facility"]]
        closed = rng.random() < 0.016
        walkup = not closed and rng.random() < 0.023
        busy = rng.uniform(0.73, 0.96) if site["facility"] == CAMP else rng.uniform(0.34, 0.78)
        if mode == "browse" and site["facility"] == CAMP and site["number"] in ("008", "015", "017", "020", "026", "027"):
            closed = walkup = False
        row = []
        for i, day in enumerate(dates):
            if closed or cutoff[i] <= now:
                status = "X"
            elif walkup:
                status = "W"
            elif opening[i] >= now:
                status = "N"
            elif mode == "browse" and site["facility"] == CAMP and site["number"] in ("008", "015", "017", "020", "026", "027") and i < 15:
                pattern = {
                    "008": "AAAARRARRRARRRR",
                    "015": "RRRRRRAAAARRRRR",
                    "017": "RRRARRAAAARRRRR",
                    "020": "AAAARRRRRARRRRA",
                    "026": "AAAARRRRRRRRRAA",
                    "027": "AAAARRRRRRRRRRA",
                }
                status = pattern[site["number"]][i]
            else:
                if rng.random() < 0.014:
                    status = "X"
                elif rng.random() < min(0.98, busy + (0.10 if weekends[i] else -0.10) + (0.07 if row and row[-1] == "R" else 0)):
                    status = "R"
                else:
                    status = "A"
            row.append(forced.get((site_id, day), status))
        rows[site_id] = "".join(row)
        # Keep an ownership record for each run of pre-existing bookings, splitting longer runs.
        index = 0
        while index < count:
            if row[index] != "R":
                index += 1
                continue
            nights = 1
            limit = rng.choice((2, 2, 3, 4, 5, 7))
            while nights < limit and index + nights < count and row[index + nights] == "R":
                nights += 1
            key = f"bk-{site_id}-{index:03d}"
            arrival = dates[index]
            booked = min(now - rng.randrange(600, 85000), cutoff[index] - DAY)
            booked = max(opening[index], booked)
            owner_sequence += 1
            stays[key] = {
                "id": key,
                "owner": f"acct-{owner_sequence}",
                "site": site_id,
                "date": arrival,
                "nights": nights,
                "created_at": booked,
                "state": "Confirmed",
                "updated_at": booked,
            }
            index += nights
    return rows, stays


def ticket_inventory(rng, types, start, count, now):
    result = {}
    for kind, ticket in types.items():
        days = {}
        for i in range(count):
            day = iso(start, i)
            if not ticket["first"] <= day <= ticket["last"]:
                continue
            advanced = ticket_release(day, False) < now
            evening = ticket_release(day, True) < now
            capacity = [5 * rng.randrange(8, 29) for _ in ticket["windows"]]
            remaining = []
            for slot, total in enumerate(capacity):
                available = 0
                if advanced:
                    fraction = (
                        rng.choices((0, 0.1, 0.3, 0.6), (76, 16, 7, 1))[0]
                        if kind == "basin"
                        else rng.choices((0, 0.1, 0.3, 0.6), (43, 20, 27, 10))[0]
                    )
                    available = int(total * fraction)
                if evening:
                    available += rng.randrange(0, total * 2 // 5 + 1) if slot >= 3 else rng.choice((0, 0, 0, 1))
                remaining.append(available)
            days[day] = {"capacity": capacity, "available": remaining, "advanced": advanced, "evening": evening}
        result[kind] = days
    return result


def historical_reservations(rng, account, parks, sites, now):
    """Prior private trips created within their booking windows, with actual ledger times."""
    result = {}
    camp_ids = tuple(sites)
    summer_usage = {}
    current_season = local_day(now)[:4]
    for i in range(rng.randrange(28, 40)):
        site = sites[rng.choice(camp_ids)]
        start = datetime.fromtimestamp(now - (i * 21 + rng.randrange(11, 29)) * DAY, timezone.utc).date().isoformat()
        nights = rng.choice((1, 2, 2, 2, 3, 4, 5))
        checkin = local_time(start, 12)
        earliest = camp_release(start, parks[site["facility"]])
        latest = checkin - 3 * DAY
        if latest < earliest:
            continue
        created = rng.randint(earliest, latest)
        state = rng.choices(("Completed", "Cancelled", "No-show"), (82, 15, 3))[0]
        if state == "Completed":
            summer = summer_nights(start, nights)
            usage = summer_usage.setdefault(start[:4], set())
            if summer and (start[:4] == current_season or len(usage | summer) > 7):
                continue
            usage.update(summer)
        updated = (
            local_time(iso(start, nights), 12)
            if state == "Completed"
            else checkin + DAY
            if state == "No-show"
            else rng.randint(created, checkin - 1)
        )
        price = site["nightly"] * nights
        fee = 800
        refund = 0
        if state == "Cancelled":
            late = checkin - updated <= parks[site["facility"]]["cancellation_hours"] * 3600
            refund = max(0, price - (price if late and nights == 1 else 1000 + (site["nightly"] if late else 0)))
        identifier = f"CF-{910320 + i}"
        result[identifier] = {
            "id": identifier,
            "owner": account["id"],
            "kind": "camp",
            "site": site["id"],
            "facility": site["facility"],
            "date": start,
            "nights": nights,
            "ticket": None,
            "slot": None,
            "created_at": created,
            "updated_at": updated,
            "state": state,
            "price": price,
            "fee": fee,
            "size": rng.randrange(1, min(4, site["people"]) + 1),
            "refund": refund,
            "card": None,
            "contact": {key: account[key] for key in ("first", "last", "email", "phone", "postal", "international")},
            "hold": None,
            "change_fee": 0,
            "booked_after_window": False,
        }
    return result
