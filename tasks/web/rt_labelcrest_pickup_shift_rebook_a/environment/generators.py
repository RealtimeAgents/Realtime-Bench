"""Seed catalogs, warehouse records and order-import bursts for the shipping desk."""

from datetime import datetime, timedelta, timezone

CENTRAL = timezone(timedelta(hours=-6))
DAY = 86400
DEFAULT_DAY = int(datetime(2026, 2, 11, tzinfo=CENTRAL).timestamp())
DEFAULT_START = DEFAULT_DAY + 11 * 3600 + 56 * 60 + 15

STORES = {
    "pine": {"name": "Pine & Parcel", "prefix": "PP"},
    "field": {"name": "Fieldway Market", "prefix": "FW"},
    "lake": {"name": "Lakeglass Shop", "prefix": "LG"},
    "ember": {"name": "Emberline Goods", "prefix": "EG"},
    "fern": {"name": "Fernpost Trade", "prefix": "FT"},
    "manual": {"name": "Manual Orders", "prefix": "LC"},
}
STAFF = {
    "mira": {"name": "Mira Velez", "station": "Shipping Desk"},
    "dev": {"name": "Dev Patel", "station": "Packing Station 1"},
    "lena": {"name": "Lena Mercer", "station": "Packing Station 2"},
    "jo": {"name": "Jo Morrow", "station": "Returns Desk"},
    "sol": {"name": "Sol Chan", "station": "Warehouse Lead"},
}
TAGS = {
    "priority": {"name": "High Priority", "color": "#be3675"},
    "fragile": {"name": "Fragile", "color": "#337ea5"},
    "backorder": {"name": "Back Ordered", "color": "#2f8b77"},
    "gift": {"name": "Gift Wrap", "color": "#7655b8"},
    "review": {"name": "Address Review", "color": "#bf5a37"},
    "restock": {"name": "Restock", "color": "#728538"},
}
TAG_COLORS = {
    "teal": {"name": "Teal", "color": "#2f8b77"},
    "blue": {"name": "Blue", "color": "#337ea5"},
    "purple": {"name": "Purple", "color": "#7655b8"},
    "pink": {"name": "Pink", "color": "#be3675"},
    "red": {"name": "Red", "color": "#b34942"},
    "orange": {"name": "Orange", "color": "#bf5a37"},
    "olive": {"name": "Olive", "color": "#728538"},
    "navy": {"name": "Navy", "color": "#385574"},
    "slate": {"name": "Slate", "color": "#637583"},
    "plum": {"name": "Plum", "color": "#8e5275"},
}
PACKAGES = {
    "package": "Package",
    "envelope": "Envelope",
    "flat": "Flat",
    "large_envelope": "Large Envelope",
    "flat_rate": "Flat Rate Envelope",
    "small_box": "Small Flat Rate Box",
    "tube": "Tube",
}
PRESETS = {
    "river_priority": {
        "name": "Riverbend Priority",
        "changes": {"location": "river", "service": "post_priority", "package": "package", "confirmation": "online"},
    },
    "river_ground": {
        "name": "Riverbend Ground",
        "changes": {"location": "river", "service": "anchor_ground", "package": "package", "confirmation": "online"},
    },
    "oak_ground": {
        "name": "Oak Street Parcels",
        "changes": {"location": "oak", "service": "post_east_ground", "package": "package", "confirmation": "online"},
    },
    "prairie_signature": {
        "name": "Prairie Signature",
        "changes": {"location": "prairie", "service": "aster_ground", "package": "package", "confirmation": "signature"},
    },
    "postal_envelope": {
        "name": "Priority Flat Rate",
        "changes": {"location": "river", "service": "post_priority", "package": "flat_rate", "confirmation": "online"},
    },
}
CONFIRMATIONS = {"none": "No Confirmation", "online": "Online", "signature": "Signature", "adult": "Adult Signature"}
CARRIERS = {"post": "Union Post", "anchor": "Anchor Parcel", "aster": "Aster Express", "cross": "Crosswind Post"}
ACCOUNTS = {
    "postal": {
        "name": "Union Post from Labelcrest",
        "carrier": "post",
        "prepaid": True,
        "pickup": True,
        "void_days": 28,
        "manifest": "scan",
    },
    "postal_east": {
        "name": "Union Post • Commercial",
        "carrier": "post",
        "prepaid": True,
        "pickup": True,
        "void_days": 30,
        "manifest": "scan",
    },
    "anchor": {
        "name": "Anchor Parcel from Labelcrest",
        "carrier": "anchor",
        "prepaid": True,
        "pickup": True,
        "void_days": 30,
        "manifest": "electronic",
    },
    "anchor_direct": {
        "name": "Anchor Parcel • Direct",
        "carrier": "anchor",
        "prepaid": False,
        "pickup": False,
        "void_days": 30,
        "manifest": "electronic",
    },
    "aster": {
        "name": "Aster Express • Warehouse",
        "carrier": "aster",
        "prepaid": False,
        "pickup": True,
        "void_days": 30,
        "manifest": "ground",
    },
    "cross": {
        "name": "Crosswind Post • Domestic Entry",
        "carrier": "cross",
        "prepaid": True,
        "pickup": False,
        "void_days": 30,
        "manifest": "scan",
    },
}
SERVICES = {
    "post_ground": {
        "name": "Ground Advantage",
        "account": "postal",
        "base": 485,
        "per_lb": 35,
        "days": 4,
        "max_oz": 1120,
        "packages": ["package", "envelope", "tube"],
    },
    "post_priority": {
        "name": "Priority Mail",
        "account": "postal",
        "base": 765,
        "per_lb": 54,
        "days": 2,
        "max_oz": 1120,
        "packages": ["package", "envelope", "flat_rate", "small_box", "tube"],
    },
    "post_express": {
        "name": "Priority Mail Express",
        "account": "postal",
        "base": 2485,
        "per_lb": 122,
        "days": 1,
        "max_oz": 1120,
        "packages": ["package", "envelope", "flat_rate"],
    },
    "post_letter": {
        "name": "First Class Mail",
        "account": "postal",
        "base": 96,
        "per_lb": 180,
        "days": 5,
        "max_oz": 13,
        "packages": ["envelope", "flat", "large_envelope"],
    },
    "post_media": {
        "name": "Media Mail",
        "account": "postal",
        "base": 405,
        "per_lb": 48,
        "days": 7,
        "max_oz": 1120,
        "packages": ["package"],
    },
    "post_east_ground": {
        "name": "Ground Advantage",
        "account": "postal_east",
        "base": 505,
        "per_lb": 33,
        "days": 4,
        "max_oz": 1120,
        "packages": ["package", "envelope"],
    },
    "anchor_ground": {
        "name": "Ground",
        "account": "anchor",
        "base": 865,
        "per_lb": 72,
        "days": 3,
        "max_oz": 2400,
        "packages": ["package", "tube"],
    },
    "anchor_saver": {
        "name": "Ground Saver",
        "account": "anchor",
        "base": 785,
        "per_lb": 65,
        "days": 5,
        "max_oz": 1120,
        "packages": ["package"],
    },
    "anchor_air": {
        "name": "2nd Day Air",
        "account": "anchor",
        "base": 1660,
        "per_lb": 113,
        "days": 2,
        "max_oz": 2400,
        "packages": ["package", "envelope"],
    },
    "anchor_direct_ground": {
        "name": "Ground",
        "account": "anchor_direct",
        "base": 970,
        "per_lb": 66,
        "days": 3,
        "max_oz": 2400,
        "packages": ["package", "tube"],
    },
    "aster_ground": {
        "name": "Ground",
        "account": "aster",
        "base": 839,
        "per_lb": 67,
        "days": 3,
        "max_oz": 2400,
        "packages": ["package", "tube"],
    },
    "aster_home": {
        "name": "Home Delivery",
        "account": "aster",
        "base": 915,
        "per_lb": 62,
        "days": 3,
        "max_oz": 2400,
        "packages": ["package"],
    },
    "aster_express": {
        "name": "Express Saver",
        "account": "aster",
        "base": 1935,
        "per_lb": 147,
        "days": 2,
        "max_oz": 2400,
        "packages": ["package", "envelope"],
    },
    "cross_standard": {
        "name": "Standard",
        "account": "cross",
        "base": 715,
        "per_lb": 86,
        "days": 5,
        "max_oz": 1120,
        "packages": ["package", "envelope"],
    },
}
LOCATIONS = {
    "river": {
        "name": "Riverbend Warehouse",
        "street": "64 Wharf Lane",
        "city": "Milwaukee",
        "region": "WI",
        "postal": "53204",
        "phone": "414-555-0146",
        "zone": "Central",
        "saturday": False,
    },
    "oak": {
        "name": "Oak Street Studio",
        "street": "280 Redbud Avenue",
        "city": "Madison",
        "region": "WI",
        "postal": "53703",
        "phone": "608-555-0163",
        "zone": "Central",
        "saturday": True,
    },
    "prairie": {
        "name": "Prairie Annex",
        "street": "805 Sedge Drive",
        "city": "Rockford",
        "region": "IL",
        "postal": "61101",
        "phone": "815-555-0112",
        "zone": "Central",
        "saturday": False,
    },
}
PRODUCTS = [
    ("LIN-NAP-OLV", "Washed Linen Napkins", 2600, 8),
    ("CED-LDG-S", "Cedar Ledger", 1800, 13),
    ("CER-FLD-BLU", "Fieldstone Mug", 2200, 20),
    ("BRS-HUK-2", "Brass Coat Hooks", 3200, 14),
    ("GLS-SIP-CLR", "Ribbed Tumbler", 1500, 17),
    ("TWL-WAV-SND", "Waffle Hand Towel", 2400, 9),
    ("BAG-CAN-NAT", "Canvas Market Tote", 2800, 16),
    ("KIT-RPR-01", "Travel Repair Kit", 3400, 24),
    ("PAP-CAR-8", "Letterpress Cards", 1900, 6),
    ("WOL-THR-ASH", "Ash Wool Throw", 11500, 42),
    ("SPO-OLV-02", "Olivewood Spoon Set", 2500, 12),
    ("BKL-LED-BLK", "Reading Lamp", 7400, 53),
    ("JAR-POR-WHT", "Porcelain Canister", 3600, 35),
    ("PLT-HER-06", "Herb Garden Markers", 1700, 8),
    ("CLP-BRS-06", "Brass Stationery Clips", 1300, 5),
    ("TRY-VAL-AMB", "Valet Tray", 4900, 26),
    ("PCH-ZIP-INK", "Zip Pouch", 1900, 5),
    ("BWL-SLT-S", "Salt Cellar", 2600, 11),
    ("BTL-AMBR-12", "Amber Glass Bottle", 1200, 12),
    ("PRN-LAK-11", "Lake District Print", 3800, 10),
]
FIRST = [
    "Adrian",
    "Avery",
    "Blair",
    "Camille",
    "Celia",
    "Dana",
    "Diego",
    "Ellis",
    "Emery",
    "Felix",
    "Greta",
    "Harper",
    "Inez",
    "Jules",
    "Kaia",
    "Leandro",
    "Leona",
    "Margot",
    "Marin",
    "Maya",
    "Nico",
    "Nina",
    "Owen",
    "Perry",
    "Remy",
    "Rina",
    "Robin",
    "Sasha",
    "Talia",
    "Wren",
]
LAST = [
    "Alvarez",
    "Bell",
    "Bennett",
    "Bishop",
    "Brooks",
    "Castillo",
    "Chen",
    "Cole",
    "Diaz",
    "Ellery",
    "Frost",
    "Green",
    "Hart",
    "Hsu",
    "Ibarra",
    "Jain",
    "Kaur",
    "Lane",
    "Liu",
    "Mendez",
    "Miller",
    "Morgan",
    "Ng",
    "Park",
    "Quinn",
    "Reyes",
    "Rivera",
    "Ross",
    "Shaw",
    "Singh",
    "Soto",
    "Tran",
    "Vega",
    "Wells",
    "Wong",
]
CITIES = [
    ("Milwaukee", "WI", "53202"),
    ("Madison", "WI", "53711"),
    ("Chicago", "IL", "60614"),
    ("Minneapolis", "MN", "55406"),
    ("Grand Rapids", "MI", "49503"),
    ("Iowa City", "IA", "52240"),
    ("Portland", "OR", "97205"),
    ("Austin", "TX", "78704"),
    ("Boulder", "CO", "80302"),
    ("Richmond", "VA", "23220"),
    ("Durham", "NC", "27701"),
    ("Providence", "RI", "02906"),
    ("Tacoma", "WA", "98402"),
    ("Kansas City", "MO", "64108"),
    ("Des Moines", "IA", "50309"),
]
STREETS = [
    "Alder Avenue",
    "Ash Street",
    "Lark Court",
    "Cinder Lane",
    "Water Street",
    "Reed Avenue",
    "Grove Park Drive",
    "Quill Street",
    "Tamarack Lane",
    "Mill Creek Road",
    "Elm Terrace",
    "Juniper Place",
]
OPTIONS = {
    "format": "4 x 6",
    "packing_slip": False,
    "dpi": 300,
    "summary": "none",
    "order_by": "none",
    "branding": False,
    "messages": ["", "", ""],
    "cutoff_on": False,
    "cutoff_minute": 720,
}
STATUSES = ["Awaiting Payment", "On Hold", "Awaiting Shipment", "Shipped", "Cancelled", "Combined", "Removed"]
TRACKING = ["Label Created", "In Transit", "Delivered", "Delivery Exceptions", "Voided"]
SUMMARY_OPTIONS = {"none": "No Summary (Default)", "first": "Beginning of label batch", "last": "End of label batch"}
SORT_OPTIONS = {
    "none": "None",
    "order_old": "Order Date: most recent last",
    "order_new": "Order Date: most recent first",
    "number_up": "Order Number: lowest first",
    "number_down": "Order Number: highest first",
    "buyer_up": "Buyer Name: A to Z",
    "buyer_down": "Buyer Name: Z to A",
    "paid_old": "Paid Date: most recent last",
    "paid_new": "Paid Date: most recent first",
    "sku_up": "Item SKU: A to Z",
    "item_up": "Item Name: A to Z",
}
LOC_NOTES = ["Front door", "Back door", "Side door", "Loading dock", "Reception", "Other"]


def local_day(at):
    return int((at - 21600) // DAY) * DAY + 21600


def weekday(day):
    return datetime.fromtimestamp(day, CENTRAL).weekday()


def working_day(day, carrier, location, *, pickup=False):
    if weekday(day) < 5:
        return True
    return weekday(day) == 5 and carrier in {"post", "cross"} and (not pickup or LOCATIONS[location]["saturday"])


def next_workday(day, carrier, location, *, pickup=False):
    day += DAY
    while not working_day(day, carrier, location, pickup=pickup):
        day += DAY
    return day


def recipient(rng, *, city=None, name=None):
    town, region, postal = city or rng.choice(CITIES)
    name = name or f"{rng.choice(FIRST)} {rng.choice(LAST)}"
    return {
        "name": name,
        "company": rng.choice(["", "", "", "", "North Lantern Studio", "Bramble & Reed"]),
        "street": f"{rng.randint(14, 986)} {rng.choice(STREETS)}",
        "unit": rng.choice(["", "", "", "", "Apt 2", "Unit 6B", "Suite 110"]),
        "line3": "",
        "city": town,
        "region": region,
        "postal": postal,
        "country": "US",
        "phone": f"312-555-{rng.randrange(100, 200):04d}" if rng.random() < 0.8 else "",
        "email": name.lower().replace(" ", ".") + "@mailbox.example",
        "validation": "Validated",
    }


def order(
    rng,
    serial,
    created_at,
    *,
    store=None,
    status="Awaiting Shipment",
    address=None,
    location=None,
    service=None,
    package=None,
    ship_by=None,
    hold_until=None,
    note="",
    tags=None,
):
    """Return independent order and preparation dictionaries usable in setup or ORDER_IMPORTED."""
    store = store or rng.choices(list(STORES), weights=[34, 23, 15, 9, 5, 3])[0]
    location = location or rng.choices(list(LOCATIONS), weights=[74, 20, 6])[0]
    service = (
        service
        if service is not None
        else rng.choices(
            ["post_ground", "post_priority", "anchor_ground", "aster_ground", "post_east_ground", "cross_standard"],
            [43, 22, 16, 11, 6, 2],
        )[0]
    )
    package = package if package is not None else ("package" if service != "post_letter" else "large_envelope")
    address = dict(address) if address else recipient(rng)
    order_id = f"o{serial}"
    order_number = f"{STORES[store]['prefix']}-{serial:06d}"
    choices = rng.sample(PRODUCTS, rng.choices([1, 2, 3], [78, 19, 3])[0])
    items, weight = [], 0
    for index, (sku, name, cents, oz) in enumerate(choices, 1):
        qty = rng.choices([1, 2, 3, 4, 6], [66, 22, 8, 3, 1])[0]
        if package in {"flat", "large_envelope"}:
            sku, name, cents, qty, oz = "PAP-CAR-8", "Letterpress Cards", 1900, 1, 4
        weight += qty * oz
        variant = {
            "OLV": "Olive",
            "BLU": "Blue",
            "CLR": "Clear",
            "SND": "Sand",
            "NAT": "Natural",
            "ASH": "Ash",
            "BLK": "Black",
            "WHT": "White",
            "AMB": "Amber",
            "INK": "Ink",
        }.get(sku.split("-")[-1], "")
        items.append(
            {"id": f"i{serial}-{index}", "order": order_id, "sku": sku, "name": name, "qty": qty, "cents": cents, "option": variant}
        )
    paid = None if status == "Awaiting Payment" else int(created_at)
    order_record = {
        "id": order_id,
        "number": order_number,
        "store": store,
        "created_at": int(created_at),
        "paid_at": paid,
        "address": dict(address),
        "requested": rng.choice(["", "", "", "Standard Shipping", "Expedited Shipping"]),
        "buyer_id": f"{STORES[store]['prefix'].lower()}-{serial}",
        "updates": status not in {"Cancelled", "Shipped"},
    }
    part = {
        "id": f"s{serial}",
        "host": order_id,
        "created_at": int(created_at),
        "updated_at": int(created_at),
        "status": status,
        "items": items,
        "address": dict(address),
        "original_address": None,
        "address_locked": False,
        "location": location,
        "service": service,
        "package": package,
        "ounces": weight,
        "size": [rng.randint(8, 14), rng.randint(5, 9), rng.randint(3, 7)],
        "confirmation": "online",
        "insurance": 0,
        "ship_date": None,
        "ship_by": ship_by,
        "hold_until": hold_until,
        "assignee": rng.choices(["", *STAFF], weights=[75, 3, 8, 8, 1, 5])[0],
        "tags": list(tags) if tags is not None else ([rng.choice(list(TAGS))] if rng.random() < 0.16 else []),
        "notes": {"internal": note},
        "pins": [],
        "gift": False,
        "batch": None,
        "label": None,
        "voided": [],
        "combined_into": None,
        "split_from": None,
        "activity": [{"at": int(created_at), "actor": "System", "text": "Order imported."}],
    }
    return {"order": order_record, "part": part}


def batch(id_, name, at, *, parts=None, status="Open", assignee="", note=""):
    return {
        "id": id_,
        "name": name,
        "created_at": int(at),
        "parts": list(parts or []),
        "status": status,
        "assignee": assignee,
        "note": note,
        "processed_at": None,
        "processed_by": "",
        "ship_date": None,
        "labels": [],
        "errors": {},
        "jobs": {},
        "printed": False,
        "auto_print": False,
    }


def pickup_contact(id_, location, name, email, phone, *, extension="", notes=""):
    return {"id": id_, "location": location, "name": name, "email": email, "phone": phone, "extension": extension, "notes": notes}


def ambient_imports(rng, start, serial, bursts):
    """Return (seconds, payload) pairs. The first sale in a burst leads the others by seconds."""
    at = rng.randint(20, 55)
    schedule = []
    for _ in range(bursts):
        for offset in sorted(rng.sample(range(0, 16), rng.choice([1, 2, 2, 3, 4]))):
            serial += rng.randrange(1, 5)
            created = int(start + at + offset)
            due = local_day(created) + rng.choices([0, DAY, 2 * DAY], [3, 6, 1])[0]
            payload = order(rng, serial, created - rng.randint(4, 50), ship_by=due)
            schedule.append((at + offset, payload))
        at += rng.randint(37, 75)
    return schedule
