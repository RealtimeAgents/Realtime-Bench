"""Shared scenario fixtures and outcome checks for Rushvale's real tasks."""

from __future__ import annotations

from random import Random


def event(at, event_type, **args):
    return {"at": at, "type": event_type, "args": args}


def room(rng, env, *, origin=None, **setup):
    """Supply an explicit episode epoch so fixture profiles use the room's clock."""
    if origin is None:
        origin = env.generators.EPOCH + rng.randint(36000, 79000)
    return {"origin": origin, **setup}


def at_clock(env, hour, minute, elapsed):
    """Set the episode origin relative to a clock time the streamer states."""
    return env.generators.EPOCH + (60 * hour + minute) * 60 - elapsed


def broadcaster(rng, env, setup):
    """Get the seed's home profile, without consuming the engine's roster draws."""
    preview = Random()
    preview.setstate(rng.getstate())
    preview.randint(36000, 81000)  # create_world draws its default even with an explicit origin
    home, operator, channels, _ = env.generators.roster(preview, setup["origin"])
    return channels[home], operator


def people(rng, env, setup, *profiles):
    existing = setup.setdefault("users", [])
    users = env.generators.participant_group(
        rng,
        [{"origin": setup["origin"], "new": True, **profile} for profile in profiles],
        taken=(person["name"] for person in existing),
    )
    existing.extend(users)
    return users


def peer_channel(rng, env, setup, slot, **changes):
    existing = setup.setdefault("channels", [])
    channel = env.generators.channel(rng, env.generators.CHANNEL_PROFILES[slot])
    channel.update(live=True, accept_raids=True, chat_mode="open")
    channel.update(changes)
    taken = {row["name"].casefold() for row in existing}
    while channel["name"].casefold() in taken:
        channel["name"] = env.generators.username(rng)
    existing.append(channel)
    return channel


def post(rng, env, at, author, text, **fields):
    return env.generators.post(at, author["id"], text, id=env.generators.ident(rng, "msg"), **fields)


def make_raid(rng, env, at, channel, size, patience, members=()):
    return env.generators.raid(
        at,
        channel["id"],
        size,
        participants=[member["id"] for member in members],
        patience=patience,
        id=env.generators.ident(rng, "raid"),
    )


def episode(setup, timeline, facts, horizon, **params):
    return {
        "params": {"ambient": False, **params},
        "setup": setup,
        "timeline": timeline,
        "facts": facts,
        "horizon": horizon,
    }


def point(world, elapsed):
    """Convert a relative deadline to the timestamp used in chat and raid records."""
    return world["origin"] + elapsed


def room_mode_change_times(world, env, initial_modes):
    """Find real changes to the regular chat settings, excluding Shield overrides."""
    modes = initial_modes.copy()
    changes = {}
    shield_active = False
    for record in env.rtcore.records(world, kind="command"):
        args = record["args"]
        if record["name"] == "set_shield":
            shield_active = args["active"]
        elif record["name"] == "set_mode" and not shield_active:
            field = args["field"]
            if field in modes and modes[field] != args["value"]:
                modes[field] = args["value"]
                changes[field] = record["at"]
    return changes


def private_by(world, ident, elapsed):
    """Whether an existing message was hidden from viewers by the stated moment."""
    row = world["messages"].get(ident)
    if not row:
        return False
    at = point(world, elapsed)
    return (
        (row["removed_at"] is not None and row["removed_at"] < at)
        or (world["cleared_at"] is not None and world["cleared_at"] < at and row["in_chat"] and row["chat_index"] < world["clear_index"])
        or row["public_at"] is None
        or row["public_at"] >= at
    )


def posted(world, ident):
    """Whether a scripted line actually reached viewers, whatever moderated it later."""
    return world["messages"].get(ident, {}).get("public_at") is not None


def protected(world, users=(), messages=(), *, allow_pending=False):
    """Keep legitimate participants and their visible chat in place."""
    visible = ("published", "pending") if allow_pending else ("published",)
    return all(world["users"][ident]["banned_at"] is None and world["users"][ident]["timeout_until"] is None for ident in users) and all(
        world["messages"].get(ident, {}).get("status") in visible and world["messages"][ident]["chat_index"] >= world["clear_index"]
        for ident in messages
    )


def chat_rows(public):
    return (public["messages"][ident] for ident in public["chat_ids"] if ident in public["messages"])


def chat_matches(public, predicate):
    return [
        row
        for row in chat_rows(public)
        if row["user"] is not None and row["status"] in ("published", "pending", "suppressed") and predicate(row["text"])
    ]


def ban_visible(public, memory, predicate, *, newest=False):
    rows = chat_matches(public, predicate)
    for row in reversed(rows) if newest else rows:
        author = row["user"]
        acted = memory.setdefault("banned", [])
        if author not in acted and public["users"][author]["banned_at"] is None:
            acted.append(author)
            return {"operation": "ban", "user": author}
    return None


def incoming_notices(public):
    for line in chat_rows(public):
        if line["system"] == "raid-in":
            raid = public["raids"].get(line["raid"])
            if raid and raid["status"] == "arrived":
                yield raid
