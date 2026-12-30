"""Realtime-Bench's task catalog, which tide reads through the ``tide.task_catalogs`` entry point
(pyproject.toml): the task packages under game/ and web/, each run by the adapter its task.toml's
[metadata.tide] names (game/adapter.py, web/adapter.py), and the suite manifests in sets/."""

from pathlib import Path

from tide.tasks.catalog import TaskCatalog

ROOT = Path(__file__).resolve().parent

CATALOG = TaskCatalog(
    name="realtime-bench",
    root=ROOT,
    families=("game", "web"),
    suites=ROOT / "sets",
    release_tag="rtbench-v{version}",
    default_suite="public",
    # The same tasks as folders, for a finished product; only a checkout has them.
    desktop=ROOT.parent / "tasks",
)
