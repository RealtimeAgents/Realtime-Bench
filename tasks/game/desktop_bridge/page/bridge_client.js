/*
 * The desktop bridge's page side: shows a desktop game that ../bridge.py runs, sends it the
 * player's input, and advances it with the page's own clock.
 *
 * Every animation frame posts the milliseconds of page time since the previous frame to the
 * bridge's /step, with a synchronous request, and draws the pixels that changed before the frame
 * callback returns. Under Tide's token clock the page's animation frames run only when the harness
 * advances virtual time (window.__benchmarkClock), so the game advances only then, by the same
 * milliseconds; while the token clock holds the page, or before it takes control, the game does
 * not move. On the wall clock the frames run natively and the game follows real time.
 *
 * Input is queued between frames and delivered at the next frame. Keys outside the game's list
 * and clicks in its blocked rectangles are dropped here (and refused again by the bridge).
 *
 * A step without an answer (no connection, a gateway's error, a time-out) is sent again under the
 * same number until its answer comes; the bridge runs each number once. The game stands still
 * meanwhile and goes on from there: the player neither saw nor could do anything, so the time is
 * not given to the game but counted (stood_still_s). After BROKEN_MS the episode is broken.
 *
 * window.DesktopBridge.create(config) -> session; config:
 *   canvas, stage        the <canvas> and its positioned wrapper
 *   level                the level the bridge resets to
 *   pageBasePort, bridgeBasePort
 *                        the bridge listens on bridgeBasePort + (this page's port - pageBasePort),
 *                        so a lane's port offset carries over; ?bridge=URL overrides it
 *   keys                 DOM key names the game accepts
 *   onUpdate(session)    called after every step
 */
(function () {
  'use strict';

  // An interruption this long ends the episode as broken. A Wi-Fi, a tunnel or a proxy is back within
  // it; and it is little beside a game's two or three minutes, for a still picture is time to think.
  const BROKEN_MS = 30000;
  // A repeat without its whole answer is given up after this long and sent anew.
  const REPEAT_MS = 10000;
  // An answer this much later than the game time it covers was an interruption as well.
  const LATE_MS = 3000;

  function bridgeUrl(config) {
    const override = new URLSearchParams(window.location.search).get('bridge');
    if (override) return override.replace(/\/$/, '');
    const offset = Number(window.location.port || 80) - config.pageBasePort;
    return 'http://127.0.0.1:' + (config.bridgeBasePort + offset);
  }

  function create(config) {
    const base = bridgeUrl(config);
    const canvas = config.canvas;
    const ctx = canvas.getContext('2d', {alpha: false});
    const allowedKeys = new Set(config.keys || []);
    const session = {
      base: base,
      phase: 'idle',        // idle, loading, playing, over, error (the episode is broken)
      info: null,           // the bridge's episode description, updated each step
      error: null,
      notice: null,         // the last refused input, for the page's status line
      steps: 0,
    };
    let image = null;
    let have = -1;
    let pending = [];
    let lastTs = null;
    let begun = 0;           // resets and resumes: a late answer to an earlier one is dropped
    let number = 0;          // the last step's
    let unanswered = null;   // the step without an answer yet; the next one waits for it
    let stoodStill = 0;      // milliseconds, of the interruptions that are over

    function gamePoint(event) {
      const rect = canvas.getBoundingClientRect();
      const x = Math.floor((event.clientX - rect.left) * canvas.width / rect.width);
      const y = Math.floor((event.clientY - rect.top) * canvas.height / rect.height);
      return {
        x: Math.max(0, Math.min(canvas.width - 1, x)),
        y: Math.max(0, Math.min(canvas.height - 1, y)),
      };
    }

    function blockedAt(p) {
      const rects = (session.info && session.info.blocked_rects) || [];
      for (const r of rects) {
        if (p.x >= r.x && p.x < r.x + r.w && p.y >= r.y && p.y < r.y + r.h) return r;
      }
      return null;
    }

    function queue(event) {
      if (session.phase !== 'playing') return;
      const last = pending[pending.length - 1];
      if (event.type === 'move' && last && last.type === 'move') pending[pending.length - 1] = event;
      else pending.push(event);
    }

    function decode(text) {
      const byte = (i) => text.charCodeAt(i) & 0xff;
      const u16 = (i) => (byte(i) << 8) | byte(i + 1);
      const headLength = ((byte(0) << 24) | (byte(1) << 16) | (byte(2) << 8) | byte(3)) >>> 0;
      const state = JSON.parse(text.substr(4, headLength));
      let at = 4 + headLength;
      if (!image || image.width !== state.width || image.height !== state.height) {
        canvas.width = state.width;
        canvas.height = state.height;
        image = ctx.createImageData(state.width, state.height);
        image.data.fill(255);
      }
      const data = image.data;
      const width = image.width;
      for (let n = 0; n < state.rects; n++) {
        const x = u16(at), y = u16(at + 2), w = u16(at + 4), h = u16(at + 6);
        at += 8;
        for (let row = 0; row < h; row++) {
          let o = ((y + row) * width + x) * 4;
          for (let col = 0; col < w; col++, o += 4, at += 3) {
            data[o] = text.charCodeAt(at) & 0xff;
            data[o + 1] = text.charCodeAt(at + 1) & 0xff;
            data[o + 2] = text.charCodeAt(at + 2) & 0xff;
          }
        }
        ctx.putImageData(image, 0, 0, x, y, w, h);
      }
      have = state.frame_id;
      return state;
    }

    // One synchronous step: the frame callback does not return before the game has run and its
    // pixels are on the canvas, so the frame the harness captures shows the game at this time.
    function step(dtMs) {
      number += 1;
      unanswered = {
        body: JSON.stringify({
          step: number, dt_ms: dtMs, events: pending, have: have, stood_still_ms: stoodStill,
          // Under the token clock the page may be held for any time.
          broken_after_ms: window.__benchmarkClock ? 0 : BROKEN_MS,
        }),
        dtMs: dtMs,
        at: performance.now(),
        sending: false,
        lost: false,  // its time is an interruption: it had to be sent again, or came late
        status: 0,
      };
      pending = [];
      send(unanswered, false);
    }

    // The repeats are asynchronous: only so can a request be given up, and the page lives meanwhile.
    function send(request, async) {
      const xhr = new XMLHttpRequest();
      xhr.open('POST', base + '/step', async);
      xhr.overrideMimeType('text/plain; charset=x-user-defined');
      request.sending = true;
      if (async) {
        xhr.timeout = REPEAT_MS;
        xhr.onloadend = () => settle(request, xhr);
      }
      try {
        xhr.send(request.body);
      } catch (e) {
        // Without an answer the status is 0.
      }
      if (!async) settle(request, xhr);
    }

    function settle(request, xhr) {
      if (request !== unanswered) return;  // the game began anew, or the episode is broken
      request.sending = false;
      request.status = xhr.status;
      if (xhr.status === 500 || xhr.status === 409) {  // the bridge's own: a repeat cannot help
        fail('bridge step failed: ' + xhr.status + ' ' + xhr.responseText.slice(0, 300));
        return;
      }
      const waited = performance.now() - request.at;
      if (waited - request.dtMs > LATE_MS) request.lost = true;
      // onFrame goes on with a step that has no answer, or has it too late.
      if (xhr.status !== 200 || (request.lost && waited > BROKEN_MS)) return;
      session.info = decode(xhr.responseText);
      if (request.lost && lastTs !== null) {
        const still = performance.now() - request.at;
        lastTs += still;
        if (session.phase === 'playing') stoodStill += still;
      }
      unanswered = null;
      session.steps += 1;
      if (session.info.result && session.phase === 'playing') session.phase = 'over';
      if (config.onUpdate) config.onUpdate(session);
    }

    function fail(message) {
      stoodStill = session.stoodStillMs();
      unanswered = null;
      if (session.phase !== 'over') session.phase = 'error';  // a game that has its result keeps it
      session.error = message;
      if (config.onUpdate) config.onUpdate(session);
    }

    // How long the game has stood still in all, with the interruption that goes on.
    session.stoodStillMs = function () {
      const still = unanswered && unanswered.lost && lastTs !== null && session.phase === 'playing';
      return stoodStill + (still ? performance.now() - unanswered.at : 0);
    };

    // A game's state with what it says of the connection. A broken episode is over, neither won nor
    // lost: the player did not fail.
    session.withConnection = function (state) {
      state.stood_still_s = session.stoodStillMs() / 1000;
      state.broken = session.phase === 'error';
      if (state.broken) state.terminal = {isTerminal: true, outcome: 'broken', reason: session.error};
      return state;
    };

    function onFrame(ts) {
      window.requestAnimationFrame(onFrame);
      if (session.error || (session.phase !== 'playing' && session.phase !== 'over')) {
        lastTs = null;
        return;
      }
      if (unanswered) {
        unanswered.lost = true;
        const seconds = (performance.now() - unanswered.at) / 1000;
        if (seconds > BROKEN_MS / 1000) {
          fail('connection lost: no answer for ' + seconds.toFixed(0) + ' s, last status ' + unanswered.status);
        } else if (!unanswered.sending) {
          send(unanswered, true);
        }
        return;
      }
      if (ts < lastTs) return;  // the game goes on from an answer that came after this frame's time
      const clock = window.__benchmarkClock;
      let interval = 0;
      if (clock) {
        const s = clock.state();
        // Before the token clock takes control the page runs on native frames; the game waits.
        if (!s.controlled) {
          lastTs = null;
          return;
        }
        interval = s.frameIntervalMs;
      }
      // A first controlled frame lies one frame interval after the clock's start.
      const dt = lastTs === null ? interval : ts - lastTs;
      lastTs = ts;
      step(dt);
    }

    // ---- input ----------------------------------------------------------------------------
    const buttonOf = (event) => [1, 2, 3][event.button] || 0;
    canvas.addEventListener('mousemove', (event) => {
      const p = gamePoint(event);
      queue({type: 'move', x: p.x, y: p.y});
    });
    canvas.addEventListener('mousedown', (event) => {
      event.preventDefault();
      const p = gamePoint(event);
      const blocked = blockedAt(p);
      if (blocked) {
        session.notice = 'disabled: ' + blocked.why;
        queue({type: 'move', x: p.x, y: p.y});
        return;
      }
      queue({type: 'down', button: buttonOf(event), x: p.x, y: p.y});
    });
    canvas.addEventListener('mouseup', (event) => {
      event.preventDefault();
      const p = gamePoint(event);
      if (blockedAt(p)) return;
      queue({type: 'up', button: buttonOf(event), x: p.x, y: p.y});
    });
    canvas.addEventListener('wheel', (event) => {
      event.preventDefault();
      const p = gamePoint(event);
      const button = event.deltaY < 0 ? 4 : 5;
      queue({type: 'down', button: button, x: p.x, y: p.y});
      queue({type: 'up', button: button, x: p.x, y: p.y});
    }, {passive: false});
    canvas.addEventListener('contextmenu', (event) => event.preventDefault());
    const onKey = (event) => {
      if (!allowedKeys.has(event.key)) {
        if (event.type === 'keydown' && session.phase === 'playing') {
          session.notice = 'key not used: ' + event.key;
        }
        return;
      }
      event.preventDefault();
      if (event.repeat) return;
      queue({type: event.type, key: event.key, code: event.code});
    };
    window.addEventListener('keydown', onKey, true);
    window.addEventListener('keyup', onKey, true);

    // ---- episode --------------------------------------------------------------------------
    // Restart the game; or, for a page that was loaded again, go on with the one that stands.
    session.reset = () => begin('/reset');
    session.resume = () => begin('/resume');

    async function begin(path) {
      const mine = ++begun;
      session.phase = 'loading';
      session.error = null;
      session.notice = null;
      pending = [];
      have = -1;
      lastTs = null;
      unanswered = null;
      let response, body;
      try {
        response = await fetch(base + path, {
          method: 'POST',
          headers: {'Content-Type': 'text/plain'},
          body: JSON.stringify({level: config.level}),
        });
        body = await response.json();
      } catch (e) {
        if (mine === begun) fail('bridge unreachable: ' + e);
        return session;
      }
      if (mine !== begun) return session;
      if (!response.ok) {
        fail('bridge reset failed: ' + (body.error || response.status));
        return session;
      }
      number = body.step;
      stoodStill = body.stood_still_ms;
      session.info = body;
      session.phase = 'playing';
      step(0);  // the first frame, without moving the game
      return session;
    }

    window.requestAnimationFrame(onFrame);
    return session;
  }

  window.DesktopBridge = {create: create};
})();
