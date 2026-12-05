"""The ``desktop`` task adapter: a task server scenario played in a desktop program.

A desktop task is a web-family package (realtime_tasks/web/<task id>/) whose interface is a Qt
client instead of a page: its task.toml names ``[metadata] client`` (the client's module, for
example environment/desktop/main.py) and ``[metadata.tide] adapter = "desktop"``. The world, its
clock and the evaluation are the task server's, exactly as for a web task, so everything the web
adapter does with the server is reused (realtime_tasks/web/adapter.py).

What differs is the client:

- The task container's image (image/desktop.def) holds the task server and Qt. After the server
  has opened the episode, ``provision`` starts the client in that container with the lane's
  DISPLAY; it draws on the sandbox's desktop. No Chrome is opened (provision returns no URL), and
  tide's scene capture is the desktop screenshot alone (no debugging port).
- The clocks keep the web adapter's contract through the client's control server
  (rtdesk/control.py) on the lane's control port instead of CDP: the token clock's frame sync
  (poll, the frame's state, a paint, the render fence that tide finds in the screenshot) and the
  action barrier (input observed, the business requests it started completed). On the wall clock
  the client polls every 500 ms, as the page does.
"""

from __future__ import annotations

import shlex
import subprocess
import time
from pathlib import Path

import requests
from tide.sandbox import apptainer
from tide.sandbox.actions import isolated_task_port
from tide.sandbox.apptainer import ImageSpec
from tide.tasks.adapters import TaskAdapter, TaskSource

from realtime_tasks.registry import TASK_CONFIG, TASK_ROOT, load_definition
from realtime_tasks.web import adapter as web

_DESKTOP = TASK_ROOT / "desktop"

# The task container's image: the task server and Qt. It holds realtime_tasks whole, like the web
# tasks' image; RT_DESKTOP_IMAGE may name a prebuilt SIF instead.
IMAGE = ImageSpec(
    name="desktop",
    definition=_DESKTOP / "image" / "desktop.def",
    context=TASK_ROOT.parent,
    sources=(TASK_ROOT,),
    env="RT_DESKTOP_IMAGE",
)

# The base port of the client's control server; each lane adds its offset.
CONTROL_PORT = 9236
# Where the image holds realtime_tasks (image/desktop.def %files).
_IMAGE_TASK_ROOT = "/app/realtime_tasks"
CLIENT_START_S = 30.0


class DesktopTask(web.RealtimeTask):
    """One desktop task: a scenario of the task server, shown by its Qt client."""

    source_id = "local stateful realtime desktop simulation"
    image = IMAGE

    def __init__(self, task_id: str, scenario: str, prompt: str, client: str):
        super().__init__(task_id, scenario, prompt)
        # No Chrome: tide's capture takes the desktop screenshot alone.
        self.dbg_port = None
        self.control_port = isolated_task_port(CONTROL_PORT)
        self.client = client

    @property
    def page_target_hint(self) -> str:
        return ""

    # ---- the client -------------------------------------------------------------------------

    def _control(self, method: str, path: str, body: dict | None = None, timeout: float = 10):
        response = requests.request(
            method, f"http://127.0.0.1:{self.control_port}{path}", json=body, timeout=timeout
        )
        data = response.json()
        if response.status_code != 200 or data.get("ok") is False:
            raise RuntimeError(f"desktop client {path}: HTTP {response.status_code} {data}")
        return data

    def _start_client(self) -> None:
        args = [
            "python",
            "-m",
            "realtime_tasks.desktop.rtdesk.launch",
            "--server",
            f"http://127.0.0.1:{web.host_port()}",
            "--scenario",
            self.scenario,
            "--episode",
            self._episode,
            "--control-port",
            str(self.control_port),
            "--client",
            f"{_IMAGE_TASK_ROOT}/web/{self.task_id}/{self.client}",
        ]
        line = f"cd /app && nohup {shlex.join(args)} </dev/null >/tmp/rtdesk-client.log 2>&1 &"
        subprocess.run(
            apptainer.exec_command(web.container(), ["sh", "-c", line]),
            check=True,
            capture_output=True,
            timeout=60,
        )
        deadline = time.monotonic() + CLIENT_START_S
        last = None
        while time.monotonic() < deadline:
            try:
                self._control("GET", "/health", timeout=2)
                return
            except (requests.RequestException, RuntimeError, ValueError) as error:
                last = error
                time.sleep(0.25)
        log = subprocess.run(
            apptainer.exec_command(web.container(), ["tail", "-n", "40", "/tmp/rtdesk-client.log"]),
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
        ).stdout
        raise RuntimeError(f"the desktop client did not start: {last}\n{log}")

    def provision(self):
        super().provision()
        self._start_client()
        # tide opens no page

    def reset_episode(self):
        result = super().reset_episode()
        # The page shows a restarted episode on its next poll; the client is asked at once.
        self._control("POST", "/poll")
        return result

    def _sync_browser_frame(self, benchmark_frame: float) -> dict:
        """The client polls and paints the exact server frame, then advances its fence."""
        last_error = None
        for _ in range(30):
            try:
                return self._control("POST", "/sync", {"frame": benchmark_frame})
            except (requests.RequestException, RuntimeError, ValueError) as error:
                last_error = error
                time.sleep(0.1)
        raise RuntimeError(
            f"desktop client did not render benchmark frame {benchmark_frame}: {last_error}"
        )

    def begin_gui_action(self) -> dict:
        return self._control("GET", "/barrier")

    def complete_gui_action(self, snapshot: dict) -> dict:
        return self._control("POST", "/barrier/wait", snapshot)


class DesktopAdapter(TaskAdapter):
    """Builds a DesktopTask from a web-family package that names a client."""

    categories = frozenset({"realtime"})
    capabilities = web.RealtimeAdapter.capabilities

    def load_task(self, source: TaskSource) -> DesktopTask:
        path = source.directory / TASK_CONFIG
        definition = load_definition(path)
        if definition.get("backend") != "product":
            raise ValueError(f"{path}: a desktop task's backend must be 'product'")
        scenario = definition.get("scenario")
        if scenario != source.task_id:
            raise ValueError(f"{path} declares scenario {scenario!r}, expected {source.task_id!r}")
        client = definition.get("client")
        if not isinstance(client, str) or not client.endswith(".py"):
            raise ValueError(f"{path}: [metadata] client must name the client's .py module")
        target = (source.directory / client).resolve()
        if not target.is_relative_to(source.directory.resolve()) or not target.is_file():
            raise ValueError(f"{path}: client {client!r} is not a file of the package")
        description = definition.get("description")
        if not isinstance(description, str) or not description.strip():
            raise ValueError(f"{path} description must be a non-empty string")
        return DesktopTask(source.task_id, scenario, definition["prompt"].strip(), client)

    def execution_sources(self) -> tuple[Path, ...]:
        return (*web.RealtimeAdapter().execution_sources(), _DESKTOP)

    def ports(self) -> tuple[int, ...]:
        # The task server's port is tide's lane port TIDE_TASK_PORT.
        return (CONTROL_PORT,)

    def images(self) -> tuple[ImageSpec, ...]:
        return (IMAGE,)
