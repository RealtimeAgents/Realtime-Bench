"""Seeded room, channel and participant generation for Rushvale.

Scenario builders can use user() to get a complete custom participant record, and post()
or raid() to construct timeline entries. Times on those entries are episode seconds.
"""

from __future__ import annotations

import re

EPOCH = 1788739200
DAY = 86400
COLORS = ("mint", "lilac", "rose", "sky", "gold", "coral")
STEMS = (
    "Alder",
    "Anise",
    "Apricot",
    "Ash",
    "Aspen",
    "Aster",
    "Basil",
    "Birch",
    "Bramble",
    "Brook",
    "Cedar",
    "Chive",
    "Cinder",
    "Clover",
    "Cloud",
    "Copper",
    "Cricket",
    "Dew",
    "Drift",
    "Elm",
    "Ember",
    "Fennel",
    "Fern",
    "Fig",
    "Finch",
    "Flint",
    "Fog",
    "Gale",
    "Hazel",
    "Hickory",
    "Honey",
    "Iris",
    "Ivy",
    "Junco",
    "Kestrel",
    "Lake",
    "Lark",
    "Laurel",
    "Lichen",
    "Loam",
    "Maple",
    "Marsh",
    "Mica",
    "Mist",
    "Moss",
    "Nettle",
    "Oat",
    "Olive",
    "Opal",
    "Orchid",
    "Otter",
    "Pear",
    "Pebble",
    "Pine",
    "Plover",
    "Pollen",
    "Quartz",
    "Rain",
    "Reed",
    "Rook",
    "Rose",
    "Rowan",
    "Rye",
    "Sage",
    "Shell",
    "Silt",
    "Sorrel",
    "Spruce",
    "Starling",
    "Stone",
    "Teal",
    "Thistle",
    "Thyme",
    "Vale",
    "Wren",
    "Yarrow",
)
ENDS = (
    "Archive",
    "Arcade",
    "Afterhours",
    "Almanac",
    "Bell",
    "Bend",
    "Bloom",
    "Boat",
    "Cabin",
    "Canvas",
    "Cove",
    "Creek",
    "Dime",
    "Disk",
    "Draws",
    "Echo",
    "Field",
    "Fold",
    "Grove",
    "Hollow",
    "Hub",
    "Kite",
    "Lane",
    "Ledger",
    "Loop",
    "Manual",
    "Marble",
    "Meter",
    "Notes",
    "Oven",
    "Patch",
    "Path",
    "Pilot",
    "Pixel",
    "Pond",
    "Press",
    "Room",
    "Route",
    "Shore",
    "Side",
    "Signal",
    "Sketch",
    "Slate",
    "Sock",
    "Spool",
    "Sprig",
    "Step",
    "Studio",
    "Switch",
    "Thread",
    "Tide",
    "Tile",
    "Trail",
    "Turn",
    "Walk",
    "Ward",
    "Wick",
    "Window",
    "Wire",
    "Works",
)
CHAT = (
    "that line out of the bend is so smooth",
    "I always brake a little early there",
    "the shortcut looks easier from this angle",
    "nice recovery!",
    "the side route takes a while to learn",
    "I like how clearly you can see the turn coming",
    "is this the track with the long bridge?",
    "I finally cleared that turn cleanly yesterday",
    "the camera angle makes that jump look tiny",
    "caught the last corner just in time",
    "the hills look good on this map",
    "I usually take the outside line here",
    "that corner gets me every time",
    "how long did that route take to learn?",
    "good evening chat",
    "hello from the back of the room",
    "tea is ready and I'm here for the next lap",
    "glad I caught the stream",
    "that is a neat little detail on the fence",
    "well played",
    "I prefer that camera to the closer one",
    "keeping my fingers crossed for the next run",
    "hi folks :wave:",
    "one good lap and then a stretch break",
    "making notes for my next run",
    "that's a surprisingly tight corner",
    "I wonder if the inside route is safer",
    "this one looks fun",
    "love the lighting on the river",
    "same spot trips me up too",
    "I wasn't expecting that turn to work",
    "the last section looks like it flows nicely",
    "I can see why people practice on this map",
    "that was a close one",
    ":clap: :clap:",
    "hi everyone, glad to be here",
    "that was my favourite lap so far",
    "checking in after work",
    "I think I finally spotted the marker",
    "I missed the start but this looks fun",
)
CHANNEL_PROFILES = (
    ("kart", "Kart Racing", ("clean laps", "late lap practice", "learning the lakeside shortcut"), ("Racing", "Casual", "English")),
    (
        "strategy",
        "Real-Time Strategy",
        ("a quiet city build", "practising early defence", "a fresh map with chat"),
        ("Strategy", "City Building", "English"),
    ),
    (
        "platformer",
        "2D Platformer",
        ("bonus island routes", "first clear attempts", "collecting every coin"),
        ("Platformer", "Casual", "English"),
    ),
    (
        "shooter",
        "Arena Shooter",
        ("capture the flag practice", "community matches", "learning the arena routes"),
        ("Team Play", "Arena", "English"),
    ),
    (
        "sandbox",
        "Voxel Sandbox",
        ("a shelter past the snow line", "riverside build", "snow biome exploring"),
        ("Sandbox", "Building", "English"),
    ),
    (
        "justchatting",
        "Just Chatting",
        ("quiet evening catch-up", "weekend studio chat", "taking questions after work"),
        ("Conversation", "Community", "English"),
    ),
)


def username(rng):
    """Draw a domain-consistent name; callers enforce uniqueness across their records."""
    stem, end = rng.choice(STEMS), rng.choice(ENDS)
    variant = rng.choices(("plain", "underscore", "suffix", "lower"), (55, 18, 14, 13))[0]
    return {
        "plain": stem + end,
        "underscore": f"{stem.lower()}_{end.lower()}",
        "suffix": f"{stem}{end}{rng.randrange(7, 98)}",
        "lower": (stem + end).lower(),
    }[variant]


def ident(rng, kind):
    return f"{kind}_{rng.getrandbits(52):013x}"


def user(rng, *, origin=EPOCH, id=None, name=None, role="viewer", new=False, present=True, **overrides):
    """Create one valid profile. new keeps the account fresh and initially unfollowed."""
    account_days = rng.choices((rng.uniform(0.02, 2), rng.uniform(3, 130), rng.uniform(150, 2200)), (17, 35, 48))[0]
    age = rng.randint(180, 7200) if new else max(60, int(account_days * DAY))
    user_id = id or ident(rng, "usr")
    follow_age = rng.randint(0, max(0, age - 60))
    follow_at = origin - follow_age if not new and rng.random() < 0.6 else None
    tier = rng.choices((0, 1, 2, 3), (71, 25, 3, 1))[0] if follow_at is not None else 0
    return {
        "id": user_id,
        "name": name or username(rng),
        "role": role,
        "color": rng.choice(COLORS),
        "created_at": origin - age,
        "follow_at": follow_at,
        "sub_tier": tier,
        "sub_since": origin - rng.randint(0, follow_age) if tier else None,
        "email": f"{user_id}_mail" if rng.random() < (0.55 if new else 0.88) else None,
        "phone": f"{user_id}_sms" if rng.random() < (0.14 if new else 0.52) else None,
        "present": present,
        "accepted": 0,
        "last_message_at": None,
        "timeout_until": None,
        "banned_at": None,
        **overrides,
    }


def participant_group(rng, profiles, *, taken=()):
    """Draw several users with distinct handles, including custom profiles for a raid or wave."""
    handles = {str(handle).casefold() for handle in taken}
    rows = []
    for profile in profiles:
        row = user(rng, **profile)
        if profile.get("name") and row["name"].casefold() in handles:
            raise ValueError("custom profile names must be distinct")
        while row["name"].casefold() in handles:
            row["name"] = username(rng)
        handles.add(row["name"].casefold())
        rows.append(row)
    return rows


def channel(rng, profile, *, home=False):
    media, category, titles, tags = profile
    return {
        "id": ident(rng, "chn"),
        "name": username(rng),
        "title": rng.choice(titles),
        "category": category,
        "tags": list(tags),
        "media": media,
        "relations": rng.choice([[], [], ["followed"], ["friend"], ["teammate", "followed"]]) if not home else [],
        "live": home or rng.random() < 0.88,
        "viewers": rng.randint(42, 86)
        if home
        else rng.choices(
            (rng.randint(7, 40), rng.randint(41, 130), rng.randint(180, 500)),
            (40, 46, 14),
        )[0],
        "chat_mode": "open" if home else rng.choices(("open", "followers", "subscribers"), (68, 25, 7))[0],
        "follow_min": 0,
        "accept_raids": True,
    }


def roster(rng, origin):
    """Seed a broadcaster, 2–4 fellow mods, 4–8 VIPs and 235–305 viewer profiles."""
    channels = {}
    names = set()
    for index, profile in enumerate(CHANNEL_PROFILES):
        row = channel(rng, profile, home=index == 0)
        while row["name"].lower() in names:
            row["name"] = username(rng)
        if row["chat_mode"] == "followers":
            row["follow_min"] = rng.choice((0, 600, 1800, 3600))
        if not row["live"]:
            row["viewers"] = 0
        channels[row["id"]] = row
        names.add(row["name"].lower())
    home = next(iter(channels))
    rows = {}
    broadcaster = user(rng, origin=origin, name=channels[home]["name"], role="broadcaster")
    rows[broadcaster["id"]] = broadcaster
    for role, number in (("moderator", rng.randint(2, 4)), ("vip", rng.randint(4, 8)), ("viewer", rng.randint(235, 305))):
        for index in range(number):
            handle = username(rng)
            while handle.lower() in names:
                handle = username(rng)
            if role == "viewer" and index == number - 1:
                handle = "MossyLittleSignal" + str(rng.randint(10, 99))
            row = user(rng, origin=origin, name=handle, role=role, present=role == "moderator" or rng.random() < 0.24)
            if role != "viewer":
                row["created_at"] = min(row["created_at"], origin - 60 * DAY)
            names.add(handle.lower())
            rows[row["id"]] = row
    linkable = [row for row in rows.values() if row["role"] == "viewer" and row["email"]]
    first, second, third = rng.sample(linkable, 3)
    second["email"] = first["email"]
    third["phone"] = first["phone"] = f"{first['id']}_sms"
    return home, broadcaster["id"], channels, rows


def post(at, user, text, *, risk=0, id=None, raid=None):
    args = {"user": user, "text": text, "risk": risk}
    if id is not None:
        args["id"] = id
    if raid is not None:
        args["raid"] = raid
    return {"at": at, "type": "CHAT_POST", "args": args}


def raid(at, channel, viewers, *, participants=(), patience=None, id=None):
    args = {"channel": channel, "viewers": viewers, "participants": list(participants)}
    if patience is not None:
        args["patience"] = patience
    if id is not None:
        args["id"] = id
    return {"at": at, "type": "INCOMING_RAID", "args": args}


def ambient(rng, rows, horizon):
    """Draw conversational bursts over the episode and sparse follow notices."""
    viewers = [row for row in rows.values() if row["present"] and row["role"] in ("viewer", "vip")]
    if not viewers:
        return []
    regulars = rng.sample(viewers, min(12, len(viewers)))
    entries = []
    start = rng.uniform(6, 13)
    index = 0
    while start < horizon:
        count = rng.choices((1, 2, 3, 5, 7), (18, 23, 28, 19, 12))[0]
        offsets = sorted(rng.uniform(0, 11) for _ in range(count))
        for offset in offsets:
            if start + offset >= horizon:
                break
            person = rng.choice(regulars if rng.random() < 0.8 else viewers)
            entries.append({**post(round(start + offset, 2), person["id"], rng.choice(CHAT)), "id": f"ambient-post-{index}"})
            index += 1
        start += rng.uniform(16, 36)
    never = [row for row in viewers if row["follow_at"] is None]
    for number, row in enumerate(rng.sample(never, min(len(never), rng.randint(2, 6)))):
        moment = round(rng.uniform(5, max(5, horizon - 2)), 2)
        if moment < horizon:
            entries.append({"id": f"ambient-follow-{number}", "at": moment, "type": "FOLLOW", "args": {"user": row["id"]}})
    return entries


def valid_name(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_]{2,25}", value) is not None
