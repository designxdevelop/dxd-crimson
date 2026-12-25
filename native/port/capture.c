// Records the screen on Linux and Windows; native/crimson_capture.m does it on a Mac. Pictures come in when the system has
// some, a clock makes a film with a steady rate of them, and ffmpeg encodes it meanwhile.
//   Wayland: people choose in a dialog of their desktop (desk.c), and the pictures come through PipeWire.
//   X11, Windows: they choose in Crimson's own list, and a grabber of ffmpeg reads that window or display. Here the system
//     also tells where the pointer is and when it is pressed, so Crimson draws a ring around a click.
#define _GNU_SOURCE
#include "port.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#include <dwmapi.h>
#else
#include <dlfcn.h>
#include <pipewire/pipewire.h>
#include <spa/param/video/format-utils.h>
#include <unistd.h>
#include <xcb/randr.h>
#include <xcb/xcb.h>
#include <xcb/xcbext.h>
#endif

/// What is to be recorded and how. `source` is an id of the list, empty for the dialog of the desktop.
typedef struct { char *project, *path, *source; int lines, fps, delay; bool cursor, clicks, sound, microphone; } Order;
typedef struct { int x, y, w, h; } Rect;

/// The recording that is being made. There is only one at a time.
static struct {
    Lock *l;
    bool busy;
    enum { GO, KEEP, DROP } want;
    // Pictures, all of one size and kind: the one that comes in, the newest, the one that is written, and a copy to draw on.
    uint8_t *px[4];
    int w, h;
    size_t bytes;
    const char *pix; // in ffmpeg's words
    bool fresh, over; // there is a newer one; there will be none any more
    int64_t count;
    int helpers;     // threads that still use the order
    Proc *grabber;
    char why[300];   // what stopped it, in the words of whoever knows
    struct { double x, y, at, let_go; bool down; } click; // in pixels of the film
} r;
static void get_set(void) { r.l = lock_new(); }

static void tell(const char *phase, int left) { answer(format("{\"type\":\"recorder\",\"phase\":\"%s\",\"left\":%d}", phase, left)); }
static bool going(void) {
    lock(r.l);
    bool on = r.want == GO && !r.over;
    unlock(r.l);
    return on;
}

// ---- Pictures --------------------------------------------------------------------------------

static void make_room(int w, int h, const char *pix, size_t bytes) {
    r.w = w;
    r.h = h;
    r.pix = pix;
    r.bytes = bytes;
    for (int i = 0; i < 4; i++) r.px[i] = zalloc(bytes);
}
/// r.px[0] is complete.
static void hand_over(void) {
    lock(r.l);
    uint8_t *done = r.px[0];
    r.px[0] = r.px[1];
    r.px[1] = done;
    r.fresh = true;
    r.count++;
    wake_all(r.l);
    unlock(r.l);
}
static void no_more(const char *why) {
    lock(r.l);
    if (why && !*r.why) snprintf(r.why, sizeof r.why, "%s", why);
    r.over = true;
    wake_all(r.l);
    unlock(r.l);
}
static void helper_done(void) {
    lock(r.l);
    r.helpers--;
    wake_all(r.l);
    unlock(r.l);
}

/// No larger than the source or the chosen lines, in even numbers.
static void film_size(int w, int h, int lines, int *fw, int *fh) {
    double k = fmin(1, fmin(lines / fmin(w, h), lines * 16. / 9 / fmax(w, h)));
    *fw = 2 * (int)(w * k / 2 + 1e-6);
    *fh = 2 * (int)(h * k / 2 + 1e-6);
}

/// Light with a dark rim, so that it shows on everything.
static void draw_ring(uint8_t *px, int w, int h, double cx, double cy, double much) {
    double radius = fmax(14, fmin(w, h) * .02), thick = fmax(2, radius / 7), reach = radius + thick + 2;
    int x0 = (int)limit(cx - reach, 0, w) & ~1, x1 = (int)limit(cx + reach, 0, w), y0 = (int)limit(cy - reach, 0, h) & ~1, y1 = (int)limit(cy + reach, 0, h);
    for (int y = y0; y < y1; y++) for (int x = x0; x < x1; x++) {
        double off = fabs(hypot(x + .5 - cx, y + .5 - cy) - radius);
        double light = limit(thick / 2 + .5 - off, 0, 1) * much, dark = limit(thick + 1 - off, 0, 1) * much;
        if (dark <= 0) continue;
        uint8_t *p = px + (size_t)y * (size_t)w + x;
        double v = *p + (40 - *p) * dark * .6;
        *p = (uint8_t)(v + (235 - v) * light + .5);
        if (y & 1 || x & 1) continue;
        for (int i = 0; i < 2; i++) {
            uint8_t *c = px + (size_t)w * (size_t)h + (size_t)(i * (w / 2) * (h / 2)) + (size_t)(y / 2) * (size_t)(w / 2) + x / 2;
            *c = (uint8_t)(*c + (128 - *c) * dark + .5);
        }
    }
}

// ---- Windows and displays --------------------------------------------------------------------

static void put_source(Buf *b, const char *id, const char *name, bool display, int w, int h) {
    if (b->n && b->p[b->n - 1] == '}') puts_(b, ",");
    puts_(b, "{\"id\":");
    put_json(b, id);
    puts_(b, ",\"name\":");
    put_json(b, name);
    putf(b, ",\"display\":%s,\"w\":%d,\"h\":%d}", display ? "true" : "false", w, h);
}
/// An id is "w:" and a window, or "d:", a display and where it is.
static uint64_t handle_of(const char *id, Rect *at) {
    char *end;
    uint64_t handle = strtoull(id + 2, &end, 16);
    if (*id == 'd' && at) sscanf(end, ":%d,%d,%d,%d", &at->x, &at->y, &at->w, &at->h);
    return handle;
}

#ifdef _WIN32

static BOOL CALLBACK add_display(HMONITOR m, HDC dc, LPRECT at, LPARAM out) {
    (void)dc;
    static int n;
    MONITORINFO i = { .cbSize = sizeof i };
    GetMonitorInfoW(m, &i);
    n = ((Buf *)out)->n ? n + 1 : 1;
    char *id = format("d:%llx:%ld,%ld,%ld,%ld", (unsigned long long)(uintptr_t)m, at->left, at->top, at->right - at->left, at->bottom - at->top);
    char *name = format("Display %d%s", n, i.dwFlags & MONITORINFOF_PRIMARY ? " (main)" : "");
    put_source((Buf *)out, id, name, true, at->right - at->left, at->bottom - at->top);
    free(id);
    free(name);
    return TRUE;
}
/// Without the invisible edges by which people make it larger.
static bool window_at(HWND w, Rect *at) {
    RECT q;
    if (!IsWindow(w) || IsIconic(w) || FAILED(DwmGetWindowAttribute(w, DWMWA_EXTENDED_FRAME_BOUNDS, &q, sizeof q))) return false;
    *at = (Rect){ q.left, q.top, q.right - q.left, q.bottom - q.top };
    return true;
}
static BOOL CALLBACK add_window(HWND w, LPARAM out) {
    DWORD hidden = 0, who = 0;
    wchar_t title[200];
    Rect at;
    GetWindowThreadProcessId(w, &who);
    DwmGetWindowAttribute(w, DWMWA_CLOAKED, &hidden, sizeof hidden); // on another desktop, or asleep
    if (!IsWindowVisible(w) || hidden || who == GetCurrentProcessId() || GetWindow(w, GW_OWNER) || GetWindowLongPtrW(w, GWL_EXSTYLE) & WS_EX_TOOLWINDOW
        || !GetWindowTextW(w, title, 200) || w == GetShellWindow() || !window_at(w, &at) || at.w < 16 || at.h < 16) return TRUE;
    char *id = format("w:%llx", (unsigned long long)(uintptr_t)w), *name = narrow(title);
    put_source((Buf *)out, id, name, false, at.w, at.h);
    free(id);
    free(name);
    return TRUE;
}
static void list_sources(Buf *b) {
    EnumDisplayMonitors(NULL, NULL, add_display, (LPARAM)b);
    EnumWindows(add_window, (LPARAM)b);
}
static bool region(const char *id, Rect *at) {
    HWND w = (HWND)(uintptr_t)handle_of(id, at);
    return *id == 'd' || window_at(w, at);
}
/// Whether a button is down, or was since the last time. The pointer has to be on the source, not on something over it.
static bool pressed(const char *id, double *x, double *y) {
    static const int buttons[] = { VK_LBUTTON, VK_RBUTTON, VK_MBUTTON };
    bool down = false;
    for (int i = 0; i < 3; i++) if (GetAsyncKeyState(buttons[i]) & 0x8001) down = true;
    POINT p;
    if (!down || !GetCursorPos(&p) || (*id == 'w' && GetAncestor(WindowFromPoint(p), GA_ROOT) != (HWND)(uintptr_t)handle_of(id, NULL))) return false;
    *x = p.x;
    *y = p.y;
    return true;
}

/// Windows' own way to hand out a window first. Without it, the part of the desktop where the window is. ffmpeg knows it
/// from 8.1 on, but not every computer has the graphics for it, so it is tried once.
static bool g_alone;
static void try_alone(void) {
    if (!ffmpeg_has("-filters", "gfxcapture")) return;
    char *from = format("gfxcapture=hmonitor=%llu,hwdownload,format=bgra", (unsigned long long)(uintptr_t)MonitorFromPoint((POINT){ 0 }, MONITOR_DEFAULTTOPRIMARY));
    Proc *p = run((const char *[]){ tool("ffmpeg"), "-nostdin", "-v", "quiet", "-f", "lavfi", "-i", from, "-frames:v", "1", "-f", "null", "-", NULL }, 0);
    g_alone = p && proc_end(p) == 0;
    free(from);
}
static bool alone(void) {
    static atomic_int tried;
    once(&tried, try_alone);
    return g_alone;
}
static int grabber(const Order *o, int way, const Rect *at, const char **argv, char **own) {
    uint64_t handle = handle_of(o->source, NULL);
    if (way == 0 && alone()) {
        own[0] = format("gfxcapture=%s=%llu:capture_border=1:resize_mode=scale_aspect:capture_cursor=%d:max_framerate=%d,hwdownload,format=bgra",
            *o->source == 'w' ? "hwnd" : "hmonitor", (unsigned long long)handle, o->cursor, o->fps);
        const char *all[] = { "-f", "lavfi", "-i", own[0] };
        memcpy(argv, all, sizeof all);
        return 4;
    }
    own[0] = format("%d", o->fps);
    own[1] = format("%d", at->x);
    own[2] = format("%d", at->y);
    own[3] = format("%dx%d", at->w, at->h);
    const char *all[] = { "-f", "gdigrab", "-framerate", own[0], "-draw_mouse", o->cursor ? "1" : "0", "-offset_x", own[1], "-offset_y", own[2], "-video_size", own[3], "-i", "desktop" };
    memcpy(argv, all, sizeof all);
    return 14;
}
/// What reads a part of the desktop would go on with whatever lies behind a window that is gone.
static bool lost(const Order *o, int way) {
    Rect at;
    return (way || !alone()) && !region(o->source, &at);
}
static bool may_pick(const char **note) {
    if (!alone()) *note = ffmpeg_has("-filters", "gfxcapture") ? "This computer cannot hand out a window by itself. Keep the window in front and where it is."
        : "This ffmpeg cannot read a window by itself. Keep the window in front and where it is, or install ffmpeg 8.1 or newer.";
    return true;
}

#else

static xcb_connection_t *g_x;
static xcb_window_t g_root;
static int g_screen;
static void reach_x(void) {
    xcb_connection_t *x = xcb_connect(NULL, &g_screen);
    if (xcb_connection_has_error(x)) { xcb_disconnect(x); return; }
    xcb_screen_iterator_t at = xcb_setup_roots_iterator(xcb_get_setup(x));
    for (int i = 0; i < g_screen; i++) xcb_screen_next(&at);
    g_root = at.data->root;
    g_x = x;
}
static xcb_connection_t *x_server(void) {
    static atomic_int tried;
    once(&tried, reach_x);
    return g_x;
}
static uint32_t atom(const char *name) {
    xcb_intern_atom_reply_t *a = xcb_intern_atom_reply(g_x, xcb_intern_atom(g_x, 1, (uint16_t)strlen(name), name), NULL);
    uint32_t it = a ? a->atom : 0;
    free(a);
    return it;
}
static bool window_at(xcb_window_t w, Rect *at) {
    xcb_get_window_attributes_reply_t *state = xcb_get_window_attributes_reply(g_x, xcb_get_window_attributes(g_x, w), NULL);
    xcb_get_geometry_reply_t *size = xcb_get_geometry_reply(g_x, xcb_get_geometry(g_x, w), NULL);
    xcb_translate_coordinates_reply_t *place = xcb_translate_coordinates_reply(g_x, xcb_translate_coordinates(g_x, w, g_root, 0, 0), NULL);
    bool ok = state && size && place && state->map_state == XCB_MAP_STATE_VIEWABLE;
    if (ok) *at = (Rect){ place->dst_x, place->dst_y, size->width, size->height };
    free(state);
    free(size);
    free(place);
    return ok;
}
static void list_displays(Buf *b) {
    void *lib = dlopen("libxcb-randr.so.0", RTLD_NOW); // whoever has a screen has it, a server need not
    typeof(xcb_randr_get_monitors) *ask = lib ? dlsym(lib, "xcb_randr_get_monitors") : NULL;
    typeof(xcb_randr_get_monitors_reply) *reply = lib ? dlsym(lib, "xcb_randr_get_monitors_reply") : NULL;
    typeof(xcb_randr_get_monitors_monitors_iterator) *first = lib ? dlsym(lib, "xcb_randr_get_monitors_monitors_iterator") : NULL;
    typeof(xcb_randr_monitor_info_next) *next = lib ? dlsym(lib, "xcb_randr_monitor_info_next") : NULL;
    xcb_randr_get_monitors_reply_t *all = ask && reply && first && next ? reply(g_x, ask(g_x, g_root, 1), NULL) : NULL;
    if (all) for (xcb_randr_monitor_info_iterator_t i = first(all); i.rem; next(&i)) {
        xcb_get_atom_name_reply_t *name = xcb_get_atom_name_reply(g_x, xcb_get_atom_name(g_x, i.data->name), NULL);
        char *id = format("d:0:%d,%d,%d,%d", i.data->x, i.data->y, i.data->width, i.data->height);
        char *label = format("Display %.*s%s", name ? xcb_get_atom_name_name_length(name) : 0, name ? xcb_get_atom_name_name(name) : "", i.data->primary ? " (main)" : "");
        put_source(b, id, label, true, i.data->width, i.data->height);
        free(id);
        free(label);
        free(name);
    }
    free(all);
    Rect whole;
    if (b->n || !window_at(g_root, &whole)) return;
    char *id = format("d:0:0,0,%d,%d", whole.w, whole.h);
    put_source(b, id, "The whole screen", true, whole.w, whole.h);
    free(id);
}
static void list_sources(Buf *b) {
    if (!x_server()) return;
    list_displays(b);
    uint32_t list = atom("_NET_CLIENT_LIST_STACKING"), title = atom("_NET_WM_NAME"), utf8 = atom("UTF8_STRING"), owner = atom("_NET_WM_PID");
    if (!list) list = atom("_NET_CLIENT_LIST");
    xcb_get_property_reply_t *all = xcb_get_property_reply(g_x, xcb_get_property(g_x, 0, g_root, list, XCB_ATOM_WINDOW, 0, 4096), NULL);
    for (int i = all ? xcb_get_property_value_length(all) / 4 : 0; i-- > 0;) { // the front one first
        xcb_window_t w = ((xcb_window_t *)xcb_get_property_value(all))[i];
        xcb_get_property_reply_t *name = xcb_get_property_reply(g_x, xcb_get_property(g_x, 0, w, title, utf8, 0, 64), NULL);
        xcb_get_property_reply_t *pid = xcb_get_property_reply(g_x, xcb_get_property(g_x, 0, w, owner, XCB_ATOM_CARDINAL, 0, 1), NULL);
        if (name && !xcb_get_property_value_length(name)) {
            free(name);
            name = xcb_get_property_reply(g_x, xcb_get_property(g_x, 0, w, XCB_ATOM_WM_NAME, XCB_ATOM_ANY, 0, 64), NULL);
        }
        bool ours = pid && xcb_get_property_value_length(pid) == 4 && *(uint32_t *)xcb_get_property_value(pid) == (uint32_t)getpid();
        Rect at;
        if (!ours && name && xcb_get_property_value_length(name) && window_at(w, &at) && at.w >= 16 && at.h >= 16) {
            char *id = format("w:%x", w), *text = format("%.*s", xcb_get_property_value_length(name), (char *)xcb_get_property_value(name));
            put_source(b, id, text, false, at.w, at.h);
            free(id);
            free(text);
        }
        free(name);
        free(pid);
    }
    free(all);
}
static bool region(const char *id, Rect *at) {
    if (!x_server()) return false;
    xcb_window_t w = (xcb_window_t)handle_of(id, at);
    return *id == 'd' || window_at(w, at);
}
/// Whether a button is down. The pointer has to be on the source, not on something over it.
static bool pressed(const char *id, double *x, double *y) {
    static xcb_window_t of, frame; // a window manager puts its own window around every other
    xcb_query_pointer_reply_t *p = xcb_query_pointer_reply(g_x, xcb_query_pointer(g_x, g_root), NULL);
    bool down = p && p->mask & (XCB_BUTTON_MASK_1 | XCB_BUTTON_MASK_2 | XCB_BUTTON_MASK_3);
    if (down && *id == 'w') {
        xcb_window_t w = (xcb_window_t)handle_of(id, NULL);
        if (of != w) for (of = frame = w;;) {
            xcb_query_tree_reply_t *t = xcb_query_tree_reply(g_x, xcb_query_tree(g_x, frame), NULL);
            xcb_window_t up = t ? t->parent : 0;
            free(t);
            if (!up || up == g_root) break;
            frame = up;
        }
        down = p->child == frame;
    }
    if (down) { *x = p->root_x; *y = p->root_y; }
    free(p);
    return down;
}
/// Has the server keep all of a window, also what lies under others, as every desktop with shadows does already.
// ponytail: it goes on until Crimson ends; undo it after the recording if that ever costs too much
static void keep_whole(xcb_window_t w) {
    static xcb_window_t kept;
    if (kept == w) return;
    kept = w;
    // One request is not worth a library that may not be there.
    static xcb_extension_t composite = { "Composite", 0 };
    static const xcb_protocol_request_t redirect = { .count = 2, .ext = &composite, .opcode = 1, .isvoid = 1 };
    struct { uint8_t major, minor; uint16_t length; uint32_t window, automatic; } ask = { .window = w };
    struct iovec parts[4] = { [2] = { &ask, sizeof ask } };
    xcb_send_request(g_x, 0, parts + 2, &redirect);
    xcb_flush(g_x);
}
static int grabber(const Order *o, int way, const Rect *at, const char **argv, char **own) {
    if (way) return 0;
    bool window = *o->source == 'w';
    if (window) keep_whole((xcb_window_t)handle_of(o->source, NULL));
    char *server = env("DISPLAY");
    own[0] = format("%d", o->fps);
    own[1] = format("%dx%d", at->w, at->h);
    own[2] = format("%s+%d,%d", server ? server : ":0", window ? 0 : at->x, window ? 0 : at->y);
    own[3] = format("%u", (unsigned)handle_of(o->source, NULL));
    free(server);
    const char *all[] = { "-f", "x11grab", "-framerate", own[0], "-draw_mouse", o->cursor ? "1" : "0", "-video_size", own[1], "-window_id", own[3], "-i", own[2] };
    memcpy(argv, all, sizeof all);
    return 12;
}
static bool lost(const Order *o, int way) { (void)o, (void)way; return false; } // x11grab ends by itself

// ---- Pictures of a Wayland desktop -----------------------------------------------------------

#define PIPEWIRE(X) X(init) X(thread_loop_new) X(thread_loop_get_loop) X(thread_loop_start) X(thread_loop_stop) X(thread_loop_destroy) X(context_new) X(context_destroy) \
    X(context_connect_fd) X(properties_new) X(stream_new) X(stream_add_listener) X(stream_connect) X(stream_destroy) X(stream_dequeue_buffer) X(stream_queue_buffer) X(stream_update_params)
static struct {
#define X(f) typeof(pw_##f) *f;
    PIPEWIRE(X)
#undef X
} pw;
static bool g_pipewire;
static void reach_pipewire(void) {
    void *lib = dlopen("libpipewire-0.3.so.0", RTLD_NOW);
#define X(f) if (!lib || !(pw.f = dlsym(lib, "pw_" #f))) return;
    PIPEWIRE(X)
#undef X
    pw.init(NULL, NULL);
    g_pipewire = true;
}

static const struct { uint32_t format; const char *pix; int each; } kinds[] = {
    { SPA_VIDEO_FORMAT_BGRx, "bgr0", 4 }, { SPA_VIDEO_FORMAT_BGRA, "bgr0", 4 }, { SPA_VIDEO_FORMAT_RGBx, "rgb0", 4 }, { SPA_VIDEO_FORMAT_RGBA, "rgb0", 4 },
    { SPA_VIDEO_FORMAT_xRGB, "0rgb", 4 }, { SPA_VIDEO_FORMAT_xBGR, "0bgr", 4 }, { SPA_VIDEO_FORMAT_xRGB_210LE, "x2rgb10le", 4 }, { SPA_VIDEO_FORMAT_xBGR_210LE, "x2bgr10le", 4 },
    { SPA_VIDEO_FORMAT_ARGB_210LE, "x2rgb10le", 4 }, { SPA_VIDEO_FORMAT_ABGR_210LE, "x2bgr10le", 4 },
    { SPA_VIDEO_FORMAT_RGB, "rgb24", 3 }, { SPA_VIDEO_FORMAT_BGR, "bgr24", 3 } };
enum { KINDS = sizeof kinds / sizeof *kinds };

static struct { struct pw_thread_loop *loop; struct pw_context *context; struct pw_stream *stream; struct spa_hook hook; int w, h, kind; } cast;

static void cast_state(void *unused, enum pw_stream_state old, enum pw_stream_state now, const char *error) {
    (void)unused, (void)old;
    if (now == PW_STREAM_STATE_ERROR || now == PW_STREAM_STATE_UNCONNECTED) no_more(error);
}
static void cast_format(void *unused, uint32_t id, const struct spa_pod *param) {
    (void)unused;
    struct spa_video_info_raw f = { 0 };
    if (!param || id != SPA_PARAM_Format || spa_format_video_raw_parse(param, &f) < 0 || f.size.width > 16384 || f.size.height > 16384) return;
    cast.w = (int)f.size.width;
    cast.h = (int)f.size.height;
    for (cast.kind = 0; cast.kind < KINDS - 1 && kinds[cast.kind].format != f.format; cast.kind++) {}
    uint8_t room[1024];
    struct spa_pod_builder b = SPA_POD_BUILDER_INIT(room, sizeof room);
    const struct spa_pod *wants[] = {
        spa_pod_builder_add_object(&b, SPA_TYPE_OBJECT_ParamBuffers, SPA_PARAM_Buffers, SPA_PARAM_BUFFERS_dataType, SPA_POD_CHOICE_FLAGS_Int(1 << SPA_DATA_MemPtr | 1 << SPA_DATA_MemFd)),
        spa_pod_builder_add_object(&b, SPA_TYPE_OBJECT_ParamMeta, SPA_PARAM_Meta, SPA_PARAM_META_type, SPA_POD_Id(SPA_META_VideoCrop), SPA_PARAM_META_size, SPA_POD_Int(sizeof(struct spa_meta_region))),
    };
    pw.stream_update_params(cast.stream, wants, 2);
}
/// Copies some of a picture that the desktop shares. A file is read, not mapped: PipeWire maps it with the rights that the
/// sender names, which may be none (xdg-desktop-portal-wlr), and a file can be shorter than its sender says.
static bool copy_shared(const struct spa_data *d, int64_t at, uint8_t *to, size_t n) {
    if (at < 0 || (uint64_t)at + n > d->maxsize) return false;
    if (d->type == SPA_DATA_MemFd) return pread((int)d->fd, to, n, (off_t)d->mapoffset + at) == (ssize_t)n;
    if (d->type != SPA_DATA_MemPtr || !d->data) return false;
    memcpy(to, (const uint8_t *)d->data + at, n);
    return true;
}
static void cast_picture(void *unused) {
    (void)unused;
    struct pw_buffer *b = NULL, *newer;
    while ((newer = pw.stream_dequeue_buffer(cast.stream))) {
        if (b) pw.stream_queue_buffer(cast.stream, b);
        b = newer;
    }
    if (!b) return;
    const struct spa_data *d = b->buffer->datas;
    const struct spa_meta_region *part = spa_buffer_find_meta_data(b->buffer, SPA_META_VideoCrop, sizeof *part);
    Rect at = { 0, 0, cast.w, cast.h }; // a window may have less than the whole
    if (part && spa_meta_region_is_valid(part)) at = (Rect){ part->region.position.x, part->region.position.y, (int)part->region.size.width, (int)part->region.size.height };
    size_t each = (size_t)kinds[cast.kind].each;
    struct spa_chunk is = { 0 };
    if (b->buffer->n_datas) is = *(const volatile struct spa_chunk *)d->chunk; // the sender can change it at any time
    int64_t stride = is.stride, first = is.offset - (stride < 0 ? stride * (cast.h - 1) : 0);
    // Some send one without a picture when only the pointer has moved.
    if (is.size && !(is.flags & SPA_CHUNK_FLAG_CORRUPTED) && at.x >= 0 && at.y >= 0 && at.w > 0 && at.h > 0 && at.w <= cast.w - at.x && at.h <= cast.h - at.y
        && (stride < 0 ? -stride : stride) >= (int64_t)((size_t)cast.w * each)) {
        if (!r.bytes) make_room(at.w, at.h, kinds[cast.kind].pix, (size_t)at.w * (size_t)at.h * each);
        // ponytail: a window that changes its size is cut off or gets a black edge; scale it here if people do that a lot
        size_t line = (size_t)r.w * each, some = (size_t)(at.w < r.w ? at.w : r.w) * each;
        bool whole = r.bytes == line * (size_t)r.h;
        for (int y = 0; whole && y < r.h; y++) {
            uint8_t *to = r.px[0] + (size_t)y * line;
            size_t n = y < at.h ? some : 0;
            if (n) whole = copy_shared(d, first + (at.y + y) * stride + (int64_t)((size_t)at.x * each), to, n);
            memset(to + n, 0, line - n);
        }
        if (whole) hand_over();
    }
    pw.stream_queue_buffer(cast.stream, b);
}

/// Has the pictures of what people have chosen sent here. Returns what went wrong.
static const char *cast_begin(const Share *s, int fps) {
    static const struct pw_stream_events events = { PW_VERSION_STREAM_EVENTS, .state_changed = cast_state, .param_changed = cast_format, .process = cast_picture };
    cast.loop = pw.thread_loop_new("crimson", NULL);
    cast.context = cast.loop ? pw.context_new(pw.thread_loop_get_loop(cast.loop), NULL, 0) : NULL;
    struct pw_core *core = cast.context ? pw.context_connect_fd(cast.context, s->fd, NULL, 0) : NULL;
    cast.stream = core ? pw.stream_new(core, "Crimson", pw.properties_new(PW_KEY_MEDIA_TYPE, "Video", PW_KEY_MEDIA_CATEGORY, "Capture", PW_KEY_MEDIA_ROLE, "Screen", NULL)) : NULL;
    if (!cast.stream) return "PipeWire does not answer. Restart it or log in again.";
    cast.hook = (struct spa_hook){ 0 };
    pw.stream_add_listener(cast.stream, &cast.hook, &events, NULL);
    uint8_t room[2048];
    struct spa_pod_builder b = SPA_POD_BUILDER_INIT(room, sizeof room);
    struct spa_pod_frame object, choice;
    spa_pod_builder_push_object(&b, &object, SPA_TYPE_OBJECT_Format, SPA_PARAM_EnumFormat);
    spa_pod_builder_add(&b, SPA_FORMAT_mediaType, SPA_POD_Id(SPA_MEDIA_TYPE_video), SPA_FORMAT_mediaSubtype, SPA_POD_Id(SPA_MEDIA_SUBTYPE_raw), 0);
    spa_pod_builder_prop(&b, SPA_FORMAT_VIDEO_format, 0);
    spa_pod_builder_push_choice(&b, &choice, SPA_CHOICE_Enum, 0);
    for (int i = -1; i < KINDS; i++) spa_pod_builder_id(&b, kinds[i < 0 ? 0 : i].format); // the first is what we like most
    spa_pod_builder_pop(&b, &choice);
    spa_pod_builder_add(&b, SPA_FORMAT_VIDEO_size, SPA_POD_CHOICE_RANGE_Rectangle(&SPA_RECTANGLE(1920, 1080), &SPA_RECTANGLE(1, 1), &SPA_RECTANGLE(16384, 16384)),
        SPA_FORMAT_VIDEO_framerate, SPA_POD_CHOICE_RANGE_Fraction(&SPA_FRACTION((uint32_t)fps, 1), &SPA_FRACTION(0, 1), &SPA_FRACTION(240, 1)), 0);
    const struct spa_pod *wants[] = { spa_pod_builder_pop(&b, &object) };
    if (pw.stream_connect(cast.stream, PW_DIRECTION_INPUT, s->node, PW_STREAM_FLAG_AUTOCONNECT | PW_STREAM_FLAG_DONT_RECONNECT, wants, 1) < 0
        || pw.thread_loop_start(cast.loop) < 0) return "PipeWire does not share the screen.";
    return NULL;
}
static void cast_end(void) {
    if (cast.loop) pw.thread_loop_stop(cast.loop);
    if (cast.stream) pw.stream_destroy(cast.stream);
    if (cast.context) pw.context_destroy(cast.context); // and the connection
    if (cast.loop) pw.thread_loop_destroy(cast.loop);
    memset(&cast, 0, sizeof cast);
}

static bool on_wayland(void) {
    char *d = env("WAYLAND_DISPLAY");
    bool yes = d;
    free(d);
    return yes;
}
/// Whether there is a list to choose from here. The desktop's own dialog needs none.
static bool may_pick(const char **note) {
    static atomic_int tried;
    if (!on_wayland()) {
        if (!x_server()) *note = "There is no screen to record.";
        return true;
    }
    once(&tried, reach_pipewire);
    if (!g_pipewire) *note = "Recording needs PipeWire. Install it with your package manager.";
    else if (!share_possible()) *note = "This desktop does not share its screen. Install the xdg-desktop-portal made for it, such as xdg-desktop-portal-hyprland, -wlr, -gnome or -kde.";
    return false;
}

#endif

// ---- Threads that watch ----------------------------------------------------------------------

/// Reads a window or display until it is gone. When a window changes its size, the next grabber takes over.
static void grab(void *arg) {
    const Order *o = arg;
    bool ended = false;
    for (int way = 0; !ended;) {
        const char *argv[48] = { tool("ffmpeg"), "-hide_banner", "-nostdin", "-v", "error" };
        char *own[5] = { NULL };
        Rect at = { 0 };
        int n = region(o->source, &at) && at.w > 0 && at.h > 0 ? grabber(o, way, &at, argv + 5, own) : 0;
        if (!n) break;
        // It fills the film, but for the edge that a new shape leaves.
        double k = fmin((double)r.w / at.w, (double)r.h / at.h);
        int w = 2 * (int)(at.w * k / 2 + .6), h = 2 * (int)(at.h * k / 2 + .6);
        own[4] = format("scale=%d:%d:out_color_matrix=bt709:out_range=tv,pad=%d:%d:-1:-1,format=yuv420p", w < r.w ? w : r.w, h < r.h ? h : r.h, r.w, r.h);
        const char *rest[] = { "-an", "-vf", own[4], "-f", "rawvideo", "-", NULL };
        memcpy(argv + 5 + n, rest, sizeof rest);
        Proc *p = run(argv, P_OUT | P_ERR);
        for (int i = 0; i < 5; i++) free(own[i]);
        if (!p) { no_more("ffmpeg is not installed, or cannot be started."); break; }
        lock(r.l);
        r.grabber = p;
        ended = r.want != GO || r.over;
        unlock(r.l);
        int64_t got = 0;
        for (; !ended && proc_read(p, r.px[0], r.bytes) == r.bytes && !lost(o, way); got++) hand_over();
        lock(r.l);
        r.grabber = NULL;
        ended = r.want != GO || r.over;
        unlock(r.l);
        proc_kill(p);
        if (!got && !ended) {
            char said[2000];
            size_t len = proc_read_err(p, said, sizeof said - 1, -1);
            said[len] = 0;
            if (len) snprintf(r.why, sizeof r.why, "%s", last_line(said));
            way++;
        }
        proc_end(p);
    }
    no_more(NULL);
    helper_done();
}

/// Looks where people click.
// ponytail: under X11 a tap that is shorter than this looks for is missed; XInput's raw events would tell
static void follow_clicks(void *arg) {
    const Order *o = arg;
    double x, y;
    pressed(o->source, &x, &y); // what was pressed before does not count
    while (going()) {
        Rect at = { 0 };
        bool down = pressed(o->source, &x, &y) && region(o->source, &at);
        // The picture fills the film but for the edges of a new shape, as in grab().
        double k = down ? fmin((double)r.w / at.w, (double)r.h / at.h) : 0;
        x = (x - at.x) * k + (r.w - at.w * k) / 2;
        y = (y - at.y) * k + (r.h - at.h * k) / 2;
        down = down && x >= 0 && y >= 0 && x < r.w && y < r.h;
        double now = now_ms();
        lock(r.l);
        if (down) {
            if (!r.click.down) r.click.at = now;
            r.click.x = x;
            r.click.y = y;
        } else if (r.click.down) r.click.let_go = fmax(now, r.click.at + 120);
        r.click.down = down;
        unlock(r.l);
        sleep_ms(4);
    }
    helper_done();
}

/// What the system can record, for the window.
static void look(void *unused) {
    (void)unused;
    const char *note = "";
    bool own = may_pick(&note);
    Buf list = { 0 }, b = { 0 };
    if (own) list_sources(&list);
    putf(&b, "{\"type\":\"recorder\",\"phase\":\"choose\",\"picker\":%s,\"clicks\":%s,\"sources\":[%s],\"note\":", own || *note ? "false" : "true", own ? "true" : "false", list.p ? list.p : "");
    put_json(&b, note);
    puts_(&b, "}");
    free(list.p);
    answer(b.p);
}

// ---- A recording -----------------------------------------------------------------------------

/// Writes a film with a steady rate until there is an end, and returns how many pictures it has. A picture is only
/// repeated or left out when it is off by more than one, so that a source with about the same rate runs smoothly.
static int64_t film(Proc *out, int fps, Share *share, bool *broken) {
    double start = now_ms();
    int64_t done = 0;
    lock(r.l);
    r.fresh = true; // the newest one, however old it is
    unlock(r.l);
    for (bool more = true; more;) {
        if (share_closed(share)) no_more(NULL);
        lock(r.l);
        double due;
        while (due = (now_ms() - start) * fps / 1000 - (double)done, !r.fresh && !r.over && r.want == GO && due < 1.1) wait_on(r.l, (int)ceil((1.1 - due) * 1000 / fps));
        more = !r.over && r.want == GO;
        bool fresh = r.fresh;
        if (fresh) {
            uint8_t *it = r.px[2];
            r.px[2] = r.px[1];
            r.px[1] = it;
            r.fresh = false;
        }
        typeof(r.click) click = r.click;
        unlock(r.l);
        if (fresh && due < -1.1) continue;
        int64_t times = due > 1.1 || !more ? (int64_t)fmax(0, floor(due)) : 1;
        if (!done && !times) times = 1;
        double now = now_ms(), shown = click.down ? 1 : 1 - (now - click.let_go) / 250;
        uint8_t *px = r.px[2];
        if (click.at && shown > 0) {
            px = memcpy(r.px[3], px, r.bytes);
            draw_ring(px, r.w, r.h, click.x, click.y, limit(shown, 0, 1));
        }
        for (; times > 0; times--, done++) if (!proc_write(out, px, r.bytes)) { *broken = true; return done; }
    }
    return done;
}

static Proc *encoder(const Order *o, int w, int h, const char *path) {
    char *size = format("%dx%d", r.w, r.h), *rate = format("%d", o->fps);
    char *scale = strcmp(r.pix, "yuv420p") ? format("scale=%d:%d:out_color_matrix=bt709:out_range=tv,format=yuv420p,", w, h) : copy_str(""); // a grabber has done that
    char *shape = format("%ssetparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709", scale);
    // ponytail: the processor encodes; h264_nvenc, _qsv, _amf or _vaapi where 4K at 60 is too much for it
    // A film in parts can be watched up to where it stopped, whatever stopped it.
    const char *argv[] = { tool("ffmpeg"), "-hide_banner", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", r.pix, "-video_size", size, "-framerate", rate, "-i", "-", "-vf", shape, "-g", rate,
        "-movflags", "+frag_keyframe+empty_moov+default_base_moof", "-c:v", "libx264", "-crf", "16", "-preset", (double)w * h * o->fps > 260e6 ? "ultrafast" : "superfast", "-f", "mp4", path, NULL };
    Proc *p = run(argv, P_IN | P_ERR);
    free(size);
    free(rate);
    free(scale);
    free(shape);
    return p;
}

/// Puts picture and sound into one file. Returns what went wrong.
static char *finish(const char *film, char *const heard[2], double seconds, const char *path) {
    const char *argv[48] = { tool("ffmpeg"), "-hide_banner", "-nostdin", "-v", "error", "-y", "-i", film };
    int n = 8, tracks = 0;
    char *most = format("%.6f", seconds);
#define ADD(...) do { const char *more[] = { __VA_ARGS__ }; for (size_t k = 0; k < sizeof more / sizeof *more; k++) argv[n++] = more[k]; } while (0)
    for (int i = 0; i < 2; i++) if (heard[i]) { ADD("-f", "s16le", "-ar", "48000", "-ac", "2", "-i", heard[i]); tracks++; }
    if (tracks == 2) ADD("-filter_complex", "[1:a][2:a]amix=inputs=2:normalize=0[a]", "-map", "[a]");
    else if (tracks) ADD("-map", "1:a");
    if (tracks) ADD("-c:a", "aac", "-b:a", "192k");
    ADD("-map", "0:v", "-c:v", "copy", "-t", most, "-movflags", "+faststart", path);
#undef ADD
    Proc *p = run(argv, P_ERR);
    char said[2000];
    size_t len = p ? proc_read_err(p, said, sizeof said - 1, -1) : 0;
    said[len] = 0;
    int code = p ? proc_end(p) : 1;
    free(most);
    return code == 0 ? NULL : format("The recording could not be finished: %s", len ? last_line(said) : "ffmpeg stopped.");
}

static void take(void *arg) {
    Order *o = arg;
    char *error = NULL, *part = format("%.*s.part.mp4", (int)strlen(o->path) - 4, o->path), *heard[2] = { NULL };
    Ear *ears[2] = { NULL };
    Share share = { .fd = -1 };
    Proc *out = NULL;
    int w = 0, h = 0;
    bool made = false;
    unsigned awake = 0;

    if (*o->source) {
        Rect at;
        if (!region(o->source, &at)) error = copy_str("That window is no longer there. Choose another one.");
        else if (at.w < 16 || at.h < 16) error = copy_str("The selected source is too small to record. Enlarge it or choose another one.");
        else {
            film_size(at.w, at.h, o->lines, &w, &h);
            make_room(w, h, "yuv420p", (size_t)w * (size_t)h * 3 / 2);
            r.helpers++;
            spawn_thread(grab, o);
        }
    }
#ifndef _WIN32
    else {
        tell("asking", 0);
        int code = share_screen(o->cursor, &share);
        const char *why = code < 0 ? "This desktop does not share its screen." : code > 1 ? "This desktop could not share what you chose. Try again, or log in again if that does not help."
            : code ? NULL : cast_begin(&share, o->fps);
        if (why) error = copy_str(why);
        else if (code) {
            lock(r.l);
            if (r.want == GO) r.want = DROP;
            unlock(r.l);
        }
    }
#endif
    // The first picture, before anyone counts down for nothing.
    double start = now_ms();
    lock(r.l);
    while (!error && r.want == GO && !r.over && !r.count && now_ms() - start < 30000) wait_on(r.l, 500);
    if (!error && r.want == GO && !r.count) error = format("No video arrived. Make sure the selected window is open and try again.%s%s", *r.why ? " " : "", r.why);
    unlock(r.l);
    if (!error && r.want == GO && !w) {
        film_size(r.w, r.h, o->lines, &w, &h);
        if (r.w < 16 || r.h < 16) error = copy_str("The selected source is too small to record. Enlarge it or choose another one.");
    }
    for (int i = 0; i < 2 && !error && r.want == GO; i++) {
        if (!(i ? o->sound : o->microphone)) continue;
        const char *why = NULL;
        heard[i] = format("%s.%s", part, i ? "sound" : "microphone");
        ears[i] = ear_open(i, heard[i], &why);
        if (!ears[i]) error = copy_str(why);
    }
    if (!error && r.want == GO) {
        out = encoder(o, w, h, part);
        if (!out) error = copy_str("ffmpeg is not installed, or cannot be started.");
    }
    for (int left = o->delay; left >= 0 && !error && going(); left--) {
        tell("countdown", left);
        double until = now_ms() + (left ? 1000 : 300), rest; // at 0 Crimson's own sheet leaves the picture
        lock(r.l);
        while (r.want == GO && !r.over && (rest = until - now_ms()) > 0) wait_on(r.l, (int)ceil(rest));
        unlock(r.l);
    }
    if (!error && r.want == GO) {
        awake = keep_awake();
        if (o->clicks && *o->source) {
            lock(r.l);
            r.helpers++;
            unlock(r.l);
            spawn_thread(follow_clicks, o);
        }
        for (int i = 0; i < 2; i++) if (ears[i]) ear_begin(ears[i]);
        tell("recording", 0);
        bool broken = false;
        double seconds = (double)film(out, o->fps, &share, &broken) / o->fps;
        lock(r.l);
        bool keep = r.want != DROP;
        r.over = true; // for the others
        if (r.grabber) proc_kill(r.grabber);
        unlock(r.l);
        if (keep) tell("finishing", 0);
        for (int i = 0; i < 2; i++) { ear_close(ears[i], seconds); ears[i] = NULL; }
        proc_close_in(out);
        char said[2000];
        size_t len = proc_read_err(out, said, sizeof said - 1, -1);
        said[len] = 0;
        broken = proc_end(out) != 0 || broken;
        out = NULL;
        if (keep && !broken) {
            error = finish(part, heard, seconds, o->path);
            made = !error;
        } else if (keep) error = format("The recording stopped: %s", len ? last_line(said) : "ffmpeg ended.");
        FileInfo i;
        if (error) remove_file(o->path);
        if (error && file_info(part, &i) && i.size > 4096) {
            char *more = format("%s Unfinished file saved at %s", error, part);
            free(error);
            error = more;
            part[0] = 0; // stays
        }
        sleep_again(awake);
    }

    lock(r.l);
    r.over = true;
    if (r.grabber) proc_kill(r.grabber);
    wake_all(r.l);
    while (r.helpers) wait_on(r.l, -1);
    unlock(r.l);
#ifndef _WIN32
    cast_end();
    share_end(&share);
#endif
    if (out) { proc_kill(out); proc_end(out); }
    for (int i = 0; i < 2; i++) {
        if (ears[i]) ear_close(ears[i], 0);
        if (heard[i] && *part) remove_file(heard[i]);
        free(heard[i]);
    }
    if (*part) remove_file(part);
    Buf b = { 0 };
    puts_(&b, "{\"type\":\"capture\",\"project_id\":");
    put_json(&b, o->project);
    puts_(&b, ",\"path\":");
    put_json(&b, made ? o->path : "");
    puts_(&b, ",\"error\":");
    put_json(&b, error ? error : "");
    puts_(&b, "}");
    free(error);
    free(part);
    free(o->project);
    free(o->path);
    free(o->source);
    free(o);
    lock(r.l);
    for (int i = 0; i < 4; i++) free(r.px[i]);
    Lock *l = r.l;
    memset(&r, 0, sizeof r); // and no longer busy
    r.l = l;
    unlock(l);
    answer(b.p);
}

/// "look" asks what there is, "start" begins, "stop" ends and keeps, "drop" ends and throws away.
uint64_t capture(const J *ask) {
    static atomic_int ready;
    once(&ready, get_set);
    const char *step = str(get(ask, "step")), *path = str(get(ask, "path"));
    if (!strcmp(step, "look")) { spawn_thread(look, NULL); return 1; }
    bool start = !strcmp(step, "start");
    if (start && strlen(path) < 5) return 0;
    lock(r.l);
    bool busy = r.busy;
    if (start && !busy) r.busy = true;
    if (!start && busy) {
        if (r.want == GO) r.want = strcmp(step, "drop") ? KEEP : DROP;
        if (r.grabber) proc_kill(r.grabber);
        wake_all(r.l);
    }
    unlock(r.l);
    if (start == busy) return 0;
    if (!start) {
#ifndef _WIN32
        share_cancel();
#endif
        return 1;
    }
    Order *o = zalloc(sizeof *o);
    *o = (Order){ copy_str(str(get(ask, "project_id"))), copy_str(path), copy_str(str(get(ask, "source"))), (int)limit(num(get(ask, "lines"), 0), 240, 4320), (int)limit(num(get(ask, "fps"), 0), 1, 120),
        (int)limit(num(get(ask, "delay"), 0), 0, 60), num(get(ask, "cursor"), 0) != 0, num(get(ask, "clicks"), 0) != 0, num(get(ask, "sound"), 0) != 0, num(get(ask, "microphone"), 0) != 0 };
    spawn_thread(take, o);
    return 1;
}
