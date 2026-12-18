"""Campfinch's reservation inventory, checkout and clock."""

from collections import defaultdict
from copy import deepcopy
from datetime import date, datetime, timezone
from hashlib import sha256
import math
import re

from . import generators, rtcore
from .catalog_tables import COMMANDS as COMMANDS
from .catalog_tables import EVENTS, PARAMS
from .catalog_tables import STATE_MACHINES as STATE_MACHINES

ENV_ID = "campfinch"
CLOCK_FIELDS = ("clock",)
STALE_MESSAGE = "This view is out of date. Review the current state and try again."

DAYS = 196
ACTIVE_CART = ("Details", "In Cart")
CONTACT = ("first", "last", "email", "phone", "postal", "international")
VIEWS = ("campground", "availability", "seasons", "site", "timed", "ticket", "search", "cart", "details", "reservations", "alerts")
EMAIL = re.compile(r"[^\s@]{1,70}@[^\s@.]+(?:\.[^\s@.]+)+")


class Refusal(ValueError):
    """A command that failed before any changes were applied."""

    def __init__(self, code, text):
        self.code = code
        super().__init__(text)


def reject(condition, code, text):
    if condition:
        raise Refusal(code, text)


def _is_int(value, first, last):
    return type(value) is int and first <= value <= last


def _iso_date(value):
    if not isinstance(value, str):
        raise ValueError("Expected an ISO date.")
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError("Expected an ISO date.")
    return value


def _now(world, at=None):
    return world["base_time"] + (world["elapsed"] if at is None else at)


def _index(world, day):
    return generators.day_index(_iso_date(day), world["calendar_start"])


def _range(world, site, day, nights):
    if not isinstance(site, str) or site not in world["sites"] or not _is_int(nights, 1, 7):
        raise ValueError("Choose a campsite and one to seven nights.")
    index = _index(world, day)
    if not 0 <= index <= DAYS - nights:
        raise ValueError("Those dates are outside the available calendar.")
    return index


def _set_cells(world, site, index, cells):
    row = world["calendar"][site]
    world["calendar"][site] = row[:index] + cells + row[index + len(cells) :]


def _ticket_slot(world, ticket, day, slot):
    _iso_date(day)
    stock = world["tickets"].get(ticket, {}).get(day)
    if stock is None or not _is_int(slot, 0, len(stock["available"]) - 1):
        raise ValueError("Choose a date and entry window in season.")
    return stock


def _stable(salt, *parts):
    text = "|".join(map(str, (salt, *parts)))
    return int.from_bytes(sha256(text.encode()).digest()[:8], "big")


def _draw_delay(world, parameter, low, high, *keys):
    # Vary the order of competing parties while keeping the observed pace in bounds.
    factor = 0.72 + (_stable(world["schedule_key"], *keys) % 570) / 1000
    return round(min(high, max(low, world["params"][parameter] * factor)), 2)


def _claim_delay(value, low=1, high=120):
    return value is None or type(value) in (int, float) and math.isfinite(value) and low <= value <= high


def _account(world):
    account = world["accounts"].get(world["viewer"])
    reject(account is None, "sign_in_required", "Please log in to continue.")
    return account


def _contact(account):
    return {key: account[key] for key in CONTACT}


def _cart(world, owner=None):
    who = owner or world["viewer"]
    return [line for line in world["cart"].values() if line["owner"] == who and line["state"] in ACTIVE_CART]


def _line_fields(world, owner, *, site=None, day, nights=1, ticket=None, slot=None):
    campsite = world["sites"].get(site)
    who = world["accounts"][owner]
    return {
        "owner": owner,
        "kind": "camp" if campsite else "ticket",
        "facility": campsite["facility"] if campsite else generators.TICKET_PARK,
        "site": site,
        "date": day,
        "nights": nights,
        "ticket": ticket,
        "slot": slot,
        "price": campsite["nightly"] * nights if campsite else 0,
        "fee": 800 if campsite else 200,
        "contact": _contact(who),
        "size": 1,
        "booked_after_window": False,
    }


def _make_line(world, owner, at, **selection):
    world["next_item"] += 1
    item_id = f"ci-{world['next_item']}"
    now = _now(world, at)
    line = _line_fields(world, owner, **selection) | {
        "id": item_id,
        "created_at": now,
        "updated_at": now,
        "expires_at": now + world["params"]["hold_duration"],
        "state": "Details",
    }
    world["cart"][item_id] = line
    rtcore.schedule(world, line["expires_at"] - world["base_time"], "CART_EXPIRES", {"item": item_id}, priority=-30)
    return line


def _install_alert(world, owner, kind, identifier, day, end, people=1, equipment="", length=0, slot=None):
    world["next_alert"] += 1
    alert_id = f"al-{world['next_alert']}"
    world["alerts"][alert_id] = {
        "id": alert_id,
        "owner": owner,
        "kind": kind,
        "listing": identifier,
        "date": day,
        "end": end,
        "people": people,
        "equipment": equipment,
        "length": length,
        "slot": slot,
        "created_at": _now(world),
    }
    return alert_id


def _schedule(world, at, event, args, priority=0):
    rtcore.schedule(world, at, event, args, priority=priority, rank=_stable(world["schedule_key"], event, *sorted(args.items())) % (2**31))


def _validate_setup(setup, world):
    if (
        setup["view"] not in VIEWS
        or setup["facility"] not in world["facilities"]
        or world["facilities"][setup["facility"]]["kind"] != "camp"
        or setup["ticket"] not in world["ticket_types"]
    ):
        raise ValueError("Unknown opening view or facility.")
    if any(type(setup[key]) is not bool for key in ("signed_in", "profile_alert")):
        raise ValueError("Opening account and alert switches must be true or false.")
    if not setup["signed_in"] and setup["view"] in ("cart", "details", "reservations", "alerts"):
        raise ValueError("An account view requires a signed-in visitor.")
    if setup["view"] == "details" and setup["mode"] != "own_expiry" and not setup["cart"]:
        raise ValueError("Order Details needs a signed-in account and an existing hold.")
    if not _is_int(setup["base_time"], generators.absolute("2025-01-01"), generators.absolute("2027-12-31")):
        raise ValueError("Base time must be UTC seconds within 2025–2027.")
    if not 0 <= _index(world, setup["display_date"]) < DAYS:
        raise ValueError("Display date must be inside the generated calendar.")
    spotlight = setup["spotlight"]
    _iso_date(spotlight["date"])
    if not _is_int(spotlight["nights"], 1, 7) or spotlight["site"] not in world["sites"]:
        raise ValueError("Spotlight must identify a campsite and one to seven nights.")
    mode = setup["mode"]
    low, high = (1, 60) if mode in ("timed_entry", "opening") else (5, 120)
    if not _claim_delay(spotlight["claim_after"], low, high):
        raise ValueError("Spotlight claim delay is outside the product's range.")
    at = spotlight["at"]
    if type(at) not in (int, float) or not math.isfinite(at) or not 0 <= at <= 300:
        raise ValueError("Spotlight event must be between 0 and 300 seconds.")
    if mode in ("opening", "cancellation", "cart_return", "own_expiry"):
        _range(world, spotlight["site"], spotlight["date"], spotlight["nights"])
        facility = world["facilities"][world["sites"][spotlight["site"]]["facility"]]
        release = generators.camp_release(spotlight["date"], facility)
        if mode == "opening" and (
            release - world["base_time"] != at
            or generators.camp_release(generators.iso(spotlight["date"], spotlight["nights"] - 1), facility) != release
        ):
            raise ValueError("Opening profile must start just before the campground's actual block release.")
        if mode in ("cancellation", "cart_return", "own_expiry") and release >= _now(world):
            raise ValueError("A held or booked site must already have been released.")
        if mode in ("cart_return", "own_expiry") and release > _now(world, at) - 900:
            raise ValueError("An expiring hold must start after the campground opens.")
        if _now(world, at) >= generators.local_time(spotlight["date"], 12):
            raise ValueError("The spotlight must be before arrival.")
    if mode == "timed_entry" and generators.ticket_release(spotlight["date"], True) - world["base_time"] != at:
        raise ValueError("Timed entry profile must start just before the actual night-before release.")
    for key in ("inventory", "ticket_inventory", "cart", "reservations", "favorites"):
        if not isinstance(setup[key], list):
            raise ValueError(f"Setup {key} must be a list.")
    if setup["visitor_email"] is not None and (
        not isinstance(setup["visitor_email"], str) or EMAIL.fullmatch(setup["visitor_email"]) is None
    ):
        raise ValueError("Opening visitor email must be a valid address.")


def create_world(scenario, rng):
    try:
        return _create_world(scenario, rng)
    except (TypeError, KeyError, OverflowError) as problem:
        raise ValueError("Invalid reservation setup.") from problem


def _create_world(scenario, rng):
    defaults = scenario.get("setup", {})
    if not isinstance(defaults, dict):
        raise ValueError("Setup must be an object.")
    setup = generators.make_setup(rng, **defaults)
    origin = _iso_date(setup["calendar_start"])
    visitor = generators.customer(rng)
    if setup["visitor_email"] is not None:
        visitor["email"] = setup["visitor_email"].lower()
    outside = visitor | {"id": "acct-others", "email": "campers@example.test", "wallet": [], "password": ""}
    world = {
        "base_time": setup["base_time"],
        "calendar_start": origin,
        "schedule_key": rng.getrandbits(63),
        "initial": {key: setup[key] for key in ("view", "facility", "ticket", "display_date")},
        "facilities": generators.facilities(rng),
        "sites": generators.campsites(rng),
        "ticket_types": generators.ticket_types(),
        "accounts": {visitor["id"]: visitor, outside["id"]: outside},
        "viewer": visitor["id"] if setup["signed_in"] else None,
        "cart": {},
        "alerts": {},
        "notifications": [],
        "favorites": {},
        "next_item": rng.randrange(21000, 58000),
        "next_booking": rng.randrange(200000, 760000),
        "next_alert": rng.randrange(8500, 22000),
        "next_account": 3000,
        "next_notice": 31000,
        "next_competitor_booking": 89000,
        "last_confirmation": {},
        "receipt": {},
        "competitors": {},
        "profile": {"mode": setup["mode"], **setup["spotlight"]},
    }
    rtcore.init(world, scenario, PARAMS, EVENTS)
    if any(type(world["params"][key]) is not bool for key in ("announce_alerts", "auto_claim", "ambient_activity")):
        raise ValueError("Announcement and activity parameters must be boolean.")
    _validate_setup(setup, world)
    forced = {}
    for override in setup["inventory"]:
        if not isinstance(override, dict) or set(override) != {"site", "date", "states"}:
            raise ValueError("Use site, date and states for an inventory override.")
        states = override["states"]
        if not isinstance(states, str) or not states or set(states) - set("ARXW"):
            raise ValueError("Inventory states must be a string of A, R, X or W.")
        site, day = override["site"], override["date"]
        if site not in world["sites"] or not 0 <= _index(world, day) <= DAYS - len(states):
            raise ValueError("Inventory override outside the calendar.")
        facility = world["facilities"][world["sites"][site]["facility"]]
        for offset, state in enumerate(states):
            night = generators.iso(day, offset)
            if state in "AR" and not generators.camp_release(night, facility) < _now(world) < generators.local_time(night, 12):
                raise ValueError("An available or reserved night must be released and before check-in.")
            if (site, night) in forced:
                raise ValueError("Overlapping inventory overrides.")
            forced[site, night] = state
    profile = world["profile"]
    mode, site, day, nights, at = (profile[key] for key in ("mode", "site", "date", "nights", "at"))
    if mode in ("opening", "cancellation", "cart_return", "own_expiry"):
        for offset in range(nights):
            key = (site, generators.iso(day, offset))
            if key in forced:
                raise ValueError("The spotlight already sets those nights.")
            forced[key] = "N" if mode == "opening" else "A"
    world["calendar"], world["outside_bookings"] = generators.site_calendar(
        rng, world["sites"], world["facilities"], origin, DAYS, _now(world), mode, forced
    )
    for booking in world["outside_bookings"].values():
        world["competitors"].setdefault(booking["owner"], {"id": booking["owner"], "kind": "camper"})
    world["reservations"] = generators.historical_reservations(rng, visitor, world["facilities"], world["sites"], _now(world))
    world["tickets"] = generators.ticket_inventory(rng, world["ticket_types"], origin, DAYS, _now(world))
    if mode == "timed_entry":
        stock = _ticket_slot(world, profile["ticket"], day, profile["slot"])
        stock["available"][profile["slot"]] = 0
    if mode == "cancellation":
        index = _range(world, site, day, nights)
        created = max(generators.camp_release(day, world["facilities"][world["sites"][site]["facility"]]), _now(world) - generators.DAY)
        reservation = f"bk-{site}-{index:03d}-1"
        world["outside_bookings"][reservation] = {
            "id": reservation,
            "owner": outside["id"],
            "site": site,
            "date": day,
            "nights": nights,
            "state": "Confirmed",
            "created_at": created,
            "updated_at": created,
        }
        _set_cells(world, site, index, "R" * nights)
        profile["reservation"] = reservation
        delay = profile["claim_after"] or _draw_delay(world, "camp_claim_delay", 5, 120, site, day, at)
        _schedule(world, at, "CAMPER_CANCELS", {"reservation": reservation, "claim_after": delay})
        if setup["profile_alert"]:
            _install_alert(world, visitor["id"], "camp", world["sites"][site]["facility"], day, generators.iso(day, nights - 1))
    if mode in ("cart_return", "own_expiry"):
        owner = visitor["id"] if mode == "own_expiry" else outside["id"]
        line = _make_line(world, owner, at - world["params"]["hold_duration"], site=site, day=day, nights=nights)
        line["state"] = "Details" if setup["view"] == "details" else "In Cart"
        line["booked_after_window"] = (
            generators.camp_release(generators.iso(day, nights - 1), world["facilities"][line["facility"]]) > line["created_at"]
        )
        _set_cells(world, site, _range(world, site, day, nights), "R" * nights)
        profile["item"] = line["id"]
    _stage_account(world, setup, visitor)
    _schedule_releases(world)
    if world["params"]["ambient_activity"]:
        _schedule_ambient(world, rng)
    return world


def _stage_account(world, setup, visitor):
    """Install earlier activity without adding commands or events to the episode log."""
    seen = set()
    for override in setup["ticket_inventory"]:
        key = (override["ticket"], override["date"], override["slot"])
        stock = _ticket_slot(world, *key)
        slot = key[2]
        released = 3 * int(stock["advanced"]) + 2 * int(stock["evening"])
        if key in seen or not _is_int(override["available"], 0, stock["capacity"][slot] * released // 5):
            raise ValueError("Invalid or overlapping ticket inventory override.")
        seen.add(key)
        stock["available"][slot] = override["available"]

    owner = visitor["id"]
    for listing in setup["favorites"]:
        if not any(listing in world[key] for key in ("facilities", "sites", "ticket_types")):
            raise ValueError("Opening favorite is not a listing.")
    if setup["favorites"]:
        world["favorites"][owner] = list(dict.fromkeys(setup["favorites"]))

    for entry in setup["reservations"]:
        age = entry.get("age", 600)
        if not _is_int(age, 1, 366 * generators.DAY):
            raise ValueError("An opening reservation must have a valid booking age.")
        created_at = _now(world) - age
        fields = _stage_selection(world, owner, entry, created_at)
        if _itinerary_end(world, fields) <= _now(world):
            raise ValueError("An opening reservation must have a future itinerary end.")
        booking = _make_booking(world, fields, created_at, visitor["wallet"][0]["label"])
        _schedule_completion(world, booking)

    for entry in setup["cart"]:
        remaining = entry.get("remaining", world["params"]["hold_duration"])
        stage = entry.get("state", "In Cart")
        duration = world["params"]["hold_duration"]
        if stage not in ACTIVE_CART or not _is_int(remaining, 1, duration):
            raise ValueError("Invalid opening cart state or hold time.")
        created = remaining - duration
        fields = _stage_selection(world, owner, entry, _now(world, created))
        line = _make_line(
            world,
            owner,
            created,
            site=fields["site"],
            day=fields["date"],
            nights=fields["nights"],
            ticket=fields["ticket"],
            slot=fields["slot"],
        )
        line.update(fields, state=stage)


def _stage_selection(world, owner, entry, created_at):
    site, day, nights = entry.get("site"), entry["date"], entry.get("nights", 1)
    ticket, slot = entry.get("ticket"), entry.get("slot")
    fields = _line_fields(world, owner, site=site, day=day, nights=nights, ticket=ticket, slot=slot)
    size = entry.get("size", 1)
    if site is not None:
        index = _range(world, site, day, nights)
        facility = world["facilities"][fields["facility"]]
        opens = generators.camp_release(day, facility)
        cutoff = generators.local_time(day, 12) - facility["cutoff_hours"] * 3600
        cells = world["calendar"][site][index : index + nights]
        if ticket is not None or slot is not None or not opens <= created_at < cutoff or set(cells) - set("ANX"):
            raise ValueError("Opening campsite occupancy conflicts with inventory.")
        if any(state == "X" and _now(world) < generators.local_time(generators.iso(day, offset), 12) for offset, state in enumerate(cells)):
            raise ValueError("Opening stay contains a closed night.")
        _set_cells(world, site, index, "R" * nights)
        fields["booked_after_window"] = created_at < generators.camp_release(generators.iso(day, nights - 1), facility)
        limit = world["sites"][site]["people"]
    else:
        stock = _ticket_slot(world, ticket, day, slot)
        if (
            nights != 1
            or stock["available"][slot] < 1
            or not generators.ticket_release(day, False) <= created_at < _entry_time(world, ticket, day, slot)
        ):
            raise ValueError("Opening ticket occupancy conflicts with inventory.")
        stock["available"][slot] -= 1
        limit = 1
    if not _is_int(size, 1, limit):
        raise ValueError("Opening party size exceeds occupancy.")
    return fields | {"size": size}


def _schedule_ambient(world, rng):
    """A few ordinary transactions in the represented area over five minutes."""
    start = world["initial"]["display_date"]
    first = max(0, _index(world, start))
    last = min(DAYS - 2, first + 20)
    focus = world["profile"]
    candidates = [
        booking
        for booking in world["outside_bookings"].values()
        if booking["site"] != focus["site"]
        and start <= booking["date"] <= generators.iso(world["calendar_start"], last)
        and generators.local_time(booking["date"], 12) > _now(world) + 300
        and booking["created_at"] < _now(world) - 120
    ]
    bursts = [rng.uniform(18, 52), rng.uniform(99, 155), rng.uniform(224, 270)]
    for booking, at in zip(rng.sample(candidates, min(len(candidates), 3)), bursts, strict=False):
        delay = None if rng.random() < 0.45 else _draw_delay(world, "camp_claim_delay", 5, 120, booking["id"])
        _schedule(world, round(at, 2), "CAMPER_CANCELS", {"reservation": booking["id"], "claim_after": delay})
    options = []
    for site, row in world["calendar"].items():
        if site == focus["site"]:
            continue
        for index in range(first, last + 1):
            if row[index] == "A":
                nights = 2 if row[index + 1] == "A" else 1
                options.append((site, index, nights))
    if world["params"]["auto_claim"]:
        for i, (site, index, nights) in enumerate(rng.sample(options, min(len(options), 9))):
            at = round(bursts[i % len(bursts)] + rng.uniform(2, 25), 2)
            _soon_camp_claim(world, at, site, generators.iso(world["calendar_start"], index), nights, 0)


def _schedule_releases(world):
    release_groups = defaultdict(list)
    for facility in world["facilities"].values():
        if facility["kind"] != "camp":
            continue
        for i in range(DAYS):
            day = generators.iso(world["calendar_start"], i)
            at = generators.camp_release(day, facility) - world["base_time"]
            if at >= 0:
                release_groups[facility["id"], at].append(day)
    for (facility, at), dates in release_groups.items():
        _schedule(world, at, "CAMPGROUND_WINDOW_OPENS", {"facility": facility, "dates": dates}, -20)
    for ticket, days in world["tickets"].items():
        for day in days:
            for evening in (False, True):
                at = generators.ticket_release(day, evening) - world["base_time"]
                if at >= 0:
                    _schedule(world, at, "TICKET_BATCH_OPENS", {"ticket": ticket, "date": day, "evening": evening}, -20)
    for index in range(DAYS):
        day = generators.iso(world["calendar_start"], index)
        at = generators.local_time(day, 12) - world["base_time"]
        if at > 0:
            _schedule(world, at, "CAMP_ARRIVAL_CUTOFF", {"date": day}, -25)


def _soon_camp_claim(world, at, site, day, nights, delay):
    if world["params"]["auto_claim"] and delay is not None:
        _schedule(world, at + delay, "CAMPER_BOOKS", {"site": site, "date": day, "nights": nights}, 20)


def _soon_tickets_claim(world, at, ticket, day, slot, count, delay):
    if world["params"]["auto_claim"] and delay is not None:
        _schedule(
            world,
            at + delay,
            "VISITORS_BOOK",
            {
                "ticket": ticket,
                "date": day,
                "slot": slot,
                "count": count,
            },
            30,
        )


def _available(world, at, kind, identifier, day, nights, reason, slot=None):
    rtcore.note(
        world,
        at,
        "INVENTORY_AVAILABLE",
        {
            "kind": kind,
            "id": identifier,
            "date": day,
            "nights": nights,
            "slot": slot,
            "reason": reason,
        },
    )
    if reason != "cancellation" or not world["params"]["announce_alerts"]:
        return
    site = world["sites"].get(identifier) if kind == "camp" else None
    end = generators.iso(day, nights - 1)
    listeners = []
    for alert in world["alerts"].values():
        if (
            alert["kind"] != kind
            or alert["listing"] != (site["facility"] if site else identifier)
            or alert["date"] > end
            or alert["end"] < day
        ):
            continue
        if site:
            equipment = alert["equipment"]
            if site["people"] < alert["people"] or (equipment and site["equipment"].get(equipment, -1) < alert["length"]):
                continue
        elif alert["slot"] is not None and alert["slot"] != slot:
            continue
        listeners.append(alert)
    others = 24 + _stable(world["schedule_key"], identifier, day, slot) % (413 if site and site["facility"] == generators.CAMP else 96)
    for alert in listeners:
        first = max(day, alert["date"])
        last = min(end, alert["end"])
        _schedule(
            world,
            at + world["params"]["alert_delay"],
            "ALERT_DELIVERED",
            {
                "alert": alert["id"],
                "site": identifier if site else None,
                "date": first,
                "nights": generators.day_index(last, first) + 1,
                "slot": slot,
                "audience": len(listeners) + others,
            },
            10,
        )


def _release_site(world, at, site, day, nights, reason, keep=()):
    facility = world["facilities"][world["sites"][site]["facility"]]
    index = _range(world, site, day, nights)
    for offset in range(nights):
        night = generators.iso(day, offset)
        if night in keep:
            continue
        now = _now(world, at)
        if now >= generators.local_time(night, 12):
            state = "X"
        else:
            state = "A" if generators.camp_release(night, facility) <= now else "N"
        _set_cells(world, site, index + offset, state)
    opened = None
    for offset in range(nights + 1):
        night = generators.iso(day, offset)
        free = offset < nights and night not in keep and world["calendar"][site][index + offset] == "A"
        if free and opened is None:
            opened = offset
        if not free and opened is not None:
            _available(world, at, "camp", site, generators.iso(day, opened), offset - opened, reason)
            opened = None


def _release_line(world, line, at, state, reason):
    line.update(state=state, updated_at=_now(world, at))
    if line["kind"] == "camp":
        _release_site(world, at, line["site"], line["date"], line["nights"], reason)
    else:
        stock = _ticket_slot(world, line["ticket"], line["date"], line["slot"])
        stock["available"][line["slot"]] += 1
        _available(world, at, "ticket", line["ticket"], line["date"], 1, reason, line["slot"])


def _camp_release(world, args, at):
    facility = args["facility"]
    changed = False
    focus = world["profile"]
    for site_id, site in world["sites"].items():
        if site["facility"] != facility:
            continue
        opened = []
        row = list(world["calendar"][site_id])
        for day in args["dates"]:
            index = _index(world, day)
            if row[index] == "N":
                row[index] = "A"
                opened.append(day)
        if not opened:
            continue
        changed = True
        world["calendar"][site_id] = "".join(row)
        group = opened[0]
        last = group
        for day in opened[1:]:
            if day != generators.iso(last, 1):
                _available(world, at, "camp", site_id, group, generators.day_index(last, group) + 1, "opening")
                group = day
            last = day
        _available(world, at, "camp", site_id, group, generators.day_index(last, group) + 1, "opening")
        focused = focus["mode"] == "opening" and site_id == focus["site"] and focus["date"] in opened
        if focused:
            delay = focus["claim_after"] or _draw_delay(world, "release_claim_delay", 1, 60, site_id, focus["date"])
            _soon_camp_claim(world, at, site_id, focus["date"], focus["nights"], delay)
        elif len(opened) > 2 and facility == generators.CAMP:
            # Heavy demand for the start of a new block. Other dates see smaller bursts.
            first = opened[0]
            delay = _draw_delay(world, "release_claim_delay", 1, 60, site_id, first)
            _soon_camp_claim(world, at, site_id, first, 2, delay)
            if _stable(world["schedule_key"], site_id, first) % 4 == 0 and opened[-1] == generators.iso(opened[-2], 1):
                _soon_camp_claim(world, at, site_id, opened[-2], 2, delay + 14)
    return changed


def _ticket_batch(world, args, at):
    ticket, day, evening = (args[key] for key in ("ticket", "date", "evening"))
    stock = world["tickets"][ticket][day]
    flag = "evening" if evening else "advanced"
    if stock[flag]:
        return False
    stock[flag] = True
    focus = world["profile"]
    for slot, total in enumerate(stock["capacity"]):
        batch = total * (2 if evening else 3) // 5
        stock["available"][slot] += batch
        _available(world, at, "ticket", ticket, day, 1, "opening", slot)
        center = _draw_delay(world, "ticket_claim_delay", 1, 60, ticket, day, slot, evening)
        focused = (
            evening and focus["mode"] == "timed_entry" and ticket == focus["ticket"] and day == focus["date"] and slot == focus["slot"]
        )
        if focused and focus["claim_after"] is not None:
            center = focus["claim_after"]
        # The beginning of the day sells substantially faster. Late slots can have a remainder.
        popular = slot <= 2 or focused
        final = min(60, center + (0 if popular else 10 + slot))
        demand = stock["available"][slot] if popular else max(1, int(batch * 0.82))
        wave = max(1, demand * 3 // 5)
        _soon_tickets_claim(world, at, ticket, day, slot, wave, round(final * 0.44, 2))
        if demand > wave:
            _soon_tickets_claim(world, at, ticket, day, slot, demand - wave, final)
    return True


def _apply_event(world, event, args, at):
    try:
        if event == "CAMPGROUND_WINDOW_OPENS":
            return _camp_release(world, args, at)
        if event == "CAMP_ARRIVAL_CUTOFF":
            index = _index(world, args["date"])
            affected = [site for site, row in world["calendar"].items() if row[index] in "AN"]
            for site in affected:
                _set_cells(world, site, index, "X")
            return bool(affected)
        if event == "TICKET_BATCH_OPENS":
            return _ticket_batch(world, args, at)
        if event == "CART_EXPIRES":
            line = world["cart"].get(args["item"])
            if not line or line["state"] not in ACTIVE_CART or line["expires_at"] != _now(world, at):
                return False, "This hold has already ended."
            _release_line(world, line, at, "Expired", "expiry")
            if line["kind"] == "camp" and line["owner"] == "acct-others":
                delay = world["profile"]["claim_after"] or _draw_delay(world, "camp_claim_delay", 5, 120, line["site"], line["date"], at)
                _soon_camp_claim(world, at, line["site"], line["date"], line["nights"], delay)
            return True
        if event == "RESERVATION_COMPLETES":
            booking = world["reservations"].get(args["reservation"])
            if not booking or booking["state"] != "Confirmed" or args["end"] != _itinerary_end(world, booking):
                return False, "This reservation has already ended or changed dates."
            booking.update(state="Completed", updated_at=_now(world, at))
            return True
        if event in ("CAMPER_CANCELS", "CAMP_CANCELLATION_POSTS"):
            booking = world["outside_bookings"].get(args["reservation"])
            if not booking or booking["state"] != "Confirmed" or _now(world, at) >= generators.local_time(booking["date"], 12):
                return False, "This reservation can no longer be cancelled."
            delay = args.get("claim_after")
            if not _claim_delay(delay, 5, 120):
                return False, "Invalid rebooking delay."
            site, day, nights = (booking[key] for key in ("site", "date", "nights"))
            args.update(site=site, date=day, nights=nights)
            if event == "CAMPER_CANCELS":
                _schedule(world, at, "CAMP_CANCELLATION_POSTS", args, 5)
                return True
            booking.update(state="Cancelled", updated_at=_now(world, at))
            _release_site(world, at, site, day, nights, "cancellation")
            _soon_camp_claim(world, at, site, day, nights, delay)
            return True
        if event in ("CAMPER_TRIES_TO_BOOK", "CAMPER_BOOKS"):
            site, day, nights = (args[key] for key in ("site", "date", "nights"))
            index = _range(world, site, day, nights)
            if event == "CAMPER_TRIES_TO_BOOK":
                _schedule(world, at, "CAMPER_BOOKS", args, 20)
                return True
            if world["calendar"][site][index : index + nights] != "A" * nights or _now(world, at) >= generators.local_time(day, 12):
                return False, "Another reservation has this stay or the dates are closed."
            _set_cells(world, site, index, "R" * nights)
            world["next_competitor_booking"] += 1
            identifier = f"bk-{site}-{index:03d}-{world['next_competitor_booking']}"
            args["reservation"] = identifier
            world["outside_bookings"][identifier] = {
                "id": identifier,
                "owner": "acct-others",
                "site": site,
                "date": day,
                "nights": nights,
                "created_at": _now(world, at),
                "updated_at": _now(world, at),
                "state": "Confirmed",
            }
            return True
        if event in ("VISITORS_TRY_TO_BOOK", "VISITORS_BOOK", "TIMED_ENTRY_CANCELS", "TICKET_CANCELLATION_POSTS"):
            ticket, day, slot = (args[key] for key in ("ticket", "date", "slot"))
            stock = _ticket_slot(world, ticket, day, slot)
            count = args.get("count", 1)
            if not _is_int(count, 1, 5000):
                return False, "Invalid ticket quantity."
            if event == "VISITORS_TRY_TO_BOOK":
                _schedule(world, at, "VISITORS_BOOK", args, 30)
                return True
            window = _entry_time(world, ticket, day, slot)
            if event == "VISITORS_BOOK":
                bought = min(stock["available"][slot], count)
                if not bought or _now(world, at) >= window:
                    return False, "No tickets remain."
                stock["available"][slot] -= bought
                args["purchased"] = bought
                return True
            sold = _other_tickets_sold(world, ticket, day, slot, stock)
            delay = args.get("claim_after")
            if sold < count or _now(world, at) > window - generators.DAY or not _claim_delay(delay):
                return False, "This ticket cannot be cancelled."
            if event == "TIMED_ENTRY_CANCELS":
                _schedule(world, at, "TICKET_CANCELLATION_POSTS", args, 6)
                return True
            stock["available"][slot] += count
            _available(world, at, "ticket", ticket, day, 1, "cancellation", slot)
            _soon_tickets_claim(world, at, ticket, day, slot, count, delay)
            return True
        if event == "ALERT_DELIVERED":
            alert = world["alerts"].get(args["alert"])
            if not alert or not world["params"]["announce_alerts"]:
                return False
            world["next_notice"] += 1
            world["notifications"].append(
                {
                    **args,
                    "id": f"nt-{world['next_notice']}",
                    "owner": alert["owner"],
                    "kind": alert["kind"],
                    "listing": alert["listing"],
                    "created_at": _now(world, at),
                }
            )
            return True
    except (KeyError, ValueError, TypeError):
        return False, "This inventory is unavailable."
    return False


def _other_tickets_sold(world, ticket, day, slot, stock):
    share = 3 * int(stock["advanced"]) + 2 * int(stock["evening"])
    total = stock["capacity"][slot] * share // 5 - stock["available"][slot]
    for line in world["cart"].values():
        if (line["ticket"], line["date"], line["slot"]) == (ticket, day, slot) and line["state"] in ACTIVE_CART:
            total -= 1
    for booking in world["reservations"].values():
        if (booking["ticket"], booking["date"], booking["slot"]) == (ticket, day, slot) and booking["state"] == "Confirmed":
            total -= 1
    return total


def advance(world, elapsed):
    rtcore.run(world, elapsed, _apply_event)


def terminal_reason(world):
    return None


def _entry_time(world, ticket, day, slot):
    hour = world["ticket_types"][ticket]["windows"][slot][0]
    return generators.local_time(day, hour, "mountain")


def _itinerary_end(world, booking):
    if booking["kind"] == "camp":
        return generators.local_time(generators.iso(booking["date"], booking["nights"]), 12)
    hour = world["ticket_types"][booking["ticket"]]["windows"][booking["slot"]][1]
    return generators.local_time(booking["date"], hour, "mountain")


def _schedule_completion(world, booking):
    end = _itinerary_end(world, booking)
    _schedule(world, end - world["base_time"], "RESERVATION_COMPLETES", {"reservation": booking["id"], "end": end}, -40)


def _login(world, command, _at):
    reject(world["viewer"] is not None, "already_signed_in", "You are already logged in.")
    email, password = command.get("email"), command.get("password")
    reject(
        not isinstance(email, str) or not isinstance(password, str) or not password,
        "invalid_login",
        "Enter your email address and password.",
    )
    account = next(
        (entry for entry in world["accounts"].values() if entry["email"] == email.strip().lower() and entry["password"] == password), None
    )
    reject(account is None, "invalid_login", "The email address or password is incorrect.")
    world["viewer"] = account["id"]
    return "You are logged in."


def _register(world, command, _at):
    reject(world["viewer"] is not None, "already_signed_in", "You are already logged in.")
    names = [command.get(key) for key in ("first", "last")]
    reject(
        any(not isinstance(name, str) or not 1 <= len(name.strip()) <= 50 for name in names),
        "name_required",
        "Enter your first and last name.",
    )
    email, password = command.get("email"), command.get("password")
    reject(
        not isinstance(email, str) or len(email) > 120 or EMAIL.fullmatch(email.strip()) is None,
        "invalid_email",
        "Enter a valid email address.",
    )
    email = email.strip().lower()
    reject(not isinstance(password, str) or not 8 <= len(password) <= 72, "invalid_password", "Use a password of 8 to 72 characters.")
    reject(
        any(account["email"] == email for account in world["accounts"].values()),
        "email_in_use",
        "An account already exists for this email.",
    )
    identifier = f"acct-{world['next_account']}"
    world["next_account"] += 1
    world["accounts"][identifier] = {
        "id": identifier,
        "first": names[0].strip(),
        "last": names[1].strip(),
        "email": email,
        "password": password,
        "phone": "",
        "postal": "",
        "international": False,
        "wallet": [],
    }
    world["viewer"] = identifier
    return "Your account has been created."


def _logout(world, _command, _at):
    _account(world)
    world["viewer"] = None
    return "You are logged out."


def _favorite(world, command, _at):
    account = _account(world)
    identifier = command.get("id")
    reject(
        not isinstance(identifier, str) or not any(identifier in world[key] for key in ("facilities", "sites", "ticket_types")),
        "listing_missing",
        "This listing could not be found.",
    )
    favorites = world["favorites"].setdefault(account["id"], [])
    if identifier in favorites:
        favorites.remove(identifier)
        return "Removed from favorites."
    favorites.append(identifier)
    return "Added to favorites."


def _set_alert(world, command, _at):
    account = _account(world)
    kind, identifier = command.get("kind"), command.get("id")
    day = command.get("date")
    end = command.get("end") or day
    people = command.get("people", 1)
    equipment = command.get("equipment", "")
    length = command.get("length", 0)
    slot = command.get("slot")
    first_index, last_index = _index(world, day), _index(world, end)
    today = generators.local_day(_now(world), "pacific" if kind == "camp" else "mountain")
    reject(
        not 0 <= first_index <= last_index < DAYS or day < today,
        "invalid_alert_dates",
        "Choose an arrival date or a valid range in the calendar.",
    )
    if kind == "camp":
        reject(
            not isinstance(identifier, str) or world["facilities"].get(identifier, {}).get("kind") != "camp",
            "listing_missing",
            "Choose a campground.",
        )
        reject(
            not _is_int(people, 1, 30)
            or not _is_int(length, 0, 60)
            or equipment not in ("", *generators.EQUIPMENT)
            or (equipment in ("", "Tent") and length)
            or slot is not None,
            "invalid_preferences",
            "Check the group size and equipment preferences.",
        )
    elif kind == "ticket":
        ticket = world["ticket_types"].get(identifier)
        reject(
            not ticket or not ticket["first"] <= day <= end <= ticket["last"] or day != end,
            "invalid_alert_dates",
            "Choose an arrival date during the season.",
        )
        reject(
            (slot is not None and not _is_int(slot, 0, len(ticket["windows"]) - 1)) or (people, equipment, length) != (1, "", 0),
            "invalid_preferences",
            "Choose a valid entry window.",
        )
    else:
        raise Refusal("listing_missing", "Choose a campground or a ticket type.")
    preferences = (account["id"], kind, identifier, day, end, people, equipment, length, slot)
    fields = ("owner", "kind", "listing", "date", "end", "people", "equipment", "length", "slot")
    reject(
        any(tuple(alert[key] for key in fields) == preferences for alert in world["alerts"].values()),
        "duplicate_alert",
        "You already have an availability alert for these preferences.",
    )
    _install_alert(world, *preferences)
    return "Your availability alert has been set."


def _validate_site(world, site, day, nights, at, held=None):
    index = _range(world, site, day, nights)
    place = world["sites"][site]
    facility = world["facilities"][place["facility"]]
    reject(
        _now(world, at) >= generators.local_time(day, 12) - facility["cutoff_hours"] * 3600,
        "arrival_cutoff",
        "The reservation cut-off for these dates has passed.",
    )
    old_range = ()
    if held and held["site"] == site:
        old_range = tuple(generators.iso(held["date"], i) for i in range(held["nights"]))
    cells = world["calendar"][site][index : index + nights]
    after_window = False
    for offset, state in enumerate(cells):
        night = generators.iso(day, offset)
        if night in old_range:
            after_window = after_window or generators.camp_release(night, facility) > _now(world, at)
            continue
        if state == "N":
            reject(offset == 0, "not_released", "This date is not yet available to reserve.")
            after_window = True
        else:
            reject(state != "A", "site_unavailable", "This campsite is no longer available for your selected dates.")
    return index, after_window


def _start_hold_note(world, line, at):
    rtcore.note(
        world,
        at,
        "HOLD_STARTED",
        {
            "item": line["id"],
            "kind": line["kind"],
            "id": line["site"] or line["ticket"],
            "date": line["date"],
            "expires_at": line["expires_at"],
        },
    )


def _check_summer_limit(world, owner, day, nights, exclude=None):
    proposed = generators.summer_nights(day, nights)
    if not proposed:
        return
    year = day[:4]
    relevant = _cart(world, owner) + [
        item for item in world["reservations"].values() if item["owner"] == owner and item["state"] in ("Confirmed", "Completed")
    ]
    for item in relevant:
        if item["kind"] == "camp" and item["date"].startswith(year) and item["id"] != exclude:
            proposed.update(generators.summer_nights(item["date"], item["nights"]))
    reject(len(proposed) > 7, "summer_camp_limit", "There is a seven-night camping limit from May 1 through September 14.")


def _add_campsite(world, command, at):
    account = _account(world)
    site, day, nights = (command[key] for key in ("site", "date", "nights"))
    reject(
        sum(line["kind"] == "camp" for line in _cart(world)) >= 2, "camp_limit", "You can add up to two campsite reservations per visit."
    )
    index, after_window = _validate_site(world, site, day, nights, at)
    _check_summer_limit(world, account["id"], day, nights)
    line = _make_line(world, account["id"], at, site=site, day=day, nights=nights)
    line["booked_after_window"] = after_window
    _set_cells(world, site, index, "R" * nights)
    _start_hold_note(world, line, at)
    return "Your campsite is held for 15 minutes."


def _request_ticket(world, command, at):
    account = _account(world)
    ticket, day, slot = (command[key] for key in ("ticket", "date", "slot"))
    stock = _ticket_slot(world, ticket, day, slot)
    reject(_now(world, at) >= _entry_time(world, ticket, day, slot), "entry_cutoff", "This entry window is already closed.")
    existing = sum(
        item["owner"] == account["id"] and item["kind"] == "ticket" and item["date"] == day
        for item in _cart(world) + [entry for entry in world["reservations"].values() if entry["state"] in ("Confirmed", "Completed")]
    )
    reject(existing > 0, "daily_ticket_limit", "You may reserve one timed entry ticket per account per day.")
    reject(stock["available"][slot] < 1, "ticket_unavailable", "This entry window no longer has tickets available.")
    line = _make_line(world, account["id"], at, day=day, ticket=ticket, slot=slot)
    stock["available"][slot] -= 1
    _start_hold_note(world, line, at)
    return "Your ticket is held for 15 minutes."


def _owned_line(world, item):
    account = _account(world)
    line = world["cart"].get(item)
    reject(
        not line or line["owner"] != account["id"] or line["state"] not in ACTIVE_CART, "hold_ended", "This item is no longer in your cart."
    )
    return line


def _validate_contact(value):
    reject(not isinstance(value, dict) or set(value) != set(CONTACT), "contact_required", "Enter all required Group Leader Details.")
    reject(
        type(value["international"]) is not bool or any(not isinstance(value[key], str) for key in CONTACT[:-1]),
        "contact_required",
        "Enter all required Group Leader Details.",
    )
    data = {key: value[key].strip() for key in CONTACT[:-1]} | {"international": value["international"]}
    reject(any(not 1 <= len(data[key]) <= 50 for key in ("first", "last")), "name_required", "Enter a first and last name.")
    reject(len(data["email"]) > 120 or EMAIL.fullmatch(data["email"]) is None, "invalid_email", "Enter a valid email address.")
    digits = re.sub(r"\D", "", data["phone"])
    valid_phone = 7 <= len(digits) <= 15 if data["international"] else len(digits) == 10 or len(digits) == 11 and digits[0] == "1"
    reject(
        len(data["phone"]) > 30 or re.fullmatch(r"[+0-9(). \-]+", data["phone"]) is None or not valid_phone,
        "invalid_phone",
        "Enter a valid phone number.",
    )
    postal = data["postal"]
    valid_postal = re.fullmatch(r"[\w -]{1,16}", postal) if data["international"] else re.fullmatch(r"\d{5}(?:-\d{4})?", postal)
    reject(not valid_postal, "invalid_postal", "Enter a valid postal code.")
    return data


def _save_details(world, command, at):
    line = _owned_line(world, command.get("item"))
    info = _validate_contact(command.get("contact"))
    size = command.get("size")
    maximum = world["sites"][line["site"]]["people"] if line["kind"] == "camp" else 1
    reject(not _is_int(size, 1, maximum), "invalid_group_size", f"Group size must be between 1 and {maximum}.")
    same = command.get("same_group", False)
    reject(type(same) is not bool or same and line["kind"] != "camp", "invalid_group_size", "Check the group size selection.")
    if same:
        camping = [item for item in _cart(world) if item["kind"] == "camp"]
        reject(
            any(size > world["sites"][item["site"]]["people"] for item in camping),
            "group_too_large",
            "This group size exceeds the capacity of another campsite in your cart.",
        )
        for item in camping:
            item.update(size=size, updated_at=_now(world, at))
    line.update(contact=info, size=size, state="In Cart", updated_at=_now(world, at))
    return "Order details saved."


def _swap_site(world, line, command, at):
    site, day, nights = (command[key] for key in ("site", "date", "nights"))
    index, after_window = _validate_site(world, site, day, nights, at, held=line)
    place = world["sites"][site]
    reject(place["facility"] != line["facility"], "different_facility", "Choose a campsite at the same campground.")
    reject(line["size"] > place["people"], "group_too_large", "The new site is too small for your group.")
    reject((line["site"], line["date"], line["nights"]) == (site, day, nights), "no_change", "Choose different campsites or dates.")
    _check_summer_limit(world, line["owner"], day, nights, line["id"])
    changes = {
        "site": site,
        "date": day,
        "nights": nights,
        "price": place["nightly"] * nights,
        "booked_after_window": after_window,
        "updated_at": _now(world, at),
    }
    return site, day, nights, index, changes


def _commit_swap(world, line, at, site, day, nights, index, changes):
    kept = [generators.iso(day, offset) for offset in range(nights)] if line["site"] == site else []
    _release_site(world, at, line["site"], line["date"], line["nights"], "change", kept)
    _set_cells(world, site, index, "R" * nights)
    line.update(changes)


def _modify_campsite(world, command, at):
    line = _owned_line(world, command.get("item"))
    reject(line["kind"] != "camp", "not_a_campsite", "This item does not contain a campsite.")
    site, day, nights, index, changes = _swap_site(world, line, command, at)
    _commit_swap(world, line, at, site, day, nights, index, changes | {"state": "Details"})
    return "Your campsite selection has been updated."


def _remove_item(world, command, at):
    line = _owned_line(world, command.get("item"))
    _release_line(world, line, at, "Removed", "removal")
    return "Item removed from your cart."


def _payment_label(world, command, account):
    method, card = command.get("method"), command.get("card")
    if method == "saved":
        saved = next((entry for entry in account["wallet"] if entry["id"] == card), None)
        reject(saved is None, "payment_required", "Select a payment method.")
        return saved["label"]
    reject(method != "new" or not isinstance(card, dict), "payment_required", "Enter a payment method.")
    name, number, month, year, security = (card.get(key) for key in ("name", "number", "month", "year", "security"))
    reject(not isinstance(name, str) or not 2 <= len(name.strip()) <= 100, "card_name_required", "Enter the name on the card.")
    number = re.sub(r"[ -]", "", number) if isinstance(number, str) else ""
    reject(re.fullmatch(r"[0-9]{13,19}", number) is None, "invalid_card_number", "Enter a valid card number.")
    digits = [int(digit) for digit in reversed(number)]
    total = sum(digit if i % 2 == 0 else digit * 2 - (9 if digit > 4 else 0) for i, digit in enumerate(digits))
    reject(not total or total % 10 != 0, "invalid_card_number", "Enter a valid card number.")
    current = datetime.fromtimestamp(_now(world), timezone.utc)
    reject(
        not _is_int(month, 1, 12) or not _is_int(year, current.year, current.year + 15) or (year, month) < (current.year, current.month),
        "expired_card",
        "Enter a valid expiration date.",
    )
    reject(
        not isinstance(security, str) or re.fullmatch(r"[0-9]{3,4}", security) is None,
        "invalid_security_code",
        "Enter the card security code.",
    )
    return f"Card ending in {number[-4:]}"


def _pay(world, command, at):
    account = _account(world)
    lines = _cart(world)
    reject(
        not lines or any(line["state"] != "In Cart" for line in lines),
        "order_details_required",
        "Complete the order details for each item before paying.",
    )
    card = _payment_label(world, command, account)
    confirmed = []
    total = 0
    for line in lines:
        booking = _make_booking(world, line, _now(world, at), card)
        identifier = booking["id"]
        _schedule_completion(world, booking)
        line.update(state="Purchased", updated_at=_now(world, at))
        confirmed.append(identifier)
        total += booking["price"] + booking["fee"]
        rtcore.note(
            world,
            at,
            "RESERVATION_CONFIRMED",
            {
                "reservation": identifier,
                "item": line["id"],
                "kind": line["kind"],
                "id": line["site"] or line["ticket"],
                "date": line["date"],
            },
        )
    world["last_confirmation"][account["id"]] = confirmed
    world["receipt"][account["id"]] = {
        "id": f"receipt-{confirmed[0]}",
        "email": lines[0]["contact"]["email"],
        "created_at": _now(world, at),
        "bookings": confirmed[:],
        "total": total,
        "card": card,
    }
    return "Your reservation is confirmed."


def _make_booking(world, line, created_at, card):
    world["next_booking"] += 1
    identifier = f"CF-{world['next_booking']}"
    fields = (
        "owner",
        "kind",
        "facility",
        "site",
        "date",
        "nights",
        "ticket",
        "slot",
        "price",
        "fee",
        "contact",
        "size",
        "booked_after_window",
    )
    booking = {key: deepcopy(line[key]) for key in fields}
    booking.update(
        id=identifier,
        hold=line.get("id"),
        state="Confirmed",
        card=card,
        refund=0,
        change_fee=0,
        created_at=created_at,
        updated_at=created_at,
    )
    world["reservations"][identifier] = booking
    return booking


def _get_booking(world, identifier):
    account = _account(world)
    booking = world["reservations"].get(identifier)
    reject(
        not booking or booking["owner"] != account["id"] or booking["state"] != "Confirmed",
        "booking_unavailable",
        "This reservation cannot be changed or cancelled.",
    )
    return booking


def _cancel_booking(world, command, at):
    booking = _get_booking(world, command.get("reservation"))
    refund = 0
    if booking["kind"] == "ticket":
        deadline = _entry_time(world, booking["ticket"], booking["date"], booking["slot"]) - generators.DAY
        reject(_now(world, at) > deadline, "cancellation_cutoff", "Timed entry tickets can be cancelled up to 24 hours before entry.")
        stock = _ticket_slot(world, booking["ticket"], booking["date"], booking["slot"])
        stock["available"][booking["slot"]] += 1
        _available(world, at, "ticket", booking["ticket"], booking["date"], 1, "cancellation", booking["slot"])
    else:
        checkin = generators.local_time(booking["date"], 12)
        reject(_now(world, at) >= checkin, "cancellation_cutoff", "This reservation's cancellation cut-off has passed.")
        facility = world["facilities"][booking["facility"]]
        late = checkin - _now(world, at) <= facility["cancellation_hours"] * 3600
        service_fee = 1000 + (world["sites"][booking["site"]]["nightly"] if late else 0)
        refund = 0 if late and booking["nights"] == 1 else max(0, booking["price"] - service_fee)
        _release_site(world, at, booking["site"], booking["date"], booking["nights"], "cancellation")
    booking.update(state="Cancelled", refund=refund, updated_at=_now(world, at))
    return "Your reservation has been cancelled."


def _change_booking(world, command, at):
    booking = _get_booking(world, command.get("reservation"))
    reject(booking["kind"] != "camp", "ticket_nontransferable", "Timed entry tickets cannot be changed or transferred.")
    reject(_now(world, at) >= generators.local_time(booking["date"], 0), "change_cutoff", "This reservation has already begun.")
    reject(
        booking["booked_after_window"] and _now(world, at) < booking["created_at"] + 18 * generators.DAY,
        "change_wait",
        "This reservation can be changed 18 days after it was booked.",
    )
    site, day, nights, index, changes = _swap_site(world, booking, command, at)
    overlaps = day < generators.iso(booking["date"], booking["nights"]) and booking["date"] < generators.iso(day, nights)
    _commit_swap(world, booking, at, site, day, nights, index, changes | {"change_fee": booking["change_fee"] + (0 if overlaps else 1000)})
    _schedule_completion(world, booking)
    return "Your reservation has been changed."


_HANDLERS = {
    "log_in": _login,
    "create_account": _register,
    "log_out": _logout,
    "favorite": _favorite,
    "set_alert": _set_alert,
    "add_campsite": _add_campsite,
    "request_ticket": _request_ticket,
    "save_details": _save_details,
    "modify_campsite": _modify_campsite,
    "remove_item": _remove_item,
    "pay": _pay,
    "cancel_booking": _cancel_booking,
    "change_booking": _change_booking,
}


def _recordable(command):
    logged = deepcopy(command)
    if "password" in logged:
        logged["password"] = "[redacted]"
    if logged.get("operation") == "pay" and isinstance(logged.get("card"), dict):
        number = str(logged["card"].get("number", ""))
        logged["card"] = {"last_four": re.sub(r"\D", "", number)[-4:]}
    return logged


def apply_command(world, command, elapsed):
    if not isinstance(command, dict):
        command = {}
    operation = command.get("operation")
    at = max(elapsed, world["elapsed"])
    try:
        handler = _HANDLERS.get(operation) if isinstance(operation, str) else None
        reject(handler is None, "unknown_operation", "This action is unavailable.")
        result = handler(world, command, at)
    except Refusal as problem:
        return rtcore.command_result(world, at, _recordable(command), False, str(problem), problem.code)
    except (ValueError, TypeError, KeyError):
        return rtcore.command_result(
            world, at, _recordable(command), False, "Check the dates and the information you entered, then try again.", "invalid_input"
        )
    return rtcore.command_result(world, at, _recordable(command), True, result)


def _visible_records(items, owner, omit=()):
    return [{key: value for key, value in entry.items() if key not in ("owner", *omit)} for entry in items if entry["owner"] == owner]


def public_world(world):
    owner = world["viewer"]
    account = world["accounts"].get(owner)
    active = _cart(world)
    expiries = [item["expires_at"] for item in active]
    clock_now = _now(world)
    just_ended = max(
        (line for line in world["cart"].values() if line["owner"] == owner and line["state"] == "Expired"),
        key=lambda line: line["updated_at"],
        default=None,
    )
    return {
        "initial": world["initial"],
        "calendar_start": world["calendar_start"],
        "calendar_days": DAYS,
        "facilities": world["facilities"],
        "sites": list(world["sites"].values()),
        "calendar": world["calendar"],
        "ticket_types": world["ticket_types"],
        "tickets": world["tickets"],
        "account": {"id": owner, **_contact(account), "wallet": account["wallet"]} if account else None,
        "favorites": world["favorites"].get(owner, []),
        "cart": _visible_records(active, owner),
        "last_expired": {"id": just_ended["id"], "at": just_ended["updated_at"]} if just_ended else None,
        "reservations": _visible_records(world["reservations"].values(), owner),
        "last_confirmation": world["last_confirmation"].get(owner, []),
        "receipt": world["receipt"].get(owner),
        "alerts": _visible_records(world["alerts"].values(), owner),
        "notifications": _visible_records(world["notifications"][-200:], owner),
        "clock": {"now": clock_now, "hold_seconds": max(0, math.ceil(min(expiries) - clock_now)) if expiries else None},
    }
