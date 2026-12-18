"""Seeded incident fixtures and outcome checks shared by Nightbell's real tasks."""

from datetime import datetime, timezone


OPEN = ("Acknowledged", "Triggered")


def monitor(rng, env, service, numbers, subject, *, zone=None, severity="critical", description=None):
    """Draw a monitor key, source, region and number; keep the named symptom stable."""
    region = zone or rng.choice(env.generators.ZONES)
    label = next(row[1] for row in env.generators.SERVICE_ROWS if f"svc_{row[0]}" == service)
    return env.generators.monitor_event(
        rng,
        service,
        number=rng.randrange(*numbers),
        title=f"{label} · {subject} ({region})",
        description=description,
        severity=severity,
        zone=region,
    )


def region(sample):
    return sample["group"]


def other_region(rng, env, sample):
    return rng.choice([zone for zone in env.generators.ZONES if zone != region(sample)])


def incident(sample):
    return f"inc_{sample['number']}"


def timeline(ident, at, event_type, **args):
    return {"id": ident, "at": at, "type": event_type, "args": args}


def trigger(ident, at, sample):
    return timeline(ident, at, "MONITOR_TRIGGER", **sample)


def recover(ident, at, sample):
    return timeline(ident, at, "MONITOR_RECOVERY", service=sample["service"], key=sample["key"])


def note(ident, at, sample, user, text):
    return timeline(ident, at, "NOTE_POSTED", incident=incident(sample), user=user, text=text)


def seed_case(rng, setup, events, facts, *, primary_delay=180, triggers=()):
    """Use a small account history so the current work stays on the first Incidents page."""
    return {
        "params": {"ambient": False, "archive_size": rng.randint(4, 7), "primary_delay": primary_delay},
        "setup": setup,
        "timeline": events,
        "triggers": list(triggers),
        "facts": facts,
        "horizon": 300,
    }


def service_policy(env, service):
    slug = next(row[2] for row in env.generators.SERVICE_ROWS if f"svc_{row[0]}" == service)
    return f"ep_{slug}"


def service_name(env, service):
    return next(row[1] for row in env.generators.SERVICE_ROWS if f"svc_{row[0]}" == service)


def utc_time(hour, minute, second=0, *, day=18):
    return int(datetime(2026, 11, day, hour, minute, second, tzinfo=timezone.utc).timestamp())


def events_for(world, env, name, ident):
    return [row for row in env.rtcore.records(world, name, "event") if row["args"].get("incident") == ident]


def last_matching(rows, predicate):
    return next((row for row in reversed(rows) if predicate(row)), None)


def escalation_missed(world, env, ident, deadline):
    return world["elapsed"] >= deadline or bool(events_for(world, env, "INCIDENT_ESCALATED", ident))


def acked_in_time(world, env, ident, ready, deadline):
    item = world["incidents"].get(ident, {})
    ack = last_matching(
        events_for(world, env, "INCIDENT_ACKNOWLEDGED", ident),
        lambda row: row["args"].get("user") == world["me"],
    )
    return bool(
        ack
        and ready <= ack["at"] < deadline
        and item.get("status") == "Acknowledged"
        and item.get("acknowledged_by") == world["me"]
        and not events_for(world, env, "INCIDENT_ESCALATED", ident)
    )


def on_call(world, env, policy, at):
    covered = env.covered(world, world["policies"][policy], world["epoch"] + at)
    return set(covered[1]) if covered else set()


def assignment_paged(world, env, ident, policy, ready, deadline):
    """A handoff can use a policy or reach that policy's current on-call directly."""
    item = world["incidents"].get(ident, {})
    assignment = last_matching(
        events_for(world, env, "INCIDENT_REASSIGNED", ident),
        lambda _row: True,
    )
    if item.get("status") not in OPEN or not assignment or not ready <= assignment["at"] < deadline:
        return False
    at = assignment["at"]
    people = on_call(world, env, policy, at)
    current = set(item["assignees"])
    if not people.intersection(current):
        return False
    args = assignment["args"]
    if args["policy"] != policy and not (args["kind"] == "user" and args["target"] in people):
        return False
    return any(
        delivery["purpose"] == "assignment" and delivery["user"] in current & people and delivery["at"] == world["epoch"] + at
        for delivery in item["notifications"]
    )


def confirmation_seen(world, ident, text):
    item = world["incidents"].get(ident, {})
    return any(not record["deleted"] and record["text"] == text for record in item.get("notes", ()))


def monitor_seen(world, sample_id, key):
    item = world["incidents"].get(sample_id, {})
    return any(world["alerts"][aid]["key"] == key for aid in item.get("alerts", ()))


def responder_paged(world, env, ident, ready, deadline, *, policy=None, user=None, schedule=None):
    """Score actual request delivery and current ownership, irrespective of the invite route."""
    item = world["incidents"].get(ident, {})
    if item.get("status") not in OPEN or item.get("assignees") != [world["me"]]:
        return False
    prior_requests = {event["args"]["request"] for event in events_for(world, env, "RESPONDER_REQUESTED", ident) if event["at"] <= ready}
    for request in item["responders"]:
        renotified = f"Renotified {env.target_name(world, request['target'])}."
        sent_times = [entry["at"] for entry in item["history"] if entry["text"] == renotified]
        # Triage requests on the opening view may share its timestamp with the confirmation.
        if request["id"] not in prior_requests:
            sent_times.append(request["created"])
        for sent in sent_times:
            at = sent - world["epoch"]
            if not ready <= at < deadline:
                continue
            if schedule:
                people = {env.current_user(world["schedules"][schedule], sent)}
            else:
                people = {user} if user else on_call(world, env, policy, at)
            invited = people.intersection(request["users"])
            if any(
                delivery["purpose"] == "request" and delivery["at"] == sent and delivery["user"] in invited
                for delivery in item["notifications"]
            ):
                return True
    return False


def merge_state(world, parent, sources, excluded_keys):
    """Score the consolidated alerts, closed duplicate incidents, and separate look-alikes."""
    target = world["incidents"].get(parent, {})
    if target.get("status") not in OPEN:
        return False, False
    keys = {world["alerts"][aid]["key"] for aid in target["alerts"]}
    duplicates_gathered = all(
        key in keys
        and (source := world["incidents"].get(ident, {})).get("status") == "Resolved"
        and source["resolved"] < world["epoch"] + deadline
        for ident, key, deadline in sources
    )
    return duplicates_gathered, keys.isdisjoint(excluded_keys)


def snooze_started(world, ident, ready, deadline):
    """Return the time of the currently active snooze, as recorded in the incident's timeline."""
    item = world["incidents"].get(ident, {})
    if not item.get("snoozed") or item["status"] != "Acknowledged" or item["assignees"] != [world["me"]]:
        return None
    entry = last_matching(item["history"], lambda row: row["text"].startswith("Snoozed until "))
    if entry and world["epoch"] + ready <= entry["at"] < world["epoch"] + deadline:
        return entry["at"]
    return None
