/*
 * stepclock_sdl12.so: lock-step time and input for an SDL 1.2 game, loaded with LD_PRELOAD.
 *
 * With STEPCLOCK_SOCKET set to a Unix socket path, the game no longer reads a real clock:
 *
 *   - SDL_GetTicks() returns the virtual milliseconds the bridge last granted;
 *   - SDL_Delay() returns at once (there is no real time to wait for);
 *   - at every frame boundary (SDL_Flip, SDL_UpdateRects on the screen, SDL_GL_SwapBuffers) the
 *     shim sends the frame's pixels to the bridge and blocks until the bridge grants the next
 *     frame: zero or more input events, then the new virtual time;
 *   - SDL_PollEvent() returns the granted input events first, then the game's own events.
 *
 * With STEPCLOCK_DELAY=advance (a game that paces itself with SDL_Delay and counts animation
 * frames, such as Frozen Bubble) the clock moves only in SDL_Delay instead: a delay within the
 * granted time moves the clock at once, and a delay past it is the frame boundary (the screen
 * surface is sent and the shim blocks for the next grant); SDL_Flip and SDL_UpdateRects only draw.
 * Then a game that waits until its clock has moved by some milliseconds (Frozen Bubble's fbdelay)
 * sees exactly that, and its animation frames keep their real-time length. Only the game's main
 * thread steps; SDL's own threads (audio, timers) wait in real time.
 *
 * So the game advances only when the bridge says so, by exactly the milliseconds it grants, and
 * an input event lands in the frame the bridge chose. Without STEPCLOCK_SOCKET every call passes
 * through to SDL unchanged.
 *
 * Protocol, one connection, text lines plus one binary block:
 *   shim -> bridge  "F <frame> <ticks> <w> <h> <pitch> <bytes_per_pixel> <rmask> <gmask> <bmask>\n"
 *                   followed by h*pitch bytes of pixels (none when w or h is 0, a GL frame)
 *   bridge -> shim  "M <x> <y>\n"                 pointer motion
 *                   "B <button> <0|1> <x> <y>\n"   button up (0) or down (1)
 *                   "K <sym> <0|1> <unicode>\n"    key up or down, SDL 1.2 key symbol
 *                   "T <ticks>\n"                  grant: set the clock, run one more frame
 *                   "N <ticks>\n"                  the same, but send that frame without its pixels (0 x 0)
 *
 * Licence: GPL-3.0-or-later, like the game it is loaded into (see ../README.md).
 */
#define _GNU_SOURCE
#include <SDL/SDL.h>
#include <dlfcn.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <sys/un.h>
#include <unistd.h>

static int state = -1;          /* -1 unknown, 0 pass-through, 1 stepped */
static int sock = -1;
static FILE *in = NULL;
static Uint32 vticks = 0;
static unsigned long frame_no = 0;
static int last_x = 0, last_y = 0;
static Uint8 buttons = 0;
static int in_present = 0;  /* SDL_Flip may call SDL_UpdateRects inside SDL */
static int delay_mode = 0;  /* STEPCLOCK_DELAY=advance: the clock moves in SDL_Delay */
static int no_pixels = 0;  /* the bridge does not want this frame's */
static Uint32 ceiling = 0;  /* delay mode: granted up to */

#define QSIZE 1024
static SDL_Event queue[QSIZE];
static int qhead = 0, qtail = 0;

static void die(const char *what) {
  fprintf(stderr, "stepclock: %s: %s\n", what, strerror(errno));
  _exit(70);
}

static void init(void) {
  if (state != -1) return;
  const char *path = getenv("STEPCLOCK_SOCKET");
  if (!path || !*path) { state = 0; return; }
  struct sockaddr_un addr;
  memset(&addr, 0, sizeof addr);
  addr.sun_family = AF_UNIX;
  strncpy(addr.sun_path, path, sizeof addr.sun_path - 1);
  sock = socket(AF_UNIX, SOCK_STREAM, 0);
  if (sock < 0) die("socket");
  if (connect(sock, (struct sockaddr *)&addr, sizeof addr) != 0) die("connect");
  in = fdopen(dup(sock), "r");
  if (!in) die("fdopen");
  const char *start = getenv("STEPCLOCK_START_MS");
  vticks = start ? (Uint32)strtoul(start, NULL, 10) : 0;
  ceiling = vticks;
  const char *delay = getenv("STEPCLOCK_DELAY");
  delay_mode = delay && strcmp(delay, "advance") == 0;
  state = 1;
}

static void send_all(const void *data, size_t size) {
  const char *p = data;
  while (size) {
    ssize_t n = write(sock, p, size);
    if (n < 0) { if (errno == EINTR) continue; die("write"); }
    p += n; size -= (size_t)n;
  }
}

static void push(const SDL_Event *e) {
  int next = (qtail + 1) % QSIZE;
  if (next == qhead) return; /* full: drop, the bridge sends a handful per frame */
  queue[qtail] = *e;
  qtail = next;
}

/* Read event lines until the grant, queueing the events. */
static void await_grant(void) {
  char line[256];
  for (;;) {
    if (!fgets(line, sizeof line, in)) { errno = EPIPE; die("bridge closed"); }
    SDL_Event e;
    memset(&e, 0, sizeof e);
    long a = 0, b = 0, c = 0, d = 0;
    switch (line[0]) {
    case 'N':
    case 'T':
      no_pixels = line[0] == 'N';
      if (delay_mode) ceiling = (Uint32)strtoul(line + 1, NULL, 10);
      else vticks = (Uint32)strtoul(line + 1, NULL, 10);
      return;
    case 'M':
      if (sscanf(line + 1, "%ld %ld", &a, &b) != 2) break;
      e.type = SDL_MOUSEMOTION;
      e.motion.state = buttons;
      e.motion.x = (Uint16)a; e.motion.y = (Uint16)b;
      e.motion.xrel = (Sint16)(a - last_x); e.motion.yrel = (Sint16)(b - last_y);
      last_x = (int)a; last_y = (int)b;
      push(&e);
      break;
    case 'B':
      if (sscanf(line + 1, "%ld %ld %ld %ld", &a, &b, &c, &d) != 4) break;
      e.type = b ? SDL_MOUSEBUTTONDOWN : SDL_MOUSEBUTTONUP;
      e.button.button = (Uint8)a;
      e.button.state = b ? SDL_PRESSED : SDL_RELEASED;
      e.button.x = (Uint16)c; e.button.y = (Uint16)d;
      if (a >= 1 && a <= 8) {
        if (b) buttons |= (Uint8)SDL_BUTTON(a); else buttons &= (Uint8)~SDL_BUTTON(a);
      }
      last_x = (int)c; last_y = (int)d;
      push(&e);
      break;
    case 'K':
      if (sscanf(line + 1, "%ld %ld %ld", &a, &b, &c) != 3) break;
      e.type = b ? SDL_KEYDOWN : SDL_KEYUP;
      e.key.state = b ? SDL_PRESSED : SDL_RELEASED;
      e.key.keysym.sym = (SDLKey)a;
      e.key.keysym.unicode = (Uint16)c;
      push(&e);
      break;
    default:
      break;
    }
  }
}

/* The next definition of an SDL function. A game that loads SDL privately (Perl's SDL modules
   load it with RTLD_LOCAL, so RTLD_NEXT cannot see it) gets it from the loaded library itself. */
static void *next_sdl(const char *name) {
  void *f = dlsym(RTLD_NEXT, name);
  if (!f) {
    void *lib = dlopen("libSDL-1.2.so.0", RTLD_LAZY | RTLD_NOLOAD);
    if (lib) f = dlsym(lib, name);
  }
  if (!f) { errno = ENOENT; die(name); }
  return f;
}

#define REAL(ret, name, args)                                         \
  static ret(*real_##name) args = NULL;                               \
  if (!real_##name) real_##name = (ret(*) args)next_sdl(#name)


/* SDL functions the shim calls itself, found as the game's own calls are. */
static SDL_Surface *video_surface(void) {
  REAL(SDL_Surface *, SDL_GetVideoSurface, (void));
  return real_SDL_GetVideoSurface();
}

static int lock_surface(SDL_Surface *s) {
  REAL(int, SDL_LockSurface, (SDL_Surface *));
  return real_SDL_LockSurface(s);
}

static void unlock_surface(SDL_Surface *s) {
  REAL(void, SDL_UnlockSurface, (SDL_Surface *));
  real_SDL_UnlockSurface(s);
}

static void frame_boundary(SDL_Surface *s) {
  char head[160];
  int w = 0, h = 0, pitch = 0, bpp = 0;
  unsigned rm = 0, gm = 0, bm = 0;
  if (s && s->pixels && !no_pixels) {
    w = s->w; h = s->h; pitch = s->pitch; bpp = s->format->BytesPerPixel;
    rm = s->format->Rmask; gm = s->format->Gmask; bm = s->format->Bmask;
  }
  frame_no++;
  int n = snprintf(head, sizeof head, "F %lu %u %d %d %d %d %u %u %u\n",
                   frame_no, (unsigned)vticks, w, h, pitch, bpp, rm, gm, bm);
  send_all(head, (size_t)n);
  if (w && h) {
    int locked = SDL_MUSTLOCK(s) && lock_surface(s) == 0;
    send_all(s->pixels, (size_t)h * (size_t)pitch);
    if (locked) unlock_surface(s);
  }
  await_grant();
}

Uint32 SDL_GetTicks(void) {
  REAL(Uint32, SDL_GetTicks, (void));
  init();
  return state == 1 ? vticks : real_SDL_GetTicks();
}

void SDL_Delay(Uint32 ms) {
  REAL(void, SDL_Delay, (Uint32));
  init();
  if (state != 1) { real_SDL_Delay(ms); return; }
  if (!delay_mode) return;
  /* SDL's own threads (audio, timers) wait in real time; only the game's thread steps. */
  if ((pid_t)syscall(SYS_gettid) != getpid()) { real_SDL_Delay(ms); return; }
  Uint32 target = vticks + ms;
  while (target > ceiling) {  /* past the granted time: a frame boundary */
    vticks = ceiling;
    frame_boundary(video_surface());
  }
  vticks = target;
}

int SDL_PollEvent(SDL_Event *event) {
  REAL(int, SDL_PollEvent, (SDL_Event *));
  init();
  if (state == 1 && qhead != qtail) {
    if (event) { *event = queue[qhead]; qhead = (qhead + 1) % QSIZE; }
    return 1;
  }
  if (state != 1) return real_SDL_PollEvent(event);
  /* Stepped: the game's own input (the X server's) is dropped; only granted events count. */
  SDL_Event own;
  while (real_SDL_PollEvent(&own)) {
    if (own.type == SDL_QUIT) { if (event) *event = own; return 1; }
  }
  return 0;
}

int SDL_Flip(SDL_Surface *screen) {
  REAL(int, SDL_Flip, (SDL_Surface *));
  init();
  if (state == 1) {
    in_present = 1;
    int r = real_SDL_Flip(screen);
    in_present = 0;
    if (!delay_mode) frame_boundary(screen);
    return r;
  }
  return real_SDL_Flip(screen);
}

void SDL_UpdateRects(SDL_Surface *screen, int n, SDL_Rect *rects) {
  REAL(void, SDL_UpdateRects, (SDL_Surface *, int, SDL_Rect *));
  init();
  int nested = in_present;
  in_present = 1;
  real_SDL_UpdateRects(screen, n, rects);
  in_present = nested;
  if (state == 1 && !delay_mode && !nested && screen == video_surface()) frame_boundary(screen);
}

void SDL_GL_SwapBuffers(void) {
  REAL(void, SDL_GL_SwapBuffers, (void));
  init();
  real_SDL_GL_SwapBuffers();
  if (state == 1 && !delay_mode) frame_boundary(NULL);
}
