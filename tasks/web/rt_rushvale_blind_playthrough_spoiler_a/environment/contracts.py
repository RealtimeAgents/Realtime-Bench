"""Machine-readable operation, event and state contracts."""

FOLLOWERS = (-1, 0, 600, 1800, 3600, 86400, 604800, 2592000, 7776000)
SLOW = (0, 3, 5, 10, 20, 30, 60, 120)
DELAYS = (0, 2, 4, 6)
AGES = (3600, 86400, 172800, 259200, 604800, 1209600, 2592000, 7776000, 15552000)
FOLLOW_AGES = (600, 1800, 3600, 21600, 86400, 259200, 604800, 2592000, 7776000)
POLICIES = ("all", "connections", "none")
MODES = ("followers", "slow", "subscribers", "emotes", "delay", "block_links", "automod")
TERM_SCOPES = ("blocked", "permitted", "shield")

PARAMS = {
    "time_scale": {"default": 1, "unit": "product s per es", "class": "rule", "doc": "Real time."},
    "timeout_default": {"default": 600, "unit": "s", "class": "rule", "doc": "Moderation clock duration."},
    "raid_stop": {"default": 3600, "unit": "s", "class": "rule", "doc": "Stop Raids pause."},
    "shield_lookback": {"default": 120, "unit": "s", "class": "rule", "doc": "Recent Shield phrase match."},
    "raid_ready": {"default": 10, "min": 5, "max": 20, "unit": "s", "class": "scenario", "doc": "Raid Now opt-in delay."},
    "raid_send": {"default": 75, "min": 30, "max": 120, "unit": "s", "class": "scenario", "doc": "Automatic raid deadline."},
    "raider_patience": {"default": 32, "min": 10, "max": 120, "unit": "s", "class": "scenario", "doc": "Cohort stay decision."},
    "ambient": {"default": True, "choices": [True, False], "unit": "boolean", "class": "scenario", "doc": "Seeded chat and follows."},
    "raid_notice": {
        "default": True,
        "choices": [True, False],
        "unit": "boolean",
        "class": "scenario",
        "doc": "Show admitted raid in chat.",
    },
}


def command(args, ui, cost, doc):
    return {"args": args, "ui": ui, "ui_actions": cost, "doc": doc}


COMMANDS = {
    "chat": command({"text": "trimmed message"}, "Send a message > Chat", 3, "Post chat and acknowledge named incoming raids."),
    "shoutout": command({"channel": "channel id"}, "Send a message: /shoutout channel > Chat", 3, "Shout out another channel in chat."),
    "delete_message": command({"message": "chat message id"}, "Chat > visible trash icon", 1, "Delete one live or delayed line."),
    "timeout": command(
        {"user": "user id", "seconds": "integer 1–1209600", "reason": "string"}, "Chat > visible clock", 1, "Apply a channel timeout."
    ),
    "cancel_timeout": command({"user": "user id"}, "Mod View chat username > timeout clock", 2, "End an active timeout."),
    "ban": command({"user": "user id"}, "Chat > visible no-entry icon", 1, "Ban a user and linked accounts."),
    "unban": command({"user": "user id"}, "Shield Mode > Review > Unban", 2, "Lift an active Shield term ban."),
    "mod_comment": command(
        {"user": "user id", "text": "moderator note"}, "Chat > user name > Mod Comments > Comment > Add", 5, "Add an internal channel note."
    ),
    "review_message": command(
        {"message": "held message id", "allow": "boolean"}, "Mod View > AutoMod Queue > Allow/Deny", 1, "Resolve a held message."
    ),
    "set_mode": command(
        {"field": "room mode name", "value": "mode option"},
        "Mod View > Channel Actions > toggle",
        1,
        "Changes a channel restriction; other paths depend on field.",
    ),
    "set_verification": command(
        {"scope": "normal or shield", "field": "email/phone mode, condition or exemption", "value": "selected option"},
        "Moderation > Chat Verification > radio",
        2,
        "Change a verification rule.",
    ),
    "verification_minimum": command(
        {"scope": "normal or shield"},
        "Moderation > Chat Verification > Set All to Rushvale minimum recommendation",
        2,
        "Apply recommended verification.",
    ),
    "set_shield": command(
        {"active": "boolean"}, "Click Shield icon below Send a message", 1, "Activate the saved preset or restore normal chat."
    ),
    "set_shield_preset": command(
        {"field": "preset field", "value": "selected option"},
        "Shield Mode > Channel Modes control",
        1,
        "Edit the reusable Shield preset.",
    ),
    "change_term": command(
        {"scope": "blocked, permitted or shield", "term": "text", "add": "boolean"},
        "Mod View > term list in Channel Actions > Remove",
        2,
        "Edit channel or Shield phrases.",
    ),
    "clear_chat": command({}, "Cog > Tasks > Clear Chat", 2, "Clear the chat display."),
    "set_raid_policy": command(
        {"policy": "all, connections or none"},
        "Stream settings > radio > Save",
        2,
        "Save incoming raid policy.",
    ),
    "stop_raids": command({}, "Stream Manager > Stop Raids", 1, "Pause incoming raids for an hour."),
    "start_raid": command(
        {"channel": "channel id"}, "Send a message: /raid channel > Chat", 3, "Stage a raid countdown; also in Stream Manager."
    ),
    "cancel_raid": command({}, "Outgoing raid > Cancel", 1, "Cancel a pending outbound raid."),
    "send_raid": command({}, "Outgoing raid > Raid Now", 1, "Dispatch an eligible raid once ready."),
}


def event(source, args, requires, doc):
    return {"source": source, "args": args, "requires": requires, "doc": doc}


EVENTS = {
    "CHAT_POST": event(
        "timeline",
        {
            "user": "id",
            "text": "message",
            "risk": "optional AutoMod score 0–4",
            "id": "optional message id",
            "raid": "optional raid id when posting as a member of that cohort",
        },
        "Live room and sender allowed",
        "Post, delay or hold an attempted message.",
    ),
    "FOLLOW": event("timeline", {"user": "id"}, "Existing account not following", "Follow and add feed activity."),
    "PEER_MODERATION": event(
        "timeline",
        {"actor": "present mod id", "command": "delete_message, timeout, ban, set_mode, set_shield, or review_message"},
        "Actor and action permitted",
        "A fellow moderator performs an action.",
    ),
    "INCOMING_RAID": event(
        "timeline",
        {
            "channel": "id",
            "viewers": "positive int",
            "participants": "optional list of user ids",
            "patience": "optional seconds 10–120",
            "id": "optional raid id",
        },
        "Source room live and source channel known",
        "Admit or block a valid incoming raid.",
    ),
    "CHANNEL_UPDATE": event(
        "timeline",
        {
            "channel": "id",
            "live": "optional boolean",
            "viewers": "optional nonnegative int",
            "chat_mode": "optional open, followers, subscribers",
            "follow_min": "optional seconds",
            "accept_raids": "optional boolean",
        },
        "Existing remote channel",
        "Quiet destination update.",
    ),
    "STREAM_ENDS": event("timeline", {}, "Home is live", "Broadcast ends externally."),
    "MESSAGE_PUBLISH": event("internal", {"message": "id"}, "Pending message", "Release the delayed line."),
    "TIMEOUT_EXPIRES": event("internal", {"user": "id", "until": "absolute second"}, "Timer matches", "Lift an expired restriction."),
    "RAIDER_DEPARTURE": event("internal", {"raid": "id"}, "Cohort is admitted", "Adjust audience to the retained cohort."),
    "RAID_STOP_EXPIRES": event("internal", {"until": "absolute second"}, "Pause matches", "Re-enable the saved raid policy."),
    "OUTGOING_READY": event("internal", {"raid": "id"}, "Raid is counting down", "Raid Now becomes available."),
    "OUTGOING_SEND": event("internal", {"raid": "id"}, "Raid is pending", "Attempt automatic delivery."),
    "MESSAGE_VISIBLE": event("derived", {"message": "id", "user": "id or null"}, "First disclosure", "Viewers can see this message."),
    "MESSAGE_REMOVED": event(
        "derived", {"message": "id", "user": "id", "actor": "id", "was_public": "boolean"}, "Was removable", "Moderation removed the line."
    ),
    "RAID_ARRIVED": event(
        "derived", {"raid": "id", "channel": "id", "viewers": "int"}, "Incoming raid admitted", "Cohort joined the room."
    ),
    "RAID_DISPATCHED": event(
        "derived", {"raid": "id", "channel": "id", "viewers": "int"}, "Outgoing raid delivered", "Cohort transferred."
    ),
}


def machine(states, *rows):
    return {"states": states, "transitions": [{"from": before, "to": after, "cause": cause} for before, after, cause in rows]}


STATE_MACHINES = {
    "message": machine(
        ["New", "Held", "Pending", "Published", "Denied", "Deleted", "Suppressed"],
        ("New", "Held", "CHAT_POST"),
        ("New", "Pending", "CHAT_POST"),
        ("New", "Published", "CHAT_POST"),
        ("New", "Published", "chat"),
        ("New", "Published", "shoutout"),
        ("Held", "Pending", "review_message"),
        ("Held", "Published", "review_message"),
        ("Held", "Denied", "review_message"),
        ("Pending", "Published", "MESSAGE_PUBLISH"),
        ("Pending", "Suppressed", "MESSAGE_PUBLISH"),
        *(
            (state, "Deleted", cause)
            for state in ("Pending", "Published", "Suppressed")
            for cause in ("delete_message", "timeout", "ban", "PEER_MODERATION", "change_term")
        ),
        ("Held", "Deleted", "ban"),
        ("Held", "Deleted", "timeout"),
        ("Held", "Deleted", "PEER_MODERATION"),
        ("Held", "Deleted", "change_term"),
    ),
    "chatter": machine(
        ["Eligible", "Timed out", "Banned"],
        ("Eligible", "Timed out", "timeout"),
        ("Timed out", "Eligible", "cancel_timeout"),
        ("Timed out", "Eligible", "TIMEOUT_EXPIRES"),
        *(
            (state, "Banned", cause)
            for state in ("Eligible", "Timed out")
            for cause in ("ban", "PEER_MODERATION", "change_term", "CHAT_POST")
        ),
        ("Eligible", "Timed out", "PEER_MODERATION"),
        ("Banned", "Eligible", "unban"),
    ),
    "shield": machine(
        ["Off", "Active"],
        ("Off", "Active", "set_shield"),
        ("Active", "Off", "set_shield"),
        ("Off", "Active", "PEER_MODERATION"),
        ("Active", "Off", "PEER_MODERATION"),
    ),
    "raid_pause": machine(["Open", "Paused"], ("Open", "Paused", "stop_raids"), ("Paused", "Open", "RAID_STOP_EXPIRES")),
    "outgoing_raid": machine(
        ["New", "Countdown", "Ready", "Sent", "Cancelled", "Failed"],
        ("New", "Countdown", "start_raid"),
        ("Countdown", "Ready", "OUTGOING_READY"),
        ("Ready", "Sent", "send_raid"),
        ("Ready", "Sent", "OUTGOING_SEND"),
        *(
            (state, result, cause)
            for state in ("Countdown", "Ready")
            for result, cause in (
                ("Cancelled", "cancel_raid"),
                ("Failed", "CHANNEL_UPDATE"),
                ("Failed", "STREAM_ENDS"),
                ("Failed", "OUTGOING_SEND"),
            )
        ),
    ),
    "incoming_raid": machine(
        ["New", "Arrived", "Blocked", "Settled"],
        ("New", "Arrived", "INCOMING_RAID"),
        ("New", "Blocked", "INCOMING_RAID"),
        ("Arrived", "Settled", "RAIDER_DEPARTURE"),
    ),
    "stream": machine(["Live", "Offline"], ("Live", "Offline", "STREAM_ENDS")),
}
