"""Shared setup and outcome scoring for Cuewright's real tasks."""

from operator import le, lt

from . import generators, transport

OUTPUT_KINDS = {"audio", "video", "light", "text"}
FADE_ENDS = {"panic", "fade", "fade_others", "retrigger"}


def production(rng, title, lists):
    """Build the cue sheets and give each audio cue its own ordinary media target."""
    show, cues = generators.rehearsal_excerpt(rng, title, lists)
    for cue in cues.values():
        if cue["kind"] != "audio":
            continue
        asset = generators.identifier(rng, "media")
        show["assets"][asset] = {
            "id": asset,
            "name": f"{cue['number']} {cue['name']}.wav",
            "kind": "audio",
            "duration": cue["duration"],
        }
        cue["target"] = asset
    return show, cues


def audio(number, name, duration, **fields):
    return number, name, "audio", {"duration": duration, **fields}


def event(label, at, kind, cue=None, **args):
    if cue is not None:
        args["cue"] = cue["id"]
    return {"id": label, "at": at, "type": kind, "args": args}


def onset(rng, lead):
    """Seed the stage beat between polls without changing its reaction window."""
    return round(lead + rng.uniform(0.15, 2.85), 2) if lead else 0


def playing(cue, position=0):
    return {"cue": cue["id"], "position": position}


def show_case(show, timeline, facts, *, active=(), head=None, selected=None, settings=None):
    setup = {"production": show, "mode": "show", "active": list(active)}
    if head:
        setup["playheads"] = {head["list_id"]: head["id"]}
    if selected:
        setup["selected"] = {selected["list_id"]: selected["id"]}
    if settings:
        setup["settings"] = settings
    return {
        "params": {"ambient_calls": False},
        "setup": setup,
        "timeline": timeline,
        "triggers": [],
        "facts": facts,
        "horizon": 200,
    }


def take(cue, call, closes=None):
    return {"cue": cue["id"], "opens": call, "closes": closes}


def standby(cue):
    return {"cue": cue["id"], "list": cue["list_id"]}


def cease(cue, opens, *, fade=False):
    return {"cue": cue["id"], "opens": opens, "fade": fade}


def _result(loss=None, **conditions):
    return {"resolved": loss is None and all(conditions.values()), "loss": loss, **conditions}


def _records(world):
    records = [record for record in world["log"] if record["ok"] and record["kind"] == "event"]
    timeline = {record["origin"]: record["at"] for record in records if record["origin"] != "derived"}
    return records, timeline


def _audio_interrupted(records, must_continue, natural_end_ok=()):
    for record in records:
        cue = record["args"].get("cue")
        if record["name"] == "CUE_PAUSED" and cue in must_continue:
            return True
        if record["name"] == "CUE_ENDED" and cue in must_continue:
            if cue not in natural_end_ok or record["args"]["reason"] != "natural":
                return True
    return False


def _audible_fade(world, protected):
    return any((cue in protected and run["status"] == "fading") or run["fade_target"] in protected for cue, run in world["runs"].items())


def assess_takes(world):
    """Score heard/visible cue actions on their own marks and keep the underscoring intact."""
    facts = world["facts"]
    records, timeline = _records(world)
    takes = {take["cue"]: take for take in facts["takes"]}
    protected = facts.get("keep", ())
    if _audio_interrupted(records, protected) or _audible_fade(world, protected):
        return _result("underscoring_interrupted", cues_on_time=False)
    triggers = {(record["args"]["cue"], record["args"]["run"]): record["at"] for record in records if record["name"] == "CUE_TRIGGERED"}
    fired = set()
    for record in records:
        if record["name"] != "CUE_STARTED":
            continue
        cue = record["args"]["cue"]
        take = takes.get(cue)
        if take is None and world["cues"][cue]["kind"] not in OUTPUT_KINDS:
            continue
        if not take or cue in fired:
            return _result("unrequested_cue_played", cues_on_time=False)
        opens = timeline.get(take["opens"])
        closes = timeline.get(take["closes"])
        triggered = triggers.get((cue, record["args"]["run"]), record["at"])
        if opens is None or triggered < opens:
            return _result("cue_played_before_its_mark", cues_on_time=False)
        if closes is not None and record["at"] >= closes:
            return _result("cue_played_after_its_stage_beat", cues_on_time=False)
        fired.add(cue)
    if any(cue not in fired and take["closes"] in timeline for cue, take in takes.items()):
        return _result("stage_beat_passed_without_cue", cues_on_time=False)
    return _result(
        cues_on_time=len(fired) == len(takes),
        stage_beats_complete=all(take["closes"] is None or take["closes"] in timeline for take in takes.values()),
    )


def _ready(world, records, desired, cutoff, within_cutoff):
    if not desired:
        return True
    active_list = world["active_list"]
    sheet = world["lists"][desired["list"]]
    head = sheet["playhead"]
    cue = world["cues"].get(desired["cue"])
    armed = cue and cue["armed"]
    if cutoff is not None:
        head = world["facts"]["opening_standby"]
        for record in records:
            if record["name"] == "PLAYHEAD_MOVED" and record["args"]["list"] == sheet["id"] and within_cutoff(record["at"], cutoff):
                head = record["args"]["cue"]
        active_list = world["facts"]["opening_list"]
        opening_armed = world["facts"].get("opening_armed")
        if opening_armed is not None:
            armed = opening_armed
        for record in world["log"]:
            if record["kind"] != "command" or not record["ok"] or not within_cutoff(record["at"], cutoff):
                continue
            args = record["args"]
            if record["name"] == "activate_list":
                active_list = args["list"]
            elif opening_armed is not None and record["name"] == "edit_cue" and args["cue"] == desired["cue"]:
                if args["field"] == "armed":
                    armed = args["value"]
    return bool(active_list == sheet["id"] and head == desired["cue"] and cue and armed and not transport.cue_issue(cue))


def assess_recovery(world, *, inclusive_cutoff=False, verified_fade=False):
    """Score selective removal and standby at the stage cutoff, whatever produced them."""
    facts = world["facts"]
    records, timeline = _records(world)
    must_continue = facts.get("keep", ())
    natural_end_ok = facts.get("natural_end_ok", ())
    protected = (*must_continue, *natural_end_ok)
    if _audio_interrupted(records, protected, natural_end_ok) or _audible_fade(world, protected):
        return _result("other_playback_interrupted", other_playback_intact=False)

    allowed = dict(facts.get("allowed_starts", {}))
    for record in records:
        if record["name"] != "CUE_STARTED":
            continue
        cue = record["args"]["cue"]
        if cue in facts.get("prevent", ()):
            return _result("unwanted_follow_on_played", follow_on_prevented=False)
        if world["cues"][cue]["kind"] not in OUTPUT_KINDS:
            continue
        if cue not in allowed:
            return _result("unrequested_cue_played", other_playback_intact=False)
        cause = allowed.pop(cue)
        if cause and (cause not in timeline or record["at"] < timeline[cause]):
            return _result("unrequested_cue_played", other_playback_intact=False)

    cutoff_event = facts.get("cutoff")
    cutoff = timeline.get(cutoff_event)
    within_cutoff = le if inclusive_cutoff else lt
    ready = _ready(world, records, facts.get("standby"), cutoff, within_cutoff)
    removed = True
    goal = facts.get("cease")
    if goal:
        opened = timeline.get(goal["opens"])
        run = world["runs"].get(goal["cue"])
        ends = [record for record in records if record["name"] == "CUE_ENDED" and record["args"]["cue"] == goal["cue"]]
        if goal["fade"]:
            fading_early = any(
                ((cue == goal["cue"] and active["status"] == "fading") or active["fade_target"] == goal["cue"])
                and (opened is None or active["anchor"] < opened)
                for cue, active in world["runs"].items()
            )
            if fading_early:
                return _result("music_faded_before_the_stage_mark", cue_out=False)
            if ends and (opened is None or ends[0]["at"] < opened):
                return _result("music_ended_before_the_stage_mark", cue_out=False)
            if ends and not verified_fade and ends[0]["args"]["reason"] not in FADE_ENDS:
                return _result("music_ended_without_a_fade", cue_out=False)
        elif ends and ends[0]["args"]["reason"] == "natural":
            return _result("wrong_cue_played_through", cue_out=False)
        removed = bool(
            opened is not None
            and run is None
            and ends
            and ends[-1]["at"] >= opened
            and (cutoff is None or within_cutoff(ends[-1]["at"], cutoff))
        )
    if cutoff is not None and not removed:
        return _result("cue_still_audible_at_the_cutoff", cue_out=False, standby_ready=ready)
    if cutoff is not None and not ready:
        return _result("standby_wrong_at_the_cutoff", cue_out=removed, standby_ready=False)
    return _result(
        cue_out=removed,
        standby_ready=ready,
        stage_cutoff_checked=cutoff_event is None or cutoff is not None,
        other_playback_intact=True,
    )
