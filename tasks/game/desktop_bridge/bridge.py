"""The desktop bridge: a desktop game, stepped frame by frame, behind an HTTP API a browser page uses.

It runs inside the game's image (python3 and numpy only). The game is started under Xvfb with a
step clock loaded (stepclock/, LD_PRELOAD), so the game's own clock reads only what the bridge
grants, and the game blocks at every frame until the next grant. The page (page/bridge_client.js)
calls ``/step`` from its animation frames with the milliseconds of page time that passed; the
bridge runs the game frames that cover them, injects the queued input at the first of them, and
answers with the pixels that changed. On the token clock the page's frames run only when the
harness advances virtual time, so the game's world advances only then, by the same milliseconds.

Endpoints (all JSON in, CORS open, the page is served from another origin):

    GET  /health            {"ok": true, "game": ...}
    POST /reset {"level"}   restart the game on an allowed level, run its setup, hold it at
                            episode time 0; answers the episode's description, with the number of
                            the last step ("step") and the time the game stood still
    POST /resume {"level"}  the same answer for the game that stands, which goes on; without one on
                            that level, /reset
    POST /step  {"step", "dt_ms", "events", "have", "stood_still_ms", "broken_after_ms"}
                            advance the game by dt_ms (one game frame per 1/60 s, at least one
                            when dt_ms > 0), answer a binary frame update (format in encode_update).
                            Steps are numbered: one that comes again runs once (Episode.answer)
    GET  /state             the episode as JSON (time, frames, result, input refused), how long it
                            stood still for a broken connection and, once it cannot go on, why
                            ("broken")
    GET  /frame.ppm         the current frame, for debugging and screenshots

Started with RT_HARNESS_KEY in its environment, the bridge has /reset, /state and /frame.ppm only for
who sends it ("Authorization: Bearer <key>"): the page needs /resume and /step alone.

The game-specific part is a profile module (for example ../pingus/profile.py): the command line,
the setup that brings the game to the start of play, the input it allows, and the result reader.

Licence: GPL-3.0-or-later, as part of the Pingus package that uses it (see README.md).
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import json
import os
import shutil
import signal
import socket
import struct
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np

FRAME_MS = 1000.0 / 60.0
TILE = 32
SHIM = "/opt/desktop-bridge/stepclock/stepclock_sdl12.so"  # a profile may name another (SHIM)
HARNESS_KEY = os.environ.get("RT_HARNESS_KEY")


class GameProcess:
    """One game process under the step clock: it is always blocked at a frame boundary, waiting
    for a grant, between calls."""

    def __init__(self, argv, env, workdir: Path, log_path: Path, shim: str = SHIM):
        self.sock_path = workdir / "stepclock.sock"
        if self.sock_path.exists():
            self.sock_path.unlink()
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        listener.bind(str(self.sock_path))
        listener.listen(1)
        listener.settimeout(60)
        env = dict(env, STEPCLOCK_SOCKET=str(self.sock_path), LD_PRELOAD=shim)
        self.log = open(log_path, "ab")  # noqa: SIM115
        self.proc = subprocess.Popen(argv, env=env, stdout=self.log, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            self.conn, _ = listener.accept()
        finally:
            listener.close()
        self.conn.settimeout(60)
        self.rfile = self.conn.makefile("rb")
        self.ticks = 0  # the game's clock, milliseconds
        self.frame_no = 0
        self.frame = None  # H x W uint32, the surface's pixels
        self.shifts = (16, 8, 0)
        self.labels = {}  # text the game shows in its labels (GLib step clock): key -> text
        self.signals = []  # watched signals the game emitted (GLib step clock): [name, arg, ...]
        self._read_frame()

    def _read_frame(self):
        line = self.rfile.readline()
        while line[:2] in (b"L ", b"S "):
            text = line[2:].rstrip(b"\n").decode("utf-8", "replace")
            if line.startswith(b"L "):
                key, _, value = text.partition("\t")
                self.labels[key] = value
            else:  # a watched signal; its time is the frame's that follows
                self.signals.append(text.split("\t"))
            line = self.rfile.readline()
        if not line:
            raise RuntimeError(f"game exited (code {self.proc.poll()})")
        parts = line.split()
        if parts[0] != b"F":
            raise RuntimeError(f"bad frame header {line!r}")
        frame_no, ticks, w, h, pitch, bpp, rmask, gmask, bmask = (int(x) for x in parts[1:])
        self.frame_no, self.ticks = frame_no, ticks
        if not (w and h):
            return
        raw = self.rfile.read(h * pitch)
        if len(raw) != h * pitch:
            raise RuntimeError("short frame")
        # Keep the frame as 32-bit pixels: comparing words is the cheap part of a step; RGB is
        # extracted only for the rectangles that changed (rgb()).
        if bpp == 4:
            self.frame = np.frombuffer(raw, dtype=np.uint32).reshape(h, pitch // 4)[:, :w].copy()
        elif bpp == 3:  # a 24-bit surface (Frozen Bubble's): three bytes, little-endian, per pixel
            b = np.frombuffer(raw, dtype=np.uint8).reshape(h, pitch)[:, : w * 3].reshape(h, w, 3).astype(np.uint32)
            self.frame = b[:, :, 0] | (b[:, :, 1] << np.uint32(8)) | (b[:, :, 2] << np.uint32(16))
        else:
            raise RuntimeError(f"unsupported surface: {bpp} bytes per pixel")
        self.shifts = tuple((m & -m).bit_length() - 1 for m in (rmask, gmask, bmask))

    def rgb(self, x=0, y=0, w=None, h=None):
        """The frame's pixels in a rectangle (the whole frame by default) as H x W x 3 RGB."""
        words = self.frame[y : None if h is None else y + h, x : None if w is None else x + w]
        out = np.empty(words.shape + (3,), dtype=np.uint8)
        for i, shift in enumerate(self.shifts):
            out[:, :, i] = (words >> np.uint32(shift)) & np.uint32(0xFF)
        return out

    def grant(self, ticks: int, lines=(), pixels=True):
        """Deliver ``lines`` (input events) and let the game run one frame at ``ticks``. Without
        ``pixels`` the frame stays the last one that was sent: reading a picture takes about 2 ms,
        and of the frames a slow step has to catch up on the page sees only the last."""
        payload = "".join(f"{line}\n" for line in lines) + f"{'T' if pixels else 'N'} {int(ticks)}\n"
        self.conn.sendall(payload.encode())
        self._read_frame()

    def stop(self):
        with contextlib.suppress(ProcessLookupError):
            os.killpg(self.proc.pid, signal.SIGTERM)
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(self.proc.pid, signal.SIGKILL)
            self.proc.wait()
        for f in (self.rfile, self.conn, self.log):
            with contextlib.suppress(OSError):
                f.close()


class WrongStep(Exception):
    """A step that is neither the next one nor the last one again."""


class Episode:
    """The bridge's one game and its episode clock."""

    def __init__(self, profile, workdir: Path, display: str):
        self.profile = profile
        self.workdir = workdir
        self.display = display
        self.lock = threading.Lock()
        self.game: GameProcess | None = None
        self.level = None
        self.info = {}
        self.base_ticks = 0  # game ticks at episode time 0
        self.episode_ms = 0.0  # page time granted since the episode began
        self.result = None
        self.refused = []  # input the bridge refused, for the record
        self.sent_id = -1  # the frame the page holds
        self.sent = None
        self.frames_run = 0
        self.key_down_ms = {}  # key symbol: the episode ms its press reached the game
        self.late_ups = {}  # key symbol: (the episode ms its release is due, the shim line)
        self.number = 0  # of the last step; it counts on over a reset, so an old step never fits
        self.last_step = self.last_answer = None  # that step's, for a page that did not get it
        self.failure = None  # why the episode cannot go on
        self.stood_still_ms = 0  # for a broken connection, as the page counts it
        self.heard_at = None  # when the last step came (time.monotonic)
        self.broken_after_ms = 0  # the silence that is a lost connection; 0: the page may pause

    # -- what the profile's setup uses ---------------------------------------------------------
    def run_frames(self, count, lines=()):
        for index in range(count):
            self.game.grant(self.game.ticks + round(FRAME_MS), lines if index == 0 else ())

    def jump(self, ms):
        """One frame with the game's clock moved on by ``ms`` (a setup step)."""
        self.game.grant(self.game.ticks + int(ms))

    def click(self, x, y, button=1):
        self.run_frames(1, [f"M {x} {y}", f"B {button} 1 {x} {y}"])
        self.run_frames(1, [f"B {button} 0 {x} {y}"])

    # -- the episode ---------------------------------------------------------------------------
    def reset(self, level):
        if level not in self.profile.LEVELS:
            raise ValueError(f"level {level!r} is not offered")
        if self.game:
            self.game.stop()
            self.game = None
        self.level = None  # until the game stands
        userdir = self.workdir / "user"
        shutil.rmtree(userdir, ignore_errors=True)
        userdir.mkdir(parents=True)
        argv = self.profile.command(level, userdir)
        env = dict(os.environ, DISPLAY=self.display, SDL_AUDIODRIVER="dummy")
        env.update(self.profile.ENV)
        shim = getattr(self.profile, "SHIM", SHIM)
        self.game = GameProcess(argv, env, self.workdir, self.workdir / "game.log", shim)
        self.result = None
        self.refused = []
        self.info = self.profile.setup(self, level)
        self.level = level
        self.base_ticks = self.game.ticks
        self.episode_ms = 0.0
        self.frames_run = 0
        self.key_down_ms, self.late_ups = {}, {}
        self.sent_id = -1
        self.sent = None
        self.failure, self.stood_still_ms, self.heard_at = None, 0, None
        return self._begin()

    def resume(self, level):
        """A page that was loaded again goes on with the game where it stands."""
        if self.game is None or level != self.level:
            return self.reset(level)
        self.failure = self.connection()["broken"]  # what was broken stays broken
        self.stood_still_ms += self._silent_ms()
        self.heard_at = time.monotonic()
        return self._begin()

    def _begin(self):
        """The game's description for a page that begins to step it: no earlier step fits now."""
        self.number += 1
        self.last_step = self.last_answer = None
        return {**self.describe(), "step": self.number, "stood_still_ms": self.stood_still_ms}

    def _silent_ms(self):
        """The time since the last step, while the game is still to be played."""
        playing = self.heard_at is not None and self.result is None
        return (time.monotonic() - self.heard_at) * 1000 if playing else 0

    def connection(self):
        """How long the game stood still in all because the connection to the page broke, and why the
        episode cannot go on: "broken" is None while it can, and once the game has its result."""
        stood, broken, silent = self.stood_still_ms, self.failure, self._silent_ms()
        if not broken and 0 < self.broken_after_ms < silent:
            stood += silent
            broken = f"connection lost, or page closed or hidden: no step for {silent / 1000:.0f} s"
        return {"stood_still_ms": round(stood), "broken": broken if self.result is None else None}

    def describe(self):
        h, w = self.game.frame.shape[:2] if self.game and self.game.frame is not None else (0, 0)
        return {
            "game": self.profile.NAME,
            "level": self.level,
            "width": w,
            "height": h,
            "episode_ms": round(self.episode_ms, 3),
            "game_ms": (self.game.ticks - self.base_ticks) if self.game else None,
            "frame": self.game.frame_no if self.game else None,
            "frames_run": self.frames_run,
            "result": self.result,
            "refused": self.refused[-20:],
            "refused_count": len(self.refused),
            "blocked_rects": self.profile.blocked_rects(w, h),
            **({"labels": dict(self.game.labels)} if self.game and self.game.labels else {}),
            **(self.profile.live_state(self) if self.game and hasattr(self.profile, "live_state") else {}),
            **self.info,
        }

    def _event_lines(self, events):
        """The page's events as shim lines, after the profile's filter (the bridge enforces it;
        the page filters too, for the agent's feedback)."""
        w, h = self.game.frame.shape[1], self.game.frame.shape[0]
        lines = []
        for event in events or ():
            kind = event.get("type")
            if self.result is not None:
                self.refused.append({"event": event, "why": "level over"})
                continue
            if kind == "move":
                x, y = int(event["x"]), int(event["y"])
                if 0 <= x < w and 0 <= y < h:
                    lines.append(f"M {x} {y}")
            elif kind in ("down", "up"):
                x, y, button = int(event["x"]), int(event["y"]), int(event.get("button", 1))
                why = self.profile.refuse_button(button, x, y, w, h)
                if why:
                    self.refused.append({"event": event, "why": why})
                    continue
                lines.append(f"M {x} {y}")
                lines.append(f"B {button} {1 if kind == 'down' else 0} {x} {y}")
            elif kind in ("keydown", "keyup"):
                sym = self.profile.key_symbol(event.get("key"), event.get("code"))
                if sym is None:
                    self.refused.append({"event": event, "why": "key not allowed"})
                    continue
                uni = sym if 32 <= sym < 127 else 0
                lines += self._key_lines(sym, kind == "keydown", f"K {sym} {1 if kind == 'keydown' else 0} {uni}")
        return lines

    def _key_lines(self, sym, down, line):
        """The line of a press or a release. A game that only looks at which keys are down once a
        frame never sees a tap shorter than its frame: its profile names the shortest press it can
        see (MIN_PRESS_MS), and an earlier release waits until then (``_due_ups``)."""
        least = getattr(self.profile, "MIN_PRESS_MS", 0)
        if down:
            self.key_down_ms[sym] = self.episode_ms
            late = self.late_ups.pop(sym, None)  # pressed again already: the first press ends here
            return [late[1], line] if late else [line]
        due = self.key_down_ms.get(sym, -least) + least
        if due <= self.episode_ms:
            return [line]
        self.late_ups[sym] = (due, line)
        return []

    def _due_ups(self, at):
        """The waiting releases that are due by episode ms ``at``."""
        return [self.late_ups.pop(sym)[1] for sym, (due, _) in list(self.late_ups.items()) if due <= at]

    def answer(self, body):
        """The answer to a /step, which is run exactly once. The page sends one step at a time; when
        its answer is lost, the page cannot know whether the step ran and sends it again under the
        same number: one that ran gets the same answer again, one that did not runs now."""
        number = body["step"]
        if body == self.last_step:
            return self.last_answer
        if number != self.number + 1:
            raise WrongStep(f"step {number} after {self.number}: another page plays this game")
        if self.failure:
            raise RuntimeError(self.failure)
        self.stood_still_ms = body["stood_still_ms"]
        self.broken_after_ms = body["broken_after_ms"]
        self.heard_at = time.monotonic()
        try:
            answer = self.step(body["dt_ms"], body["events"], body["have"])
        except Exception as exc:
            self.failure = f"{type(exc).__name__}: {exc}"
            raise
        self.number, self.last_step, self.last_answer = number, body, answer
        return answer

    def step(self, dt_ms, events, have):
        if self.game is None:
            raise RuntimeError("no episode: POST /reset first")
        dt_ms = max(0.0, float(dt_ms))
        lines = self._event_lines(events)
        target = self.episode_ms + dt_ms
        if dt_ms > 0 or lines:
            # One game frame per 1/60 s of page time; the clock lands exactly on the page's time.
            frames = max(1, round(dt_ms / FRAME_MS)) if dt_ms > 0 else 1
            for index in range(frames):
                at = self.episode_ms + dt_ms * (index + 1) / frames
                ups = self._due_ups(self.episode_ms + dt_ms * index / frames)
                self.game.grant(self.base_ticks + round(at), [*ups, *(lines if index == 0 else ())],
                                index == frames - 1 or getattr(self.profile, "READS_PIXELS", False))
                self.frames_run += 1
                if self.result is None:
                    self.result = self._read_result()
                    if self.result is not None:
                        # When the bridge saw it, on the episode's clock, for the record.
                        self.result["seen_at_game_ms"] = self.game.ticks - self.base_ticks
            self.episode_ms = target
        return encode_update(self, have)

    def _read_result(self):
        """The profile's result reader: from the game's files (read_result) or, for a profile that
        reads what the game shows, from the episode (read_result_episode)."""
        if hasattr(self.profile, "read_result_episode"):
            return self.profile.read_result_episode(self, self.level)
        return self.profile.read_result(self.workdir / "user", self.level)

    def current_ppm(self):
        h, w = self.game.frame.shape[:2]
        return b"P6\n%d %d\n255\n" % (w, h) + self.game.rgb().tobytes()


def dirty_rects(old, new):
    """Rectangles (x, y, w, h) covering every changed 32-pixel tile, merged along each tile row."""
    h, w = new.shape[:2]
    if old is None or old.shape != new.shape:
        return [(0, 0, w, h)]
    ty, tx = -(-h // TILE), -(-w // TILE)
    diff = old != new
    pad = np.zeros((ty * TILE, tx * TILE), dtype=bool)
    pad[:h, :w] = diff
    tiles = pad.reshape(ty, TILE, tx, TILE).any(axis=(1, 3))
    rects = []
    for row in range(ty):
        col = 0
        while col < tx:
            if not tiles[row, col]:
                col += 1
                continue
            start = col
            while col < tx and tiles[row, col]:
                col += 1
            x0, y0 = start * TILE, row * TILE
            rects.append((x0, y0, min(col * TILE, w) - x0, min(y0 + TILE, h) - y0))
    return rects


def encode_update(episode, have):
    """The step answer: a 4-byte big-endian length, that many bytes of JSON (the episode), then
    for each changed rectangle 4 big-endian uint16 (x, y, w, h) and w*h*3 bytes of RGB. A page
    that does not hold the last frame sent (``have``) gets the whole frame."""
    frame = episode.game.frame
    old = episode.sent if have == episode.sent_id else None
    rects = dirty_rects(old, frame)
    episode.sent = frame.copy()
    episode.sent_id = episode.game.frame_no
    state = episode.describe()
    state["frame_id"] = episode.sent_id
    state["rects"] = len(rects)
    head = json.dumps(state).encode()
    out = [struct.pack(">I", len(head)), head]
    for x, y, w, h in rects:
        out.append(struct.pack(">HHHH", x, y, w, h))
        out.append(episode.game.rgb(x, y, w, h).tobytes())
    return b"".join(out)


def make_handler(episode):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        # The head and the body are two writes: with Nagle's algorithm the body waits for the
        # acknowledgement of the head, 40 ms on Linux.
        disable_nagle_algorithm = True

        def log_message(self, *_):
            pass

        def _send(self, code, body, kind="application/json"):
            if isinstance(body, (dict, list)):
                body = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self):
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def _body(self):
            size = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(size) if size else b"{}"
            return json.loads(raw or b"{}")

        def _harness(self):
            """Whether the harness asks; without a key, everybody is taken for it."""
            return not HARNESS_KEY or self.headers.get("Authorization") == f"Bearer {HARNESS_KEY}"

        def do_GET(self):
            try:
                with episode.lock:
                    if self.path == "/health":
                        return self._send(200, {"ok": True, "game": episode.profile.NAME})
                    if self.path == "/state" and self._harness():
                        if episode.game is None:
                            return self._send(200, {"game": episode.profile.NAME, "level": None})
                        return self._send(200, {**episode.describe(), **episode.connection()})
                    if self.path == "/frame.ppm" and self._harness() and episode.game:
                        return self._send(200, episode.current_ppm(), "image/x-portable-pixmap")
                return self._send(404, {"error": "not found"})
            except Exception as exc:  # noqa: BLE001
                return self._send(500, {"error": f"{type(exc).__name__}: {exc}"})

        def do_POST(self):
            answer = 404, {"error": "not found"}
            try:
                body = self._body()
                with episode.lock:
                    if self.path == "/reset" and self._harness():
                        answer = 200, episode.reset(body.get("level"))
                    elif self.path == "/resume":
                        answer = 200, episode.resume(body.get("level"))
                    elif self.path == "/step":
                        answer = 200, episode.answer(body), "application/octet-stream"
            except WrongStep as exc:
                answer = 409, {"error": str(exc)}
            except Exception as exc:  # noqa: BLE001
                answer = 500, {"error": f"{type(exc).__name__}: {exc}"}
            # Without the lock: an answer that a broken connection does not take must not keep the
            # same step, sent again on another one, waiting.
            return self._send(*answer)

    return Handler


def load_profile(path):
    spec = importlib.util.spec_from_file_location("bridge_profile", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--profile", required=True, help="the game's profile module (profile.py)")
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--bind", default="127.0.0.1")
    p.add_argument("--display", required=True, help="X display for Xvfb, e.g. :93")
    p.add_argument("--workdir", required=True, help="writable folder for the game's user data")
    p.add_argument("--level", help="reset to this level at start")
    args = p.parse_args(argv)
    profile = load_profile(args.profile)
    workdir = Path(args.workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    w, h = profile.SCREEN
    xvfb = subprocess.Popen(
        ["Xvfb", args.display, "-screen", "0", f"{w}x{h}x24", "-nolisten", "tcp"],
        stdout=subprocess.DEVNULL,
        stderr=open(workdir / "xvfb.log", "ab"),  # noqa: SIM115
        start_new_session=True,
    )
    num = args.display.lstrip(":")
    for _ in range(100):
        if Path(f"/tmp/.X11-unix/X{num}").exists():
            break
        time.sleep(0.05)
    episode = Episode(profile, workdir, args.display)
    if args.level:
        episode.reset(args.level)
    server = ThreadingHTTPServer((args.bind, args.port), make_handler(episode))

    def stop(*_):
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    print(f"bridge: {profile.NAME} on http://{args.bind}:{args.port}", flush=True)
    try:
        server.serve_forever()
    finally:
        if episode.game:
            episode.game.stop()
        xvfb.terminate()
        try:
            xvfb.wait(timeout=5)
        except subprocess.TimeoutExpired:
            xvfb.kill()
    return 0


if __name__ == "__main__":
    sys.exit(main())
