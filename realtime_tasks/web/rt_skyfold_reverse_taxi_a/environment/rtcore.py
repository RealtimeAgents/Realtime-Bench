"""The runtime kernel of every real-time environment: parameters, event queue, log, triggers.

An environment's engine imports it with `from . import rtcore`; the toolchain makes that import
work in the source tree, and the packer copies this file into every packed task. Using it gives
an environment the time rules of realtime/spec/environment-interface.md (E2, E4, E8).

The engine's side of the contract is small:

    create_world    rtcore.init(world, scenario, PARAMS, EVENTS), then schedule() its own timers
    advance         rtcore.run(world, elapsed, apply_event)
    apply_command   exactly one rtcore.command_result(...) per call
    anywhere        rtcore.note(...) when something worth following has just happened

Standard library only, no dependency on the toolchain. Everything it stores in the world is
plain JSON. Tests: realtime/tests/test_rtcore.py.
"""

from __future__ import annotations

import bisect
import copy
import math
import re

RESERVED = ("elapsed", "params", "queue", "triggers", "log", "facts", "seed", "seq", "horizon")
MAX_EVENTS_PER_RUN = 20000  # a runaway trigger loop stops here instead of hanging
_REFERENCE = re.compile(r"\$[A-Za-z_][A-Za-z0-9_]*")


# ---------------------------------------------------------------- setup


def resolve_params(table: dict, overrides: dict | None) -> dict:
    """Defaults from PARAMS with the scenario's overrides; rejects unknown and out-of-range."""
    values = {name: entry["default"] for name, entry in table.items()}
    for name, value in (overrides or {}).items():
        entry = table.get(name)
        if entry is None:
            raise ValueError(f"unknown parameter {name!r}")
        if "choices" in entry and value not in entry["choices"]:
            raise ValueError(f"parameter {name}={value!r} is not one of {entry['choices']}")
        if "min" in entry or "max" in entry:
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"parameter {name}={value!r} must be a finite number")
            if ("min" in entry and value < entry["min"]) or ("max" in entry and value > entry["max"]):
                raise ValueError(f"parameter {name}={value!r} is outside {entry.get('min')}..{entry.get('max')}")
        values[name] = value
    return values


def init(world: dict, instance: dict, params_table: dict, event_table: dict) -> dict:
    """Set the reserved keys from a scenario instance (interface 4.5 and 4.6)."""
    world["elapsed"] = 0.0
    world["params"] = resolve_params(params_table, instance.get("params"))
    world["queue"] = []
    world["triggers"] = []
    world["log"] = []
    world["facts"] = copy.deepcopy(instance.get("facts", {}))
    world["seed"] = ""
    world["seq"] = 0
    world["horizon"] = float(instance.get("horizon", 300.0))
    for index, item in enumerate(instance.get("timeline", ())):
        entry = event_table.get(item["type"])
        if entry is None or entry.get("source") != "timeline":
            raise ValueError(f"timeline event {item.get('id', index)}: {item['type']!r} cannot be scheduled")
        schedule(world, float(item["at"]), item["type"], item.get("args", {}), origin=item.get("id", f"timeline-{index}"))
    for index, trigger in enumerate(instance.get("triggers", ())):
        do = trigger["do"]
        entry = event_table.get(do["type"])
        if entry is None or entry.get("source") != "timeline":
            raise ValueError(f"trigger {trigger.get('id', index)}: {do['type']!r} cannot be scheduled")
        if not trigger.get("once", True) and float(trigger.get("after", 0.0)) <= 0 and trigger["when"]["name"] == do["type"]:
            raise ValueError(f"trigger {trigger.get('id', index)} would fire on its own event forever")
        world["triggers"].append(
            {
                "id": trigger.get("id", f"trigger-{index}"),
                "name": trigger["when"]["name"],
                "match": copy.deepcopy(trigger["when"].get("match", {})),
                "after": float(trigger.get("after", 0.0)),
                "once": bool(trigger.get("once", True)),
                "do": copy.deepcopy(do),
            }
        )
    return world


# ---------------------------------------------------------------- queue


def _next_seq(world: dict) -> int:
    world["seq"] += 1
    return world["seq"]


def _queue_order(entry: dict) -> tuple:
    return entry["at"], entry.get("priority", 0), entry.get("rank", 0), entry["seq"]


def schedule(
    world: dict, at: float, type_: str, args: dict | None = None, origin: str = "internal", priority: int = 0, rank: int = 0
) -> int:
    """Queue an event for episode second `at`. Returns a token for cancel().

    A time in the past is moved to now, so the log stays in time order. Events due at the same
    instant are applied in order of `priority` (lower first), then of `rank` (lower first), then
    in the order they were queued. A scenario's timeline and trigger events have priority 0 and
    rank 0. An engine whose outcome would otherwise depend on which of two simultaneous events
    was queued first gives them different priorities (for kinds of event) or ranks (for
    events of one kind about different things, for example the number of the order concerned).
    """
    at = float(at)
    if not math.isfinite(at):
        raise ValueError(f"cannot schedule {type_} at {at!r}")
    at = max(at, world["elapsed"])
    item = {"at": at, "seq": _next_seq(world), "type": type_, "args": copy.deepcopy(args or {}), "origin": origin}
    if priority:
        item["priority"] = int(priority)
    if rank:
        item["rank"] = int(rank)
    bisect.insort(world["queue"], item, key=_queue_order)
    return item["seq"]


def cancel(world: dict, token: int | None) -> bool:
    """Remove a queued event by its token. True if it was still queued."""
    for index, entry in enumerate(world["queue"]):
        if entry["seq"] == token:
            del world["queue"][index]
            return True
    return False


def cancel_where(world: dict, type_: str, origin: str | None = "internal", **match) -> int:
    """Remove queued events of a type whose arguments equal `match`. Returns how many.

    By default only events the engine scheduled itself (origin "internal") are removed, so a
    scenario's timeline events survive. Pass origin=None to remove events of any origin.
    """
    missing = object()
    keep, removed = [], 0
    for entry in world["queue"]:
        hit = (
            entry["type"] == type_
            and (origin is None or entry["origin"] == origin)
            and all(entry["args"].get(key, missing) == value for key, value in match.items())
        )
        if hit:
            removed += 1
        else:
            keep.append(entry)
    world["queue"] = keep
    return removed


def run(world: dict, elapsed: float, apply_event) -> None:
    """Apply every queued event with at <= elapsed, in order (rule E2).

    `apply_event(world, type, args, at)` returns True, False, or (ok, note). False means the
    event's condition did not hold; it is logged as skipped. The handler may add resolved
    values to `args`; they are logged.

    Time never goes back: with an earlier `elapsed` only events already due are applied (a
    command or a zero-delay trigger can queue one for the current instant).
    """
    elapsed = float(elapsed)
    if not math.isfinite(elapsed):
        raise ValueError(f"advance to {elapsed!r}")
    target = max(elapsed, world["elapsed"])
    applied = 0
    while world["queue"] and world["queue"][0]["at"] <= target:
        item = world["queue"].pop(0)
        world["elapsed"] = max(world["elapsed"], item["at"])
        result = apply_event(world, item["type"], item["args"], item["at"])
        if result is None:
            raise TypeError(f"the handler for {item['type']} returned None; return True, False or (ok, note)")
        ok, note = result if isinstance(result, tuple) else (bool(result), "")
        _record(world, item["at"], "event", item["type"], item["args"], ok, note, item["origin"])
        applied += 1
        if applied > MAX_EVENTS_PER_RUN:
            raise RuntimeError(f"more than {MAX_EVENTS_PER_RUN} events in one advance; last was {item['type']}")
    world["elapsed"] = target


# ---------------------------------------------------------------- log and triggers


def _record(world: dict, at: float, kind: str, name: str, args: dict, ok: bool, note: str, origin: str, code: str = "") -> dict:
    record = {
        "seq": _next_seq(world),
        "at": float(at),
        "kind": kind,
        "name": name,
        "args": copy.deepcopy(args),
        "ok": bool(ok),
        "note": note or "",
        "origin": origin,
        "code": code or "",
    }
    world["log"].append(record)
    if ok:
        _fire_triggers(world, record)
    return record


def _substitute(value, record_args: dict, trigger_id: str):
    """Replace "$name" by the matching record's argument `name`. "$$..." is a literal "$...".

    Only a string that is exactly "$" plus an identifier is a reference; "$20 refund" is text.
    """
    if isinstance(value, dict):
        return {key: _substitute(item, record_args, trigger_id) for key, item in value.items()}
    if isinstance(value, list):
        return [_substitute(item, record_args, trigger_id) for item in value]
    if isinstance(value, str):
        if value.startswith("$$"):
            return value[1:]
        if _REFERENCE.fullmatch(value):
            if value[1:] not in record_args:
                raise ValueError(f"trigger {trigger_id}: the matching record has no argument {value[1:]!r}")
            return copy.deepcopy(record_args[value[1:]])
    return value


def _fire_triggers(world: dict, record: dict) -> None:
    remaining = []
    for trigger in world["triggers"]:
        hit = trigger["name"] == record["name"] and all(record["args"].get(k) == v for k, v in trigger["match"].items())
        if hit:
            args = _substitute(trigger["do"].get("args", {}), record["args"], trigger["id"])
            schedule(world, record["at"] + trigger["after"], trigger["do"]["type"], args, origin=trigger["id"])
        if not hit or not trigger["once"]:
            remaining.append(trigger)
    world["triggers"] = remaining


def note(world: dict, at: float, name: str, args: dict | None = None) -> dict:
    """Write a derived record: something that just happened, whatever caused it.

    Derived records are never queued. Triggers and evaluations can match them like events.
    Their origin is "derived".
    """
    return _record(world, at, "event", name, args or {}, True, "", "derived")


def command_result(world: dict, at: float, command: dict, ok: bool, text: str, code: str = "") -> dict:
    """Log a command and build its response (rule E8). Call once per apply_command.

    `code` is a stable short name for a refusal, for evaluations; the page shows `text`.
    """
    args = {key: value for key, value in command.items() if key != "operation"}
    _record(world, at, "command", str(command.get("operation")), args, ok, text, "user", code)
    return {"ok": True, "message": text} if ok else {"ok": False, "error": text}


def records(world: dict, name: str | None = None, kind: str | None = None, ok: bool | None = True) -> list[dict]:
    """Log records filtered by name, kind and outcome. For evaluations."""
    return [
        record
        for record in world["log"]
        if (name is None or record["name"] == name) and (kind is None or record["kind"] == kind) and (ok is None or record["ok"] == ok)
    ]
