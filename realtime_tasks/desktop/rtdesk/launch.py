"""Start a desktop task's client: ``python -m realtime_tasks.desktop.rtdesk.launch``.

The adapter runs this in the task container, on the sandbox's display. The client is the task's
own module (``[metadata] client``, for example environment/desktop/main.py), which defines

    def create(runtime) -> QWidget        # builds the main window; sets runtime.on_state
    STALE_MESSAGE = "..."                 # optional: the engine's stale refusal, for runtime.send

The launcher makes the application, the runtime and the control server, shows the window
maximized, and keeps it from being closed: closing the only window of a desktop task would end the
episode's interface, which a page in a browser tab cannot do.
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QApplication

from . import control
from .runtime import Runtime


class _KeepOpen(QObject):
    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Close:
            event.ignore()
            return True
        return False


def load_client(path: Path):
    path = path.resolve()
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location("rtdesk_client", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["rtdesk_client"] = module
    spec.loader.exec_module(module)
    if not callable(getattr(module, "create", None)):
        raise SystemExit(f"{path}: the client must define create(runtime)")
    return module


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--server", required=True, help="the task server, http://localhost:PORT")
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--episode", required=True)
    parser.add_argument("--control-port", type=int, required=True)
    parser.add_argument("--client", type=Path, required=True, help="the task's client module")
    parser.add_argument("--style", default="Fusion", help="Qt style (default Fusion)")
    parser.add_argument(
        "--geometry",
        help="X,Y,W,H: place the window there instead of maximizing it (a display with no window manager, as the toolchain's checks use)",
    )
    args = parser.parse_args(argv)

    client = load_client(args.client)
    app = QApplication([sys.argv[0]])
    app.setStyle(args.style)
    app.setQuitOnLastWindowClosed(False)
    runtime = Runtime(
        server=args.server,
        scenario=args.scenario,
        episode=args.episode,
        stale_message=getattr(client, "STALE_MESSAGE", None),
    )
    runtime.install(app)
    window = client.create(runtime)
    keep_open = _KeepOpen()
    window.installEventFilter(keep_open)
    if args.geometry:
        x, y, width, height = (int(part) for part in args.geometry.split(","))
        window.setGeometry(x, y, width, height)
        window.show()
    else:
        window.showMaximized()
    runtime._poll_quietly()
    control.serve(runtime, args.control_port, ready=lambda: window.isVisible())
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
