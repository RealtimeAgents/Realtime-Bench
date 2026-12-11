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
      phase: 'idle',        // idle, loading, playing, over, error
      info: null,           // the bridge's episode description, updated each step
      error: null,
      notice: null,         // the last refused input, for the page's status line
      steps: 0,
    };
    let image = null;
    let have = -1;
    let pending = [];
    let lastTs = null;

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
      const events = pending;
      pending = [];
      const xhr = new XMLHttpRequest();
      xhr.open('POST', base + '/step', false);
      xhr.overrideMimeType('text/plain; charset=x-user-defined');
      try {
        xhr.send(JSON.stringify({dt_ms: dtMs, events: events, have: have}));
      } catch (e) {
        fail('bridge unreachable: ' + e);
        return;
      }
      if (xhr.status !== 200) {
        fail('bridge step failed: ' + xhr.status + ' ' + xhr.responseText.slice(0, 300));
        return;
      }
      session.info = decode(xhr.responseText);
      session.steps += 1;
      if (session.info.result && session.phase === 'playing') session.phase = 'over';
      if (config.onUpdate) config.onUpdate(session);
    }

    function fail(message) {
      session.phase = 'error';
      session.error = message;
      if (config.onUpdate) config.onUpdate(session);
    }

    function onFrame(ts) {
      window.requestAnimationFrame(onFrame);
      if (session.phase !== 'playing' && session.phase !== 'over') {
        lastTs = null;
        return;
      }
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
    session.reset = async function () {
      session.phase = 'loading';
      session.error = null;
      session.notice = null;
      pending = [];
      have = -1;
      lastTs = null;
      let response;
      try {
        response = await fetch(base + '/reset', {
          method: 'POST',
          headers: {'Content-Type': 'text/plain'},
          body: JSON.stringify({level: config.level}),
        });
      } catch (e) {
        fail('bridge unreachable: ' + e);
        return session;
      }
      const body = await response.json();
      if (!response.ok) {
        fail('bridge reset failed: ' + (body.error || response.status));
        return session;
      }
      session.info = body;
      session.phase = 'playing';
      step(0);  // the first frame, without moving the game
      return session;
    };

    window.requestAnimationFrame(onFrame);
    return session;
  }

  window.DesktopBridge = {create: create};
})();
