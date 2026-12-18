"""Fixture and verifier helpers for Wrenfield's function scenarios."""

from . import generators, rtcore


class Fixture:
    def __init__(self, rng, scenario_id, *, landing="search", horizon=220, **params):
        # The same three seeds are used for every task. Give each scenario its own
        # stream, including the background catalog generated after build returns.
        rng.seed(f"{scenario_id}:{rng.getrandbits(128)}")
        self.rng = rng
        self.clock = generators.clock_start(rng)
        self.household = generators.make_household(rng)
        self.younger, self.older = (member["id"] for member in self.household["members"][1:])
        self.activities = []
        self.cart = []
        self.balances = []
        self.triggers = []
        self.timeline = []
        self.landing = landing
        self.horizon = horizon
        self.params = {"ambient_demand": False, **params}

    def activity(self, *sections, type="Camp", ages=(5, 12), questions=False, waiver=False, name=None, notes=None):
        overrides = []
        for section in sections or ({},):
            overrides.append(
                {
                    "capacity": self.rng.randint(6, 15),
                    "external_enrolled": 0,
                    "queue": [],
                    "waitlist_capacity": self.rng.randint(3, 8),
                    "resident_fee": 0,
                    "nonresident_fee": 0,
                    **section,
                }
            )
        used = {bundle["activity"]["id"] for bundle in self.activities}
        while True:
            bundle = generators.make_activity(
                self.rng,
                name=name,
                type=type,
                as_of=self.clock,
                min_age=ages[0],
                max_age=ages[1],
                questions=questions,
                waiver=generators.WAIVER if waiver else (),
                sections=overrides,
                notes=notes,
            )
            if bundle["activity"]["id"] not in used:
                self.activities.append(bundle)
                return bundle["sections"]

    def paid(self):
        fee = 100 * self.rng.randint(24, 89)
        return {"resident_fee": fee, "nonresident_fee": fee + 100 * self.rng.randint(12, 24)}

    def full(self, *, waitlist_capacity=0, queue=None):
        capacity = self.rng.randint(6, 15)
        return {
            "capacity": capacity,
            "external_enrolled": capacity,
            "waitlist_capacity": waitlist_capacity,
            "queue": queue or [],
        }

    def last_seats(self, seats):
        capacity = self.rng.randint(6, 15)
        return {"capacity": capacity, "external_enrolled": capacity - seats}

    def waiter(self, *, member=None, order=0):
        return {
            "member_id": member,
            "external_id": None if member else f"F-{self.rng.randint(100000, 999999)}-{order}",
            "joined_at": self.clock - 180 + order,
        }

    def stage(self, section, member, intent="Enroll"):
        self.cart.append({"section_id": section["id"], "member_id": member, "intent": intent})

    def balance(self, name, dollars):
        balance = {
            "id": f"B-{self.rng.randint(10000, 99999)}-{len(self.balances) + 1}",
            "name": name,
            "amount": dollars * 100,
            "created_at": self.clock - self.rng.randint(8, 45) * 86400,
            "status": "Outstanding",
            "section_id": None,
            "member_id": None,
        }
        self.balances.append(balance)
        return balance["id"]

    def after(self, name, delay, event, *, match=None, **args):
        self.triggers.append(
            {
                "when": {"name": name, "match": match or {}},
                "after": delay,
                "do": {"type": event, "args": args},
            }
        )

    def at(self, time, event, **args):
        self.timeline.append({"at": time, "type": event, "args": args})

    def build(self, **facts):
        return {
            "setup": {
                "clock_start": self.clock,
                "household": self.household,
                "activities": self.activities,
                "opening_cart": self.cart,
                "balances": self.balances,
                "landing": self.landing,
            },
            "params": self.params,
            "triggers": self.triggers,
            "timeline": self.timeline,
            "facts": facts,
            "horizon": self.horizon,
        }


def outcome(**checks):
    return {"resolved": all(checks.values()), **checks}


def cart_pairs(world):
    return {(row["section_id"], row["member_id"], row["intent"]) for row in world["cart"]}


def activity_receipts(world, section_id, member_id=None):
    return [
        (receipt, line)
        for receipt in world["receipts"]
        for line in receipt["lines"]
        if line["section_id"] == section_id and not line["balance_id"] and (member_id is None or line["member_id"] == member_id)
    ]


def balance_rows(world, *ids):
    return {balance_id: world["balances"].get(balance_id, {}) for balance_id in ids}


def registration(world, section_id, member_id):
    return world["registrations"].get(f"{section_id}/{member_id}", {})


def records(world, name, **match):
    return [row for row in rtcore.records(world, name, ok=True) if all(row["args"].get(key) == value for key, value in match.items())]


def refused(world, name, code):
    return any(row["code"] == code for row in rtcore.records(world, name, "command", ok=False))


def purchase_matches(world, pairs, method, *, balances=()):
    """Check one receipt for exactly these activity and balance lines."""
    if not pairs and not balances:
        return False
    expected_balances = set(balances)
    expected_pairs = set(pairs)
    for receipt in world["receipts"]:
        if receipt["method"] != method:
            continue
        activity_lines = [line for line in receipt["lines"] if line["balance_id"] is None]
        balance_lines = [line for line in receipt["lines"] if line["balance_id"] is not None]
        actual_pairs = {(line["section_id"], line["member_id"], line["status"]) for line in activity_lines}
        actual_balances = {line["balance_id"] for line in balance_lines if line["status"] == "Paid"}
        if (
            actual_pairs == expected_pairs
            and actual_balances == expected_balances
            and len(receipt["lines"]) == len(expected_pairs) + len(expected_balances)
            and receipt["total"] == sum(line["fee"] for line in receipt["lines"])
        ):
            return True
    return False
