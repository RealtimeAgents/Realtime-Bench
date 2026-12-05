"""The client's control server: the harness's way in, on the lane's control port (localhost only).

What the web adapter does over CDP on the page's runtime, the desktop adapter does here:

| Request | Answer |
| --- | --- |
| GET /health | {"ok": true, "pid": ..} once the window is shown |
| POST /poll | poll now and paint (after a restart, so the new episode shows at once) |
| POST /sync {"frame": F} | poll, require the state of frame F, paint it, advance the fence (runtime.sync_frame) |
| GET /barrier | the action barrier's counters (runtime.barrier_snapshot) |
| POST /barrier/wait {baseline} | wait for the input and the requests it started (runtime.wait_for_barrier) |
| GET /widgets | every visible named widget: box, text, font size (for the toolchain's checks) |
| GET /sent | every command sent and its answer (for the toolchain's checks) |
| GET /screenshot | the whole screen as a base64 PNG (for the toolchain's checks) |

Work that touches Qt runs on the GUI thread (``Bridge.call``); the barrier's wait runs on the
request's thread, so the GUI thread keeps handling the input it waits for.
"""

from __future__ import annotations

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PySide6.QtCore import QObject, Qt, Signal, Slot

from .widgets import widget_tree


def screenshot() -> str:
    """The whole X screen (every window, not only the client's) as a base64 PNG."""
    import base64

    from PySide6.QtCore import QBuffer, QByteArray, QIODevice
    from PySide6.QtGui import QGuiApplication

    QGuiApplication.processEvents()
    image = QGuiApplication.primaryScreen().grabWindow(0)
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return base64.b64encode(bytes(data)).decode()


class Bridge(QObject):
    """Runs a callable on the GUI thread and hands its result back to the calling thread."""

    _call = Signal(object)

    def __init__(self):
        super().__init__()
        self._call.connect(self._run, Qt.ConnectionType.QueuedConnection)

    @Slot(object)
    def _run(self, job):
        function, box, done = job
        try:
            box["result"] = function()
        except Exception as error:  # noqa: BLE001 (any failure is the harness's answer)
            box["error"] = f"{type(error).__name__}: {error}"
        finally:
            done.set()

    def call(self, function, timeout: float = 8.0):
        box: dict = {}
        done = threading.Event()
        self._call.emit((function, box, done))
        if not done.wait(timeout):
            raise TimeoutError("the client's GUI thread did not answer")
        if "error" in box:
            raise RuntimeError(box["error"])
        return box["result"]


def serve(runtime, port: int, ready) -> ThreadingHTTPServer:
    """Start the control server on 127.0.0.1:``port`` in a daemon thread. ``ready()`` says whether
    the client's window is shown."""
    bridge = Bridge()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _answer(self, status: int, body: dict):
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _body(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(length) or b"{}") if length else {}

        def do_GET(self):
            try:
                if self.path == "/health":
                    shown = bridge.call(ready)
                    return self._answer(200 if shown else 503, {"ok": shown, "pid": os.getpid()})
                if self.path == "/barrier":
                    return self._answer(200, runtime.barrier_snapshot())
                if self.path == "/widgets":
                    return self._answer(200, bridge.call(widget_tree))
                if self.path == "/sent":
                    return self._answer(
                        200, {"ok": True, "sent": bridge.call(lambda: list(runtime.sent))}
                    )
                if self.path == "/screenshot":
                    return self._answer(200, {"ok": True, "png": bridge.call(screenshot)})
                return self._answer(404, {"ok": False, "error": "unknown path"})
            except Exception as error:  # noqa: BLE001 (any failure is the harness's answer)
                return self._answer(500, {"ok": False, "error": str(error)})

        def do_POST(self):
            try:
                body = self._body()
                if self.path == "/sync":
                    frame = body.get("frame")
                    if isinstance(frame, bool) or not isinstance(frame, (int, float)):
                        return self._answer(400, {"ok": False, "error": "frame must be a number"})
                    return self._answer(200, bridge.call(lambda: runtime.sync_frame(frame)))
                if self.path == "/poll":
                    return self._answer(200, bridge.call(runtime.poll_and_paint))
                if self.path == "/barrier/wait":
                    return self._answer(200, runtime.wait_for_barrier(body))
                return self._answer(404, {"ok": False, "error": "unknown path"})
            except Exception as error:  # noqa: BLE001 (any failure is the harness's answer)
                return self._answer(500, {"ok": False, "error": str(error)})

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, name="rtdesk-control", daemon=True).start()
    return server
