/*
 * window.gameAPI for a Frozen Bubble level played through the desktop bridge (Tide's browser-game
 * convention, schema 2.0). The level, its time limit and the bridge's ports are in game_config.js.
 *
 * Frozen Bubble writes nothing when a solo level ends; it draws its own panel over the board. The
 * bridge's profile compares the frame with the game's own win and lose panels: the level ends
 * "won" when the board is cleared, "lost" when the bubbles reach the bottom line, or "time_up"
 * when the task's time runs out. The score is 1 for a won level, 0 otherwise.
 */
(function () {
  'use strict';
  const config = window.GAME_CONFIG;
  const $ = (id) => document.getElementById(id);
  let seed = null;

  function mmss(seconds) {
    const s = Math.max(0, Math.ceil(seconds));
    return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');
  }

  function timeLeft(info) {
    if (!info || info.game_ms == null) return null;
    return Math.max(0, (info.time_limit_s || config.timeLimitS) - info.game_ms / 1000);
  }

  const WHY = {won: 'the board is clear', lost: 'the bubbles reached the bottom', time_up: 'time is up'};

  function render(session) {
    const info = session.info;
    $('level').textContent = config.startLevel;
    if (info) {
      const left = timeLeft(info);
      $('left').textContent = left == null ? '-' : mmss(left);
      if (info.result) {
        $('result').textContent = 'Game ended: ' + (WHY[info.result.status] || info.result.status);
      }
    }
    $('notice').textContent = session.error || session.notice || '';
    $('message').style.display = session.phase === 'playing' || session.phase === 'over' ? 'none' : 'flex';
    $('message').textContent = session.phase === 'error' ? session.error : 'Loading Frozen Bubble...';
  }

  const session = window.DesktopBridge.create({
    canvas: $('screen'),
    stage: $('stage'),
    level: config.level,
    pageBasePort: config.pageBasePort,
    bridgeBasePort: config.bridgeBasePort,
    keys: config.keys,
    onUpdate: render,
  });

  function getState() {
    const info = session.info || {};
    const result = info.result || null;
    const won = result && result.status === 'won' ? 1 : 0;
    const over = session.phase === 'over';
    return {
      schema_version: '2.0',
      status: session.phase === 'playing' ? 'playing' : over ? 'finished' : session.phase,
      is_actionable: session.phase === 'playing',
      terminal: {
        isTerminal: over,
        outcome: over ? (won ? 'win' : 'loss') : null,
        reason: over ? WHY[result.status] || result.status : null,
      },
      game_state: {
        level: config.level,
        level_number: info.level_number != null ? info.level_number : config.startLevel,
        won: won,
        time_limit_s: info.time_limit_s || config.timeLimitS,
        game_s: info.game_ms != null ? info.game_ms / 1000 : 0,
        time_left_s: timeLeft(info),
        result: result,
        refused_inputs: info.refused_count || 0,
        frames: info.frames_run || 0,
        completion_progress: won,
      },
      metrics: {primary_score: won},
      error: session.error,
    };
  }

  window.gameAPI = {
    init: function (options) {
      seed = options && options.seed != null ? options.seed : seed;
      return true;
    },
    reset: function () {
      return session.reset().then(() => session.phase);
    },
    getState: () => session.withConnection(getState()),
    _session: session,
  };
  // Start a first episode at load, or go on with the one that stands; Tide's reset_episode()
  // starts the scored one.
  session.resume();
})();
