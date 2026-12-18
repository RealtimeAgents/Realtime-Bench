"""Operator commands for the shipping desk. Preconditions precede all mutations."""

from collections import defaultdict
from copy import deepcopy
from math import ceil
import re

from . import domain as d
from . import generators as g
from . import rtcore
from .domain import require


def declaration(args, ui, actions, doc):
    return {"args": args, "ui": ui, "ui_actions": actions, "doc": doc}


COMMANDS = {
    "create_order": declaration(
        {"address": "Ship To address", "items": "list of local item rows", "paid": "bool"},
        "Orders > New Order > enter Ship To and item > Save",
        14,
        "Create a local Manual Orders record.",
    ),
    "edit_items": declaration(
        {"part": "preparation ID", "items": "replacement list of editable item rows"},
        "Order Details > Add / Edit Items > Remove line > Save",
        4,
        "Add, edit, or remove locally managed shipment lines.",
    ),
    "hold": declaration(
        {"parts": "list of preparation IDs", "until": "local midnight or null for next day"},
        "Orders > select shipment > Hold > Hold",
        3,
        "Set Hold Until on selected waiting shipments.",
    ),
    "release": declaration(
        {"parts": "list of held preparation IDs"},
        "Orders > On Hold > select shipment > Remove Hold > Yes, Remove Hold",
        4,
        "Remove Hold and return to Awaiting Shipment.",
    ),
    "cancel": declaration(
        {"parts": "list of preparation IDs"},
        "Orders > select shipment > Other Actions > Cancel > Continue",
        4,
        "Cancel selected unshipped shipments in this account.",
    ),
    "restore": declaration(
        {"parts": "list of cancelled preparation IDs"}, "Orders > Cancelled > select shipment > Restore", 3, "Restore to Awaiting Shipment."
    ),
    "mark_paid": declaration(
        {"parts": "list of unpaid preparation IDs"},
        "Orders > Awaiting Payment > select shipment > Mark as Paid",
        3,
        "Mark a local order paid.",
    ),
    "assign": declaration(
        {"parts": "list of preparation IDs", "assignee": "staff ID or empty"},
        "Orders > select shipment > Assign To > user",
        3,
        "Assign shipments or select Nobody.",
    ),
    "set_ship_by": declaration(
        {"parts": "list of preparation IDs", "date": "local midnight or null", "days": "days after order date or null"},
        "Order Details > Ship By > choose date",
        3,
        "Set a single or bulk Ship By target date.",
    ),
    "configure": declaration(
        {"part": "preparation ID", "field": "configuration field", "value": "option ID or integer"},
        "Order Details > Configure Shipment > open field > choose option",
        3,
        "Edit one field of an unshipped preparation.",
    ),
    "bulk_configure": declaration(
        {"parts": "list of preparation IDs", "field": "shipment option", "value": "option ID, number, or dimension list"},
        "Orders > select shipments > Bulk Update > field > choose value > Update Selection",
        6,
        "Bulk update a single shipping option.",
    ),
    "apply_preset": declaration(
        {"parts": "list of preparation IDs", "preset": "account preset ID"},
        "Order Details > Preset > choose preset",
        3,
        "Apply an existing shipping preset.",
    ),
    "apply_rate": declaration(
        {"part": "preparation ID", "configuration": "rate configuration"},
        "Order Details > Browse Rates > choose carrier > choose service > Configure Label",
        5,
        "Apply the chosen carrier rate configuration to a preparation.",
    ),
    "set_ship_date": declaration(
        {"part": "preparation ID", "date": "local midnight or null"},
        "Order Details > Ship Today > choose date",
        3,
        "Set explicit Ship Date before buying.",
    ),
    "save_address": declaration(
        {"part": "preparation ID", "changes": "address fields to update", "locked": "bool", "all_open": "bool"},
        "Order Details > Ship To Address > Edit > toggle address lock > Save",
        4,
        "Save Ship To fields and optional store update lock.",
    ),
    "validate_address": declaration(
        {"parts": "list of preparation IDs", "revert": "bool"},
        "Order Details > Validate Address",
        2,
        "Validate or revert to the address before validation.",
    ),
    "set_note": declaration(
        {"part": "preparation ID", "field": "note field", "text": "text", "pinned": "bool"},
        "Order Details > Notes > edit field > Save",
        5,
        "Update or pin a shipment note.",
    ),
    "set_tags": declaration(
        {"parts": "list of preparation IDs", "add": "list of tag IDs", "remove": "list of tag IDs"},
        "Orders > select shipment > Tag > toggle a tag",
        3,
        "Add and remove the selected tag chips.",
    ),
    "save_tag": declaration(
        {"tag": "tag ID or null", "name": "text", "color": "palette ID"},
        "Orders > Tag > Manage Tags > Edit > change name > Save",
        6,
        "Create or edit an account tag.",
    ),
    "delete_tag": declaration(
        {"tag": "tag ID"}, "Orders > Tag > Manage Tags > Delete > Delete", 4, "Delete a tag and remove it from shipments."
    ),
    "set_gift": declaration(
        {"part": "preparation ID", "gift": "bool"}, "Order Details > This is a gift", 2, "Edit the shipment gift flag."
    ),
    "split": declaration(
        {"part": "source preparation ID", "moves": "list of {item, qty, destination}; destination is existing ID or new"},
        "Order Details > Split Ship > Shipment > choose new shipment > Save",
        5,
        "Move all or part of line items into another shipment.",
    ),
    "create_shipment": declaration({"part": "preparation ID"}, "Order Details > Shipments > +", 2, "Create an additional empty shipment."),
    "remove_shipment": declaration(
        {"part": "preparation ID"},
        "Order Details > Remove Shipment > Remove shipment",
        2,
        "Remove an empty shipment, or return separated lines to their source order.",
    ),
    "combine": declaration(
        {"parts": "list of preparation IDs", "survivor": "preparation ID"},
        "Orders > select shipments > Other Actions > Combine Shipments > Combine",
        5,
        "Move lines into the chosen surviving preparation.",
    ),
    "dismiss_alert": declaration(
        {"parts": "list of candidate preparation IDs"},
        "Orders > Order Alerts > Combine Shipments > select group > Dismiss",
        4,
        "Dismiss this combination suggestion.",
    ),
    "create_batch": declaration({}, "Orders > Open Batches > + Create New Batch", 1, "Create a numbered open batch."),
    "add_to_batch": declaration(
        {"parts": "list of preparation IDs", "batch": "open batch ID"},
        "Orders > select shipment > Open Batches > + beside batch",
        2,
        "Move selected shipments to the indicated open batch.",
    ),
    "remove_from_batch": declaration(
        {"batch": "open batch ID", "parts": "list of preparation IDs"},
        "Orders > open batch > select shipment > Remove from Batch",
        3,
        "Remove selected shipments without cancelling the orders.",
    ),
    "edit_batch": declaration(
        {"batch": "batch ID", "field": "name or note", "text": "text"},
        "Orders > open batch > edit name > Enter",
        4,
        "Edit a batch's display name or note.",
    ),
    "assign_batch": declaration(
        {"batches": "list of batch IDs", "assignee": "staff ID or empty"},
        "Shipments > Batches > Open > select batch > Assign Batch > choose user > Update Assignment",
        7,
        "Change the batch assignee.",
    ),
    "cancel_batch": declaration(
        {"batches": "list of open batch IDs"},
        "Orders > open batch > Cancel Batch > Continue",
        3,
        "Cancel the batch and release its unbought shipments.",
    ),
    "process_batch": declaration(
        {
            "batch": "open batch ID",
            "parts": "selected preparation IDs or empty for all",
            "date": "local midnight or null",
            "print": "bool",
            "funds": "cents",
        },
        "Orders > open batch > Process Shipments > Continue",
        3,
        "Confirm cost and start label processing.",
    ),
    "retry_batch": declaration(
        {"batch": "processed batch ID"},
        "Shipments > Batches > Processed > batch > Errors > Retry All Failures",
        6,
        "Retry only the labels without a successful purchase.",
    ),
    "archive_batch": declaration(
        {"batches": "list of open or processed batch IDs"},
        "Shipments > Batches > Open > select batch > Archive Batch > Continue",
        5,
        "Archive the selected batch records.",
    ),
    "mark_batch_printed": declaration(
        {"batch": "processed batch ID", "printed": "bool"},
        "Shipments > Batches > Processed > batch > printed checkbox",
        5,
        "Set or clear the batch printed flag.",
    ),
    "buy_labels": declaration(
        {"parts": "list of preparation IDs", "date": "local midnight or null", "print": "bool", "funds": "cents"},
        "Orders > select shipment > Create + Print Label",
        2,
        "Buy one label, or review and process an ad hoc batch.",
    ),
    "buy_standalone_label": declaration(
        {
            "address": "Ship To address",
            "configuration": "rate configuration",
            "date": "local midnight or null",
            "print": "bool",
            "funds": "cents",
        },
        "Rates > postal code > Browse Rates > choose carrier > choose service > Configure Label > Ship To fields > Create + Print Label",
        16,
        "Buy a label without making an order.",
    ),
    "print_document": declaration(
        {
            "kind": "label, packing, pick, summary or manifest",
            "labels": "list of label IDs",
            "parts": "list of preparation IDs",
            "batch": "batch ID or null",
            "manifest": "form ID or null",
            "method": "browser or download",
        },
        "Print Preview > Browser Print or Download",
        1,
        "Print or download the selected local shipping document.",
    ),
    "void_label": declaration(
        {"labels": "list of label IDs"},
        "Shipments > select shipment > Void Label > Continue",
        4,
        "Request carrier void and restore the order for relabelling.",
    ),
    "mark_shipped": declaration(
        {"parts": "preparation IDs", "shipments": "map of preparation ID to shipment fields"},
        "Orders > select shipment > Other Actions > Mark As Shipped > Mark as Shipped",
        4,
        "Record shipping bought elsewhere without postage.",
    ),
    "notify_marketplace": declaration(
        {"labels": "list of label IDs"},
        "Shipments > select shipment > Notify Marketplace",
        3,
        "Send or retry the carrier tracking notification.",
    ),
    "update_tracking": declaration(
        {"labels": "list of label IDs"}, "Shipments > select shipment > Update Tracking", 3, "Request current carrier tracking."
    ),
    "close_shipments": declaration(
        {"labels": "list of label IDs"},
        "Shipments > End of Day > select carrier group > Close Shipments > Continue",
        5,
        "Close the chosen eligible labels onto the form.",
    ),
    "save_label_settings": declaration(
        {"changes": "map of changed Label Document Options"},
        "Settings > Printing > Printing Setup > Label Document Options > edit setting > Save Settings",
        6,
        "Set account-wide Label Document Options.",
    ),
    "schedule_pickup": declaration(
        {
            "account": "carrier account ID",
            "location": "Ship From ID",
            "service": "pickup service",
            "contact": "contact ID",
            "date": "local midnight",
            "ready": "minutes after midnight",
            "close": "minutes after midnight",
        },
        "Shipments > Carrier Pickups > Schedule a Pickup > account > contact > Schedule Pickup",
        7,
        "Book a standard pickup with the matching carrier labels.",
    ),
    "cancel_pickup": declaration(
        {"pickup": "pickup ID"},
        "Shipments > Carrier Pickups > select pickup > Cancel Pickup > Continue",
        5,
        "Cancel a pickup before its carrier change cutoff.",
    ),
    "save_pickup_contact": declaration(
        {"contact": "contact ID or null", "location": "Ship From ID", "details": "contact fields"},
        "Pickup Contact > Save Contact",
        9,
        "Save the new or edited contact at the pickup location.",
    ),
    "delete_pickup_contact": declaration(
        {"contact": "contact ID", "location": "Ship From ID"},
        "Schedule Pickup > contact gear > Delete",
        6,
        "Remove the contact from the selected location.",
    ),
    "request_manual_pickup": declaration(
        {
            "location": "Ship From ID",
            "counts": "integer counts by service",
            "ounces": "total ounces",
            "place": "pickup place",
            "instructions": "text",
            "first": "given name",
            "last": "family name",
        },
        "Shipments > Carrier Pickups > Manual Postal Pickups > enter service counts, total weight and contact name > Request pickup",
        12,
        "Request a manual postal pickup with declared package counts.",
    ),
}


def get(world, table, id_):
    require(isinstance(id_, str) and id_ in world[table], "not_found", "That record is no longer available. Reload and try again.")
    return world[table][id_]


def selection(world, table, ids):
    require(isinstance(ids, list) and 0 < len(ids) <= 500, "selection", "Select between one and 500 records.")
    require(all(isinstance(id_, str) for id_ in ids), "selection", "Select valid records.")
    return [get(world, table, id_) for id_ in dict.fromkeys(ids)]


def batch_access(world, batch):
    require(d.owns_batch(world, batch), "batch_assignee", "Only the assigned user can change shipments in this batch.")


def editable(world, part):
    batch = world["batches"].get(part["batch"], {})
    batch_access(world, batch)
    require(part["status"] in d.OPEN, "shipment_readonly", "This shipment can no longer be edited.")
    require(part["id"] not in batch.get("jobs", {}), "processing", "This shipment is being processed in a batch.")


def waiting(world, parts, statuses=d.OPEN):
    for part in parts:
        editable(world, part)
        require(part["status"] in statuses, "order_status", "This action is not available for the selected order status.")


def _ship_to(address):
    require(
        isinstance(address, dict)
        and set(address) <= d.ADDRESS_FIELDS
        and all(isinstance(value, str) and len(value) <= 120 for value in address.values()),
        "address",
        "Check the Ship To address fields.",
    )
    clean = {key: address.get(key, "").strip() for key in sorted(d.ADDRESS_FIELDS)}
    error = d.address_error(clean)
    require(not error, "address", error)
    clean["validation"] = "Address Validated"
    return clean


def _draft_part(id_, host, at, address, actor):
    return {
        "id": id_,
        "host": host,
        "created_at": int(at),
        "updated_at": int(at),
        "status": "Awaiting Shipment",
        "items": [],
        "address": address,
        "original_address": None,
        "address_locked": False,
        "location": "river",
        "service": "",
        "package": "",
        "ounces": 0,
        "size": [0, 0, 0],
        "confirmation": "none",
        "insurance": 0,
        "ship_date": None,
        "ship_by": None,
        "hold_until": None,
        "assignee": actor,
        "tags": [],
        "notes": {},
        "pins": [],
        "gift": False,
        "batch": None,
        "label": None,
        "voided": [],
        "combined_into": None,
        "split_from": None,
        "activity": [],
    }


def _edited_lines(lines, existing, host, world):
    require(isinstance(lines, list) and len(lines) <= 20, "items", "Enter up to 20 item rows.")
    by_id = {line["id"]: line for line in existing}
    clean = []
    seen = set()
    index = world["item_seq"]
    for line in lines:
        require(isinstance(line, dict) and set(line) == {"id", "sku", "name", "qty", "cents"}, "items", "Enter complete item information.")
        name, sku, qty, cents, id_ = line["name"], line["sku"], line["qty"], line["cents"], line["id"]
        require(
            isinstance(name, str)
            and 0 < len(name.strip()) <= 80
            and isinstance(sku, str)
            and len(sku.strip()) <= 40
            and d.is_int(qty, 1, 999)
            and d.is_int(cents, 0, 1000000),
            "items",
            "Enter an item name, a positive quantity and a valid price.",
        )
        original = {}
        if id_ is not None:
            require(id_ in by_id and id_ not in seen, "items", "One or more items cannot be edited.")
            original = by_id[id_]
        else:
            index += 1
            id_ = f"i{host[1:]}-local-{index}"
        seen.add(id_)
        clean.append(
            {
                "id": id_,
                "order": original.get("order", host),
                "sku": sku.strip(),
                "name": name.strip(),
                "qty": qty,
                "cents": cents,
                "option": original.get("option", ""),
                "added": True,
            }
        )
    return clean, index


def create_order(world, c, at):
    address = _ship_to(c["address"])
    require(isinstance(c["paid"], bool) and c["items"], "items", "Enter the order's items.")
    serial = world["manual_order_seq"] + 1
    id_, part_id = f"o{serial}", f"s{serial}"
    lines, item_seq = _edited_lines(c["items"], [], id_, world)
    order_number = f"LC-{serial}"
    order = {
        "id": id_,
        "number": order_number,
        "store": "manual",
        "created_at": int(at),
        "paid_at": int(at) if c["paid"] else None,
        "address": dict(address),
        "requested": "",
        "buyer_id": "",
        "updates": False,
    }
    part = _draft_part(part_id, id_, at, address, world["actor"])
    part["status"] = "Awaiting Shipment" if c["paid"] else "Awaiting Payment"
    part["items"] = lines
    world["item_seq"] = item_seq
    world["manual_order_seq"] = serial
    world["orders"][id_] = order
    world["parts"][part_id] = part
    d.touch(world, part, at, "Manual order created.")
    rtcore.note(world, d.episode(world, at), "MANUAL_ORDER_CREATED", {"order": id_, "part": part_id})
    return f"Order {order_number} created."


def edit_items(world, c, at):
    part = get(world, "parts", c["part"])
    editable(world, part)
    require(part["host"], "items", "This shipment has no order.")
    locked, editable_rows = [], []
    for item in part["items"]:
        if item.get("added") or world["orders"][item["order"]]["store"] == "manual":
            editable_rows.append(item)
        else:
            locked.append(item)
    lines, item_seq = _edited_lines(c["items"], editable_rows, part["host"], world)
    world["item_seq"] = item_seq
    part["items"] = locked + lines
    d.touch(world, part, at, "Shipment items updated.")
    return "Shipment items saved."


def hold(world, c, at):
    parts = selection(world, "parts", c["parts"])
    waiting(world, parts, d.SHIPPABLE)
    until = c["until"] if c["until"] is not None else g.local_day(at) + g.DAY
    require(d.day_arg(until) and until > g.local_day(at), "hold_date", "Choose a future Hold Until date.")
    for part in parts:
        part["status"] = "On Hold"
        part["hold_until"] = until
        rtcore.cancel_where(world, "HOLD_RELEASED", part=part["id"])
        d.queue_at(world, until, "HOLD_RELEASED", {"part": part["id"], "until": until}, priority=20)
        d.touch(world, part, at, "Shipment placed on hold.")
    return "The selected shipments were placed On Hold."


def release(world, c, at):
    parts = selection(world, "parts", c["parts"])
    waiting(world, parts, {"On Hold"})
    for part in parts:
        part["status"] = "Awaiting Shipment"
        part["hold_until"] = None
        rtcore.cancel_where(world, "HOLD_RELEASED", part=part["id"])
        d.touch(world, part, at, "Hold removed.")
    return "Hold removed."


def cancel(world, c, at):
    parts = selection(world, "parts", c["parts"])
    waiting(world, parts)
    for part in parts:
        part["status"] = "Cancelled"
        part["hold_until"] = None
        rtcore.cancel_where(world, "HOLD_RELEASED", part=part["id"])
        d.assign_batch(world, part, None)
        for id_ in d.part_orders(part):
            world["orders"][id_]["updates"] = False
        d.touch(world, part, at, "Shipment cancelled.")
    return "The selected shipments were cancelled."


def restore(world, c, at):
    parts = selection(world, "parts", c["parts"])
    require(all(p["status"] == "Cancelled" for p in parts), "not_cancelled", "Only cancelled shipments can be restored.")
    for part in parts:
        part["status"] = "Awaiting Shipment"
        d.touch(world, part, at, "Shipment restored.")
    return "The selected shipments were restored."


def mark_paid(world, c, at):
    parts = selection(world, "parts", c["parts"])
    waiting(world, parts, {"Awaiting Payment"})
    for part in parts:
        part["status"] = "Awaiting Shipment"
        world["orders"][part["host"]]["paid_at"] = int(at)
        d.touch(world, part, at, "Order marked as paid.")
    return "The selected orders were marked as paid."


def assign(world, c, at):
    parts = selection(world, "parts", c["parts"])
    assignee = c["assignee"]
    require(assignee in {"", *g.STAFF}, "assignee", "Select an available user.")
    require(all(p["status"] not in {"Combined", "Removed"} for p in parts), "order_status", "Select an active shipment.")
    for part in parts:
        batch_access(world, world["batches"].get(part["batch"]))
    for part in parts:
        part["assignee"] = assignee
        d.touch(world, part, at, f"Assigned to {g.STAFF.get(assignee, {'name': 'Nobody'})['name']}.")
    return "Assignment updated."


def set_ship_by(world, c, at):
    parts = selection(world, "parts", c["parts"])
    waiting(world, parts)
    date, days = c["date"], c["days"]
    require(date is None or d.day_arg(date), "ship_by_date", "Enter a valid Ship By Date.")
    require(days is None or (date is None and d.is_int(days, 0, 365)), "ship_by_days", "Enter between 0 and 365 days after the order date.")
    for part in parts:
        part["ship_by"] = date if days is None else g.local_day(world["orders"][part["host"]]["created_at"]) + days * g.DAY
        d.touch(world, part, at, "Ship By date updated.")
    return "Ship By date updated."


def configure(world, c, at):
    part = get(world, "parts", c["part"])
    editable(world, part)
    field, value = c["field"], c["value"]
    options = {"location": g.LOCATIONS, "service": g.SERVICES, "package": g.PACKAGES, "confirmation": g.CONFIRMATIONS}
    require(field in d.CONFIG_FIELDS, "field", "Choose a valid shipping option.")
    if field in options:
        require(
            value in options[field] or (value == "" and field != "confirmation"), "shipping_option", "Select an available shipping option."
        )
        part[field] = value
        if field == "service" and value and part["package"] not in g.SERVICES[value]["packages"]:
            part["package"] = ""
    elif field in {"weight_lb", "weight_oz"}:
        require(d.is_int(value, 0, 150 if field == "weight_lb" else 15), "weight", "Enter a valid shipment weight.")
        part["ounces"] = value * 16 + part["ounces"] % 16 if field == "weight_lb" else part["ounces"] // 16 * 16 + value
    elif field in {"length", "width", "height"}:
        require(d.is_int(value, 0, 108), "dimensions", "Enter a dimension between 0 and 108 inches.")
        part["size"][["length", "width", "height"].index(field)] = value
    else:
        require(d.is_int(value, 0, 500000), "insurance", "Enter a valid insurance amount.")
        part[field] = value
    d.touch(world, part, at, "Shipping configuration updated.")
    return "Shipment configuration updated."


def bulk_configure(world, c, at):
    parts = selection(world, "parts", c["parts"])
    waiting(world, parts)
    field, value = c["field"], c["value"]
    options = {"location": g.LOCATIONS, "service": g.SERVICES, "package": g.PACKAGES, "confirmation": g.CONFIRMATIONS}
    if field in options:
        require(value in options[field], "shipping_option", "Select an available shipping option.")
    elif field == "ounces":
        require(d.is_int(value, 1, 2400), "weight", "Enter a valid shipment weight.")
    elif field == "size":
        require(
            isinstance(value, list) and len(value) == 3 and all(d.is_int(v, 0, 108) for v in value),
            "dimensions",
            "Enter dimensions in whole inches.",
        )
    elif field == "insurance":
        require(d.is_int(value, 0, 500000), "insurance", "Enter a valid insurance amount.")
    else:
        require(False, "field", "Choose a shipping option to update.")
    for part in parts:
        part[field] = deepcopy(value)
        if field == "service" and part["package"] not in g.SERVICES[value]["packages"]:
            part["package"] = ""
        d.touch(world, part, at, "Shipping configuration updated in bulk.")
    return "Shipping options updated."


def apply_preset(world, c, at):
    parts = selection(world, "parts", c["parts"])
    waiting(world, parts)
    require(c["preset"] in g.PRESETS, "preset", "Select an available shipping preset.")
    preset = g.PRESETS[c["preset"]]
    for part in parts:
        part.update(preset["changes"])
        d.touch(world, part, at, f"Shipping preset applied: {preset['name']}.")
    return "Shipping preset applied."


def _rated_configuration(configuration):
    keys = {"location", "service", "package", "ounces", "size", "confirmation", "insurance"}
    require(isinstance(configuration, dict) and set(configuration) == keys, "shipping_configuration", "Complete the shipment information.")
    cfg = deepcopy(configuration)
    require(
        cfg["location"] in g.LOCATIONS
        and cfg["service"] in g.SERVICES
        and cfg["package"] in g.PACKAGES
        and cfg["confirmation"] in g.CONFIRMATIONS
        and d.is_int(cfg["ounces"], 1, 2400)
        and d.is_int(cfg["insurance"], 0, 500000)
        and isinstance(cfg["size"], list)
        and len(cfg["size"]) == 3
        and all(d.is_int(value, 0, 108) for value in cfg["size"]),
        "shipping_configuration",
        "Check the Ship From, service, packaging, weight and dimensions.",
    )
    error = d.config_error(cfg, address=False)
    require(not error, "shipping_configuration", error)
    return cfg


def apply_rate(world, c, at):
    part = get(world, "parts", c["part"])
    editable(world, part)
    settings = _rated_configuration(c["configuration"])
    account = g.SERVICES[settings["service"]]["account"]
    require(world["connections"][account] == "Active", "carrier_connection", "The carrier account is currently unavailable.")
    require(settings["insurance"] == part["insurance"], "shipping_configuration", "Change insurance in Configure Shipment.")
    part.update(settings)
    d.touch(world, part, at, "Rate Browser configuration applied.")
    return "Shipment configuration updated."


def set_ship_date(world, c, at):
    part = get(world, "parts", c["part"])
    editable(world, part)
    date = c["date"]
    error = "" if date is None else d.date_error(part, date, at)
    require(not error, "ship_date", error)
    part["ship_date"] = date
    d.touch(world, part, at, "Scheduled Ship Date updated.")
    return "Ship Date updated."


def save_address(world, c, at):
    part = get(world, "parts", c["part"])
    editable(world, part)
    changes = c["changes"]
    require(
        isinstance(changes, dict)
        and set(changes) <= d.ADDRESS_FIELDS
        and all(isinstance(v, str) and len(v) <= 120 for v in changes.values()),
        "address",
        "Check the Ship To address fields.",
    )
    require(isinstance(c["locked"], bool) and isinstance(c["all_open"], bool), "address", "Check the address options.")
    targets = [part]
    if c["all_open"]:
        targets = [p for p in world["parts"].values() if p["host"] == part["host"] and p["status"] in d.OPEN]
    results = []
    for target in targets:
        editable(world, target)
        address = {**target["address"], **{key: value.strip() for key, value in changes.items()}}
        error = d.address_error(address)
        require(not error, "address", error)
        results.append(address)
    for target, address in zip(targets, results, strict=True):
        target["original_address"] = None
        target["address"] = {**address, "validation": "Not Validated" if changes else address["validation"]}
        target["address_locked"] = c["locked"]
        d.touch(world, target, at, "Ship To address updated.")
    return "Ship To address saved."


def validate_address(world, c, at):
    parts = selection(world, "parts", c["parts"])
    waiting(world, parts)
    revert = c["revert"]
    require(isinstance(revert, bool), "address", "Choose an address action.")
    if revert:
        require(all(p["original_address"] for p in parts), "address", "There is no previous address to restore.")
    for part in parts:
        if revert:
            part["address"] = part["original_address"]
            part["original_address"] = None
        else:
            error = d.address_error(part["address"])
            if not error:
                updated = {**part["address"], "region": part["address"]["region"].upper()}
                if updated != part["address"]:
                    part["original_address"] = dict(part["address"])
                part["address"] = updated
            part["address"]["validation"] = "Invalid Address" if error else "Address Validated"
        d.touch(world, part, at, "Address validation updated.")
    return "Ship To address checked."


def set_note(world, c, at):
    part = get(world, "parts", c["part"])
    editable(world, part)
    field, value = c["field"], c["text"]
    require(
        field in d.NOTES and isinstance(value, str) and len(value) <= 2000 and isinstance(c["pinned"], bool),
        "note",
        "Enter a valid shipment note.",
    )
    part["notes"][field] = value.strip()
    if c["pinned"] and field not in part["pins"]:
        part["pins"].append(field)
    if not c["pinned"] and field in part["pins"]:
        part["pins"].remove(field)
    d.touch(world, part, at, f"{d.NOTES[field]} updated.")
    return "Note saved."


def set_tags(world, c, at):
    parts = selection(world, "parts", c["parts"])
    add, remove = c["add"], c["remove"]
    require(
        isinstance(add, list) and isinstance(remove, list) and all(tag in world["tags"] for tag in add + remove),
        "tag",
        "Select an available tag.",
    )
    require(not set(add) & set(remove), "tag", "A tag cannot be added and removed at the same time.")
    require(all(p["status"] not in {"Combined", "Removed"} for p in parts), "order_status", "Select an active shipment.")
    for part in parts:
        part["tags"] = list(dict.fromkeys([tag for tag in part["tags"] if tag not in remove] + add))
        d.touch(world, part, at, "Shipment tags updated.")
    return "Tags updated."


def save_tag(world, c, at):
    id_, name, color = c["tag"], c["name"], c["color"]
    require(color in g.TAG_COLORS and isinstance(name, str) and 0 < len(name.strip()) <= 32, "tag", "Enter a tag name and choose a color.")
    clean = name.strip()
    require(
        all(other_id == id_ or tag["name"].casefold() != clean.casefold() for other_id, tag in world["tags"].items()),
        "tag_exists",
        "A tag with this name already exists.",
    )
    if id_ is None:
        require(len(world["tags"]) < 40, "tag_limit", "There are too many tags. Remove an unused tag first.")
        world["tag_seq"] += 1
        id_ = f"tg{world['tag_seq']}"
    else:
        get(world, "tags", id_)
    world["tags"][id_] = {"name": clean, "color": g.TAG_COLORS[color]["color"]}
    return "Tag saved."


def delete_tag(world, c, at):
    id_ = c["tag"]
    get(world, "tags", id_)
    del world["tags"][id_]
    for part in world["parts"].values():
        if id_ in part["tags"]:
            part["tags"].remove(id_)
    return "Tag deleted."


def set_gift(world, c, at):
    part = get(world, "parts", c["part"])
    editable(world, part)
    require(isinstance(c["gift"], bool), "gift", "Choose whether this shipment is a gift.")
    part["gift"] = c["gift"]
    d.touch(world, part, at, "Gift option updated.")
    return "Gift option saved."


def _new_part(world, src, at):
    world["part_seq"] += 1
    id_ = f"s{world['part_seq']}"
    part = deepcopy(src)
    part.update(
        {
            "id": id_,
            "created_at": int(at),
            "updated_at": int(at),
            "status": "Awaiting Shipment",
            "items": [],
            "tags": [],
            "batch": None,
            "label": None,
            "voided": [],
            "combined_into": None,
            "split_from": src["id"],
            "activity": [],
            "hold_until": None,
            "ounces": 0,
        }
    )
    world["parts"][id_] = part
    return part


def split(world, c, at):
    src = get(world, "parts", c["part"])
    waiting(world, [src], {"Awaiting Shipment"})
    items = {item["id"]: item for item in src["items"]}
    moved = defaultdict(int)
    validated = []
    moves = c["moves"]
    require(isinstance(moves, list) and 0 < len(moves) <= 100, "split_quantity", "Choose items to move.")
    for move in moves:
        item, destination, qty = move["item"], move["destination"], move["qty"]
        require(item in items and d.is_int(qty, 1, items.get(item, {"qty": 0})["qty"]), "split_quantity", "Enter a valid quantity to move.")
        require(destination != src["id"], "split_destination", "Select another shipment.")
        if destination != "new":
            dest = get(world, "parts", destination)
            waiting(world, [dest], {"Awaiting Shipment"})
            require(dest["host"] == src["host"], "split_destination", "Select a shipment in this order.")
        require(item not in moved, "split_quantity", "Choose one destination per item before saving.")
        moved[item] = qty
        validated.append((item, destination, qty))
    remaining_qty = sum(i["qty"] for i in src["items"]) - sum(moved.values())
    require(remaining_qty > 0, "split_empty", "Leave at least one item in the original shipment.")
    new = _new_part(world, src, at) if any(dest == "new" for _, dest, _ in validated) else None
    total_qty = sum(i["qty"] for i in src["items"])
    original_weight = src["ounces"]
    touched = set()
    for index, (item_id, destination, qty) in enumerate(validated, 1):
        item = items[item_id]
        target = new if destination == "new" else world["parts"][destination]
        fragment = {**item, "id": f"{item_id}.{target['id']}.{world['item_seq'] + index}", "qty": qty}
        target["items"].append(fragment)
        item["qty"] -= qty
        weight = min(src["ounces"], ceil(original_weight * qty / total_qty))
        src["ounces"] -= weight
        target["ounces"] += weight
        touched.add(target["id"])
    world["item_seq"] += len(validated)
    src["items"] = [item for item in src["items"] if item["qty"]]
    for target in sorted(touched | {src["id"]}):
        d.touch(world, world["parts"][target], at, "Shipment items split.")
    for order_id in {src["host"], *(item["order"] for item in items.values())}:
        world["orders"][order_id]["updates"] = False
    return "Shipments updated."


def create_shipment(world, c, at):
    src = get(world, "parts", c["part"])
    require(
        src["host"] is not None and src["status"] in {"Awaiting Shipment", "Shipped"},
        "order_status",
        "An additional shipment is not available for this order.",
    )
    new = _new_part(world, src, at)
    d.touch(world, new, at, "Additional shipment created.")
    world["orders"][src["host"]]["updates"] = False
    return "Shipment created."


def removal_origin(world, part):
    origins = d.normal_order_ids(part)
    if len(origins) == 1 and part["host"] not in origins and part["split_from"]:
        candidates = [p for p in world["parts"].values() if p["host"] in origins and p["status"] == "Combined"]
        return candidates[-1] if candidates else None
    return None


def remove_shipment(world, c, at):
    part = get(world, "parts", c["part"])
    waiting(world, [part], {"Awaiting Shipment"})
    original = removal_origin(world, part)
    require(
        original or (part["split_from"] and not part["items"]),
        "remove_shipment",
        "Only an empty or separated combined shipment can be removed.",
    )
    if original:
        original["items"] = part["items"]
        original["status"] = "Awaiting Shipment"
        original["combined_into"] = None
        original["ounces"] = part["ounces"]
        d.touch(world, original, at, "Shipment returned to its original order.")
    d.assign_batch(world, part, None)
    still_referenced = (
        part["voided"]
        or any(part["id"] in batch["parts"] for batch in world["batches"].values())
        or any(other["split_from"] == part["id"] or other["combined_into"] == part["id"] for other in world["parts"].values())
    )
    if still_referenced:
        part["status"] = "Removed"
        part["items"] = []
        d.touch(world, part, at, "Shipment removed.")
    else:
        del world["parts"][part["id"]]
    return "Shipment removed."


def combine(world, c, at):
    parts = selection(world, "parts", c["parts"])
    waiting(world, parts, {"Awaiting Shipment"})
    require(len(parts) >= 2 and len({p["host"] for p in parts}) >= 2, "combine", "Select shipments from at least two orders.")
    survivor = next((part for part in parts if part["id"] == c["survivor"]), None)
    require(survivor is not None, "combine", "Select the surviving shipment.")
    for part in parts:
        if part is survivor:
            continue
        survivor["items"].extend(part["items"])
        survivor["ounces"] += part["ounces"]
        part["status"] = "Combined"
        part["combined_into"] = survivor["id"]
        part["items"] = []
        d.assign_batch(world, part, None)
        d.touch(world, part, at, "Shipment combined into another order.")
    d.touch(world, survivor, at, "Shipments combined.")
    return "Shipments combined."


def dismiss_alert(world, c, at):
    parts = selection(world, "parts", c["parts"])
    require(len(parts) >= 2 and len({d.same_destination(p) for p in parts}) == 1, "combine", "Select a valid Combine Shipments alert.")
    key = "|".join(sorted(p["id"] for p in parts))
    if key not in world["dismissed_alerts"]:
        world["dismissed_alerts"].append(key)
    return "Combine Shipments alert dismissed."


def create_batch(world, c, at):
    entry = d.new_batch(world, at)
    rtcore.note(world, d.episode(world, at), "BATCH_OPENED", {"batch": entry["id"]})
    return f"Batch {entry['name']} created."


def add_to_batch(world, c, at):
    parts = selection(world, "parts", c["parts"])
    target = get(world, "batches", c["batch"])
    require(target["status"] == "Open", "batch_status", "Select an open batch.")
    batch_access(world, target)
    waiting(world, parts, d.SHIPPABLE)
    for part in parts:
        d.assign_batch(world, part, target["id"])
        d.touch(world, part, at, f"Moved to batch {target['name']}.")
    return "Shipments moved to batch."


def remove_from_batch(world, c, at):
    batch = get(world, "batches", c["batch"])
    parts = selection(world, "parts", c["parts"])
    require(
        batch["status"] == "Open" and all(part["id"] in batch["parts"] for part in parts),
        "batch_status",
        "Select shipments in this open batch.",
    )
    batch_access(world, batch)
    waiting(world, parts)
    for part in parts:
        d.assign_batch(world, part, None)
        d.touch(world, part, at, "Removed from batch.")
    return "Shipments removed from batch."


def edit_batch(world, c, at):
    batch = get(world, "batches", c["batch"])
    field, value = c["field"], c["text"]
    require(field == "note" or (field == "name" and batch["status"] == "Open"), "batch_status", "This batch cannot be renamed.")
    require(
        isinstance(value, str) and len(value.strip()) <= (2000 if field == "note" else 64) and (field != "name" or value.strip()),
        "batch_text",
        "Enter a valid batch name or note.",
    )
    require(batch["status"] not in {"Archived", "Cancelled"}, "batch_status", "This batch cannot be edited.")
    if field != "note":
        batch_access(world, batch)
    batch[field] = value.strip()
    return "Batch updated."


def assign_batch(world, c, at):
    batches = selection(world, "batches", c["batches"])
    assignee = c["assignee"]
    require(assignee in g.STAFF, "assignee", "Select an available user.")
    require(all(b["status"] in {"Open", "Processed"} for b in batches), "batch_status", "This batch cannot be assigned.")
    for batch in batches:
        d.reassign_batch(world, batch, assignee, at)
    return "Batch assignment updated."


def cancel_batch(world, c, at):
    batches = selection(world, "batches", c["batches"])
    require(all(b["status"] == "Open" for b in batches), "batch_status", "Only open batches can be cancelled.")
    for batch in batches:
        batch_access(world, batch)
    for batch in batches:
        for id_ in batch["parts"][:]:
            d.assign_batch(world, world["parts"][id_], None)
        batch["status"] = "Cancelled"
    return "Batch cancelled."


def _purchase_check(world, parts, at, date, *, carrier_check=False, funds=0):
    total = 0
    for part in parts:
        waiting(world, [part], d.SHIPPABLE)
        error = d.config_error(part)
        require(not error, "shipping_configuration", error)
        error = d.date_error(part, d.label_date(world, part, at, date), at)
        require(not error, "ship_date", error)
        account = d.account_for(part)
        if carrier_check:
            require(world["connections"][account] == "Active", "carrier_account", "Unable to create shipment. Inactive customer account.")
        if g.ACCOUNTS[account]["prepaid"]:
            total += d.quote(part)
    require(d.is_int(funds, 0, 1000000), "funds", "Enter a valid amount to add.")
    require(funds == 0 or funds >= 1000, "funds", "The minimum amount to add is $10.00.")
    require(world["balance"] + funds >= total, "insufficient_funds", "Insufficient balance. Add funds to continue.")


def _start_batch(world, batch, parts, at, date, print_labels):
    batch["status"] = "Processing"
    batch["processed_at"] = int(at)
    batch["processed_by"] = world["actor"]
    batch["ship_date"] = date or (d.label_date(world, parts[0], at) if parts else None)
    batch["auto_print"] = print_labels
    gap = world["params"]["batch_label_seconds"]
    wait = world["params"]["batch_start_seconds"]
    for index, part in enumerate(parts):
        batch["errors"].pop(part["id"], None)
        batch["jobs"][part["id"]] = {"date": d.label_date(world, part, at, date), "cost": d.quote(part)}
        d.queue_at(
            world, at + wait + index * gap, "BATCH_LABEL_FINISHED", {"batch": batch["id"], "part": part["id"]}, priority=35, rank=index
        )


def process_batch(world, c, at):
    batch = get(world, "batches", c["batch"])
    require(batch["status"] == "Open", "batch_status", "Only open batches can be processed.")
    batch_access(world, batch)
    parts = selection(world, "parts", c["parts"] or batch["parts"])
    require(all(p["id"] in batch["parts"] for p in parts), "batch_membership", "Select shipments in this batch.")
    _purchase_check(world, parts, at, c["date"], funds=c["funds"])
    require(isinstance(c["print"], bool), "print", "Choose a print option.")
    world["balance"] += c["funds"]
    _start_batch(world, batch, parts, at, c["date"], c["print"])
    return "Processing shipments."


def retry_batch(world, c, at):
    batch = get(world, "batches", c["batch"])
    require(batch["status"] == "Processed" and batch["errors"], "batch_status", "There are no batch label failures to retry.")
    batch_access(world, batch)
    parts = selection(world, "parts", list(batch["errors"]))
    require(all(p["batch"] == batch["id"] for p in parts), "batch_membership", "A shipment has moved to another batch.")
    date = batch["ship_date"] if batch["ship_date"] and batch["ship_date"] >= g.local_day(at) else None
    _purchase_check(world, parts, at, date)
    _start_batch(world, batch, parts, at, date, False)
    return "Retrying failed shipments."


def archive_batch(world, c, at):
    batches = selection(world, "batches", c["batches"])
    require(all(b["status"] in {"Open", "Processed"} for b in batches), "batch_status", "Only open or processed batches can be archived.")
    for batch in batches:
        batch_access(world, batch)
    for batch in batches:
        if batch["status"] == "Open":
            for id_ in batch["parts"]:
                if world["parts"][id_]["batch"] == batch["id"]:
                    world["parts"][id_]["batch"] = None
        batch["status"] = "Archived"
    return "Batch archived."


def mark_batch_printed(world, c, at):
    batch = get(world, "batches", c["batch"])
    require(
        batch["status"] == "Processed" and isinstance(c["printed"], bool),
        "batch_status",
        "Only processed batches can be marked as printed.",
    )
    batch_access(world, batch)
    batch["printed"] = c["printed"]
    return "Batch print status updated."


def buy_labels(world, c, at):
    parts = selection(world, "parts", c["parts"])
    require(isinstance(c["print"], bool), "print", "Choose a print option.")
    date = c["date"]
    _purchase_check(world, parts, at, date, carrier_check=len(parts) == 1, funds=c["funds"])
    world["balance"] += c["funds"]
    if len(parts) == 1:
        part = parts[0]
        label = d.purchase(world, part, at, d.label_date(world, part, at, date))
        return f"Label {label['number']} created."
    groups = defaultdict(list)
    for part in parts:
        groups[part["location"]].append(part)
    for group in groups.values():
        batch = d.new_batch(world, at)
        for part in group:
            d.assign_batch(world, part, batch["id"])
        _start_batch(world, batch, group, at, date, False)
        rtcore.note(world, d.episode(world, at), "BATCH_OPENED", {"batch": batch["id"]})
    return "Processing shipments."


def buy_standalone_label(world, c, at):
    cfg = _rated_configuration(c["configuration"])
    address = _ship_to(c["address"])
    require(isinstance(c["print"], bool), "print", "Choose a print option.")
    id_ = f"s{world['part_seq'] + 1}"
    part = _draft_part(id_, None, at, address, world["actor"])
    part.update(cfg)
    _purchase_check(world, [part], at, c["date"], carrier_check=True, funds=c["funds"])
    world["part_seq"] += 1
    world["parts"][id_] = part
    world["balance"] += c["funds"]
    label = d.purchase(world, part, at, d.label_date(world, part, at, c["date"]))
    return f"Label {label['number']} created."


def print_document(world, c, at):
    kind = c["kind"]
    require(
        kind in {"label", "packing", "pick", "summary", "manifest"} and c["method"] in {"browser", "download"},
        "document",
        "Select an available document and print option.",
    )
    batch = get(world, "batches", c["batch"]) if c["batch"] is not None else None
    if batch:
        require(batch["status"] not in {"Archived", "Cancelled"}, "batch_status", "Archived batches cannot be printed.")
        batch_access(world, batch)
    if kind == "manifest":
        require(c["batch"] is None and not c["parts"] and not c["labels"], "document", "Select a single End Of Day form.")
        form = get(world, "manifests", c["manifest"])
        require(form["preview_ready"], "document_pending", "The form is not ready. Open it again from Closed.")
        form["printed_at"] = int(at)
        rtcore.note(
            world, d.episode(world, at), "MANIFEST_PRINTED", {"manifest": form["id"], "method": c["method"], "ship_date": form["ship_date"]}
        )
    else:
        labels = selection(world, "labels", c["labels"]) if c["labels"] else []
        parts = selection(world, "parts", c["parts"]) if c["parts"] else []
        require(c["manifest"] is None and (labels or parts or batch), "document", "Select shipments to print.")
        if batch:
            require(
                all(label["id"] in batch["labels"] for label in labels) and all(p["id"] in batch["parts"] for p in parts),
                "batch_membership",
                "Select shipments from this batch.",
            )
        if kind == "label":
            require(
                labels and all(label["void_at"] is None and not label["manual"] for label in labels),
                "label_print",
                "Select active carrier labels to print.",
            )
            for label in labels:
                label["printed_at"] = int(at)
                if world["options"]["packing_slip"]:
                    label["packing_printed_at"] = int(at)
            if batch and {id_ for id_ in batch["labels"] if world["labels"][id_]["void_at"] is None} <= {label["id"] for label in labels}:
                batch["printed"] = True
        if kind == "packing":
            label_ids = {label["id"] for label in labels} | {p["label"] for p in parts if p["label"]}
            for label_id in label_ids:
                world["labels"][label_id]["packing_printed_at"] = int(at)
    return "Document ready." if c["method"] == "download" else "Document printed."


def void_label(world, c, at):
    labels = selection(world, "labels", c["labels"])
    for label in labels:
        require(not label["manual"] and label["void_at"] is None, "label_inactive", "Select a purchased label that has not been voided.")
        require(not label["manifest"], "manifested", "This label is on an End Of Day form and can no longer be voided.")
        require(label["accepted_at"] is None, "carrier_scanned", "This label has already been scanned by the carrier.")
        require(
            label["void_eligible"] and at < label["void_deadline"], "void_expired", "The carrier's void window for this label has expired."
        )
        require(world["connections"][label["account"]] == "Active", "carrier_account", "The carrier could not authorize the void request.")
    for label in labels:
        label["void_at"] = int(at)
        label["status"] = "Voided"
        label["void_eligible"] = False
        part = world["parts"][label["part"]]
        if part["label"] == label["id"]:
            part["label"] = None
            part["ship_date"] = None
            part["status"] = "Awaiting Shipment" if part["host"] else "Cancelled"
        part["voided"].append(label["id"])
        if g.ACCOUNTS[label["account"]]["prepaid"]:
            world["balance"] += label["cost"]
        rtcore.cancel_where(world, "VOID_WINDOW_EXPIRED", label=label["id"])
        rtcore.cancel_where(world, "MARKETPLACE_NOTIFIED", label=label["id"])
        if label["notified"] == "Pending":
            label["notified"] = ""
        d.touch(world, part, at, "Label voided.")
        rtcore.note(world, d.episode(world, at), "LABEL_VOIDED", {"label": label["id"], "part": part["id"]})
    return "The selected label was voided. The carrier's refund policy applies."


def mark_shipped(world, c, at):
    parts = selection(world, "parts", c["parts"])
    waiting(world, parts, d.SHIPPABLE)
    shipped = c["shipments"]
    require(isinstance(shipped, dict) and set(shipped) <= {p["id"] for p in parts}, "shipment", "Select valid shipment rows.")
    for part in parts:
        info = shipped.get(part["id"], {})
        require(
            isinstance(info, dict) and set(info) <= {"tracking", "carrier", "date", "notify", "customer", "location"},
            "shipment",
            "Enter valid shipment information.",
        )
        require(
            info.get("carrier", "") in {"", *g.CARRIERS}
            and isinstance(info.get("tracking", ""), str)
            and len(info.get("tracking", "")) <= 48,
            "tracking",
            "Enter valid tracking information.",
        )
        require(info.get("date") is None or d.day_arg(info.get("date")), "ship_date", "Enter a valid Ship Date.")
        require(info.get("location", "") in {"", *g.LOCATIONS}, "ship_from", "Select a valid Ship From location.")
    for part in parts:
        info = shipped.get(part["id"], {})
        if info.get("location"):
            part["location"] = info["location"]
        label = d.purchase(
            world,
            part,
            at,
            info.get("date") or g.local_day(at),
            manual={"tracking": info.get("tracking", ""), "carrier": info.get("carrier", ""), "notify": info.get("notify", True)},
        )
        if info.get("carrier"):
            label["carrier"] = info["carrier"]
    return "The selected orders were marked as shipped."


def notify_marketplace(world, c, at):
    labels = selection(world, "labels", c["labels"])
    require(
        all(label["void_at"] is None and label["orders"] for label in labels),
        "label_inactive",
        "Select active shipments with a linked order.",
    )
    for label in labels:
        rtcore.cancel_where(world, "MARKETPLACE_NOTIFIED", label=label["id"])
        label["notified"] = "Pending"
        d.queue_at(world, at + world["params"]["notification_delay"], "MARKETPLACE_NOTIFIED", {"label": label["id"]}, priority=30)
    return "Sending marketplace notifications."


def update_tracking(world, c, at):
    labels = selection(world, "labels", c["labels"])
    require(
        all(label["tracking"] and label["void_at"] is None for label in labels),
        "tracking",
        "Select active shipments with tracking numbers.",
    )
    for label in labels:
        d.queue_at(world, at + world["params"]["notification_delay"], "TRACKING_UPDATED", {"label": label["id"]}, priority=32)
    return "Tracking update requested."


def close_labels(world, labels, at):
    require(
        all(d.manifest_eligible(label) for label in labels),
        "manifest_eligibility",
        "One or more shipments have already been closed or are not eligible for an End Of Day form.",
    )
    today = g.local_day(at)
    require(
        all(label["ship_date"] == today for label in labels), "manifest_date", "The Ship Date must match the date of the End Of Day form."
    )
    require(
        at - today < 21 * 3600 or not any(d.manifest_account(label) in {"postal", "postal_east"} for label in labels),
        "manifest_cutoff",
        "Postal SCAN forms must be created before 9:00 PM local time.",
    )
    groups = defaultdict(list)
    for label in labels:
        groups[(d.manifest_account(label), label["location"], label["ship_date"])].append(label)
    return [d.close_form(world, group, at) for group in groups.values()]


def close_shipments(world, c, at):
    labels = selection(world, "labels", c["labels"])
    forms = close_labels(world, labels, at)
    return "Shipments closed." if len(forms) == 1 else f"Shipments closed on {len(forms)} forms."


def save_label_settings(world, c, at):
    changes = c["changes"]
    require(isinstance(changes, dict) and bool(changes) and set(changes) <= set(g.OPTIONS), "options", "Choose valid label options.")
    opts = {**world["options"], **changes}
    for key in ("packing_slip", "branding", "cutoff_on"):
        require(isinstance(opts[key], bool), "options", "Check the label options.")
    require(
        opts["format"] in {"4 x 6", "8.5 x 11", "A4", "A6"} and opts["dpi"] in {203, 300},
        "options",
        "Choose a label format and resolution.",
    )
    require(
        opts["summary"] in g.SUMMARY_OPTIONS and opts["order_by"] in g.SORT_OPTIONS,
        "options",
        "Choose valid summary and label order options.",
    )
    require(
        d.is_int(opts["cutoff_minute"], 0, 1425) and opts["cutoff_minute"] % 15 == 0,
        "shipping_cutoff",
        "Enter a valid Shipping Cutoff time.",
    )
    require(
        isinstance(opts["messages"], list)
        and len(opts["messages"]) == 3
        and all(isinstance(v, str) and len(v) <= 26 for v in opts["messages"]),
        "label_message",
        "Label messages must have 26 characters or fewer.",
    )
    world["options"] = deepcopy(opts)
    return "Label settings saved."


def _record_pickup(world, at, *, account, location, service, date, contact, ready, close, manual=None):
    world["pickup_seq"] += 1
    id_ = f"p{world['pickup_seq']}"
    fee = d.PICKUP_FEES[account] if not manual else 0
    world["balance"] -= fee
    pickup = {
        "id": id_,
        "confirmation": f"{g.ACCOUNTS[account]['carrier'].upper()}-{world['pickup_seq']}",
        "account": account,
        "location": location,
        "service": service,
        "date": date,
        "ready": ready,
        "close": close,
        "contact": dict(contact),
        "created_at": int(at),
        "status": "Scheduled",
        "fee": fee,
        "change_until": date + 2 * 3600,
        "locked": at >= date + 2 * 3600,
        "manual": manual,
        "picked_at": None,
        "labels": [],
    }
    world["pickups"][id_] = pickup
    if not pickup["locked"]:
        d.queue_at(world, pickup["change_until"], "PICKUP_LOCKED", {"pickup": id_}, priority=10)
    d.schedule_pickup_route(world, pickup, at)
    rtcore.note(world, d.episode(world, at), "PICKUP_BOOKED", {"pickup": id_, "account": account, "location": location, "date": date})
    return pickup


def schedule_pickup(world, c, at):
    account, location, service = c["account"], c["location"], c["service"]
    require(
        account in d.PICKUP_SERVICE and service in d.PICKUP_SERVICE[account] and location in g.LOCATIONS,
        "pickup_service",
        "Select an available carrier service and pickup location.",
    )
    contact = get(world, "contacts", c["contact"])
    require(contact["location"] == location, "pickup_contact", "Choose a pickup contact for this location.")
    date, ready, close = c["date"], c["ready"], c["close"]
    today = g.local_day(at)
    carrier = g.ACCOUNTS[account]["carrier"]
    require(
        d.day_arg(date) and date >= today and g.working_day(date, carrier, location, pickup=True),
        "pickup_date",
        "Choose an available business day for the pickup.",
    )
    first = d.pickup_day(world, account, location, at)
    if carrier == "post":
        require(date == first, "pickup_date", "Postal pickup is available on the next shipping day.")
    elif service == "Aster Ground":
        require(
            first <= date <= today + 14 * g.DAY,
            "pickup_date",
            "Ground pickups can be requested for the next business day through two weeks ahead.",
        )
    elif service == "Aster Express":
        require(date <= first, "pickup_date", "Express pickups can be requested for today or the next business day.")
    else:
        require(date <= today + 7 * g.DAY, "pickup_date", "Choose a pickup date within seven days.")
    require(
        d.is_int(ready, 0, 1439) and d.is_int(close, 0, 1439) and ready % 15 == close % 15 == 0 and close - ready >= 60,
        "pickup_window",
        "Choose a pickup window of at least one hour.",
    )
    require(
        480 <= ready <= world["params"]["latest_ready_minute"] and close <= 1200,
        "pickup_window",
        "The ready time is later than the carrier's latest allowed ready time, or the window is outside operating hours.",
    )
    window_closed = any(
        row["account"] == account and row["location"] == location and row["date"] == date for row in world["booking_closed"]
    )
    departed = any(
        row["carrier"] == carrier
        and row["location"] == location
        and row["date"] == date
        and (row.get("pickup") is None or world["pickups"].get(row["pickup"], {}).get("service") == service)
        for row in world["handoffs"]
    )
    require(
        not window_closed and not departed and (date != today or at < date + close * 60),
        "pickup_cutoff",
        "The carrier is no longer accepting pickups for that date.",
    )
    require(world["connections"][account] == "Active", "carrier_account", "The carrier account is inactive.")
    require(d.pickup_labels(world, account, location, service, date), "pickup_empty", "No shipments were found for this date.")
    require(
        not any(
            p["account"] == account
            and p["location"] == location
            and p["service"] == service
            and p["date"] == date
            and p["status"] == "Scheduled"
            for p in world["pickups"].values()
        ),
        "pickup_duplicate",
        "A pickup is already scheduled for this service, location and date.",
    )
    require(world["balance"] >= d.PICKUP_FEES[account], "insufficient_funds", "Insufficient balance to pay the pickup fee.")
    pickup = _record_pickup(
        world, at, account=account, location=location, service=service, date=date, contact=contact, ready=ready, close=close
    )
    return f"Pickup scheduled. Confirmation {pickup['confirmation']}."


def cancel_pickup(world, c, at):
    pickup = get(world, "pickups", c["pickup"])
    require(
        pickup["status"] == "Scheduled" and not pickup["locked"] and at < pickup["change_until"],
        "pickup_locked",
        "This pickup can no longer be cancelled or resubmitted.",
    )
    pickup["status"] = "Cancelled"
    world["balance"] += pickup["fee"]
    rtcore.cancel_where(world, "CARRIER_HANDOFF", pickup=pickup["id"])
    rtcore.cancel_where(world, "PICKUP_LOCKED", pickup=pickup["id"])
    return "Pickup cancelled."


def save_pickup_contact(world, c, at):
    location, details, id_ = c["location"], c["details"], c["contact"]
    require(
        location in g.LOCATIONS and isinstance(details, dict) and set(details) == {"name", "email", "phone", "extension", "notes"},
        "pickup_contact",
        "Enter the pickup contact details.",
    )
    require(
        all(isinstance(v, str) and len(v) <= (500 if key == "notes" else 120) for key, v in details.items()),
        "pickup_contact",
        "Check the contact field lengths.",
    )
    clean = {key: value.strip() for key, value in details.items()}
    require(
        clean["name"] and re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", clean["email"]) and 10 <= len(re.sub(r"\D", "", clean["phone"])) <= 15,
        "pickup_contact",
        "Enter a name, a valid email address and a valid phone number.",
    )
    if id_ is not None:
        contact = get(world, "contacts", id_)
        require(contact["location"] == location, "pickup_contact", "Select the contact's pickup location.")
    else:
        world["contact_seq"] += 1
        id_ = f"c{world['contact_seq']}"
    world["contacts"][id_] = {"id": id_, "location": location, **clean}
    return "Pickup contact saved."


def delete_pickup_contact(world, c, at):
    contact = get(world, "contacts", c["contact"])
    require(contact["location"] == c["location"], "pickup_contact", "Select the contact's pickup location.")
    del world["contacts"][contact["id"]]
    return "Pickup contact removed."


def request_manual_pickup(world, c, at):
    location, counts = c["location"], c["counts"]
    require(
        location in g.LOCATIONS and isinstance(counts, dict) and set(counts) <= {"express", "priority", "first", "international", "other"},
        "pickup_service",
        "Choose a pickup location and enter the service counts.",
    )
    require(
        all(d.is_int(n, 0, 999) for n in counts.values()) and sum(counts.values()) > 0,
        "pickup_count",
        "Enter at least one qualifying package.",
    )
    require(d.is_int(c["ounces"], 1, 50000), "weight", "Enter the total pickup weight.")
    require(
        c["place"] in g.LOC_NOTES and isinstance(c["instructions"], str) and len(c["instructions"]) <= 500,
        "pickup_location",
        "Enter valid pickup location details.",
    )
    require(
        all(isinstance(c[key], str) and 0 < len(c[key].strip()) <= 60 for key in ["first", "last"]),
        "pickup_contact",
        "Enter the first and last name at the pickup location.",
    )
    day = d.pickup_day(world, "postal", location, at)
    require(
        not any(
            p["location"] == location and p["date"] == day and p["status"] == "Scheduled" and p["manual"] for p in world["pickups"].values()
        ),
        "pickup_duplicate",
        "A manual postal pickup is already scheduled for this location and date.",
    )
    info = {"counts": counts, "ounces": c["ounces"], "place": c["place"], "instructions": c["instructions"]}
    contact = {"name": f"{c['first'].strip()} {c['last'].strip()}", "phone": g.LOCATIONS[location]["phone"]}
    pickup = _record_pickup(
        world,
        at,
        account="postal",
        location=location,
        service="Manual Postal Pickup",
        date=day,
        contact=contact,
        ready=540,
        close=1020,
        manual=deepcopy(info),
    )
    return f"Pickup requested. Confirmation {pickup['confirmation']}."


HANDLERS = {name: globals()[name] for name in COMMANDS}
