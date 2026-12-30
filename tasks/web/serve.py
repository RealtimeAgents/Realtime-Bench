# /// script
# requires-python = "==3.12.*"
# dependencies = ["flask==3.1.1"]
# ///
"""Serves the page of one web task for tide, and its world: the task whose folder is $TIDE_TASK.

The world stands at its first second, and takes nothing from the page, until tide says /start. The files
here came from Realtime-Bench's realtime_tasks/web and still import it by that name, so that they can go
back as they are. Here that package is this folder and the one it lies in.
"""

import os
import sys
from copy import deepcopy
from pathlib import Path
from types import ModuleType

from flask import abort, jsonify, request

sys.dont_write_bytecode = True
WEB = Path(__file__).resolve().parent
TASK = Path(os.environ["TIDE_TASK"]).name
package = ModuleType("realtime_tasks")
package.__path__ = [str(WEB.parent), str(WEB)]
sys.modules["realtime_tasks"] = package
# What app.py has for a harness is tide's alone.
os.environ["RT_HARNESS_KEY"] = os.environ["TIDE_KEY"]

from realtime_tasks import registry

# This task alone: the pages of the others are not for whoever does it.
served = {TASK: registry.web_definitions()[TASK]}
registry.web_definitions = lambda: served

from realtime_tasks.web import app as web

engine = web.SCENARIO_ENGINES[TASK]
start_world = web.activate_episode
web.activate_episode = lambda episode: None  # nor does it start when the page opens


@web.app.before_request
def keep_to_tide_and_to_the_start():
    if request.endpoint in ("begin", "start", "look", "verdict"):
        if request.headers.get("Authorization") != f"Bearer {os.environ['TIDE_KEY']}":
            abort(404)
    elif request.endpoint == "api_scenario_action" and not web.EPISODES[TASK]["opened"]:
        return jsonify(ok=False, error="This operation is not available yet."), 409


def judged(episode):
    """What the task says of the world, and what happened in it, as it was when it was first asked."""
    if "judged" not in episode:
        verdict = {**engine.evaluation(episode), "seed": episode["seed"]}
        episode["judged"] = {"verdict": verdict, "events": deepcopy(episode["world"]["log"])}
    return episode["judged"]


@web.app.post("/begin")
def begin():
    episode = web.EPISODES[TASK] = engine.reset(seed=request.json["seed"])
    return jsonify(path=f"/{TASK}?episode={episode['episode']}", seed=episode["seed"])


@web.app.post("/start")
def start():
    with web.LOCK:
        start_world(web.EPISODES[TASK])
    return jsonify(ok=True)


@web.app.get("/look")
def look():
    episode = web.EPISODES[TASK]
    with web.LOCK, web.episode_engine_clock(engine, episode):
        state = engine.state(episode)
        if state["resolved"] or state["terminal_reason"]:
            judged(episode)
    return jsonify(resolved=state["resolved"], terminal_reason=state["terminal_reason"])


@web.app.get("/verdict")
def verdict():
    with web.LOCK:
        return jsonify(judged(web.EPISODES[TASK]))


web.app.run("127.0.0.1", int(os.environ["TIDE_PORT"]), threaded=True)
