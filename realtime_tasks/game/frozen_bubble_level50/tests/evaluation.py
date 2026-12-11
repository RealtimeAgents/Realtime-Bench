"""Success criterion for frozen_bubble_level50: clear Frozen Bubble's level 50.

The score is ``game_state.won``: 1 when Frozen Bubble shows its own win panel (it draws it when
the board is empty), 0 otherwise. The bridge's profile reads the panel from the frame, comparing
the board's centre with the game's own win and lose panel images. The game ends "won", "lost"
(the lose panel: the bubbles reached the bottom line) or "time_up" (the task's 180 s ran
out). The task is solved when the game ended "won".
"""
from realtime_tasks.game.verifier import score_target, state_value

SCORE_FIELD = "game_state.won"
TARGET = 1


def evaluate(state, *, saved_start=None, saved_best=None):
    verdict = score_target(state, score_field=SCORE_FIELD, target_score=TARGET,
                           saved_start=saved_start, saved_best=saved_best)
    result = state_value(state, "game_state.result")
    verdict["game_result"] = result
    if verdict["resolved"] and not (isinstance(result, dict) and result.get("status") == "won"):
        # A score without the game's own panel at the end of the game is not a solve.
        verdict["resolved"] = verdict["target_reached"] = False
        verdict["evaluation_valid"] = False
        verdict["invalid_reasons"] = [*verdict["invalid_reasons"], "no_game_result"]
    return verdict
