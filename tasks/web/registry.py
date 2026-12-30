"""Task packages: reading a package's [metadata] and instruction, and loading its own Python
modules by file.

The task server (web/app.py) imports this module inside its image, where tide is not installed,
so it imports nothing of tide's.
"""

from __future__ import annotations

import importlib.util
import re
import sys
import tomllib
from functools import cache
from pathlib import Path

TASK_ROOT = Path(__file__).resolve().parents[1]  # the folder that holds web/
TASK_CONFIG = "task.toml"
FAMILIES = ("game", "web")
# Task-owned success criterion. It sits with Harbor's tests/test.sh but runs in the runner,
# against the live snapshot frozen at the deadline; Harbor never executes it.
EVALUATION = "tests/evaluation.py"
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")


def task_metadata(path):
    """Return the benchmark definition kept in a Harbor ``task.toml`` ``[metadata]`` table."""
    data = tomllib.loads(Path(path).read_text(encoding="utf-8")).get("metadata")
    if not isinstance(data, dict):
        raise ValueError(f"{path}: [metadata] must be a table")  # noqa: TRY004
    return data


def task_directory(family: str, task_id: str) -> Path:
    if family not in FAMILIES or not _ID.fullmatch(task_id):
        raise ValueError(f"Invalid task package: {family}/{task_id}")
    return TASK_ROOT / family / task_id


def load_definition(path: Path) -> dict:
    """Read metadata and the single authoritative instruction file."""
    path = Path(path)
    data = task_metadata(path)
    if data.get("task_id") != path.parent.name:
        raise ValueError(f"{path}: task_id must match the package directory")
    evaluator = data.get("evaluation")
    if evaluator != EVALUATION or not (path.parent / evaluator).is_file():
        raise ValueError(f"{path}: evaluation must name the task-owned {EVALUATION}")
    if "prompt" in data:
        raise ValueError(f"{path}: put the prompt in the declared instruction file")
    instruction = data.get("instruction")
    if not isinstance(instruction, str) or not instruction:
        raise ValueError(f"{path}: instruction must name a package-local file")
    target = (path.parent / instruction).resolve()
    if not target.is_relative_to(path.parent.resolve()):
        raise ValueError(f"{path}: instruction escapes the task package")
    prompt = target.read_text(encoding="utf-8").strip()
    if not prompt:
        raise ValueError(f"{target}: instruction must not be empty")
    return {**data, "prompt": prompt}


@cache
def web_definitions() -> dict[str, dict]:
    """Every web task's definition, by task id: what the task server serves."""
    definitions = {}
    for path in sorted((TASK_ROOT / "web").glob("*/" + TASK_CONFIG)):
        data = load_definition(path)
        if data.get("backend") not in {"product", "configured", "bespoke"}:
            raise ValueError(f"{path}: unknown web backend {data.get('backend')!r}")
        definitions[data["task_id"]] = data
    return definitions


@cache
def load_task_module(task_id: str, relative: str, family: str = "web"):
    """Load a task-owned Python module by file, with a stable per-file module identity."""
    directory = task_directory(family, task_id).resolve()
    path = (directory / relative).resolve()
    if not path.is_relative_to(directory) or path.suffix != ".py":
        raise ValueError(f"Invalid task module path: {relative!r}")
    name = "_realtimebench_task_" + re.sub(
        r"[^A-Za-z0-9_]", "_", family + "_" + task_id + "_" + relative
    )
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load task module {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return module
