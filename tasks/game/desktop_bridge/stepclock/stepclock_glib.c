/*
 * stepclock_glib.so: lock-step time and input for a GLib/GTK game on X11, loaded with LD_PRELOAD.
 *
 * With STEPCLOCK_SOCKET set to a Unix socket path, the game no longer reads a real clock and its
 * main loop runs only as far as the bridge grants:
 *
 *   - clock_gettime() (monotonic and boot clocks, and the real-time clock), gettimeofday() and
 *     time() return virtual time: a fixed origin plus the virtual milliseconds granted so far, the
 *     same for every thread;
 *   - the default GMainContext polls through this file (g_main_context_set_poll_func): a poll
 *     whose wait would end before the granted time moves the clock to its end and returns (the
 *     timer fires); a poll that would wait past it moves the clock to the granted time and is a
 *     frame boundary: the shim makes the X server finish the game's drawing
 *     (gdk_display_sync), sends the screen's pixels to the bridge and blocks until the bridge
 *     grants the next frame: zero or more input events, then the new virtual time;
 *   - input events are injected through the X server with XTest, so the game sees them as real;
 *   - the text a game puts in a GtkLabel (gtk_label_set_text, _set_markup, _set_label) is
 *     reported with the text of the label beside it (the card's title), so a profile can read the
 *     game's own counters;
 *   - each emission of a GObject signal named in STEPCLOCK_SIGNALS (comma-separated, for example
 *     "bonus-applied") is reported with its arguments: numbers as they are, objects as their
 *     readable number and boolean properties, so a profile can count what happened in the game
 *     when nothing on screen says it.
 *
 * So the game advances only when the bridge says so, by exactly the milliseconds it grants. Other
 * threads read the same virtual clock but are not stepped. Without STEPCLOCK_SOCKET every call
 * passes through unchanged, and so it does in any program but STEPCLOCK_EXE when that is set.
 *
 * Protocol, one connection, text lines plus one binary block (as stepclock_sdl12.c):
 *   shim -> bridge  "L <key>\t<text>\n"           a label changed since the last frame
 *                   "S <signal>\t<arg>\t<arg>...\n" a watched signal was emitted (an object
 *                                                  argument as "prop=value prop=value")
 *                   "F <frame> <ticks> <w> <h> <pitch> <bytes_per_pixel> <rmask> <gmask> <bmask>\n"
 *                   followed by h*pitch bytes of pixels (the X screen)
 *   bridge -> shim  "M <x> <y>\n"                 pointer motion
 *                   "B <button> <0|1> <x> <y>\n"   button up (0) or down (1)
 *                   "K <keysym> <0|1> <unicode>\n" key up or down, an X keysym
 *                   "T <ticks>\n"                  grant: set the clock ceiling, run to it
 *                   "N <ticks>\n"                  the same, but send that frame without its pixels (0 x 0)
 *
 * Licence: GPL-3.0-or-later, like the games it is loaded into (see ../README.md).
 */
#define _GNU_SOURCE
#include <X11/Xlib.h>
#include <X11/Xutil.h>
#include <X11/extensions/XTest.h>
#include <dlfcn.h>
#include <errno.h>
#include <glib-object.h>
#include <glib.h>
#include <pthread.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <sys/time.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>

static int state = -1;            /* -1 unknown, 0 pass-through, 1 stepped */
static int sock = -1;
static FILE *in = NULL;
static volatile int64_t vms = 0;  /* virtual milliseconds now */
static int64_t ceiling = 0;       /* granted up to */
static unsigned long frame_no = 0;
static Display *xdpy = NULL;      /* the shim's own X connection: capture and XTest */
static pid_t main_tid = 0;
static int spins = 0;             /* polls in a row that found work at the same time */

#define MONO_ORIGIN_S 100000LL           /* virtual monotonic clock: 100000 s + vms */
#define REAL_ORIGIN_S 1798761600LL       /* virtual wall clock: 2027-01-01 00:00:00 UTC + vms */
#define MAX_SPINS 5000

static int (*real_clock_gettime)(clockid_t, struct timespec *) = NULL;

static void die(const char *what) {
  fprintf(stderr, "stepclock_glib: %s: %s\n", what, strerror(errno));
  _exit(70);
}

static void send_all(const void *data, size_t size) {
  const char *p = data;
  while (size) {
    ssize_t n = write(sock, p, size);
    if (n < 0) { if (errno == EINTR) continue; die("write"); }
    p += n; size -= (size_t)n;
  }
}

/* ---- the clock -------------------------------------------------------------------------- */

static void fill(struct timespec *ts, int64_t origin_s) {
  int64_t ms = vms;
  ts->tv_sec = (time_t)(origin_s + ms / 1000);
  ts->tv_nsec = (long)((ms % 1000) * 1000000L);
}

int clock_gettime(clockid_t clk, struct timespec *ts) {
  if (!real_clock_gettime) real_clock_gettime = dlsym(RTLD_NEXT, "clock_gettime");
  if (state != 1) return real_clock_gettime(clk, ts);
  switch (clk) {
  case CLOCK_MONOTONIC: case CLOCK_MONOTONIC_RAW: case CLOCK_MONOTONIC_COARSE: case CLOCK_BOOTTIME:
    fill(ts, MONO_ORIGIN_S); return 0;
  case CLOCK_REALTIME: case CLOCK_REALTIME_COARSE:
    fill(ts, REAL_ORIGIN_S); return 0;
  default:
    return real_clock_gettime(clk, ts);
  }
}

int gettimeofday(struct timeval *tv, void *tz) {
  static int (*real)(struct timeval *, void *) = NULL;
  if (!real) real = dlsym(RTLD_NEXT, "gettimeofday");
  if (state != 1) return real(tv, tz);
  struct timespec ts; fill(&ts, REAL_ORIGIN_S);
  tv->tv_sec = ts.tv_sec; tv->tv_usec = ts.tv_nsec / 1000;
  return 0;
}

time_t time(time_t *out) {
  static time_t (*real)(time_t *) = NULL;
  if (!real) real = dlsym(RTLD_NEXT, "time");
  if (state != 1) return real(out);
  time_t t = (time_t)(REAL_ORIGIN_S + vms / 1000);
  if (out) *out = t;
  return t;
}

/* ---- labels ----------------------------------------------------------------------------- */

#define NLABELS 64
static struct { void *label; char key[64]; char text[128]; int dirty; } labels[NLABELS];
static int nlabels = 0;

/* The text of another GtkLabel among the label's siblings: the card's title. */
static void label_key(void *label, char *out, size_t size) {
  typedef void *(*widget_fn)(void *);
  typedef const char *(*text_fn)(void *);
  typedef GType (*type_fn)(void);
  static widget_fn get_parent, first_child, next_sibling;
  static text_fn get_text;
  static type_fn label_type;
  if (!get_parent) {
    get_parent = (widget_fn)dlsym(RTLD_DEFAULT, "gtk_widget_get_parent");
    first_child = (widget_fn)dlsym(RTLD_DEFAULT, "gtk_widget_get_first_child");
    next_sibling = (widget_fn)dlsym(RTLD_DEFAULT, "gtk_widget_get_next_sibling");
    get_text = (text_fn)dlsym(RTLD_DEFAULT, "gtk_label_get_text");
    label_type = (type_fn)dlsym(RTLD_DEFAULT, "gtk_label_get_type");
  }
  snprintf(out, size, "%p", label);
  if (!get_parent || !first_child || !next_sibling || !get_text || !label_type) return;
  void *parent = get_parent(label);
  for (int depth = 0; parent && depth < 1; depth++, parent = get_parent(parent)) {
    for (void *child = first_child(parent); child; child = next_sibling(child)) {
      if (child == label || !g_type_check_instance_is_a((GTypeInstance *)child, label_type())) continue;
      const char *t = get_text(child);
      if (t && *t) { snprintf(out, size, "%s", t); return; }
    }
  }
}

static void note_label(void *label, const char *text) {
  if (state != 1 || !label || !text) return;
  if ((pid_t)syscall(SYS_gettid) != main_tid) return;
  int i;
  for (i = 0; i < nlabels; i++) if (labels[i].label == label) break;
  if (i == nlabels) {
    if (nlabels == NLABELS) return;
    nlabels++;
    labels[i].label = label;
    labels[i].key[0] = 0;
  }
  if (strncmp(labels[i].text, text, sizeof labels[i].text - 1) != 0) {
    snprintf(labels[i].text, sizeof labels[i].text, "%s", text);
    labels[i].dirty = 1;
  }
}

#define LABEL_HOOK(name)                                                     \
  void name(void *label, const char *text) {                                 \
    static void (*real)(void *, const char *) = NULL;                        \
    if (!real) real = dlsym(RTLD_NEXT, #name);                               \
    real(label, text);                                                       \
    note_label(label, text);                                                 \
  }
LABEL_HOOK(gtk_label_set_text)
LABEL_HOOK(gtk_label_set_markup)
LABEL_HOOK(gtk_label_set_label)

void *gtk_label_new(const char *text) {
  static void *(*real)(const char *) = NULL;
  if (!real) real = dlsym(RTLD_NEXT, "gtk_label_new");
  void *label = real(text);
  note_label(label, text);
  return label;
}

/* ---- watched signals -------------------------------------------------------------------- */

#define NSIGNALS 256
static char *watched = NULL;          /* ",name,name," */
static struct { guint id; int watch; } seen[NSIGNALS];
static int nseen = 0;
static GString *pending_signals = NULL;

static int is_watched(guint id) {
  for (int i = 0; i < nseen; i++) if (seen[i].id == id) return seen[i].watch;
  const char *name = g_signal_name(id);
  char probe[160];
  snprintf(probe, sizeof probe, ",%s,", name ? name : "");
  int watch = name && strstr(watched, probe) != NULL;
  if (nseen < NSIGNALS) { seen[nseen].id = id; seen[nseen].watch = watch; nseen++; }
  return watch;
}

static void describe_object(GString *out, GObject *obj) {
  if (!G_IS_OBJECT(obj)) { g_string_append(out, "?"); return; }
  g_string_append(out, G_OBJECT_TYPE_NAME(obj));
  guint n = 0;
  GParamSpec **props = g_object_class_list_properties(G_OBJECT_GET_CLASS(obj), &n);
  for (guint i = 0; i < n; i++) {
    GParamSpec *ps = props[i];
    GType t = G_TYPE_FUNDAMENTAL(ps->value_type);
    if (!(ps->flags & G_PARAM_READABLE)) continue;
    if (t != G_TYPE_INT && t != G_TYPE_UINT && t != G_TYPE_BOOLEAN && t != G_TYPE_ENUM && t != G_TYPE_UCHAR &&
        t != G_TYPE_CHAR && t != G_TYPE_LONG && t != G_TYPE_ULONG && t != G_TYPE_INT64 && t != G_TYPE_UINT64)
      continue;
    GValue v = G_VALUE_INIT, as = G_VALUE_INIT;
    g_value_init(&v, ps->value_type);
    g_object_get_property(obj, ps->name, &v);
    g_value_init(&as, G_TYPE_INT64);
    if (t == G_TYPE_BOOLEAN) g_value_set_int64(&as, g_value_get_boolean(&v));
    else if (t == G_TYPE_ENUM) g_value_set_int64(&as, g_value_get_enum(&v));
    else if (!g_value_transform(&v, &as)) { g_value_unset(&v); continue; }
    g_string_append_printf(out, " %s=%lld", ps->name, (long long)g_value_get_int64(&as));
    g_value_unset(&v);
  }
  g_free(props);
}

static void note_signal(gpointer instance, guint id, va_list args) {
  GSignalQuery q;
  g_signal_query(id, &q);
  if (!q.signal_id) return;
  if (!pending_signals) pending_signals = g_string_new(NULL);
  g_string_append_printf(pending_signals, "S %s", q.signal_name);
  (void)instance;
  for (guint i = 0; i < q.n_params; i++) {
    GType t = G_TYPE_FUNDAMENTAL(q.param_types[i] & ~G_SIGNAL_TYPE_STATIC_SCOPE);
    g_string_append_c(pending_signals, '\t');
    if (t == G_TYPE_OBJECT) describe_object(pending_signals, va_arg(args, GObject *));
    else if (t == G_TYPE_INT || t == G_TYPE_ENUM || t == G_TYPE_BOOLEAN || t == G_TYPE_CHAR)
      g_string_append_printf(pending_signals, "%d", va_arg(args, int));
    else if (t == G_TYPE_UINT || t == G_TYPE_UCHAR || t == G_TYPE_FLAGS)
      g_string_append_printf(pending_signals, "%u", va_arg(args, unsigned int));
    else { g_string_append(pending_signals, "?"); break; } /* the rest cannot be read safely */
  }
  g_string_append_c(pending_signals, '\n');
}

void g_signal_emit(gpointer instance, guint id, GQuark detail, ...) {
  va_list args;
  if (state == 1 && watched && (pid_t)syscall(SYS_gettid) == main_tid && is_watched(id)) {
    va_start(args, detail);
    note_signal(instance, id, args);
    va_end(args);
  }
  va_start(args, detail);
  g_signal_emit_valist(instance, id, detail, args);
  va_end(args);
}

static void send_signals(void) {
  if (!pending_signals || !pending_signals->len) return;
  send_all(pending_signals->str, pending_signals->len);
  g_string_truncate(pending_signals, 0);
}

static void send_labels(void) {
  char line[256];
  for (int i = 0; i < nlabels; i++) {
    if (!labels[i].dirty) continue;
    labels[i].dirty = 0;
    if (!labels[i].key[0]) label_key(labels[i].label, labels[i].key, sizeof labels[i].key);
    for (char *p = labels[i].text; *p; p++) if (*p == '\n' || *p == '\t') *p = ' ';
    int n = snprintf(line, sizeof line, "L %s\t%s\n", labels[i].key, labels[i].text);
    send_all(line, (size_t)(n < (int)sizeof line ? n : (int)sizeof line - 1));
  }
}

/* ---- frames and input ------------------------------------------------------------------- */

static void sync_game_display(void) {
  static void *(*display_default)(void) = NULL;
  static void (*display_sync)(void *) = NULL;
  if (!display_default) {
    display_default = dlsym(RTLD_DEFAULT, "gdk_display_get_default");
    display_sync = dlsym(RTLD_DEFAULT, "gdk_display_sync");
  }
  if (display_default && display_sync) {
    void *d = display_default();
    if (d) display_sync(d);
  }
}

static int no_pixels = 0;  /* the bridge does not want this frame's */

static void send_frame(void) {
  char head[160];
  int w = 0, h = 0, pitch = 0;
  XImage *img = NULL;
  if (xdpy && !no_pixels) {
    Window root = DefaultRootWindow(xdpy);
    XWindowAttributes a;
    XGetWindowAttributes(xdpy, root, &a);
    img = XGetImage(xdpy, root, 0, 0, (unsigned)a.width, (unsigned)a.height, AllPlanes, ZPixmap);
  }
  if (img && img->bits_per_pixel == 32) { w = img->width; h = img->height; pitch = img->bytes_per_line; }
  send_labels();
  send_signals();
  frame_no++;
  int n = snprintf(head, sizeof head, "F %lu %lld %d %d %d %d %lu %lu %lu\n", frame_no, (long long)vms, w, h,
                   pitch, 4, img ? img->red_mask : 0, img ? img->green_mask : 0, img ? img->blue_mask : 0);
  send_all(head, (size_t)n);
  if (w && h) send_all(img->data, (size_t)h * (size_t)pitch);
  if (img) XDestroyImage(img);
}

/* Read event lines until the grant, injecting the events with XTest. */
static int await_grant(void) {
  char line[256];
  int injected = 0;
  for (;;) {
    if (!fgets(line, sizeof line, in)) { errno = EPIPE; die("bridge closed"); }
    long a = 0, b = 0, c = 0, d = 0;
    switch (line[0]) {
    case 'N':
    case 'T':
      no_pixels = line[0] == 'N';
      ceiling = strtoll(line + 1, NULL, 10);
      if (injected) XSync(xdpy, False);
      return injected;
    case 'M':
      if (xdpy && sscanf(line + 1, "%ld %ld", &a, &b) == 2) { XTestFakeMotionEvent(xdpy, -1, (int)a, (int)b, 0); injected = 1; }
      break;
    case 'B':
      if (xdpy && sscanf(line + 1, "%ld %ld %ld %ld", &a, &b, &c, &d) == 4) {
        XTestFakeMotionEvent(xdpy, -1, (int)c, (int)d, 0);
        XTestFakeButtonEvent(xdpy, (unsigned)a, b ? True : False, 0);
        injected = 1;
      }
      break;
    case 'K':
      if (xdpy && sscanf(line + 1, "%ld %ld %ld", &a, &b, &c) == 3) {
        KeyCode code = XKeysymToKeycode(xdpy, (KeySym)a);
        if (code) { XTestFakeKeyEvent(xdpy, code, b ? True : False, 0); injected = 1; }
      }
      break;
    default:
      break;
    }
  }
}

static void frame_boundary(GPollFD *fds, guint nfds) {
  vms = ceiling;
  sync_game_display();
  send_frame();
  if (await_grant()) {
    /* Let the X server's events for the game reach its connection before the main loop looks. */
    g_poll(fds, nfds, 20);
  }
  spins = 0;
}

static gint step_poll(GPollFD *fds, guint nfds, gint timeout) {
  if ((pid_t)syscall(SYS_gettid) != main_tid) return g_poll(fds, nfds, timeout);
  gint ready = g_poll(fds, nfds, 0);
  if (ready != 0 || timeout == 0) {
    if (++spins >= MAX_SPINS) frame_boundary(fds, nfds); /* busy at one instant: still a frame */
    return ready;
  }
  if (timeout > 0 && vms + timeout <= ceiling) {
    vms += timeout;
    spins = 0;
    return 0;
  }
  frame_boundary(fds, nfds);
  return 0;
}

__attribute__((constructor)) static void init(void) {
  real_clock_gettime = dlsym(RTLD_NEXT, "clock_gettime");
  const char *path = getenv("STEPCLOCK_SOCKET");
  if (!path || !*path) { state = 0; return; }
  /* With STEPCLOCK_EXE set, only that program steps (a launcher such as dbus-run-session passes
     the variables on to it unchanged). */
  const char *exe = getenv("STEPCLOCK_EXE");
  if (exe && *exe) {
    char self[512];
    ssize_t n = readlink("/proc/self/exe", self, sizeof self - 1);
    self[n > 0 ? n : 0] = 0;
    const char *base = strrchr(self, '/');
    if (strcmp(base ? base + 1 : self, exe) != 0) { state = 0; return; }
  }
  struct sockaddr_un addr;
  memset(&addr, 0, sizeof addr);
  addr.sun_family = AF_UNIX;
  strncpy(addr.sun_path, path, sizeof addr.sun_path - 1);
  sock = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
  if (sock < 0) die("socket");
  if (connect(sock, (struct sockaddr *)&addr, sizeof addr) != 0) die("connect");
  in = fdopen(dup(sock), "r");
  if (!in) die("fdopen");
  const char *start = getenv("STEPCLOCK_START_MS");
  vms = ceiling = start ? strtoll(start, NULL, 10) : 0;
  main_tid = (pid_t)syscall(SYS_gettid);
  xdpy = XOpenDisplay(NULL);
  if (!xdpy) { errno = ENOTCONN; die("XOpenDisplay"); }
  /* Children (a game may spawn helpers) must not step on the same socket. */
  const char *signals = getenv("STEPCLOCK_SIGNALS");
  if (signals && *signals) watched = g_strdup_printf(",%s,", signals);
  unsetenv("STEPCLOCK_SOCKET");
  unsetenv("STEPCLOCK_EXE");
  unsetenv("STEPCLOCK_SIGNALS");
  unsetenv("LD_PRELOAD");
  state = 1;
  g_main_context_set_poll_func(g_main_context_default(), step_poll);
}
