"""Rushvale's deterministic room, moderation and raid engine."""

from __future__ import annotations

import copy
import json
import math
import re

from . import generators, rtcore
from .contracts import (
    AGES,
    COMMANDS,
    DELAYS,
    EVENTS,
    FOLLOW_AGES,
    FOLLOWERS,
    MODES,
    PARAMS,
    POLICIES,
    SLOW,
    TERM_SCOPES,
)
from .contracts import STATE_MACHINES as STATE_MACHINES

ENV_ID = "rushvale"
CLOCK_FIELDS = ("clock",)
STALE_MESSAGE = "Chat has changed. Review the current view and try again."

PRIVILEGED = ("broadcaster", "moderator")
ROLES = (*PRIVILEGED, "vip", "viewer")
VIEW_NAMES = ("channel", "mod", "manager", "moderation", "stream", "shield")
EMOTES = (":wave:", ":clap:", ":heart:", ":hype:", ":gg:", ":spark:")
ACTIVE_OUTGOING = ("countdown", "ready")
PEER_OPERATIONS = ("delete_message", "timeout", "ban", "set_mode", "set_shield", "review_message")
PRESET_SWITCHES = ("no_first", "emotes", "subscribers", "clear")
URL = re.compile(r"(?:https?://|www\.)\S+", re.I)
WELCOME = re.compile(r"\b(?:welcome|thanks?|thank you|hello|hey|hi)\b", re.I)

# External event priority is 0. Exposure and expiry run earlier, transfers run later.
EXPIRY = -10
DISCLOSURE = -20
DEPARTURE = 5
TRANSFER = 10


class Refusal(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def require(condition, code, text):
    if not condition:
        raise Refusal(code, text)


def verification_defaults():
    return {
        "email": {"mode": "off", "first": True, "age": None, "follow": None},
        "phone": {"mode": "off", "first": True, "age": None, "follow": None},
        "exemptions": {"subscribers": False, "vips": False, "moderators": False},
    }


def room_defaults():
    return {
        "followers": -1,
        "slow": 0,
        "subscribers": False,
        "emotes": False,
        "delay": 0,
        "block_links": False,
        "automod": 2,
        "verification": verification_defaults(),
        "raid_policy": "all",
        "blocked_terms": ["cheap viewer bundle"],
        "permitted_terms": ["split time", "wall ride"],
    }


def shield_defaults():
    return {
        "no_first": False,
        "emotes": False,
        "subscribers": False,
        "followers": 600,
        "slow": 30,
        "delay": 6,
        "clear": True,
        "verification": None,
        "automod": 4,
    }


def now(world, at=None):
    return world["origin"] + (world["elapsed"] if at is None else at) * world["params"]["time_scale"]


def _schedule(world, absolute, event, args, priority=0, *, after=None):
    scale = world["params"]["time_scale"]
    # Relative timers start on the episode clock to preserve exact ties at fractional seconds.
    # Their absolute timestamps are for display and matching an existing timer.
    moment = (absolute - world["origin"]) / scale if after is None else world["elapsed"] + after / scale
    rtcore.schedule(world, moment, event, args, priority=priority)


def _derived(world, event, args):
    rtcore.note(world, world["elapsed"], event, args)


def _id(value):
    return isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", value) is not None


def _int(value, low, high):
    return type(value) is int and low <= value <= high


def _number(value, low, high):
    return type(value) in (int, float) and math.isfinite(value) and low <= value <= high


def _text(value, high, low=1):
    return isinstance(value, str) and low <= len(value.strip()) <= high and "\x00" not in value


def _choice(value, values):
    return type(value) is int and value in values


def _next(world, prefix):
    world["next_id"] += 1
    return f"{prefix}_{world['next_id']:07x}"


def _object(rows, key):
    if isinstance(key, str):
        return rows.get(key)
    return None


def _actor(world, ident):
    return _object(world["users"], ident)


def _live(world):
    return world["channels"][world["home"]]["live"]


def _audit(world, at, kind, actor=None, *, user=None, message=None, text="", duration=None):
    world["actions"].append(
        {
            "id": _next(world, "act"),
            "at": at,
            "actor": actor,
            "kind": kind,
            "user": user,
            "message": message,
            "text": text,
            "duration": duration,
        }
    )


def _activity(world, at, kind, text, *, user=None, raid=None):
    world["activity"].append({"id": _next(world, "feed"), "at": at, "kind": kind, "text": text, "user": user, "raid": raid})


def _message(world, at, text, *, user=None, ident=None, first=False, risk=0, system=None, raid=None):
    ident = ident or _next(world, "msg")
    row = {
        "id": ident,
        "user": user,
        "text": text,
        "at": at,
        "status": "held",
        "publish_at": None,
        "public_at": None,
        "removed_at": None,
        "removed_by": None,
        "first": first,
        "risk": risk,
        "system": system,
        "raid": raid,
        "in_chat": False,
        "chat_index": None,
    }
    world["messages"][ident] = row
    world["message_ids"].append(ident)
    return row


def _publish(world, row, at, *, note=True):
    row["status"] = "published"
    row["public_at"] = at
    if note:
        _derived(world, "MESSAGE_VISIBLE", {"message": row["id"], "user": row["user"]})


def _show(world, row, at, delay, *, note=True):
    row["in_chat"] = True
    row["chat_index"] = len(world["chat_ids"])
    world["chat_ids"].append(row["id"])
    row["publish_at"] = at + delay
    if delay:
        row["status"] = "pending"
        _schedule(world, row["publish_at"], "MESSAGE_PUBLISH", {"message": row["id"]}, DISCLOSURE, after=delay)
    else:
        _publish(world, row, at, note=note)


def _system(world, at, text, kind, raid=None, *, note=True):
    row = _message(world, at, text, system=kind, raid=raid)
    _show(world, row, at, 0, note=note)


def _effective(world):
    normal = world["settings"]
    effective = {key: normal[key] for key in (*MODES, "verification")}
    effective["no_first"] = False
    if world["shield"]["active"]:
        preset = world["shield"]["preset"]
        for key in ("followers", "slow", "delay", "verification", "automod"):
            if preset[key] is not None:
                effective[key] = preset[key]
        for key in ("no_first", "emotes", "subscribers"):
            if preset[key]:
                effective[key] = True
        effective.update(world["shield_overrides"])
    return effective


def _verified(user, verification, at):
    exemptions = verification["exemptions"]
    if (user["role"] == "vip" and exemptions["vips"]) or (user["sub_tier"] and exemptions["subscribers"]):
        return True
    if user["role"] == "moderator" and exemptions["moderators"]:
        return True
    for kind in ("email", "phone"):
        mode = verification[kind]
        if user[kind] or mode["mode"] == "off":
            continue
        if mode["mode"] == "all":
            return False
        if (
            (mode["first"] and not user["accepted"])
            or (mode["age"] is not None and at - user["created_at"] < mode["age"])
            or (mode["follow"] is not None and (user["follow_at"] is None or at - user["follow_at"] < mode["follow"]))
        ):
            return False
    return True


def _access(user, modes, at, *, text=None):
    require(user["banned_at"] is None, "banned", "You are banned from this channel.")
    require(user["timeout_until"] is None or user["timeout_until"] <= at, "timeout", "You are timed out from this channel.")
    privileged = user["role"] in PRIVILEGED
    if not privileged:
        require(not modes["no_first"] or user["accepted"], "first_chat", "First-time chatters cannot chat while Shield Mode is on.")
        require(
            not modes["subscribers"] or user["sub_tier"] or user["role"] == "vip", "subscribers", "This room is in subscribers-only mode."
        )
        follow = user["follow_at"]
        require(
            modes["followers"] < 0 or (follow is not None and at - follow >= modes["followers"]),
            "followers",
            "This room is in followers-only mode.",
        )
        if text is not None:
            last = user["last_message_at"]
            require(
                not modes["slow"] or user["role"] == "vip" or last is None or at - last >= modes["slow"],
                "slow",
                "You are sending messages too quickly.",
            )
            require(not modes["emotes"] or all(word in EMOTES for word in text.split()), "emotes", "This room is in emote-only mode.")
    if user["role"] != "broadcaster":
        require(_verified(user, modes["verification"], at), "verification", "Verified Accounts Only Chat.")


def _matches(term, text):
    return term.casefold() in text.casefold()


def _outgoing(world):
    return world["raids"].get(world["outgoing"])


def _welcome(world, text, at):
    if not WELCOME.search(text):
        return
    for raid in world["raids"].values():
        if raid["status"] != "arrived" or raid["acknowledged_at"] is not None:
            continue
        name = re.escape(world["channels"][raid["channel"]]["name"])
        if re.search(rf"(?<![\w]){name}(?![\w])", text, re.I):
            raid["acknowledged_at"] = at


def _submit(world, user, text, at, *, risk=0, ident=None, history=False):
    require(_live(world), "offline", "The stream is offline.")
    require(user is not None, "unknown_user", "That user could not be found.")
    require(_text(text, 500), "bad_chat", "Enter a message of up to 500 characters.")
    require(_int(risk, 0, 4), "bad_risk", "The message could not be processed.")
    require(ident is None or (_id(ident) and ident not in world["messages"]), "duplicate_message", "That message already exists.")
    text = text.strip()
    modes = _effective(world)
    _access(user, modes, at, text=text)
    privileged = user["role"] in PRIVILEGED
    if not privileged and world["shield"]["active"]:
        term = next((term for term in world["shield"]["terms"] if _matches(term, text)), None)
        if term is not None:
            _ban(world, user["id"], world["shield"]["modified_by"], at, term=term)
            return None
    if not privileged:
        require(not modes["block_links"] or user["role"] == "vip" or not URL.search(text), "links", "Links are blocked in this channel.")
        require(
            not any(_matches(term, text) for term in world["settings"]["blocked_terms"]),
            "blocked_term",
            "Your message contains a blocked term.",
        )
    first = user["accepted"] == 0
    user["accepted"] += 1
    user["last_message_at"] = at
    user["present"] = True
    row = _message(world, at, text, user=user["id"], ident=ident, first=first, risk=risk)
    allowed_term = any(_matches(term, text) for term in world["settings"]["permitted_terms"])
    if privileged or not modes["automod"] or risk < 5 - modes["automod"] or allowed_term:
        _show(world, row, at, 0 if privileged else modes["delay"], note=not history)
    if privileged:
        _welcome(world, text, at)
    return row


def _remove(world, row, actor, at, *, note=True):
    row["status"] = "deleted"
    row["removed_at"] = at
    row["removed_by"] = actor
    if row["public_at"] is None:
        rtcore.cancel_where(world, "MESSAGE_PUBLISH", message=row["id"])
    if note:
        _derived(
            world,
            "MESSAGE_REMOVED",
            {"message": row["id"], "actor": actor, "user": row["user"], "was_public": row["public_at"] is not None},
        )


def _target(world, ident):
    user = _actor(world, ident)
    require(user is not None, "unknown_user", "That user could not be found.")
    require(user["role"] not in PRIVILEGED, "protected_user", "You cannot moderate that account.")
    return user


def _remove_recent(world, user, actor, at, *, only_last=False):
    for ident in reversed(world["message_ids"]):
        row = world["messages"][ident]
        if row["at"] < world["started_at"] or (row["at"] < at - 60 and not only_last):
            break
        if row["user"] == user and row["status"] in ("held", "pending", "published", "suppressed"):
            _remove(world, row, actor, at)
            if only_last:
                break


def _ban(world, ident, actor, at, *, term=None):
    user = _target(world, ident)
    require(user["banned_at"] is None, "already_banned", "That user is already banned.")
    linked = [
        row
        for row in world["users"].values()
        if row["role"] not in PRIVILEGED and any(user[kind] is not None and user[kind] == row[kind] for kind in ("email", "phone"))
    ]
    group = {row["id"]: row for row in [user, *linked]}
    newly_banned = []
    for row in group.values():
        if row["banned_at"] is not None:
            continue
        row["banned_at"] = at
        row["timeout_until"] = None
        rtcore.cancel_where(world, "TIMEOUT_EXPIRES", user=row["id"])
        _remove_recent(world, row["id"], actor, at)
        title = f"Shield Mode • {term}" if term else ("Linked account" if row["id"] != ident else "")
        _audit(world, at, "ban", actor, user=row["id"], text=title)
        newly_banned.append(row["id"])
    if term:
        for banned in newly_banned:
            world["term_bans"].append({"user": banned, "term": term, "at": at, "actor": actor, "unbanned_at": None})


def _raid_row(world, at, channel, direction, *, ident=None):
    row = {
        "id": ident or _next(world, "raid"),
        "channel": channel,
        "direction": direction,
        "at": at,
        "status": "countdown" if direction == "outgoing" else "arrived",
        "viewers": 0,
        "remaining": 0,
        "depart_at": None,
        "acknowledged_at": None,
        "shoutout_at": None,
        "ready_at": None,
        "send_at": None,
        "closed_at": None,
        "reason": None,
        "participants": [],
        "joined": [],
        "kept": [],
    }
    world["raids"][row["id"]] = row
    return row


def _finish_outgoing(world, row, status, at, reason=None):
    row["status"] = status
    row["closed_at"] = at
    row["reason"] = reason
    for event in ("OUTGOING_SEND", "OUTGOING_READY"):
        rtcore.cancel_where(world, event, raid=row["id"])


def _dispatch(world, row, at):
    home = world["channels"][world["home"]]
    target = world["channels"][row["channel"]]
    if not home["live"] or not target["live"] or not target["accept_raids"]:
        _finish_outgoing(world, row, "failed", at, "The destination is no longer available." if home["live"] else "Your stream ended.")
        return False
    sent = home["viewers"]
    row["viewers"] = row["remaining"] = sent
    target["viewers"] += sent
    home["viewers"] = 0
    # Transferred viewers are no longer at the source when an incoming cohort timer fires.
    for raid in world["raids"].values():
        if raid["status"] == "arrived":
            raid["remaining"] = 0
    _finish_outgoing(world, row, "sent", at)
    _activity(world, at, "raid-out", f"Raided {target['name']} with {sent} viewers.", raid=row["id"])
    _system(world, at, f"Raid to {target['name']} sent with {sent} viewers.", "raid-out", row["id"])
    _derived(world, "RAID_DISPATCHED", {"raid": row["id"], "channel": target["id"], "viewers": sent})
    return True


def _incoming(world, args, at):
    channel = _object(world["channels"], args.get("channel"))
    participants = args.get("participants", [])
    size = args.get("viewers")
    ident = args.get("id")
    patience = args.get("patience", world["params"]["raider_patience"])
    require(_live(world) and channel and channel["id"] != world["home"], "raid_source", "A live room and a raid source are required.")
    require(_int(size, 1, 100000) and _number(patience, 10, 120), "raid_size", "Invalid raid size or interval.")
    require(
        isinstance(participants, list)
        and len(participants) <= size
        and all(_actor(world, user) for user in participants)
        and len(set(participants)) == len(participants),
        "raid_participants",
        "Invalid raid participants.",
    )
    require(ident is None or (_id(ident) and ident not in world["raids"]), "duplicate_raid", "That raid was already recorded.")
    row = _raid_row(world, at, channel["id"], "incoming", ident=ident)
    row["viewers"] = size
    args["id"] = row["id"]
    policy = world["settings"]["raid_policy"]
    paused = world["raid_stop_until"] is not None and world["raid_stop_until"] > at
    if paused or policy == "none" or (policy == "connections" and not channel["relations"]):
        row["status"] = "blocked"
        row["closed_at"] = at
        row["reason"] = "Incoming raids paused" if paused else "Incoming raid settings"
        return
    row["remaining"] = size
    row["participants"] = list(participants)
    row["joined"] = [ident for ident in participants if not world["users"][ident]["present"]]
    row["depart_at"] = at + patience
    for ident in participants:
        world["users"][ident]["present"] = True
    world["channels"][world["home"]]["viewers"] += size
    text = f"{channel['name']} is raiding with a party of {size}!"
    _activity(world, at, "raid-in", text, raid=row["id"])
    _audit(world, at, "raid", text=text)
    if world["params"]["raid_notice"]:
        _system(world, at, text, "raid-in", row["id"])
    _schedule(world, row["depart_at"], "RAIDER_DEPARTURE", {"raid": row["id"]}, DEPARTURE, after=patience)
    _derived(world, "RAID_ARRIVED", {"raid": row["id"], "channel": channel["id"], "viewers": size})


def _depart(world, raid, at):
    modes = _effective(world)
    eligible = []
    if raid["participants"]:
        for person in raid["participants"]:
            try:
                _access(world["users"][person], modes, at)
            except Refusal:
                continue
            eligible.append(person)
        access = len(eligible) / len(raid["participants"])
    else:
        verification = modes["verification"]
        restricted = (
            modes["followers"] >= 0
            or modes["subscribers"]
            or modes["no_first"]
            or any(verification[kind]["mode"] != "off" for kind in ("email", "phone"))
        )
        access = 0.1 if restricted else 1
    if not _live(world):
        access = 0
    welcome = raid["acknowledged_at"] is not None
    shoutout = raid["shoutout_at"] is not None
    ratio = 0.85 if welcome and shoutout else 0.7 if welcome else 0.55 if shoutout else 0.22
    remaining = math.floor(raid["remaining"] * access * ratio)
    if remaining and eligible:
        engaged = [ident for ident in eligible if (world["users"][ident]["last_message_at"] or 0) >= raid["at"]]
        other = [ident for ident in eligible if ident not in engaged]
        retain_count = min(remaining, max(1, math.floor(len(eligible) * ratio)))
        raid["kept"] = (engaged + other)[:retain_count]
    for ident in raid["joined"]:
        another_cohort = any(
            other["id"] != raid["id"] and ((other["status"] == "arrived" and ident in other["participants"]) or ident in other["kept"])
            for other in world["raids"].values()
        )
        if ident not in raid["kept"] and not another_cohort:
            world["users"][ident]["present"] = False
    home = world["channels"][world["home"]]
    home["viewers"] = max(0, home["viewers"] - (raid["remaining"] - remaining))
    raid.update(status="settled", remaining=remaining, closed_at=at)


def _valid_mode(field, value):
    if field in ("subscribers", "emotes", "block_links"):
        return type(value) is bool
    if field == "followers":
        return _choice(value, FOLLOWERS)
    if field == "slow":
        return _int(value, 0, 3600)
    if field == "delay":
        return _choice(value, DELAYS)
    return field == "automod" and _int(value, 0, 4)


def _valid_verification_field(field, value):
    if not isinstance(field, str) or field.count(".") != 1:
        return False
    section, option = field.split(".")
    if section == "exemptions":
        return option in ("subscribers", "vips", "moderators") and type(value) is bool
    if section not in ("email", "phone"):
        return False
    if option == "mode":
        return value in ("off", "all", "some")
    if option == "first":
        return type(value) is bool
    if option in ("age", "follow"):
        return value is None or _choice(value, AGES if option == "age" else FOLLOW_AGES)
    return False


def _valid_verification(data):
    defaults = verification_defaults()
    return (
        isinstance(data, dict)
        and data.keys() == defaults.keys()
        and all(
            isinstance(group, dict)
            and group.keys() == defaults[section].keys()
            and all(_valid_verification_field(f"{section}.{field}", value) for field, value in group.items())
            for section, group in data.items()
        )
    )


def _valid_preset(preset):
    if not isinstance(preset, dict) or preset.keys() != shield_defaults().keys():
        return False
    choices = {"followers": FOLLOWERS[1:], "slow": SLOW[1:], "delay": DELAYS[1:], "automod": range(5)}
    if any(type(preset[field]) is not bool for field in PRESET_SWITCHES):
        return False
    if any(preset[field] is not None and not _choice(preset[field], values) for field, values in choices.items()):
        return False
    return preset["verification"] is None or _valid_verification(preset["verification"])


def _clear(world, at, *, moderators=False):
    world["cleared_at"] = at
    world["clear_index"] = len(world["chat_ids"])
    if moderators:
        world["mod_cleared_at"] = at
        world["mod_clear_index"] = len(world["chat_ids"])


def _presets_set(world, field, value, actor, at):
    shield = world["shield"]
    preset = shield["preset"]
    clear_before = preset["clear"]
    if field == "all":
        require(type(value) is bool, "bad_preset", "Choose a Shield Mode option.")
        defaults = shield_defaults()
        for key in PRESET_SWITCHES:
            preset[key] = value
        for key in ("followers", "slow", "delay"):
            preset[key] = (preset[key] if preset[key] is not None else defaults[key]) if value else None
    elif field == "verification":
        require(type(value) is bool, "bad_preset", "Choose a Shield Mode option.")
        preset[field] = (preset[field] or verification_defaults()) if value else None
    else:
        require(isinstance(field, str) and field in preset, "bad_preset", "Choose a Shield Mode option.")
        draft = {**preset, field: copy.deepcopy(value)}
        require(_valid_preset(draft), "bad_preset", "Choose a valid preset value.")
        preset[field] = draft[field]
    if field in world["shield_overrides"]:
        del world["shield_overrides"][field]
    if field == "all":
        for key in ("followers", "slow", "delay", "emotes", "subscribers"):
            world["shield_overrides"].pop(key, None)
    if shield["active"] and preset["clear"] and not clear_before:
        _clear(world, at)
    shield.update(modified_at=at, modified_by=actor)
    _audit(world, at, "settings", actor, text="Shield Mode preset updated")


def _mode(world, field, value, actor, at):
    require(isinstance(field, str) and field in MODES and _valid_mode(field, value), "bad_mode", "Choose a valid channel mode.")
    changes = world["shield_overrides"] if world["shield"]["active"] and field != "block_links" else world["settings"]
    changes[field] = value
    label = {
        "followers": "Followers-Only Chat",
        "slow": "Slow Mode",
        "subscribers": "Subscribers-Only Chat",
        "emotes": "Emotes-Only Chat",
        "delay": "Non-Mod Chat Delay",
        "block_links": "Block Hyperlinks",
        "automod": "AutoMod",
    }
    if field == "followers":
        duration = {
            0: "0 minutes",
            600: "10 minutes",
            1800: "30 minutes",
            3600: "1 hour",
            86400: "1 day",
            604800: "1 week",
            2592000: "1 month",
            7776000: "3 months",
        }
        name = world["users"][actor]["name"]
        action = "disabled followers-only mode" if value == -1 else f"enabled {duration[value]} followers-only mode"
        _system(world, at, f"{name} {action} for this room.", "mode")
    _audit(world, at, "mode", actor, text=f"{label[field]} updated")


def _verification(world, command, actor, at, *, minimum=False):
    scope = command.get("scope")
    require(scope in ("normal", "shield"), "bad_scope", "Choose a verification setting.")
    shield = world["shield"]
    settings = shield["preset"] if scope == "shield" else world["settings"]
    result = copy.deepcopy(settings["verification"] or verification_defaults())
    if minimum:
        result = verification_defaults()
        result["email"]["mode"] = "some"
    else:
        field, value = command.get("field"), command.get("value")
        require(_valid_verification_field(field, value), "bad_verification", "Choose a valid verification option.")
        kind, option = field.split(".")
        if kind != "exemptions" and option != "mode":
            require(result[kind]["mode"] == "some", "verification_mode", "Select Some chatters to change this option.")
        result[kind][option] = value
    settings["verification"] = result
    if scope == "shield":
        shield.update(modified_by=actor, modified_at=at)
    _audit(world, at, "settings", actor, text="Chatter Account Verification Settings")


def _shield(world, value, actor, at):
    require(type(value) is bool, "bad_shield", "Choose on or off for Shield Mode.")
    shield = world["shield"]
    require(shield["active"] != value, "shield_already", "Shield Mode is already " + ("on." if value else "off."))
    shield.update(active=value, modified_by=actor, modified_at=at)
    world["shield_overrides"] = {}
    if value and shield["preset"]["clear"]:
        _clear(world, at)
    _audit(world, at, "mode", actor, text="Shield Mode " + ("enabled" if value else "disabled"))


def _term(world, command, actor, at):
    scope, term, add = command.get("scope"), command.get("term"), command.get("add")
    require(scope in TERM_SCOPES and _text(term, 80, 2) and type(add) is bool, "bad_term", "Enter a term between 2 and 80 characters.")
    term = term.strip()
    storage = world["shield"]["terms"] if scope == "shield" else world["settings"][scope + "_terms"]
    match = next((item for item in storage if item.casefold() == term.casefold()), None)
    if add:
        require(match is None and len(storage) < 40, "term_exists_or_full", "That term is already listed or the list is full.")
        storage.append(term)
    else:
        require(match is not None, "term_missing", "That term is no longer listed.")
        storage.remove(match)
    if scope == "shield":
        world["shield"].update(modified_by=actor, modified_at=at)
    if scope == "shield" and add and world["shield"]["active"]:
        cutoff = at - world["params"]["shield_lookback"]
        matches = dict.fromkeys(
            world["messages"][ident]["user"]
            for ident in reversed(world["message_ids"])
            if world["messages"][ident]["at"] >= cutoff and _matches(term, world["messages"][ident]["text"])
        )
        for uid in matches:
            user = _actor(world, uid)
            if user and user["role"] not in PRIVILEGED and user["banned_at"] is None:
                _ban(world, uid, actor, at, term=term)
    _audit(world, at, "terms", actor, text=f"{scope.title()} term {'added' if add else 'removed'}: {term}")


def _moderate(world, operation, command, actor, at):
    ident = command.get("user")
    if operation == "delete_message":
        row = _object(world["messages"], command.get("message"))
        require(
            row
            and row["user"] is not None
            and row["status"] in ("published", "pending", "suppressed")
            and row["id"] in world["chat_ids"]
            and row["chat_index"] >= world["mod_clear_index"],
            "message_missing",
            "This message is no longer in chat.",
        )
        _remove(world, row, actor, at)
        _audit(world, at, "delete", actor, user=row["user"], message=row["id"])
        return "Message deleted."

    if operation == "review_message":
        row = _object(world["messages"], command.get("message"))
        allow = command.get("allow")
        require(type(allow) is bool, "bad_review", "Choose Allow or Deny.")
        require(row and row["status"] == "held", "hold_missing", "This AutoMod message has already been reviewed.")
        require(not allow or _live(world), "offline", "The stream is offline.")
        if allow:
            _show(world, row, at, _effective(world)["delay"])
        else:
            row.update(status="denied", removed_at=at, removed_by=actor)
        _audit(world, at, "allow" if allow else "deny", actor, user=row["user"], message=row["id"])
        return "Message allowed." if allow else "Message denied."

    if operation == "mod_comment":
        user = _actor(world, ident)
        text = command.get("text")
        require(user is not None, "unknown_user", "That user could not be found.")
        require(_text(text, 300), "bad_comment", "Enter a comment of up to 300 characters.")
        world["comments"].append({"id": _next(world, "note"), "at": at, "actor": actor, "user": ident, "text": text.strip()})
        return "Comment added."

    user = _target(world, ident)
    if operation == "ban":
        _ban(world, ident, actor, at)
        return f"{user['name']} was banned."
    if operation == "unban":
        entry = next((row for row in reversed(world["term_bans"]) if row["user"] == ident and row["unbanned_at"] is None), None)
        require(entry is not None and user["banned_at"] is not None, "not_term_banned", "That chatter has no active Shield ban.")
        entry["unbanned_at"] = at
        user["banned_at"] = None
        _audit(world, at, "unban", actor, user=ident)
        return f"{user['name']} was unbanned."

    require(user["banned_at"] is None, "already_banned", "That user is banned.")
    if operation == "cancel_timeout":
        require(user["timeout_until"] is not None and user["timeout_until"] > at, "no_timeout", "That user is no longer timed out.")
        user["timeout_until"] = None
        rtcore.cancel_where(world, "TIMEOUT_EXPIRES", user=ident)
        _audit(world, at, "untimeout", actor, user=ident)
        return "Timeout ended."

    seconds, reason = command.get("seconds"), command.get("reason")
    require(_int(seconds, 1, 1209600), "bad_timeout", "Enter a timeout from 1 to 1,209,600 seconds.")
    require(_text(reason, 200, 0), "bad_reason", "Enter a reason of up to 200 characters.")
    until = at + seconds
    user["timeout_until"] = until
    rtcore.cancel_where(world, "TIMEOUT_EXPIRES", user=ident)
    _schedule(world, until, "TIMEOUT_EXPIRES", {"user": ident, "until": until}, EXPIRY, after=seconds)
    _remove_recent(world, ident, actor, at, only_last=seconds == 1)
    _audit(world, at, "timeout", actor, user=ident, duration=seconds, text=reason.strip())
    return f"{user['name']} was timed out."


def _raid_command(world, operation, command, actor, at):
    require(world["users"][actor]["role"] == "broadcaster", "broadcaster_only", "Only the broadcaster can use this action.")
    if operation == "set_raid_policy":
        policy = command.get("policy")
        require(policy in POLICIES, "bad_raid_policy", "Choose an incoming raid setting.")
        world["settings"]["raid_policy"] = policy
        return "Raid settings saved."
    if operation == "stop_raids":
        require(_live(world), "offline", "The stream is offline.")
        require(world["raid_stop_until"] is None, "already_paused", "Incoming raids are already paused.")
        until = at + world["params"]["raid_stop"]
        world["raid_stop_until"] = until
        _schedule(world, until, "RAID_STOP_EXPIRES", {"until": until}, EXPIRY, after=world["params"]["raid_stop"])
        _audit(world, at, "raid", actor, text="Incoming raids paused for one hour")
        return "Incoming raids paused for one hour."

    outgoing = _outgoing(world)
    active = outgoing is not None and outgoing["status"] in ACTIVE_OUTGOING
    if operation == "start_raid":
        require(_live(world), "offline", "The stream is offline.")
        require(not active, "raid_active", "You already have a raid in progress.")
        target = _object(world["channels"], command.get("channel"))
        require(
            target and target["id"] != world["home"] and target["live"] and target["accept_raids"],
            "target_unavailable",
            "This channel is unavailable for raids.",
        )
        require(world["channels"][world["home"]]["viewers"] > 0, "no_viewers", "There are no viewers to raid with.")
        raid = _raid_row(world, at, target["id"], "outgoing")
        raid["ready_at"] = at + world["params"]["raid_ready"]
        raid["send_at"] = at + world["params"]["raid_send"]
        world["outgoing"] = raid["id"]
        _schedule(world, raid["ready_at"], "OUTGOING_READY", {"raid": raid["id"]}, EXPIRY, after=world["params"]["raid_ready"])
        _schedule(world, raid["send_at"], "OUTGOING_SEND", {"raid": raid["id"]}, TRANSFER, after=world["params"]["raid_send"])
        _audit(world, at, "raid", actor, text=f"Raid started to {target['name']}")
        return "Raid started."

    require(active, "raid_missing", "You have no raid in progress.")
    if operation == "cancel_raid":
        _finish_outgoing(world, outgoing, "cancelled", at, "Cancelled by the broadcaster")
        return "Raid cancelled."
    require(outgoing["status"] == "ready", "raid_not_ready", "Wait for viewers to join the raid.")
    target = world["channels"][outgoing["channel"]]
    require(_live(world) and target["live"] and target["accept_raids"], "target_unavailable", "This channel is unavailable for raids.")
    _dispatch(world, outgoing, at)
    return "Raid sent."


def _operate(world, operation, command, actor, at):
    user = _actor(world, actor)
    require(user and user["role"] in PRIVILEGED, "permission", "You do not have permission to use this action.")
    if operation == "chat":
        _submit(world, user, command.get("text"), at)
        return "Message sent."
    if operation == "shoutout":
        target = _object(world["channels"], command.get("channel"))
        require(target and target["id"] != world["home"], "unknown_channel", "That channel could not be found.")
        require(_live(world), "offline", "The stream is offline.")
        for raid in world["raids"].values():
            if raid["status"] == "arrived" and raid["channel"] == target["id"] and raid["shoutout_at"] is None:
                raid["shoutout_at"] = at
        _system(world, at, f"Go check out {target['name']}! They were last streaming {target['category']}.", "shoutout")
        return "Shoutout sent."
    if operation in ("delete_message", "timeout", "cancel_timeout", "ban", "unban", "mod_comment", "review_message"):
        return _moderate(world, operation, command, actor, at)
    if operation == "set_mode":
        _mode(world, command.get("field"), command.get("value"), actor, at)
        return "Channel mode updated."
    if operation in ("set_verification", "verification_minimum"):
        _verification(world, command, actor, at, minimum=operation == "verification_minimum")
        return "Chat verification updated."
    if operation == "set_shield":
        _shield(world, command.get("active"), actor, at)
        return "Shield Mode updated."
    if operation == "set_shield_preset":
        _presets_set(world, command.get("field"), command.get("value"), actor, at)
        return "Shield Mode settings updated."
    if operation == "change_term":
        _term(world, command, actor, at)
        return "Terms updated."
    if operation == "clear_chat":
        _clear(world, at, moderators=True)
        _audit(world, at, "clear", actor, text="Chat cleared")
        return "Chat cleared."
    if operation in ("start_raid", "cancel_raid", "send_raid", "stop_raids", "set_raid_policy"):
        return _raid_command(world, operation, command, actor, at)
    raise Refusal("unknown_action", "That action is not available.")


def apply_command(world, command, elapsed):
    try:
        operation = command.get("operation")
        require(isinstance(operation, str) and operation in COMMANDS, "unknown_action", "That action is not available.")
        require(
            set(command) == {*COMMANDS[operation]["args"], "operation"},
            "bad_fields",
            "Some details for this action are missing or invalid.",
        )
        answer = _operate(world, operation, command, world["operator"], now(world, elapsed))
    except Refusal as refusal:
        return rtcore.command_result(world, elapsed, command, False, str(refusal), refusal.code)
    return rtcore.command_result(world, elapsed, command, True, answer)


def _channel_update(world, args, at):
    channel = _object(world["channels"], args.get("channel"))
    require(channel and channel["id"] != world["home"], "unknown_channel", "That channel could not be found.")
    changes = {field: args[field] for field in ("live", "viewers", "chat_mode", "follow_min", "accept_raids") if field in args}
    for field, value in changes.items():
        valid = {
            "live": type(value) is bool,
            "viewers": _int(value, 0, 1000000),
            "chat_mode": value in ("open", "followers", "subscribers"),
            "follow_min": _choice(value, FOLLOWERS[1:]),
            "accept_raids": type(value) is bool,
        }
        require(valid[field], "bad_channel_update", "Invalid channel update.")
    channel.update(changes)
    if not channel["live"]:
        channel["viewers"] = 0
    raid = _outgoing(world)
    if (
        raid
        and raid["channel"] == channel["id"]
        and raid["status"] in ACTIVE_OUTGOING
        and (not channel["live"] or not channel["accept_raids"])
    ):
        _finish_outgoing(world, raid, "failed", at, f"{channel['name']} is no longer available.")


def _apply_event(world, event, args, episode_at):
    at = now(world, episode_at)
    try:
        if event == "CHAT_POST":
            if "raid" in args:
                raid = _object(world["raids"], args["raid"])
                require(
                    raid
                    and (
                        (raid["status"] == "arrived" and args.get("user") in raid["participants"])
                        or (raid["status"] == "settled" and args.get("user") in raid["kept"])
                    ),
                    "cohort_departed",
                    "This viewer is no longer in the raiding group.",
                )
            row = _submit(world, _actor(world, args.get("user")), args.get("text"), at, risk=args.get("risk", 0), ident=args.get("id"))
            if row:
                args["id"] = row["id"]
                args["status"] = row["status"]
            else:
                args["status"] = "banned"
        elif event == "FOLLOW":
            user = _actor(world, args.get("user"))
            require(user and user["follow_at"] is None and _live(world), "already_followed", "Follow is no longer available.")
            user["follow_at"] = at
            _activity(world, at, "follow", f"{user['name']} followed", user=user["id"])
        elif event == "PEER_MODERATION":
            actor = _actor(world, args.get("actor"))
            command = args.get("command")
            require(
                actor and actor["role"] == "moderator" and actor["present"] and actor["id"] != world["operator"],
                "peer_missing",
                "The other moderator is not active.",
            )
            require(
                isinstance(command, dict) and command.get("operation") in PEER_OPERATIONS,
                "bad_peer_action",
                "That moderation action is not available.",
            )
            _operate(world, command["operation"], command, actor["id"], at)
        elif event == "INCOMING_RAID":
            _incoming(world, args, at)
        elif event == "CHANNEL_UPDATE":
            _channel_update(world, args, at)
        elif event == "STREAM_ENDS":
            require(_live(world), "offline", "The stream is already offline.")
            world["ended_at"] = at
            world["channels"][world["home"]].update(live=False, viewers=0)
            raid = _outgoing(world)
            if raid and raid["status"] in ACTIVE_OUTGOING:
                _finish_outgoing(world, raid, "failed", at, "Your stream ended.")
        elif event == "MESSAGE_PUBLISH":
            row = _object(world["messages"], args.get("message"))
            if not row or row["status"] != "pending":
                return False
            if row["chat_index"] < world["clear_index"]:
                row["status"] = "suppressed"
                return True, "Chat was cleared before this message reached viewers."
            _publish(world, row, at)
        elif event == "TIMEOUT_EXPIRES":
            user = _actor(world, args.get("user"))
            if not user or user["timeout_until"] != args.get("until"):
                return False
            user["timeout_until"] = None
        elif event == "RAID_STOP_EXPIRES":
            if world["raid_stop_until"] != args.get("until"):
                return False
            world["raid_stop_until"] = None
        else:
            raid = _object(world["raids"], args.get("raid"))
            if not raid:
                return False
            if event == "RAIDER_DEPARTURE" and raid["status"] == "arrived":
                _depart(world, raid, at)
            elif event == "OUTGOING_READY" and raid["status"] == "countdown":
                raid["status"] = "ready"
            elif event == "OUTGOING_SEND" and raid["status"] in ACTIVE_OUTGOING:
                return _dispatch(world, raid, at)
            else:
                return False
    except Refusal as refusal:
        return False, str(refusal)
    return True


def advance(world, elapsed):
    rtcore.run(world, elapsed, _apply_event)


def terminal_reason(world):
    return None


def _valid_user(row, origin):
    return (
        isinstance(row, dict)
        and row.keys()
        == {
            "id",
            "name",
            "role",
            "color",
            "created_at",
            "follow_at",
            "sub_tier",
            "sub_since",
            "email",
            "phone",
            "present",
            "accepted",
            "last_message_at",
            "timeout_until",
            "banned_at",
        }
        and _id(row["id"])
        and generators.valid_name(row["name"])
        and row["role"] in ROLES
        and row["color"] in generators.COLORS
        and _number(row["created_at"], 0, origin)
        and (row["follow_at"] is None or _number(row["follow_at"], row["created_at"], origin))
        and _int(row["sub_tier"], 0, 3)
        and (
            (row["sub_tier"] == 0 and row["sub_since"] is None)
            or (row["sub_tier"] > 0 and _number(row["sub_since"], row["created_at"], origin))
        )
        and all(row[key] is None or _id(row[key]) for key in ("email", "phone"))
        and type(row["present"]) is bool
        and _int(row["accepted"], 0, 100000)
        and (row["last_message_at"] is None or (row["accepted"] and _number(row["last_message_at"], row["created_at"], origin)))
        and (row["timeout_until"] is None or _number(row["timeout_until"], max(origin, row["created_at"] + 1), origin + 1209600))
        and (row["banned_at"] is None or _number(row["banned_at"], row["created_at"], origin))
        and (row["banned_at"] is None or row["timeout_until"] is None)
        and (row["role"] not in PRIVILEGED or (row["banned_at"] is None and row["timeout_until"] is None))
    )


def _valid_channel(row):
    return (
        isinstance(row, dict)
        and row.keys()
        == {
            "id",
            "name",
            "title",
            "category",
            "tags",
            "media",
            "relations",
            "live",
            "viewers",
            "chat_mode",
            "follow_min",
            "accept_raids",
        }
        and _id(row["id"])
        and generators.valid_name(row["name"])
        and _text(row["title"], 80)
        and _text(row["category"], 32)
        and isinstance(row["tags"], list)
        and len(row["tags"]) <= 6
        and all(_text(tag, 24) for tag in row["tags"])
        and row["media"] in {profile[0] for profile in generators.CHANNEL_PROFILES}
        and isinstance(row["relations"], list)
        and all(tag in ("friend", "teammate", "followed") for tag in row["relations"])
        and type(row["live"]) is bool
        and _int(row["viewers"], 0, 1000000)
        and (row["live"] or row["viewers"] == 0)
        and row["chat_mode"] in ("open", "followers", "subscribers")
        and _choice(row["follow_min"], FOLLOWERS[1:])
        and type(row["accept_raids"]) is bool
    )


def _valid_terms(value):
    return (
        isinstance(value, list)
        and len(value) <= 40
        and all(_text(term, 80, 2) for term in value)
        and (len(set(term.strip().casefold() for term in value)) == len(value))
    )


def _merge_records(background, additions, validator, limit):
    if not isinstance(additions, list) or not all(validator(row) for row in additions):
        raise ValueError("setup has an invalid record")
    keys = [row["id"] for row in additions]
    if len(keys) != len(set(keys)):
        raise ValueError("setup contains duplicate record ids")
    result = {**background, **{row["id"]: copy.deepcopy(row) for row in additions}}
    # Explicit fixture identities take precedence over background names, with deterministic repair.
    seeded_names = {row["name"].casefold() for row in additions}
    if len(seeded_names) != len(additions):
        raise ValueError("setup contains duplicate record names")
    names = set(seeded_names)
    replacement = 0
    for ident, row in result.items():
        if ident in keys:
            continue
        while row["name"].casefold() in names:
            replacement += 1
            row["name"] = f"{row['name'][:19]}_{replacement}"
        names.add(row["name"].casefold())
    if len(result) > limit:
        raise ValueError(f"setup exceeds {limit} records")
    return result


def _history(world, rng):
    """Replay an open warm history, then seed a short chat from the present broadcast."""
    origin = world["origin"]
    users = list(world["users"].values())
    mods = [row for row in users if row["role"] == "moderator"]
    regulars = [
        row
        for row in users
        if row["present"]
        and row["role"] in ("vip", "viewer")
        and row["banned_at"] is None
        and row["timeout_until"] is None
        and row["created_at"] < origin - 86400
    ]
    if not regulars or not mods:
        return
    regulars = rng.sample(regulars, min(25, len(regulars)))
    favorite = regulars[: max(1, len(regulars) // 3)]
    candidates = [
        row
        for row in users
        if row["role"] == "viewer" and row["created_at"] < origin - 86400 and row["banned_at"] is None and row["timeout_until"] is None
    ]
    opening_start = world["started_at"]
    before = min(origin - 120, opening_start - 60)
    sessions = sorted(before - n * 86400 - rng.randint(800, 13000) for n in rng.sample(range(1, 46), 20))
    for session in sessions:
        eligible = [row for row in regulars if row["created_at"] < session]
        frequent = [row for row in favorite if row["created_at"] < session]
        others = [row for row in candidates if row["created_at"] < session]
        if not eligible:
            continue
        offsets = sorted(rng.sample(range(1, 2600), rng.randint(9, 43)))
        restrictions = {}
        for offset in offsets:
            at = session + offset
            author = rng.choice((frequent or eligible) if rng.random() < 0.73 else (others or eligible))
            if at < restrictions.get(author["id"], 0):
                continue
            row = _message(world, at, rng.choice(generators.CHAT), user=author["id"], first=author["accepted"] == 0)
            author["accepted"] += 1
            if author["last_message_at"] is None or at > author["last_message_at"]:
                author["last_message_at"] = at
            if rng.random() < 0.045:
                mod = rng.choice(mods)
                settled = at + 1
                row["risk"] = 3
                row.update(status="denied", removed_by=mod["id"], removed_at=settled)
                _audit(world, settled, "deny", mod["id"], user=author["id"], message=row["id"], text="AutoMod")
                continue
            _show(world, row, at, 0, note=False)
            if rng.random() < 0.09:
                mod = rng.choice(mods)
                settled = at + 1
                if rng.random() < 0.53:
                    row["text"] = rng.choice(
                        (
                            "please don't read my route notes yet",
                            "wait, I pasted the wrong line",
                            "that came out harsher than I meant",
                            "are we allowed to post answers here?",
                        )
                    )
                    _remove(world, row, mod["id"], settled, note=False)
                    _audit(world, settled, "delete", mod["id"], user=author["id"], message=row["id"])
                else:
                    duration = rng.choice((1, 10, 60, 600))
                    restrictions[author["id"]] = settled + duration
                    if duration == 1:
                        _remove(world, row, mod["id"], settled, note=False)
                    else:
                        for prior in reversed(world["message_ids"]):
                            previous = world["messages"][prior]
                            if previous["at"] < settled - 60:
                                break
                            if previous["user"] == author["id"] and previous["status"] == "published":
                                _remove(world, previous, mod["id"], settled, note=False)
                    text = rng.choice(("Repeated backseating", "Repeated prompts after a warning", "Please give chat a moment"))
                    _audit(world, settled, "timeout", mod["id"], user=author["id"], duration=duration, text=text)
                    if rng.random() < 0.55:
                        world["comments"].append(
                            {"id": _next(world, "note"), "at": settled, "actor": mod["id"], "user": author["id"], "text": text + "."}
                        )
    # Each historical raid was in an earlier session, into an open room; no present viewer count changes.
    for index, at in enumerate(sessions[-12:]):
        destination = rng.choice([row for row in world["channels"].values() if row["id"] != world["home"]])
        inbound = index % 3 != 0
        size = rng.randint(7, 66)
        raid = _raid_row(world, at + 50, destination["id"], "incoming" if inbound else "outgoing")
        raid["viewers"] = size
        if inbound:
            raid.update(
                status="settled",
                remaining=math.floor(size * 0.85),
                depart_at=at + 82,
                closed_at=at + 82,
                acknowledged_at=at + 57,
                shoutout_at=at + 61,
            )
        else:
            raid.update(status="sent", remaining=size, ready_at=at + 60, send_at=at + 125, closed_at=at + 68)
    world["chat_ids"].clear()

    # Historical records need not represent the same subscription or presence at every past date.
    # The recent transcript is short, so the relevant chat lines are on screen at startup.
    count = 8
    earliest = max(opening_start, origin - 50)
    for index, offset in enumerate(sorted(rng.sample(range(1, 40), count))):
        author = rng.choice(favorite if rng.random() < 0.65 else regulars)
        at = earliest + (origin - earliest) * offset / 42
        row = _message(world, at, rng.choice(generators.CHAT), user=author["id"], first=author["accepted"] == 0)
        author["accepted"] += 1
        author["last_message_at"] = at
        _show(world, row, at, 0, note=False)
        if index == 3 and rng.random() < 0.45:
            mod = rng.choice(mods)
            _remove(world, row, mod["id"], at + 0.2, note=False)
            _audit(world, at + 0.2, "delete", mod["id"], user=author["id"], message=row["id"])
    for row in sorted((person for person in users if person["follow_at"] is not None), key=lambda person: person["follow_at"])[-30:]:
        _activity(world, row["follow_at"], "follow", f"{row['name']} followed", user=row["id"])


def _opening_restrictions(world):
    """Provide the prior moderation entry for a restriction already present at launch."""
    operator = world["operator"]
    actor = next((row["id"] for row in world["users"].values() if row["role"] == "moderator" and row["id"] != operator), operator)
    for user in world["users"].values():
        if user["banned_at"] is not None:
            _audit(world, user["banned_at"], "ban", actor, user=user["id"])
        until = user["timeout_until"]
        if until is not None:
            remaining = math.ceil(until - world["origin"])
            age = max(1, math.floor(until - user["created_at"]))
            seconds = max(1, min(max(remaining, world["params"]["timeout_default"]), age))
            _audit(world, until - seconds, "timeout", actor, user=user["id"], duration=seconds)
            _schedule(world, until, "TIMEOUT_EXPIRES", {"user": user["id"], "until": until}, EXPIRY)
    world["actions"].sort(key=lambda row: row["at"])


def create_world(scenario, rng):
    setup = scenario.get("setup", {})
    setup_fields = {
        "origin",
        "users",
        "channels",
        "operator",
        "settings",
        "shield",
        "started_at",
        "launch_view",
        "opening_chat",
        "show_mod_icons",
        "outgoing",
        "raid_pause_left",
    }
    if not isinstance(setup, dict) or not setup.keys() <= setup_fields:
        raise ValueError("unknown room setup field")
    # Vary opening metadata while keeping the epoch within one local broadcast day.
    origin = setup.get("origin", generators.EPOCH + rng.randint(36000, 81000))
    if not _number(origin, generators.EPOCH, 4102444800):
        raise ValueError("origin must be an absolute UTC second")
    home, default_operator, channels, users = generators.roster(rng, origin)
    users = _merge_records(users, setup.get("users", []), lambda row: _valid_user(row, origin), 410)
    channels = _merge_records(channels, setup.get("channels", []), _valid_channel, 20)
    if len({row["media"] for row in channels.values()}) != len(channels):
        # A scenario may override an existing remote channel by supplying its media key.
        for row in setup.get("channels", []):
            aliases = [key for key, old in channels.items() if key != row["id"] and old["media"] == row["media"]]
            if home in aliases:
                raise ValueError("the home media cannot be reassigned")
            for alias in aliases:
                del channels[alias]
        if len({row["media"] for row in channels.values()}) != len(channels):
            raise ValueError("channel footage must be distinct")
    if not _valid_channel(channels[home]) or not channels[home]["live"]:
        raise ValueError("the home channel must begin live")
    operator = setup.get("operator", default_operator)
    if not _object(users, operator) or users[operator]["role"] not in PRIVILEGED:
        raise ValueError("operator must be a broadcaster or moderator")
    launch_view = setup.get("launch_view", "channel")
    if launch_view not in VIEW_NAMES or type(setup.get("show_mod_icons", True)) is not bool:
        raise ValueError("unknown launch preference")
    seeded_settings = setup.get("settings", {})
    if not isinstance(seeded_settings, dict) or not seeded_settings.keys() <= room_defaults().keys():
        raise ValueError("unknown setting")
    settings = {**room_defaults(), **copy.deepcopy(seeded_settings)}
    if (
        any(not _valid_mode(field, settings[field]) for field in MODES)
        or not _valid_verification(settings["verification"])
        or settings["raid_policy"] not in POLICIES
        or not _valid_terms(settings["blocked_terms"])
        or not _valid_terms(settings["permitted_terms"])
    ):
        raise ValueError("invalid room setting")
    seeded_shield = setup.get("shield", {})
    if (
        not isinstance(seeded_shield, dict)
        or not seeded_shield.keys() <= {"preset", "terms", "active"}
        or not isinstance(seeded_shield.get("preset", {}), dict)
        or type(seeded_shield.get("active", False)) is not bool
    ):
        raise ValueError("unknown Shield setting")
    preset = {**shield_defaults(), **copy.deepcopy(seeded_shield.get("preset", {}))}
    terms = copy.deepcopy(seeded_shield.get("terms", []))
    if not _valid_preset(preset) or not _valid_terms(terms):
        raise ValueError("invalid Shield preset")
    started = setup.get("started_at", origin - rng.randint(3100, 9100))
    if not _number(started, 0, origin):
        raise ValueError("invalid stream timestamp")
    resolved = rtcore.resolve_params(PARAMS, scenario.get("params"))
    if any(resolved[key] != entry["default"] for key, entry in PARAMS.items() if entry["class"] == "rule"):
        raise ValueError("fixed parameters cannot be overridden")
    if any(type(resolved[key]) is not bool for key in ("ambient", "raid_notice")):
        raise ValueError("announce and ambient parameters must be Boolean")
    world = {
        "origin": origin,
        "home": home,
        "operator": operator,
        "started_at": started,
        "ended_at": None,
        "launch_view": launch_view,
        "show_mod_icons": setup.get("show_mod_icons", True),
        "next_id": 0,
        "channels": channels,
        "users": users,
        "messages": {},
        "message_ids": [],
        "chat_ids": [],
        "comments": [],
        "actions": [],
        "activity": [],
        "raids": {},
        "outgoing": None,
        "term_bans": [],
        "cleared_at": None,
        "mod_cleared_at": None,
        "clear_index": 0,
        "mod_clear_index": 0,
        "raid_stop_until": None,
        "settings": settings,
        "shield": {
            "active": seeded_shield.get("active", False),
            "preset": preset,
            "terms": terms,
            "modified_by": operator,
            "modified_at": origin - 3600,
        },
        "shield_overrides": {},
    }
    rtcore.init(world, scenario, PARAMS, EVENTS)
    _history(world, rng)
    if world["shield"]["active"] and preset["clear"]:
        _clear(world, origin)
    _opening_restrictions(world)
    transcript = setup.get("opening_chat", [])
    if not isinstance(transcript, list) or len(transcript) > 24:
        raise ValueError("opening_chat must be a list of up to 24 messages")
    for item in transcript:
        if not isinstance(item, dict) or not item.keys() <= {"user", "text", "risk", "id"}:
            raise ValueError("invalid opening_chat entry")
        try:
            _submit(
                world,
                _actor(world, item.get("user")),
                item.get("text"),
                origin,
                ident=item.get("id"),
                risk=item.get("risk", 0),
                history=True,
            )
        except Refusal as exc:
            raise ValueError(f"opening_chat: {exc}") from exc
    pause_left = setup.get("raid_pause_left", 0)
    if not _number(pause_left, 0, resolved["raid_stop"]):
        raise ValueError("invalid remaining raid pause")
    if pause_left:
        world["raid_stop_until"] = origin + pause_left
        _schedule(world, world["raid_stop_until"], "RAID_STOP_EXPIRES", {"until": world["raid_stop_until"]}, EXPIRY, after=pause_left)
    existing = setup.get("outgoing")
    if existing is not None:
        if not isinstance(existing, dict) or existing.keys() != {"channel", "age"}:
            raise ValueError("outgoing setup needs a channel and age")
        destination = _object(channels, existing["channel"])
        age = existing["age"]
        if (
            not destination
            or destination["id"] == home
            or not destination["live"]
            or not destination["accept_raids"]
            or not _number(age, 0, min(origin - started, resolved["raid_send"]))
            or age >= resolved["raid_send"]
            or users[operator]["role"] != "broadcaster"
            or channels[home]["viewers"] < 1
        ):
            raise ValueError("invalid current outgoing raid")
        raid = _raid_row(world, origin - age, destination["id"], "outgoing")
        raid["ready_at"] = raid["at"] + resolved["raid_ready"]
        raid["send_at"] = raid["at"] + resolved["raid_send"]
        world["outgoing"] = raid["id"]
        if raid["ready_at"] <= origin:
            raid["status"] = "ready"
        else:
            _schedule(world, raid["ready_at"], "OUTGOING_READY", {"raid": raid["id"]}, EXPIRY, after=resolved["raid_ready"] - age)
        _schedule(world, raid["send_at"], "OUTGOING_SEND", {"raid": raid["id"]}, TRANSFER, after=resolved["raid_send"] - age)
    if resolved["ambient"]:
        for item in generators.ambient(rng, users, world["horizon"]):
            rtcore.schedule(world, item["at"], item["type"], item["args"], origin=item["id"], priority=1)
    return world


def _left(until, at):
    return None if until is None else max(0, math.ceil(until - at))


def public_world(world):
    at = now(world)
    outgoing = _outgoing(world)
    active = outgoing if outgoing and outgoing["status"] in ACTIVE_OUTGOING else None
    chat = world["chat_ids"][max(world["mod_clear_index"], len(world["chat_ids"]) - 66) :]
    history = world["message_ids"][-180:]
    held = [ident for ident in world["message_ids"] if world["messages"][ident]["status"] == "held"][-30:]
    message_ids = dict.fromkeys((*chat, *held, *history))
    users = {
        key: {k: v for k, v in row.items() if k not in ("email", "phone", "last_message_at", "accepted")}
        for key, row in world["users"].items()
    }
    counts = {}
    for row in world["messages"].values():
        if row["user"]:
            counts.setdefault(row["user"], {"messages": 0, "timeouts": 0, "bans": 0, "comments": 0})["messages"] += 1
    for row in world["actions"]:
        if row["kind"] in ("timeout", "ban"):
            counts.setdefault(row["user"], {"messages": 0, "timeouts": 0, "bans": 0, "comments": 0})[row["kind"] + "s"] += 1
    for row in world["comments"]:
        counts.setdefault(row["user"], {"messages": 0, "timeouts": 0, "bans": 0, "comments": 0})["comments"] += 1
    raid_ids = list(world["raids"])[-38:]
    if world["outgoing"] and world["outgoing"] not in raid_ids:
        raid_ids.append(world["outgoing"])
    projection = {
        "clock": {
            "elapsed": world["elapsed"],
            "now": at,
            "uptime": max(0, math.floor((world["ended_at"] or at) - world["started_at"])),
            "raid_ready_in": _left(active["ready_at"], at) if active else None,
            "raid_send_in": _left(active["send_at"], at) if active else None,
            "raid_stop_in": _left(world["raid_stop_until"], at),
        },
        **{
            key: world[key]
            for key in (
                "home",
                "operator",
                "launch_view",
                "show_mod_icons",
                "started_at",
                "ended_at",
                "cleared_at",
                "mod_cleared_at",
                "raid_stop_until",
                "outgoing",
                "channels",
                "settings",
                "shield",
            )
        },
        "users": users,
        "messages": {
            ident: {key: value for key, value in world["messages"][ident].items() if key not in ("risk", "chat_index")}
            for ident in message_ids
        },
        "chat_ids": chat,
        "held_ids": held,
        "history_ids": list(history),
        "actions": world["actions"][-80:],
        "comments": world["comments"][-65:],
        "activity": world["activity"][-36:],
        "raids": {
            ident: {key: value for key, value in world["raids"][ident].items() if key not in ("participants", "joined", "kept")}
            for ident in raid_ids
        },
        "totals": {
            "users": len(users),
            "present": sum(row["present"] for row in users.values()),
            "actions": len(world["actions"]),
            "messages": len(world["messages"]),
            "raids": len(world["raids"]),
            "per_user": counts,
        },
        "effective": _effective(world),
        "term_bans": world["term_bans"][-50:],
    }
    return _bound_projection(projection)


def _bound_projection(projection):
    # Rare runs with long Unicode chat and several extensive term lists can exceed the normal
    # projection budget. Shed old history first, never exposing more at a different poll cadence.
    def estimate():
        return len(json.dumps({key: value for key, value in projection.items() if key != "clock"}))

    def compact_messages():
        ids = {*projection["chat_ids"], *projection["held_ids"], *projection["history_ids"]}
        projection["messages"] = {ident: row for ident, row in projection["messages"].items() if ident in ids}

    def compact_users(limit):
        needed = {projection["operator"], projection["shield"]["modified_by"]}
        for collection in (
            projection["messages"].values(),
            projection["actions"],
            projection["comments"],
            projection["activity"],
            projection["term_bans"],
        ):
            for row in collection:
                needed.update(row.get(field) for field in ("user", "actor", "removed_by"))
        rows = sorted(
            projection["users"].values(),
            key=lambda row: (
                row["id"] not in needed,
                row["role"] not in PRIVILEGED,
                row["timeout_until"] is None,
                not row["present"],
            ),
        )
        keep_to = max(limit, sum(row["id"] in needed for row in rows))
        keep = {row["id"] for row in rows[:keep_to]}
        projection["users"] = {ident: row for ident, row in projection["users"].items() if ident in keep}
        counts = projection["totals"]["per_user"]
        projection["totals"]["per_user"] = {ident: value for ident, value in counts.items() if ident in keep}

    if estimate() <= 245000:
        return projection
    for field, limit in (("history_ids", 80), ("actions", 40), ("comments", 30), ("activity", 20), ("chat_ids", 35), ("held_ids", 18)):
        projection[field] = projection[field][-limit:]
    compact_messages()
    for field, limit in (
        ("history_ids", 35),
        ("actions", 15),
        ("comments", 14),
        ("term_bans", 20),
        ("history_ids", 12),
        ("chat_ids", 16),
        ("held_ids", 8),
        ("chat_ids", 10),
        ("history_ids", 5),
        ("held_ids", 4),
        ("chat_ids", 7),
    ):
        if estimate() <= 245000:
            break
        projection[field] = projection[field][-limit:]
        if field.endswith("_ids"):
            compact_messages()
    for limit in (250, 180, 120, 80):
        if estimate() <= 245000:
            return projection
        compact_users(limit)
    for field, limit in (
        ("history_ids", 2),
        ("actions", 8),
        ("comments", 6),
        ("term_bans", 10),
        ("held_ids", 2),
        ("chat_ids", 4),
        ("held_ids", 1),
        ("chat_ids", 2),
    ):
        if estimate() <= 245000:
            break
        projection[field] = projection[field][-limit:]
        if field.endswith("_ids"):
            compact_messages()
        compact_users(60)
    return projection
