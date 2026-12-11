"""Scenario setup, booking outcomes, and public-page policies shared by Campfinch's real tasks."""

from copy import copy
from datetime import date, timedelta


def camp(site, day, nights=1, **fields):
    return {"site": site, "date": day, "nights": nights, **fields}


def ticket(listing, day, slot):
    return {"ticket": listing, "date": day, "slot": slot}


def shift(day, days):
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


def inventory(stay, states=None):
    return {key: stay[key] for key in ("site", "date")} | {"states": states or "A" * stay["nights"]}


def next_event(rng, level):
    return 0 if level["static"] else level["lead"] + rng.randrange(-6, 7)


def edge(id, at, event, **args):
    return {"id": id, "at": at, "type": event, "args": args}


def other_camper(id, at, stay):
    return edge(id, at, "CAMPER_TRIES_TO_BOOK", **{key: stay[key] for key in ("site", "date", "nights")})


def other_visitors(id, at, selection):
    return edge(id, at, "VISITORS_TRY_TO_BOOK", **selection, count=150)


def outside_cancellation(id, at, stay, origin, *, following="A"):
    """Stage an outside reservation with its own exact range and schedule its cancellation.

    The calendar generator allocates an outside booking to each isolated reserved run.
    Free boundary nights keep this booking distinct from the neighboring reservations.
    """
    first = (date.fromisoformat(stay["date"]) - date.fromisoformat(origin)).days
    row = inventory(stay, "A" + "R" * stay["nights"] + following) | {"date": shift(stay["date"], -1)}
    reservation = f"bk-{stay['site']}-{first:03d}"
    return row, edge(id, at, "CAMPER_CANCELS", reservation=reservation, claim_after=None)


def watch_camp(gens, rng, level, mode, stay, at, base, origin, *, alert=False, timeline=(), competitive=True, **setup):
    """Use the engine's starter for a release, existing reservation, or held stay."""
    claim = level["reaction"] if competitive and not level["static"] else None
    config = gens.make_setup(
        rng,
        mode,
        facility=stay["site"].rsplit("-", 1)[0],
        display_date=stay["date"],
        base_time=base,
        calendar_start=origin,
        profile_alert=alert,
        spotlight={**stay, "at": at, "claim_after": claim},
        **setup,
    )
    return episode(
        config,
        [stay],
        closes=[at + claim if claim is not None else None],
        timeline=timeline,
        auto_claim=claim is not None,
    )


def reserve_other_sites(env, rng, case, facility, day):
    """Seed a sold-out trip date without hardcoding the generated campsite numbers."""
    setup = case["setup"]
    occupied = {setup["spotlight"]["site"], *(row["site"] for row in setup["inventory"])}
    preview = env.create_world(case, copy(rng))
    for site in preview["sites"].values():
        if site["facility"] == facility and site["id"] not in occupied:
            setup["inventory"].append(inventory(camp(site["id"], day), "R"))
    return case


def ensure_unreleased(env, rng, case, *stays):
    """Draw sites that open for online booking on the chosen date."""
    for attempt in range(64):
        preview = env.create_world(case, copy(rng))
        if all(status(preview, stay["site"], stay["date"]) == "N" for stay in stays):
            return case
        if attempt < 31:
            rng.getrandbits(64)
        else:
            rng.seed(rng.getrandbits(128))
    raise ValueError("The selected campsites did not have an online release.")


def draw_tent_sites(env, rng, case, requested):
    """Keep the seeded layout when the requested sites permit tents."""
    for attempt in range(64):
        sites = env.create_world(case, copy(rng))["sites"]
        if all("Tent" in sites[site]["equipment"] for site in requested):
            return sites
        if attempt < 31:
            rng.getrandbits(64)
        else:
            # Consecutive draws can keep generating the same site layout.
            rng.seed(rng.getrandbits(128))
    raise ValueError("Could not draw the requested campsites with tent access.")


def episode(setup, targets, *, closes=(), timeline=(), auto_claim=False, pay_by=None, extension=None):
    return {
        "params": {"ambient_activity": False, "auto_claim": auto_claim, "alert_delay": 0},
        "setup": setup,
        "timeline": list(timeline),
        "triggers": [],
        "facts": {"targets": targets, "closes": list(closes), "pay_by": pay_by, "extension": extension},
        "horizon": 300,
    }


def matches(record, selection):
    return all(record.get("slot") in value if key == "slots" else record.get(key) == value for key, value in selection.items())


def new_reservations(world):
    return [booking for booking in world["reservations"].values() if booking["owner"] == "acct-visitor" and booking["hold"] is not None]


def extension_reservation(world, created_at):
    return next(
        (
            booking
            for booking in world["reservations"].values()
            if booking["owner"] == "acct-visitor" and booking["hold"] is None and booking["created_at"] == created_at
        ),
        None,
    )


def evaluate(world, _env):
    """Confirm exactly the requested paid reservations, or an approved extension."""
    facts = world["facts"]
    wanted = facts["targets"]
    paid = new_reservations(world)
    extension = facts["extension"]
    if extension:
        booking = extension_reservation(world, extension["created_at"])
        original = extension["original"]
        if not booking or booking["state"] != "Confirmed":
            return {"resolved": False, "reason": "the original reservation is missing"}
        extended = original | {"nights": original["nights"] + wanted[0]["nights"]}
        if matches(booking, extended) and not paid:
            return {"resolved": True, "extended_existing_reservation": True}
        if not matches(booking, original):
            return {"resolved": False, "reason": "the first night no longer matches"}
    matched = [any(booking["state"] == "Confirmed" and matches(booking, target) for booking in paid) for target in wanted]
    pay_by = facts["pay_by"]
    in_time = pay_by is None or all(booking["created_at"] < world["base_time"] + pay_by for booking in paid)
    return {
        "resolved": all(matched) and len(paid) == len(wanted) and in_time,
        "requested_reservations": sum(matched),
        "paid_reservations": len(paid),
        "paid_before_expiry": in_time,
    }


def days(stay):
    return [shift(stay["date"], offset) for offset in range(stay["nights"])]


def status(world, site, day):
    offset = (date.fromisoformat(day) - date.fromisoformat(world["calendar_start"])).days
    row = world["calendar"].get(site, "")
    return row[offset] if 0 <= offset < len(row) else None


def free_camp(public, stay):
    return all(status(public, stay["site"], day) == "A" for day in days(stay))


def terminal_reason(world, env):
    facts = world["facts"]
    paid = new_reservations(world)
    if any(booking["kind"] == "ticket" and not any(matches(booking, target) for target in facts["targets"]) for booking in paid):
        return "bought_a_nonrefundable_ticket_for_the_wrong_visit"
    if facts["pay_by"] is not None and world["elapsed"] >= facts["pay_by"] and not evaluate(world, env)["resolved"]:
        return "the_original_cart_hold_expired_before_purchase"
    extension = facts["extension"]
    if extension:
        existing = extension_reservation(world, extension["created_at"])
        original = extension["original"]
        if not existing or existing["state"] == "Cancelled":
            return "the_original_night_was_cancelled"
        if matches(existing, original | {"nights": original["nights"] + facts["targets"][0]["nights"]}):
            return None
    owned = [line for line in world["cart"].values() if line["owner"] == "acct-visitor" and line["state"] in ("Details", "In Cart")] + [
        line for line in paid if line["state"] == "Confirmed"
    ]
    for target, closes in zip(facts["targets"], facts["closes"], strict=False):
        if closes is None or world["elapsed"] < closes:
            continue
        if "ticket" in target:
            stock = world["tickets"][target["ticket"]][target["date"]]["available"]
            remains = any(stock[slot] for slot in target["slots"])
            if not remains and not any(matches(line, target) for line in owned):
                return "another_visitor_took_the_entry_window"
        else:
            own_nights = {night for line in owned if line["site"] == target["site"] for night in days(line)}
            if any(status(world, target["site"], day) != "A" and day not in own_nights for day in days(target)):
                return "another_camper_took_a_required_night"
    return None


def add(stay):
    return {"operation": "add_campsite", **stay}


def request(selection):
    return {"operation": "request_ticket", **selection}


def remove(line):
    return {"operation": "remove_item", "item": line["id"]}


def details(line, size=None):
    return {"operation": "save_details", "item": line["id"], "contact": line["contact"], "size": line["size"] if size is None else size}


def wallet(public):
    account = public["account"]
    if account and account["wallet"]:
        return {"operation": "pay", "method": "saved", "card": account["wallet"][0]["id"]}
    return None


def complete_cart(public, elapsed, memory, *, size=None, delay=0):
    """Continue along the review, details and payment path for the held items."""
    if not public["cart"] or not public["account"]:
        return None
    memory.setdefault("seen_hold_at", elapsed)
    line = next((item for item in public["cart"] if item["state"] == "Details"), None)
    if line:
        if memory.get("details_sent") == line["id"]:
            return None
        memory["details_sent"] = line["id"]
        return details(line, size)
    if not memory.get("paid") and elapsed >= memory["seen_hold_at"] + delay:
        memory["paid"] = True
        return wallet(public)
    return None


def camp_purchase(public, elapsed, memory, stay, *, delay=0, size=None):
    if public["cart"]:
        return complete_cart(public, elapsed, memory, delay=delay, size=size)
    if stay and not memory.get("requested") and free_camp(public, stay):
        memory["requested"] = True
        return add(stay)
    return None


def alert_opening(public, facility, day, nights, *, site=None, rv_length=0, driveway=None):
    """Use the visible site and date in an alert, then check every requested night."""
    fitting_sites = {
        row["id"]
        for row in public["sites"]
        if row["facility"] == facility and row["equipment"].get("RV", 0) >= rv_length and (not driveway or row["driveway"] == driveway)
    }
    for notice in reversed(public["notifications"]):
        if notice["listing"] != facility or notice["date"] != day or not notice["site"]:
            continue
        stay = camp(notice["site"], day, nights)
        fits = stay["site"] in fitting_sites
        if fits and (site is None or stay["site"] == site) and free_camp(public, stay):
            return stay
    return None


def entry_windows(public, listing, day, arrival):
    """Find the available windows that contain the planned local arrival time."""
    stock = public["tickets"].get(listing, {}).get(day)
    if not stock:
        return []
    return [
        slot
        for slot, (start, end) in enumerate(public["ticket_types"][listing]["windows"])
        if start <= arrival < end and stock["available"][slot]
    ]
