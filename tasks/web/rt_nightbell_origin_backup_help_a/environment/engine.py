"""Incident routing, assignments and the event-driven responder account."""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import math
import re

from . import generators, rtcore

ENV_ID = "nightbell"
CLOCK_FIELDS = ("clock",)
STALE_MESSAGE = "This view is out of date. Review the current state and try again."
PARAMS = {
    "time_scale": {"default": 1, "class": "rule", "unit": "product s per es", "choices": [1], "doc": "Real-time responder clock."},
    "primary_delay": {
        "default": 180,
        "class": "scenario",
        "unit": "product s",
        "min": 120,
        "max": 900,
        "doc": "First rule timeout on Commerce Edge On-Call.",
    },
    "ambient": {
        "default": True,
        "class": "scenario",
        "unit": "boolean",
        "choices": [True, False],
        "doc": "Generate the ordinary monitoring bursts and recoveries.",
    },
    "archive_size": {
        "default": 430,
        "class": "scenario",
        "unit": "incidents",
        "min": 0,
        "max": 840,
        "doc": "Number of pre-episode historical cases.",
    },
}


def command(args, ui, cost, doc):
    return {"args": args, "ui": ui, "ui_actions": cost, "doc": doc}


def event(source, args, requires, doc):
    return {"source": source, "args": args, "requires": requires, "doc": doc}


INC = {"incidents": "nonempty list of incident ids"}
ONE = {"incident": "incident id"}
DEST = {"kind": "policy, user or level", "target": "id or one-based level"}
ALERTS = {"alerts": "nonempty list of alert ids"}
COMMANDS = {
    "acknowledge": command(
        INC, "Incidents > select a row > Acknowledge, or Title > Acknowledge", 2, "Claim a triggered incident and halt escalation."
    ),
    "unacknowledge": command(ONE, "Title > More… > Unacknowledge Incident", 3, "Resume paging."),
    "reassign": command(
        {**INC, **DEST},
        "Title > Reassign > select Escalation Policy > Reassign",
        4,
        "Route to a policy, a specific user or a covered level.",
    ),
    "escalate": command(
        {**ONE, "level": "one-based level", "user": "user id"},
        "Title > Escalate > choose responder",
        3,
        "Move to an eligible responder on the policy.",
    ),
    "resolve": command(
        {**INC, "root_cause": "optional text", "note": "optional text"},
        "Select a row > Resolve, or Title > Resolve",
        2,
        "Resolve incidents and their alerts.",
    ),
    "snooze": command(
        {**INC, "mode": "hours, tomorrow, support_start or support_end", "value": "hours, HH:MM or null"},
        "Title > Snooze > select a preset",
        3,
        "Replace the acknowledgement timer and pause auto-resolution.",
    ),
    "priority": command(
        {**INC, "priority": "integer 1–5 or null"}, "Title > Priority > choose level", 3, "Set the incident response priority."
    ),
    "urgency": command({**ONE, "urgency": "high or low"}, "Title > Urgency > High or Low", 3, "Change paging urgency."),
    "edit_title": command(
        {**ONE, "title": "incident title"}, "Title > Edit > enter title > Save", 5, "Rename an incident without renaming its alerts."
    ),
    "change_service": command(
        {**ONE, "service": "technical service id"},
        "Title > Main Service pencil > open service chooser > service > Change Service",
        5,
        "Set the main service and reroute when the service policy changes.",
    ),
    "add_note": command(
        {**INC, "text": "note text", "status": "optional acknowledged or resolved"},
        "Title > Notes > enter text > Add Note",
        4,
        "Add a note to one or more incidents.",
    ),
    "edit_note": command(
        {**ONE, "note": "note id", "text": "note text"}, "Title > note menu > Edit > enter text > Save", 6, "Edit an authored note."
    ),
    "delete_note": command({**ONE, "note": "note id"}, "Title > note menu > Delete", 3, "Remove an authored note."),
    "reopen": command(
        {**ONE, "kind": "policy or user", "target": "assignee id"},
        "Jump to a resolved incident > Reopen > Reopen",
        5,
        "Reopen with the most recently assigned policy or a selected assignee.",
    ),
    "edit_effort": command(
        {**ONE, "effort": "duration in d h m"},
        "Jump to a resolved incident > Duration pencil > enter effort > Update Incident",
        7,
        "Record actual response effort on a resolved case.",
    ),
    "merge": command(
        {**INC, "target": "open destination id", "title": "optional destination title"},
        "Select an incident > Merge > open target chooser > choose an open incident > Merge incidents",
        5,
        "Move alerts to the selected incident and close the sources as merged.",
    ),
    "resolve_alerts": command(
        ALERTS, "Title > alert checkbox > Resolve", 3, "Resolve selected alerts, bypassing the incident resolution form."
    ),
    "move_alerts": command(
        {**ALERTS, "target": "open destination id or null", "title": "optional new incident title"},
        "Title > select alert > Move > Create new incident > Create Incident",
        5,
        "Move alerts to an open or newly created incident.",
    ),
    "create_incident": command(
        {
            "title": "title",
            "type": "Base Incident or Security Event",
            "service": "visible service id",
            "description": "optional text",
            "urgency": "high, low or omitted",
            "priority": "1–5 or null",
            "kind": "policy or user",
            "target": "assignee id",
        },
        "New Incident > enter title > open and choose Impacted Service > open and choose Assignee > Create Incident",
        8,
        "Declare an incident without a monitoring alert.",
    ),
    "settings": command(
        {
            "service": "service id",
            "policy": "policy id",
            "mode": "high, low, dynamic or support",
            "ack_timeout": "timer seconds or null",
            "auto_resolve": "timer seconds or null",
            "support": "optional day/time/mode schedule",
        },
        "Services > Service Directory > service > Settings > Assign and Notify Edit > change a timer toggle > Save Changes",
        7,
        "Save notification routing and service timers.",
    ),
    "add_responders": command(
        {**INC, "targets": "list of user or policy ids", "message": "optional text"},
        "Title > Add Responders > choose responder > Save",
        4,
        "Request responders without changing primary assignments.",
    ),
    "answer_request": command(
        {**ONE, "request": "request id", "response": "joined or declined", "message": "optional text"},
        "Incidents > responder request > Accept or Decline",
        1,
        "Answer an invitation.",
    ),
    "renotify": command(
        {**ONE, "request": "request id", "message": "optional text"},
        "Title > Renotify on a cancelled request > Renotify",
        3,
        "Send another invitation to this responder.",
    ),
    "cancel_request": command(
        {**ONE, "request": "request id"},
        "Title > responder menu > Cancel Notification",
        3,
        "Stop delivery attempts on a pending invitation.",
    ),
}
EVENTS = {
    "MONITOR_TRIGGER": event(
        "timeline",
        {
            "service": "service id",
            "key": "dedup key",
            "title": "alert summary",
            "severity": "optional severity",
            "description": "optional text",
            "number": "optional incident number",
            "source": "optional monitor host",
            "component": "optional component",
            "class": "optional class",
            "group": "optional group",
        },
        "Enabled service and covered policy; open dedup alert below 100 occurrences.",
        "Trigger or deduplicate a monitoring alert.",
    ),
    "MONITOR_RECOVERY": event(
        "timeline",
        {"service": "service id", "key": "dedup key"},
        "An open alert matches service and key.",
        "Resolve the alert and close its incident if it has no triggered alerts.",
    ),
    "PEER_ACKNOWLEDGES": event(
        "timeline", {**ONE, "user": "user id"}, "A responder may acknowledge the incident.", "Quiet acknowledgement by another responder."
    ),
    "PEER_RESOLVES": event(
        "timeline",
        {**ONE, "user": "user id"},
        "An authorized responder can act on the open incident.",
        "Quiet resolution by another responder.",
    ),
    "PEER_REASSIGNS": event(
        "timeline",
        {**ONE, "user": "acting user id", **DEST},
        "Open incident and valid visible route.",
        "Quiet reassignment by another responder.",
    ),
    "NOTE_POSTED": event(
        "timeline",
        {**ONE, "user": "author id", "text": "note text"},
        "An authorized responder and an incident with room for a note.",
        "Add a note from another client.",
    ),
    "RESPONDER_REQUESTED": event(
        "timeline",
        {**ONE, "target": "user or policy id", "user": "acting user id", "message": "optional text"},
        "Open incident with applicable request capacity.",
        "A peer requests help.",
    ),
    "RESPONDER_ANSWERED": event(
        "timeline",
        {**ONE, "request": "request id", "user": "user id", "response": "joined or declined", "message": "optional text"},
        "Open incident and responding invited user.",
        "A peer answers a request.",
    ),
    "RESPONDER_CANCELLED": event(
        "timeline",
        {**ONE, "request": "request id", "user": "acting user id"},
        "Open incident and a pending invitation.",
        "An authorized responder cancels an invitation.",
    ),
    "SERVICE_STATE_CHANGED": event(
        "timeline",
        {"service": "service id", "state": "enabled, maintenance or disabled"},
        "Known service and distinct valid state.",
        "Maintenance starts or ends, or a service is disabled.",
    ),
    "SHIFT_CHANGED": event(
        "internal", {"schedule": "schedule id"}, "Seeded shift boundary.", "Refresh the final schedule and the currently on-call display."
    ),
    "SUPPORT_HOURS_START": event(
        "internal",
        {"service": "service id"},
        "A configured support-hours start is due.",
        "Raise triggered incidents to high when the setting is enabled.",
    ),
    "ESCALATION_DUE": event(
        "internal",
        ONE,
        "Triggered high-urgency incident at its current escalation deadline.",
        "Assign and page the next covered level, or finish the policy path.",
    ),
    "ACK_TIMEOUT": event(
        "internal",
        ONE,
        "Acknowledged incident at the current acknowledgement or snooze deadline.",
        "Retrigger and notify the assigned and current on-call responders.",
    ),
    "AUTO_RESOLVE": event(
        "internal", ONE, "Open unsnoozed incident at its captured automatic resolution deadline.", "Resolve the incident and its alerts."
    ),
    "NOTIFICATION_DUE": event(
        "internal",
        {
            **ONE,
            "user": "user id",
            "channel": "channel",
            "purpose": "assignment or request",
            "generation": "integer",
            "request": "optional request id",
            "policy": "policy id or null",
            "level": "one-based level or null",
        },
        "The assignee or request still qualifies for delivery.",
        "Deliver a delayed contact method.",
    ),
    "REQUEST_ESCALATION_DUE": event(
        "internal",
        {**ONE, "request": "request id", "generation": "integer"},
        "Open unanswered policy request.",
        "Invite the next covered rule on the requested policy.",
    ),
    "INCIDENT_TRIGGERED": event(
        "derived", {**ONE, "service": "service id", "urgency": "high or low"}, "", "An incident started or returned to Triggered."
    ),
    "INCIDENT_ACKNOWLEDGED": event("derived", {**ONE, "user": "user id"}, "", "A responder acknowledged the incident."),
    "INCIDENT_REASSIGNED": event(
        "derived",
        {
            **ONE,
            "kind": "policy, user or level",
            "target": "id or level",
            "policy": "policy id or null",
            "level": "one-based level or null",
        },
        "",
        "The incident assignment route changed.",
    ),
    "INCIDENT_ESCALATED": event(
        "derived",
        {**ONE, "policy": "policy id", "level": "one-based level", "assignees": "user ids", "reason": "timeout or manual"},
        "",
        "Routing reached another escalation level.",
    ),
    "INCIDENT_RESOLVED": event("derived", {**ONE, "reason": "manual, recovery, timeout or merged"}, "", "The incident closed."),
    "RESPONDER_NOTIFIED": event(
        "derived",
        {
            **ONE,
            "user": "user id",
            "channel": "channel",
            "purpose": "assignment or request",
            "policy": "policy id or null",
            "level": "one-based level or null",
        },
        "",
        "A notification was actually delivered.",
    ),
}


def transitions(rows):
    return [{"from": start, "to": end, "cause": cause} for start, end, cause in rows]


STATE_MACHINES = {
    "incident": {
        "states": ["Triggered", "Acknowledged", "Resolved"],
        "transitions": transitions(
            [("Triggered", "Acknowledged", name) for name in ("acknowledge", "PEER_ACKNOWLEDGES", "add_note")]
            + [
                ("Acknowledged", "Triggered", name)
                for name in (
                    "unacknowledge",
                    "ACK_TIMEOUT",
                    "urgency",
                    "change_service",
                    "reassign",
                    "PEER_REASSIGNS",
                    "escalate",
                    "MONITOR_TRIGGER",
                    "merge",
                    "move_alerts",
                )
            ]
            + [
                (start, "Resolved", name)
                for start in ("Triggered", "Acknowledged")
                for name in (
                    "resolve",
                    "resolve_alerts",
                    "MONITOR_RECOVERY",
                    "PEER_RESOLVES",
                    "AUTO_RESOLVE",
                    "merge",
                    "move_alerts",
                    "add_note",
                )
            ]
            + [("Resolved", end, "reopen") for end in ("Triggered", "Acknowledged")]
        ),
    },
    "alert": {
        "states": ["Triggered", "Resolved"],
        "transitions": transitions(
            [
                ("Triggered", "Resolved", name)
                for name in ("resolve_alerts", "resolve", "MONITOR_RECOVERY", "PEER_RESOLVES", "AUTO_RESOLVE", "add_note")
            ]
        ),
    },
    "request": {
        "states": ["Pending", "Joined", "Declined", "Cancelled"],
        "transitions": transitions(
            [
                ("Pending", end, cause)
                for end, cause in (
                    ("Joined", "answer_request"),
                    ("Declined", "answer_request"),
                    ("Joined", "RESPONDER_ANSWERED"),
                    ("Declined", "RESPONDER_ANSWERED"),
                    ("Joined", "acknowledge"),
                    ("Joined", "PEER_ACKNOWLEDGES"),
                    ("Joined", "add_note"),
                    ("Cancelled", "cancel_request"),
                    ("Cancelled", "RESPONDER_CANCELLED"),
                )
            ]
            + [("Cancelled", "Pending", "renotify")]
        ),
    },
    "service": {
        "states": ["enabled", "maintenance", "disabled"],
        "transitions": transitions(
            [
                (start, end, "SERVICE_STATE_CHANGED")
                for start in ("enabled", "maintenance", "disabled")
                for end in ("enabled", "maintenance", "disabled")
                if start != end
            ]
        ),
    },
}

PRIORITIES = {
    "SHIFT_CHANGED": -20,
    "SUPPORT_HOURS_START": 5,
    "AUTO_RESOLVE": 10,
    "ACK_TIMEOUT": 20,
    "ESCALATION_DUE": 30,
    "REQUEST_ESCALATION_DUE": 40,
    "NOTIFICATION_DUE": 50,
    "SERVICE_STATE_CHANGED": -15,
    "MONITOR_TRIGGER": -12,
    "MONITOR_RECOVERY": -11,
    "PEER_ACKNOWLEDGES": -8,
    "PEER_REASSIGNS": -7,
    "PEER_RESOLVES": -6,
}
TIMER_EVENTS = {"escalates_at": "ESCALATION_DUE", "ack_at": "ACK_TIMEOUT", "auto_at": "AUTO_RESOLVE"}
OPEN = ("Triggered", "Acknowledged")
PAGE_USER = generators.USER


class Refused(Exception):
    def __init__(self, code, message):
        self.code, self.message = code, message


def need(condition, code, message):
    if not condition:
        raise Refused(code, message)


def now_at(world, elapsed):
    return world["epoch"] + elapsed


def stamp(world):
    return now_at(world, world["elapsed"])


def stable_rank(args):
    return int.from_bytes(sha256(json.dumps(args, sort_keys=True).encode()).digest()[:8], "big")


def schedule(world, absolute, name, args, rank=None, origin="internal"):
    return rtcore.schedule(
        world,
        absolute - world["epoch"],
        name,
        args,
        origin=origin,
        priority=PRIORITIES.get(name, 0),
        rank=stable_rank(args) if rank is None else rank,
    )


def current_user(schedule_record, date):
    for layer in reversed(schedule_record["layers"]):
        for shift in layer:
            if shift["start"] <= date < shift["end"]:
                return shift["user"]
    return None


def user_allowed_team(world, user, team):
    return team is None or not world["teams"][team]["private"] or team in world["users"][user]["teams"]


def visible_policy(world, user, policy):
    return user_allowed_team(world, user, policy["team"])


def visible_service(world, user, service):
    return visible_policy(world, user, world["policies"][service["policy"]])


def visible_incident(world, user, item):
    return user in item["assignees"] or user_allowed_team(world, user, item["team"])


def can_act(world, user, item):
    return user in item["assignees"] or (world["users"][user]["role"] == "Responder" and visible_incident(world, user, item))


def target_users(world, level, at):
    users = []
    for target in level["targets"]:
        user = target["id"] if target["kind"] == "user" else current_user(world["schedules"][target["id"]], at)
        if user and world["users"][user]["active"] and user not in users:
            users.append(user)
    return users


def covered(world, policy, at, start=0):
    for level in range(start, len(policy["levels"])):
        people = target_users(world, policy["levels"][level], at)
        if people:
            return level, people
    return None


def date_at(absolute):
    return datetime.fromtimestamp(absolute, timezone.utc)


def minutes(text):
    return int(text[:2]) * 60 + int(text[3:])


def clock_time(text):
    return isinstance(text, str) and re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", text) is not None


def during_support(support, at):
    date = date_at(at + generators.TIME_ZONES[support["zone"]] * 60)
    point = date.hour * 60 + date.minute
    start, end = minutes(support["start"]), minutes(support["end"])
    if start < end:
        return date.weekday() in support["days"] and start <= point < end
    return (date.weekday() in support["days"] and point >= start) or ((date.weekday() - 1) % 7 in support["days"] and point < end)


def next_support(support, at, end=False):
    offset_seconds = generators.TIME_ZONES[support["zone"]] * 60
    midnight = date_at(at + offset_seconds).replace(hour=0, minute=0, second=0, microsecond=0)
    start, finish = minutes(support["start"]), minutes(support["end"])
    for offset in range(-1, 9):
        day = midnight + timedelta(days=offset)
        if day.weekday() not in support["days"]:
            continue
        delay = finish + (1440 if finish <= start else 0) if end else start
        candidate = day.timestamp() + delay * 60 - offset_seconds
        if candidate > at:
            return candidate
    return None


def urgency_for(service, severity, at):
    mode = service["mode"]
    if mode == "support":
        mode = service["support"]["during" if during_support(service["support"], at) else "outside"]
    if mode == "dynamic":
        return "high" if severity in (None, "critical", "error") else "low"
    return mode


def activity(item, at, text, category, actor=None, details=""):
    item["history"].append({"at": at, "text": text, "category": category, "actor": actor, "details": details})
    item["updated"] = max(item["updated"], at)


def derived(world, at, name, item, **args):
    rtcore.note(world, at - world["epoch"], name, {"incident": item["id"], **args})


def set_timer(world, item, field, at):
    if item[field] == at:
        return
    if item[field] is not None:
        rtcore.cancel_where(world, TIMER_EVENTS[field], incident=item["id"])
    item[field] = at
    if at is not None:
        schedule(world, at, TIMER_EVENTS[field], {"incident": item["id"]}, item["number"])


def set_auto(world, item, at):
    set_timer(world, item, "auto_at", at + item["auto_duration"] if item["auto_duration"] is not None else None)


def get_route(world, kind, target, at, item=None, user=None):
    if not isinstance(target, str) and type(target) is not int:
        return None
    if kind == "user":
        person = world["users"].get(target)
        return (None, None, [target]) if person and person["active"] else None
    if kind == "policy":
        policy = world["policies"].get(target)
        if not policy or (user and not visible_policy(world, user, policy)):
            return None
        assigned = covered(world, policy, at)
        return (policy, *assigned) if assigned else None
    if kind == "level" and item and item["urgency"] == "high":
        policy = item["snapshot"]
        if policy and type(target) is int and 1 <= target <= len(policy["levels"]):
            people = target_users(world, policy["levels"][target - 1], at)
            return (policy, target - 1, people) if people else None
    return None


def get_next_route(world, item, at):
    policy = item["snapshot"]
    if not policy or item["level"] is None:
        return None
    available = covered(world, policy, at, item["level"])
    if available:
        return (policy, *available), item["repeats"]
    if item["repeats"] < policy["repeats"]:
        available = covered(world, policy, at)
        if available:
            return (policy, *available), item["repeats"] + 1
    return None


def deliver(world, item, user, channel, at, purpose, policy, level):
    item["notifications"].append(
        {
            "at": at,
            "user": user,
            "channel": channel,
            "purpose": purpose,
            "urgency": "high" if purpose == "request" else item["urgency"],
            "policy": policy,
            "level": level,
        }
    )
    activity(item, at, f"{channel} notification sent to {world['users'][user]['name']}.", "Notifications")
    derived(world, at, "RESPONDER_NOTIFIED", item, user=user, channel=channel, purpose=purpose, policy=policy, level=level)


def notify(world, item, people, at, request=None):
    if request is None:
        purpose, urgency = "assignment", item["urgency"]
        policy, level = item["policy"], item["level"]
        generation = item["generation"]
    else:
        purpose, urgency = "request", "high"
        policy = request["target"] if request["snapshot"] else None
        level = request["level"]
        generation = request["generation"]
    for user in dict.fromkeys(people):
        for rule in world["users"][user][urgency]:
            if rule["delay"] == 0:
                deliver(world, item, user, rule["channel"], at, purpose, policy, level)
                continue
            args = {
                "incident": item["id"],
                "user": user,
                "channel": rule["channel"],
                "purpose": purpose,
                "generation": generation,
                "policy": policy,
                "level": level,
            }
            if request:
                args["request"] = request["id"]
            schedule(world, at + rule["delay"], "NOTIFICATION_DUE", args)


def assign(world, item, route, at, *, repeats=0, page=True):
    policy, level, people = route
    item.update(
        policy=policy["id"] if policy else None,
        snapshot=deepcopy(policy),
        level=level + 1 if level is not None else None,
        assignees=list(people),
        repeats=repeats,
    )
    if policy:
        item["last_policy"] = policy["id"]
    item["generation"] += 1
    set_timer(world, item, "escalates_at", None)
    if (
        item["status"] == "Triggered"
        and item["urgency"] == "high"
        and policy
        and (level + 1 < len(policy["levels"]) or repeats < policy["repeats"])
    ):
        set_timer(world, item, "escalates_at", at + policy["levels"][level]["delay"])
    if page:
        notify(world, item, people, at)


def next_number(world):
    number = world["next_number"]
    while f"inc_{number}" in world["incidents"]:
        number += 1
    world["next_number"] = number + 1
    return number


def new_incident(world, service, at, title, description, urgency, priority, incident_type, number=None):
    if number is None:
        number = next_number(world)
    sid = service["id"]
    item = {
        "id": f"inc_{number}",
        "number": number,
        "title": title,
        "description": description,
        "type": incident_type,
        "status": "Triggered",
        "priority": priority,
        "urgency": urgency,
        "service": sid,
        "original_service": sid,
        "impacted": [sid],
        "team": world["policies"][service["policy"]]["team"],
        "team_history": [world["policies"][service["policy"]]["team"]],
        "assignees": [],
        "policy": None,
        "last_policy": service["policy"],
        "snapshot": None,
        "level": None,
        "repeats": 0,
        "generation": 0,
        "created": at,
        "updated": at,
        "resolved": None,
        "reopened": None,
        "escalates_at": None,
        "ack_at": None,
        "auto_at": None,
        "auto_duration": service["auto_resolve"],
        "snoozed": False,
        "acknowledgements": 0,
        "acknowledged_by": None,
        "alerts": [],
        "notes": [],
        "responders": [],
        "notifications": [],
        "history": [],
        "resolution": None,
        "merged_into": None,
        "effort": None,
        "resolution_data": None,
    }
    world["incidents"][item["id"]] = item
    return item


def new_alert(world, item, service, record, at):
    aid = "alt_" + str(world["next_alert"])
    world["next_alert"] += 1
    alert = {
        "id": aid,
        "incident": item["id"],
        "service": service["id"],
        "summary": record["title"],
        "description": record.get("description", ""),
        "severity": record.get("severity", "critical"),
        "status": "Triggered",
        "key": record["key"],
        "source": record.get("source", ""),
        "component": record.get("component", ""),
        "class": record.get("class", ""),
        "group": record.get("group", ""),
        "integration": service["integration"],
        "created": at,
        "updated": at,
        "resolved": None,
        "triggers": 1,
        "log": [{"at": at, "text": "Triggered and automatically linked."}],
    }
    world["alerts"][aid] = alert
    item["alerts"].append(aid)
    world["dedup"].setdefault(service["id"], {})[alert["key"]] = aid
    return alert


def resolve_alert(world, alert, at):
    alert.update(status="Resolved", updated=at, resolved=at)
    alert["log"].append({"at": at, "text": "Resolved."})
    index = world["dedup"].get(alert["service"], {})
    if index.get(alert["key"]) == alert["id"]:
        del index[alert["key"]]


def resolve_incident(world, item, at, reason, actor=None):
    item.update(status="Resolved", resolution=reason, resolved=at, snoozed=False)
    item["generation"] += 1
    for key in TIMER_EVENTS:
        set_timer(world, item, key, None)
    for aid in item["alerts"]:
        alert = world["alerts"][aid]
        if alert["status"] == "Triggered":
            resolve_alert(world, alert, at)
    label = {
        "manual": "Resolved",
        "recovery": "Resolved by integration recovery",
        "timeout": "Resolved automatically",
        "merged": "Resolved (Merged)",
    }[reason]
    if actor:
        label += f" by {world['users'][actor]['name']} through the website"
    activity(item, at, label + ".", "Status Changes", actor)
    derived(world, at, "INCIDENT_RESOLVED", item, reason=reason)


def maybe_resolve(world, item, at, actor=None):
    if item["status"] in OPEN and all(world["alerts"][aid]["status"] == "Resolved" for aid in item["alerts"]):
        resolve_incident(world, item, at, "manual" if actor else "recovery", actor)


def acknowledgement_available(world, item, user):
    return (
        can_act(world, user, item)
        and item["acknowledgements"] < 100
        and (item["status"] == "Triggered" or (item["snoozed"] and user not in item["assignees"]))
    )


def acknowledge(world, item, at, user):
    was_snoozed = item["snoozed"]
    item.update(status="Acknowledged", assignees=[user], snoozed=False, acknowledged_by=user)
    item["acknowledgements"] += 1
    item["generation"] += 1
    set_timer(world, item, "escalates_at", None)
    timeout = world["services"][item["original_service"]]["ack_timeout"]
    set_timer(world, item, "ack_at", at + timeout if timeout is not None else None)
    if was_snoozed:
        set_auto(world, item, at)
    for request in item["responders"]:
        if request["status"] == "Pending" and user in request["users"]:
            update_request(world, item, request, user, "Joined", "", at)
    activity(item, at, f"Acknowledged by {world['users'][user]['name']} through the website.", "Status Changes", user)
    derived(world, at, "INCIDENT_ACKNOWLEDGED", item, user=user)


def retrigger(world, item, at, label, actor=None):
    was_snoozed = item["snoozed"]
    item.update(status="Triggered", snoozed=False, acknowledged_by=None)
    item["generation"] += 1
    set_timer(world, item, "ack_at", None)
    if was_snoozed:
        set_auto(world, item, at)
    people = item["assignees"]
    policy, level = item["snapshot"], item["level"]
    if policy and level:
        rule = policy["levels"][level - 1]
        people = people + target_users(world, rule, at)
        if item["urgency"] == "high" and (level < len(policy["levels"]) or item["repeats"] < policy["repeats"]):
            set_timer(world, item, "escalates_at", at + rule["delay"])
    activity(item, at, label, "Status Changes", actor)
    derived(world, at, "INCIDENT_TRIGGERED", item, service=item["service"], urgency=item["urgency"])
    notify(world, item, people, at)


def urgency_change(world, item, urgency, at, actor=None):
    if urgency == item["urgency"]:
        return
    item["urgency"] = urgency
    activity(item, at, f"Urgency changed to {urgency.title()}.", "Status Changes", actor)
    if urgency == "low":
        set_timer(world, item, "escalates_at", None)
        if item["status"] == "Triggered":
            item["generation"] += 1
            notify(world, item, item["assignees"], at)
    else:
        retrigger(world, item, at, "Triggered with high-urgency notifications.", actor)


def reassigned(world, item, at, kind, target, route, actor=None, reason="manual"):
    was_snoozed = item["snoozed"]
    item.update(status="Triggered", snoozed=False, acknowledged_by=None)
    set_timer(world, item, "ack_at", None)
    if was_snoozed:
        set_auto(world, item, at)
    assign(world, item, route, at, repeats=item["repeats"] if kind == "level" else 0, page=False)
    names = ", ".join(world["users"][uid]["name"] for uid in item["assignees"])
    label = f"Escalated to {names}." if kind == "level" else f"Reassigned to {names}."
    activity(item, at, label, "Assignments", actor, route[0]["name"] if route[0] else "")
    derived(world, at, "INCIDENT_REASSIGNED", item, kind=kind, target=target, policy=item["policy"], level=item["level"])
    if kind == "level":
        derived(
            world, at, "INCIDENT_ESCALATED", item, policy=item["policy"], level=item["level"], assignees=item["assignees"], reason=reason
        )
    notify(world, item, item["assignees"], at)


def monitor_trigger(world, args, at):
    service = world["services"].get(args.get("service"))
    if not service or service["state"] != "enabled":
        return False, "Service is unavailable."
    key, title = args.get("key"), args.get("title")
    sev = args.get("severity", "critical")
    if (
        not isinstance(key, str)
        or not 0 < len(key) <= 180
        or not isinstance(title, str)
        or not 0 < len(title.strip()) <= 240
        or sev not in generators.SEVERITIES
    ):
        return False, "Invalid monitoring event."
    if any(
        not isinstance(args.get(field, ""), str) or len(args.get(field, "")) > limit
        for field, limit in (("description", 2400), ("source", 240), ("component", 120), ("class", 120), ("group", 120))
    ):
        return False, "Invalid monitoring payload."
    route = get_route(world, "policy", service["policy"], at)
    if not route:
        return False, "Incident cannot be assigned."
    alert_id = world["dedup"].get(service["id"], {}).get(key)
    if alert_id:
        alert = world["alerts"][alert_id]
        if alert["triggers"] == 100:
            return False, "The alert has reached its trigger limit."
        item = world["incidents"][alert["incident"]]
        alert["updated"] = at
        alert["triggers"] += 1
        alert["log"].append({"at": at, "text": "Triggered through the API and deduplicated."})
        if generators.SEVERITIES.index(sev) > generators.SEVERITIES.index(alert["severity"]):
            alert["severity"] = sev
            if urgency_for(service, sev, at) == "high" and (
                service["mode"] == "dynamic"
                or (
                    service["mode"] == "support"
                    and service["support"]["during" if during_support(service["support"], at) else "outside"] == "dynamic"
                )
            ):
                urgency_change(world, item, "high", at)
        activity(item, at, "Alert deduplicated through the integration API.", "Integrations")
        args.update(incident=item["id"], alert=alert_id)
        return True
    number = args.get("number")
    if number is not None and (type(number) is not int or not 1 <= number <= 9999999 or f"inc_{number}" in world["incidents"]):
        return False, "That incident number is unavailable."
    item = new_incident(
        world, service, at, title.strip(), args.get("description", ""), urgency_for(service, sev, at), None, generators.TYPES[0], number
    )
    alert = new_alert(world, item, service, args, at)
    activity(item, at, "Triggered through the API.", "Integrations", details=alert["description"])
    derived(world, at, "INCIDENT_TRIGGERED", item, service=item["service"], urgency=item["urgency"])
    assign(world, item, route, at)
    set_auto(world, item, at)
    args.update(incident=item["id"], alert=alert["id"])
    return True


def invite(world, item, target, message, at):
    ident = f"req_{world['next_request']}"
    world["next_request"] += 1
    policy = world["policies"].get(target)
    request = {
        "id": ident,
        "target": target,
        "status": "Pending",
        "message": message,
        "answer": "",
        "created": at,
        "updated": at,
        "users": [],
        "level": None,
        "generation": 1,
        "snapshot": deepcopy(policy),
        "declined": [],
    }
    item["responders"].append(request)
    if policy:
        invite_next(world, item, request, at, 0)
    else:
        request["users"] = [target]
        notify(world, item, [target], at, request)
    activity(item, at, f"Responder requested: {target_name(world, target)}.", "Responders", details=message)


def invite_next(world, item, request, at, start):
    policy = request["snapshot"]
    assigned = covered(world, policy, at, start)
    if not assigned:
        return False
    level, users = assigned
    request["level"] = level + 1
    for user in users:
        if user not in request["users"]:
            request["users"].append(user)
    notify(world, item, users, at, request)
    if level + 1 < len(policy["levels"]):
        schedule(
            world,
            at + policy["levels"][level]["delay"],
            "REQUEST_ESCALATION_DUE",
            {"incident": item["id"], "request": request["id"], "generation": request["generation"]},
            item["number"],
        )
    return True


def target_name(world, target):
    return (world["users"].get(target) or world["policies"][target])["name"]


def update_request(world, item, request, user, response, message, at):
    request.update(updated=at, answer=message)
    if response == "Declined":
        request["declined"].append(user)
        if not request["snapshot"]:
            request["status"] = response
    else:
        request["status"] = response
    activity(
        item,
        at,
        f"{world['users'][user]['name']} {'joined' if response == 'Joined' else 'declined'} the response.",
        "Responders",
        user,
        message,
    )


def find_request(item, request):
    return next((entry for entry in item["responders"] if entry["id"] == request), None)


def eligible_invitee(request, user):
    return request and request["status"] == "Pending" and user in request["users"] and user not in request["declined"]


def event_actor(world, args):
    value = args.get("user")
    return value if isinstance(value, str) and value in world["users"] and world["users"][value]["active"] else None


def cancel_invite(item, request, at, actor):
    request.update(status="Cancelled", updated=at)
    activity(item, at, "Responder notification cancelled.", "Responders", actor)


def support_update(world, service, at):
    sid = service["id"]
    rtcore.cancel_where(world, "SUPPORT_HOURS_START", service=sid)
    if service["mode"] != "support":
        return
    start = next_support(service["support"], at)
    if start is not None:
        schedule(world, start, "SUPPORT_HOURS_START", {"service": sid})


def apply_event(world, name, args, elapsed):
    if not isinstance(args, dict) or any(
        key in args and not isinstance(args[key], str) for key in ("incident", "service", "key", "request")
    ):
        return False, "Invalid event identifiers."
    at = now_at(world, elapsed)
    item = world["incidents"].get(args.get("incident"))
    if name == "MONITOR_TRIGGER":
        return monitor_trigger(world, args, at)
    if name == "MONITOR_RECOVERY":
        aid = world["dedup"].get(args.get("service"), {}).get(args.get("key"))
        if not aid:
            return False, "No matching open alert."
        alert = world["alerts"][aid]
        item = world["incidents"][alert["incident"]]
        resolve_alert(world, alert, at)
        activity(item, at, "Alert resolved through the integration API.", "Integrations")
        maybe_resolve(world, item, at)
        args.update(incident=item["id"], alert=aid)
        return True
    if name == "SHIFT_CHANGED":
        sched = world["schedules"][args["schedule"]]
        sched["on_call"] = current_user(sched, at)
        return True
    if name == "SERVICE_STATE_CHANGED":
        service = world["services"].get(args.get("service"))
        state = args.get("state")
        if not service or state not in ("enabled", "maintenance", "disabled") or state == service["state"]:
            return False, "No service state change."
        service["state"] = state
        return True
    if name == "SUPPORT_HOURS_START":
        service = world["services"][args["service"]]
        if service["mode"] == "support" and service["support"]["raise"]:
            for incident in world["incidents"].values():
                if incident["service"] == service["id"] and incident["status"] == "Triggered":
                    urgency_change(world, incident, "high", at)
        support_update(world, service, at)
        return True
    if name == "NOTE_POSTED":
        actor = event_actor(world, args)
        text = args.get("text")
        if not item or not actor or not can_act(world, actor, item) or len(item["notes"]) >= 2000:
            return False, "Note cannot be added."
        if not isinstance(text, str) or not text.strip() or len(text.encode()) > 7000:
            return False, "Invalid note text."
        add_note_record(world, item, text.strip(), at, actor)
        args["note"] = item["notes"][-1]["id"]
        return True
    if not item or item["status"] not in OPEN:
        return False, "Incident is no longer open."
    actor = event_actor(world, args) if name.startswith(("PEER_", "RESPONDER_")) else None
    if name == "PEER_ACKNOWLEDGES":
        if not actor or not acknowledgement_available(world, item, actor):
            return False, "Incident cannot be acknowledged."
        acknowledge(world, item, at, actor)
        return True
    if name == "PEER_RESOLVES":
        if not actor or not can_act(world, actor, item):
            return False, "Incident cannot be resolved."
        resolve_incident(world, item, at, "manual", actor)
        return True
    if name == "PEER_REASSIGNS":
        kind, target = args.get("kind"), args.get("target")
        route = get_route(world, kind, target, at, item, actor)
        if not actor or not can_act(world, actor, item) or not route:
            return False, "Incident cannot be assigned."
        reassigned(world, item, at, kind, target, route, actor)
        return True
    if name == "RESPONDER_REQUESTED":
        target, message = args.get("target"), args.get("message", "")
        if not actor or not can_act(world, actor, item) or not responder_can_be_added(world, item, target, actor, at):
            return False, "Responder cannot be requested."
        if not isinstance(message, str):
            return False, "Invalid responder message."
        invite(world, item, target, message, at)
        args["request"] = item["responders"][-1]["id"]
        return True
    if name == "RESPONDER_ANSWERED":
        request = find_request(item, args.get("request"))
        response = args.get("response")
        message = args.get("message", "")
        if not actor or not eligible_invitee(request, actor) or response not in ("joined", "declined") or not isinstance(message, str):
            return False, "Responder request is no longer active."
        update_request(world, item, request, actor, response.title(), message, at)
        return True
    if name == "RESPONDER_CANCELLED":
        request = find_request(item, args.get("request"))
        if not actor or not can_act(world, actor, item) or not request or request["status"] != "Pending":
            return False, "Only pending notifications can be cancelled."
        cancel_invite(item, request, at, actor)
        return True
    if name == "ESCALATION_DUE":
        if item["status"] != "Triggered" or item["urgency"] != "high" or item["escalates_at"] != at:
            return False, "No escalation is due."
        item["escalates_at"] = None
        outgoing = get_next_route(world, item, at)
        if not outgoing:
            activity(item, at, "Escalation policy completed. The last responder remains assigned.", "Assignments")
            return True
        route, repeats = outgoing
        assign(world, item, route, at, repeats=repeats, page=False)
        targets = ", ".join(world["users"][uid]["name"] for uid in item["assignees"])
        activity(item, at, f"Escalated to {targets} (Level {item['level']}).", "Assignments")
        derived(
            world, at, "INCIDENT_ESCALATED", item, policy=item["policy"], level=item["level"], assignees=item["assignees"], reason="timeout"
        )
        notify(world, item, item["assignees"], at)
        args.update(policy=item["policy"], level=item["level"], assignees=item["assignees"])
        return True
    if name == "ACK_TIMEOUT":
        if item["status"] != "Acknowledged" or item["ack_at"] != at:
            return False, "No acknowledgement timeout is due."
        label = "Snooze ended. Incident re-triggered." if item["snoozed"] else "Acknowledgement timed out. Incident re-triggered."
        retrigger(world, item, at, label)
        return True
    if name == "AUTO_RESOLVE":
        if item["snoozed"] or item["auto_at"] != at:
            return False, "No automatic resolution is due."
        resolve_incident(world, item, at, "timeout")
        return True
    if name == "NOTIFICATION_DUE":
        person = args["user"]
        if args["purpose"] == "assignment":
            active = item["status"] == "Triggered" and args["generation"] == item["generation"]
        else:
            request = find_request(item, args.get("request"))
            active = eligible_invitee(request, person) and request["generation"] == args["generation"]
        if not active:
            return False, "Notification no longer applies."
        deliver(world, item, person, args["channel"], at, args["purpose"], args["policy"], args["level"])
        return True
    if name == "REQUEST_ESCALATION_DUE":
        request = find_request(item, args.get("request"))
        if not request or request["status"] != "Pending" or request["generation"] != args["generation"]:
            return False, "Responder request is no longer pending."
        return invite_next(world, item, request, at, request["level"])
    return False, "Unknown event."


def advance(world, elapsed):
    rtcore.run(world, elapsed, apply_event)


def terminal_reason(world):
    return None


def add_archive(world, rng, count):
    samples = generators.archive_samples(rng, count)
    for index, (age, record) in enumerate(samples):
        at = world["epoch"] - age
        number = 739400 + index
        record["number"] = number
        schedule(world, at, "MONITOR_TRIGGER", record, number)
        service = world["services"][record["service"]]
        route = get_route(world, "policy", service["policy"], at)
        if not route:
            continue
        duration = min(age - 90, rng.randint(720, 7800) if rng.random() < 0.15 else rng.randint(30, 720))
        if duration > 100 and rng.random() < 0.28:
            repeated = {**record, "severity": rng.choice(generators.SEVERITIES)}
            schedule(world, at + rng.randint(20, min(125, duration - 1)), "MONITOR_TRIGGER", repeated, number)
        assigned = route[2][0]
        if rng.random() < 0.64:
            claim_delay = rng.randint(12, min(150, max(13, duration - 1)))
            schedule(world, at + claim_delay, "PEER_ACKNOWLEDGES", {"incident": f"inc_{number}", "user": assigned}, number)
        remaining = index % 37 == 0 and service["ack_timeout"] is None and service["auto_resolve"] is None and age < 30 * generators.DAY
        if remaining:
            continue
        schedule(world, at + duration, "MONITOR_RECOVERY", {"service": service["id"], "key": record["key"]}, number)


def validate_initial(world, records):
    if not isinstance(records, list) or len(records) > 40:
        raise ValueError("setup.initial must be a list of at most 40 monitor samples")
    seen_numbers, seen_keys = set(), set()
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("Each initial record must be a monitor sample")
        age = record.get("age")
        ack_age = record.get("acknowledged_at")
        number = record.get("number")
        sid = record.get("service")
        key = record.get("key")
        title = record.get("title")
        priority = record.get("priority")
        if type(age) not in (int, float) or not math.isfinite(age) or not 0 <= age <= 86400:
            raise ValueError("Initial monitor age must be between 0 and 86400 product seconds")
        if ack_age is not None and (type(ack_age) not in (int, float) or not math.isfinite(ack_age) or not 0 <= ack_age < age):
            raise ValueError("Acknowledgement age must be less than the sample age")
        if (
            not isinstance(sid, str)
            or sid not in world["services"]
            or world["services"][sid]["state"] != "enabled"
            or not isinstance(key, str)
            or not 0 < len(key) <= 180
            or not isinstance(title, str)
            or not 0 < len(title.strip()) <= 240
            or record.get("severity", "critical") not in generators.SEVERITIES
            or not all(isinstance(record.get(field, ""), str) for field in ("description", "source", "component", "class", "group"))
        ):
            raise ValueError("Initial sample needs an enabled service, title, key and valid severity")
        if priority is not None and (type(priority) is not int or not 1 <= priority <= 5):
            raise ValueError("Initial priority must be between 1 and 5")
        if (sid, key) in seen_keys:
            raise ValueError("Initial samples must use distinct deduplication keys")
        seen_keys.add((sid, key))
        if type(number) is not int or not 1 <= number <= 9999999 or number in seen_numbers or 739400 <= number < 740240:
            raise ValueError("Initial records need distinct incident numbers outside the archive range")
        seen_numbers.add(number)


def setup_overrides(world, setup):
    for key in ("policy_delays", "service_settings", "handoffs"):
        if not isinstance(setup.get(key, {}), dict):
            raise ValueError(f"Nightbell setup.{key} must be an object")
    for ident, delays in setup.get("policy_delays", {}).items():
        policy = world["policies"].get(ident)
        if not policy or not isinstance(delays, list) or len(delays) != len(policy["levels"]):
            raise ValueError("Supply one timeout per rule of an existing policy")
        for level, delay in zip(policy["levels"], delays, strict=True):
            minimum = 60 if len(level["targets"]) == 1 else 180
            if type(delay) not in (int, float) or not math.isfinite(delay) or not minimum <= delay <= 1800:
                raise ValueError(f"Policy rule timeout must be between {minimum} and 1800 seconds")
            level["delay"] = delay
    for ident, overrides in setup.get("service_settings", {}).items():
        service = world["services"].get(ident)
        if (
            not service
            or not isinstance(overrides, dict)
            or set(overrides)
            - {
                "mode",
                "support",
                "ack_timeout",
                "auto_resolve",
                "resolution_form",
                "state",
                "policy",
            }
        ):
            raise ValueError("Invalid service settings override")
        settings = {**service, **overrides}
        if (
            settings["mode"] not in generators.MODES
            or settings["state"] not in ("enabled", "maintenance", "disabled")
            or type(settings["resolution_form"]) is not bool
            or not isinstance(settings["policy"], str)
            or settings["policy"] not in world["policies"]
        ):
            raise ValueError("Unknown service mode, state, resolution form or escalation policy")
        for field in ("ack_timeout", "auto_resolve"):
            value = settings[field]
            if value is not None and (type(value) is not int or not 60 <= value <= 86400):
                raise ValueError("Service timer must be null or between 60 and 86400 seconds")
        try:
            check_support(settings["support"])
        except Refused as exc:
            raise ValueError(exc.message) from exc
        service.update(deepcopy(overrides))
    for ident, delay in setup.get("handoffs", {}).items():
        sched = world["schedules"].get(ident)
        if not sched or type(delay) not in (int, float) or not math.isfinite(delay) or not 0 <= delay <= 300:
            raise ValueError("A handoff needs a schedule id and an episode time between 0 and 300 s")
        primary = sched["layers"][0]
        current = next((shift for shift in primary if shift["start"] <= world["epoch"] < shift["end"]), None)
        boundary = current["end"] if current else next(shift["start"] for shift in primary if shift["start"] >= world["epoch"])
        offset = world["epoch"] + delay - boundary
        for layer in sched["layers"]:
            for shift in layer:
                shift["start"] += offset
                shift["end"] += offset


def create_world(scenario, rng):
    setup = scenario.get("setup", {})
    if not isinstance(setup, dict) or set(setup) - {"initial", "append_initial", "epoch", "policy_delays", "service_settings", "handoffs"}:
        raise ValueError("Unknown Nightbell setup fields")
    params = rtcore.resolve_params(PARAMS, scenario.get("params"))
    if type(params["ambient"]) is not bool or type(params["archive_size"]) is not int:
        raise ValueError("Ambient must be boolean and archive_size must be an integer")
    epoch = setup.get("epoch", generators.EPOCH + rng.randint(-23, 23))
    if type(epoch) is not int or not 1577836800 <= epoch <= 2051222400:
        raise ValueError("Episode epoch must be a UTC timestamp between 2020 and 2035")
    world = generators.directory(rng, epoch, params["primary_delay"])
    world.update(
        epoch=epoch, me=PAGE_USER, incidents={}, alerts={}, dedup={}, next_number=740312, next_alert=90510, next_note=128, next_request=770
    )
    setup_overrides(world, setup)
    merged_runtime = rtcore.init({}, scenario, PARAMS, EVENTS)
    if not 0 < merged_runtime["horizon"] <= 300:
        raise ValueError("Nightbell episodes must last 0–300 seconds")
    rtcore.init(world, {"params": scenario.get("params", {}), "horizon": merged_runtime["horizon"]}, PARAMS, EVENTS)
    world["elapsed"] = -98 * generators.DAY
    initial = setup.get("initial", generators.incidents_before_start(rng, params["primary_delay"]))
    extra_initial = setup.get("append_initial", [])
    if not isinstance(initial, list) or not isinstance(extra_initial, list):
        raise ValueError("Initial samples must be lists")
    initial = [*initial, *extra_initial]
    validate_initial(world, initial)
    world["initial_ids"] = [f"inc_{record['number']}" for record in initial]
    minimum_live_time = epoch - 86400
    for index, sched in enumerate(world["schedules"].values(), 1):
        sched["on_call"] = current_user(sched, minimum_live_time)
        boundaries = sorted(
            {shift[edge] for layer in sched["layers"] for shift in layer for edge in ("start", "end") if shift[edge] > minimum_live_time}
        )
        for boundary in boundaries:
            schedule(world, boundary, "SHIFT_CHANGED", {"schedule": sched["id"]}, index)
    for service in world["services"].values():
        support_update(world, service, epoch - 7 * generators.DAY)
    add_archive(world, rng, int(params["archive_size"]))
    for record in initial:
        at = epoch - record["age"]
        args = {key: value for key, value in record.items() if key not in ("age", "acknowledged_at", "priority")}
        schedule(world, at, "MONITOR_TRIGGER", args, record["number"])
        if record.get("acknowledged_at") is not None:
            route = get_route(world, "policy", world["services"][args["service"]]["policy"], at)
            if not route:
                raise ValueError("Initial acknowledgement has no responder")
            schedule(
                world,
                epoch - record["acknowledged_at"],
                "PEER_ACKNOWLEDGES",
                {"incident": f"inc_{record['number']}", "user": route[2][0]},
                record["number"],
            )
    advance(world, 0)
    if any(incident not in world["incidents"] for incident in world["initial_ids"]):
        raise ValueError("An initial monitor sample could not create the requested incident.")
    initial_priorities = {f"inc_{record['number']}": record.get("priority") for record in initial}
    for item in world["incidents"].values():
        priority = initial_priorities.get(item["id"])
        if item["id"] not in initial_priorities and rng.random() < 0.32:
            priority = rng.choices((1, 2, 3, 4, 5), (2, 5, 16, 28, 18))[0]
        if priority is not None:
            item["priority"] = priority
            at = min(item["created"] + 13, epoch, item["resolved"] or epoch)
            activity(item, at, f"Priority changed to SEV-{priority}.", "Priority Changes", item["assignees"][0])
        if item["status"] == "Resolved" and item["resolved"] - item["created"] >= 80 and rng.random() < 0.22:
            texts = (
                "Regional probes agreed with the monitor reading.",
                "Checked the upstream connection logs before recovery.",
                "Observed normal traffic again after the integration cleared.",
                "Follow-up: compare the next deployment with this alert.",
            )
            at = min(epoch, item["resolved"] + rng.randint(0, 60))
            add_note_record(world, item, rng.choice(texts), at, rng.choice(item["assignees"]))
        item["history"].sort(key=lambda record: record["at"])
    world["log"].clear()
    world["facts"] = merged_runtime["facts"]
    world["triggers"] = merged_runtime["triggers"]
    for queued in merged_runtime["queue"]:
        schedule(world, epoch + queued["at"], queued["type"], queued["args"], origin=queued["origin"])
    if params["ambient"]:
        for delay, kind, args in generators.ambient_timeline(rng):
            schedule(world, epoch + delay, kind, args)
    return world


def checked_text(text, limit, label, required=True):
    need(isinstance(text, str), "invalid_text", f"Enter a valid {label}.")
    text = text.strip()
    need(not required or text, "field_required", f"Enter a {label}.")
    need(len(text.encode("utf-8")) <= limit, "text_too_long", f"The {label} is too long.")
    return text


def get_entity(collection, ident, label):
    need(isinstance(ident, str) and ident in collection, "not_found", f"{label} could not be found.")
    return collection[ident]


def incident_for(world, ident, *, opened=False, actor=PAGE_USER):
    item = get_entity(world["incidents"], ident, "Incident")
    need(can_act(world, actor, item), "permission_denied", "You don't have permission to act on this incident.")
    need(not opened or item["status"] in OPEN, "incident_closed", "This incident has already been resolved.")
    return item


def selected_ids(values, label):
    need(
        isinstance(values, list) and 1 <= len(values) <= 50 and all(isinstance(i, str) for i in values),
        "invalid_selection",
        f"Select one or more {label}.",
    )
    need(len(set(values)) == len(values), "invalid_selection", f"Select each {label} only once.")
    return values


def selected_incidents(world, values, *, opened=False):
    return [incident_for(world, ident, opened=opened) for ident in selected_ids(values, "incidents")]


def checked_priority(value):
    need(value is None or (type(value) is int and 1 <= value <= 5), "invalid_priority", "Choose a priority.")
    return value


def checked_route(world, kind, target, at, item=None, actor=PAGE_USER):
    need(isinstance(target, str) or type(target) is int, "assignee_required", "Choose an assignee.")
    route = get_route(world, kind, target, at, item, actor)
    if kind == "level" and item and item["urgency"] == "low":
        raise Refused("low_urgency", "Low-urgency incidents cannot be assigned to an escalation level.")
    need(route, "cannot_assign", "Incident cannot be assigned.")
    return route


def check_resolution(world, items, args):
    required = any(world["services"][item["service"]]["resolution_form"] for item in items)
    root = args.get("root_cause", "")
    note = args.get("note", "")
    if required or root or note:
        return {"root_cause": checked_text(root, 1200, "root cause", required), "note": checked_text(note, 2000, "resolution note", False)}
    return None


def add_note_record(world, item, text, at, actor=PAGE_USER):
    ident = f"note_{world['next_note']}"
    world["next_note"] += 1
    item["notes"].append({"id": ident, "author": actor, "text": text, "created": at, "updated": at, "deleted": False})
    activity(item, at, f"Note added by {world['users'][actor]['name']}.", "Notes & Communication", actor)


def snooze_until(world, item, mode, value, at):
    if mode == "hours":
        need(
            type(value) in (int, float) and math.isfinite(value) and 1 <= value <= 168,
            "invalid_snooze",
            "Enter a snooze duration from 1 to 168 hours.",
        )
        return at + value * 3600
    if mode == "tomorrow":
        need(clock_time(value), "invalid_snooze", "Enter a time in HH:MM format.")
        return date_at(at).replace(hour=0, minute=0, second=0, microsecond=0).timestamp() + generators.DAY + minutes(value) * 60
    service = world["services"][item["service"]]
    need(
        mode in ("support_start", "support_end") and service["mode"] == "support",
        "no_support_hours",
        "This service does not have support hours.",
    )
    return next_support(service["support"], at, end=mode == "support_end")


def checked_service(world, sid):
    service = get_entity(world["services"], sid, "Service")
    need(visible_service(world, PAGE_USER, service), "permission_denied", "You don't have access to this service.")
    return service


def select_alerts(world, values):
    alerts = [get_entity(world["alerts"], ident, "Alert") for ident in selected_ids(values, "alerts")]
    for alert in alerts:
        incident_for(world, alert["incident"], opened=True)
    return alerts


def refresh_impacted(world, item):
    item["impacted"] = list(dict.fromkeys([item["original_service"]] + [world["alerts"][aid]["service"] for aid in item["alerts"]]))


def raise_if_needed(world, item, at):
    service = world["services"][item["original_service"]]
    mode = service["mode"]
    if mode == "support":
        mode = service["support"]["during" if during_support(service["support"], at) else "outside"]
    if (
        mode == "dynamic"
        and item["urgency"] == "low"
        and any(
            world["alerts"][aid]["status"] == "Triggered" and world["alerts"][aid]["severity"] in ("critical", "error")
            for aid in item["alerts"]
        )
    ):
        urgency_change(world, item, "high", at)


def move(world, alerts, target, at):
    sources = {}
    for alert in alerts:
        source = world["incidents"][alert["incident"]]
        sources[source["id"]] = source
        source["alerts"].remove(alert["id"])
        alert["incident"] = target["id"]
        alert["updated"] = at
        alert["log"].append({"at": at, "text": f"Moved to Incident #{target['number']}."})
        target["alerts"].append(alert["id"])
    refresh_impacted(world, target)
    for incident in sources.values():
        refresh_impacted(world, incident)
        activity(incident, at, f"Alerts moved to Incident #{target['number']}.", "Integrations", PAGE_USER)
    activity(target, at, f"{len(alerts)} alert{'s' if len(alerts) != 1 else ''} moved to this incident.", "Integrations", PAGE_USER)
    raise_if_needed(world, target, at)
    return sources.values()


def responder_can_be_added(world, item, target, actor, at):
    if not isinstance(target, str) or len(item["responders"]) >= 1000:
        return False
    unique = {uid for row in item["responders"] for uid in row["users"]}
    route = get_route(world, "user" if target in world["users"] else "policy", target, at, user=actor)
    return bool(
        route
        and len(unique.union(route[2])) <= 500
        and not any(row["target"] == target and row["status"] in ("Pending", "Joined") for row in item["responders"])
    )


def check_support(support):
    need(
        isinstance(support, dict) and support.keys() == generators.support_hours().keys(),
        "invalid_support_hours",
        "Enter the support-hours schedule.",
    )
    days = support["days"]
    need(
        isinstance(days, list)
        and days
        and all(type(d) is int and 0 <= d <= 6 for d in days)
        and len(set(days)) == len(days)
        and clock_time(support["start"])
        and clock_time(support["end"])
        and support["start"] != support["end"]
        and isinstance(support["zone"], str)
        and support["zone"] in generators.TIME_ZONES
        and support["during"] in generators.MODES[:3]
        and support["outside"] in generators.MODES[:3]
        and type(support["raise"]) is bool,
        "invalid_support_hours",
        "Enter valid days, times and notification modes.",
    )


def apply_incident_command(world, op, args, at):
    items = selected_incidents(
        world, args.get("incidents"), opened=op in ("acknowledge", "resolve", "reassign", "snooze", "merge", "add_responders")
    )
    if op == "acknowledge":
        need(
            all(acknowledgement_available(world, item, PAGE_USER) for item in items),
            "cannot_acknowledge",
            "Select triggered incidents that can be acknowledged.",
        )
        for item in items:
            acknowledge(world, item, at, PAGE_USER)
        return "Incident acknowledged." if len(items) == 1 else "Incidents acknowledged."
    if op == "resolve":
        data = check_resolution(world, items, args)
        for item in items:
            item["resolution_data"] = data
            resolve_incident(world, item, at, "manual", PAGE_USER)
        return "Incidents resolved."
    if op == "reassign":
        kind, target = args.get("kind"), args.get("target")
        routes = [checked_route(world, kind, target, at, item) for item in items]
        for item, route in zip(items, routes, strict=True):
            reassigned(world, item, at, kind, target, route, PAGE_USER)
        return "Incidents reassigned."
    if op == "snooze":
        need(all(item["status"] == "Acknowledged" for item in items), "not_acknowledged", "Only acknowledged incidents can be snoozed.")
        until = [snooze_until(world, item, args.get("mode"), args.get("value"), at) for item in items]
        for item, deadline in zip(items, until, strict=True):
            item["snoozed"] = True
            set_timer(world, item, "ack_at", deadline)
            set_timer(world, item, "auto_at", None)
            activity(item, at, f"Snoozed until {date_at(deadline).strftime('%b %d at %H:%M UTC')}.", "Status Changes", PAGE_USER)
        return "Incidents snoozed."
    if op == "priority":
        priority = checked_priority(args.get("priority"))
        for item in items:
            item["priority"] = priority
            label = "None" if priority is None else f"SEV-{priority}"
            activity(item, at, f"Priority changed to {label}.", "Priority Changes", PAGE_USER)
        return "Priority updated."
    if op == "merge":
        target = incident_for(world, args.get("target"), opened=True)
        sources = [item for item in items if item["id"] != target["id"]]
        need(sources, "invalid_destination", "Select a different open incident to merge into.")
        alerts = [world["alerts"][aid] for item in sources for aid in item["alerts"]]
        need(len(alerts) + len(target["alerts"]) <= 1000, "alert_limit", "An incident can have at most 1,000 alerts.")
        title = checked_text(args.get("title", target["title"]), 240, "title")
        move(world, alerts, target, at)
        target["title"] = title
        for item in sources:
            item["merged_into"] = target["id"]
            resolve_incident(world, item, at, "merged", PAGE_USER)
        activity(target, at, f"Merged {len(sources)} incident{'s' if len(sources) != 1 else ''}.", "Integrations", PAGE_USER)
        return "Incidents merged."
    if op == "add_note":
        value = checked_text(args.get("text"), 7000, "note")
        status = args.get("status")
        need(status in (None, "acknowledged", "resolved"), "invalid_status", "Choose a valid status.")
        need(all(len(item["notes"]) < 2000 for item in items), "note_limit", "An incident can have at most 2,000 notes.")
        if status == "acknowledged":
            need(
                all(acknowledgement_available(world, item, PAGE_USER) for item in items),
                "cannot_acknowledge",
                "Select triggered incidents that can be acknowledged.",
            )
        if status == "resolved":
            need(all(item["status"] in OPEN for item in items), "incident_closed", "This incident has already been resolved.")
            check_resolution(world, items, {})
        for item in items:
            add_note_record(world, item, value, at)
            if status == "acknowledged":
                acknowledge(world, item, at, PAGE_USER)
            if status == "resolved":
                resolve_incident(world, item, at, "manual", PAGE_USER)
        return "Note added."
    if op == "add_responders":
        targets = selected_ids(args.get("targets"), "responders")
        message = checked_text(args.get("message", ""), 1200, "message", False)
        need(
            all(
                len(item["responders"]) + len(targets) <= 1000
                and all(responder_can_be_added(world, item, target, PAGE_USER, at) for target in targets)
                for item in items
            ),
            "invalid_responder",
            "Choose available responders who haven't already been requested.",
        )
        for item in items:
            for target in targets:
                invite(world, item, target, message, at)
        return "Responder requests sent."
    raise Refused("unknown_operation", "Unknown action.")


def apply_single_command(world, op, args, at):
    if op == "answer_request":
        item = get_entity(world["incidents"], args.get("incident"), "Incident")
    else:
        item = incident_for(
            world,
            args.get("incident"),
            opened=op in ("unacknowledge", "urgency", "escalate", "change_service", "renotify", "cancel_request"),
        )
    if op == "unacknowledge":
        need(item["status"] == "Acknowledged", "not_acknowledged", "This incident is not acknowledged.")
        retrigger(world, item, at, "Incident unacknowledged.", PAGE_USER)
        return "Incident unacknowledged."
    if op == "urgency":
        urgency = args.get("urgency")
        need(urgency in ("low", "high"), "invalid_urgency", "Choose High or Low urgency.")
        urgency_change(world, item, urgency, at, PAGE_USER)
        return "Urgency updated."
    if op == "escalate":
        level, user = args.get("level"), args.get("user")
        policy, index, people = checked_route(world, "level", level, at, item)
        need(user in people and user not in item["assignees"], "invalid_escalation", "Choose a different on-call responder.")
        reassigned(world, item, at, "level", level, (policy, index, [user]), PAGE_USER)
        return "Incident escalated."
    if op == "edit_title":
        item["title"] = checked_text(args.get("title"), 240, "title")
        activity(item, at, "Incident title updated.", "Status Changes", PAGE_USER)
        return "Incident updated."
    if op == "edit_effort":
        need(item["status"] == "Resolved", "incident_open", "Resolve the incident before updating actual effort.")
        value = checked_text(args.get("effort"), 32, "duration")
        effort = generators.parse_effort(value)
        need(effort is not None, "invalid_effort", "Enter a duration such as 1d 4h 12m.")
        item["effort"] = effort
        activity(item, at, "Actual response effort updated.", "Status Changes", PAGE_USER)
        return "Incident times updated."
    if op == "change_service":
        service = checked_service(world, args.get("service"))
        need(service["state"] == "enabled", "service_unavailable", "Choose an enabled service.")
        need(service["id"] != item["service"], "same_service", "Choose a different service.")
        policy = service["policy"]
        old_service = world["services"][item["service"]]
        route = checked_route(world, "policy", policy, at) if policy != old_service["policy"] else None
        item["service"] = service["id"]
        team = world["policies"][policy]["team"]
        item["team"] = team
        if team not in item["team_history"]:
            item["team_history"].append(team)
        activity(item, at, f"Main service changed from {old_service['name']} to {service['name']}.", "Assignments", PAGE_USER)
        if route:
            reassigned(world, item, at, "policy", policy, route, PAGE_USER)
        elif item["status"] == "Acknowledged":
            retrigger(world, item, at, "Triggered after main service changed.", PAGE_USER)
        return "Main service changed."
    if op in ("edit_note", "delete_note"):
        note = next(
            (
                item_note
                for item_note in item["notes"]
                if item_note["id"] == args.get("note") and item_note["author"] == PAGE_USER and not item_note["deleted"]
            ),
            None,
        )
        need(note, "cannot_edit_note", "This note is unavailable or belongs to another responder.")
        if op == "edit_note":
            note["text"] = checked_text(args.get("text"), 7000, "note")
        else:
            note["deleted"] = True
        note["updated"] = at
        activity(item, at, "Note edited." if op == "edit_note" else "Note deleted.", "Notes & Communication", PAGE_USER)
        return "Note updated." if op == "edit_note" else "Note deleted."
    if op == "reopen":
        need(item["status"] == "Resolved", "incident_open", "Only resolved incidents can be reopened.")
        kind, target = args.get("kind"), args.get("target")
        need(kind in ("policy", "user"), "assignee_required", "Choose an escalation policy or user.")
        route = checked_route(world, kind, target, at)
        self_assigned = kind == "user" and target == PAGE_USER
        item.update(
            status="Acknowledged" if self_assigned else "Triggered",
            resolved=None,
            reopened=at,
            resolution=None,
            resolution_data=None,
            merged_into=None,
            acknowledged_by=PAGE_USER if self_assigned else None,
        )
        activity(item, at, f"Assigned to {target_name(world, target)} and reopened.", "Assignments", PAGE_USER)
        assign(world, item, route, at, page=not self_assigned)
        if self_assigned:
            timeout = world["services"][item["original_service"]]["ack_timeout"]
            set_timer(world, item, "ack_at", at + timeout if timeout is not None else None)
        else:
            derived(world, at, "INCIDENT_TRIGGERED", item, service=item["service"], urgency=item["urgency"])
        set_auto(world, item, at)
        return "Incident reopened."
    if op in ("answer_request", "renotify", "cancel_request"):
        request = find_request(item, args.get("request"))
        need(request and item["status"] in OPEN, "request_closed", "This responder request is no longer active.")
        if op == "answer_request":
            response = args.get("response")
            need(
                eligible_invitee(request, PAGE_USER) and response in ("joined", "declined"),
                "request_closed",
                "This responder request is no longer active.",
            )
            message = checked_text(args.get("message", ""), 1200, "message", False)
            update_request(world, item, request, PAGE_USER, response.title(), message, at)
            return "Responder request updated."
        if op == "cancel_request":
            need(request["status"] == "Pending", "request_closed", "Only pending notifications can be cancelled.")
            cancel_invite(item, request, at, PAGE_USER)
            return "Notification cancelled."
        message = checked_text(args.get("message", ""), 1200, "message", False)
        need(request["status"] in ("Pending", "Cancelled"), "request_closed", "This responder request has already been answered.")
        request.update(status="Pending", message=message, updated=at, generation=request["generation"] + 1, declined=[])
        people = request["users"]
        notify(world, item, people, at, request)
        activity(item, at, f"Renotified {target_name(world, request['target'])}.", "Responders", PAGE_USER, message)
        return "Responder notified."
    raise Refused("unknown_operation", "Unknown action.")


def apply_other_command(world, op, args, at):
    if op == "resolve_alerts":
        alerts = select_alerts(world, args.get("alerts"))
        need(all(a["status"] == "Triggered" for a in alerts), "alert_closed", "Select triggered alerts to resolve.")
        items = {}
        for alert in alerts:
            resolve_alert(world, alert, at)
            item = world["incidents"][alert["incident"]]
            activity(item, at, "Alert resolved through the website.", "Integrations", PAGE_USER)
            items[item["id"]] = item
        for item in items.values():
            maybe_resolve(world, item, at, PAGE_USER)
        return "Alerts resolved."
    if op == "move_alerts":
        alerts = select_alerts(world, args.get("alerts"))
        sid = alerts[0]["service"]
        if args.get("target") is not None:
            target = incident_for(world, args["target"], opened=True)
            need(all(a["incident"] != target["id"] for a in alerts), "invalid_destination", "Choose another open incident.")
            need(len(alerts) + len(target["alerts"]) <= 1000, "alert_limit", "An incident can have at most 1,000 alerts.")
        else:
            service = world["services"][sid]
            need(service["state"] == "enabled", "service_unavailable", "This service is not enabled.")
            title = checked_text(args.get("title", alerts[0]["summary"]), 240, "title")
            route = checked_route(world, "policy", service["policy"], at)
            severity = max((a["severity"] for a in alerts), key=generators.SEVERITIES.index)
            target = new_incident(world, service, at, title, "", urgency_for(service, severity, at), None, generators.TYPES[0])
            activity(target, at, "Created from moved alerts.", "Integrations", PAGE_USER)
            derived(world, at, "INCIDENT_TRIGGERED", target, service=sid, urgency=target["urgency"])
            assign(world, target, route, at)
            set_auto(world, target, at)
        for source in move(world, alerts, target, at):
            maybe_resolve(world, source, at, PAGE_USER)
        return "Alerts moved."
    if op == "create_incident":
        service = checked_service(world, args.get("service"))
        need(service["state"] == "enabled", "service_unavailable", "Choose an enabled service.")
        title = checked_text(args.get("title"), 240, "title")
        description = checked_text(args.get("description", ""), 2400, "description", False)
        incident_type = args.get("type", generators.TYPES[0])
        need(incident_type in generators.TYPES, "invalid_type", "Choose an incident type.")
        urgency = args.get("urgency") or urgency_for(service, None, at)
        need(urgency in ("high", "low"), "invalid_urgency", "Choose High or Low urgency.")
        priority = checked_priority(args.get("priority"))
        kind, target = args.get("kind"), args.get("target")
        need(kind in ("policy", "user"), "assignee_required", "Choose an escalation policy or user.")
        route = checked_route(world, kind, target, at)
        need(get_route(world, "policy", service["policy"], at), "cannot_assign", "Incident cannot be assigned.")
        item = new_incident(world, service, at, title, description, urgency, priority, incident_type)
        activity(item, at, f"Declared by {world['users'][PAGE_USER]['name']} through the website.", "Status Changes", PAGE_USER)
        derived(world, at, "INCIDENT_TRIGGERED", item, service=item["service"], urgency=item["urgency"])
        assign(world, item, route, at, page=not (kind == "user" and target == PAGE_USER))
        if kind == "user" and target == PAGE_USER:
            acknowledge(world, item, at, PAGE_USER)
        set_auto(world, item, at)
        return f"Incident #{item['number']} created."
    if op == "settings":
        service = checked_service(world, args.get("service"))
        policy = get_entity(world["policies"], args.get("policy"), "Escalation policy")
        need(visible_policy(world, PAGE_USER, policy), "permission_denied", "You don't have access to that policy.")
        mode, acknowledgement, auto = args.get("mode"), args.get("ack_timeout"), args.get("auto_resolve")
        need(mode in generators.MODES, "invalid_mode", "Choose how responders should be notified.")
        need(
            all(v is None or (type(v) is int and v in generators.TIMERS) for v in (acknowledgement, auto)),
            "invalid_timeout",
            "Choose a valid timer duration.",
        )
        support = args.get("support", service["support"])
        check_support(support)
        service.update(policy=policy["id"], mode=mode, ack_timeout=acknowledgement, auto_resolve=auto, support=deepcopy(support))
        support_update(world, service, at)
        return "Changes saved."
    raise Refused("unknown_operation", "Unknown action.")


def apply_command(world, command, elapsed):
    at = now_at(world, elapsed)
    op = command.get("operation")
    try:
        need(isinstance(op, str) and op in COMMANDS, "unknown_operation", "Unknown action.")
        if "incidents" in COMMANDS[op]["args"]:
            message = apply_incident_command(world, op, command, at)
        elif "incident" in COMMANDS[op]["args"]:
            message = apply_single_command(world, op, command, at)
        else:
            message = apply_other_command(world, op, command, at)
    except Refused as refusal:
        return rtcore.command_result(world, elapsed, command, False, refusal.message, refusal.code)
    return rtcore.command_result(world, elapsed, command, True, message)


def project(record, fields):
    return {field: record[field] for field in fields.split()}


def incident_row(item, visible, teams):
    row = project(
        item,
        "id number title type status priority urgency service original_service team assignees policy level "
        "created updated resolved reopened escalates_at ack_at auto_at snoozed resolution merged_into",
    )
    row["impacted"] = [sid for sid in item["impacted"] if sid in visible]
    row["team_history"] = [ident for ident in item["team_history"] if ident in teams]
    row["alert_count"] = len(item["alerts"])
    return row


def current_policy_targets(world, level):
    resolved = dict.fromkeys(
        target["id"] if target["kind"] == "user" else world["schedules"][target["id"]]["on_call"] for target in level["targets"]
    )
    return [user for user in resolved if user and world["users"][user]["active"]]


def schedule_projection(world, sched):
    start = (world["epoch"] // generators.DAY) * generators.DAY - 3 * generators.DAY
    end = start + 14 * generators.DAY
    layers = [[row for row in layer if row["start"] < end and row["end"] > start] for layer in sched["layers"]]
    bounds = sorted({start, end} | {max(start, min(end, row[edge])) for layer in layers for row in layer for edge in ("start", "end")})
    final = []
    for left, right in zip(bounds, bounds[1:], strict=False):
        user = current_user(sched, left)
        if final and user == final[-1]["user"]:
            final[-1]["end"] = right
        else:
            final.append({"start": left, "end": right, "user": user})
    return {**project(sched, "id name team policy on_call"), "start": start, "end": end, "layers": layers, "final": final}


def public_world(world):
    """The visible responder account, with bounded list and audit windows."""
    actor = world["me"]
    at = stamp(world)
    teams = {tid: team for tid, team in world["teams"].items() if user_allowed_team(world, actor, tid)}
    policies = {pid: policy for pid, policy in world["policies"].items() if visible_policy(world, actor, policy)}
    services = {sid: service for sid, service in world["services"].items() if service["policy"] in policies}
    visible_ids = set(services)
    matching = [i for i in world["incidents"].values() if visible_incident(world, actor, i)]
    ordered = sorted(matching, key=lambda item: (item["created"], item["number"]), reverse=True)
    service_stats = {sid: {"triggered": 0, "acknowledged": 0, "last": None, "latest": None} for sid in services}
    counts = {"Triggered": 0, "Acknowledged": 0, "Resolved": 0}
    for item in ordered:
        counts[item["status"]] += 1
        stat = service_stats.get(item["service"])
        if not stat:
            continue
        if stat["last"] is None:
            stat.update(last=item["created"], latest=item["id"])
        if item["status"] in OPEN:
            stat[item["status"].lower()] += 1
    stable_ids = set(world["initial_ids"])
    pinned = [
        i
        for i in ordered
        if i["id"] in stable_ids
        or i["status"] in OPEN
        or i["created"] >= world["epoch"]
        or i["updated"] >= world["epoch"]
        or (i["service"] in service_stats and service_stats[i["service"]]["latest"] == i["id"])
    ]
    pinned_ids = {i["id"] for i in pinned}
    selected = [*pinned, *(i for i in ordered if i["id"] not in pinned_ids)][:125]
    selected.sort(key=lambda item: (item["created"], item["number"]), reverse=True)
    readable_ids = {item["id"] for item in selected}
    notifications_settings = world["users"][actor]
    public = {
        "clock": {"now": at, "elapsed": world["elapsed"], "remaining": max(0, world["horizon"] - world["elapsed"])},
        "me": actor,
        "users": {
            uid: {**project(u, "id name active role email"), "teams": [tid for tid in u["teams"] if tid in teams]}
            for uid, u in world["users"].items()
        },
        "teams": teams,
        "policies": policies,
        "schedules": {sid: schedule_projection(world, sched) for sid, sched in world["schedules"].items() if sched["team"] in teams},
        "services": {
            sid: {
                **project(
                    s, "id name description policy state business channel integration mode support ack_timeout auto_resolve resolution_form"
                ),
                **stat,
                "team": policies[s["policy"]]["team"],
                "uses": [v for v in s["uses"] if v in services],
                "on_call": current_policy_targets(world, policies[s["policy"]]["levels"][0]),
                "latest": stat["latest"] if stat["latest"] in readable_ids else None,
            }
            for sid, s in services.items()
            for stat in [service_stats[sid]]
        },
        "incidents": {item["id"]: incident_row(item, visible_ids, teams) for item in selected},
        "counts": {**counts, "incidents": len(ordered), "alerts": sum(len(item["alerts"]) for item in ordered)},
        "details": {},
        "alerts": {},
        "activity": [],
        "requests": [],
        "notification_rules": {"high": notifications_settings["high"], "low": notifications_settings["low"]},
    }
    # Reserve a bounded payload for reading, independent of the size of the account archive.
    size = len(json.dumps(public, ensure_ascii=True))
    budget = 250_000

    def reserve(value, overhead=2):
        nonlocal size
        cost = len(json.dumps(value, ensure_ascii=True)) + overhead
        if size + cost > budget:
            return False
        size += cost
        return True

    selected.sort(key=lambda item: (item["status"] in OPEN or item["id"] in stable_ids, item["updated"], item["number"]), reverse=True)

    def detail_header(item):
        levels = []
        if item["status"] in OPEN and item["snapshot"] and item["policy"] in policies:
            levels = [
                {"level": index + 1, "users": current_policy_targets(world, level)}
                for index, level in enumerate(item["snapshot"]["levels"])
            ]
        return {
            **project(item, "description effort resolution_data acknowledged_by"),
            "last_policy": item["last_policy"] if item["last_policy"] in policies else None,
            "alerts": [],
            "notes": [],
            "responders": [],
            "history": [],
            "levels": levels,
            "can_act": can_act(world, actor, item),
            "acks": item["acknowledgements"],
        }

    for item in selected:
        ident = item["id"]
        header = detail_header(item)
        if reserve(header, len(ident) + 6):
            public["details"][ident] = header

    def add_audit(item, full):
        ident = item["id"]
        detail = public["details"].get(ident)
        if not detail:
            return
        notes = [project(note, "id author text created updated") for note in item["notes"] if not note["deleted"]]
        requests = [
            project(row, "id target status message answer created updated users level")
            for row in item["responders"]
            if row["target"] in policies or row["target"] in world["users"]
        ][-25:]
        for request in requests:
            underlying = find_request(item, request["id"])
            if item["status"] in OPEN and eligible_invitee(underlying, actor):
                invitation = {**request, "incident": ident}
                if reserve(invitation):
                    public["requests"].append(invitation)
        audit = item["history"] if full else [row for row in item["history"] if row["category"] != "Notifications"]
        for key, samples in (
            ("history", list(reversed(audit[-(36 if full else 3) :]))),
            ("notes", notes[-(25 if full else 2) :]),
            ("responders", requests),
        ):
            for obj in samples:
                if not reserve(obj):
                    break
                detail[key].append(obj)

    def add_alerts(item, full, limit):
        detail = public["details"].get(item["id"])
        if not detail:
            return
        for aid in item["alerts"][:limit]:
            alert = world["alerts"][aid]
            if alert["service"] not in visible_ids or aid in public["alerts"]:
                continue
            entry = {
                **project(
                    alert,
                    "id incident service summary description severity status key source component class "
                    "group integration created updated resolved triggers",
                ),
                "log": list(reversed(alert["log"][-(20 if full else 2) :])),
            }
            if reserve(entry, 2 * len(aid) + 12):
                public["alerts"][aid] = entry
                detail["alerts"].append(aid)

    def live(item):
        return item["status"] in OPEN or item["id"] in stable_ids or item["updated"] >= world["epoch"]

    for item in selected:
        if live(item):
            add_alerts(item, True, 30)
            add_audit(item, True)

    activity_candidates = [
        {**row, "incident": item["id"]}
        for item in selected
        for row in reversed(item["history"][-10:])
        if row["category"] != "Notifications"
    ]
    activity_candidates.sort(key=lambda row: row["at"], reverse=True)
    for row in activity_candidates[:110]:
        if not reserve(row):
            break
        public["activity"].append(row)

    for item in selected:
        if not live(item):
            add_alerts(item, False, 5)
    for item in selected:
        if not live(item):
            add_audit(item, False)
    for item in selected:
        if live(item):
            add_alerts(item, True, 80)
    return public
