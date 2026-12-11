"""Seeded Wrenfield household, seasonal catalog, and public registration demand."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

# Product time is represented in an offset-free civil clock for this fictional town.
OFFICE_START = 1809939600  # 2027-05-10 09:00:00 on the Wrenfield clock
SEASON_START = date(2027, 6, 14)
DISTRICTS = ("Alderbank", "Driftwood", "Fern Hollow", "Hawthorn", "Millcross")
LOCATIONS = {
    "Alderbank": ("Alderbank Fieldhouse", "Larkspur Pool", "Silverbell Fields"),
    "Driftwood": ("Driftwood Community Hall", "Heron Courts", "Juniper Marina"),
    "Fern Hollow": ("Clover Arts Center", "Fern Hollow Park", "Mossbank Pool"),
    "Hawthorn": ("Hawthorn Gym", "Willowstep Green", "Quarry Recreation Center"),
    "Millcross": ("Millcross Pavilion", "Ashbrook Aquatic Center", "Bracken Links"),
}
SWIM_SITES = ("Larkspur Pool", "Kiteglass Pool", "Mossbank Pool", "Hawthorn Swim Center", "Ashbrook Aquatic Center")
TENNIS_SITES = ("Mallow Courts", "Heron Courts", "Fern Hollow Courts", "Willowstep Courts", "Millcross Courts")
GYM_SITES = ("Alderbank Fieldhouse", "Driftwood Community Hall", "Fern Hollow Rec Center", "Hawthorn Gym", "Millcross Pavilion")
GOLF_SITES = ("Alderbank Practice Green", "Duneward Golf Center", "Fern Hollow Short Course", "Hazel Tee Grounds", "Bracken Links")

# Each entry is name stems, typical age bounds, resident fees in dollars, and area.
PROGRAMS = {
    "Camp": (
        (
            "Creek Explorers Camp",
            "Pond & Pine Day Camp",
            "Trailmakers Camp",
            "Forest Sprouts Camp",
            "Ropes and Routes Camp",
            "Summer Discovery Camp",
            "Wrenfield Adventure Camp",
        ),
        (6, 12),
        (85, 105, 125, 160, 195),
        "Camps and Clinics",
    ),
    "Swim": (
        ("Otter Swim", "First Strokes", "Water Ready", "Seal Swim Skills", "Swim Foundations", "Stroke Workshop"),
        (5, 11),
        (38, 48, 55, 64, 75),
        "Aquatics",
    ),
    "Gymnastics": (
        ("Beginner Tumbling", "Gym Basics", "Flight and Balance", "Cartwheel Clinic", "Junior Apparatus", "Movement Lab"),
        (5, 12),
        (42, 54, 60, 72),
        "Gymnastics",
    ),
    "Tennis": (
        ("Creekside Tennis", "First Serve", "Red Ball Tennis", "Rally Clinic", "Junior Matchplay"),
        (6, 14),
        (32, 45, 55, 70),
        "Tennis",
    ),
    "Basketball": (
        ("Saturday Hoops", "Half Court Skills", "Rim Runners", "First Basket"),
        (6, 14),
        (20, 36, 48, 52),
        "ABC Developmental Programs",
    ),
    "Fine Arts": (
        ("Printmaking Studio", "Clay & Color", "Mural Makers", "Sketchbook Club", "Hands in Clay"),
        (7, 14),
        (30, 44, 58, 96),
        "Camps and Clinics",
    ),
    "Environmental Ed": (
        ("Birding the Greenway", "Pond Study", "Night Hike", "Watershed Walk", "Backyard Habitat"),
        (6, 15),
        (0, 12, 18, 25),
        "Camps and Clinics",
    ),
    "Fitness": (("Balance and Mobility", "Walking Club", "Circuit Basics", "Gentle Strength"), (18, 120), (0, 15, 28, 42), "Adult Sports"),
    "Golf Camps and Programs": (
        ("Junior Golf School", "Short Game", "First Tee Clinic", "Nine Hole Skills"),
        (8, 16),
        (45, 65, 105, 139),
        "Golf",
    ),
    "Ice Sports": (("Winter Skills", "Ice Basics", "Off-Ice Conditioning"), (6, 14), (37, 54, 68), "Winter Sports"),
    "Martial Arts": (
        ("Junior Movement & Balance", "Beginner Forms", "Family Movement"),
        (7, 17),
        (40, 55, 75),
        "ABC Developmental Programs",
    ),
    "Racquet Sports": (("Family Badminton", "Pickleball Basics", "Doubles Skills"), (10, 120), (0, 18, 28, 46), "Adult Sports"),
    "Soccer": (
        ("First Touch Soccer", "Small-Sided Soccer", "Junior Footwork", "Goalkeepers Clinic"),
        (5, 15),
        (28, 35, 48, 60),
        "ABC Developmental Programs",
    ),
    "Volleyball": (("Net Play", "Set and Serve", "Junior Volleyball"), (9, 16), (35, 44, 62), "Winter Sports"),
}

TYPE_COUNTS = {
    "Camp": 28,
    "Swim": 20,
    "Gymnastics": 12,
    "Tennis": 10,
    "Basketball": 9,
    "Fine Arts": 10,
    "Environmental Ed": 8,
    "Fitness": 8,
    "Golf Camps and Programs": 6,
    "Ice Sports": 3,
    "Martial Arts": 3,
    "Racquet Sports": 4,
    "Soccer": 7,
    "Volleyball": 4,
}
TYPES = tuple(TYPE_COUNTS)
TYPE_OPTIONS = (
    "Basketball",
    "Fine Arts",
    "Camp",
    "Environmental Ed",
    "Fitness",
    "Golf Camps and Programs",
    "Gymnastics",
    "Ice Sports",
    "Martial Arts",
    "Racquet Sports",
    "Soccer",
    "Swim",
    "Tennis",
    "Volleyball",
)
AREAS = (
    "Youth Sports",
    "Adult Sports",
    "Golf",
    "ABC Developmental Programs",
    "Winter Sports",
    "Tennis",
    "Gymnastics",
    "Aquatics",
    "Camps and Clinics",
)
REFERRALS = (
    "Parks & Recreation Website",
    "Email Newsletter",
    "School Flyer",
    "Friends or Family",
    "Social Media",
    "Program Guide",
    "Other",
)
WAIVER = (
    "I give permission for the participant named above to take part in this Wrenfield Parks & "
    "Recreation program. I understand that physical activity involves a risk of injury and agree "
    "to follow staff instructions and the safety rules for the facility.",
    "I authorize staff to seek emergency care for the participant if I cannot be reached. I have "
    "reviewed the activity information and have shared any relevant care needs with program staff.",
    "Signature of participant or parent / legal guardian: ____________________________________",
)
HOURS = (
    ("M, Tu, W, Th, F", "09:00", "15:00"),
    ("M, Tu, W, Th, F", "08:30", "12:30"),
    ("M, Tu, W, Th, F", "13:00", "16:00"),
    ("M, W", "16:30", "17:15"),
    ("Tu, Th", "17:15", "18:00"),
    ("W", "18:30", "19:15"),
    ("Sa", "09:00", "09:45"),
    ("Sa", "10:15", "11:00"),
    ("Su", "14:00", "15:00"),
)
PARISH_NAMES = (
    "Ellery",
    "Venn",
    "Corwin",
    "Orlen",
    "Rookwell",
    "Fennick",
    "Briarley",
    "Hartrow",
    "Isher",
    "Kestle",
    "Ormondell",
    "Varela",
    "Ewer",
    "Aveling",
)
CARERS = ("Nadia", "Mara", "Caleb", "Rowan", "Saira", "Elise", "Jordan", "Imani", "Mateo", "Dara", "Amina", "Ansel", "Mei", "Tariq", "Kim")
CHILDREN = {
    "Female": ("Ada", "Imogen", "Poppy", "Elin", "Nora", "Mina", "Inez", "Maeve", "Calla", "Rhea", "Lina", "Sofie"),
    "Male": ("Theo", "Callum", "Jules", "Leon", "Felix", "Ivo", "Nico", "Ari", "Emil", "Eli", "Milo", "Rafi"),
}
STREETS = ("Wren Alder Lane", "Cattail Court", "Brooklark Drive", "Aster Row", "Windfern Way", "Quillwood Place")


def clock_start(rng) -> int:
    """Default office window, between 09:00 and 09:02:30."""
    return OFFICE_START + rng.randint(0, 150)


def make_household(rng) -> dict:
    surname = rng.choice(PARISH_NAMES)
    number = rng.randint(15000, 89000)
    adult = f"{rng.choice(CARERS)} {surname}"
    members = [{"id": f"{number}-1", "name": adult, "age": rng.randint(30, 47), "gender": rng.choice(("Female", "Male"))}]
    for idx, age in enumerate((rng.randint(6, 8), rng.randint(9, 12)), 2):
        gender = rng.choice(("Female", "Male"))
        first = rng.choice([name for name in CHILDREN[gender] if f"{name} {surname}" != members[-1]["name"]])
        members.append({"id": f"{number}-{idx}", "name": f"{first} {surname}", "age": age, "gender": gender})
    return {
        "id": str(number),
        "name": surname,
        "resident": rng.random() < 0.87,
        "members": members,
        "billing": {
            "name": adult,
            "street": f"{rng.randint(12, 398)} {rng.choice(STREETS)}",
            "city": "Wrenfield",
            "state": "OR",
            "postal": rng.choice(("97015", "97023", "97028", "97049")),
        },
    }


def _gear_notes(type_: str, district: str) -> list[str]:
    if type_ == "Camp":
        return [
            f"Summer day camp in {district}. Check the week and drop-off site before registering.",
            "Pack lunch, a refillable water bottle, and shoes for outdoor activities.",
        ]
    if type_ == "Swim":
        return [
            f"Small-group lessons in {district}. Check the age range and class time.",
            "Bring a towel and arrive at the pool desk ten minutes before the first class.",
        ]
    if type_ in ("Gymnastics", "Martial Arts", "Fitness"):
        return [
            f"Instruction in {district}. Check the section for class days and level.",
            "Wear comfortable clothes and bring a water bottle. Please remove jewelry before class.",
        ]
    if type_ in ("Fine Arts", "Environmental Ed"):
        return [
            f"Meet the instructor at the listed {district} location.",
            "Shared supplies are provided. Participants should dress for the activity.",
        ]
    return [
        f"Practice and instruction in {district}. Check that the site and age group match your plans.",
        "Bring a water bottle. Program staff will review equipment on the first day.",
    ]


def _section(rng, activity, offset, district, start, ages, fill_time, changes):
    type_ = activity["type"]
    fee = 100 * rng.choice(PROGRAMS[type_][2])
    weekly_roll = rng.random() if type_ in ("Camp", "Golf Camps and Programs") else 1
    weekly = type_ == "Camp" or weekly_roll < 0.88
    start_day = start + timedelta(days=7 * offset if weekly else 0)
    days, from_time, to_time = HOURS[rng.randrange(0, 3) if weekly else rng.randrange(3, len(HOURS))]
    if not weekly:
        first_weekday = {"M, W": 0, "Tu, Th": 1, "W": 2, "Sa": 5, "Su": 6}[days]
        start_day += timedelta(days=(first_weekday - start_day.weekday()) % 7)
    end_day = start_day + timedelta(days=4 if weekly else rng.choice((0, 21, 21, 35, 42)))
    capacity = rng.choice((12, 18, 20, 24, 24, 30, 36, 40) if weekly else (6, 8, 10, 12, 12, 16, 20))
    wait_limit = rng.choice((3, 4, 5, 6, 8, 10))
    roll = rng.random()
    in_seats = capacity if roll < 0.32 else max(0, capacity - rng.randint(1, capacity))
    waiters = rng.randint(0, max(0, wait_limit - 1)) if roll < 0.32 else 0
    if roll < 0.08:
        waiters = wait_limit
    if changes.get("registration") == "Not Open":
        in_seats, waiters = 0, 0
    capacity = changes.get("capacity", capacity)
    wait_limit = changes.get("waitlist_capacity", wait_limit)
    if type(capacity) is not int or not 1 <= capacity <= 200 or type(wait_limit) is not int or not 0 <= wait_limit <= 100:
        raise ValueError("section capacity or waitlist capacity is out of range")
    registered = changes.get("registered", [])
    if not isinstance(registered, list) or len(registered) > capacity:
        raise ValueError("invalid seeded enrollment list")
    in_seats = min(in_seats, capacity - len(registered))
    waiters = min(waiters, wait_limit)
    section_id = f"{activity['id']}-{offset + 1}"
    label = f"Week {offset + 1}" if weekly else ("Morning" if from_time < "12:00" else "Afternoon" if from_time < "17:00" else "Evening")
    if days in ("Sa", "Su"):
        label = "Saturday" if days == "Sa" else "Sunday"
    location = rng.choice(LOCATIONS[district])
    venue_types = {"Swim": SWIM_SITES, "Tennis": TENNIS_SITES, "Gymnastics": GYM_SITES, "Golf Camps and Programs": GOLF_SITES}
    if type_ in venue_types:
        location = venue_types[type_][DISTRICTS.index(district)]
    return {
        "id": section_id,
        "activity_id": activity["id"],
        "name": f"{label} · {activity['name']}",
        "days": days,
        "start_date": start_day.isoformat(),
        "end_date": end_day.isoformat(),
        "start_time": from_time,
        "end_time": to_time,
        "location": location,
        "min_age": ages[0],
        "max_age": ages[1],
        "gender": "Any Gender",
        "resident_fee": fee,
        "nonresident_fee": fee + 100 * rng.choice((10, 15, 20, 25, 30)) if fee else 0,
        "capacity": capacity,
        "external_enrolled": in_seats,
        "waitlist_capacity": wait_limit,
        "queue": [
            {"member_id": None, "external_id": f"{section_id}/w{idx + 1}", "joined_at": fill_time - (waiters - idx) * 7}
            for idx in range(waiters)
        ],
        "registered": [],
        "registration": "Open",
        "opens_at": None,
        "closes_at": None,
        "updated_at": fill_time,
        **changes,
    }


def make_activity(
    rng,
    *,
    number=None,
    name=None,
    type="Camp",
    district=None,
    sections=2,
    min_age=None,
    max_age=None,
    questions=None,
    waiver=None,
    notes=None,
    as_of=OFFICE_START,
):
    """Create a bundle from a section count (1–4) or a list of section overrides."""
    if type not in PROGRAMS:
        raise ValueError(f"unknown program type {type}")
    names, age_range, _fees, area = PROGRAMS[type]
    district = district or rng.choice(DISTRICTS)
    if district not in DISTRICTS:
        raise ValueError(f"unknown district {district}")
    number = rng.randint(550000, 889999) if number is None else number
    ranges = (age_range[0] if min_age is None else min_age, age_range[1] if max_age is None else max_age)
    if isinstance(sections, list):
        overrides = sections
    elif isinstance(sections, int) and not isinstance(sections, bool):
        overrides = [{} for _ in range(sections)]
    else:
        raise ValueError("sections must be a count or list of overrides")
    if not 1 <= len(overrides) <= 4 or any(not isinstance(changes, dict) for changes in overrides):
        raise ValueError("an activity must have one to four sections")
    activity = {
        "id": str(number),
        "name": name or f"{rng.choice(names)} – {district}",
        "type": type,
        "areas": [area, "Youth Sports"] if area not in ("Adult Sports", "Golf") else [area],
        "notes": list(_gear_notes(type, district) if notes is None else notes),
        "questions": type not in ("Fitness", "Racquet Sports", "Environmental Ed") if questions is None else questions,
        "waiver": list(WAIVER if type != "Fine Arts" else ()) if waiver is None else list(waiver),
        "created_at": as_of - rng.randint(42, 120) * 86400,
        "updated_at": as_of - rng.randint(1, 39) * 86400,
    }
    start = SEASON_START + timedelta(weeks=rng.choice((0, 0, 1, 2, 3, 4, 5, 6)))
    records = [
        _section(rng, activity, offset, district, start, ranges, as_of - rng.randint(180, 14400), changes)
        for offset, changes in enumerate(overrides)
    ]
    return {"activity": activity, "sections": records}


def seasonal_catalog(rng, as_of):
    """Uneven mix of activity types, session schedules, dates and capacities."""
    output = []
    number = rng.randrange(401060, 415010, 10)
    for type_, count in TYPE_COUNTS.items():
        names = PROGRAMS[type_][0]
        choices = [(name, district) for district in DISTRICTS for name in names]
        for index, (name, district) in enumerate(rng.sample(choices, count)):
            default_ages = PROGRAMS[type_][1]
            min_age, max_age = default_ages
            number += rng.randint(1, 5)
            if min_age < 18 and max_age <= 17 and index % 3 != 0:
                min_age += rng.choice((-1, 0, 1, 2))
                max_age = max(min_age + 2, max_age + rng.choice((-3, -1, 0, 1, 2)))
            if type_ in ("Camp", "Swim"):
                section_count = rng.choice((2, 2, 3, 3, 4))
            else:
                section_count = rng.choice((1, 1, 2, 2, 2, 3))
            gender = rng.choice(("Female", "Male")) if type_ in ("Basketball", "Soccer") and index % 4 == 3 else "Any Gender"
            output.append(
                make_activity(
                    rng,
                    number=number,
                    name=f"{name} – {district}",
                    type=type_,
                    district=district,
                    min_age=min_age,
                    max_age=max_age,
                    as_of=as_of,
                    sections=[{"gender": gender} for _ in range(section_count)],
                )
            )
    # Busy but familiar types appear early without sorting by changing status.
    head = output[:8]
    rng.shuffle(output)
    head_ids = {bundle["activity"]["id"] for bundle in head}
    return head + [bundle for bundle in output if bundle["activity"]["id"] not in head_ids]


def old_balances(rng, as_of):
    labels = (
        "Spring program installment",
        "Community center class fee",
        "Youth sports installment",
        "Prior session transfer balance",
        "Spring lesson fee",
    )
    return [
        {
            "id": f"B-{rng.randrange(52000, 80000) + i * 30000}",
            "name": name,
            "amount": 100 * rng.choice((12, 20, 30, 48, 55, 72, 125, 180)),
            "created_at": as_of - rng.randint(7, 130) * 86400,
            "status": "Outstanding",
            "section_id": None,
            "member_id": None,
        }
        for i, name in enumerate(rng.sample(labels, rng.choices((0, 1, 2, 3), (18, 50, 24, 8))[0]))
    ]


def prior_seasons(rng, household, as_of):
    """Keep a ledger of legitimate old receipts tied to private, retired program offerings."""
    archived = {}
    receipts = []
    roster = [member for member in household["members"] if member["age"] >= 7] or household["members"]
    # Summer bursts and quieter months, with several multi-member transactions.
    for index in range(rng.randint(28, 35)):
        years = 1 + index // 15
        day_offset = rng.randint(305, 380) if index % 4 != 0 else rng.randint(100, 280)
        transacted = as_of - (day_offset + (years - 1) * 365) * 86400 + rng.randint(0, 7) * 3600
        lines: list[dict[str, Any]] = []
        for line_index in range(1 + (index % 6 == 1)):
            person = rng.choice(roster)
            adult = person["id"] == household["members"][0]["id"]
            type_ = rng.choice(("Fitness", "Racquet Sports")) if adult else rng.choice(("Camp", "Camp", "Swim", "Gymnastics", "Fine Arts"))
            program = rng.choice(PROGRAMS[type_][0])
            fee = 100 * rng.choice(PROGRAMS[type_][2])
            status = "Waitlisted" if rng.random() < 0.12 else "Enrolled"
            section_id = f"{200000 + index * 7 + rng.randint(1, 5)}-{line_index + 1}"
            at_age = max(0, person["age"] - years)
            if status == "Waitlisted":
                fee = 0
            archived[section_id] = {
                "id": section_id,
                "name": program,
                "type": type_,
                "status": "Archived",
                "min_age": max(0, at_age - 1),
                "max_age": at_age + 4,
                "at": transacted + rng.randint(10, 70) * 86400,
            }
            lines.append(
                {
                    "section_id": section_id,
                    "section_name": program,
                    "member_id": person["id"],
                    "member_name": person["name"],
                    "status": status,
                    "fee": fee,
                    "position": rng.randint(1, 6) if status == "Waitlisted" else None,
                    "balance_id": None,
                }
            )
        total = sum(line["fee"] for line in lines)
        receipts.append(
            {
                "id": f"WR-{40000 + index * 100 + rng.randint(1, 99)}",
                "at": transacted,
                "method": rng.choice(("Credit Card Web", "Credit Card Web", "eCheck")) if total else "Free transaction",
                "total": total,
                "lines": lines,
            }
        )
    return archived, sorted(receipts, key=lambda item: (item["at"], item["id"]), reverse=True)


def demand_schedule(rng, sections, horizon):
    """Return seed-drawn competing registrations at registration-morning pace."""
    if horizon < 1 or not sections:
        return []
    candidates = [record for record in sections if record["registration"] == "Open" and record["waitlist_capacity"]]
    if not candidates:
        return []
    chosen = rng.sample(candidates, min(len(candidates), rng.randint(13, 24)))
    times = rng.sample(range(22, 270), len(chosen) + len(chosen) // 2)
    hot = rng.choice((75, 110, 165, 190))
    schedule = []
    for index, (record, drawn) in enumerate(zip(chosen + chosen[: len(chosen) // 2], times, strict=True)):
        # Draws land in two irregular bursts and the quieter gap between them.
        at = max(22, min(280, (hot + (drawn % 79) - 39) if index % 3 else drawn))
        if at > horizon:
            continue
        schedule.append((float(at) + (index + 1) / 100, record["id"], rng.choices((1, 2, 3, 4, 6), (40, 29, 18, 9, 4))[0]))
    return schedule
