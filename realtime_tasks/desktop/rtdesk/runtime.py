"""The desktop client's runtime: what static/realtime-runtime.js is to a web task's page.

A desktop task's client is a Qt program that renders the task server's polled state and sends
commands to it, exactly as the page does: the world and its clock live in the server alone. The
runtime keeps the same harness contract as the page's runtime, so every clock tide offers works:

- **poll**: GET /api/<scenario>/state every ``poll_ms`` (500 ms, as the page), and whenever the
  harness syncs a frame or a command completes. ``accept`` keeps the page's ordering rules
  (generation, version, and the token clock's ``benchmark_frame``).
- **command**: POST /api/<scenario>/action with the generation, version and view token of the last
  poll and a command id; ``send`` repeats a command refused as stale, at most twice, as the
  reference page does.
- **action barrier**: counters of the user's input events (spontaneous Qt input events, the
  equivalent of the page's trusted DOM events) and of business requests started and completed.
- **render fence**: an 8 by 8 square in a window above every other, magenta and cyan in turn, that
  tide finds in the desktop screenshot (tide.sandbox.browser.clock.captured_frame_has_render_fence).

The harness reaches these through the control server (control.py) on the lane's control port.

Rules for a client, which keep a frame a function of the server's frame and the user's input:
read every time-dependent value from the polled state, never from a local clock; no animations,
transitions, blinking or timers other than the runtime's poll.
"""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections.abc import Callable

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QColor, QGuiApplication, QPainter
from PySide6.QtWidgets import QApplication, QWidget

# The input events that count as the user's, as the page counts trusted DOM events.
_INPUT_EVENTS = frozenset(
    {
        QEvent.Type.MouseButtonPress,
        QEvent.Type.MouseButtonRelease,
        QEvent.Type.MouseButtonDblClick,
        QEvent.Type.MouseMove,
        QEvent.Type.KeyPress,
        QEvent.Type.KeyRelease,
        QEvent.Type.Wheel,
        QEvent.Type.ContextMenu,
        QEvent.Type.Drop,
    }
)
FENCE_COLOURS = ((255, 0, 255), (0, 255, 255))
FENCE_SIZE = 8
REQUEST_TIMEOUT_S = 3.0


class _InputCounter(QObject):
    """Counts spontaneous input events (from the window system, not synthesized by the client)."""

    def __init__(self, runtime: Runtime):
        super().__init__()
        self.runtime = runtime

    def eventFilter(self, watched, event):
        if event.type() in _INPUT_EVENTS and event.spontaneous():
            # One physical event is delivered to a window and then to a widget; count it once.
            stamp = (int(event.type()), getattr(event, "timestamp", lambda: 0)())
            if stamp != self.runtime._last_input_stamp:
                self.runtime._last_input_stamp = stamp
                self.runtime.input_event_sequence += 1
                self.runtime.last_input_event = event.type().name
        return False


class Fence(QWidget):
    """The render fence: a window the window manager does not manage, above every other, that
    takes no input."""

    def __init__(self):
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.X11BypassWindowManagerHint
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setGeometry(16, 16, FENCE_SIZE, FENCE_SIZE)
        self.setObjectName("__benchmark_render_fence")
        self.seq = 0
        self.rgb = FENCE_COLOURS[1]

    def advance(self) -> dict:
        self.seq += 1
        self.rgb = FENCE_COLOURS[0] if self.seq % 2 else FENCE_COLOURS[1]
        if not self.isVisible():
            self.show()
        self.raise_()
        self.repaint()
        return {"seq": self.seq, "rgb": list(self.rgb)}

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(*self.rgb))
        painter.end()


class Runtime:
    """One client's connection to its episode on the task server."""

    def __init__(
        self,
        *,
        server: str,
        scenario: str,
        episode: str,
        on_state: Callable[[dict, Runtime], None] | None = None,
        poll_ms: int = 500,
        stale_message: str | None = None,
    ):
        self.server = server.rstrip("/")
        self.scenario = scenario
        self.episode = episode
        self.on_state = on_state
        self.poll_ms = poll_ms
        self.stale_message = stale_message
        self.state: dict | None = None
        self.latest_generation = -1
        self.latest_version = 0
        self.pending = False
        self.error: str | None = None
        # The action barrier's counters (read by the control server's thread).
        self.input_event_sequence = 0
        self.business_action_started = 0
        self.business_action_completed = 0
        self.last_input_event: str | None = None
        self.last_business_outcome: dict | None = None
        self._last_input_stamp = None
        # Every command sent and its answer, for the toolchain's checks (GET /sent).
        self.sent: list[dict] = []
        self._counter = None
        self._timer = None
        self.fence: Fence | None = None
        self.main_thread = threading.main_thread()

    # ---- the server ------------------------------------------------------------------------

    def _request(self, path: str, body: dict | None = None) -> tuple[int, dict]:
        url = f"{self.server}{path}"
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(
            url, data=data, headers={"Content-Type": "application/json"} if data else {}
        )
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_S) as response:
                return response.status, json.loads(response.read() or b"{}")
        except urllib.error.HTTPError as error:
            try:
                return error.code, json.loads(error.read() or b"{}")
            except ValueError:
                return error.code, {"ok": False, "error": f"HTTP {error.code}"}

    def accept(self, state: dict) -> bool:
        """The page runtime's ordering rule (realtime-runtime.js accept)."""
        if not state or not state.get("ok"):
            return False
        generation = state.get("generation", 0)
        if isinstance(state.get("benchmark_frame"), (int, float)):
            if generation < self.latest_generation:
                return False
            self.latest_generation = generation
            self.latest_version = state.get("version", 0)
            return True
        if generation < self.latest_generation:
            return False
        if generation == self.latest_generation and state.get("version", 0) < self.latest_version:
            return False
        if generation > self.latest_generation:
            self.latest_version = 0
        self.latest_generation = generation
        self.latest_version = state.get("version", 0)
        return True

    def poll(self) -> dict | None:
        """Read the episode's state; render it if it is newer. Raises on a failed read."""
        query = urllib.parse.urlencode({"episode": self.episode})
        status, data = self._request(f"/api/{urllib.parse.quote(self.scenario)}/state?{query}")
        if status != 200 or not data.get("ok"):
            raise RuntimeError(data.get("error") or f"state returned HTTP {status}")
        if self.accept(data):
            self.state = data
            if self.on_state is not None:
                self.on_state(data, self)
        return self.state

    def _poll_quietly(self) -> None:
        try:
            self.poll()
            self.error = None
        except (
            RuntimeError,
            OSError,
            ValueError,
        ) as error:  # the next poll tries again, as the page does
            self.error = str(error)

    def new_command_id(self) -> str:
        return str(uuid.uuid4())

    def command(self, command: dict, command_id: str | None = None) -> dict | None:
        """Send one command with the version of the last poll (realtime-runtime.js command)."""
        if self.pending or not self.state or not command:
            return None
        self.pending = True
        self.business_action_started += 1
        sequence = self.business_action_started
        entry = {"command": json.loads(json.dumps(command)), "result": None}
        self.sent.append(entry)
        try:
            status, data = self._request(
                f"/api/{urllib.parse.quote(self.scenario)}/action",
                {
                    "episode": self.episode,
                    "generation": self.state.get("generation"),
                    "version": self.state.get("version"),
                    "view_token": self.state.get("view_token"),
                    "command_id": command_id or self.new_command_id(),
                    "command": command,
                },
            )
            entry["result"] = data
            if status != 200 or not data.get("ok"):
                self.last_business_outcome = {"sequence": sequence, "ok": False, "status": status}
                if data.get("terminal_reason"):
                    self._poll_quietly()
                return data
            self._poll_quietly()
            self.last_business_outcome = {"sequence": sequence, "ok": True, "status": status}
            return data
        except (OSError, ValueError) as error:
            entry["result"] = {"ok": False, "error": str(error)}
            self.last_business_outcome = {"sequence": sequence, "ok": False, "error": str(error)}
            return None
        finally:
            self.business_action_completed = max(self.business_action_completed, sequence)
            self.pending = False

    def send(self, command: dict) -> dict | None:
        """``command``, repeated with the same id after a stale refusal, at most twice."""
        command_id = self.new_command_id()
        result = self.command(command, command_id)
        for _ in range(2):
            if not (
                isinstance(result, dict)
                and result.get("ok") is False
                and self.stale_message is not None
                and result.get("error") == self.stale_message
            ):
                break
            try:
                self.poll()
            except (RuntimeError, OSError, ValueError):
                return result
            result = self.command(command, command_id)
        return result

    # ---- the harness's side -----------------------------------------------------------------

    def install(self, app: QApplication) -> None:
        """Count input, show the fence's window lazily, and start polling."""
        from PySide6.QtCore import QTimer

        # Nothing on screen may change with wall time alone.
        app.setCursorFlashTime(0)
        for effect in (
            Qt.UIEffect.UI_AnimateMenu,
            Qt.UIEffect.UI_FadeMenu,
            Qt.UIEffect.UI_AnimateCombo,
            Qt.UIEffect.UI_AnimateTooltip,
            Qt.UIEffect.UI_FadeTooltip,
            Qt.UIEffect.UI_AnimateToolBox,
        ):
            app.setEffectEnabled(effect, False)
        self._counter = _InputCounter(self)
        app.installEventFilter(self._counter)
        self.fence = Fence()
        self._timer = QTimer()
        self._timer.setInterval(self.poll_ms)
        self._timer.timeout.connect(self._poll_quietly)
        self._timer.start()

    def repaint_all(self) -> None:
        """Paint every visible window now, in the order the X server will process it."""
        for widget in QApplication.topLevelWidgets():
            if widget is not self.fence and widget.isVisible():
                widget.repaint()
        QGuiApplication.processEvents()

    def poll_and_paint(self) -> dict:
        """Poll now and paint, on any clock."""
        self.poll()
        self.repaint_all()
        state = self.state or {}
        return {"ok": True, "generation": state.get("generation"), "version": state.get("version")}

    def sync_frame(self, frame: float) -> dict:
        """Poll, require the state of ``frame``, paint it, then advance the fence."""
        self.poll()
        observed = (self.state or {}).get("benchmark_frame")
        if not isinstance(observed, (int, float)) or abs(float(observed) - float(frame)) > 1e-9:
            raise RuntimeError(f"client rendered benchmark frame {observed!r}, expected {frame!r}")
        self.repaint_all()
        fence = self.fence.advance()
        QGuiApplication.processEvents()
        return {
            "ok": True,
            "benchmark_frame": float(frame),
            "observed": {
                "benchmark_frame": observed,
                "generation": self.state.get("generation"),
                "version": self.state.get("version"),
            },
            "render_fence": fence,
        }

    def barrier_snapshot(self) -> dict:
        return {
            "input_event_sequence": self.input_event_sequence,
            "business_action_started": self.business_action_started,
            "business_action_completed": self.business_action_completed,
        }

    def wait_for_barrier(
        self, baseline: dict, dispatch_wait_s: float = 0.75, completion_wait_s: float = 4.5
    ) -> dict:
        """realtime-runtime.js waitForActionBarrier, run off the GUI thread: wait for the input to
        arrive, let a burst of it drain, then for every business request it started."""
        dispatch_deadline = time.monotonic() + dispatch_wait_s
        while (
            self.input_event_sequence <= baseline["input_event_sequence"]
            and time.monotonic() < dispatch_deadline
        ):
            time.sleep(0.01)
        input_observed = self.input_event_sequence > baseline["input_event_sequence"]
        if input_observed:
            last = self.input_event_sequence
            quiet_since = time.monotonic()
            while time.monotonic() - quiet_since < 0.05 and time.monotonic() < dispatch_deadline:
                time.sleep(0.01)
                if self.input_event_sequence != last:
                    last = self.input_event_sequence
                    quiet_since = time.monotonic()
        target = self.business_action_started
        business_started = target > baseline["business_action_started"]
        if business_started:
            completion_deadline = time.monotonic() + completion_wait_s
            quiet_since = time.monotonic()
            while time.monotonic() < completion_deadline:
                if self.business_action_started != target:
                    target = self.business_action_started
                    quiet_since = time.monotonic()
                if (
                    self.business_action_completed >= target
                    and time.monotonic() - quiet_since >= 0.1
                ):
                    break
                time.sleep(0.01)
            if self.business_action_completed < target:
                raise RuntimeError(
                    f"business action {target} did not complete before the barrier timeout"
                )
        return {
            "ok": True,
            "input_observed": input_observed,
            "input_event_sequence": self.input_event_sequence,
            "last_input_event": self.last_input_event,
            "business_started": business_started,
            "business_action_started": self.business_action_started,
            "business_action_completed": self.business_action_completed,
            "last_business_outcome": self.last_business_outcome,
        }
