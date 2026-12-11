"""Success criterion for nibbles_level10_eat2: eat 2 regular bonuses with the player's worm.

The score is ``game_state.eaten``: the regular bonuses (apples) the player's worm ate, which the
page reports from Nibbles's own bonus-applied signal (the desktop bridge's step clock reports
each one with the bonus's type and the worm's number). The game ends at 2 ("eaten"), when
Nibbles shows "Game Over!" ("game_over"), when Nibbles ends the level because its apples are all
eaten ("level_completed") or when the task's 120 s run out ("time_up"). The task is solved
when the game ended "eaten".
"""
from realtime_tasks.game.verifier import score_target, state_value

SCORE_FIELD = "game_state.eaten"
TARGET = 2


def evaluate(state, *, saved_start=None, saved_best=None):
    verdict = score_target(state, score_field=SCORE_FIELD, target_score=TARGET,
                           saved_start=saved_start, saved_best=saved_best)
    result = state_value(state, "game_state.result")
    verdict["game_result"] = result
    if verdict["resolved"] and not (isinstance(result, dict) and result.get("status") == "eaten"
                                    and (result.get("eaten") or 0) >= TARGET):
        # A count without the game's own events at the end of the game is not a solve.
        verdict["resolved"] = verdict["target_reached"] = False
        verdict["evaluation_valid"] = False
        verdict["invalid_reasons"] = [*verdict["invalid_reasons"], "no_game_result"]
    return verdict
