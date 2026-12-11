"""Seeded theatrical cue books and reusable setup constructors."""

from __future__ import annotations

CUE_KINDS = (
    "audio",
    "video",
    "text",
    "light",
    "group",
    "wait",
    "fade",
    "start",
    "stop",
    "pause",
    "load",
    "reset",
    "go_to",
    "memo",
)
MEDIA_KINDS = ("audio", "video")
CUE_TARGET_KINDS = ("fade", "start", "stop", "pause", "load", "reset", "go_to")
INSTANT_KINDS = ("start", "stop", "pause", "load", "reset", "go_to", "memo")
COLORS = ("", "rose", "amber", "gold", "leaf", "teal", "sky", "iris")

PRODUCTIONS = (
    ("The Lantern Archive", "river", "archive", "Keeper"),
    ("North of the Orchard", "orchard", "glasshouse", "Gardener"),
    ("Letters from Low Water", "harbor", "slipway", "Pilot"),
    ("The Map of Small Hours", "street", "clockroom", "Courier"),
    ("A House for the Wind", "heath", "workshop", "Caretaker"),
    ("Where the Rails Bend", "sidings", "signal box", "Porter"),
)

SCENES = (
    ("Main Cue List", 35),
    ("Act I – Interior", 33),
    ("Act I – Crossings", 26),
    ("Interval", 13),
    ("Act II – Exterior", 31),
    ("Act II – Return", 23),
    ("Bows & Walkout", 17),
    ("Holds & Checks", 12),
)

EDITOR_NAMES = (
    ("Mira Venn", "Sound"),
    ("Idris Vale", "Show Control"),
    ("Nell Ivers", "Lighting"),
    ("Lena Rook", "Video"),
    ("Tarin Moss", "Sound"),
    ("Etta Fenn", "Show Control"),
    ("Hale Denby", "Lighting"),
    ("Sela Pike", "Video"),
)


def identifier(rng, prefix):
    return f"{prefix}_{rng.getrandbits(48):012x}"


def cue(rng, list_id, number, name, kind, *, editor="", **overrides):
    """Build a cue with the normal defaults; a production owns its list and target."""
    created_at = -rng.randint(135_000, 1_800_000)
    defaults = {
        "id": identifier(rng, "cue"),
        "list_id": list_id,
        "parent_id": None,
        "number": str(number),
        "name": name,
        "kind": kind,
        "target": None,
        "duration": 5 if kind == "fade" else 0,
        "pre_wait": 0,
        "post_wait": 0,
        "continue_mode": "none",
        "notes": "",
        "color": "",
        "color2": "",
        "flagged": False,
        "auto_load": False,
        "armed": True,
        "skip_disarmed": False,
        "retrigger": "ignore",
        "stop_target": False,
        "fade_others": False,
        "fade_scope": "peers",
        "fade_seconds": 1,
        "issue": None,
        "warning": None,
        "created_at": created_at,
        "updated_at": created_at + rng.randint(0, 120_000),
        "editor": editor,
        "revision": rng.choices([1, 2, 3, 4, 6, 9], [5, 9, 6, 4, 2, 1])[0],
    }
    return defaults | overrides


def _media(rng, editors, setting):
    assets = {}
    names = {
        "audio": [
            f"{setting}_roomtone",
            "foyer_bed",
            "preshow_vo",
            "latecomers_vo",
            "lobby_loop",
            "service_door",
            "key_ring",
            "two_knocks",
            "hinge_close",
            "stairs_wood",
            "single_bell",
            "bridge_strings",
            "bridge_voices",
            "curtain_air",
            "street_rain",
            "radio_hiss",
            "desk_drawer",
            "wind_eaves",
            "small_clock",
            "distant_whistle",
            "actor_entrance",
            "hall_echo",
            "room_vent",
            "seated_rustle",
            "house_chime",
            "underscoring",
            "bow_music",
            "walkout",
            "changeover",
            "intermission_tag",
        ],
        "video": [
            f"{setting}_plate",
            "exterior_drift",
            "projection_title",
            "interval_card",
            "practical_window",
            "backwall_shadows",
            "credit_roll",
            "safety_slate",
        ],
    }
    for kind, stems in names.items():
        for i, stem in enumerate(stems):
            ident = identifier(rng, "med")
            take = rng.choice(["", "_v2", "_v3", "_edit"]) if i else ""
            seconds = (
                rng.uniform(48, 175)
                if kind == "video" or i in {0, 1, 4, 11, 12, 13, 14, 17, 25, 26, 27, 28}
                else rng.uniform(9, 27)
                if i in {2, 3, 20, 29}
                else rng.uniform(0.35, 5)
            )
            assets[ident] = {
                "id": ident,
                "name": f"{stem}{take}.{'wav' if kind == 'audio' else 'mov'}",
                "kind": kind,
                "duration": round(seconds, 2),
                "revision": rng.choice([1, 1, 1, 2, 3]),
                "editor": editors[0 if kind == "audio" else 3]["id"],
                "created_at": -rng.randint(1_850_000, 2_450_000),
            }
    return assets


def _phrases(place, room, role):
    return (
        f"{room.title()} tone",
        f"{place.title()} bed",
        "Door latch",
        "Two knocks",
        f"{role} entrance",
        "Corridor air",
        "Bridge under dialogue",
        "House chime",
        "Paper and keys",
        f"{place.title()} rain",
        "Stair tread",
        "Foyer loop",
        "Bell from offstage",
        "Room tone",
        "Window practical",
        "End of scene tail",
        "Radio wash",
        "Distant hinge",
        "Wall projection",
        "Call to places",
        "Shift into the wings",
        "Under curtain",
        "Music out",
        "Walkout music",
        "Voices across the hall",
        "Low wind",
        "Blackout",
        "Light through the window",
        "Long crossfade",
        "Changeover bed",
        "Clock · second strike",
        "Hold for clearance",
        "House to half",
        f"{room.title()} interior",
        "Return to room tone",
        "Bows",
    )


def _run_history(rng, cues, editors):
    valid = [c for c in cues.values() if c["kind"] in MEDIA_KINDS and c["target"] and c["armed"] and not c["issue"]]
    if not valid:
        return []
    history = []
    for hours_ago in (52, 25, 4, 2):
        at = -hours_ago * 3600 - rng.randint(0, 1200)
        earlier_cues = [chosen for chosen in valid if chosen["created_at"] <= at]
        editor = rng.choice(editors)["id"]
        for chosen in rng.sample(earlier_cues, min(len(earlier_cues), rng.randint(7, 13))):
            duration = chosen["duration"]
            at += rng.randint(4, 35)
            history.append({"at": at, "cue": chosen["id"], "editor": editor, "event": "started", "revision": None})
            if duration > 3 and rng.randrange(4) == 0:
                at += rng.uniform(0.5, duration - 0.2)
                event = "stopped"
            else:
                at += duration
                event = "completed"
            history.append({"at": round(at, 3), "cue": chosen["id"], "editor": editor, "event": event, "revision": None})
            if chosen["revision"] > 1 and rng.randrange(5) == 0:
                at += 0.1
                history.append(
                    {"at": round(at, 3), "cue": chosen["id"], "editor": editor, "event": "edited", "revision": chosen["revision"] - 1}
                )
    return history


def production(rng, variant=0):
    """Generate a complete production. Scenarios may adjust it before passing it to the engine."""
    if type(variant) is not int or not 0 <= variant < len(PRODUCTIONS):
        raise ValueError("Unknown production variant.")
    title, place, room, role = PRODUCTIONS[(rng.randrange(len(PRODUCTIONS)) + variant) % len(PRODUCTIONS)]
    roster = EDITOR_NAMES[:4] if rng.randrange(2) else EDITOR_NAMES[4:]
    editors = [{"id": identifier(rng, "ed"), "name": name, "discipline": job} for name, job in roster]
    assets = _media(rng, editors, place)
    audio = [asset for asset in assets.values() if asset["kind"] == "audio"]
    video = [asset for asset in assets.values() if asset["kind"] == "video"]
    phrases = _phrases(place, room, role)
    lists = {}
    cues = {}

    def append(list_row, number, name, kind, **fields):
        if kind in MEDIA_KINDS and "target" not in fields:
            asset = rng.choice(audio if kind == "audio" else video)
            fields.update(target=asset["id"], duration=asset["duration"])
        editor = editors[{"video": 3, "light": 2, "audio": 0}.get(kind, 1)]["id"]
        row = cue(rng, list_row["id"], number, name, kind, editor=editor, **fields)
        list_row["cue_ids"].append(row["id"])
        cues[row["id"]] = row
        return row

    for index, (name, count) in enumerate(SCENES):
        ident = identifier(rng, "lst")
        created = -rng.randint(1_810_000, 2_400_000)
        sheet = {"id": ident, "name": name, "cue_ids": [], "created_at": created, "updated_at": created}
        lists[ident] = sheet
        if index == 0:
            group = append(sheet, "10", "Preshow sequence", "group", duration=rng.randint(76, 96))
            bed = append(
                sheet,
                "10-1",
                "Audience bed",
                "audio",
                target=audio[1]["id"],
                duration=rng.randint(172, 245),
                parent_id=group["id"],
                color="teal",
                continue_mode="auto_continue",
                post_wait=3,
            )
            voice = append(
                sheet,
                "10-2",
                "Preshow announcement",
                "audio",
                target=audio[2]["id"],
                duration=round(rng.uniform(22, 34), 2),
                parent_id=group["id"],
                color="leaf",
                continue_mode="auto_continue",
                post_wait=2,
            )
            house = append(
                sheet,
                "10-3",
                "House lights to half",
                "light",
                parent_id=group["id"],
                duration=rng.randint(12, 23),
                pre_wait=2,
                color="amber",
                continue_mode="auto_continue",
                post_wait=3,
            )
            tail = append(
                sheet,
                "10-4",
                f"{room.title()} tone",
                "audio",
                parent_id=group["id"],
                duration=rng.randint(58, 78),
                target=audio[0]["id"],
                color="iris",
                pre_wait=1.6,
            )
            door = append(
                sheet,
                "11",
                "Foyer doors release",
                "audio",
                duration=round(rng.uniform(1.7, 3.8), 2),
                target=audio[5]["id"],
                notes="On the latch, after the house is seated.",
            )
            blackout = append(sheet, "12", "House to black", "light", duration=rng.randint(3, 8), color="rose")
            entrance = append(sheet, "13", f"{role} entrance", "audio", target=audio[20]["id"], duration=audio[20]["duration"])
            append(sheet, "14", "Fade and stop audience bed", "fade", target=bed["id"], duration=3, stop_target=True)
            append(
                sheet,
                "15A",
                f"{place.title()} plate",
                "video",
                flagged=True,
                duration=rng.randint(35, 69),
                target=video[0]["id"],
                notes="Check the opening frame before doors.",
                warning="This cue uses the rehearsal media take.",
            )
            append(sheet, "16", "Close foyer loop", "stop", target=tail["id"])
            append(sheet, "17", "Practical window check", "video", target=None, duration=0, issue="No target assigned.")
            append(sheet, "", "Hold for clearance", "memo", notes="Wait for the stage manager.")
        base = 18 if index == 0 else (index * 100 + 1)
        for offset in range(count + rng.randint(-2, 3)):
            if index == 0 and offset >= count - 10:
                break
            number = str(base + offset)
            chosen = phrases[(offset * 3 + index * 5 + rng.randrange(5)) % len(phrases)]
            kind = rng.choices(["audio", "light", "video", "wait", "fade", "text", "memo"], [54, 17, 9, 6, 6, 4, 4])[0]
            fields = {}
            if rng.randrange(6) == 0:
                fields["color"] = rng.choice(COLORS[1:])
            if rng.randrange(18) == 0:
                fields["flagged"] = True
            if rng.randrange(22) == 0:
                fields.update(armed=False, skip_disarmed=bool(rng.randrange(2)))
            if rng.randrange(10) == 0:
                fields["notes"] = rng.choice(("After the cross.", "Listen for the second knock.", "On clear from stage left."))
            if rng.randrange(13) == 0 and kind != "memo":
                fields["pre_wait"] = rng.choice([0.25, 0.75, 2, 3.5])
            if kind in ("light", "wait", "text"):
                fields["duration"] = rng.choice([0.5, 2, 3, 5, 8, 12, 28])
            if kind == "fade":
                prior = [cues[cid] for cid in sheet["cue_ids"] if cues[cid]["kind"] in MEDIA_KINDS and cues[cid]["target"]]
                if prior:
                    asset_cue = rng.choice(prior[-5:])
                    chosen = f"Fade {asset_cue['name'].lower()}"
                    fields.update(target=asset_cue["id"], duration=rng.choice([2, 3, 5, 7]), stop_target=True)
                else:
                    kind = "wait"
                    fields["duration"] = 3
            if offset + 2 < count and kind not in ("memo", "fade") and rng.randrange(10) == 0:
                fields["continue_mode"] = rng.choice(["auto_continue", "auto_follow"])
                if fields["continue_mode"] == "auto_continue":
                    fields["post_wait"] = rng.choice([0, 1.5, 3, 5.5, 8])
            if index and offset in (7, 8) and index in (1, 4):
                chosen, kind = "Room tone", "audio"
                fields.pop("duration", None)
                fields.pop("target", None)
            if offset == count - 4 and index == 6:
                chosen = "Exit music under the last audience crossing"
            append(sheet, number, chosen, kind, **fields)
        sheet["updated_at"] = max(cues[cid]["updated_at"] for cid in sheet["cue_ids"])

    age = round(rng.uniform(8.42, 8.89), 2)
    active = [
        {"cue": group["id"], "position": age, "status": "playing", "triggered_at": -age},
        {"cue": bed["id"], "position": age, "status": "playing", "triggered_at": -age},
        {"cue": voice["id"], "position": age - 3, "status": "playing", "triggered_at": 3 - age},
        {"cue": house["id"], "position": age - 7, "status": "playing", "triggered_at": 5 - age},
        {"cue": tail["id"], "position": 0, "status": "waiting", "remaining": 9.6 - age, "triggered_at": 8 - age},
    ]
    first_list = next(iter(lists))
    return {
        "workspace": {
            "id": identifier(rng, "ws"),
            "name": title,
            "created_at": min(item["created_at"] for item in (*lists.values(), *assets.values())),
            "updated_at": max(item["updated_at"] for item in lists.values()),
            "revision": rng.randint(19, 47),
            "editors": [item["id"] for item in editors],
        },
        "lists": lists,
        "cues": cues,
        "assets": assets,
        "editors": {item["id"]: item for item in editors},
        "rehearsal": _run_history(rng, cues, editors),
        "active_list": first_list,
        "playheads": {first_list: door["id"]},
        "selected": {first_list: group["id"]},
        "active": active,
        "ambient_cues": [door["id"], blackout["id"], entrance["id"]],
    }


def rehearsal_excerpt(rng, title, cue_lists):
    """Build a focused cue book from named lists of (number, name, kind, fields) rows."""
    editor_name, discipline = rng.choice(EDITOR_NAMES)
    editor_id = identifier(rng, "ed")
    editors = {editor_id: {"id": editor_id, "name": editor_name, "discipline": discipline}}
    opened = -rng.randint(1_810_000, 2_400_000)
    workspace = {
        "id": identifier(rng, "ws"),
        "name": f"{title} · {rng.choice(PRODUCTIONS)[0]}",
        "created_at": opened,
        "updated_at": opened,
        "revision": rng.randint(19, 47),
        "editors": [editor_id],
    }
    lists, cues, by_number = {}, {}, {}
    for name, rows in cue_lists.items():
        list_id = identifier(rng, "lst")
        sheet = {"id": list_id, "name": name, "cue_ids": [], "created_at": opened, "updated_at": opened}
        lists[list_id] = sheet
        for number, label, kind, fields in rows:
            row = cue(rng, list_id, number, label, kind, editor=editor_id, **fields)
            cues[row["id"]] = row
            sheet["cue_ids"].append(row["id"])
            by_number[str(number)] = row
            sheet["updated_at"] = max(sheet["updated_at"], row["updated_at"])
        workspace["updated_at"] = max(workspace["updated_at"], sheet["updated_at"])
    production = {
        "workspace": workspace,
        "lists": lists,
        "cues": cues,
        "assets": {},
        "editors": editors,
        "rehearsal": [],
        "active_list": next(iter(lists)),
    }
    return production, by_number


def relay_timeline(rng, cue_ids):
    """Generate live calls and stage actions, with room between two cueing beats."""
    at = rng.uniform(11, 22)
    result = []
    stage_text = ("The latch clicks. The foyer doors open.", "The last usher clears the aisle.", "The performer steps into the light.")
    for i, cue_id in enumerate(cue_ids[:3]):
        standby, call = round(at, 2), round(at + rng.uniform(12, 26), 2)
        stage = round(call + rng.uniform(1, 5), 2)
        result.extend(
            [
                {"id": f"booth_{i + 1}_standby", "at": standby, "type": "STANDBY_CALL", "args": {"cue": cue_id}},
                {"id": f"booth_{i + 1}_go", "at": call, "type": "GO_CALL", "args": {"cue": cue_id}},
                {"id": f"stage_{i + 1}", "at": stage, "type": "STAGE_ACTION", "args": {"cue": cue_id, "text": stage_text[i]}},
            ]
        )
        at = stage + rng.uniform(15, 32)
    return result
