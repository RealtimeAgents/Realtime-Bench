"""Playback, sequence traversal, and timers for a Cuewright workspace."""

from __future__ import annotations

from . import rtcore
from .generators import CUE_TARGET_KINDS, MEDIA_KINDS

PRIORITIES = {
    "CUE_ACTION": 20,
    "PANIC_COMPLETED": 30,
    "CUE_COMPLETED": 40,
    "CONTINUE_CUE": 50,
    "GO_REARMED": 60,
}


def cue_issue(cue):
    if cue["kind"] in (*MEDIA_KINDS, *CUE_TARGET_KINDS) and cue["target"] is None:
        return "No target assigned."
    return cue["issue"]


def skipped(cue):
    return not cue["armed"] and cue["skip_disarmed"]


def eligible(world, ids):
    return [cue_id for cue_id in ids if not skipped(world["cues"][cue_id])]


def siblings(world, cue):
    sheet = world["lists"][cue["list_id"]]
    return eligible(world, [cid for cid in sheet["cue_ids"] if world["cues"][cid]["parent_id"] == cue["parent_id"]])


def children(world, cue, include_skipped=False):
    sheet = world["lists"][cue["list_id"]]
    ids = [cid for cid in sheet["cue_ids"] if world["cues"][cid]["parent_id"] == cue["id"]]
    return ids if include_skipped else eligible(world, ids)


def sibling_after(world, cue):
    sheet = world["lists"][cue["list_id"]]
    candidates = sheet["cue_ids"][sheet["cue_ids"].index(cue["id"]) + 1 :]
    return next(
        (cid for cid in candidates if world["cues"][cid]["parent_id"] == cue["parent_id"] and not skipped(world["cues"][cid])), None
    )


def next_manual(world, cue):
    """First manual trigger after this cue's remaining sibling sequence."""
    came_from = cue
    after = sibling_after(world, cue)
    while after and came_from["continue_mode"] != "none":
        came_from = world["cues"][after]
        after = sibling_after(world, came_from)
    if after:
        return after
    return next_manual(world, world["cues"][cue["parent_id"]]) if cue["parent_id"] else None


def at_or_next(world, cue):
    if skipped(cue):
        return sibling_after(world, cue) or (next_manual(world, world["cues"][cue["parent_id"]]) if cue["parent_id"] else None)
    return cue["id"]


def sequence_heads(world, list_id):
    ids = eligible(world, [cid for cid in world["lists"][list_id]["cue_ids"] if world["cues"][cid]["parent_id"] is None])
    return [cid for i, cid in enumerate(ids) if i == 0 or world["cues"][ids[i - 1]]["continue_mode"] == "none"]


def set_head(world, list_id, cue_id, at, source):
    sheet = world["lists"][list_id]
    old = sheet["playhead"]
    sheet["playhead"] = cue_id
    if world["settings"]["lock_playhead"]:
        sheet["selected"] = cue_id
    if old != cue_id:
        rtcore.note(world, at, "PLAYHEAD_MOVED", {"list": list_id, "cue": cue_id, "source": source})


def load(world, cue_id, at, source):
    world["loaded"][cue_id] = 0.0
    rtcore.note(world, at, "CUE_LOADED", {"cue": cue_id, "source": source})


def _timer(world, at, name, run):
    return rtcore.schedule(
        world, at, name, {"cue": run["cue"], "run": run["run"]}, priority=PRIORITIES[name], rank=world["cue_order"][run["cue"]]
    )


def _timed_phase(world, run, status, at, expires):
    run.update(status=status, anchor=at, until=expires, frozen=None, paused_from=None)
    event = {"waiting": "CUE_ACTION", "playing": "CUE_COMPLETED", "fading": "PANIC_COMPLETED"}[status]
    run["timer"] = _timer(world, expires, event, run)


def _link(world, run, next_id, expires):
    if not next_id:
        return
    link = {
        "cue": run["cue"],
        "run": run["run"],
        "next": next_id,
        "until": expires,
        "frozen": None,
        "timer": None,
        "lineage": list(run["lineage"]),
    }
    world["continuations"][str(run["run"])] = link
    _start_link_timer(world, link)


def _start_link_timer(world, link):
    link["timer"] = rtcore.schedule(
        world,
        link["until"],
        "CONTINUE_CUE",
        {field: link[field] for field in ("cue", "run", "next")},
        priority=PRIORITIES["CONTINUE_CUE"],
        rank=world["cue_order"][link["cue"]],
    )


def _cancel_links_for(world, cue_id):
    for key, link in list(world["continuations"].items()):
        if link["cue"] == cue_id:
            rtcore.cancel(world, link["timer"])
            del world["continuations"][key]


def _new_run(world, cue, at, source, position=0, lineage=()):
    world["run_number"] += 1
    run = {
        "cue": cue["id"],
        "run": world["run_number"],
        "triggered_at": at,
        "source": source,
        "status": "waiting",
        "paused_from": None,
        "position": position,
        "anchor": at,
        "until": None,
        "frozen": None,
        "duration": cue["duration"],
        "timer": None,
        "action_started": False,
        "lineage": [*lineage, cue["id"]],
        "autofollow": sibling_after(world, cue) if cue["continue_mode"] == "auto_follow" else None,
        "fade_target": None,
        "fade_run": None,
        "fade_stops": False,
    }
    world["runs"][cue["id"]] = run
    world["loaded"].pop(cue["id"], None)
    return run


def trigger(world, cue_id, at, source, lineage=()):
    """Start a cue without touching the playhead. Return whether it made a new run."""
    cue = world["cues"][cue_id]
    if skipped(cue) or cue_issue(cue):
        return False
    if cue_id in world["runs"]:
        if cue["retrigger"] == "panic":
            panic(world, cue_id, at, world["settings"]["panic_seconds"], "retrigger")
        return False
    if cue_id in lineage:
        return False
    run = _new_run(world, cue, at, source, position=world["loaded"].get(cue_id, 0), lineage=lineage)
    rtcore.note(world, at, "CUE_TRIGGERED", {"cue": cue_id, "run": run["run"], "source": source})
    _timed_phase(world, run, "waiting", at, at + cue["pre_wait"])
    if cue["continue_mode"] == "auto_continue":
        _link(world, run, sibling_after(world, cue), at + cue["post_wait"])
    return True


def seed_run(world, cue, spec):
    """Install a validated pre-episode run without adding episode log records."""
    status = spec.get("status", "playing")
    position_before = spec.get("position", 0)
    run = _new_run(world, cue, spec.get("triggered_at", -position_before), "opening", position_before)
    phase = spec.get("paused_from", "playing") if status == "paused" else status
    remaining = spec.get("remaining", cue["duration"] - position_before)
    run["action_started"] = cue["armed"] and phase != "waiting"
    if status == "paused":
        run.update(status="paused", paused_from=phase, frozen=remaining, anchor=0)
    else:
        _timed_phase(world, run, phase, 0, remaining)


def position(run, at):
    if run["status"] != "playing":
        return run["position"]
    return min(run["duration"], max(0, run["position"] + at - run["anchor"]))


def phase_left(run, at):
    return run["frozen"] if run["status"] == "paused" else max(0, run["until"] - at)


def finish(world, cue_id, at, reason, *, natural=False, run_id=None, descendants=True):
    """Finish a run, optionally matching a particular generation of the cue."""
    run = world["runs"].get(cue_id)
    if run_id is not None and (not run or run["run"] != run_id):
        return False
    if not natural:
        _cancel_links_for(world, cue_id)
    if not run:
        return False
    rtcore.cancel(world, run["timer"])
    del world["runs"][cue_id]
    if natural and run["fade_stops"] and run["fade_target"] is not None:
        finish(world, run["fade_target"], at, "fade", run_id=run["fade_run"])
    if natural and run["autofollow"]:
        _link(world, run, run["autofollow"], at)
    if not natural and descendants:
        for child in children(world, world["cues"][cue_id], include_skipped=True):
            finish(world, child, at, reason)
    rtcore.note(world, at, "CUE_ENDED", {"cue": cue_id, "run": run["run"], "reason": reason})
    return True


def pause(world, cue_id, at):
    run = world["runs"].get(cue_id)
    if not run or run["status"] not in ("waiting", "playing"):
        return False
    current_position = position(run, at)
    remaining = phase_left(run, at)
    rtcore.cancel(world, run["timer"])
    run.update(status="paused", paused_from=run["status"], position=current_position, anchor=at, frozen=remaining, until=None, timer=None)
    link = world["continuations"].get(str(run["run"]))
    if link and link["frozen"] is None:
        rtcore.cancel(world, link["timer"])
        link.update(frozen=max(0, link["until"] - at), until=None, timer=None)
    rtcore.note(world, at, "CUE_PAUSED", {"cue": cue_id, "run": run["run"], "phase": run["paused_from"]})
    return True


def resume(world, cue_id, at):
    run = world["runs"].get(cue_id)
    if not run or run["status"] != "paused":
        return False
    _timed_phase(world, run, run["paused_from"], at, at + run["frozen"])
    link = world["continuations"].get(str(run["run"]))
    if link and link["frozen"] is not None:
        link.update(until=at + link["frozen"], frozen=None)
        _start_link_timer(world, link)
    rtcore.note(world, at, "CUE_RESUMED", {"cue": cue_id, "run": run["run"], "phase": run["status"]})
    return True


def panic(world, cue_id, at, duration, reason="panic", *, descendants=True):
    run = world["runs"].get(cue_id)
    _cancel_links_for(world, cue_id)
    if not run:
        return False
    if run["status"] == "fading" or duration == 0:
        return finish(world, cue_id, at, "hard_stop", descendants=descendants)
    rtcore.cancel(world, run["timer"])
    run["position"] = position(run, at)
    run.update(end_reason=reason, autofollow=None, fade_stops=False, fade_descendants=descendants)
    _timed_phase(world, run, "fading", at, at + duration)
    if descendants:
        for child in children(world, world["cues"][cue_id], include_skipped=True):
            panic(world, child, at, duration, reason)
    return True


def _fade_others(world, cue, at):
    scope = cue["fade_scope"]
    ids = [cid for cid in world["runs"] if cid != cue["id"]]
    peers = set(siblings(world, cue))
    for cid in ids:
        if scope == "peers" and cid not in peers:
            continue
        if scope == "list" and world["cues"][cid]["list_id"] != cue["list_id"]:
            continue
        panic(world, cid, at, cue["fade_seconds"], "fade_others", descendants=False)


def _begin_action(world, run, at):
    cid = run["cue"]
    cue = world["cues"][cid]
    kind = cue["kind"]
    target = cue["target"]
    _timed_phase(world, run, "playing", at, at + run["duration"] - run["position"])
    if not cue["armed"] or cue_issue(cue):
        return True, "Action suppressed."
    run["action_started"] = True
    rtcore.note(world, at, "CUE_STARTED", {"cue": cid, "run": run["run"], "source": run["source"]})
    if cue["fade_others"]:
        _fade_others(world, cue, at)
    if kind == "group":
        members = children(world, cue)
        if members:
            trigger(world, members[0], at, "group", run["lineage"])
    elif kind == "start":
        trigger(world, target, at, "transport", run["lineage"])
    elif kind in ("stop", "reset"):
        finish(world, target, at, "stop" if kind == "stop" else "reset")
        if kind == "reset":
            world["loaded"].pop(target, None)
    elif kind == "pause":
        pause(world, target, at)
    elif kind == "load" and target not in world["runs"]:
        load(world, target, at, "transport")
    elif kind == "go_to":
        set_head(world, world["cues"][target]["list_id"], target, at, "go_to")
    elif kind == "fade" and target in world["runs"]:
        run.update(fade_target=target, fade_run=world["runs"][target]["run"], fade_stops=cue["stop_target"])
    return True


def apply_timer(world, name, args, at):
    if name == "CONTINUE_CUE":
        key = str(args["run"])
        link = world["continuations"].get(key)
        if not link or link["frozen"] is not None:
            return False, "This continuation was cancelled."
        del world["continuations"][key]
        cid = args["next"]
        cue = world["cues"][cid]
        cid = cid if not skipped(cue) else sibling_after(world, cue)
        if cid is None:
            return False, "There is no following cue."
        trigger(world, cid, at, "continue", link["lineage"])
        return True
    if name == "GO_REARMED":
        if world["go_until"] != args["until"]:
            return False, "The GO protection window was replaced."
        world["go_until"] = None
        return True
    run = world["runs"].get(args["cue"])
    expect = {"CUE_ACTION": "waiting", "CUE_COMPLETED": "playing", "PANIC_COMPLETED": "fading"}[name]
    if not run or run["run"] != args["run"] or run["status"] != expect:
        return False, "This playback is no longer in that phase."
    if name == "CUE_ACTION":
        return _begin_action(world, run, at)
    if name == "PANIC_COMPLETED":
        return finish(world, args["cue"], at, run.get("end_reason", "panic"), descendants=run.get("fade_descendants", True))
    return finish(world, args["cue"], at, "natural", natural=True)
