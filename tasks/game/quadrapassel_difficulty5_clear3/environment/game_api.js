/*
 * window.gameAPI for a Quadrapassel game played through the desktop bridge (Tide's browser-game
 * convention, schema 2.0). The game's settings, its goal and the bridge's ports are in
 * game_config.js.
 *
 * The score is the number of rows cleared, Quadrapassel's own Rows counter beside the board,
 * which the desktop bridge reads after every frame (with the score, the level and whether
 * Quadrapassel shows "Game Over"). The game ends when the rows reach the goal ("cleared"), when
 * Quadrapassel's game is over ("game_over") or when the task's time runs out ("time_up").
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

  function counters(info) {
    const labels = (info && info.labels) || {};
    const number = (text) => (/^\s*\d+\s*$/.test(text || '') ? parseInt(text, 10) : null);
    return {rows: number(labels.Rows), score: number(labels.Score), level: number(labels.Level)};
  }

  function timeLeft(info) {
    if (!info || info.game_ms == null) return null;
    return Math.max(0, (info.time_limit_s || config.timeLimitS) - info.game_ms / 1000);
  }

  const WHY = {cleared: 'goal reached', game_over: 'game over', time_up: 'time is up'};

  function render(session) {
    const info = session.info;
    if (info) {
      const now = counters(info);
      $('goal').textContent = info.lines_to_clear || config.lines;
      $('rows').textContent = now.rows == null ? 0 : now.rows;
      const left = timeLeft(info);
      $('left').textContent = left == null ? '-' : mmss(left);
      if (info.result) {
        $('result').textContent = 'Game ended: ' + (WHY[info.result.status] || info.result.status) +
          ', ' + info.result.rows + ' rows cleared';
      }
    }
    $('notice').textContent = session.error || session.notice || '';
    $('message').style.display = session.phase === 'playing' || session.phase === 'over' ? 'none' : 'flex';
    $('message').textContent = session.phase === 'error' ? session.error : 'Loading Quadrapassel...';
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
    const now = counters(info);
    const rows = result ? result.rows || 0 : now.rows || 0;
    const goal = info.lines_to_clear || config.lines;
    const over = session.phase === 'over';
    return {
      schema_version: '2.0',
      status: session.phase === 'playing' ? 'playing' : over ? 'finished' : session.phase,
      is_actionable: session.phase === 'playing',
      terminal: {
        isTerminal: over,
        outcome: over ? (result && result.status === 'cleared' ? 'win' : 'loss') : null,
        reason: over ? (WHY[result.status] || result.status) + ': ' + rows + ' rows of ' + goal : null,
      },
      game_state: {
        level: config.level,
        rows: rows,
        lines_to_clear: goal,
        score: result ? result.score : now.score,
        game_level: result ? result.level : now.level,
        difficulty: info.difficulty != null ? info.difficulty : null,
        seed: info.seed != null ? info.seed : null,
        difficult_blocks: info.difficult_blocks != null ? info.difficult_blocks : null,
        time_limit_s: info.time_limit_s || config.timeLimitS,
        game_s: info.game_ms != null ? info.game_ms / 1000 : 0,
        time_left_s: timeLeft(info),
        result: result,
        refused_inputs: info.refused_count || 0,
        frames: info.frames_run || 0,
        completion_progress: goal ? Math.min(1, rows / goal) : 0,
      },
      metrics: {primary_score: rows},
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
