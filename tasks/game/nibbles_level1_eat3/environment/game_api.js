/*
 * window.gameAPI for a GNOME Nibbles game played through the desktop bridge (Tide's browser-game
 * convention, schema 2.0). The game's settings, its goal and the bridge's ports are in
 * game_config.js.
 *
 * The score is the number of apples (regular bonuses) the player's worm ate, from Nibbles's own
 * bonus-applied signal, which the desktop bridge's step clock reports with the bonus's type and the
 * worm's number. The game ends when the count reaches the goal ("eaten"), when Nibbles shows
 * "Game Over!" ("game_over"), when Nibbles ends the level because its apples are all eaten
 * ("level_completed") or when the task's time runs out ("time_up").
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

  const WHY = {eaten: 'goal reached', game_over: 'game over', level_completed: 'the level ended',
               time_up: 'time is up'};

  function render(session) {
    const info = session.info;
    if (info) {
      $('goal').textContent = info.bonuses_to_eat || config.eat;
      $('eaten').textContent = info.eaten || 0;
      const left = timeLeft(info);
      $('left').textContent = left == null ? '-' : mmss(left);
      if (info.result) {
        $('result').textContent = 'Game ended: ' + (WHY[info.result.status] || info.result.status) +
          ', ' + info.result.eaten + ' apples eaten';
      }
    }
    $('notice').textContent = session.error || session.notice || '';
    $('message').style.display = session.phase === 'playing' || session.phase === 'over' ? 'none' : 'flex';
    $('message').textContent = session.phase === 'error' ? session.error : 'Loading GNOME Nibbles...';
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
    const eaten = result ? result.eaten || 0 : info.eaten || 0;
    const goal = info.bonuses_to_eat || config.eat;
    const over = session.phase === 'over';
    return {
      schema_version: '2.0',
      status: session.phase === 'playing' ? 'playing' : over ? 'finished' : session.phase,
      is_actionable: session.phase === 'playing',
      terminal: {
        isTerminal: over,
        outcome: over ? (result && result.status === 'eaten' ? 'win' : 'loss') : null,
        reason: over ? (WHY[result.status] || result.status) + ': ' + eaten + ' apples of ' + goal : null,
      },
      game_state: {
        level: config.level,
        eaten: eaten,
        bonuses_to_eat: goal,
        eaten_by_worm: result ? result.eaten_by_worm : info.eaten_by_worm || {},
        start_level: info.start_level != null ? info.start_level : null,
        ai_worms: info.ai_worms != null ? info.ai_worms : null,
        time_limit_s: info.time_limit_s || config.timeLimitS,
        game_s: info.game_ms != null ? info.game_ms / 1000 : 0,
        time_left_s: timeLeft(info),
        result: result,
        refused_inputs: info.refused_count || 0,
        frames: info.frames_run || 0,
        completion_progress: goal ? Math.min(1, eaten / goal) : 0,
      },
      metrics: {primary_score: eaten},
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
