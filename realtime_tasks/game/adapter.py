"""The ``game`` task adapter: Realtime-Bench's vendored browser games as tide tasks.

A game package is realtime_tasks/game/<task id>/: the pinned game bundle in environment/, served
from the sandbox and played in Chrome, its success criterion in tests/evaluation.py and its
definition in task.toml. tide's BrowserGame (tide/tasks/browser_game.py) runs the page, its clock
and its episode through the bundle's ``window.gameAPI``; what is Realtime-Bench's own is here:

- the prompt: the instruction, the [metadata] rules and the controls ([metadata.tide] keys);
- the page extension, the shared accessible-name enhancer (web/static/semantic-accessibility.js),
  installed in the game page without changing the vendored files;
- the score: the task's tests/evaluation.py through game/verifier.py, against the score field and
  target its [metadata.tide.browser_game] declares.

A game's base ports are 8940 + idx (page server) and 9240 + idx (Chrome's debugger); each lane
adds its offset.
"""

from __future__ import annotations

import re
from pathlib import Path

from tide.sandbox.actions import isolated_task_port
from tide.sandbox.browser.clock import cdp_eval
from tide.tasks.adapters import TaskAdapter, TaskSource
from tide.tasks.browser_game import BrowserGame
from tide.tasks.contract import Capabilities

from realtime_tasks.game import verifier
from realtime_tasks.registry import TASK_CONFIG, TASK_ROOT, load_definition

_SEMANTIC_ACCESSIBILITY = TASK_ROOT / "web" / "static" / "semantic-accessibility.js"
_HTTP_PORT_BASE = 8940
_DBG_PORT_BASE = 9240
# The [metadata] fields every game declares besides [metadata.tide].
_REQUIRED_TEXT = ("game_key", "tier", "description", "rules")


def build_task_prompt(prompt: str, rules: str, keys) -> str:
    """Combine catalog-owned task objective, rules, and controls into user prompt content."""
    keyline = ", ".join(keys) if keys else "mouse clicks only"
    return f"{prompt.strip()}\n\nRules:\n{rules.strip()}\n\nControls: {keyline}."


def install_accessible_semantics(dbg_port):
    """Install the shared live accessible-name enhancer without modifying vendored game files."""
    try:
        source = _SEMANTIC_ACCESSIBILITY.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None
    return cdp_eval(dbg_port, source)


class CatalogGame(BrowserGame):
    """One catalog game: it auto-stops at the game's own terminal or at its target."""

    game_key = None  # catalog key "NN_name" from task.toml, e.g. "55_evolve"
    source_id = None  # the pinned upstream repository and commit
    _desc = ""

    def description(self):
        return self._desc

    def install_page_extensions(self):
        install_accessible_semantics(self.dbg_port)

    def evaluate_state(self, st, saved_start=None, saved_best=None):
        return verifier.verify(
            self.task_id,
            st,
            score_field=self.score_field,
            target_score=self.target_score,
            saved_start=saved_start,
            saved_best=saved_best,
        )


class GameAdapter(TaskAdapter):
    """Builds a CatalogGame from a game package."""

    task_class = CatalogGame  # a subclass may play the game another way (desktop_bridge/adapter.py)
    categories = frozenset({"browser_game"})
    capabilities = Capabilities(
        # reset_episode() restarts the game held (deferred_start) or at its floor, and
        # start_episode() releases it after every setup step.
        reset_then_start=True,
        # Reloading the page restarts the game.
        reload_discards_episode=True,
        # The page's virtual time is frozen and advanced by frames on the frame clock.
        pause=True,
        advance=True,
    )

    def load_task(self, source: TaskSource) -> CatalogGame:
        path = source.directory / TASK_CONFIG
        definition = load_definition(path)
        game = source.tide.browser_game
        if game is None:
            raise ValueError(f"{path}: a game declares [metadata.tide.browser_game]")
        keys = source.tide.keys
        if keys is None:
            raise ValueError(f"{path}: a game declares its keys in [metadata.tide] ([] for none)")
        missing = [
            field
            for field in _REQUIRED_TEXT
            if not isinstance(definition.get(field), str) or not definition[field].strip()
        ]
        if missing:
            raise ValueError(f"{path}: [metadata] needs {missing}")
        game_key = definition["game_key"].strip()
        match = re.fullmatch(r"(\d{2})_.+", game_key)
        if not match:
            raise ValueError(f"{path}: game_key {game_key!r} must be NN_name")
        if definition["tier"].strip() != f"{match.group(1)}_01":
            raise ValueError(f"{path}: tier must be {match.group(1) + '_01'!r}")
        idx = definition.get("idx")
        if not isinstance(idx, int) or isinstance(idx, bool):
            raise ValueError(f"{path}: idx must be an integer")  # noqa: TRY004
        if (game.http_port, game.dbg_port) != (_HTTP_PORT_BASE + idx, _DBG_PORT_BASE + idx):
            raise ValueError(
                f"{path}: ports must be http={_HTTP_PORT_BASE + idx}, "
                f"dbg={_DBG_PORT_BASE + idx} for idx={idx}"
            )

        task = self.task_class()
        task.task_id = source.task_id
        task.game_key = game_key
        task.source_id = definition.get("source")
        task.game_dir = str(Path(source.directory) / "environment")
        task.score_field = game.score_field
        task.target_score = game.target
        task.http_port = isolated_task_port(game.http_port)
        task.dbg_port = isolated_task_port(game.dbg_port)
        task.url_suffix = game.url_suffix
        task.deferred_start = game.deferred_start
        task._desc = build_task_prompt(definition["prompt"], definition["rules"], keys)
        return task

    def execution_sources(self) -> tuple[Path, ...]:
        return (
            Path(__file__),
            Path(verifier.__file__),
            TASK_ROOT / "registry.py",
            _SEMANTIC_ACCESSIBILITY,
        )
