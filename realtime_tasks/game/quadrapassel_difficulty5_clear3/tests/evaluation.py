"""Success criterion for quadrapassel_difficulty5_clear3: clear 3 rows, read from Quadrapassel's own counter.

The score is ``game_state.rows``: the rows cleared, which the page reports from Quadrapassel's
Rows counter (the desktop bridge reads the label beside the board after every frame). The game
ends at 3 rows ("cleared"), when Quadrapassel shows "Game Over" ("game_over") or when the
task's 120 s run out ("time_up"). The task is solved when the game ended "cleared".
"""
from realtime_tasks.game.verifier import score_target, state_value

SCORE_FIELD = "game_state.rows"
TARGET = 3


def evaluate(state, *, saved_start=None, saved_best=None):
    verdict = score_target(state, score_field=SCORE_FIELD, target_score=TARGET,
                           saved_start=saved_start, saved_best=saved_best)
    result = state_value(state, "game_state.result")
    verdict["game_result"] = result
    if verdict["resolved"] and not (isinstance(result, dict) and result.get("status") == "cleared"
                                    and (result.get("rows") or 0) >= TARGET):
        # A row count without the game's own counter at the end of the game is not a solve.
        verdict["resolved"] = verdict["target_reached"] = False
        verdict["evaluation_valid"] = False
        verdict["invalid_reasons"] = [*verdict["invalid_reasons"], "no_game_result"]
    return verdict
