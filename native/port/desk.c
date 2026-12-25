// What a desktop does for the editor on Linux and Windows: dialogs for files, a file shown in its folder, a word when a
// video is done. Each has a thread of its own, so the window never stands still. What people choose comes back as a reply,
// which src/panels.blood reads.
// A Linux desktop is asked over the session bus, through GLib: whoever has a desktop has that, and a server needs neither.
#define _GNU_SOURCE
#include "port.h"
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#define COBJMACROS
#include <windows.h>
#include <shellapi.h>
#include <shobjidl.h>
#else
#include <dlfcn.h>
#include <fcntl.h>
#include <signal.h>
#include <sys/prctl.h>
#include <unistd.h>
#include <wayland-client.h>
#include <xcb/xcb.h>
#endif

// ---- Replies: the window takes them one at a time --------------------------------------------

typedef struct Reply { struct Reply *next; char *json; } Reply;
static Reply *g_replies;
static Lock *g_lock;
static atomic_int g_ready;
static void get_ready(void) { g_lock = lock_new(); }

void answer(char *json) {
    once(&g_ready, get_ready);
    Reply *r = zalloc(sizeof *r), **at = &g_replies;
    r->json = json;
    lock(g_lock);
    while (*at) at = &(*at)->next;
    *at = r;
    unlock(g_lock);
    poke();
}

bool answered(void) {
    once(&g_ready, get_ready);
    lock(g_lock);
    bool some = g_replies != NULL;
    unlock(g_lock);
    return some;
}

/// The length of the oldest reply. It stays when there is no room for it.
uint64_t crimson_av_reply(uint8_t *out, size_t cap) {
    once(&g_ready, get_ready);
    lock(g_lock);
    Reply *r = g_replies;
    size_t n = r ? strlen(r->json) : 0;
    bool took = r && n <= cap;
    if (took) {
        memcpy(out, r->json, n);
        g_replies = r->next;
    }
    bool more = took && g_replies;
    unlock(g_lock);
    if (took) { free(r->json); free(r); }
    if (more) poke();
    return n;
}

// ---- What the editor wants -------------------------------------------------------------------

/// `types` are the ends of file names, one space apart, and `kind` what such files are; both empty for a folder. `name` is
/// what a new project may be called, `path` the folder to begin in, empty for the one from last time. `about` comes back
/// with the answer, for the editor to know what it was for. `page` is set for the dialogs of panel.c.
typedef struct { char *action, *path, *name, *title, *button, *kind, *types, *about; bool many; int turn; bool page; } Wish;
static atomic_int g_turn; // a dialog that is asked for again replaces the one that is open

static bool saves(const Wish *w) { return !strcmp(w->action, "new") || !strcmp(w->action, "duplicate"); }

static void complain(const char *what) {
    Buf b = { 0 };
    puts_(&b, "{\"type\":\"files\",\"error\":");
    put_json(&b, what);
    puts_(&b, "}");
    answer(b.p);
}

/// Ends the list with NULL; `n` counts what is in it.
static void add_path(char ***list, int *n, char *path) {
    char **more = realloc(*list, sizeof(char *) * (size_t)(*n + 2));
    if (!more) abort();
    more[(*n)++] = path;
    more[*n] = NULL;
    *list = more;
}

#ifdef _WIN32

static HWND g_window; // the editor's: it waits while a dialog is open

static char **choose(const Wish *w, const char **trouble) {
    char **list = NULL;
    int n = 0;
    bool save = saves(w), folder = !*w->types;
    if (FAILED(CoInitializeEx(NULL, COINIT_APARTMENTTHREADED | COINIT_DISABLE_OLE1DDE))) return NULL;
    IFileDialog *d = NULL;
    if (FAILED(CoCreateInstance(save ? &CLSID_FileSaveDialog : &CLSID_FileOpenDialog, NULL, CLSCTX_INPROC_SERVER, save ? &IID_IFileSaveDialog : &IID_IFileOpenDialog, (void **)&d))) {
        *trouble = "Windows could not open a dialog for files.";
        CoUninitialize();
        return NULL;
    }
    wchar_t *title = wide(w->title), *button = wide(w->button), *name = wide(w->name), *dir = wide(w->path);
    for (wchar_t *c = dir; *c; c++) if (*c == L'/') *c = L'\\';
    DWORD how = 0;
    IFileDialog_GetOptions(d, &how);
    how |= FOS_FORCEFILESYSTEM | FOS_NOCHANGEDIR | FOS_PATHMUSTEXIST;
    if (!save) how |= folder ? FOS_PICKFOLDERS : FOS_FILEMUSTEXIST;
    if (w->many) how |= FOS_ALLOWMULTISELECT;
    IFileDialog_SetOptions(d, how);
    IFileDialog_SetTitle(d, title);
    IFileDialog_SetOkButtonLabel(d, button);
    IShellItem *start = NULL;
    if (SUCCEEDED(SHCreateItemFromParsingName(dir, NULL, &IID_IShellItem, (void **)&start))) {
        IFileDialog_SetFolder(d, start);
        IShellItem_Release(start);
    }
    wchar_t *ends = NULL, *kind = NULL;
    if (save) {
        IFileDialog_SetFileTypes(d, 1, (&(COMDLG_FILTERSPEC){ L"Crimson project", L"*.crimson" }));
        IFileDialog_SetDefaultExtension(d, L"crimson");
        IFileDialog_SetFileName(d, name);
    } else if (!folder) {
        Buf b = { 0 };
        for (const char *c = w->types; *c;) {
            size_t k = strcspn(c, " ");
            putf(&b, "%s*.%.*s", b.n ? ";" : "", (int)k, c);
            c += k + (c[k] == ' ');
        }
        ends = wide(b.p);
        free(b.p);
        kind = wide(w->kind);
        IFileDialog_SetFileTypes(d, 2, ((COMDLG_FILTERSPEC[]){ { kind, ends }, { L"All files", L"*.*" } }));
    }
    if (SUCCEEDED(IFileDialog_Show(d, w->page ? GetForegroundWindow() : g_window))) { // a page's browser is in front
        IShellItemArray *all = NULL;
        IShellItem *one = NULL;
        DWORD count = 1;
        if (!save && SUCCEEDED(IFileOpenDialog_GetResults((IFileOpenDialog *)d, &all))) IShellItemArray_GetCount(all, &count);
        for (DWORD i = 0; i < count; i++) {
            PWSTR path = NULL;
            if (FAILED(all ? IShellItemArray_GetItemAt(all, i, &one) : IFileDialog_GetResult(d, &one))) continue;
            if (SUCCEEDED(IShellItem_GetDisplayName(one, SIGDN_FILESYSPATH, &path))) add_path(&list, &n, narrow(path));
            CoTaskMemFree(path);
            IShellItem_Release(one);
        }
        if (all) IShellItemArray_Release(all);
    }
    IFileDialog_Release(d);
    free(title);
    free(button);
    free(name);
    free(dir);
    free(ends);
    free(kind);
    CoUninitialize();
    return list;
}

static void show_file(const char *path) { (void)path; } // the toolkit does it

// Windows shows a message beside an icon near the clock as it shows those of its own apps.
static void say_so(const Wish *w) {
    NOTIFYICONDATAW n = { .cbSize = sizeof n, .hWnd = g_window, .uID = 1, .uFlags = NIF_ICON | NIF_TIP | NIF_INFO, .szTip = L"Crimson", .dwInfoFlags = NIIF_USER | NIIF_LARGE_ICON };
    wchar_t *title = wide(w->title), *text = wide(w->name), me[MAX_PATH];
    wcsncpy(n.szInfoTitle, title, sizeof n.szInfoTitle / sizeof(wchar_t) - 1);
    wcsncpy(n.szInfo, text, sizeof n.szInfo / sizeof(wchar_t) - 1);
    free(title);
    free(text);
    GetModuleFileNameW(NULL, me, MAX_PATH);
    ExtractIconExW(me, 0, &n.hBalloonIcon, &n.hIcon, 1);
    if (!n.hIcon) n.hIcon = LoadIconW(NULL, (LPCWSTR)IDI_APPLICATION);
    if (!Shell_NotifyIconW(NIM_ADD, &n)) return;
    FlashWindowEx(&(FLASHWINFO){ .cbSize = sizeof(FLASHWINFO), .hwnd = g_window, .dwFlags = FLASHW_TRAY | FLASHW_TIMERNOFG });
    sleep_ms(12000);
    Shell_NotifyIconW(NIM_DELETE, &n);
}

uint64_t crimson_av_prepare(void) { return 0; }
uint64_t crimson_av_belong(void) { return 0; } // the runtime's job object sees to it

bool share_closed(Share *s) { (void)s; return false; } // people choose from Crimson's own list
unsigned keep_awake(void) { return SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED); }
void sleep_again(unsigned awake) { (void)awake; SetThreadExecutionState(ES_CONTINUOUS); }

#else

typedef void *Any;
typedef void Heard(Any bus, const char *who, const char *path, const char *face, const char *signal, Any values, Any with);
static struct {
    Any (*bus)(int kind, Any stop, Any *error);
    void (*stay)(Any bus, int exits);
    const char *(*me)(Any bus);
    unsigned (*listen)(Any bus, const char *who, const char *face, const char *signal, const char *path, const char *first, int flags, Heard *heard, Any with, Any drop);
    void (*unlisten)(Any bus, unsigned id);
    Any (*call)(Any bus, const char *who, const char *path, const char *face, const char *method, Any values, Any type, int flags, int ms, Any stop, Any *error);
    Any (*values)(const char *text, ...); // written as GLib prints them, with % where an argument goes
    void (*read)(Any values, const char *format, ...);
    int (*find)(Any dictionary, const char *key, const char *format, ...);
    void (*drop)(Any values);
    Any (*loop)(void);
    void (*enter)(Any loop);
    void (*leave)(Any loop);
    int (*turn)(Any loop, int waits);
    void (*end)(Any loop);
    char *(*path)(const char *uri, char **host, Any *error);
    char *(*uri)(const char *path, const char *host, Any *error);
    Any (*call_files)(Any bus, const char *who, const char *path, const char *face, const char *method, Any values, Any type, int flags, int ms, Any given, Any *files, Any stop, Any *error);
    int (*file)(Any files, int index, Any *error);
    void (*child)(Any values, size_t index, const char *format, ...);
    void (*let_go)(Any object);
} g;
static Any g_bus;

static void reach_bus(void) {
    static const char *const names[] = { "g_bus_get_sync", "g_dbus_connection_set_exit_on_close", "g_dbus_connection_get_unique_name", "g_dbus_connection_signal_subscribe",
        "g_dbus_connection_signal_unsubscribe", "g_dbus_connection_call_sync", "g_variant_new_parsed", "g_variant_get", "g_variant_lookup", "g_variant_unref", "g_main_context_new",
        "g_main_context_push_thread_default", "g_main_context_pop_thread_default", "g_main_context_iteration", "g_main_context_unref", "g_filename_from_uri", "g_filename_to_uri",
        "g_dbus_connection_call_with_unix_fd_list_sync", "g_unix_fd_list_get", "g_variant_get_child", "g_object_unref" };
    _Static_assert(sizeof names / sizeof *names == sizeof g / sizeof(Any), "one name for each");
    Any lib = dlopen("libgio-2.0.so.0", RTLD_NOW);
    for (size_t i = 0; i < sizeof names / sizeof *names; i++) {
        Any f = lib ? dlsym(lib, names[i]) : NULL;
        if (!f) return;
        memcpy((char *)&g + i * sizeof f, &f, sizeof f);
    }
    g_bus = g.bus(2, NULL, NULL); // the session's
    if (g_bus) g.stay(g_bus, 0); // GLib would end the program with the session
}
static Any bus(void) {
    static atomic_int tried;
    once(&tried, reach_bus);
    return g_bus;
}

typedef struct { int code; Any values; } Outcome;
static void portal_heard(Any b, const char *who, const char *path, const char *face, const char *signal, Any values, Any with) {
    (void)b, (void)who, (void)path, (void)face, (void)signal;
    unsigned code;
    Any more;
    g.read(values, "(u@a{sv})", &code, &more);
    *(Outcome *)with = (Outcome){ (int)code, more };
}

#define PORTAL "org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop"
/// Asks a portal for something that people answer. `values` names `token` as its handle_token. -1 when there is no such
/// portal, 0 with what was chosen, 1 when they did not want to, 2 when it went wrong. Gives up when `turn` is over.
int ask_portal(const char *face, const char *method, void *values, const char *token, int turn, void **chosen) {
    char *who = copy_str(g.me(g_bus) + 1);
    for (char *c = who; *c; c++) if (*c == '.') *c = '_';
    char *path = format("/org/freedesktop/portal/desktop/request/%s/%s", who, token);
    Outcome heard = { .code = -1 };
    Any loop = g.loop();
    g.enter(loop);
    unsigned id = g.listen(g_bus, "org.freedesktop.portal.Desktop", "org.freedesktop.portal.Request", "Response", path, NULL, 0, portal_heard, &heard, NULL);
    Any got = g.call(g_bus, PORTAL, face, method, values, NULL, 0, -1, NULL, NULL);
    while (got && heard.code < 0) {
        while (g.turn(loop, 0)) {}
        if (heard.code < 0 && atomic_load(&g_turn) != turn) {
            Any closed = g.call(g_bus, "org.freedesktop.portal.Desktop", path, "org.freedesktop.portal.Request", "Close", NULL, NULL, 0, 1000, NULL, NULL);
            if (closed) g.drop(closed);
            heard.code = 1;
        }
        if (heard.code < 0) sleep_ms(30);
    }
    if (got) g.drop(got);
    g.unlisten(g_bus, id);
    while (g.turn(loop, 0)) {}
    g.leave(loop);
    g.end(loop);
    free(path);
    free(who);
    if (heard.code == 0) *chosen = heard.values;
    else if (heard.values) g.drop(heard.values);
    return heard.code;
}

static char **ask_program(const Wish *w, const char *program, bool kde) {
    const char *argv[12] = { program };
    int n = 1, count = 0;
    bool save = saves(w), folder = !save && !*w->types;
    Buf ends = { 0 };
    for (const char *c = w->types; *c;) {
        size_t k = strcspn(c, " ");
        putf(&ends, " *.%.*s *.", (int)k, c);
        for (size_t i = 0; i < k; i++) { char up = (char)(c[i] >= 'a' && c[i] <= 'z' ? c[i] - 32 : c[i]); put(&ends, &up, 1); }
        c += k + (c[k] == ' ');
    }
    char *home = env("HOME"), *start = format("%s/%s", *w->path ? w->path : home ? home : "", save ? w->name : "");
    char *kinds = ends.p ? format(kde ? "%s (%s)" : "%s |%s", w->kind, ends.p + kde) : NULL;
    char *title = format("--title=%s", w->title), *at = format("--filename=%s", start), *filter = kinds ? format("--file-filter=%s", kinds) : NULL;
    if (kde) {
        argv[n++] = "--title";
        argv[n++] = w->title;
        argv[n++] = save ? "--getsavefilename" : folder ? "--getexistingdirectory" : "--getopenfilename";
        argv[n++] = start;
        if (kinds) argv[n++] = kinds;
        if (w->many) { argv[n++] = "--multiple"; argv[n++] = "--separate-output"; }
    } else {
        argv[n++] = "--file-selection";
        argv[n++] = title;
        argv[n++] = at;
        if (save) argv[n++] = "--save";
        if (folder) argv[n++] = "--directory";
        if (w->many) { argv[n++] = "--multiple"; argv[n++] = "--separator=\n"; }
        if (filter) argv[n++] = filter;
    }
    char *said = run_text(argv, NULL), **list = NULL;
    for (char *c = said; c && *c;) {
        size_t k = strcspn(c, "\n");
        if (*c == '/') add_path(&list, &count, format("%.*s", (int)k, c));
        c += k + (c[k] == '\n');
    }
    free(said);
    free(ends.p);
    free(home);
    free(start);
    free(kinds);
    free(title);
    free(at);
    free(filter);
    return list;
}

static uint32_t x_atom(xcb_connection_t *x, const char *name) {
    xcb_intern_atom_reply_t *r = xcb_intern_atom_reply(x, xcb_intern_atom(x, 1, (uint16_t)strlen(name), name), NULL);
    uint32_t atom = r ? r->atom : 0;
    free(r);
    return atom;
}
/// The editor's window in the words of a portal. Without it GNOME opens a dialog behind the window that asked.
// ponytail: "" under Wayland, where only the toolkit could tell (xdg-foreign); those desktops bring a new window to the front
static char *our_window(void) {
    int nr = 0;
    uint32_t found = 0;
    xcb_connection_t *x = xcb_connect(NULL, &nr);
    if (!xcb_connection_has_error(x)) {
        uint32_t list = x_atom(x, "_NET_CLIENT_LIST"), owner = x_atom(x, "_NET_WM_PID");
        for (xcb_screen_iterator_t at = xcb_setup_roots_iterator(xcb_get_setup(x)); at.rem && !found; xcb_screen_next(&at)) {
            xcb_get_property_reply_t *all = xcb_get_property_reply(x, xcb_get_property(x, 0, at.data->root, list, XCB_ATOM_WINDOW, 0, 4096), NULL);
            for (int i = 0; all && i < xcb_get_property_value_length(all) / 4 && !found; i++) {
                uint32_t w = ((uint32_t *)xcb_get_property_value(all))[i];
                xcb_get_property_reply_t *pid = xcb_get_property_reply(x, xcb_get_property(x, 0, w, owner, XCB_ATOM_CARDINAL, 0, 1), NULL);
                if (pid && xcb_get_property_value_length(pid) == 4 && *(uint32_t *)xcb_get_property_value(pid) == (uint32_t)getpid()) found = w;
                free(pid);
            }
            free(all);
        }
    }
    xcb_disconnect(x);
    return found ? format("x11:%x", found) : copy_str("");
}

// ---- The screen, for native/port/capture.c ----

#define CAST "org.freedesktop.portal.ScreenCast"
/// What the desktop can share, as a sum of bits; 0 without such a portal.
static unsigned cast_can(const char *what) {
    Any got = bus() ? g.call(g_bus, PORTAL, "org.freedesktop.DBus.Properties", "Get", g.values("(%s, %s)", CAST, what), NULL, 0, -1, NULL, NULL) : NULL, in;
    unsigned v = 0;
    if (!got) return 0;
    g.read(got, "(v)", &in);
    g.read(in, "u", &v);
    g.drop(in);
    g.drop(got);
    return v;
}
bool share_possible(void) { return cast_can("AvailableSourceTypes") != 0; }

static void share_over(Any b, const char *who, const char *path, const char *face, const char *signal, Any values, Any with) {
    (void)b, (void)who, (void)path, (void)face, (void)signal, (void)values;
    ((Share *)with)->closed = true;
}
int share_screen(bool cursor, Share *s) {
    unsigned types = cast_can("AvailableSourceTypes") & 3, modes = cast_can("AvailableCursorModes"); // a display is 1, a window 2
    if (!types) return -1;
    int turn = atomic_fetch_add(&g_turn, 1) + 1;
    char token[3][40];
    for (int i = 0; i < 3; i++) snprintf(token[i], sizeof token[i], "crimson%d_%d", turn, i);
    Any got = NULL;
    int code = ask_portal(CAST, "CreateSession", g.values("({'handle_token': <%s>, 'session_handle_token': <%s>},)", token[0], token[0]), token[0], turn, &got);
    if (code) return code;
    const char *session = NULL;
    if (!g.find(got, "session_handle", "&s", &session)) g.find(got, "session_handle", "&o", &session);
    if (session) s->session = copy_str(session);
    g.drop(got);
    if (!s->session) return -1;
    s->loop = g.loop();
    g.enter(s->loop);
    s->heard = g.listen(g_bus, "org.freedesktop.portal.Desktop", "org.freedesktop.portal.Session", "Closed", s->session, NULL, 0, share_over, s, NULL);
    g.leave(s->loop);
    unsigned mode = cursor ? 2 : 1; // drawn into the picture, or left out
    if (modes && !(modes & mode)) mode = modes & 3 ? modes & 3 : 1;
    code = ask_portal(CAST, "SelectSources", g.values("(%o, {'handle_token': <%s>, 'types': <%u>, 'multiple': <false>, 'cursor_mode': <%u>})", s->session, token[1], types, mode), token[1], turn, &got);
    if (code) return code;
    g.drop(got);
    char *parent = our_window();
    code = ask_portal(CAST, "Start", g.values("(%o, %s, {'handle_token': <%s>})", s->session, parent, token[2]), token[2], turn, &got);
    free(parent);
    if (code) return code;
    Any streams = NULL, files = NULL, answer_ = NULL;
    if (g.find(got, "streams", "@a(ua{sv})", &streams)) {
        g.child(streams, 0, "(ua{sv})", &s->node, NULL);
        g.drop(streams);
        answer_ = g.call_files(g_bus, PORTAL, CAST, "OpenPipeWireRemote", g.values("(%o, @a{sv} {})", s->session), NULL, 0, -1, NULL, &files, NULL, NULL);
    }
    g.drop(got);
    int index = 0;
    if (answer_) { g.read(answer_, "(h)", &index); g.drop(answer_); }
    s->fd = files ? g.file(files, index, NULL) : -1;
    if (files) g.let_go(files);
    return s->fd < 0 ? -1 : 0;
}
bool share_closed(Share *s) {
    while (s->loop && g.turn(s->loop, 0)) {}
    return s->closed;
}
void share_end(Share *s) {
    if (s->session) {
        Any gone = s->closed ? NULL : g.call(g_bus, "org.freedesktop.portal.Desktop", s->session, "org.freedesktop.portal.Session", "Close", NULL, NULL, 0, 5000, NULL, NULL);
        if (gone) g.drop(gone);
    }
    if (s->loop) {
        g.unlisten(g_bus, s->heard);
        while (g.turn(s->loop, 0)) {}
        g.end(s->loop);
    }
    free(s->session);
    *s = (Share){ .fd = -1 };
}
void share_cancel(void) { atomic_fetch_add(&g_turn, 1); }

#define SAVER "org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver", "org.freedesktop.ScreenSaver"
unsigned keep_awake(void) {
    Any got = bus() ? g.call(g_bus, SAVER, "Inhibit", g.values("('Crimson', 'Recording the screen')"), NULL, 0, 3000, NULL, NULL) : NULL;
    unsigned awake = 0;
    if (got) { g.read(got, "(u)", &awake); g.drop(got); }
    return awake;
}
void sleep_again(unsigned awake) {
    Any got = awake ? g.call(g_bus, SAVER, "UnInhibit", g.values("(%u,)", awake), NULL, 0, 3000, NULL, NULL) : NULL;
    if (got) g.drop(got);
}

static char **choose(const Wish *w, const char **trouble) {
    char **list = NULL;
    int n = 0;
    if (bus()) {
        char *parent = our_window();
        char token[40];
        snprintf(token, sizeof token, "crimson%d", w->turn);
        Any values, chosen;
        if (saves(w)) {
            values = g.values("(%s, %s, {'handle_token': <%s>, 'accept_label': <%s>, 'current_name': <%s>, 'current_folder': <%^ay>})", parent, w->title, token, w->button, w->name, w->path);
        } else if (!*w->types) {
            values = g.values("(%s, %s, {'handle_token': <%s>, 'accept_label': <%s>, 'directory': <true>, 'current_folder': <%^ay>})", parent, w->title, token, w->button, w->path);
        } else {
            Buf b = { 0 };
            puts_(&b, "(%s, %s, {'handle_token': <%s>, 'accept_label': <%s>, 'multiple': <%b>, 'filters': <[(%s, [");
            for (const char *c = w->types; *c;) {
                puts_(&b, c == w->types ? "(uint32 0, '*." : ", (0, '*.");
                for (; *c && *c != ' '; c++) putf(&b, *c >= 'a' && *c <= 'z' ? "[%c%c]" : "%c", *c, *c - 32); // *.[mM][pP]4
                puts_(&b, "')");
                if (*c) c++;
            }
            puts_(&b, "]), ('All files', [(0, '*')])]>");
            if (*w->path) puts_(&b, ", 'current_folder': <%^ay>");
            puts_(&b, "})");
            values = g.values(b.p, parent, w->title, token, w->button, (int)w->many, w->kind, w->path);
            free(b.p);
        }
        free(parent);
        int code = ask_portal("org.freedesktop.portal.FileChooser", saves(w) ? "SaveFile" : "OpenFile", values, token, w->turn, &chosen);
        char **uris = NULL;
        if (code == 0 && g.find(chosen, "uris", "^as", &uris)) {
            for (char **u = uris; *u; u++) {
                char *path = g.path(*u, NULL, NULL);
                if (path) add_path(&list, &n, path);
            }
        }
        if (code >= 0) return list;
    }
    char *zenity = find_program("zenity"), *kdialog = find_program("kdialog");
    if (zenity || kdialog) list = ask_program(w, zenity ? zenity : kdialog, !zenity);
    else *trouble = "This desktop has no dialog for files. Install xdg-desktop-portal-gtk or zenity.";
    free(zenity);
    free(kdialog);
    return list;
}

static void show_file(const char *path) {
    FileInfo i;
    if (!file_info(path, &i)) {
        char *what = format("That file is no longer there: %s", path);
        complain(what);
        free(what);
        return;
    }
    Any shown = NULL;
    char *uri = bus() ? g.uri(path, NULL, NULL) : NULL;
    if (uri) shown = g.call(g_bus, "org.freedesktop.FileManager1", "/org/freedesktop/FileManager1", "org.freedesktop.FileManager1", "ShowItems",
        g.values("(%^as, '')", (const char *[]){ uri, NULL }), NULL, 0, 10000, NULL, NULL);
    if (shown) { g.drop(shown); return; }
    char *folder = copy_str(path), *end = strrchr(folder, '/');
    if (end && end != folder && !i.dir) *end = 0;
    Proc *p = run((const char *[]){ "xdg-open", folder, NULL }, 0);
    if (p) proc_end(p);
    else complain("This desktop has no program that shows folders.");
}

static void say_so(const Wish *w) {
    if (!bus()) return;
    Any shown = g.call(g_bus, "org.freedesktop.Notifications", "/org/freedesktop/Notifications", "org.freedesktop.Notifications", "Notify",
        g.values("('Crimson', uint32 0, 'crimson', %s, %s, @as [], {'desktop-entry': <'crimson'>}, int32 -1)", w->title, w->name), NULL, 0, 10000, NULL, NULL);
    if (shown) g.drop(shown);
}

// Some desktops, GNOME above all, leave the title bar to every Wayland app, and the toolkit draws none. Under X11 the
// same desktops give a window everything.
static char *g_wayland;
static void see_global(void *found, struct wl_registry *r, uint32_t name, const char *face, uint32_t version) {
    (void)r, (void)name, (void)version;
    if (!strcmp(face, "zxdg_decoration_manager_v1")) *(bool *)found = true;
}
static void lose_global(void *found, struct wl_registry *r, uint32_t name) { (void)found, (void)r, (void)name; }

/// Before the window opens. crimson_av_open puts things back, for the programs that the editor starts.
uint64_t crimson_av_prepare(void) {
    hear_signals();
    char *x = env("DISPLAY"), *wayland = env("WAYLAND_DISPLAY");
    struct wl_display *d = x && wayland ? wl_display_connect(NULL) : NULL;
    if (d) {
        bool bars = false;
        struct wl_registry *r = wl_display_get_registry(d);
        wl_registry_add_listener(r, &(struct wl_registry_listener){ see_global, lose_global }, &bars);
        bool asked = wl_display_roundtrip(d) >= 0;
        wl_registry_destroy(r);
        wl_display_disconnect(d);
        if (asked && !bars) {
            g_wayland = wayland;
            wayland = NULL;
            unsetenv("WAYLAND_DISPLAY");
        }
    }
    free(x);
    free(wayland);
    return 0;
}

// A program with a time limit leads a process group of its own, so that the limit ends all it has started. Whoever ends only the
// job's group leaves it running: a Blender for hours. The system lists what the job's own thread has started.
static char g_started[48];
static void end_all(int sig) {
    (void)sig;
    char list[2048];
    int f = open(g_started, O_RDONLY | O_CLOEXEC);
    ssize_t n = f >= 0 ? read(f, list, sizeof list) : 0;
    pid_t pid = 0;
    for (ssize_t i = 0; i < n; i++) {
        if (list[i] >= '0' && list[i] <= '9') pid = pid * 10 + list[i] - '0';
        else if (pid > 0) kill(-pid, SIGKILL), pid = 0;
    }
    kill(0, SIGKILL);
}
/// A job that is stopped ends with everything it has started, and so does one whose editor has ended, however it did. (The system
/// goes by the thread that started the job. That is the window's, which is there as long as the editor.)
uint64_t crimson_av_belong(void) {
    if (getpgrp() != getpid()) return 0; // somebody runs it by hand, among other programs
    snprintf(g_started, sizeof g_started, "/proc/self/task/%d/children", (int)getpid());
    signal(SIGTERM, end_all);
    return prctl(PR_SET_PDEATHSIG, SIGTERM) == 0;
}

#endif

char *choose_one(const char *title, const char *button, const char *kind, const char *types, const char **why) {
    char **list = choose(&(Wish){ .action = "open", .path = "", .name = "", .title = (char *)title, .button = (char *)button, .kind = (char *)kind,
        .types = (char *)types, .turn = atomic_fetch_add(&g_turn, 1) + 1, .page = true }, why), *first = list ? *list : NULL;
    for (char **p = list; p && *p; p++) if (p != list) free(*p);
    free(list);
    return first;
}

#ifdef _WIN32
static BOOL CALLBACK is_editor(HWND w, LPARAM out) {
    wchar_t name[32] = { 0 };
    GetClassNameW(w, name, 32);
    if (wcscmp(name, L"BloodUiWindowClass")) return TRUE;
    *(HWND *)out = w;
    return FALSE;
}
#endif

/// The window is open.
void desk_open(void) {
#ifdef _WIN32
    EnumThreadWindows(GetCurrentThreadId(), is_editor, (LPARAM)&g_window);
    // The toolkit gives it no icon.
    wchar_t me[MAX_PATH];
    HICON big = NULL, little = NULL; // `small` is a macro of Windows
    GetModuleFileNameW(NULL, me, MAX_PATH);
    ExtractIconExW(me, 0, &big, &little, 1);
    if (big) SendMessageW(g_window, WM_SETICON, ICON_BIG, (LPARAM)big);
    if (little) SendMessageW(g_window, WM_SETICON, ICON_SMALL, (LPARAM)little);
#else
    if (g_wayland) setenv("WAYLAND_DISPLAY", g_wayland, 1);
#endif
}

static void grant(void *with) {
    Wish *w = with;
    if (!strcmp(w->action, "reveal")) show_file(w->path);
    else if (!strcmp(w->action, "notify")) say_so(w);
    else {
        const char *trouble = NULL;
        char **list = choose(w, &trouble);
        if (trouble) complain(trouble);
        if (list && atomic_load(&g_turn) == w->turn) {
            Buf b = { 0 };
            puts_(&b, "{\"type\":\"files\",\"action\":");
            put_json(&b, w->action);
            puts_(&b, ",\"about\":");
            put_json(&b, w->about);
            puts_(&b, ",\"paths\":[");
            for (char **p = list; *p; p++) {
                if (p != list) puts_(&b, ",");
                put_json(&b, *p);
            }
            puts_(&b, "]}");
            answer(b.p);
        }
        for (char **p = list; p && *p; p++) free(*p);
        free(list);
    }
    char *all[] = { w->action, w->path, w->name, w->title, w->button, w->kind, w->types, w->about };
    for (size_t i = 0; i < sizeof all / sizeof *all; i++) free(all[i]);
    free(w);
}

uint64_t crimson_av_document(const uint8_t *json, size_t n) {
    Doc d;
    if (!doc_read(&d, json, n)) return 0;
    Wish *w = zalloc(sizeof *w);
    *w = (Wish){ copy_str(str(get(d.root, "action"))), copy_str(str(get(d.root, "path"))), copy_str(str(get(d.root, "name"))), copy_str(str(get(d.root, "title"))),
        copy_str(str(get(d.root, "button"))), copy_str(str(get(d.root, "kind"))), copy_str(str(get(d.root, "types"))), copy_str(str(get(d.root, "about"))), num(get(d.root, "many"), 0) != 0, 0, false };
    doc_free(&d);
#ifdef _WIN32
    HWND now = GetActiveWindow();
    if (now) g_window = now;
#endif
    if (strcmp(w->action, "reveal") && strcmp(w->action, "notify")) w->turn = atomic_fetch_add(&g_turn, 1) + 1;
    spawn_thread(grant, w);
    return 1;
}
