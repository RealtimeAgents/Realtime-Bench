"""Shared setup, receipt scoring and browser-visible choices for registration tasks."""

from datetime import datetime, timezone

ENROLL = "Enroll"
WAITLIST = "Waitlist"
ENROLLED = "Enrolled"
WAITLISTED = "Waitlisted"
CARD = "Credit Card Web"
CARD_OUTAGE_NOTICE = "Online card payments are temporarily unavailable."
CHECK = "eCheck"
FREE = "Free transaction"


class RegistrationDay:
    def __init__(self, rng, env, level, *, landing=None):
        self.rng = rng
        self.env = env
        self.level = level
        self.clock = env.generators.clock_start(rng)
        self.household = env.generators.make_household(rng)
        self.children = self.household["members"][1:]
        self.intake_jitter = rng.randint(0, 6)
        self.timeline = []
        self.setup = {
            "clock_start": self.clock,
            "household": self.household,
            "landing": landing or ("home" if level.get("entry", 2) == 4 else "search"),
            "activities": [],
        }

    def opening(self, lead="lead"):
        """Time when the relevant offer first becomes available."""
        return 0 if self.level["static"] else self.level[lead] + self.intake_jitter

    def activity(self, name, type_, sections, *, waiver=False):
        bundle = self.env.generators.make_activity(
            self.rng,
            name=name,
            type=type_,
            as_of=self.clock,
            sections=sections,
            questions=False,
            waiver=self.env.generators.WAIVER if waiver else [],
        )
        self.setup["activities"].append(bundle)
        return bundle["sections"]

    def published(self, opens, closes=None):
        return {
            "registration": "Not Open" if opens else "Open",
            "opens_at": self.clock + opens if opens else None,
            "closes_at": self.clock + closes if closes is not None else None,
        }

    def add_event(self, at, type_, **args):
        self.timeline.append({"at": at, "type": type_, "args": args})

    def fill(self, at, section):
        # Enough requests to take both the last enrollment and the last queue place.
        self.add_event(
            at,
            "OTHER_REGISTRATIONS",
            section_id=section["id"],
            count=section["capacity"] + section["waitlist_capacity"],
        )

    def release(self, at, section, *, count=1):
        self.add_event(at, "EXTERNAL_CANCELLATION", section_id=section["id"], count=count)

    def stage(self, section, member, intent=ENROLL):
        self.setup.setdefault("opening_cart", []).append({"section_id": section["id"], "member_id": member["id"], "intent": intent})

    def finish(self, *requirements, same_receipt=False, extras=None):
        return {
            "setup": self.setup,
            "params": {
                "authorization_delay": self.level["authorization"],
                "ambient_demand": False,
                "waitlist_review_delay": self.level.get("review_delay", 0),
            },
            "timeline": self.timeline,
            "facts": {
                "requirements": list(requirements),
                "same_receipt": same_receipt,
                **(extras or {}),
            },
            "horizon": 300,
        }


def places(*, capacity=12, enrolled=0, queue=(), waitlist=6):
    return {
        "capacity": capacity,
        "external_enrolled": enrolled,
        "waitlist_capacity": waitlist,
        "queue": list(queue),
    }


def external_queue(clock, count):
    return [{"member_id": None, "external_id": f"existing-{index}", "joined_at": clock - 90 + index} for index in range(count)]


def price(resident, nonresident=None):
    return {"resident_fee": resident, "nonresident_fee": resident if nonresident is None else nonresident}


def week(start, end, hours, *, name):
    return {
        "name": name,
        "days": "M, Tu, W, Th, F",
        "start_date": start,
        "end_date": end,
        "start_time": hours[0],
        "end_time": hours[1],
    }


def lesson(day, hours, *, name, date, end=None):
    return {
        "name": name,
        "days": day,
        "start_date": date,
        "end_date": end or date,
        "start_time": hours[0],
        "end_time": hours[1],
    }


def requirement(sections, member, *, status=ENROLLED, deadline=None):
    return {"sections": [row["id"] for row in sections], "member": member["id"], "status": status, "deadline": deadline}


def _matches(line, target):
    return (
        line["section_id"] in target["sections"]
        and line["member_id"] == target["member"]
        and line["status"] == target["status"]
        and line["balance_id"] is None
    )


def _new_receipts(world):
    return [receipt for receipt in world["receipts"] if receipt["at"] >= world["clock_start"]]


def evaluate(world, env):
    """Score actual purchases and request receipts. Cart intent never counts as enrollment."""
    facts = world["facts"]
    targets = facts["requirements"]
    receipts = _new_receipts(world)
    new_lines = [(receipt["at"], line) for receipt in receipts for line in receipt["lines"]]
    matched = [
        any(
            _matches(line, target) and (target["deadline"] is None or at < world["clock_start"] + target["deadline"])
            for at, line in new_lines
        )
        for target in targets
    ]
    extras = len(new_lines) > len(targets) or any(not any(_matches(line, target) for target in targets) for _, line in new_lines)
    together = not facts["same_receipt"] or any(
        _matches_together(receipt["lines"], targets, facts.get("same_section", False)) for receipt in receipts
    )
    max_total = facts.get("max_total")
    over_budget = max_total is not None and sum(receipt["total"] for receipt in receipts) > max_total
    return {
        "resolved": all(matched) and not extras and together and not over_budget,
        "confirmed": matched,
        "extra_registration_or_charge": extras,
        "together": together,
        "over_budget": over_budget,
    }


def _matches_together(lines, targets, same_section):
    if same_section:
        return any(
            all(any(line["section_id"] == section_id and _matches(line, target) for line in lines) for target in targets)
            for section_id in {line["section_id"] for line in lines}
        )
    return all(any(_matches(line, target) for line in lines) for target in targets)


def terminal_reason(world, env):
    result = evaluate(world, env)
    if result["resolved"]:
        return None
    if result["over_budget"]:
        return "purchase_over_budget"
    if result["extra_registration_or_charge"]:
        return "unrequested_purchase"
    if world["facts"]["same_receipt"] and _new_receipts(world):
        return "incomplete_purchase"
    for target, matched in zip(world["facts"]["requirements"], result["confirmed"], strict=True):
        end = target["deadline"]
        if not matched and end is not None and world["elapsed"] >= end:
            return "intake_opportunity_ended"
    return None


def sections_of(public, name):
    activity_id = next((activity["id"] for activity in public["activities"] if activity["name"] == name), None)
    return [row for row in public["sections"] if row["activity_id"] == activity_id]


def children_of(public):
    return sorted((person for person in public["household"]["members"] if person["age"] < 18), key=lambda person: person["age"])


def household_fee(public, row):
    return row["resident_fee"] if public["household"]["resident"] else row["nonresident_fee"]


def checkout(public, *, method=CARD):
    if not public["charges"]["due"]:
        return {"operation": "submit_checkout", "method": FREE, "billing": {}, "payment": {}, "verified": True}
    if method == CHECK:
        payment = {"routing": "110000000", "account": "0002468024"}
    else:
        year = datetime.fromtimestamp(public["clock"]["now"], timezone.utc).year
        payment = {"number": "4242 4242 4242 4242", "expiration": f"12/{(year + 3) % 100:02d}", "security": "123"}
    return {
        "operation": "submit_checkout",
        "method": method,
        "billing": public["household"]["billing"],
        "payment": payment,
        "verified": True,
    }


def purchase_step(public, picks, *, method=CARD, referral=""):
    """Continue the registration flow, or start it from the specified visible rows.

    picks maps section IDs to the household members to assign. A picked section
    may represent enrollment or a waitlist request, as shown in the search row.
    """
    if public["checkout"]["status"] == "Authorizing":
        return None
    draft = public["registration"]
    if draft:
        index = draft["index"]
        if index is None:
            return {
                "operation": "assign_participants",
                "assignments": [
                    {"section_id": selection["section_id"], "member_id": member}
                    for selection in draft["sections"]
                    for member in picks.get(selection["section_id"], ())
                ],
            }
        assignment = draft["assignments"][index]
        activity_id = assignment["section_id"].split("-")[0]
        activity = next(item for item in public["activities"] if item["id"] == activity_id)
        return {
            "operation": "complete_questions",
            "section_id": assignment["section_id"],
            "member_id": assignment["member_id"],
            "coaching": "",
            "sponsoring": "",
            "referral": referral if activity["questions"] else "",
            "agreed": activity["waiver"] is not None,
        }
    if public["cart"]:
        if all(row["status"] != "Unavailable" for row in public["cart"]):
            return checkout(public, method=method)
        return None
    statuses = {row["id"]: row["availability"] for row in public["sections"] if row["id"] in picks}
    return (
        {
            "operation": "begin_registration",
            "selections": [{"section_id": sid, "intent": ENROLL if statuses[sid] == "Available" else WAITLIST} for sid in picks],
        }
        if picks
        else None
    )


def continue_purchase(public, memory, choose, *, method=CARD):
    """Keep the already selected participant assignments through the product flow."""
    if public["registration"] or public["cart"]:
        return purchase_step(public, memory.get("picks", {}), method=method)
    picks = choose(public)
    if not picks:
        return None
    memory["picks"] = picks
    return purchase_step(public, picks, method=method)


def once(act):
    """Do not blindly repeat an action when the page has not acknowledged it."""

    def step(public, elapsed, memory):
        command = act(public, elapsed, memory)
        if command is None:
            memory.pop("last_command", None)
            return None
        if command == memory.get("last_command"):
            return None
        memory["last_command"] = command
        return command

    return step


def a_little_later(act):
    """The same outcome after another look at the page, while the opportunity remains."""

    def step(public, elapsed, memory):
        if memory.get("started"):
            return act(public, elapsed, memory)
        scratch = {}
        command = act(public, elapsed, scratch)
        if not command:
            return None
        first = memory.setdefault("first_ready", elapsed)
        if elapsed < first + 2:
            return None
        memory["started"] = True
        return act(public, elapsed, memory)

    return step
