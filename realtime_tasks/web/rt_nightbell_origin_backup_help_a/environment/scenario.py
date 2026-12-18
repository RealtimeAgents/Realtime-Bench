"""The first specialist declines; the owner can bring in the nominated backup."""

from copy import copy
from importlib import import_module

SCENARIO_ID = "origin_backup_help_a"
KIND = "task"
LEVEL = {
    "backup_policy": True,
    "backup_window": 118,
    "cancelled_request": False,
    "existing_request": False,
    "family": "origin_backup_help",
    "level": "A",
    "pending_backup_policy": True,
    "pending_primary_request": True,
    "request": "I\u2019m still on the Media Origin outage. If Samir Farah declines the repair request, page the Traffic Engineering primary on call for help with the origin repair while the outage is still live. Keep me assigned.",
    "secondary_request": True,
    "static": False,
}


def align_backup_rotation(rng, env, outgoing):
    # Build against the part of the seeded network rotation where Mika hands over to Pia.
    for _ in range(64):
        preview = copy(rng)
        epoch = env.generators.EPOCH + preview.randint(-23, 23)
        directory = env.generators.directory(preview, epoch, 180)
        if env.current_user(directory["schedules"]["sch_network"], epoch) == outgoing:
            return
        rng.random()
    raise ValueError("Could not seed the outgoing Traffic Engineering shift.")


def build(rng, env):
    task = import_module(f"{env.__package__}.real_tasks")
    service = "svc_images"
    target = task.monitor(rng, env, service, (752700, 752799), "origin connections failing")
    ident = task.incident(target)
    primary, backup = "usr_farah", "usr_ellis"
    ready = 0 if LEVEL["static"] else rng.randint(132, 155)
    deadline = ready + LEVEL["backup_window"]
    age = rng.randint(70, 105)
    target = dict(target, age=age, acknowledged_at=age - 15)
    message = "Can you help repair the origin network connection?"
    schedule = None
    setup = {"initial": [target], "service_settings": {service: {"mode": "high"}}}
    if LEVEL["backup_policy"]:
        schedule = "sch_network"
        setup["handoffs"] = {schedule: 0 if LEVEL["static"] else 34}
        message += " The Traffic Engineering primary also has access to the routing console."
    repair_invite = task.timeline(
        "repair-invitation",
        0,
        "RESPONDER_REQUESTED",
        incident=ident,
        user="usr_arden",
        target=primary,
        message=message,
    )
    events = [task.recover("origin-monitor-recovers", deadline, target)]
    if LEVEL["secondary_request"]:
        events.append(
            task.timeline(
                "impact-invitation",
                0,
                "RESPONDER_REQUESTED",
                incident=ident,
                user="usr_arden",
                target="usr_linden",
                message="Can you check which regions still see failures?",
            )
        )
    policy_invite = task.timeline(
        "traffic-engineering-triage-invitation",
        0,
        "RESPONDER_REQUESTED",
        incident=ident,
        user="usr_arden",
        target="ep_network",
        message="Can you see whether the origin route is still dropping connections?",
    )
    current_primary = "usr_dorr" if schedule else backup
    if LEVEL["pending_primary_request"]:
        events.append(
            task.timeline(
                "traffic-primary-triage-invitation",
                0 if LEVEL["static"] else ready - 45,
                "RESPONDER_REQUESTED",
                incident=ident,
                user="usr_arden",
                target=current_primary,
                message="Can you find the last successful probe from the origin network? I’m filling in the triage timeline.",
            )
        )
    triggers = [
        {
            "id": "specialist-declines",
            "when": {"name": "RESPONDER_REQUESTED", "match": {"incident": ident, "target": primary}},
            "after": ready,
            "do": {
                "type": "RESPONDER_ANSWERED",
                "args": {
                    "incident": ident,
                    "request": "$request",
                    "user": primary,
                    "response": "declined",
                    "message": "I can't take the repair.",
                },
            },
        }
    ]
    open_with_direct_invite = LEVEL["static"] and LEVEL["pending_primary_request"]
    if LEVEL["pending_backup_policy"]:
        if open_with_direct_invite:
            # Both triage requests precede Samir's answer even when all appear on the opening view.
            triggers.append(
                {
                    "id": "policy-invitation-after-direct-invitation",
                    "when": {"name": "RESPONDER_REQUESTED", "match": {"incident": ident, "target": current_primary}},
                    "after": 0,
                    "do": {"type": policy_invite["type"], "args": policy_invite["args"]},
                }
            )
        else:
            events.append(policy_invite)
    if LEVEL["static"] and schedule and LEVEL["pending_backup_policy"]:
        # The rotation is already in effect on the opening view. The primary passed on
        # the general triage invite, so that policy request is pending without reminders to them.
        triggers.append(
            {
                "id": "traffic-primary-declines-general-triage",
                "when": {"name": "RESPONDER_REQUESTED", "match": {"incident": ident, "target": "ep_network"}},
                "after": 0,
                "do": {
                    "type": "RESPONDER_ANSWERED",
                    "args": {
                        "incident": ident,
                        "request": "$request",
                        "user": "usr_dorr",
                        "response": "declined",
                        "message": "I can check the routing console if the repair needs it. I’m tied up for general triage.",
                    },
                },
            }
        )
        triggers.append(
            {
                "id": "repair-invitation-after-triage",
                "when": {"name": "RESPONDER_ANSWERED", "match": {"incident": ident, "user": "usr_dorr", "response": "declined"}},
                "after": 0,
                "do": {"type": repair_invite["type"], "args": repair_invite["args"]},
            }
        )
    elif open_with_direct_invite:
        earlier_target = "ep_network" if LEVEL["pending_backup_policy"] else current_primary
        triggers.append(
            {
                "id": "repair-invitation-after-primary-triage",
                "when": {"name": "RESPONDER_REQUESTED", "match": {"incident": ident, "target": earlier_target}},
                "after": 0,
                "do": {"type": repair_invite["type"], "args": repair_invite["args"]},
            }
        )
    else:
        events.append(repair_invite)
    scenario = task.seed_case(
        rng,
        setup,
        events,
        {"incident": ident, "primary": primary, "backup": backup, "schedule": schedule, "ready": ready, "deadline": deadline},
        triggers=triggers,
    )
    if schedule:
        align_backup_rotation(rng, env, backup)
    return scenario
