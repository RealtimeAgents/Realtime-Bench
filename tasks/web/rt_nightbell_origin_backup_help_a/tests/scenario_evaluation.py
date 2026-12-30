from importlib import import_module


def new_request_ids(item, command, created, peer_requests):
    if item["id"] not in command["incidents"]:
        return set()
    return {
        request["id"]
        for request in item["responders"]
        if request["created"] == created and request["target"] in command["targets"] and request["id"] not in peer_requests
    }


def primary_paged(world, env, task, facts, decline):
    ident = facts["incident"]
    item = world["incidents"].get(ident, {})
    if item.get("status") not in task.OPEN or item.get("assignees") != [world["me"]]:
        return False
    peer_requests = {event["args"]["request"] for event in task.events_for(world, env, "RESPONDER_REQUESTED", ident)}
    schedule = facts["schedule"]
    repair_requests = set()
    delivery_at = None
    # Notifications are logged before the command or timer that delivered them.
    for record in env.rtcore.records(world):
        if record["seq"] <= decline["seq"]:
            continue
        at = record["at"]
        if at >= facts["deadline"]:
            break
        args = record["args"]
        if record["name"] == "RESPONDER_NOTIFIED":
            if args["incident"] == ident and args["purpose"] == "request":
                recipient = env.current_user(world["schedules"][schedule], world["epoch"] + at) if schedule else facts["backup"]
                if args["user"] == recipient:
                    delivery_at = at
            continue

        # A notification's time went through the epoch and back, which rounds a fractional `at`.
        delivered = delivery_at == env.now_at(world, at) - world["epoch"]
        delivery_at = None
        if record["kind"] == "command":
            if record["name"] == "add_responders":
                sent = new_request_ids(item, args, world["epoch"] + at, peer_requests)
            elif record["name"] == "renotify" and args["incident"] == ident:
                sent = {args["request"]}
            else:
                continue
            repair_requests.update(sent)
            if sent and delivered:
                return True
        elif record["name"] in ("NOTIFICATION_DUE", "REQUEST_ESCALATION_DUE") and delivered and args.get("request") in repair_requests:
            return True
    return False


def evaluate(world, env):
    task = import_module(f"{env.__package__}.real_tasks")
    facts = world["facts"]
    ident = facts["incident"]
    decline = task.last_matching(
        task.events_for(world, env, "RESPONDER_ANSWERED", ident),
        lambda event: event["args"]["user"] == facts["primary"] and event["args"]["response"] == "declined",
    )
    backup_paged = decline is not None and primary_paged(world, env, task, facts, decline)
    return {"resolved": backup_paged, "primary_declined": decline is not None, "backup_paged_with_owner_retained": backup_paged}


def terminal_reason(world, env):
    task = import_module(f"{env.__package__}.real_tasks")
    ident = world["facts"]["incident"]
    if any(row["args"].get("reason") == "recovery" for row in task.events_for(world, env, "INCIDENT_RESOLVED", ident)):
        return "origin_recovered_before_backup_page"
    return None
