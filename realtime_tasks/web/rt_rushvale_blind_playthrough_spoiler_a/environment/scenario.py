from importlib import import_module

SCENARIO_ID = "blind_playthrough_spoiler_a"
KIND = "task"
LEVEL = {
    "active_delay": False,
    "automod_hold": True,
    "family": "blind_playthrough_spoiler",
    "intentional_repeat": False,
    "level": "A",
    "lookalike_guess": True,
    "message": "I'm doing a blind SuperTuxKart run and won't look at moderated chat again until my break at 2:00:00 on the stream timer. If someone gives away the shortcut after the rail bridge, please take down the reveal before I look and keep it out of public chat. The guesses can stay.",
    "react": 15,
    "static": False,
}
CHAT_CHECK_UPTIME = 2 * 60 * 60


def build(rng, env):
    shared = import_module(f"{env.__package__}.real_tasks")
    at = 0 if LEVEL["static"] else rng.randint(22, 37)
    read_at = at + LEVEL["react"]
    origin = shared.at_clock(env, 20, 58, read_at)
    setup = shared.room(
        rng,
        env,
        origin=origin,
        started_at=origin + read_at - CHAT_CHECK_UPTIME,
        settings={"delay": 6 if LEVEL["active_delay"] or not LEVEL["automod_hold"] else 0},
    )
    moderator, writer, guesser = shared.people(rng, env, setup, {"role": "moderator"}, {}, {})
    setup["operator"] = moderator["id"]
    spoiler = shared.post(
        rng,
        env,
        at,
        writer,
        "After the rail bridge, cut across the inside grass and you'll come out right at the rock pass. I cut the bend that way on my first lap. Scared the shit out of me. Oops, is this a blind run?",
        risk=3 if LEVEL["automod_hold"] else 0,
    )
    timeline = [spoiler]
    safe = []
    if LEVEL["lookalike_guess"]:
        guess = shared.post(
            rng,
            env,
            max(0, at - 2),
            guesser,
            "I wonder if sticking to the dirt after the rail bridge is faster. Just guessing from the minimap.",
        )
        timeline.insert(0, guess)
        safe.append(guess["args"]["id"])
    home, broadcaster = shared.broadcaster(rng, env, setup)
    home["title"] = "SuperTuxKart | first look at the course"
    setup["channels"] = [home]
    timeline.append(env.generators.post(read_at, broadcaster, "Opening moderated chat again now."))
    facts = {"message": spoiler["args"]["id"], "sender": writer["id"], "read_at": read_at, "guesses": safe}
    return shared.episode(setup, timeline, facts, read_at + 3)
