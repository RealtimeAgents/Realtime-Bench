"""The ``realtime`` task adapter: Realtime-Bench's web tasks as tide tasks.

Every web task runs against one task server, the Flask app in web/app.py, which owns the task's
clock and world state while the page in the sandbox's Chrome renders it; stale screenshots and
delayed actions then differ materially from acting on the live page. The server runs in its own
image (web/image/realtime.def) as the lane's task container, on the lane's task port: tide names
both for each trial (``TIDE_TASK_CONTAINER``, ``TIDE_TASK_PORT``) and stops the container after
the episode.

Each provision starts a fresh container, resets one server-side episode and keeps its opaque
episode id. Actions taken in the browser hit the server's API; verify only reads the evaluator
endpoint and never changes task state. Under the token clock the server's world advances by
frames, and the page is polled until it renders the server's frame (cdp_sync_realtime_frame);
a GUI action keeps logical time frozen until any business request it caused completes (the
action barrier). Under a world tempo tide advances the server alone, at the tempo's rate
(pace_clock), and the page shows it at its own polls (cdp_pace_realtime_page).

A task package is realtime_tasks/web/<task id>/: its definition in task.toml, the instruction, its
environment (page, engine) and its success criterion in tests/evaluation.py.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from urllib.error import URLError

import requests
from tide.sandbox import apptainer
from tide.sandbox.actions import LANE_PORTS, isolated_task_port
from tide.sandbox.apptainer import ImageSpec
from tide.sandbox.browser.cdp import client_for
from tide.sandbox.browser.clock import (
    RENDER_FENCE_EXPRESSION,
    await_render_fence,
    captured_frame_has_render_fence,
    cdp_install_document_script,
)
from tide.tasks.adapters import TaskAdapter, TaskSource
from tide.tasks.contract import Capabilities, Task

from realtime_tasks.registry import TASK_CONFIG, TASK_ROOT, load_definition

_WEB = TASK_ROOT / "web"

# The task server's image. It holds realtime_tasks whole and builds in the directory that holds
# it; RT_SUITE_IMAGE may name a prebuilt SIF instead.
IMAGE = ImageSpec(
    name="realtime",
    definition=_WEB / "image" / "realtime.def",
    context=TASK_ROOT.parent,
    sources=(TASK_ROOT,),
    env="RT_SUITE_IMAGE",
)

# The base debugging port of the Chrome that shows a web task's page; each lane adds its offset.
DBG_PORT = 9234
_BACKENDS = {"product", "configured", "bespoke"}


# ---- the task server ------------------------------------------------------------------------


def container() -> str:
    """The lane's task container, which tide names for the trial and stops after it."""
    return os.environ.get("TIDE_TASK_CONTAINER", "tide-task")


def host_port() -> int:
    """The lane's task port, which tide names for the trial."""
    port = os.environ.get("TIDE_TASK_PORT")
    return int(port) if port else isolated_task_port(LANE_PORTS["TIDE_TASK_PORT"])


def host_app() -> str:
    return f"http://localhost:{host_port()}"


def boot() -> bool:
    """Start the task server in a fresh container; whether it answers within 30 s."""
    image = apptainer.build_image(IMAGE)
    apptainer.start_instance(container(), image, environment={"RT_SUITE_PORT": str(host_port())})
    for _ in range(60):
        try:
            if requests.get(f"{host_app()}/health", timeout=2).status_code == 200:
                return True
        except requests.RequestException:
            pass
        time.sleep(0.5)
    return False


def reset(scenario: str, seed: int = 42) -> dict:
    """Open a fresh episode and return its full descriptor.

    The response carries ``episode``, ``generation`` and the per-episode ``control_token`` that
    authorizes the harness-only ``/api/restart`` re-arm. The token is surfaced ONLY here (the harness
    calls this from the host) and is never rendered into the page or exposed by ``/state``, so a model
    driving the browser cannot forge a restart to wipe its own failed attempts.
    """
    response = requests.post(f"{host_app()}/api/reset/{scenario}", json={"seed": seed}, timeout=8)
    response.raise_for_status()
    return response.json()


def restart(
    scenario: str, episode: str, control_token: str | None = None, hold: bool = False
) -> str:
    """Restart an already-open episode's clock/state while preserving its browser URL id.

    ``control_token`` is the per-episode authorization returned by :func:`reset`; the app rejects a
    restart without it (403), which is what stops a model from re-arming the clock itself.
    """
    payload = {"episode": episode, "hold": hold}
    if control_token is not None:
        payload["control_token"] = control_token
    if scenario.startswith("rt_"):
        generation = state(scenario, episode).get("generation")
        if type(generation) is not int:
            raise RuntimeError("Could not read the current realtime generation before restart")
        payload["generation"] = generation
    response = requests.post(f"{host_app()}/api/restart/{scenario}", json=payload, timeout=8)
    response.raise_for_status()
    returned = response.json()["episode"]
    if returned != episode:
        raise RuntimeError(f"realtime restart changed episode id: {episode!r} -> {returned!r}")
    return returned


def start(scenario: str, episode: str, control_token: str) -> dict:
    """Start the world clock of an episode restarted with ``hold=True``."""
    generation = state(scenario, episode).get("generation")
    response = requests.post(
        f"{host_app()}/api/start/{scenario}",
        json={"episode": episode, "control_token": control_token, "generation": generation},
        timeout=8,
    )
    response.raise_for_status()
    return response.json()


def configure_clock(scenario: str, episode: str, control_token: str, fps: float) -> dict:
    response = requests.post(
        f"{host_app()}/api/clock/{scenario}/configure",
        json={"episode": episode, "control_token": control_token, "fps": fps},
        timeout=8,
    )
    response.raise_for_status()
    return response.json()


def advance_clock(scenario: str, episode: str, control_token: str, frames: float = 1) -> dict:
    response = requests.post(
        f"{host_app()}/api/clock/{scenario}/advance",
        json={"episode": episode, "control_token": control_token, "frames": frames},
        timeout=8,
    )
    response.raise_for_status()
    return response.json()


def page_url(scenario: str, episode: str) -> str:
    return f"{host_app()}/{scenario}?episode={episode}"


def state(scenario: str, episode: str) -> dict:
    try:
        response = requests.get(
            f"{host_app()}/api/{scenario}/state", params={"episode": episode}, timeout=8
        )
        if response.status_code == 200:
            return response.json()
        return {"ok": False, "error": f"state returned HTTP {response.status_code}"}
    except requests.RequestException as exc:
        return {"ok": False, "error": str(exc)}


def evaluation(scenario: str, episode: str, generation: int | None = None) -> dict:
    try:
        params = {"episode": episode}
        if generation is not None:
            params["generation"] = generation
        response = requests.get(f"{host_app()}/api/evaluation/{scenario}", params=params, timeout=8)
        if response.status_code == 200:
            return response.json()
        return {"resolved": False, "error": f"evaluation returned HTTP {response.status_code}"}
    except requests.RequestException as exc:
        return {"resolved": False, "error": str(exc)}


def env_events(scenario: str, episode: str, control_token: str) -> dict:
    """What happened in the task's world, by world second (``at``): messages, data changes, and the
    commands the page sent (environment/rtcore.py). A log that cannot be read says so and never
    fails the run: no score depends on it."""
    try:
        response = requests.post(
            f"{host_app()}/api/events/{scenario}",
            json={"episode": episode, "control_token": control_token},
            timeout=8,
        )
        if response.status_code != 200:
            return {"records": None, "error": f"events returned HTTP {response.status_code}"}
        found = response.json()
        return {key: found[key] for key in ("clock", "wall_started", "records")}
    except (requests.RequestException, KeyError, ValueError) as exc:
        return {"records": None, "error": repr(exc)}


# ---- the page's runtime over CDP (web/static/realtime-runtime.js) ---------------------------


def cdp_pace_realtime_page(dbg_port, tempo):
    """Under a world tempo, have the task page poll its server as often in world time as it does
    without one. The page reads its runtime's ``pollMs`` before every wait, so scaling it is all it
    takes: on the runtime of the page open now, and on that of every page loaded later when it
    publishes itself."""
    source = f"""(() => {{
      let runtime = globalThis.__realtimeRuntime;
      const pace = value => {{ value.pollMs /= {tempo:g}; }};
      if (runtime) pace(runtime);
      Object.defineProperty(globalThis, '__realtimeRuntime', {{
        configurable: true,
        get: () => runtime,
        set: value => {{ pace(value); runtime = value; }},
      }});
    }})()"""
    cdp_install_document_script(dbg_port, source)
    client_for(dbg_port).evaluate(source)


def cdp_sync_realtime_frame(dbg_port, benchmark_frame, url_contains, fence=True):
    """Make the page poll the server, require it to show ``benchmark_frame``, and wait for the
    compositor to publish a render fence drawn after it; without ``fence``, leave the page
    unmarked and the browser to show it when it draws next."""
    client = client_for(dbg_port, target_hint=url_contains)
    expected = float(benchmark_frame)
    expression = """(async () => {
      const runtime = globalThis.__realtimeRuntime;
      if (!runtime) throw new Error('realtime runtime is not ready');
      await runtime.poll();
      const state = runtime.state || {};
      return {benchmark_frame: state.benchmark_frame,
              generation: state.generation, version: state.version};
    })()"""
    with client.transaction():
        observed = client.evaluate(expression)
        if not isinstance(observed, dict):
            # RuntimeError: _sync_browser_frame retries it.
            raise RuntimeError("realtime poll barrier failed")  # noqa: TRY004
        observed_frame = observed.get("benchmark_frame")
        if not isinstance(observed_frame, (int, float)) or abs(observed_frame - expected) > 1e-9:
            raise RuntimeError(
                f"browser rendered benchmark frame {observed_frame!r}, expected {expected!r}"
            )
        if not fence:
            return {"ok": True, "benchmark_frame": expected, "observed": observed}
        fence = client.evaluate(RENDER_FENCE_EXPRESSION, await_promise=False)
        if not isinstance(fence, dict):
            raise RuntimeError("realtime render fence installation failed")  # noqa: TRY004
        data = await_render_fence(
            client, fence, "realtime compositor did not publish the render fence"
        )
    return {
        "ok": True,
        "benchmark_frame": expected,
        "observed": observed,
        "compositor_committed": True,
        "compositor_frame_bytes": len(data),
        "render_fence": fence,
    }


def cdp_realtime_action_barrier_snapshot(dbg_port, url_contains):
    """Capture browser-side input/business counters immediately before desktop GUI dispatch."""
    client = client_for(dbg_port, target_hint=url_contains)
    expression = """(() => {
      const runtime = globalThis.__realtimeRuntime;
      if (!runtime) throw new Error('realtime runtime is not ready');
      return runtime.actionBarrierSnapshot();
    })()"""
    snapshot = client.evaluate(expression, timeout=8)
    if not isinstance(snapshot, dict):
        raise TypeError("realtime action barrier did not return a snapshot")
    for key in (
        "input_event_sequence",
        "business_action_started",
        "business_action_completed",
    ):
        value = snapshot.get(key)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise TypeError(f"realtime action barrier returned invalid {key}: {value!r}")
    return snapshot


def cdp_wait_realtime_action_barrier(dbg_port, url_contains, snapshot):
    """Wait for the dispatched desktop event and any resulting server mutation to finish."""
    client = client_for(dbg_port, target_hint=url_contains)
    baseline = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), allow_nan=False)
    expression = f"""(async () => {{
      const runtime = globalThis.__realtimeRuntime;
      if (!runtime) throw new Error('realtime runtime is not ready');
      return await runtime.waitForActionBarrier({baseline});
    }})()"""
    result = client.evaluate(expression, timeout=8)
    if not isinstance(result, dict) or result.get("ok") is not True:
        raise RuntimeError(f"realtime action completion barrier failed: {result!r}")
    return result


# ---- the task -------------------------------------------------------------------------------


class RealtimeTask(Task):
    """One web task: a scenario of the task server, shown in the sandbox's Chrome."""

    source_id = "local stateful realtime SaaS simulation"

    def __init__(self, task_id: str, scenario: str, prompt: str):
        self.task_id = task_id
        self.scenario = scenario
        self.prompt = prompt
        # The Chrome tide opens the page in; each lane adds its offset.
        self.dbg_port = isolated_task_port(DBG_PORT)
        self._episode = None
        self._control_token = None

    @property
    def page_target_hint(self) -> str:
        """The scenario's page, /<scenario>?episode=..., among Chrome's targets."""
        return self.scenario

    def _page(self) -> str:
        return f"/{self.scenario}?episode={self._episode}"

    def description(self):
        return self.prompt

    def provision(self):
        if not boot():
            raise RuntimeError("The realtime task service did not become ready")
        opened = reset(self.scenario, self.seed)
        if opened.get("seed") != self.seed:
            raise RuntimeError(f"web app applied seed {opened.get('seed')!r}, expected {self.seed}")
        self.applied_seed = opened["seed"]
        self._episode = opened["episode"]
        # Harness-only restart authorization (see reset). Held here so reset_episode()
        # can re-arm the clock; never surfaced to the model.
        self._control_token = opened.get("control_token")
        return page_url(self.scenario, self._episode)

    def reset_episode(self):
        """Restart a held episode immediately before the agent's first tick.

        provision() must open the page before model loading, but these tasks expose their decisive
        event after only 3–8 seconds. Restarting in-place after agent.initialize prevents model-load
        time from consuming the action window; the opaque episode id stays unchanged, so the already
        open browser automatically observes the fresh state on its next poll. World time stays at
        zero until start_episode() (wall clock) or the token clock is configured.
        """
        if not self._episode:
            raise RuntimeError("task has not been provisioned")
        restart(self.scenario, self._episode, self._control_token, hold=True)
        return {"episode": self._episode, "scenario": self.scenario}

    def start_episode(self):
        if (getattr(self, "_clock_config", {}) or {}).get("mode") == "token":
            return super().start_episode()
        if not self._episode:
            raise RuntimeError("task has not been provisioned")
        origin = time.time()
        started = start(self.scenario, self._episode, self._control_token)
        if started.get("already_started"):
            raise RuntimeError("realtime episode was already running before start_episode()")
        return {"clock_origin": origin, "start_hold": True}

    def _sync_browser_frame(self, benchmark_frame: float) -> dict:
        """Poll/render the exact server frame, then wait for a compositor commit; under a world
        tempo, whose captures wait for none, only the first."""
        last_error = None
        for _ in range(30):
            try:
                return cdp_sync_realtime_frame(
                    self.dbg_port, benchmark_frame, self._page(), fence=self.tempo is None
                )
            # A RuntimeError is a frame not rendered yet; a URLError, Chrome's debugging port
            # refusing the target list (tide/sandbox/browser/cdp.py page_targets).
            except (RuntimeError, URLError) as exc:
                last_error = exc
                time.sleep(0.1)
        raise RuntimeError(
            f"realtime browser did not render benchmark frame {benchmark_frame}: {last_error}"
        )

    def begin_gui_action(self) -> dict:
        """Latch browser counters before the desktop input is dispatched."""
        return cdp_realtime_action_barrier_snapshot(self.dbg_port, self._page())

    def complete_gui_action(self, snapshot: dict) -> dict:
        """Keep logical time frozen until any business request caused by the input completes."""
        return cdp_wait_realtime_action_barrier(self.dbg_port, self._page(), snapshot)

    def activate_clock(self):
        snapshot = super().activate_clock()
        if snapshot["mode"] == "token":
            configured = configure_clock(
                self.scenario, self._episode, self._control_token, snapshot["fps"]
            )
            if self.tempo is not None:
                cdp_pace_realtime_page(self.dbg_port, self.tempo)
            self._last_clock_advance = {
                **configured,
                "browser": self._sync_browser_frame(configured["frame"]),
            }
        return self.clock_snapshot()

    def advance_clock(self, frames: float = 1):
        before = self.clock_snapshot()
        if before["mode"] == "token":
            advanced = advance_clock(self.scenario, self._episode, self._control_token, frames)
            self._last_clock_advance = {
                **{key: value for key, value in advanced.items() if key != "state"},
                "browser": self._sync_browser_frame(advanced["frame"]),
            }
        return super().advance_clock(frames)

    def pace_clock(self, frames: float):
        """Advance the task server alone, under a world tempo: the page shows the new state at its
        next poll, as on the wall clock."""
        advanced = advance_clock(self.scenario, self._episode, self._control_token, frames)
        self._last_clock_advance = {key: value for key, value in advanced.items() if key != "state"}
        return super().advance_clock(frames)

    def render_current_frame(self):
        """Poll and commit action-updated UI at the current benchmark frame."""
        snapshot = self.clock_snapshot()
        if snapshot["mode"] == "token":
            self._last_clock_advance = {
                **snapshot,
                "render_only": True,
                "browser": self._sync_browser_frame(snapshot["frame"]),
            }
        return self.clock_snapshot()

    def captured_frame_is_current(self, screenshot: bytes) -> bool:
        """Require the desktop capture to contain the latest realtime render fence."""
        browser = (getattr(self, "_last_clock_advance", {}) or {}).get("browser") or {}
        return captured_frame_has_render_fence(screenshot, browser.get("render_fence"))

    def evaluation_snapshot(self):
        if not self._episode:
            raise RuntimeError("task has not been provisioned")
        current = state(self.scenario, self._episode)
        return {
            "kind": "realtime",
            "scenario": self.scenario,
            "episode": self._episode,
            "state": current,
            "evaluation": evaluation(self.scenario, self._episode, current.get("generation")),
            "env_events": env_events(self.scenario, self._episode, self._control_token),
        }

    def episode_over(self):
        """Return the server-owned reason for a completed or irreversibly failed task."""
        if not self._episode:
            return False
        current = state(self.scenario, self._episode)
        if current.get("ok") is False:
            raise RuntimeError(f"realtime state backend unavailable: {current.get('error')}")
        if current.get("resolved") is True:
            return "task_success"
        return current.get("terminal_reason") or False

    def evaluate_snapshot(self, snapshot):
        result = dict(snapshot.get("evaluation") or {})
        result.setdefault("resolved", False)
        result["evaluation_version"] = 4
        result["evaluated_from_snapshot"] = True
        return result

    def verify(self):
        return self.evaluate_snapshot(self.evaluation_snapshot())


class RealtimeAdapter(TaskAdapter):
    """Builds a RealtimeTask from a web package."""

    categories = frozenset({"realtime"})
    capabilities = Capabilities(
        # reset_episode() restarts the server's episode held, and start_episode() starts its
        # world clock after every setup step.
        reset_then_start=True,
        # The page renders the held, restarted state within this long.
        reset_render_wait_s=0.45,
        # The server keeps the episode across a reload, but the page's action barrier
        # (static/realtime-runtime.js) goes while the harness waits on it.
        reload_discards_episode=True,
        # The server's world can be held and advanced by frames.
        pause=True,
        advance=True,
    )

    def load_task(self, source: TaskSource) -> RealtimeTask:
        path = source.directory / TASK_CONFIG
        definition = load_definition(path)
        if definition.get("backend") not in _BACKENDS:
            raise ValueError(f"{path}: unknown web backend {definition.get('backend')!r}")
        scenario = definition.get("scenario")
        if scenario != source.task_id:
            raise ValueError(f"{path} declares scenario {scenario!r}, expected {source.task_id!r}")
        description = definition.get("description")
        if not isinstance(description, str) or not description.strip():
            raise ValueError(f"{path} description must be a non-empty string")
        return RealtimeTask(source.task_id, scenario, definition["prompt"].strip())

    def execution_sources(self) -> tuple[Path, ...]:
        return (
            Path(__file__),
            TASK_ROOT / "registry.py",
            _WEB / "app.py",
            _WEB / "verifier.py",
            _WEB / "engines",
            _WEB / "static",
            _WEB / "image",
        )

    def ports(self) -> tuple[int, ...]:
        # The task server's port is tide's lane port TIDE_TASK_PORT.
        return (DBG_PORT,)

    def images(self) -> tuple[ImageSpec, ...]:
        return (IMAGE,)
