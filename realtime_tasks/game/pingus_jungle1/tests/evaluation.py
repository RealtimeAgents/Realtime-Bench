"""Success criterion for pingus_jungle1: the level's own goal, read from Pingus's savegame.

The score is ``game_state.saved``: the pingus saved, which the page reports from the result the
desktop bridge reads from savegames.scm when the level ends (0 before). The task is solved when
it reaches the level's number to save (30).
"""
from realtime_tasks.game.verifier import score_target, state_value

SCORE_FIELD = "game_state.saved"
TARGET = 30


def evaluate(state, *, saved_start=None, saved_best=None):
    verdict = score_target(state, score_field=SCORE_FIELD, target_score=TARGET,
                           saved_start=saved_start, saved_best=saved_best)
    result = state_value(state, "game_state.result")
    verdict["level_result"] = result
    if verdict["resolved"] and not (isinstance(result, dict) and result.get("saved", -1) >= TARGET):
        # A saved count without the game's own result is not a solve.
        verdict["resolved"] = verdict["target_reached"] = False
        verdict["evaluation_valid"] = False
        verdict["invalid_reasons"] = [*verdict["invalid_reasons"], "no_level_result"]
    return verdict
