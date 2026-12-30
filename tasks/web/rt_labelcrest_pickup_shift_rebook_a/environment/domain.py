"""Shared shipping rules used by the engine, the commands and seed history."""

from math import ceil
import re

from . import generators as g
from . import rtcore

OPEN = {"Awaiting Payment", "On Hold", "Awaiting Shipment"}
SHIPPABLE = {"On Hold", "Awaiting Shipment"}
WEEK = 7 * g.DAY
NOTES = {
    "internal": "Internal Note",
    "from_buyer": "Note From Buyer",
    "to_buyer": "Note To Buyer",
    "gift": "Gift Note",
    "custom1": "Custom Field 1",
    "custom2": "Custom Field 2",
    "custom3": "Custom Field 3",
}
ADDRESS_FIELDS = {"name", "company", "street", "unit", "line3", "city", "region", "postal", "country", "phone", "email"}
CONFIG_FIELDS = {"location", "service", "package", "weight_lb", "weight_oz", "length", "width", "height", "confirmation", "insurance"}
PICKUP_SERVICE = {
    "postal": ["Postal Pickup"],
    "postal_east": ["Postal Pickup"],
    "anchor": ["Anchor Parcel"],
    "aster": ["Aster Ground", "Aster Express"],
}
PICKUP_FEES = {"postal": 0, "postal_east": 0, "anchor": 650, "aster": 0}
SCAN_SERVICES = {"post_ground", "post_priority", "post_express", "post_media", "post_east_ground", "cross_standard"}


class Refusal(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def require(condition, code, message):
    if not condition:
        raise Refusal(code, message)


def absolute(world, elapsed=None):
    return world["start"] + (world["elapsed"] if elapsed is None else elapsed) * world["params"]["time_scale"]


def episode(world, at):
    return (at - world["start"]) / world["params"]["time_scale"]


def queue_at(world, absolute_time, type_, args, priority=0, rank=0):
    return rtcore.schedule(world, episode(world, absolute_time), type_, args, priority=priority, rank=rank)


def day_arg(value):
    return isinstance(value, int) and not isinstance(value, bool) and 0 < value < 4102444800 and value == g.local_day(value)


def is_int(value, low, high):
    return isinstance(value, int) and not isinstance(value, bool) and low <= value <= high


def part_orders(part):
    return [id_ for id_ in dict.fromkeys([part["host"], *(item["order"] for item in part["items"])]) if id_ is not None]


def same_destination(part):
    address = part["address"]
    return tuple(" ".join(address[field].casefold().split()) for field in ("name", "street", "unit", "city", "region", "postal", "country"))


def touch(world, part, absolute_time, text, actor=None):
    part["updated_at"] = int(absolute_time)
    part["activity"].append({"at": int(absolute_time), "actor": actor or g.STAFF[world["actor"]]["name"], "text": text})
    part["activity"] = part["activity"][-64:]


def order_status(world, order):
    statuses = {p["status"] for p in world["parts"].values() if p["status"] not in {"Combined", "Removed"} and order in part_orders(p)}
    for status in ("Awaiting Shipment", "On Hold", "Awaiting Payment", "Shipped", "Cancelled"):
        if status in statuses:
            return status
    return "Cancelled"


def account_for(part):
    return g.SERVICES.get(part["service"], {}).get("account")


def carrier_for(part):
    return g.ACCOUNTS.get(account_for(part), {}).get("carrier", "post")


def service_name(service, account=""):
    if service not in g.SERVICES:
        return "—"
    entry = g.SERVICES[service]
    return f"{g.CARRIERS[g.ACCOUNTS[account or entry['account']]['carrier']]} {entry['name']}"


def default_date(world, part, at):
    day = g.local_day(at)
    carrier = carrier_for(part)
    location = part["location"] or "river"
    settings = world["options"]
    if (settings["cutoff_on"] and at - day > settings["cutoff_minute"] * 60) or not g.working_day(day, carrier, location):
        day = g.next_workday(day, carrier, location)
    return day


def label_date(world, part, at, override=None):
    return override or part["ship_date"] or default_date(world, part, at)


def date_error(part, day, at):
    today = g.local_day(at)
    if not day_arg(day) or day < today:
        return "Ship Date must be today or a future shipping day."
    if carrier_for(part) in {"post", "cross"} and day > today + WEEK:
        return "The Ship Date must be within seven days to create a postal label."
    return ""


def address_error(address):
    if not all(
        isinstance(address.get(key), str) and address[key].strip() for key in ("name", "street", "city", "region", "postal", "country")
    ):
        return "Enter the recipient name and a complete Ship To address."
    if len(address["street"]) > 40:
        return "Street Address must be 40 characters or less."
    if address["country"] != "US" or not re.fullmatch(r"[A-Za-z]{2}", address["region"]):
        return "Select a valid US state and country."
    if not re.fullmatch(r"\d{5}(?:-\d{4})?", address["postal"]):
        return "Enter a valid ZIP Code."
    if address.get("email") and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", address["email"]):
        return "Enter a valid email address."
    return ""


def config_error(part, *, address=True):
    if part["location"] not in g.LOCATIONS:
        return "No Ship From location has been selected."
    if part["service"] not in g.SERVICES:
        return "No postage provider has been selected."
    if part["package"] not in g.PACKAGES:
        return "No package type has been selected."
    service = g.SERVICES[part["service"]]
    if part["package"] not in service["packages"]:
        return "The package type is not available for this service."
    if not 0 < part["ounces"] <= service["max_oz"]:
        return "Enter a shipment weight within the service limit."
    if part["package"] in {"package", "tube"} and not all(part["size"]):
        return "Enter the package length, width and height."
    if address:
        return address_error(part["address"])
    return ""


def quote(part):
    service = g.SERVICES.get(part["service"])
    if not service or config_error(part, address=False):
        return None
    pounds = ceil(part["ounces"] / 16)
    if service["account"] in {"aster", "anchor", "anchor_direct"}:
        pounds = max(pounds, ceil(part["size"][0] * part["size"][1] * part["size"][2] / 139))
    zone = sum(int(digit) for digit in part["address"]["postal"][:5] if digit.isascii() and digit.isdigit()) % 5
    surcharge = 395 if part["confirmation"] in {"signature", "adult"} else 0
    return service["base"] + pounds * service["per_lb"] + zone * 22 + surcharge + ceil(part["insurance"] / 10000) * 135


def snapshot_label(world, part, at, day, id_, *, batch=None, manual=None, cost=None):
    account = account_for(part)
    manual = manual if manual is not None else {}
    service = part["service"]
    carrier = g.ACCOUNTS.get(account, {}).get("carrier", "")
    tracking = manual.get("tracking", "")
    if not manual and part["package"] not in {"large_envelope", "flat"}:
        tracking = f"{ {'post': '94', 'anchor': 'AP', 'aster': 'AE', 'cross': 'CP'}[carrier] }{id_[1:]:0>9}{str(int(at))[-5:]}"
    return {
        "id": id_,
        "number": id_[1:],
        "part": part["id"],
        "orders": part_orders(part),
        "recipient": part["address"]["name"],
        "address": dict(part["address"]),
        "location": part["location"],
        "carrier": carrier or manual.get("carrier", ""),
        "account": account,
        "service": service,
        "package": part["package"],
        "ounces": part["ounces"],
        "size": part["size"][:],
        "confirmation": part["confirmation"],
        "tracking": tracking,
        "created_at": int(at),
        "ship_date": day,
        "status": "Label Created",
        "cost": quote(part) if cost is None else cost,
        "batch": batch,
        "manifest": None,
        "electronic": bool(account and g.ACCOUNTS[account]["manifest"] == "electronic" and not manual),
        "printed_at": None,
        "packing_printed_at": None,
        "notified": "",
        "notified_orders": [],
        "accepted_at": None,
        "delivered_at": None,
        "void_at": None,
        "void_eligible": not manual,
        "void_deadline": None if manual else int(at) + g.ACCOUNTS[account]["void_days"] * g.DAY,
        "manual": bool(manual),
        "pickup": None,
        "messages": world["options"]["messages"][:],
    }


def purchase(world, part, at, day, *, batch=None, manual=None):
    world["label_seq"] += 1
    id_ = f"l{world['label_seq']}"
    label = snapshot_label(world, part, at, day, id_, batch=batch, manual=manual, cost=0 if manual else None)
    world["labels"][id_] = label
    if not manual and g.ACCOUNTS[label["account"]]["prepaid"]:
        world["balance"] -= label["cost"]
    part["label"] = id_
    part["status"] = "Shipped"
    part["hold_until"] = None
    rtcore.cancel_where(world, "HOLD_RELEASED", part=part["id"])
    for order_id in label["orders"]:
        world["orders"][order_id]["updates"] = False
    if (
        (not manual or manual.get("notify", True))
        and not part["voided"]
        and any(world["orders"][id_]["store"] != "manual" for id_ in label["orders"])
    ):
        label["notified"] = "Pending"
        queue_at(world, at + world["params"]["notification_delay"], "MARKETPLACE_NOTIFIED", {"label": id_}, priority=30)
    if label["void_deadline"] is not None:
        queue_at(world, label["void_deadline"], "VOID_WINDOW_EXPIRED", {"label": id_}, priority=10)
    touch(world, part, at, "Marked as shipped." if manual else f"Label created. {label['tracking']}".strip())
    rtcore.note(
        world,
        episode(world, at),
        "LABEL_CREATED",
        {"label": id_, "part": part["id"], "ship_date": day, "batch": batch, "manual": bool(manual)},
    )
    return label


def owns_batch(world, batch):
    return not batch or batch["status"] in {"Archived", "Cancelled"} or batch["assignee"] in {"", world["actor"]}


def reassign_batch(world, batch, assignee, at, actor=None):
    batch["assignee"] = assignee
    for id_ in batch["parts"]:
        part = world["parts"].get(id_)
        if part and part["batch"] == batch["id"]:
            part["assignee"] = assignee
            touch(world, part, at, f"Batch assigned to {g.STAFF[assignee]['name']}.", actor)


def assign_batch(world, part, new_id):
    previous = part["batch"]
    if previous and previous != new_id and world["batches"][previous]["status"] == "Open":
        members = world["batches"][previous]["parts"]
        if part["id"] in members:
            members.remove(part["id"])
    part["batch"] = new_id
    if new_id:
        batch = world["batches"][new_id]
        if part["id"] not in batch["parts"]:
            batch["parts"].append(part["id"])
        if batch["assignee"]:
            part["assignee"] = batch["assignee"]


def new_batch(world, at, *, note=""):
    world["batch_seq"] += 1
    id_ = f"b{world['batch_seq']}"
    entry = g.batch(id_, str(world["batch_seq"]), at, assignee=world["actor"], note=note)
    world["batches"][id_] = entry
    return entry


def manifest_account(label):
    if label["carrier"] == "cross":
        return "postal"
    return label["account"]


def manifest_eligible(label):
    if label["manual"] or label["void_at"] is not None or label["manifest"] or not label["tracking"] or label["electronic"]:
        return False
    return label["service"] in SCAN_SERVICES or label["service"] in {"aster_ground", "aster_home"}


def close_form(world, labels, at):
    starting = labels[0]
    world["manifest_seq"] += 1
    id_ = f"m{world['manifest_seq']}"
    form = {
        "id": id_,
        "number": f"EOD-{world['manifest_seq']}",
        "account": manifest_account(starting),
        "location": starting["location"],
        "ship_date": starting["ship_date"],
        "labels": [label["id"] for label in labels],
        "created_at": int(at),
        "printed_at": None,
        "accepted_at": None,
        "preview_ready": world["params"]["manifest_preview_delay"] == 0,
        "actor": world["actor"],
    }
    world["manifests"][id_] = form
    for label in labels:
        label["manifest"] = id_
        label["void_eligible"] = False
        rtcore.cancel_where(world, "VOID_WINDOW_EXPIRED", label=label["id"])
    if not form["preview_ready"]:
        queue_at(world, at + world["params"]["manifest_preview_delay"], "MANIFEST_PREVIEW_READY", {"manifest": id_}, priority=30)
    rtcore.note(
        world,
        episode(world, at),
        "MANIFEST_CLOSED",
        {"manifest": id_, "account": form["account"], "location": form["location"], "ship_date": form["ship_date"], "count": len(labels)},
    )
    return form


def pickup_labels(world, account, location, service, day):
    return [
        label
        for label in world["labels"].values()
        if label["account"] == account
        and label["location"] == location
        and label["ship_date"] == day
        and label["void_at"] is None
        and label["accepted_at"] is None
        and not label["manual"]
        and label["service"] != "post_media"
        and (service != "Aster Ground" or label["service"] in {"aster_ground", "aster_home"})
        and (service != "Aster Express" or label["service"] == "aster_express")
    ]


def pickup_day(world, account, location, at):
    carrier = g.ACCOUNTS[account]["carrier"]
    day = g.next_workday(g.local_day(at), carrier, location, pickup=True)
    if carrier == "post" and at - g.local_day(at) < 2 * 3600 and g.working_day(g.local_day(at), carrier, location, pickup=True):
        day = g.local_day(at)
    return day


def schedule_pickup_route(world, pickup, at):
    """The truck's default visit is the middle of the available window."""
    rtcore.cancel_where(world, "CARRIER_HANDOFF", pickup=pickup["id"])
    carrier = g.ACCOUNTS[pickup["account"]]["carrier"]
    middle = pickup["date"] + (pickup["ready"] + pickup["close"]) * 30
    handoff = max(middle, min(pickup["date"] + pickup["close"] * 60, at + 60))
    queue_at(
        world,
        handoff,
        "CARRIER_HANDOFF",
        {"carrier": carrier, "location": pickup["location"], "date": pickup["date"], "pickup": pickup["id"]},
        priority=50,
    )


def mark_scan(world, label, status, at):
    label["status"] = status
    if label["accepted_at"] is None:
        label["accepted_at"] = int(at)
    if status == "Delivered":
        label["delivered_at"] = int(at)
    label["void_eligible"] = False
    rtcore.cancel_where(world, "VOID_WINDOW_EXPIRED", label=label["id"])


def normal_order_ids(part):
    return {item["order"] for item in part["items"]}
