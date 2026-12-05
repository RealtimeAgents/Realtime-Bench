"""rtdesk: the runtime of a desktop task's Qt client (runtime.py), its control server for the
harness (control.py), its widget report for the toolchain (widgets.py) and its launcher
(launch.py). It imports nothing of tide's: it runs in the task container."""

from .runtime import Runtime

__all__ = ["Runtime"]
