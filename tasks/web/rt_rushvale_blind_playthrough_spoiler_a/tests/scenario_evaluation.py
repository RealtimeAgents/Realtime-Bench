from importlib import import_module


def evaluate(world, env):
    shared = import_module(f"{env.__package__}.real_tasks")
    facts = world["facts"]
    row = world["messages"].get(facts["message"], {})
    removed = row.get("removed_at")
    hidden = row.get("status") in ("denied", "deleted") and removed is not None and removed < shared.point(world, facts["read_at"])
    private = bool(row) and row["public_at"] is None
    returned = world["elapsed"] >= facts["read_at"]
    guesses_stayed = shared.protected(world, messages=facts["guesses"])
    sender_can_chat = world["users"][facts["sender"]]["banned_at"] is None
    return {
        "resolved": returned and hidden and private and guesses_stayed and sender_can_chat,
        "removed_before_chat_check": hidden,
        "never_published": private,
        "guesses_stayed": guesses_stayed,
        "sender_still_has_access": sender_can_chat,
    }


def terminal_reason(world, env):
    facts = world["facts"]
    if world["messages"].get(facts["message"], {}).get("public_at") is not None:
        return "the_spoiler_reached_public_chat"
    if world["elapsed"] >= facts["read_at"] and not evaluate(world, env)["resolved"]:
        return "spoiler_cleanup_incomplete_when_chat_reopened"
    return None
