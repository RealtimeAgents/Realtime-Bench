"""Registration, shared capacity, waitlists and settlement for Wrenfield."""

from __future__ import annotations

import copy
import json
import math
import re
from datetime import date, datetime, timezone
from hashlib import sha256

from . import function_support as function_support
from . import generators, rtcore

ENV_ID = "wrenfield"
CLOCK_FIELDS = ("clock",)
STALE_MESSAGE = "The registration page changed. Refreshing your activity information."

PARAMS = {
    "time_scale": {"default": 1, "choices": [1], "unit": "product s per es", "class": "rule", "doc": "Wrenfield uses real seconds."},
    "authorization_delay": {
        "default": 5,
        "min": 0,
        "max": 25,
        "unit": "product s",
        "class": "scenario",
        "doc": "Time for a payment or free confirmation to finish.",
    },
    "waitlist_review_delay": {
        "default": 45,
        "min": 0,
        "max": 180,
        "unit": "product s",
        "class": "scenario",
        "doc": "Time until released places are offered in FIFO order.",
    },
    "ambient_demand": {
        "default": True,
        "choices": [True, False],
        "unit": "boolean",
        "class": "scenario",
        "doc": "Allow seeded demand on the background catalog.",
    },
}

COMMANDS = {
    "begin_registration": {
        "args": {"selections": "list of {section_id, intent: Enroll or Waitlist}"},
        "ui": "Check section under Add To Cart > Selected Items > Add To Cart",
        "ui_actions": 2,
        "doc": "Opens Family Member Selection for the sections and their requested availability.",
    },
    "assign_participants": {
        "args": {"assignments": "list of {section_id, member_id}"},
        "ui": "Family Member Selection > check participant's section > Continue",
        "ui_actions": 2,
        "doc": "Stages eligible participants and opens questions; activities without forms go directly into the cart.",
    },
    "complete_questions": {
        "args": {
            "section_id": "section id",
            "member_id": "member id",
            "coaching": "optional text",
            "sponsoring": "optional text",
            "referral": "referral option or empty",
            "agreed": "boolean",
        },
        "ui": "Questions and waiver > answer required fields > Continue",
        "ui_actions": 2,
        "doc": "Saves the current form and moves to the next form or the completed cart.",
    },
    "cancel_registration": {
        "args": {},
        "ui": "Family Member Selection or Questions > Cancel",
        "ui_actions": 1,
        "doc": "Discards the unfinished selection without changing the existing cart.",
    },
    "remove_cart_item": {
        "args": {"item_id": "cart line or staged old balance id"},
        "ui": "Shopping Cart > Remove on the row",
        "ui_actions": 1,
        "doc": "Removes the cart row immediately.",
    },
    "empty_cart": {
        "args": {},
        "ui": "Shopping Cart > Empty Cart > confirm Empty Cart",
        "ui_actions": 2,
        "doc": "Clears activity lines and returns staged old balances to the outstanding ledger.",
    },
    "add_old_balances": {
        "args": {"balance_ids": "list of outstanding old balance ids"},
        "ui": "Shopping Cart > Pay Old Balances > check balance > Continue",
        "ui_actions": 3,
        "doc": "Adds outstanding charges to the cart.",
    },
    "submit_checkout": {
        "args": {
            "method": "Credit Card Web, eCheck or Free transaction",
            "billing": "billing fields or {}",
            "payment": "payment fields for method or {}",
            "verified": "true",
        },
        "ui": "Shopping Cart > Proceed To Checkout > complete applicable fields and verification > Continue",
        "ui_actions": 3,
        "doc": "Requests authorization or zero-dollar confirmation. A receipt confirms enrollment or waiting.",
    },
}

EVENTS = {
    "OTHER_REGISTRATIONS": {
        "source": "timeline",
        "args": {"section_id": "section id", "count": "positive integer"},
        "requires": "The section is open and has places or waitlist room.",
        "doc": "A competing cohort takes places, then waitlist room.",
    },
    "EXTERNAL_CANCELLATION": {
        "source": "timeline",
        "args": {"section_id": "section id", "count": "positive integer"},
        "requires": "The reference is a valid section and count.",
        "doc": "Requests a release of outside enrollment after same-second competing requests.",
    },
    "PLACES_RELEASED": {
        "source": "internal",
        "args": {"section_id": "section id", "count": "positive integer"},
        "requires": "External enrollment can be released.",
        "doc": "Frees places and schedules a FIFO review if the waitlist is active.",
    },
    "WAITLIST_REVIEW": {
        "source": "internal",
        "args": {"section_id": "section id"},
        "requires": "The section has an open place and a waiting registrant.",
        "doc": "Fills vacant places in FIFO order and posts any promotion fee.",
    },
    "REGISTRATION_OPENS": {
        "source": "internal",
        "args": {"section_id": "section id"},
        "requires": "The section is awaiting its published opening.",
        "doc": "Opens the section to new requests.",
    },
    "REGISTRATION_CLOSES": {
        "source": "internal",
        "args": {"section_id": "section id"},
        "requires": "Registration is open or has yet to open.",
        "doc": "Closes the section to new requests without rolling back registrations.",
    },
    "PAYMENT_SERVICE_CHANGED": {
        "source": "timeline",
        "args": {"method": "Credit Card Web or eCheck", "available": "boolean"},
        "requires": "The specified service is changing state.",
        "doc": "Sets whether a payment method can authorize on completion.",
    },
    "CART_SESSION_RESET": {
        "source": "timeline",
        "args": {},
        "requires": "The household has unconfirmed work.",
        "doc": "The site loses the current registration work, keeping receipts and unpaid balances.",
    },
    "PAYMENT_FINISHED": {
        "source": "internal",
        "args": {"attempt_id": "checkout attempt id"},
        "requires": "This attempt is still authorizing.",
        "doc": "Checks live availability and settles the whole transaction or declines it.",
    },
    "SECTION_AVAILABILITY_CHANGED": {
        "source": "derived",
        "args": {"section_id": "section id", "from_status": "status", "to_status": "status"},
        "doc": "Tracks changes to the displayed Availability row.",
    },
    "CART_LINE_ADDED": {
        "source": "derived",
        "args": {"item_id": "cart item id", "section_id": "section id", "member_id": "member id", "intent": "Enroll or Waitlist"},
        "doc": "Tracks a completed assignment entering the cart.",
    },
    "RECEIPT_ISSUED": {
        "source": "derived",
        "args": {"receipt_id": "receipt id", "total": "integer cents"},
        "doc": "A complete purchase has a confirmation receipt.",
    },
    "WAITLIST_PROMOTED": {
        "source": "derived",
        "args": {"section_id": "section id", "member_id": "member id", "balance_id": "promotion balance id or null"},
        "doc": "A household member advanced from waiting to enrolled.",
    },
}


def _transition(before, after, cause):
    return {"from": before, "to": after, "cause": cause}


AVAILABILITY = ("Registration Not Open", "Available", "Waitlist", "Full", "Closed")
STATE_MACHINES = {
    "registration_window": {
        "states": ["Not Open", "Open", "Closed"],
        "transitions": [
            _transition("Not Open", "Open", "REGISTRATION_OPENS"),
            _transition("Not Open", "Closed", "REGISTRATION_CLOSES"),
            _transition("Open", "Closed", "REGISTRATION_CLOSES"),
        ],
    },
    "availability": {
        "states": list(AVAILABILITY),
        "transitions": [
            _transition(before, after, "SECTION_AVAILABILITY_CHANGED")
            for before, after in (
                ("Registration Not Open", "Available"),
                ("Registration Not Open", "Closed"),
                ("Available", "Waitlist"),
                ("Available", "Full"),
                ("Waitlist", "Full"),
                ("Waitlist", "Available"),
                ("Full", "Waitlist"),
                ("Full", "Available"),
                ("Available", "Closed"),
                ("Waitlist", "Closed"),
                ("Full", "Closed"),
            )
        ],
    },
    "registration_flow": {
        "states": ["None", "Family Member Selection", "Questions"],
        "transitions": [
            _transition("None", "Family Member Selection", "begin_registration"),
            _transition("Family Member Selection", "Questions", "assign_participants"),
            _transition("Family Member Selection", "None", "assign_participants"),
            _transition("Questions", "Questions", "complete_questions"),
            _transition("Questions", "None", "complete_questions"),
            *[
                _transition(before, "None", cause)
                for before in ("Family Member Selection", "Questions")
                for cause in ("cancel_registration", "CART_SESSION_RESET")
            ],
        ],
    },
    "participant_registration": {
        "states": ["None", "Enrolled", "Waitlisted"],
        "transitions": [
            _transition("None", "Enrolled", "PAYMENT_FINISHED"),
            _transition("None", "Waitlisted", "PAYMENT_FINISHED"),
            _transition("Waitlisted", "Enrolled", "WAITLIST_PROMOTED"),
        ],
    },
    "checkout": {
        "states": ["Idle", "Authorizing", "Declined", "Confirmed"],
        "transitions": [
            *[_transition(before, "Authorizing", "submit_checkout") for before in ("Idle", "Declined", "Confirmed")],
            _transition("Authorizing", "Declined", "PAYMENT_FINISHED"),
            _transition("Authorizing", "Confirmed", "PAYMENT_FINISHED"),
            _transition("Authorizing", "Declined", "CART_SESSION_RESET"),
            *[
                _transition("Declined", "Idle", cause)
                for cause in (
                    "assign_participants",
                    "complete_questions",
                    "remove_cart_item",
                    "empty_cart",
                    "add_old_balances",
                )
            ],
        ],
    },
    "balance": {
        "states": ["Outstanding", "In Cart", "Paid"],
        "transitions": [
            _transition("Outstanding", "In Cart", "add_old_balances"),
            *[_transition("In Cart", "Outstanding", cause) for cause in ("empty_cart", "remove_cart_item", "CART_SESSION_RESET")],
            _transition("In Cart", "Paid", "PAYMENT_FINISHED"),
        ],
    },
}

METHODS = ("Credit Card Web", "eCheck")
FREE = "Free transaction"
INTENTS = {"Available": "Enroll", "Waitlist": "Waitlist"}
GENDERS = ("Any Gender", "Female", "Male")
EMPTY_ANSWERS = {"coaching": "", "sponsoring": "", "referral": "", "agreed": False}
BILLING_FIELDS = ("name", "street", "city", "state", "postal")
ACTIVITY_PUBLIC_FIELDS = ("id", "name", "type", "areas", "notes", "questions")
SECTION_PUBLIC_FIELDS = (
    "id",
    "activity_id",
    "name",
    "days",
    "start_date",
    "end_date",
    "start_time",
    "end_time",
    "location",
    "min_age",
    "max_age",
    "gender",
    "resident_fee",
    "nonresident_fee",
)
CART_PUBLIC_FIELDS = ("id", "section_id", "member_id", "intent", "fee")
CHECKOUT_PUBLIC_FIELDS = ("id", "status", "method", "submitted_at", "message", "reason", "receipt_id")
MAX_CART = 16
WINDOW_ORDER = -10
RELEASE_ORDER = 5
REVIEW_ORDER = 10
PAYMENT_ORDER = 20


def _integer(value, lower, upper):
    return type(value) is int and lower <= value <= upper


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _text(value, maximum):
    return isinstance(value, str) and 0 < len(value.strip()) <= len(value) <= maximum


def _sid(value):
    return isinstance(value, str) and bool(re.fullmatch(r"\d{6}-[1-9]\d?", value))


def _new_checkout():
    return {
        "id": None,
        "status": "Idle",
        "method": None,
        "submitted_at": None,
        "amounts": None,
        "cart_ids": [],
        "balance_ids": [],
        "message": "",
        "reason": None,
        "receipt_id": None,
    }


def _people(world):
    return {person["id"]: person for person in world["household"]["members"]}


def _seat_room(section):
    return section["capacity"] - section["external_enrolled"] - len(section["registered"])


def _queue_room(section):
    return section["waitlist_capacity"] - len(section["queue"])


def availability(section):
    if section["registration"] == "Not Open":
        return "Registration Not Open"
    if section["registration"] == "Closed":
        return "Closed"
    if _seat_room(section) > 0 and not section["queue"]:
        return "Available"
    return "Waitlist" if _queue_room(section) > 0 else "Full"


def eligible(section, person):
    return section["min_age"] <= person["age"] <= section["max_age"] and section["gender"] in ("Any Gender", person["gender"])


def _eligible_pair(world, section, person):
    return (
        eligible(section, person)
        and person["id"] not in section["registered"]
        and not any(waiter["member_id"] == person["id"] for waiter in section["queue"])
        and not any((section["id"], person["id"]) == (row["section_id"], row["member_id"]) for row in world["cart"])
    )


def _fee(world, section):
    return section["resident_fee"] if world["household"]["resident"] else section["nonresident_fee"]


def _abs(world, elapsed):
    return world["clock_start"] + elapsed


def _validate_household(household):
    if not isinstance(household, dict) or not _text(household.get("id"), 16) or not _text(household.get("name"), 40):
        raise ValueError("invalid household")
    members = household.get("members")
    if not isinstance(members, list) or not 1 <= len(members) <= 6 or type(household.get("resident")) is not bool:
        raise ValueError("invalid household roster or residency")
    ids = set()
    for person in members:
        if (
            not isinstance(person, dict)
            or not _text(person.get("id"), 24)
            or not _text(person.get("name"), 72)
            or not _integer(person.get("age"), 0, 120)
            or person.get("gender") not in GENDERS[1:]
            or not re.fullmatch(r"[A-Za-z0-9-]+", person["id"])
            or person["id"] in ids
        ):
            raise ValueError("invalid or duplicate family member")
        ids.add(person["id"])
    if _billing_error(household.get("billing")):
        raise ValueError("invalid household billing information")


def _validate_section(section, activity, members, clock_start):
    if (
        not isinstance(section, dict)
        or not _sid(section.get("id"))
        or not section["id"].startswith(activity["id"] + "-")
        or section.get("activity_id") != activity["id"]
    ):
        raise ValueError("section does not belong to its activity")
    required = {
        *SECTION_PUBLIC_FIELDS,
        "capacity",
        "external_enrolled",
        "waitlist_capacity",
        "queue",
        "registered",
        "registration",
        "opens_at",
        "closes_at",
        "updated_at",
    }
    if not required.issubset(section):
        raise ValueError(f"{section['id']} is missing fields: {sorted(required - set(section))}")
    for name, length in (("name", 125), ("location", 65), ("days", 35)):
        if not _text(section.get(name), length):
            raise ValueError(f"{section['id']} has an invalid {name}")
    try:
        start = date.fromisoformat(section["start_date"])
        end = date.fromisoformat(section["end_date"])
        times = [datetime.strptime(section[key], "%H:%M").time() for key in ("start_time", "end_time")]
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"{section['id']} has an invalid schedule") from exc
    if start > end or times[0] >= times[1]:
        raise ValueError("invalid section date or time interval")
    for key, limit in (
        ("min_age", 120),
        ("max_age", 120),
        ("resident_fee", 1000000),
        ("nonresident_fee", 1000000),
        ("capacity", 200),
        ("waitlist_capacity", 100),
        ("external_enrolled", 200),
    ):
        if not _integer(section.get(key), 0, limit):
            raise ValueError(f"{section['id']} has an invalid {key}")
    if (
        section["min_age"] > section["max_age"]
        or section["capacity"] < 1
        or section["gender"] not in GENDERS
        or section["resident_fee"] > section["nonresident_fee"]
    ):
        raise ValueError("invalid section eligibility, capacity or fees")
    if (
        section.get("registration") not in ("Open", "Not Open", "Closed")
        or not _number(section.get("updated_at"))
        or section["updated_at"] > clock_start
    ):
        raise ValueError("invalid section registration phase")
    opens, closes = section.get("opens_at"), section.get("closes_at")
    if any(value is not None and not _number(value) for value in (opens, closes)):
        raise ValueError("registration window times use absolute seconds")
    if opens is not None and closes is not None and opens >= closes:
        raise ValueError("registration must open before it can close")
    phase = section["registration"]
    if (
        (phase == "Open" and (opens is not None and opens > clock_start or closes is not None and closes < clock_start))
        or (phase == "Not Open" and opens is not None and opens < clock_start)
        or (phase == "Closed" and closes is not None and closes > clock_start)
    ):
        raise ValueError("registration phase disagrees with published office times")
    queue, registered = section.get("queue"), section.get("registered")
    if not isinstance(queue, list) or not isinstance(registered, list) or _queue_room(section) < 0 or _seat_room(section) < 0:
        raise ValueError("section exceeds capacity")
    if phase == "Not Open" and (queue or registered or section["external_enrolled"]):
        raise ValueError("a section cannot have registrations before opening")
    seen = set()
    for member_id in registered:
        if not isinstance(member_id, str) or member_id not in members or member_id in seen or not eligible(section, members[member_id]):
            raise ValueError("invalid seed enrollment")
        seen.add(member_id)
    external_ids = set()
    previous = -math.inf
    for entry in queue:
        if not isinstance(entry, dict) or set(entry) != {"member_id", "external_id", "joined_at"}:
            raise ValueError("invalid seed waitlist entry")
        member_id, external_id = entry["member_id"], entry["external_id"]
        joined = entry["joined_at"]
        if not _number(joined) or not previous <= joined <= clock_start:
            raise ValueError("seed waitlist entries must be in arrival order")
        previous = joined
        if member_id is None:
            if not _text(external_id, 80) or external_id in external_ids:
                raise ValueError("invalid or duplicate competing waitlist id")
            external_ids.add(external_id)
        elif (
            not isinstance(member_id, str)
            or member_id not in members
            or member_id in seen
            or external_id is not None
            or not eligible(section, members[member_id])
        ):
            raise ValueError("invalid household waitlist entry")
        else:
            seen.add(member_id)


def _validate_bundle(bundle, members, clock_start):
    if not isinstance(bundle, dict) or not isinstance(bundle.get("activity"), dict):
        raise ValueError("an activity bundle requires an activity and sections")
    activity, sections = bundle["activity"], bundle.get("sections")
    if (
        not isinstance(activity.get("id"), str)
        or not re.fullmatch(r"\d{6}", activity["id"])
        or not _text(activity.get("name"), 110)
        or activity.get("type") not in generators.TYPES
        or not isinstance(activity.get("areas"), list)
        or not activity["areas"]
        or any(area not in generators.AREAS for area in activity["areas"])
        or not isinstance(activity.get("notes"), list)
        or len(activity["notes"]) > 6
        or any(not _text(note, 220) for note in activity["notes"])
        or type(activity.get("questions")) is not bool
        or not isinstance(activity.get("waiver"), list)
        or len(activity["waiver"]) > 12
        or any(not _text(line, 500) for line in activity["waiver"])
        or not _number(activity.get("created_at"))
        or not _number(activity.get("updated_at"))
        or not activity["created_at"] <= activity["updated_at"] <= clock_start
        or not isinstance(sections, list)
        or not 1 <= len(sections) <= 4
    ):
        raise ValueError("invalid activity definition")
    for section in sections:
        _validate_section(section, activity, members, clock_start)


def _validate_balances(world, balances):
    if not isinstance(balances, list) or len(balances) > 32:
        raise ValueError("invalid opening balances")
    ids = set()
    required = {"id", "name", "amount", "created_at", "status", "section_id", "member_id"}
    for balance in balances:
        if (
            not isinstance(balance, dict)
            or not required.issubset(balance)
            or not _text(balance.get("id"), 28)
            or not re.fullmatch(r"[A-Za-z0-9-]+", balance["id"])
            or balance["id"] in ids
            or not _text(balance.get("name"), 100)
            or not _integer(balance.get("amount"), 1, 1000000)
            or balance.get("status") != "Outstanding"
            or not _number(balance.get("created_at"))
            or balance["created_at"] > world["clock_start"]
            or (balance.get("section_id") is not None and balance["section_id"] not in world["sections"])
            or (balance.get("member_id") is not None and balance["member_id"] not in _people(world))
        ):
            raise ValueError("invalid old balance")
        ids.add(balance["id"])


def _schedule_window(world, section):
    for state, field, event in (
        ("Not Open", "opens_at", "REGISTRATION_OPENS"),
        ("Not Open", "closes_at", "REGISTRATION_CLOSES"),
        ("Open", "closes_at", "REGISTRATION_CLOSES"),
    ):
        if section["registration"] == state and section[field] is not None:
            rtcore.schedule(world, section[field] - world["clock_start"], event, {"section_id": section["id"]}, priority=WINDOW_ORDER)


def create_world(scenario, rng):
    horizon = scenario.get("horizon", 300)
    if not _number(horizon) or not 0 < horizon <= 300:
        raise ValueError("horizon must be in (0, 300] seconds")
    setup = copy.deepcopy(scenario.get("setup", {}))
    if not isinstance(setup, dict):
        raise ValueError("setup must be an object")
    unknown = set(setup) - {"clock_start", "household", "activities", "balances", "opening_cart", "landing"}
    if unknown:
        raise ValueError(f"unknown Wrenfield setup fields: {sorted(unknown)}")
    generated_start = generators.clock_start(rng)
    clock_start = setup.get("clock_start", generated_start)
    if not _number(clock_start) or not 946684800 <= clock_start < 4102444800:
        raise ValueError("clock_start must be absolute office seconds from 2000 to 2099")
    generated_household = generators.make_household(rng)
    household = setup.get("household", generated_household)
    _validate_household(household)
    world = {
        "clock_start": clock_start,
        "household": household,
        "activities": {},
        "sections": {},
        "registration": None,
        "waivers": {},
        "waiver_keys": {},
        "cart": [],
        "cart_sequence": 0,
        "registrations": {},
        "balance_selection": [],
        "balances": {},
        "checkout": _new_checkout(),
        "notice": "",
        "receipts": [],
        "archived_sections": {},
        "payment_services": dict.fromkeys(METHODS, True),
        "external_sequence": 0,
        "attempt_sequence": 0,
        "landing": setup.get("landing", "home"),
    }
    if world["landing"] not in ("home", "search", "cart"):
        raise ValueError("landing must be home, search or cart")
    featured = setup.get("activities", [])
    if not isinstance(featured, list) or len(featured) > 30:
        raise ValueError("activities must be a list of up to 30 activity bundles")
    for bundle in [*featured, *generators.seasonal_catalog(rng, clock_start)]:
        _validate_bundle(bundle, _people(world), clock_start)
        activity = bundle["activity"]
        if activity["id"] in world["activities"]:
            raise ValueError(f"duplicate activity {activity['id']}")
        world["activities"][activity["id"]] = activity
        if activity["waiver"]:
            digest = sha256(json.dumps(activity["waiver"]).encode()).hexdigest()[:16]
            world["waiver_keys"][activity["id"]] = digest
            world["waivers"][digest] = activity["waiver"]
        for section in bundle["sections"]:
            if section["id"] in world["sections"]:
                raise ValueError(f"duplicate section {section['id']}")
            world["sections"][section["id"]] = section
    balances = setup.get("balances")
    if balances is None:
        balances = generators.old_balances(rng, clock_start)
    _validate_balances(world, balances)
    world["balances"] = {balance["id"]: balance for balance in balances}
    world["archived_sections"], world["receipts"] = generators.prior_seasons(rng, household, clock_start)
    rtcore.init(world, scenario, PARAMS, EVENTS)
    if type(world["params"]["ambient_demand"]) is not bool or type(world["params"]["time_scale"]) is bool:
        raise ValueError("invalid time scale or ambient demand parameter")
    for section in world["sections"].values():
        _schedule_window(world, section)
        if section["queue"] and _seat_room(section) > 0:
            _schedule_review(world, section["id"], 0)
        for member_id in section["registered"]:
            _record_registration(world, section["id"], member_id, "Enrolled", _seed_answers(world, section), clock_start - 60)
        for waiter in section["queue"]:
            if waiter["member_id"] is not None:
                _record_registration(
                    world, section["id"], waiter["member_id"], "Waitlisted", _seed_answers(world, section), waiter["joined_at"]
                )
    _seed_cart(world, setup.get("opening_cart", []))
    if world["params"]["ambient_demand"]:
        featured_ids = {bundle["activity"]["id"] for bundle in featured}
        background = [item for item in world["sections"].values() if item["activity_id"] not in featured_ids]
        for at, section_id, count in generators.demand_schedule(rng, background, world["horizon"]):
            rtcore.schedule(world, at, "OTHER_REGISTRATIONS", {"section_id": section_id, "count": count}, origin="public demand")
    if len(json.dumps(public_world(world)).encode()) > 224 * 1024:
        raise ValueError("setup exceeds the public catalog size limit")
    return world


def _seed_answers(world, section):
    program = world["activities"][section["activity_id"]]
    return {**EMPTY_ANSWERS, "referral": generators.REFERRALS[0] if program["questions"] else "", "agreed": bool(program["waiver"])}


def _record_registration(world, section_id, member_id, status, answers, at):
    world["registrations"][f"{section_id}/{member_id}"] = {
        "section_id": section_id,
        "member_id": member_id,
        "status": status,
        "answers": copy.deepcopy(answers),
        "at": at,
        "status_at": at,
    }


def _seed_cart(world, opening_cart):
    if not isinstance(opening_cart, list) or len(opening_cart) > MAX_CART:
        raise ValueError("opening_cart must contain up to 16 lines")
    members = _people(world)
    seen = set()
    for item in opening_cart:
        if not isinstance(item, dict) or not _sid(item.get("section_id")) or not isinstance(item.get("member_id"), str):
            raise ValueError("each opening cart row requires a section and member")
        section = world["sections"].get(item["section_id"])
        member = members.get(item["member_id"])
        pair = (item["section_id"], item["member_id"])
        if (
            not section
            or not member
            or pair in seen
            or item.get("intent") not in INTENTS.values()
            or not _eligible_pair(world, section, member)
        ):
            raise ValueError("invalid or duplicate opening cart row")
        seen.add(pair)
        answers = item.get("answers", _seed_answers(world, section))
        if _answer_error(world["activities"][section["activity_id"]], answers):
            raise ValueError("invalid opening cart answers")
        _stage_line(world, section, member["id"], item["intent"], answers, -1, log=False)
    if _placement_error(world, world["cart"]):
        raise ValueError("opening cart cannot be fulfilled at the start of the episode")


def _schedule_review(world, section_id, at):
    if not any(item["type"] == "WAITLIST_REVIEW" and item["args"]["section_id"] == section_id for item in world["queue"]):
        rtcore.schedule(
            world, at + world["params"]["waitlist_review_delay"], "WAITLIST_REVIEW", {"section_id": section_id}, priority=REVIEW_ORDER
        )


def _stage_line(world, section, member_id, intent, answers, at, *, log=True):
    world["cart_sequence"] += 1
    item = {
        "id": f"R-{world['cart_sequence']:04d}",
        "section_id": section["id"],
        "member_id": member_id,
        "intent": intent,
        "fee": _fee(world, section) if intent == "Enroll" else 0,
        "answers": copy.deepcopy(answers),
        "added_at": _abs(world, at),
    }
    world["cart"].append(item)
    if log:
        rtcore.note(
            world, at, "CART_LINE_ADDED", {field: item[field] for field in ("section_id", "member_id", "intent")} | {"item_id": item["id"]}
        )


def _refresh_availability(world, section, before, at):
    section["updated_at"] = _abs(world, at)
    after = availability(section)
    if before != after:
        rtcore.note(world, at, "SECTION_AVAILABILITY_CHANGED", {"section_id": section["id"], "from_status": before, "to_status": after})


def _room_by_intent(section, intent):
    if INTENTS.get(availability(section)) != intent:
        return 0
    return _seat_room(section) if intent == "Enroll" else _queue_room(section)


def _placement_error(world, rows):
    counts = {}
    for row in rows:
        key = (row["section_id"], row["intent"])
        counts[key] = counts.get(key, 0) + 1
    for (section_id, intent), count in counts.items():
        section = world["sections"][section_id]
        if count <= _room_by_intent(section, intent):
            continue
        status = availability(section)
        label = f"{section['name']} ({section_id})"
        if status in ("Closed", "Registration Not Open"):
            return f"Registration is currently closed for {label}."
        if intent == "Enroll" and status == "Waitlist":
            return f"{label} is now waitlist only. Review your selection before continuing."
        if intent == "Waitlist" and status == "Available":
            return f"{label} now has places available. Review your selection before continuing."
        if status == "Full":
            return f"{label} is full and cannot accept another request."
        return f"There are not enough {'places' if intent == 'Enroll' else 'waitlist places'} for {label}."
    return ""


def _new_assignments_error(world, assignments):
    requested = {(row["section_id"], row["intent"]) for row in assignments}
    shared = [row for row in world["cart"] if (row["section_id"], row["intent"]) in requested]
    return _placement_error(world, [*assignments, *shared])


def _charges(world):
    new = sum(item["fee"] for item in world["cart"])
    old = sum(world["balances"][balance_id]["amount"] for balance_id in world["balance_selection"])
    outstanding = sum(balance["amount"] for balance in world["balances"].values() if balance["status"] == "Outstanding")
    return {"new": new, "old": old, "outstanding": outstanding, "total": new + old, "due": new + old}


def _open_attempt(world):
    return world["checkout"]["status"] == "Authorizing"


def _revise_cart(world):
    if world["checkout"]["status"] == "Declined":
        world["checkout"] = _new_checkout()


def _finish_group(world, assignments, at):
    for entry in assignments:
        _stage_line(
            world, world["sections"][entry["section_id"]], entry["member_id"], entry["intent"], entry["answers"] or EMPTY_ANSWERS, at
        )
    world["registration"] = None
    _revise_cart(world)


def _next_question(world, assignments, start):
    return next((idx for idx in range(start, len(assignments)) if _needs_form(world, assignments[idx]["section_id"])), None)


def _needs_form(world, section_id):
    activity = world["activities"][world["sections"][section_id]["activity_id"]]
    return activity["questions"] or bool(activity["waiver"])


def _answer_error(activity, answers):
    if not isinstance(answers, dict) or set(answers) != set(EMPTY_ANSWERS):
        return "Complete the questions and waiver for this participant."
    coaching, sponsoring, referral, agreed = (answers[key] for key in EMPTY_ANSWERS)
    if not all(isinstance(value, str) and len(value) <= 120 for value in (coaching, sponsoring, referral)):
        return "Each response must be 120 characters or fewer."
    if activity["questions"] and referral not in generators.REFERRALS:
        return "Select how you heard about our program."
    if not activity["questions"] and (coaching or sponsoring or referral):
        return "This activity does not have registration questions."
    if type(agreed) is not bool or (bool(activity["waiver"]) != agreed):
        return "You must agree to the above waiver before continuing." if activity["waiver"] else "This activity does not require a waiver."
    return ""


def _billing_error(billing):
    if not isinstance(billing, dict) or set(billing) != set(BILLING_FIELDS):
        return "Complete the required billing information."
    for key, limit in (("name", 80), ("street", 100), ("city", 60)):
        if not _text(billing[key], limit):
            return "Enter the billing name, address and city."
    if not isinstance(billing["state"], str) or not re.fullmatch(r"[A-Za-z]{2}", billing["state"]):
        return "Enter a two-letter billing state."
    if not isinstance(billing["postal"], str) or not re.fullmatch(r"\d{5}(?:-\d{4})?", billing["postal"]):
        return "Enter a valid billing ZIP Code."
    return ""


def _payment_digits(value):
    if not isinstance(value, str) or len(value) > 36:
        return ""
    return re.sub(r"[ -]", "", value)


def _valid_luhn(digits):
    total = 0
    for index, digit in enumerate(reversed(digits)):
        value = int(digit) * (1 if index % 2 == 0 else 2)
        total += value - 9 if value > 9 else value
    return total % 10 == 0 and any(digit != "0" for digit in digits)


def _payment_error(world, method, payment, at):
    if not isinstance(payment, dict):
        return "Complete the required payment information."
    if method == METHODS[0]:
        if set(payment) != {"number", "expiration", "security"}:
            return "Enter your card number, expiration date and security code."
        digits = _payment_digits(payment["number"])
        if not re.fullmatch(r"[0-9]{13,19}", digits) or not _valid_luhn(digits):
            return "Enter a valid card number."
        expires = payment["expiration"]
        today = datetime.fromtimestamp(_abs(world, at), timezone.utc)
        if (
            not isinstance(expires, str)
            or not re.fullmatch(r"(0[1-9]|1[0-2])/[0-9]{2}", expires)
            or (2000 + int(expires[3:]), int(expires[:2])) < (today.year, today.month)
        ):
            return "Enter an expiration date in MM/YY format for a card that is still valid."
        if not isinstance(payment["security"], str) or not re.fullmatch(r"[0-9]{3,4}", payment["security"]):
            return "Enter a 3- or 4-digit card security code."
    else:
        if set(payment) != {"routing", "account"}:
            return "Enter your routing number and bank account number."
        routing = _payment_digits(payment["routing"])
        account = _payment_digits(payment["account"])
        if (
            not re.fullmatch(r"[0-9]{9}", routing)
            or not any(digit != "0" for digit in routing)
            or sum(int(digit) * (3, 7, 1)[idx % 3] for idx, digit in enumerate(routing)) % 10
        ):
            return "Enter a valid 9-digit routing number."
        if not re.fullmatch(r"[0-9]{4,17}", account) or not any(digit != "0" for digit in account):
            return "Enter a valid bank account number."
    return ""


def _fail(code, message):
    return False, message, code


def _ok(message):
    return True, message, ""


def _begin(world, command, at):
    if world["registration"] is not None:
        return _fail("selection_in_progress", "Continue or cancel the current registration selection first.")
    picks = command.get("selections")
    if not isinstance(picks, list) or not 1 <= len(picks) <= MAX_CART:
        return _fail("selection_required", "Select at least one section to add to the cart.")
    entries = []
    seen = set()
    for entry in picks:
        if not isinstance(entry, dict) or set(entry) != {"section_id", "intent"} or not _sid(entry["section_id"]):
            return _fail("invalid_section", "Select a valid activity section.")
        sid, intent = entry["section_id"], entry["intent"]
        if sid not in world["sections"] or sid in seen or intent not in INTENTS.values():
            return _fail("invalid_section", "Select a valid activity section once.")
        entries.append({"section_id": sid, "intent": intent})
        seen.add(sid)
    error = _placement_error(world, entries)
    if error:
        return _fail("section_unavailable", error)
    if len(world["cart"]) + len(world["balance_selection"]) + len(entries) > MAX_CART:
        return _fail("cart_limit", "The shopping cart can hold up to 16 items.")
    world["registration"] = {"sections": entries, "assignments": [], "index": None}
    world["notice"] = ""
    return _ok("Select the family members who will participate.")


def _assign(world, command, at):
    registration = world["registration"]
    if not registration or registration["index"] is not None:
        return _fail("wrong_step", "Start from Family Member Selection to choose participants.")
    choices = command.get("assignments")
    if not isinstance(choices, list) or not 1 <= len(choices) <= MAX_CART:
        return _fail("participants_required", "Select at least one family member for each activity section.")
    if len(world["cart"]) + len(world["balance_selection"]) + len(choices) > MAX_CART:
        return _fail("cart_limit", "The shopping cart can hold up to 16 items.")
    intents = {entry["section_id"]: entry["intent"] for entry in registration["sections"]}
    members = _people(world)
    assignments = []
    seen_pairs = set()
    for pair in choices:
        if not isinstance(pair, dict) or set(pair) != {"section_id", "member_id"}:
            return _fail("invalid_participant", "Select a valid family member for the section.")
        sid, member_id = pair["section_id"], pair["member_id"]
        if (
            not _sid(sid)
            or sid not in intents
            or not isinstance(member_id, str)
            or member_id not in members
            or (sid, member_id) in seen_pairs
            or not _eligible_pair(world, world["sections"][sid], members[member_id])
        ):
            return _fail("invalid_participant", "This family member cannot be added to the selected section.")
        assignments.append({"section_id": sid, "member_id": member_id, "intent": intents[sid], "answers": None})
        seen_pairs.add((sid, member_id))
    if {entry["section_id"] for entry in assignments} != set(intents):
        return _fail("participants_required", "Select at least one family member for each activity section.")
    error = _new_assignments_error(world, assignments)
    if error:
        return _fail("section_unavailable", error)
    index = _next_question(world, assignments, 0)
    if index is None:
        _finish_group(world, assignments, at)
        return _ok("The activities have been added to your shopping cart.")
    registration["assignments"] = assignments
    registration["index"] = index
    return _ok("Complete the questions and waiver.")


def _questions(world, command, at):
    registration = world["registration"]
    if not registration or registration["index"] is None:
        return _fail("wrong_step", "There is no participant form to complete.")
    index, assignments = registration["index"], registration["assignments"]
    current = assignments[index]
    sid, member_id = current["section_id"], current["member_id"]
    if (sid, member_id) != (command.get("section_id"), command.get("member_id")):
        return _fail("wrong_participant", "This form belongs to a different participant or section.")
    answers = {key: command.get(key) for key in EMPTY_ANSWERS}
    error = _answer_error(world["activities"][world["sections"][sid]["activity_id"]], answers)
    if error:
        return _fail("invalid_answers", error)
    next_index = _next_question(world, assignments, index + 1)
    if next_index is None:
        error = _new_assignments_error(world, assignments)
        if error:
            return _fail("section_unavailable", error)
        current["answers"] = answers
        _finish_group(world, assignments, at)
        return _ok("The activities have been added to your shopping cart.")
    current["answers"] = answers
    registration["index"] = next_index
    return _ok("The participant's information was saved.")


def _cancel(world, command, at):
    if world["registration"] is None:
        return _fail("no_selection", "There is no registration selection to cancel.")
    world["registration"] = None
    return _ok("Registration selection canceled.")


def _remove(world, command, at):
    item_id = command.get("item_id")
    if not isinstance(item_id, str):
        return _fail("missing_item", "This item is no longer in your shopping cart.")
    if item_id in world["balance_selection"]:
        world["balance_selection"].remove(item_id)
        _revise_cart(world)
        return _ok("Item removed from your shopping cart.")
    for index, item in enumerate(world["cart"]):
        if item["id"] == item_id:
            del world["cart"][index]
            _revise_cart(world)
            return _ok("Item removed from your shopping cart.")
    return _fail("missing_item", "This item is no longer in your shopping cart.")


def _empty(world, command, at):
    if not world["cart"] and not world["balance_selection"]:
        return _fail("empty_cart", "Your shopping cart is already empty.")
    world["cart"].clear()
    world["balance_selection"].clear()
    _revise_cart(world)
    return _ok("Your shopping cart is empty.")


def _add_balances(world, command, at):
    balance_ids = command.get("balance_ids")
    if not isinstance(balance_ids, list) or not 1 <= len(balance_ids) <= MAX_CART:
        return _fail("select_balance", "Select the balances you would like to pay.")
    seen = set(world["balance_selection"])
    if len(world["cart"]) + len(seen) + len(balance_ids) > MAX_CART:
        return _fail("cart_limit", "The shopping cart can hold up to 16 items.")
    for balance_id in balance_ids:
        if not isinstance(balance_id, str) or balance_id in seen or balance_id not in world["balances"]:
            return _fail("invalid_balance", "Select balances that are still outstanding and are not in your shopping cart.")
        if world["balances"][balance_id]["status"] != "Outstanding":
            return _fail("invalid_balance", "This balance is no longer outstanding.")
        seen.add(balance_id)
    world["balance_selection"].extend(balance_ids)
    _revise_cart(world)
    return _ok("The balances have been added to your shopping cart.")


def _submit(world, command, at):
    if world["registration"] is not None:
        return _fail("selection_in_progress", "Finish or cancel the current registration selection first.")
    if not world["cart"] and not world["balance_selection"]:
        return _fail("empty_cart", "There are no items in your shopping cart to check out.")
    error = _placement_error(world, world["cart"])
    if error:
        return _fail("section_unavailable", error)
    charges, method = _charges(world), command.get("method")
    billing, payment = command.get("billing"), command.get("payment")
    if command.get("verified") is not True:
        return _fail("verification_required", "Complete the verification before continuing.")
    if charges["due"]:
        if method not in METHODS:
            return _fail("invalid_method", "Select the payment method you would like to use.")
        error = _billing_error(billing)
        if error:
            return _fail("invalid_billing", error)
        error = _payment_error(world, method, payment, at)
        if error:
            return _fail("invalid_payment", error)
    elif method != FREE or billing != {} or payment != {}:
        return _fail("invalid_method", "No payment is required for the items in your shopping cart.")
    world["attempt_sequence"] += 1
    attempt_id = f"W-{world['attempt_sequence']:04d}"
    world["checkout"] = {
        "id": attempt_id,
        "status": "Authorizing",
        "method": method,
        "submitted_at": _abs(world, at),
        "amounts": charges,
        "cart_ids": [item["id"] for item in world["cart"]],
        "balance_ids": list(world["balance_selection"]),
        "message": "Processing your transaction…",
        "reason": None,
        "receipt_id": None,
    }
    rtcore.schedule(
        world, at + world["params"]["authorization_delay"], "PAYMENT_FINISHED", {"attempt_id": attempt_id}, priority=PAYMENT_ORDER
    )
    return _ok("Your transaction is processing.")


_HANDLERS = {
    "begin_registration": _begin,
    "assign_participants": _assign,
    "complete_questions": _questions,
    "cancel_registration": _cancel,
    "remove_cart_item": _remove,
    "empty_cart": _empty,
    "add_old_balances": _add_balances,
    "submit_checkout": _submit,
}
_ALLOWED_DURING_SELECTION = {"begin_registration", "assign_participants", "complete_questions", "cancel_registration"}


def apply_command(world, command, elapsed):
    at = max(world["elapsed"], elapsed)
    operation = command.get("operation")
    handler = _HANDLERS.get(operation) if isinstance(operation, str) else None
    if not handler:
        outcome = _fail("unknown_action", "This registration action is unavailable.")
    elif _open_attempt(world):
        outcome = _fail("checkout_pending", "Please wait for your current transaction to finish.")
    elif world["registration"] is not None and operation not in _ALLOWED_DURING_SELECTION:
        outcome = _fail("selection_in_progress", "Finish or cancel the current registration selection first.")
    else:
        outcome = handler(world, command, at)
    # The audit record needs the payment channel and outcome, never credential values.
    recorded = command
    if operation == "submit_checkout":
        recorded = {"operation": operation, "method": command.get("method"), "verified": command.get("verified") is True}
    return rtcore.command_result(world, at, recorded, *outcome)


def _event_section(world, args):
    sid = args.get("section_id")
    return world["sections"].get(sid) if isinstance(sid, str) else None


def _other_registrations(world, args, at):
    section = _event_section(world, args)
    count = args.get("count")
    if not section or not _integer(count, 1, 300) or section["registration"] != "Open":
        return False, "Section does not accept registrations."
    before = availability(section)
    seated = min(count, _seat_room(section)) if before == "Available" else 0
    waiting = min(count - seated, _queue_room(section))
    if not seated and not waiting:
        return False, "No enrollment or waitlist places remain."
    section["external_enrolled"] += seated
    for _ in range(waiting):
        world["external_sequence"] += 1
        section["queue"].append(
            {
                "member_id": None,
                "external_id": f"O-{world['external_sequence']:07d}",
                "joined_at": _abs(world, at),
            }
        )
    args["enrolled"] = seated
    args["waitlisted"] = waiting
    _refresh_availability(world, section, before, at)
    return True


def _external_cancellation(world, args, at):
    section = _event_section(world, args)
    count = args.get("count")
    if not section or not _integer(count, 1, 300):
        return False, "No matching outside registration."
    rtcore.schedule(world, at, "PLACES_RELEASED", {"section_id": section["id"], "count": count}, priority=RELEASE_ORDER)
    return True


def _release_places(world, args, at):
    section = world["sections"][args["section_id"]]
    before = availability(section)
    released = min(section["external_enrolled"], args["count"])
    if not released:
        return False, "No outside enrollments to release."
    section["external_enrolled"] -= released
    args["released"] = released
    if section["queue"]:
        _schedule_review(world, section["id"], at)
    _refresh_availability(world, section, before, at)
    return True


def _promote(world, section, member_id, at):
    registration = world["registrations"][f"{section['id']}/{member_id}"]
    registration["status"] = "Enrolled"
    registration["status_at"] = _abs(world, at)
    section["registered"].append(member_id)
    fee = _fee(world, section)
    balance_id = None
    if fee:
        serial = len(world["balances"]) + 1
        while f"B-P-{serial:04d}" in world["balances"]:
            serial += 1
        balance_id = f"B-P-{serial:04d}"
        world["balances"][balance_id] = {
            "id": balance_id,
            "name": f"{section['name']} ({section['id']})",
            "amount": fee,
            "created_at": _abs(world, at),
            "status": "Outstanding",
            "section_id": section["id"],
            "member_id": member_id,
        }
    rtcore.note(world, at, "WAITLIST_PROMOTED", {"section_id": section["id"], "member_id": member_id, "balance_id": balance_id})


def _review(world, args, at):
    section = world["sections"][args["section_id"]]
    before = availability(section)
    count = min(_seat_room(section), len(section["queue"]))
    if count == 0:
        return False, "There are no outstanding waitlist places to review."
    entries = section["queue"][:count]
    del section["queue"][:count]
    for entry in entries:
        member = entry["member_id"]
        if member is None:
            section["external_enrolled"] += 1
        else:
            _promote(world, section, member, at)
    args["promoted"] = count
    _refresh_availability(world, section, before, at)
    return True


def _registration_window(world, args, at, event):
    section = world["sections"][args["section_id"]]
    before = availability(section)
    opening = event == "REGISTRATION_OPENS"
    if (opening and section["registration"] != "Not Open") or (not opening and section["registration"] == "Closed"):
        return False, "Registration hours have already changed."
    section["registration"] = "Open" if opening else "Closed"
    _refresh_availability(world, section, before, at)
    return True


def _service(world, args, at):
    method, available = args.get("method"), args.get("available")
    if method not in METHODS or type(available) is not bool or world["payment_services"][method] == available:
        return False, "Payment service state did not change."
    world["payment_services"][method] = available
    return True


def _decline(attempt, reason, message):
    attempt.update(status="Declined", message=message, reason=reason)


def _reset_cart(world, args, at):
    if not (world["cart"] or world["balance_selection"] or world["registration"] or _open_attempt(world)):
        return False, "No unconfirmed cart or selection."
    world["cart"].clear()
    world["balance_selection"].clear()
    world["registration"] = None
    world["notice"] = "Your shopping cart could not be restored. Please add your items again."
    if _open_attempt(world):
        _decline(world["checkout"], "session_reset", world["notice"])
    return True


def _confirm(world, at):
    attempt = world["checkout"]
    changed = {}
    lines = []
    roster = _people(world)
    for item in world["cart"]:
        sid, member_id = item["section_id"], item["member_id"]
        section = world["sections"][sid]
        changed.setdefault(sid, availability(section))
        position = None
        if item["intent"] == "Enroll":
            section["registered"].append(member_id)
            status = "Enrolled"
        else:
            section["queue"].append({"member_id": member_id, "external_id": None, "joined_at": _abs(world, at)})
            position = len(section["queue"])
            status = "Waitlisted"
        _record_registration(world, sid, member_id, status, item["answers"], _abs(world, at))
        lines.append(
            {
                "section_id": sid,
                "section_name": section["name"],
                "member_id": member_id,
                "member_name": roster[member_id]["name"],
                "status": status,
                "fee": item["fee"],
                "position": position,
                "balance_id": None,
            }
        )
    for bid in world["balance_selection"]:
        balance = world["balances"][bid]
        balance["status"] = "Paid"
        balance["paid_at"] = _abs(world, at)
        lines.append(
            {
                "section_id": balance["section_id"],
                "section_name": balance["name"],
                "member_id": balance["member_id"],
                "member_name": roster[balance["member_id"]]["name"] if balance["member_id"] else None,
                "status": "Paid",
                "fee": balance["amount"],
                "position": None,
                "balance_id": bid,
            }
        )
    world["cart"].clear()
    world["balance_selection"].clear()
    receipt_id = f"WR-{70000 + world['attempt_sequence']}"
    receipt = {
        "id": receipt_id,
        "at": _abs(world, at),
        "method": attempt["method"],
        "total": attempt["amounts"]["due"],
        "lines": lines,
    }
    world["receipts"].insert(0, receipt)
    attempt.update(status="Confirmed", message="Your transaction is complete.", receipt_id=receipt_id)
    world["notice"] = ""
    for sid, before in changed.items():
        _refresh_availability(world, world["sections"][sid], before, at)
    rtcore.note(world, at, "RECEIPT_ISSUED", {"receipt_id": receipt_id, "total": receipt["total"]})


def _finish_payment(world, args, at):
    attempt = world["checkout"]
    if not _open_attempt(world) or attempt["id"] != args["attempt_id"]:
        return False, "This authorization is no longer pending."
    error = _placement_error(world, world["cart"])
    if error:
        _decline(attempt, "section_unavailable", error)
    elif not world["payment_services"].get(attempt["method"], True):
        _decline(attempt, "payment_declined", "Your payment could not be authorized. Try again or choose another payment method.")
    else:
        _confirm(world, at)
    args["status"] = attempt["status"]
    args["reason"] = attempt["reason"]
    args["receipt_id"] = attempt["receipt_id"]
    return True, attempt["message"]


_EVENT_HANDLERS = {
    "OTHER_REGISTRATIONS": _other_registrations,
    "EXTERNAL_CANCELLATION": _external_cancellation,
    "PLACES_RELEASED": _release_places,
    "WAITLIST_REVIEW": _review,
    "PAYMENT_SERVICE_CHANGED": _service,
    "CART_SESSION_RESET": _reset_cart,
    "PAYMENT_FINISHED": _finish_payment,
}


def _event(world, kind, args, at):
    if kind in ("REGISTRATION_OPENS", "REGISTRATION_CLOSES"):
        return _registration_window(world, args, at, kind)
    return _EVENT_HANDLERS[kind](world, args, at)


def advance(world, elapsed):
    rtcore.run(world, elapsed, _event)


def terminal_reason(world):
    return None


def _window(world):
    windows = []
    for section in world["sections"].values():
        if section["registration"] == "Not Open" and section["opens_at"] is not None:
            windows.append((section["opens_at"], "Opening", section["id"]))
        if section["registration"] != "Closed" and section["closes_at"] is not None:
            windows.append((section["closes_at"], "Closing", section["id"]))
    if not windows:
        return None
    at, kind, section_id = min(windows)
    return {"at": at, "kind": kind, "section_id": section_id}


def _public_cart(world):
    counts = {}
    for row in world["cart"]:
        key = (row["section_id"], row["intent"])
        counts[key] = counts.get(key, 0) + 1
    rows = []
    for row in world["cart"]:
        section = world["sections"][row["section_id"]]
        avail = availability(section)
        count = counts[(row["section_id"], row["intent"])]
        enough = _room_by_intent(section, row["intent"]) >= count
        status = ("Enrolled" if row["intent"] == "Enroll" else "Waitlisted") if enough else "Unavailable"
        rows.append({key: row[key] for key in CART_PUBLIC_FIELDS} | {"status": status, "availability": avail})
    return rows


def _public_registrations(world):
    positions = {
        (section["id"], waiter["member_id"]): index
        for section in world["sections"].values()
        for index, waiter in enumerate(section["queue"], 1)
        if waiter["member_id"] is not None
    }
    return [
        {
            "section_id": record["section_id"],
            "section_name": world["sections"][record["section_id"]]["name"],
            "member_id": record["member_id"],
            "status": record["status"],
            "position": positions.get((record["section_id"], record["member_id"])),
        }
        for record in world["registrations"].values()
    ]


def public_world(world):
    window = _window(world)
    now = _abs(world, world["elapsed"])
    return {
        "clock": {"now": now, "seconds_to_window": max(0, math.ceil(window["at"] - now)) if window else None},
        "window": window,
        "landing": world["landing"],
        "household": world["household"],
        "activities": [
            {key: item[key] for key in ACTIVITY_PUBLIC_FIELDS} | {"waiver": world["waiver_keys"].get(item["id"])}
            for item in world["activities"].values()
        ],
        "waivers": world["waivers"],
        "sections": [
            {key: item[key] for key in SECTION_PUBLIC_FIELDS} | {"availability": availability(item)} for item in world["sections"].values()
        ],
        "catalog_total": len(world["activities"]),
        "registration": world["registration"],
        "cart": _public_cart(world),
        "balances": [balance for balance in world["balances"].values() if balance["status"] == "Outstanding"],
        "balance_selection": world["balance_selection"],
        "charges": _charges(world),
        "checkout": {key: world["checkout"][key] for key in CHECKOUT_PUBLIC_FIELDS},
        "notice": world["notice"],
        "registrations": _public_registrations(world),
        "receipts": world["receipts"][:60],
        "referral_options": list(generators.REFERRALS),
        "type_options": list(generators.TYPE_OPTIONS),
    }
