"""Labelcrest: deterministic order, postage, batch, and carrier state."""

from collections import Counter, defaultdict
from copy import deepcopy
import json

from . import commands
from . import domain as d
from . import generators
from . import rtcore

domain = d

g = generators
ENV_ID = "labelcrest"
CLOCK_FIELDS = ("clock",)
STALE_MESSAGE = "This view is out of date. Review the current state and try again."
COMMANDS = commands.COMMANDS


def tuning(default, unit, minimum, maximum, doc):
    return {"default": default, "unit": unit, "min": minimum, "max": maximum, "class": "scenario", "doc": doc}


PARAMS = {
    "time_scale": {"default": 1, "unit": "product s per es", "class": "rule", "doc": "The shipping desk runs in real time."},
    "ambient_bursts": tuning(3, "bursts", 0, 6, "Background bursts of small storefront imports, roughly a minute apart."),
    "ambient_routes": {
        "default": True,
        "unit": "bool",
        "choices": [True, False],
        "class": "scenario",
        "doc": "Run the already-arranged Riverbend mail route and Anchor carrier booking cutoff.",
    },
    "route_at": tuning(231, "episode s", 0, 3600, "Center of the seeded postal driver arrival, varied by up to 18 seconds."),
    "booking_close_at": tuning(
        260, "episode s", 0, 3600, "Center of the seeded same-day Anchor booking desk closing, varied by up to 12 seconds."
    ),
    "latest_ready_minute": tuning(930, "minutes after local midnight", 720, 1020, "Latest ready time supported by the booking desk."),
    "batch_start_seconds": tuning(2, "product s", 0, 20, "Latency before the first carrier purchase returns."),
    "batch_label_seconds": tuning(1.6, "product s per label", 0, 8, "Sequential latency between purchases in a batch."),
    "notification_delay": tuning(3, "product s", 0, 20, "Round trip for marketplace notification or a tracking request."),
    "manifest_preview_delay": tuning(0, "product s", 0, 300, "Carrier PDF preparation time after manifest closure."),
    "announce": {
        "default": False,
        "unit": "bool",
        "choices": [True, False],
        "class": "scenario",
        "doc": "Show an announcement for store and carrier updates as well as updating their rows.",
    },
}


def event(source, args, doc, requires=None):
    result = {"source": source, "args": args, "doc": doc}
    if requires is not None:
        result["requires"] = requires
    return result


EVENTS = {
    "ORDER_IMPORTED": event(
        "timeline",
        {"record": "{order, part} from generators.order"},
        "Import a new storefront order and its shipment.",
        "Both IDs are new, and the shipment references the order.",
    ),
    "STORE_PAID": event(
        "timeline",
        {"order": "order ID"},
        "Move unpaid imported shipments to Awaiting Shipment.",
        "The store can still update the order and at least one shipment is Awaiting Payment.",
    ),
    "STORE_CANCELLED": event(
        "timeline", {"order": "order ID"}, "Cancel an unshipped marketplace order at import.", "The store can still update the order."
    ),
    "STORE_ADDRESS_UPDATED": event(
        "timeline",
        {"order": "order ID", "changes": "Ship To fields"},
        "Apply a marketplace address revision.",
        "An editable, unlocked shipment accepts marketplace updates.",
    ),
    "STAFF_NOTE_ADDED": event(
        "timeline",
        {"part": "preparation ID", "text": "internal note", "actor": "staff ID"},
        "Put a colleague’s internal note on a shipment and its activity.",
        "The shipment and staff member exist.",
    ),
    "STAFF_BATCH_ASSIGNED": event(
        "timeline",
        {"batch": "batch ID", "assignee": "staff ID", "actor": "staff ID"},
        "Reassign the batch and current members.",
        "The batch is open or processed and both staff IDs exist.",
    ),
    "STAFF_ASSIGNED": event(
        "timeline",
        {"part": "preparation ID", "assignee": "staff ID or empty", "actor": "staff ID"},
        "Record a warehouse colleague's assignment.",
        "The preparation and staff IDs exist.",
    ),
    "CARRIER_CONNECTION_CHANGED": event(
        "timeline",
        {"account": "account ID", "status": "Active or Inactive"},
        "Change carrier availability for purchase, void and pickup.",
        "The carrier account exists.",
    ),
    "COWORKER_CLOSES_SHIPMENTS": event(
        "timeline",
        {"account": "carrier account ID", "location": "Ship From ID", "labels": "optional list of label IDs", "printed": "optional bool"},
        "Close eligible same-day labels through the same manifest rules.",
        "At least one specified or matching label can still be closed.",
    ),
    "CARRIER_HANDOFF": event(
        "timeline",
        {
            "carrier": "carrier ID",
            "location": "Ship From ID",
            "date": "optional local midnight",
            "skip": "optional list of unscanned label IDs",
        },
        "Driver arrives and accepts the prepared dispatch for this route.",
        "The location and carrier exist and that route has not already visited on the date.",
    ),
    "PICKUP_BOOKING_CLOSES": event(
        "timeline",
        {"account": "account ID", "location": "Ship From ID", "date": "optional local midnight"},
        "Stop accepting bookings for the specified date.",
        "The booking desk for that date is still open.",
    ),
    "PICKUP_WINDOW_CHANGED": event(
        "timeline",
        {"pickup": "pickup ID", "ready": "local minute", "close": "local minute"},
        "Record the carrier’s revised pickup window.",
        "The carrier has a scheduled pickup and a valid replacement window.",
    ),
    "CARRIER_SCAN": event(
        "timeline",
        {"label": "label ID", "status": "In Transit, Delivered or Delivery Exceptions"},
        "Apply the carrier's individual tracking scan.",
        "The active label has tracking and has not already reached Delivered.",
    ),
    "HOLD_RELEASED": event(
        "internal",
        {"part": "preparation ID", "until": "expected Hold Until"},
        "Move the held shipment back to Awaiting Shipment at local midnight.",
        "The shipment is still held with that release date.",
    ),
    "VOID_WINDOW_EXPIRED": event(
        "internal", {"label": "label ID"}, "Close the carrier's deadline for requesting void and refund.", "The label was still eligible."
    ),
    "MARKETPLACE_NOTIFIED": event(
        "internal",
        {"label": "label ID"},
        "Record marketplace notification after a label purchase or a resend.",
        "The label is active and the notification is pending.",
    ),
    "TRACKING_UPDATED": event(
        "internal",
        {"label": "label ID"},
        "Record that existing carrier tracking was checked.",
        "The label is active and has a tracking number.",
    ),
    "BATCH_LABEL_FINISHED": event(
        "internal",
        {"batch": "batch ID", "part": "preparation ID"},
        "Complete or fail one carrier purchase and update batch progress.",
        "The batch is Processing with this purchase pending.",
    ),
    "MANIFEST_PREVIEW_READY": event(
        "internal",
        {"manifest": "form ID"},
        "Release the carrier's printable form to Closed.",
        "The form exists and the preview is pending.",
    ),
    "PICKUP_LOCKED": event(
        "internal",
        {"pickup": "pickup ID"},
        "Make the scheduled pickup read-only at 2 a.m. Central on its date.",
        "The pickup is still scheduled and not locked.",
    ),
    "MANUAL_ORDER_CREATED": event("derived", {"order": "order ID", "part": "preparation ID"}, "A Manual Orders record was saved."),
    "LABEL_CREATED": event(
        "derived",
        {"label": "label ID", "part": "preparation ID", "ship_date": "local midnight", "batch": "batch ID or null", "manual": "bool"},
        "A label or external-postage shipment now exists.",
    ),
    "LABEL_VOIDED": event("derived", {"label": "label ID", "part": "preparation ID"}, "A carrier label was voided."),
    "BATCH_OPENED": event("derived", {"batch": "batch ID"}, "A numbered open or ad hoc batch was created."),
    "BATCH_FINISHED": event(
        "derived", {"batch": "batch ID", "created": "label count", "errors": "error count"}, "All queued batch label requests returned."
    ),
    "MANIFEST_CLOSED": event(
        "derived",
        {"manifest": "form ID", "account": "account ID", "location": "Ship From ID", "ship_date": "local midnight", "count": "label count"},
        "A closed form now exists.",
    ),
    "MANIFEST_PRINTED": event(
        "derived",
        {"manifest": "form ID", "method": "browser, download or coworker", "ship_date": "local midnight"},
        "A printable form has been printed or downloaded.",
    ),
    "PICKUP_BOOKED": event(
        "derived",
        {"pickup": "pickup ID", "account": "account ID", "location": "Ship From ID", "date": "local midnight"},
        "The carrier accepted a pickup request.",
    ),
    "SHIPMENT_ACCEPTED": event(
        "derived",
        {"label": "label ID", "carrier": "carrier ID", "location": "Ship From ID", "manifest": "form ID or null"},
        "A carrier first accepted a tracked shipment.",
    ),
}


def machine(states, edges):
    return {"states": states, "transitions": [{"from": src, "to": dst, "cause": cause} for src, dst, cause in edges]}


STATE_MACHINES = {
    "preparation": machine(
        g.STATUSES,
        [
            ("Awaiting Payment", "Awaiting Shipment", "STORE_PAID"),
            ("Awaiting Payment", "Awaiting Shipment", "mark_paid"),
            ("Awaiting Shipment", "On Hold", "hold"),
            ("On Hold", "Awaiting Shipment", "release"),
            ("On Hold", "Awaiting Shipment", "HOLD_RELEASED"),
            ("Awaiting Shipment", "Combined", "combine"),
            ("Combined", "Awaiting Shipment", "remove_shipment"),
            ("Awaiting Shipment", "Removed", "remove_shipment"),
            ("Cancelled", "Awaiting Shipment", "restore"),
            ("Shipped", "Awaiting Shipment", "void_label"),
            ("Shipped", "Cancelled", "void_label"),
            ("Awaiting Shipment", "Shipped", "buy_standalone_label"),
            *[
                (status, "Cancelled", cause)
                for status in ("Awaiting Payment", "On Hold", "Awaiting Shipment")
                for cause in ("cancel", "STORE_CANCELLED")
            ],
            *[
                (status, "Shipped", cause)
                for status in ("Awaiting Shipment", "On Hold")
                for cause in ("buy_labels", "BATCH_LABEL_FINISHED", "mark_shipped")
            ],
        ],
    ),
    "label": machine(
        g.TRACKING,
        [
            ("Label Created", "Voided", "void_label"),
            ("Label Created", "In Transit", "CARRIER_HANDOFF"),
            *[
                (src, dst, "CARRIER_SCAN")
                for src in ("Label Created", "In Transit", "Delivery Exceptions")
                for dst in ("In Transit", "Delivered", "Delivery Exceptions")
                if src != dst
            ],
        ],
    ),
    "batch": machine(
        ["Open", "Processing", "Processed", "Archived", "Cancelled"],
        [
            ("Open", "Processing", "process_batch"),
            ("Open", "Processing", "buy_labels"),
            ("Processing", "Processed", "BATCH_LABEL_FINISHED"),
            ("Processed", "Processing", "retry_batch"),
            ("Open", "Archived", "archive_batch"),
            ("Processed", "Archived", "archive_batch"),
            ("Open", "Cancelled", "cancel_batch"),
        ],
    ),
    "pickup": machine(
        ["Scheduled", "Picked Up", "Cancelled"],
        [
            ("Scheduled", "Picked Up", "CARRIER_HANDOFF"),
            ("Scheduled", "Cancelled", "cancel_pickup"),
        ],
    ),
    "carrier_connection": machine(
        ["Active", "Inactive"],
        [
            ("Active", "Inactive", "CARRIER_CONNECTION_CHANGED"),
            ("Inactive", "Active", "CARRIER_CONNECTION_CHANGED"),
        ],
    ),
    "manifest_preview": machine(["Pending", "Ready"], [("Pending", "Ready", "MANIFEST_PREVIEW_READY")]),
    "pickup_access": machine(
        ["Editable", "Locked"],
        [
            ("Editable", "Locked", "PICKUP_LOCKED"),
            ("Editable", "Locked", "CARRIER_HANDOFF"),
        ],
    ),
    "notification": machine(
        ["Pending", "Notified", "Failed", ""],
        [
            ("", "Pending", "notify_marketplace"),
            ("", "Pending", "buy_labels"),
            ("", "Pending", "BATCH_LABEL_FINISHED"),
            ("", "Pending", "mark_shipped"),
            ("Failed", "Pending", "notify_marketplace"),
            ("Notified", "Pending", "notify_marketplace"),
            ("Pending", "", "void_label"),
            ("Pending", "Notified", "MARKETPLACE_NOTIFIED"),
            ("Pending", "Failed", "MARKETPLACE_NOTIFIED"),
        ],
    ),
}


def _base(start, rng):
    contacts = [
        g.pickup_contact("c3601", "river", "Mira Velez", "mira@labelcrest.example", "414-555-0146", notes="Use dock two."),
        g.pickup_contact("c3602", "river", "Dev Patel", "dev@labelcrest.example", "414-555-0118", extension="24"),
        g.pickup_contact("c3603", "oak", "Lena Mercer", "lena@labelcrest.example", "608-555-0163", notes="Call at the side entrance."),
        g.pickup_contact("c3604", "oak", "Sol Chan", "sol@labelcrest.example", "608-555-0189"),
        g.pickup_contact("c3605", "prairie", "Jo Morrow", "jo@labelcrest.example", "815-555-0112"),
    ]
    return {
        "start": start,
        "actor": "mira",
        "balance": rng.randint(14200, 19800),
        "options": deepcopy(g.OPTIONS),
        "tags": deepcopy(g.TAGS),
        "tag_seq": 210,
        "orders": {},
        "parts": {},
        "labels": {},
        "batches": {},
        "manifests": {},
        "pickups": {},
        "contacts": {contact["id"]: contact for contact in contacts},
        "connections": dict.fromkeys(g.ACCOUNTS, "Active"),
        "handoffs": [],
        "booking_closed": [],
        "dismissed_alerts": [],
        "announcement": None,
        "part_seq": 790000,
        "manual_order_seq": 905000,
        "label_seq": 3180210,
        "batch_seq": 110880,
        "manifest_seq": 62018,
        "pickup_seq": 87620,
        "contact_seq": 3605,
        "item_seq": 0,
        "focus": [],
    }


def _valid_record(record):
    order, part = record["order"], record["part"]
    if not (
        isinstance(order["id"], str)
        and order["id"]
        and isinstance(part["id"], str)
        and part["id"]
        and order["store"] in g.STORES
        and part["host"] == order["id"]
        and part["status"] in g.STATUSES
        and part["status"] not in {"Combined", "Removed"}
        and all(item["order"] == order["id"] and d.is_int(item["qty"], 1, 999) for item in part["items"])
        and (part["location"] in g.LOCATIONS or part["location"] == "")
        and (part["service"] in g.SERVICES or part["service"] == "")
        and (part["package"] in g.PACKAGES or part["package"] == "")
        and (part["assignee"] in g.STAFF or part["assignee"] == "")
        and all(tag in g.TAGS for tag in part["tags"])
        and (part["status"] != "On Hold" or d.day_arg(part["hold_until"]))
    ):
        raise ValueError("invalid shipping desk order or preparation")
    if part["label"] is not None or part["batch"] is not None:
        raise ValueError("initial record must be attached to a label or batch by setup")
    if len({item["id"] for item in part["items"]}) != len(part["items"]):
        raise ValueError("preparation contains duplicate item IDs")
    return order, part


def _insert(world, record):
    order, part = _valid_record(record)
    if order["id"] in world["orders"] or part["id"] in world["parts"]:
        raise ValueError("duplicate order or preparation ID")
    world["orders"][order["id"]] = deepcopy(order)
    world["parts"][part["id"]] = deepcopy(part)
    inserted = world["parts"][part["id"]]
    inserted["tags"] = [id_ for id_ in inserted["tags"] if id_ in world["tags"]]
    return inserted


def _seed_label(world, part, at, ship_date, *, status="Label Created", printed=True, void_at=None):
    if (
        part["label"]
        or part["status"] == "Combined"
        or part["service"] not in g.SERVICES
        or not d.day_arg(ship_date)
        or at < part["created_at"]
    ):
        raise ValueError("initial label has invalid date, configuration or duplicate purchase")
    if status not in g.TRACKING:
        raise ValueError("initial label has unknown tracking state")
    world["label_seq"] += 1
    label = d.snapshot_label(world, part, at, ship_date, f"l{world['label_seq']}")
    if label["cost"] is None:
        raise ValueError("initial label has incomplete rate data")
    label["status"] = status
    label["printed_at"] = min(world["start"], int(at + 17)) if printed else None
    label["notified"] = "Notified" if not part["voided"] and world["orders"][part["host"]]["store"] != "manual" else ""
    label["notified_orders"] = label["orders"][:] if label["notified"] else []
    part["status"] = "Shipped"
    part["label"] = label["id"]
    part["hold_until"] = None
    world["orders"][part["host"]]["updates"] = False
    d.touch(world, part, at, f"Label created. {label['tracking']}".strip())
    if status in {"In Transit", "Delivered", "Delivery Exceptions"}:
        label["accepted_at"] = max(int(at) + 45 * 60, ship_date + 12 * 3600)
        label["void_eligible"] = False
        if status == "Delivered":
            label["delivered_at"] = label["accepted_at"] + g.DAY * g.SERVICES[label["service"]]["days"]
    elif status == "Voided":
        label["void_at"] = int(void_at if void_at is not None else min(world["start"], at + 33))
        label["void_eligible"] = False
        part["voided"].append(label["id"])
        part["label"] = None
        part["status"] = "Awaiting Shipment"
        d.touch(world, part, label["void_at"], "Label voided.")
    world["labels"][label["id"]] = label
    return label


def _history(world, rng, include_history):
    today = g.local_day(world["start"])
    if not include_history:
        _seed_current_desk(world, rng, rng.randint(212000, 223000), today)
        return
    source_weights = [38, 25, 15, 12, 7, 3]
    site_weights = [76, 18, 6]
    serial = rng.randint(212000, 223000)
    historical = []
    active = []
    for index in range(495):
        serial += rng.choices([1, 2, 3, 4], [70, 20, 8, 2])[0]
        store = rng.choices(list(g.STORES), source_weights)[0]
        location = rng.choices(list(g.LOCATIONS), site_weights)[0]
        age = rng.choices(
            [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 16, 21, 28, 37, 51, 75, 96, 164],
            [26, 23, 20, 18, 17, 12, 7, 14, 12, 5, 5, 5, 4, 4, 4, 2, 1, 1, 1, 1],
        )[0]
        if index < 105:
            age = rng.choices([0, 1, 2, 3, 5, 15, 31], [52, 14, 9, 10, 6, 5, 4])[0]
        created_day = today - age * g.DAY
        created_at = min(
            world["start"] - rng.randint(110, 720),
            created_day + rng.choices([9, 10, 11, 13, 15, 19, 21], [5, 14, 20, 7, 15, 17, 12])[0] * 3600 + rng.randint(0, 3500),
        )
        states = ["Awaiting Shipment", "Awaiting Payment", "On Hold", "Cancelled", "Shipped"]
        status = rng.choices(states, [73, 7, 9, 8, 3] if index < 105 else [3, 1, 3, 8, 85])[0]
        ship_by = (
            created_day + rng.choices([g.DAY, 2 * g.DAY, 3 * g.DAY], [3, 6, 1])[0] if store == "field" or rng.random() < 0.23 else None
        )
        hold_until = today + rng.choice([1, 2, 3, 7]) * g.DAY if status == "On Hold" else None
        message = (
            rng.choice(
                [
                    "Customer requested no receipt.",
                    "Pack glassware in a separate insert.",
                    "Use the side entrance.",
                    "Ship complete when restock arrives.",
                ]
            )
            if rng.random() < 0.11
            else ""
        )
        record = g.order(
            rng, serial, created_at, store=store, status=status, location=location, ship_by=ship_by, hold_until=hold_until, note=message
        )
        part = _insert(world, record)
        if message:
            d.touch(world, part, created_at + 25, "Internal Note updated.", g.STAFF[part["assignee"] or "mira"]["name"])
        if status == "Shipped":
            purchased = min(world["start"] - 35, created_at + rng.randint(300, 9000))
            day = g.local_day(purchased)
            while not g.working_day(day, d.carrier_for(part), location):
                day = g.next_workday(day, d.carrier_for(part), location)
            track = "Label Created"
            if day < today:
                if rng.random() < 0.05:
                    track = "Voided"
                elif day <= today - 8 * g.DAY:
                    track = rng.choices(["Delivered", "Delivery Exceptions", "In Transit"], [94, 4, 2])[0]
                else:
                    track = rng.choices(["In Transit", "Delivered", "Label Created", "Delivery Exceptions"], [56, 35, 7, 2])[0]
            if (
                track == "Delivered"
                and max(purchased + 45 * 60, day + 12 * 3600) + g.SERVICES[part["service"]]["days"] * g.DAY > world["start"]
            ):
                track = "In Transit"
            historical.append(_seed_label(world, part, purchased, day, status=track, printed=rng.random() < 0.93))
        elif status == "Awaiting Shipment":
            active.append(part)
            if rng.random() < 0.025:
                part["address"]["validation"] = "Not Validated"
        elif status == "Cancelled":
            d.touch(world, part, min(world["start"] - 3, created_at + rng.randint(180, 3600)), "Shipment cancelled.")
        elif status == "On Hold":
            d.touch(world, part, min(world["start"] - 3, created_at + rng.randint(180, 3600)), "Shipment placed on hold.")
    _seed_batches(world, rng, active, historical, today, serial + 1000)
    _seed_forms(world, historical, today)
    _seed_pickups(world, rng, historical, today)
    _seed_current_desk(world, rng, serial + 40, today)


def _seed_batches(world, rng, active, labels, today, serial):
    notes = [
        ("Midday Parcel", "Use the parcels staged at dock two.", "mira"),
        ("Priority Mailers", "Clear the priority queue first.", "mira"),
        ("East Bench", "", "lena"),
        ("Small Parcels", "", "mira"),
        ("Late Shift", "Leave on the upper shelf.", "sol"),
        ("Studio Orders", "", "mira"),
    ]
    for index, (name, note, user) in enumerate(notes):
        world["batch_seq"] += 1
        id_ = f"b{world['batch_seq']}"
        parts = active[index * 3 : (index + 1) * 3]
        if index == 1 and parts:
            parts[-1]["service"] = ""
        if index == 4 and parts:
            parts[-1]["package"] = ""
        created = min(world["start"] - 50, max(part["created_at"] for part in parts) + 90)
        record = g.batch(id_, name, created, assignee=user, note=note)
        world["batches"][id_] = record
        for part in parts:
            d.assign_batch(world, part, id_)

    for index in range(36):
        age = 0 if index < 4 else rng.randint(1, 4) if index < 11 else rng.randint(5, 60)
        local_date = today - age * g.DAY
        start = min(world["start"] - 400, local_date + rng.randint(8 * 3600, 11 * 3600 + 3600))
        site = rng.choices(list(g.LOCATIONS), [72, 23, 5])[0]
        service = rng.choices(["post_ground", "post_priority", "anchor_ground", "aster_ground"], [52, 23, 15, 10])[0]
        count = rng.randint(2, 5)
        world["batch_seq"] += 1
        id_ = f"b{world['batch_seq']}"
        assignee = rng.choice(list(g.STAFF))
        if index < 2:
            assignee = "mira"
        name = ("First Pull", "Morning Mail", "Dock Two", "Ground Cart")[index] if index < 4 else id_[1:]
        batch = g.batch(id_, name, start - 130, status="Processed" if index < 18 else "Archived", assignee=assignee)
        world["batches"][id_] = batch
        print_at = start + 22 if rng.random() < 0.87 else None
        failures = {count - 1} if index in {1, 3, 14} else set()
        processed_at = start
        for offset in range(count):
            serial += rng.randint(1, 3)
            imported_at = start - rng.randint(200, 4500)
            part = _insert(world, g.order(rng, serial, imported_at, location=site, service=service))
            d.assign_batch(world, part, id_)
            d.touch(world, part, start - 120, f"Moved to batch {name}.", g.STAFF[assignee]["name"])
            if offset in failures:
                batch["errors"][part["id"]] = "Unable to create shipment. Inactive customer account."
                d.touch(world, part, start + offset * 2, "Label purchase failed.", "System")
                continue
            purchased = start + offset * 2
            day = g.local_day(purchased)
            carrier = d.carrier_for(part)
            if not g.working_day(day, carrier, site):
                day = g.next_workday(day, carrier, site)
            track = "Label Created"
            if day < today and print_at:
                delivery = max(purchased + 45 * 60, day + 12 * 3600) + g.SERVICES[service]["days"] * g.DAY
                track = "Delivered" if delivery <= world["start"] else "In Transit"
            label = _seed_label(world, part, purchased, day, status=track, printed=False)
            label["batch"] = id_
            label["printed_at"] = print_at
            batch["ship_date"] = day
            batch["labels"].append(label["id"])
            labels.append(label)
        batch.update(processed_at=processed_at, processed_by=assignee, printed=print_at is not None)


def _seed_forms(world, labels, today):
    grouped = defaultdict(list)
    for label in labels:
        if label["ship_date"] < today and d.manifest_eligible(label) and label["created_at"] < label["ship_date"] + 11 * 3600:
            grouped[(label["ship_date"], d.manifest_account(label), label["location"])].append(label)
    for (day, account, location), items in grouped.items():
        world["manifest_seq"] += 1
        id_ = f"m{world['manifest_seq']}"
        form = {
            "id": id_,
            "number": f"EOD-{id_[1:]}",
            "account": account,
            "location": location,
            "ship_date": day,
            "labels": [label["id"] for label in items],
            "created_at": day + 11 * 3600 + 900,
            "printed_at": day + 11 * 3600 + 960,
            "accepted_at": day + 12 * 3600 if any(label["accepted_at"] for label in items) else None,
            "preview_ready": True,
            "actor": "dev",
        }
        world["manifests"][id_] = form
        for label in items:
            label["manifest"] = id_
            label["void_eligible"] = False


def _seed_pickups(world, rng, labels, today):
    groups = defaultdict(list)
    for label in labels:
        if label["account"] in d.PICKUP_SERVICE and label["accepted_at"] and today - 15 * g.DAY <= label["ship_date"] < today:
            groups[(label["account"], label["location"], label["ship_date"])].append(label)
    for (account, location, day), items in list(groups.items())[:21]:
        world["pickup_seq"] += 1
        id_ = f"p{world['pickup_seq']}"
        contact = next(contact for contact in world["contacts"].values() if contact["location"] == location)
        carrier = g.ACCOUNTS[account]["carrier"]
        service = d.PICKUP_SERVICE[account][0]
        # Historical carrier reservations and receipts share the same physical route.
        world["pickups"][id_] = {
            "id": id_,
            "confirmation": f"{carrier.upper()}-{id_[1:]}",
            "account": account,
            "location": location,
            "service": service,
            "date": day,
            "ready": 660,
            "close": 840,
            "contact": dict(contact),
            "created_at": day - rng.randint(25000, 76000),
            "status": "Picked Up",
            "fee": d.PICKUP_FEES[account],
            "change_until": day + 7200,
            "locked": True,
            "manual": None,
            "picked_at": day + 12 * 3600,
            "labels": [label["id"] for label in items],
        }
        for label in items:
            label["pickup"] = id_


def _seed_current_desk(world, rng, serial, today):
    current = world["start"]
    same = g.recipient(rng, city=g.CITIES[0])
    specs = [
        {"store": "pine", "address": same, "note": "Pack with the second order if the address matches.", "tags": ["priority"]},
        {"store": "field", "address": same, "tags": ["priority"]},
        {"store": "pine", "address": {**same, "unit": "Apt 4"}, "tags": ["review"]},
        {"store": "lake", "service": "post_priority", "note": "Hold for the next dispatch if the crate is late."},
        {"store": "field", "service": "post_ground", "status": "Awaiting Payment"},
        {"store": "fern", "service": "anchor_ground", "status": "On Hold", "hold_until": today + g.DAY},
        {"store": "manual", "service": "aster_home", "status": "Cancelled"},
    ]
    for index, spec in enumerate(specs):
        created = current - 100 - index * 53
        _insert(world, g.order(rng, serial + index, created, ship_by=today, **spec))
    for index, (service, location, package, date) in enumerate(
        [
            ("post_priority", "river", "package", today),
            ("post_ground", "river", "package", today),
            ("post_letter", "river", "large_envelope", today),
            ("post_east_ground", "oak", "package", today),
            ("anchor_ground", "river", "package", today),
            ("anchor_ground", "river", "package", g.next_workday(today, "anchor", "river")),
            ("aster_ground", "river", "package", g.next_workday(today, "aster", "river")),
            ("post_media", "river", "package", today),
            ("cross_standard", "river", "package", today),
        ]
    ):
        part = _insert(
            world, g.order(rng, serial + 10 + index, current - 3600 - index * 152, service=service, package=package, location=location)
        )
        _seed_label(world, part, current - 1550 - index * 124, date, printed=index != 1)


def _setup_manifests(world, specs):
    for spec in specs:
        labels = [world["labels"][id_] for id_ in spec["labels"]]
        if not labels or len({label["id"] for label in labels}) != len(labels):
            raise ValueError("initial manifest needs distinct active labels")
        first = labels[0]
        at = spec["created_at"]
        printed = spec.get("printed_at")
        ready_at = spec.get("ready_at", at)
        account = d.manifest_account(first)
        if not d.is_int(at, 1000000000, world["start"]) or (printed is not None and not at <= printed <= world["start"]):
            raise ValueError("invalid initial manifest times")
        if not all(
            d.manifest_eligible(label)
            and label["created_at"] <= at
            and label["ship_date"] == g.local_day(at)
            and d.manifest_account(label) == account
            and label["location"] == first["location"]
            for label in labels
        ):
            raise ValueError("initial manifest labels differ in eligibility, location, carrier account or Ship Date")
        if account in {"postal", "postal_east"} and at - g.local_day(at) >= 21 * 3600:
            raise ValueError("initial postal form was closed after the carrier deadline")
        if ready_at < at or (printed is not None and ready_at > printed):
            raise ValueError("initial form was printed before the preview was ready")
        world["manifest_seq"] += 1
        id_ = spec.get("id", f"m{world['manifest_seq']}")
        if not id_.startswith("m") or not id_[1:].isdigit() or id_ in world["manifests"]:
            raise ValueError("invalid initial manifest ID")
        world["manifest_seq"] = max(world["manifest_seq"], int(id_[1:]))
        world["manifests"][id_] = {
            "id": id_,
            "number": f"EOD-{id_[1:]}",
            "account": account,
            "location": first["location"],
            "ship_date": first["ship_date"],
            "labels": [label["id"] for label in labels],
            "created_at": at,
            "printed_at": printed,
            "accepted_at": None,
            "preview_ready": ready_at <= world["start"],
            "actor": "dev",
        }
        if ready_at > world["start"]:
            d.queue_at(world, ready_at, "MANIFEST_PREVIEW_READY", {"manifest": id_}, priority=30)
        for label in labels:
            label["manifest"] = id_
            label["void_eligible"] = False


def _setup_pickups(world, specs):
    for spec in specs:
        account, location = spec["account"], spec["location"]
        contact = world["contacts"][spec["contact"]]
        day, ready, close = spec["date"], spec["ready"], spec["close"]
        created_at = spec.get("created_at", world["start"] - 7200)
        service = spec.get("service", d.PICKUP_SERVICE[account][0])
        if (
            service not in d.PICKUP_SERVICE[account]
            or contact["location"] != location
            or not d.day_arg(day)
            or not d.is_int(ready, 0, 1439)
            or not d.is_int(close, ready + 60, 1439)
            or not d.is_int(created_at, 1000000000, world["start"])
            or created_at >= day + close * 60
            or day + close * 60 <= world["start"]
        ):
            raise ValueError("invalid initial scheduled pickup")
        world["pickup_seq"] += 1
        id_ = spec.get("id", f"p{world['pickup_seq']}")
        if not id_.startswith("p") or not id_[1:].isdigit() or id_ in world["pickups"]:
            raise ValueError("invalid initial pickup ID")
        world["pickup_seq"] = max(world["pickup_seq"], int(id_[1:]))
        cancel_at = day + 7200
        pickup = {
            "id": id_,
            "confirmation": f"{g.ACCOUNTS[account]['carrier'].upper()}-{id_[1:]}",
            "account": account,
            "location": location,
            "service": service,
            "date": day,
            "ready": ready,
            "close": close,
            "contact": dict(contact),
            "created_at": created_at,
            "status": "Scheduled",
            "fee": d.PICKUP_FEES[account],
            "change_until": cancel_at,
            "locked": world["start"] >= cancel_at,
            "manual": None,
            "picked_at": None,
            "labels": [],
        }
        world["pickups"][id_] = pickup
        if not pickup["locked"]:
            d.queue_at(world, cancel_at, "PICKUP_LOCKED", {"pickup": id_}, priority=10)
        if not spec.get("external_route", False):
            d.schedule_pickup_route(world, pickup, world["start"])


def _read_setup(world, setup):
    keys = {
        "start",
        "history",
        "records",
        "combines",
        "splits",
        "labels",
        "batches",
        "manifests",
        "pickups",
        "balance",
        "options",
        "connections",
        "actor",
    }
    if not isinstance(setup, dict) or set(setup) - keys:
        raise ValueError("unknown Labelcrest setup field")
    if "balance" in setup:
        if not d.is_int(setup["balance"], 0, 10000000):
            raise ValueError("invalid initial postage balance")
        world["balance"] = setup["balance"]
    if "actor" in setup:
        if setup["actor"] not in g.STAFF:
            raise ValueError("unknown actor")
        world["actor"] = setup["actor"]
    if "options" in setup:
        try:
            commands.save_label_settings(world, {"changes": setup["options"]}, world["start"])
        except d.Refusal as error:
            raise ValueError(str(error)) from error
    for key, value in setup.get("connections", {}).items():
        if key not in g.ACCOUNTS or value not in {"Active", "Inactive"}:
            raise ValueError("invalid initial carrier connection")
        world["connections"][key] = value
    for record in setup.get("records", []):
        part = _insert(world, record)
        if part["created_at"] > world["start"]:
            raise ValueError("initial order has a future creation time")
        world["focus"].append(part["id"])
    for key, handler in [("combines", commands.combine), ("splits", commands.split)]:
        for spec in setup.get(key, []):
            at = spec["at"]
            if not d.is_int(at, 1000000000, world["start"]):
                raise ValueError("invalid initial grouping time")
            relevant = spec["parts"] if key == "combines" else [spec["part"]]
            if any(world["parts"][id_]["created_at"] > at for id_ in relevant):
                raise ValueError("initial grouping precedes an order")
            try:
                handler(world, spec, at)
            except d.Refusal as error:
                raise ValueError(str(error)) from error
    for args in setup.get("labels", []):
        part = world["parts"][args["part"]]
        if args["created_at"] > world["start"]:
            raise ValueError("initial label has a future purchase time")
        initial = _seed_label(
            world,
            part,
            args["created_at"],
            args["ship_date"],
            status=args.get("status", "Label Created"),
            printed=args.get("printed", True),
            void_at=args.get("void_at"),
        )
        if args.get("id"):
            id_ = args["id"]
            if not isinstance(id_, str) or not id_.startswith("l") or not id_[1:].isdigit() or id_ in world["labels"]:
                raise ValueError("initial label ID must be unique")
            del world["labels"][initial["id"]]
            if part["label"] == initial["id"]:
                part["label"] = id_
            if initial["id"] in part["voided"]:
                part["voided"].remove(initial["id"])
                part["voided"].append(id_)
            initial["id"] = id_
            initial["number"] = id_[1:]
            world["labels"][id_] = initial
            world["label_seq"] = max(world["label_seq"], int(initial["number"]))
        if part["id"] not in world["focus"]:
            world["focus"].append(part["id"])
    _setup_manifests(world, setup.get("manifests", []))
    _setup_pickups(world, setup.get("pickups", []))
    for entry in setup.get("batches", []):
        batch = deepcopy(entry)
        if (
            batch["id"] in world["batches"]
            or batch["status"] not in {"Open", "Processed", "Archived"}
            or batch["created_at"] > world["start"]
            or not batch["id"].startswith("b")
            or batch["jobs"]
            or batch["assignee"] not in {"", *g.STAFF}
            or len(set(batch["parts"])) != len(batch["parts"])
        ):
            raise ValueError("invalid initial batch")
        if batch["status"] == "Open":
            if batch["labels"] or batch["errors"] or any(world["parts"][id_]["status"] not in d.SHIPPABLE for id_ in batch["parts"]):
                raise ValueError("open batch must contain unshipped preparations")
        else:
            if (
                not d.is_int(batch["processed_at"], batch["created_at"], world["start"])
                or not d.day_arg(batch["ship_date"])
                or batch["processed_by"] not in g.STAFF
                or any(world["labels"][label]["part"] not in batch["parts"] for label in batch["labels"])
                or not set(batch["errors"]) <= set(batch["parts"])
            ):
                raise ValueError("invalid initial processed batch")
        world["batches"][batch["id"]] = batch
        if batch["id"][1:].isdigit():
            world["batch_seq"] = max(world["batch_seq"], int(batch["id"][1:]))
        for id_ in batch["parts"][:]:
            part = world["parts"][id_]
            d.assign_batch(world, part, batch["id"])
            if id_ not in world["focus"]:
                world["focus"].append(id_)
        for label in batch["labels"]:
            world["labels"][label]["batch"] = batch["id"]


def _order_timeline(world):
    priorities = {
        "ORDER_IMPORTED": -20,
        "STORE_CANCELLED": -12,
        "STORE_PAID": -10,
        "STORE_ADDRESS_UPDATED": -8,
        "CARRIER_CONNECTION_CHANGED": -6,
        "STAFF_BATCH_ASSIGNED": -4,
        "STAFF_ASSIGNED": -3,
        "PICKUP_WINDOW_CHANGED": -2,
        "COWORKER_CLOSES_SHIPMENTS": 2,
        "PICKUP_BOOKING_CLOSES": 15,
        "CARRIER_SCAN": 40,
        "CARRIER_HANDOFF": 50,
    }
    pending = sorted(world["queue"], key=lambda item: (item["at"], item["type"], json.dumps(item["args"], sort_keys=True)))
    for rank, item in enumerate(pending):
        item["priority"] = priorities.get(item["type"], 0)
        item["rank"] = rank
    world["queue"].sort(key=lambda item: (item["at"], item.get("priority", 0), item.get("rank", 0), item["seq"]))


def create_world(scenario, rng):
    setup = scenario.get("setup", {})
    if not isinstance(setup, dict):
        raise ValueError("initial setup must be an object")
    start = setup.get("start", g.DEFAULT_START + rng.randint(-9, 12))
    if not d.is_int(start, 1000000000, 4102440000):
        raise ValueError("initial Central time must be an absolute second")
    world = _base(start, rng)
    rtcore.init(world, scenario, PARAMS, EVENTS)
    _order_timeline(world)
    if world["params"]["time_scale"] != 1:
        raise ValueError("Labelcrest time runs at 1x")
    include_history = setup.get("history", True)
    if not isinstance(include_history, bool):
        raise ValueError("history must be true or false")
    _history(world, rng, include_history)
    try:
        _read_setup(world, setup)
    except (KeyError, TypeError) as error:
        raise ValueError("invalid setup record or relationship") from error
    for part in world["parts"].values():
        if part["status"] == "Shipped" and not part["label"]:
            raise ValueError("an initial shipped preparation needs a label")
        if part["status"] == "On Hold":
            if part["hold_until"] < start:
                raise ValueError("initial held shipment is past its release date")
            d.queue_at(world, part["hold_until"], "HOLD_RELEASED", {"part": part["id"], "until": part["hold_until"]}, priority=20)
    for label in world["labels"].values():
        if label["void_eligible"] and label["void_deadline"] is not None:
            if label["void_deadline"] < start:
                label["void_eligible"] = False
            else:
                d.queue_at(world, label["void_deadline"], "VOID_WINDOW_EXPIRED", {"label": label["id"]}, priority=10)
    serial = rng.randint(650000, 700000)
    for at, record in g.ambient_imports(rng, start, serial, int(world["params"]["ambient_bursts"])):
        rtcore.schedule(world, at, "ORDER_IMPORTED", {"record": record}, priority=5)
    if world["params"]["ambient_routes"]:
        at = max(0, world["params"]["route_at"] + rng.randint(-18, 18))
        rtcore.schedule(world, at, "CARRIER_HANDOFF", {"carrier": "post", "location": "river"}, priority=50)
        at = max(0, world["params"]["booking_close_at"] + rng.randint(-12, 12))
        rtcore.schedule(world, at, "PICKUP_BOOKING_CLOSES", {"account": "anchor", "location": "river"}, priority=15)
    _cache_public_records(world)
    return world


def _announce(world, at, text):
    if world["params"]["announce"]:
        world["announcement"] = {"at": int(at), "text": text}


def _store_parts(world, id_, *, cancellation=False):
    order = world["orders"].get(id_)
    if not order or not order["updates"]:
        return []
    return [p for p in world["parts"].values() if p["status"] in d.OPEN and (id_ in d.part_orders(p) if cancellation else p["host"] == id_)]


def _record_scan(world, label, status, at):
    first = label["accepted_at"] is None
    d.mark_scan(world, label, status, at)
    if first:
        rtcore.note(
            world,
            d.episode(world, at),
            "SHIPMENT_ACCEPTED",
            {"label": label["id"], "carrier": label["carrier"], "location": label["location"], "manifest": label["manifest"]},
        )


def _handoff(world, args, at):
    carrier, location = args["carrier"], args["location"]
    day = args.get("date", g.local_day(at))
    if carrier not in g.CARRIERS or location not in g.LOCATIONS or day != g.local_day(at):
        return False
    route = args.get("pickup")
    key = {"carrier": carrier, "location": location, "date": day, "pickup": route}
    if any(all(item.get(field) == value for field, value in key.items()) for item in world["handoffs"]):
        return False
    pickups = [
        pickup
        for pickup in world["pickups"].values()
        if g.ACCOUNTS[pickup["account"]]["carrier"] == carrier
        and pickup["location"] == location
        and pickup["date"] == day
        and pickup["status"] == "Scheduled"
        and (route is None or pickup["id"] == route)
        and day + pickup["ready"] * 60 <= at <= day + pickup["close"] * 60
    ]
    if route and not pickups:
        return False
    by_pickup = {
        pickup["id"]: {row["id"] for row in d.pickup_labels(world, pickup["account"], location, pickup["service"], day)}
        for pickup in pickups
        if not pickup["manual"]
    }
    manual_left = {pickup["id"]: dict(pickup["manual"]["counts"]) for pickup in pickups if pickup["manual"]}
    manual_classes = {"post_express": "express", "post_priority": "priority", "post_letter": "first"}
    skip = set(args.get("skip", []))
    picked = []
    forms = set()
    labels = sorted(world["labels"].values(), key=lambda label: (label["ship_date"], label["created_at"], label["id"]))
    for label in labels:
        if label["status"] != "Label Created" or label["manual"] or not label["tracking"] or label["location"] != location:
            continue
        if label["id"] in skip or label["printed_at"] is None:
            continue
        postal_equivalent = carrier == "post" and label["carrier"] == "cross"
        if label["carrier"] != carrier and not postal_equivalent:
            continue
        choices = []
        service_class = manual_classes.get(label["service"], "other")
        for pickup in pickups:
            id_ = pickup["id"]
            if pickup["manual"]:
                if label["service"] != "post_media" and label["ship_date"] <= day and manual_left[id_].get(service_class, 0) > 0:
                    choices.append(pickup)
            elif label["id"] in by_pickup[id_]:
                choices.append(pickup)
        form = world["manifests"].get(label["manifest"])
        on_printed_form = bool(form and form["printed_at"] is not None and form["ship_date"] == day)
        if route and not choices:
            continue
        if carrier == "post":
            if not on_printed_form and not choices:
                continue
        elif not choices and label["ship_date"] != day:
            continue
        _record_scan(world, label, "In Transit", at)
        if choices:
            pickup = choices[0]
            label["pickup"] = pickup["id"]
            pickup["labels"].append(label["id"])
            if pickup["manual"]:
                manual_left[pickup["id"]][service_class] -= 1
        if on_printed_form:
            forms.add(form["id"])
        picked.append(label["id"])
    for id_ in sorted(forms):
        if world["manifests"][id_]["accepted_at"] is None:
            world["manifests"][id_]["accepted_at"] = int(at)
    for pickup in pickups:
        pickup["status"] = "Picked Up"
        pickup["picked_at"] = int(at)
        pickup["locked"] = True
        rtcore.cancel_where(world, "PICKUP_LOCKED", pickup=pickup["id"])
        rtcore.cancel_where(world, "CARRIER_HANDOFF", pickup=pickup["id"])
    world["handoffs"].append({**key, "at": int(at), "labels": picked, "manifests": sorted(forms)})
    args["labels"] = picked
    args["manifests"] = sorted(forms)
    _announce(world, at, f"{g.CARRIERS[carrier]} collected at {g.LOCATIONS[location]['name']}.")
    return True


def _batch_label(world, args, at):
    batch = world["batches"].get(args["batch"])
    part = world["parts"].get(args["part"])
    if not batch or not part or batch["status"] != "Processing" or part["id"] not in batch["jobs"]:
        return False
    job = batch["jobs"].pop(part["id"])
    account = d.account_for(part)
    error = d.config_error(part) or d.date_error(part, job["date"], at)
    if part["status"] not in d.SHIPPABLE:
        error = "This shipment is no longer awaiting a label."
    if not error and world["connections"].get(account) != "Active":
        error = "Unable to create shipment. Inactive customer account."
    if not error and g.ACCOUNTS[account]["prepaid"] and world["balance"] < d.quote(part):
        error = "Insufficient balance to create this label."
    if error:
        batch["errors"][part["id"]] = error
    else:
        label = d.purchase(world, part, at, job["date"], batch=batch["id"])
        batch["labels"].append(label["id"])
        args["label"] = label["id"]
    if not batch["jobs"]:
        batch["status"] = "Processed"
        rtcore.note(
            world,
            d.episode(world, at),
            "BATCH_FINISHED",
            {"batch": batch["id"], "created": len(batch["labels"]), "errors": len(batch["errors"])},
        )
    return True, error


def _apply_event(world, type_, args, elapsed):
    at = d.absolute(world, elapsed)
    if type_ == "ORDER_IMPORTED":
        if args["record"]["part"]["created_at"] > at:
            return False
        part = _insert(world, args["record"])
        if part["status"] == "On Hold":
            d.queue_at(world, part["hold_until"], "HOLD_RELEASED", {"part": part["id"], "until": part["hold_until"]}, priority=20)
        _announce(world, at, f"New order {world['orders'][part['host']]['number']} imported.")
        return True
    if type_ in {"STORE_PAID", "STORE_CANCELLED", "STORE_ADDRESS_UPDATED"}:
        parts = _store_parts(world, args["order"], cancellation=type_ == "STORE_CANCELLED")
        if type_ == "STORE_PAID":
            parts = [p for p in parts if p["status"] == "Awaiting Payment"]
            if parts:
                world["orders"][args["order"]]["paid_at"] = int(at)
                for part in parts:
                    part["status"] = "Awaiting Shipment"
                    d.touch(world, part, at, "Payment imported from store.", "System")
        elif type_ == "STORE_CANCELLED":
            if parts:
                world["orders"][args["order"]]["updates"] = False
                for part in parts:
                    part["status"] = "Cancelled"
                    for id_ in d.part_orders(part):
                        world["orders"][id_]["updates"] = False
                    part["hold_until"] = None
                    rtcore.cancel_where(world, "HOLD_RELEASED", part=part["id"])
                    batch = world["batches"].get(part["batch"], {})
                    if part["id"] not in batch.get("jobs", {}):
                        d.assign_batch(world, part, None)
                    d.touch(world, part, at, "Cancellation imported from store.", "System")
        else:
            updates = args["changes"]
            if (
                not isinstance(updates, dict)
                or set(updates) - d.ADDRESS_FIELDS
                or not all(isinstance(value, str) for value in updates.values())
            ):
                return False
            parts = [p for p in parts if not p["address_locked"]]
            if not parts or any(d.address_error({**p["address"], **updates}) for p in parts):
                return False
            world["orders"][args["order"]]["address"].update(updates)
            for part in parts:
                part["address"].update(updates)
                part["address"]["validation"] = "Address Validated"
                part["original_address"] = None
                d.touch(world, part, at, "Ship To address updated from store.", "System")
        if parts:
            _announce(world, at, f"Store update for {world['orders'][args['order']]['number']}.")
        return bool(parts)
    if type_ == "STAFF_NOTE_ADDED":
        part = world["parts"].get(args["part"])
        actor = args.get("actor", "dev")
        text = args["text"]
        if (
            not part
            or part["status"] == "Combined"
            or actor not in g.STAFF
            or not isinstance(text, str)
            or not 0 < len(text.strip()) <= 2000
        ):
            return False
        part["notes"]["internal"] = text.strip()
        d.touch(world, part, at, "Internal Note updated.", g.STAFF[actor]["name"])
        _announce(world, at, f"Internal Note updated for {world['orders'][part['host']]['number']}.")
        return True
    if type_ == "STAFF_BATCH_ASSIGNED":
        batch = world["batches"].get(args["batch"])
        actor = args.get("actor", "dev")
        if not batch or batch["status"] not in {"Open", "Processed"} or args["assignee"] not in g.STAFF or actor not in g.STAFF:
            return False
        d.reassign_batch(world, batch, args["assignee"], at, g.STAFF[actor]["name"])
        _announce(world, at, f"Batch {batch['name']} assignment updated.")
        return True
    if type_ == "STAFF_ASSIGNED":
        part = world["parts"].get(args["part"])
        assignee = args["assignee"]
        actor = args.get("actor", "dev")
        if not part or part["status"] == "Combined" or assignee not in {"", *g.STAFF} or actor not in g.STAFF:
            return False
        part["assignee"] = assignee
        d.touch(world, part, at, "Shipment assignment updated.", g.STAFF[actor]["name"])
        _announce(world, at, f"Assignment updated for {world['orders'][part['host']]['number']}.")
        return True
    if type_ == "CARRIER_CONNECTION_CHANGED":
        if args["account"] not in world["connections"] or args["status"] not in {"Active", "Inactive"}:
            return False
        world["connections"][args["account"]] = args["status"]
        _announce(world, at, f"{g.ACCOUNTS[args['account']]['name']}: {args['status']}.")
        return True
    if type_ == "COWORKER_CLOSES_SHIPMENTS":
        ids = args.get("labels")
        requested = [world["labels"][id_] for id_ in ids if id_ in world["labels"]] if ids else world["labels"].values()
        labels = [
            label
            for label in requested
            if d.manifest_account(label) == args["account"]
            and label["location"] == args["location"]
            and label["ship_date"] == g.local_day(at)
            and d.manifest_eligible(label)
        ]
        if not labels:
            return False
        forms = commands.close_labels(world, labels, at)
        args["manifests"] = [form["id"] for form in forms]
        if args.get("printed", False):
            for form in forms:
                form["printed_at"] = int(at)
                form["preview_ready"] = True
                rtcore.cancel_where(world, "MANIFEST_PREVIEW_READY", manifest=form["id"])
                rtcore.note(
                    world, elapsed, "MANIFEST_PRINTED", {"manifest": form["id"], "method": "coworker", "ship_date": form["ship_date"]}
                )
        _announce(world, at, "End Of Day shipments closed.")
        return True
    if type_ == "CARRIER_HANDOFF":
        if args.get("pickup"):
            pickup = world["pickups"].get(args["pickup"])
            if not pickup or pickup["status"] != "Scheduled":
                return False
        return _handoff(world, args, at)
    if type_ == "PICKUP_BOOKING_CLOSES":
        row = {"account": args["account"], "location": args["location"], "date": args.get("date", g.local_day(at))}
        if (
            row["account"] not in d.PICKUP_SERVICE
            or row["location"] not in g.LOCATIONS
            or not d.day_arg(row["date"])
            or row in world["booking_closed"]
        ):
            return False
        world["booking_closed"].append(row)
        _announce(world, at, "The carrier's pickup booking desk has closed for today.")
        return True
    if type_ == "PICKUP_WINDOW_CHANGED":
        pickup = world["pickups"].get(args["pickup"])
        ready, close = args["ready"], args["close"]
        if not pickup or pickup["status"] != "Scheduled" or not d.is_int(ready, 0, 1439) or not d.is_int(close, ready + 60, 1439):
            return False
        if pickup["date"] + close * 60 <= at:
            return False
        pickup["ready"], pickup["close"] = ready, close
        d.schedule_pickup_route(world, pickup, at)
        _announce(world, at, f"Pickup window updated for {pickup['confirmation']}.")
        return True
    if type_ == "CARRIER_SCAN":
        label = world["labels"].get(args["label"])
        status = args["status"]
        if not label or not label["tracking"] or label["status"] in {"Voided", "Delivered"} or status not in g.TRACKING[1:4]:
            return False
        _record_scan(world, label, status, at)
        _announce(world, at, f"Tracking updated for shipment {label['number']}.")
        return True
    if type_ == "HOLD_RELEASED":
        part = world["parts"].get(args["part"])
        if not part or part["status"] != "On Hold" or part["hold_until"] != args["until"]:
            return False
        part["status"] = "Awaiting Shipment"
        part["hold_until"] = None
        d.touch(world, part, at, "Hold Until date reached.", "System")
        return True
    if type_ == "VOID_WINDOW_EXPIRED":
        label = world["labels"].get(args["label"])
        if not label or not label["void_eligible"]:
            return False
        label["void_eligible"] = False
        return True
    if type_ in {"MARKETPLACE_NOTIFIED", "TRACKING_UPDATED"}:
        label = world["labels"].get(args["label"])
        if not label or label["void_at"] is not None:
            return False
        if type_ == "MARKETPLACE_NOTIFIED":
            if label["notified"] != "Pending":
                return False
            label["notified"] = "Failed" if world["connections"].get(label["account"]) == "Inactive" else "Notified"
            if label["notified"] == "Notified":
                label["notified_orders"] = [id_ for id_ in label["orders"] if world["orders"][id_]["store"] != "manual"]
            d.touch(world, world["parts"][label["part"]], at, f"Marketplace notification: {label['notified']}.", "System")
        else:
            if not label["tracking"]:
                return False
            d.touch(world, world["parts"][label["part"]], at, f"Tracking checked: {label['status']}.", "System")
        return True
    if type_ == "BATCH_LABEL_FINISHED":
        return _batch_label(world, args, at)
    if type_ == "MANIFEST_PREVIEW_READY":
        form = world["manifests"].get(args["manifest"])
        if not form or form["preview_ready"]:
            return False
        form["preview_ready"] = True
        return True
    if type_ == "PICKUP_LOCKED":
        pickup = world["pickups"].get(args["pickup"])
        if not pickup or pickup["status"] != "Scheduled" or pickup["locked"]:
            return False
        pickup["locked"] = True
        return True
    return False


def apply_event(world, type_, args, elapsed):
    try:
        return _apply_event(world, type_, args, elapsed)
    except (d.Refusal, KeyError, TypeError, ValueError) as error:
        return False, str(error)


def advance(world, elapsed):
    previous = world["seq"]
    rtcore.run(world, elapsed, apply_event)
    if world["seq"] != previous:
        _cache_public_records(world)


def apply_command(world, command, elapsed):
    at = d.absolute(world, elapsed)
    try:
        operation = command.get("operation")
        if not isinstance(operation, str) or operation not in commands.HANDLERS:
            raise d.Refusal("unknown_action", "This action is not available.")
        if set(command) != {"operation", *COMMANDS[operation]["args"]}:
            raise d.Refusal("invalid_request", "Complete the required fields and try again.")
        message = commands.HANDLERS[operation](world, command, at)
    except d.Refusal as error:
        return rtcore.command_result(world, elapsed, command, False, str(error), error.code)
    except (KeyError, TypeError, ValueError):
        return rtcore.command_result(world, elapsed, command, False, "Check the selected records and fields.", "invalid_request")
    _cache_public_records(world)
    return rtcore.command_result(world, elapsed, command, True, message)


def _recent(world):
    """Keep the actionable and recent window complete enough for local search and paging."""
    labels = sorted(world["labels"].values(), key=lambda label: (label["ship_date"], label["created_at"], label["id"]), reverse=True)
    live_parts = set(world["focus"])
    today = g.local_day(world["start"])
    for batch in world["batches"].values():
        if batch["status"] in {"Open", "Processing"}:
            live_parts.update(batch["parts"])
        elif batch["status"] == "Processed":
            live_parts.update(batch["errors"])
    parts = sorted(world["parts"].values(), key=lambda part: (part["created_at"], part["id"]), reverse=True)
    open_parts = [part["id"] for part in parts if part["status"] in d.OPEN or part["status"] == "Cancelled"][:84]
    live_parts.update(open_parts)
    for status in ("Awaiting Payment", "On Hold", "Awaiting Shipment", "Cancelled"):
        live_parts.update(part["id"] for part in [p for p in parts if p["status"] == status][:5])
    tracking_sample = {label["id"] for status in g.TRACKING[1:] for label in [row for row in labels if row["status"] == status][:7]}
    render_labels = [
        label
        for index, label in enumerate(labels)
        if index < 36 or label["part"] in live_parts or label["ship_date"] >= today or label["id"] in tracking_sample
    ]
    live_parts.update(label["part"] for label in render_labels if label["part"] in world["parts"])
    # Keep lineage for the currently displayed split and combined orders.
    related = {order_id for id_ in live_parts if id_ in world["parts"] for order_id in d.part_orders(world["parts"][id_])}
    live_parts.update(part["id"] for part in parts if part["host"] in related)
    chosen = [part for part in parts if part["id"] in live_parts]
    orders = {order_id for part in chosen for order_id in d.part_orders(part)}
    return chosen, render_labels, orders


def _address_view(address):
    return {key: value for key, value in address.items() if value}


def _part_view(part, world):
    fields = (
        "id",
        "host",
        "status",
        "created_at",
        "updated_at",
        "location",
        "service",
        "package",
        "ounces",
        "size",
        "confirmation",
        "insurance",
        "ship_date",
        "ship_by",
        "hold_until",
        "assignee",
        "tags",
        "notes",
        "pins",
        "gift",
        "batch",
        "label",
        "voided",
        "combined_into",
        "split_from",
        "address_locked",
    )
    origin = commands.removal_origin(world, part) if part["split_from"] else None
    closed = part["status"] in {"Shipped", "Cancelled", "Combined", "Removed"} and part["id"] not in world["focus"]
    prepare_only = {"insurance", "size", "ship_date", "hold_until", "confirmation", "package"}
    return {
        **{key: part[key] for key in fields if not closed or key not in prepare_only},
        "address": _address_view(part["address"]),
        "items": part["items"],
        "can_revert": part["original_address"] is not None,
        "activity": [entry for entry in part["activity"] if entry["at"] >= world["start"] - 60 * g.DAY][-2 if closed else -6 :],
        "rate": d.quote(part),
        "problem": d.config_error(part),
        "origin": origin["id"] if origin else None,
    }


def _public_records(world):
    parts, labels, orders = _recent(world)
    current_parts = {p["id"] for p in parts}
    visible_labels = {label["id"] for label in labels}
    label_views = {}
    for label in labels:
        view = {key: value for key, value in label.items() if key not in {"address", "messages"}}
        if label["ship_date"] >= g.local_day(world["start"]) - g.DAY or label["part"] in world["focus"]:
            view["address"] = _address_view(label["address"]) if label["address"] != world["parts"][label["part"]]["address"] else None
            view["messages"] = label["messages"]
        else:
            view["address"] = None
            view["messages"] = []
        label_views[label["id"]] = view
    groups = defaultdict(list)
    for part in parts:
        if part["status"] == "Awaiting Shipment" and part["items"]:
            groups[d.same_destination(part)].append(part)
    alerts = []
    for candidates in groups.values():
        if len({p["host"] for p in candidates}) < 2:
            continue
        ids = [p["id"] for p in candidates]
        key = "|".join(sorted(ids))
        if key not in world["dismissed_alerts"]:
            alerts.append(
                {
                    "id": candidates[0]["id"],
                    "parts": ids,
                    "recipient": candidates[0]["address"]["name"],
                    "address": candidates[0]["address"],
                }
            )
    count = Counter()
    status_order = {name: index for index, name in enumerate(("Awaiting Shipment", "On Hold", "Awaiting Payment", "Shipped", "Cancelled"))}
    order_states = {}
    for part in world["parts"].values():
        status = part["status"]
        if part["host"] and status != "Removed":
            count[status] += 1
        if status in status_order:
            for id_ in d.part_orders(part):
                if id_ not in order_states or status_order[status] < status_order[order_states[id_]]:
                    order_states[id_] = status
    history = sorted(world["batches"].values(), key=lambda batch: (batch["created_at"], batch["id"]), reverse=True)
    recent_batches = {batch["id"] for status in ("Processed", "Archived") for batch in [b for b in history if b["status"] == status][:12]}
    public = {
        "orders": {
            id_: {
                **{key: value for key, value in world["orders"][id_].items() if key not in {"address", "updates"}},
                "status": order_states.get(id_, "Cancelled"),
            }
            for id_ in sorted(orders)
        },
        "parts": {p["id"]: _part_view(p, world) for p in parts},
        "labels": label_views,
        "dispatch": {},
        "batches": {
            id_: record
            for id_, record in world["batches"].items()
            if record["status"] in {"Open", "Processing"}
            or id_ in recent_batches
            or any(label_id in visible_labels for label_id in record["labels"])
            or any(p in current_parts for p in record["parts"])
        },
        "manifests": dict(
            sorted(world["manifests"].items(), key=lambda pair: (pair[1]["ship_date"], pair[1]["created_at"]), reverse=True)[:35]
        ),
        "pickups": world["pickups"],
        "contacts": world["contacts"],
        "connections": world["connections"],
        "balance": world["balance"],
        "options": world["options"],
        "actor": world["actor"],
        "handoffs": world["handoffs"],
        "booking_closed": world["booking_closed"],
        "announcement": world["announcement"],
        "alerts": alerts,
        "counts": {
            "orders": len(world["orders"]),
            "parts": dict(count),
            "labels": len(world["labels"]),
            "batches": len(world["batches"]),
            "manifests": len(world["manifests"]),
            "pickups": len(world["pickups"]),
        },
        "directory": {
            "stores": g.STORES,
            "staff": g.STAFF,
            "locations": g.LOCATIONS,
            "carriers": g.CARRIERS,
            "accounts": g.ACCOUNTS,
            "services": g.SERVICES,
            "packages": g.PACKAGES,
            "tags": world["tags"],
            "tag_colors": g.TAG_COLORS,
            "confirmations": g.CONFIRMATIONS,
            "presets": g.PRESETS,
            "summary_options": g.SUMMARY_OPTIONS,
            "sort_options": g.SORT_OPTIONS,
            "pickup_services": d.PICKUP_SERVICE,
            "pickup_places": g.LOC_NOTES,
            "note_fields": d.NOTES,
        },
    }
    return _bound_public(public, world)


def _bound_public(public, world):
    budget = 249000
    size = len(json.dumps(public))
    if size <= budget:
        return public
    open_batch_parts = {id_ for batch in public["batches"].values() if batch["status"] in {"Open", "Processing"} for id_ in batch["parts"]}
    protected = open_batch_parts | set(world["focus"]) | {id_ for alert in public["alerts"] for id_ in alert["parts"]}
    for status, count in (("Awaiting Shipment", 8), ("Awaiting Payment", 5), ("On Hold", 5), ("Cancelled", 5)):
        # Preserve the newest shipments even when history and dispatch data fill the public payload.
        protected.update(part["id"] for part in [p for p in public["parts"].values() if p["status"] == status][:count])
    for status in g.TRACKING[1:]:
        protected.update(label["part"] for label in [row for row in public["labels"].values() if row["status"] == status][:5])
    protected_hosts = {part["host"] for part in public["parts"].values() if part["id"] in protected}
    protected.update(part["id"] for part in public["parts"].values() if part["host"] in protected_hosts)
    live = {
        label["part"]
        for label in public["labels"].values()
        if label["ship_date"] >= g.local_day(world["start"]) and label["void_at"] is None
    }
    children = defaultdict(set)
    for label in public["labels"].values():
        children[label["part"]].add(label["id"])
    priority = sorted(
        public["parts"].values(),
        key=lambda part: (
            part["id"] in protected,
            part["id"] in live,
            part["status"] in d.OPEN,
            part["created_at"],
            part["id"],
        ),
    )
    for entry in priority:
        id_ = entry["id"]
        if size <= budget:
            break
        if id_ in protected:
            continue
        del public["parts"][id_]
        size -= len(json.dumps(entry)) + len(json.dumps(id_))
        for label_id in children[id_]:
            label = public["labels"].pop(label_id)
            size -= len(json.dumps(label)) + len(json.dumps(label_id))
            if label["ship_date"] >= g.local_day(world["start"]) and label["void_at"] is None:
                fields = (
                    "id",
                    "number",
                    "part",
                    "orders",
                    "recipient",
                    "account",
                    "location",
                    "carrier",
                    "service",
                    "ship_date",
                    "tracking",
                    "status",
                    "ounces",
                    "void_at",
                    "manual",
                    "electronic",
                    "manifest",
                    "accepted_at",
                    "printed_at",
                )
                dispatch = {key: label[key] for key in fields}
                public["dispatch"][label_id] = dispatch
                size += len(json.dumps(dispatch)) + len(json.dumps(label_id)) + 4
    keep_orders = {order_id for part in public["parts"].values() for order_id in d.part_orders(part)} | {
        order_id for label in public["labels"].values() for order_id in label["orders"]
    }
    public["orders"] = {key: value for key, value in public["orders"].items() if key in keep_orders}
    return public


def _cache_public_records(world):
    # Freeze the versioned portion at discrete changes. At the half-second poll cadence,
    # publishing only recomputes the warehouse clock and the visible Age cells.
    world["public_records"] = deepcopy(_public_records(world))


def public_world(world):
    at = d.absolute(world)
    today = g.local_day(at)
    records = world["public_records"]
    ages = {}
    for id_, part in records["parts"].items():
        label = world["labels"].get(part["label"])
        end = label["created_at"] if label else at
        ages[id_] = max(0, int(end - world["orders"].get(part["host"], part)["created_at"]))
    clock = {
        "now": int(at),
        "elapsed": world["elapsed"],
        "today": today,
        "ages": ages,
        "default_date_next": bool(world["options"]["cutoff_on"] and at - today > world["options"]["cutoff_minute"] * 60),
    }
    return {**records, "clock": clock}


def terminal_reason(world):
    return None
