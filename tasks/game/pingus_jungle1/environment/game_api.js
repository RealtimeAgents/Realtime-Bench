/*
 * window.gameAPI for a Pingus level played through the desktop bridge (Tide's browser-game
 * convention, schema 2.0). The level, its goal and the bridge's ports are in game_config.js.
 *
 * The score is the number of pingus saved, known when the level ends: Pingus writes it to its
 * savegame (savegames.scm), which the bridge reads after every frame. Until then it is 0.
 * Pingus 0.7.6 draws a wrong countdown in its top right corner (it shows -1:00, then 0:00), so the
 * bar above the game shows the time left, from the game clock the bridge keeps.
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
    if (!info || info.time_limit_s == null || info.game_ms == null) return null;
    return Math.max(0, info.time_limit_s - info.game_ms / 1000);
  }

  function render(session) {
    const info = session.info;
    if (info) {
      $('title').textContent = 'Pingus: ' + (info.level_name || config.level);
      $('goal').textContent = info.to_save + ' of ' + info.pingus + ' pingus';
      const left = timeLeft(info);
      $('left').textContent = left == null ? 'none' : mmss(left);
      if (info.result) {
        $('result').textContent = 'Level over: saved ' + info.result.saved + ' of ' + info.to_save + ' needed';
      }
      drawBlocked(info.blocked_rects || [], info.width, info.height);
    }
    $('notice').textContent = session.error || session.notice || '';
    $('message').style.display = session.phase === 'playing' || session.phase === 'over' ? 'none' : 'flex';
    $('message').textContent = session.phase === 'error' ? session.error : 'Loading Pingus...';
  }

  let blockedDrawn = false;
  function drawBlocked(rects, w, h) {
    if (blockedDrawn || !w) return;
    blockedDrawn = true;
    for (const r of rects) {
      const div = document.createElement('div');
      div.className = 'blocked';
      div.style.left = (100 * r.x / w) + '%';
      div.style.top = (100 * r.y / h) + '%';
      div.style.width = (100 * r.w / w) + '%';
      div.style.height = (100 * r.h / h) + '%';
      div.textContent = 'disabled';
      $('stage').appendChild(div);
    }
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
    const saved = result ? result.saved : 0;
    const toSave = info.to_save != null ? info.to_save : config.toSave;
    const over = session.phase === 'over';
    const left = timeLeft(info);
    return {
      schema_version: '2.0',
      status: session.phase === 'playing' ? 'playing' : over ? 'finished' : session.phase,
      is_actionable: session.phase === 'playing',
      terminal: {
        isTerminal: over,
        outcome: over ? (saved >= toSave ? 'win' : 'loss') : null,
        reason: over ? 'level over: ' + saved + ' saved, ' + toSave + ' needed (' + result.status + ')' : null,
      },
      game_state: {
        level: config.level,
        level_name: info.level_name || null,
        saved: saved,
        to_save: toSave,
        pingus: info.pingus != null ? info.pingus : null,
        time_limit_s: info.time_limit_s != null ? info.time_limit_s : null,
        game_s: info.game_ms != null ? info.game_ms / 1000 : 0,
        time_left_s: left,
        result: result,
        refused_inputs: info.refused_count || 0,
        frames: info.frames_run || 0,
        completion_progress: toSave ? Math.min(1, saved / toSave) : 0,
      },
      metrics: {primary_score: saved},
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
