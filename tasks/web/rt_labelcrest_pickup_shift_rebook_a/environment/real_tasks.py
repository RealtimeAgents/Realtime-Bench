"""Fixture and outcome helpers for Labelcrest's real tasks."""

STREET_SUFFIXES = {
    "avenue": "ave",
    "boulevard": "blvd",
    "circle": "cir",
    "court": "ct",
    "drive": "dr",
    "lane": "ln",
    "parkway": "pkwy",
    "place": "pl",
    "road": "rd",
    "street": "st",
    "terrace": "ter",
    "trail": "trl",
}
UNIT_DESIGNATORS = {"apartment": "apt", "suite": "ste"}


def delivery_address(address):
    def field(key):
        return " ".join(address.get(key, "").casefold().split())

    street = field("street").split()
    if street:
        suffix = street[-1].rstrip(".")
        if suffix in STREET_SUFFIXES or suffix in STREET_SUFFIXES.values():
            street[-1] = STREET_SUFFIXES.get(suffix, suffix)
    unit = field("unit").split()
    if unit:
        designator = unit[0].rstrip(".")
        if designator in {"apt", "ste", "unit", *UNIT_DESIGNATORS}:
            unit[0] = UNIT_DESIGNATORS.get(designator, designator)
    return (*map(field, ("name", "city", "region", "postal", "country", "line3")), " ".join(street), " ".join(unit))


def expanded_unit(unit):
    designator, space, number = unit.partition(" ")
    return f"Apartment {number}" if space and designator.casefold() == "apt" else unit


def abbreviated_street(street):
    name, space, suffix = street.rpartition(" ")
    abbreviation = STREET_SUFFIXES.get(suffix.casefold())
    return f"{name} {abbreviation.title()}" if space and abbreviation else street


class Desk:
    def __init__(self, rng, env, *, start=None, horizon=300, announce=False):
        self.rng = rng
        self.env = env
        self.g = env.generators
        self.start = start if start is not None else self.g.DEFAULT_START + rng.randint(-8, 12)
        self.day = self.g.local_day(self.start)
        self.serial = rng.randrange(810000, 839950, 10)
        self.instance = {
            "setup": {"start": self.start, "history": False, "balance": 40000},
            "params": {"ambient_bursts": 0, "ambient_routes": False, "announce": announce},
            "facts": {},
            "timeline": [],
            "triggers": [],
            "horizon": horizon,
        }
        self.setup = self.instance["setup"]
        self.facts = self.instance["facts"]

    def add(self, table, record):
        self.setup.setdefault(table, []).append(record)
        return record

    def order(self, name, *, age=20, **kwargs):
        self.serial += 1
        record = self.g.order(
            self.rng,
            self.serial,
            self.start - age,
            address=kwargs.pop("address", None) or self.g.recipient(self.rng, name=name),
            store=kwargs.pop("store", "pine"),
            location=kwargs.pop("location", "river"),
            service=kwargs.pop("service", "post_ground"),
            **kwargs,
        )
        return self.add("records", record)

    def label(self, record, *, date=None, printed=True, age=5):
        spec = self.add(
            "labels",
            {
                "id": f"l{record['order']['id'][1:]}",
                "part": record["part"]["id"],
                "ship_date": self.day if date is None else date,
                "created_at": self.start - age,
                "printed": printed,
            },
        )
        return spec["id"]

    def form(self, labels, *, ready=0, age=2, printed_age=None):
        self.serial += 1
        spec = self.add(
            "manifests",
            {"id": f"m{self.serial}", "labels": labels, "created_at": self.start - age, "ready_at": self.start + ready},
        )
        if printed_age is not None:
            spec["printed_at"] = self.start - printed_age
        return spec["id"]

    def pickup(self, account, site, ready, *, close=None, date=None, contact=None, **kwargs):
        self.serial += 1
        return self.add(
            "pickups",
            {
                "id": f"p{self.serial}",
                "account": account,
                "location": site,
                "date": self.day if date is None else date,
                "contact": contact or {"river": "c3601", "oak": "c3603", "prairie": "c3605"}[site],
                "ready": ready,
                "close": close if close is not None else ready + 120,
                "external_route": True,
                **kwargs,
            },
        )

    def event(self, at, event_type, **args):
        timeline = self.instance["timeline"]
        timeline.append({"id": f"event-{len(timeline) + 1}", "at": at, "type": event_type, "args": args})

    def note(self, at, record, text):
        if at == 0:
            record["part"]["notes"]["internal"] = text
        else:
            self.event(at, "STAFF_NOTE_ADDED", part=record["part"]["id"], text=text, actor="mira")

    def connection(self, at, account):
        if at:
            self.setup.setdefault("connections", {})[account] = "Inactive"
            self.event(at, "CARRIER_CONNECTION_CHANGED", account=account, status="Active")

    def handoff(self, at, pickup):
        if at is not None:
            self.event(
                at,
                "CARRIER_HANDOFF",
                carrier=self.g.ACCOUNTS[pickup["account"]]["carrier"],
                location=pickup["location"],
                date=pickup["date"],
                pickup=pickup["id"],
            )

    def batch(self, name, records, **kwargs):
        self.serial += 1
        return self.add(
            "batches",
            self.g.batch(
                f"b{self.serial}",
                name,
                self.start - 5,
                parts=[record["part"]["id"] for record in records],
                assignee="mira",
                **kwargs,
            ),
        )


def later_orders_preserved(world, env):
    facts = world["facts"]
    parts = [world["parts"][part] for part in facts["untouched"]]
    if any(part["label"] is not None for part in parts):
        return False

    # Older instances of both dispatch tasks started with holds through midnight.
    hold_until = facts.get("untouched_hold_until", facts["deadline"])
    if hold_until is None:
        return all(part["status"] == "Awaiting Shipment" for part in parts)
    if world["start"] + world["elapsed"] < hold_until:
        return all(part["status"] == "On Hold" and part["hold_until"] == hold_until for part in parts)

    released_on_schedule = {
        event["args"]["part"] for event in env.rtcore.records(world, "HOLD_RELEASED", "event") if event["args"]["until"] == hold_until
    }
    return all(part["status"] == "Awaiting Shipment" and part["id"] in released_on_schedule for part in parts)
