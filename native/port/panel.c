// Motion, Compare takes, Export, Canvas and AI providers on Linux and Windows. The Mac shows the same pages in a
// web view (native/crimson_panel.m); here they are in a browser window of their own. The browser talks to a small server
// in this program: on 127.0.0.1, below a path that is new whenever Crimson starts and that nobody can guess, and for
// nobody but its own page. web/panel is that page, with the editor inside.
// Previews are answered here. What people decide goes to src/panels.blood as a reply. The page never says where a file
// is: for a picture or a folder the desktop's own dialog opens.
#define _GNU_SOURCE
#define _CRT_RAND_S
#ifdef _WIN32
#include <winsock2.h>
#include <windows.h>
#include <shellapi.h>
typedef SOCKET Socket;
#define strncasecmp _strnicmp
#else
#include <arpa/inet.h>
#include <netinet/in.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <unistd.h>
typedef int Socket;
#define closesocket close
#endif
#include "port.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

enum { BODY = 32 << 20, HEAD = 8192, GUESTS = 32 };

typedef struct Line { struct Line *next; char *json; } Line;
/// An open editor. The thread that talks to its page and the one that watches it hold it too.
typedef struct {
    int refs;
    Doc doc;               // what src/panels.blood gave: the project, its timing and where its files are
    char *text;            // the same, for the page
    const char *kind, *id; // both in `doc`
    double asked;          // when a browser fetched the page, 0 until one does
    int page;              // that shows it, 0 until one does; loading it again makes a new one
    int ears;              // connections on which that page listens
    double lost;           // since when there are none
    bool bye;              // the page said that it goes: closed, or loaded again
    Line *lines;           // not told yet
    Reader *frames[2];     // one decoder per side, so scrubbing never reopens the other take
} Panel;

static struct {
    Lock *l;
    int port;              // 0 without a server
    char token[33], door[33]; // `door` opens once: the way in for a browser that is given an address
    char *web;             // the folder with the pages
    Panel *panel;          // the open one
    int pages;
} g;

static const struct { const char *kind, *name, *says; int w, h; } kinds[] = { // `says`: the words that end it
    { "motion", "Motion", " apply ", 1320, 834 },
    { "compare", "Compare takes", "", 1120, 760 },
    { "output", "Export", " save export draft resolve last reveal sheet srt transcribe xml subtitles reviewAt ", 740, 684 },
    { "canvas", "Canvas", " canvas ", 550, 520 },
    { "providers", "AI providers", " providers ", 790, 738 },
};
static const char closed[] = "{\"type\":\"close\"}";
static int kind_of(const char *name) {
    for (int i = 0; i < (int)(sizeof kinds / sizeof *kinds); i++) if (!strcmp(kinds[i].kind, name)) return i;
    return -1;
}

/// 32 letters and digits that the system has thrown its dice for.
static bool unguessable(char out[33]) {
    unsigned char raw[16];
    bool ok = true;
#ifdef _WIN32
    for (int i = 0; i < 4; i++) {
        unsigned v;
        ok = rand_s(&v) == 0 && ok;
        memcpy(raw + i * 4, &v, 4);
    }
#else
    FILE *f = file_open("/dev/urandom", "rb");
    ok = f && fread(raw, 1, sizeof raw, f) == sizeof raw;
    if (f) fclose(f);
#endif
    for (int i = 0; i < 16; i++) snprintf(out + i * 2, 3, "%02x", raw[i]);
    return ok;
}

static void drop(Panel *p) {
    lock(g.l);
    bool last = --p->refs == 0;
    unlock(g.l);
    if (!last) return;
    for (int i = 0; i < 2; i++) reader_free(p->frames[i]);
    for (Line *n = p->lines, *next; n; n = next) { next = n->next; free(n->json); free(n); }
    doc_free(&p->doc);
    free(p->text);
    free(p);
}

/// Tells the page something; takes the text.
static void tell(Panel *p, char *json) {
    Line *n = zalloc(sizeof *n), **at = &p->lines;
    n->json = json;
    lock(g.l);
    while (*at) at = &(*at)->next;
    *at = n;
    wake_all(g.l);
    unlock(g.l);
}

/// Closes the editor with the reply that src/panels.blood waits for; takes the text. Only the first one counts.
static void finish(Panel *p, char *reply) {
    lock(g.l);
    bool open = g.panel == p;
    if (open) { g.panel = NULL; wake_all(g.l); }
    unlock(g.l);
    if (!open) { free(reply); return; }
    answer(reply);
    drop(p);
}
static char *trouble(const char *what) {
    Buf b = { 0 };
    puts_(&b, "{\"type\":\"error\",\"error\":");
    put_json(&b, what);
    puts_(&b, "}");
    return b.p;
}
static void begin(const Panel *p, const char *type, Buf *b) {
    puts_(b, "{\"type\":");
    put_json(b, type);
    puts_(b, ",\"project_id\":");
    put_json(b, p->id);
}

// ---- What the page says -----------------------------------------------------------------------

static void put_value(Buf *b, const J *v) {
    if (!v || v->type == J_NULL) puts_(b, "null");
    else if (v->type == J_FALSE || v->type == J_TRUE) puts_(b, v->type == J_TRUE ? "true" : "false");
    else if (v->type == J_NUM) putf(b, v->num == floor(v->num) && fabs(v->num) < 1e15 ? "%.0f" : "%.17g", v->num);
    else if (v->type == J_STR) put_json(b, v->str);
    else {
        puts_(b, v->type == J_DICT ? "{" : "[");
        for (const J *c = v->child; c; c = c->next) {
            if (c != v->child) puts_(b, ",");
            if (v->type == J_DICT) { put_json(b, c->key); puts_(b, ":"); }
            put_value(b, c);
        }
        puts_(b, v->type == J_DICT ? "}" : "]");
    }
}

static char *full_path(const char *path) {
#ifdef _WIN32
    wchar_t *w = wide(path), *full = _wfullpath(NULL, w, 0);
    char *out = full ? narrow(full) : NULL;
    free(w);
#else
    char *full = realpath(path, NULL), *out = full ? copy_str(full) : NULL;
#endif
    free(full);
    return out;
}
/// Pictures on the layers have to be in the project's own folder, as check_layers in src/delivery.blood has it.
static bool own_files(const J *v, const char *folder) {
    if (!v) return true;
    if (v->key && !strcmp(v->key, "path") && *str(v)) {
        char *path = full_path(str(v));
        size_t n = strlen(folder);
#ifdef _WIN32
        bool ok = path && !_strnicmp(path, folder, n) && path[n] == '\\';
#else
        bool ok = path && !strncmp(path, folder, n) && path[n] == '/';
#endif
        free(path);
        if (!ok) return false;
    }
    for (const J *c = v->child; c; c = c->next) if (!own_files(c, folder)) return false;
    return true;
}

/// Only a take of the selected shot. Its current take uses the latest trim on the timeline.
static const J *comparison_take(const Panel *p, const J *m) {
    const char *id = str(get(m, "takeId")), *selected = str(get(p->doc.root, "selectedId"));
    if (!*id || !*selected || strcmp(selected, str(get(m, "shotId")))) return NULL;
    const J *shots = get(get(p->doc.root, "project"), "shots");
    for (const J *s = shots ? shots->child : NULL; s; s = s->next) {
        if (strcmp(str(get(s, "id")), selected)) continue;
        const J *takes = get(s, "takes");
        for (const J *t = takes ? takes->child : NULL; t; t = t->next) {
            if (strcmp(str(get(t, "id")), id)) continue;
            const J *source = !strcmp(str(get(p->doc.root, "currentTakeId")), id) ? s : t;
            return *str(get(source, "video_path")) ? source : NULL;
        }
    }
    return NULL;
}

/// A picture of the project with the page's settings. The clip is described as CrimsonClip in crimson_render.m does it.
static void preview(Panel *p, const J *m, Buf *out) {
    const J *project = get(p->doc.root, "project"), *shot = get(project, "shots");
    bool compare = !strcmp(p->kind, "compare");
    if (compare) shot = comparison_take(p, m);
    else for (shot = shot ? shot->child : NULL; shot && strcmp(str(get(shot, "id")), str(get(m, "shotId"))); ) shot = shot->next;
    char *folder = compare ? NULL : full_path(str(get(p->doc.root, "assets")));
    if (!shot || (!compare && (!folder || !own_files(get(m, "layers"), folder)))) {
        puts_(out, shot ? "{\"error\":\"Choose an image from this project's assets folder.\"" : "{\"error\":\"Choose a clip.\"");
    } else {
        const char *video = str(get(shot, "video_path")), *still = str(get(shot, "image_path")), *kind = str(get(shot, "kind"));
        const J *motion = compare ? NULL : get(m, "motion");
        bool photo = *still && (!strcmp(kind, "media") || !strcmp(kind, "gemini_image")) && !*str(get(shot, "headline")) && !*str(get(shot, "subheadline"));
        Buf b = { 0 };
        puts_(&b, "{\"request\":");
        // A comparison shows the two rendered sources before any layers or effects.
        if (compare) putf(&b, "{\"width\":%.0f,\"height\":%.0f,\"localMS\":%.17g}", num(get(m, "width"), 0), num(get(m, "height"), 0), num(get(m, "localMS"), 0));
        else put_value(&b, m);
        puts_(&b, ",\"clip\":{\"path\":");
        put_json(&b, photo && motion && motion->child ? still : *video ? video : still);
        puts_(&b, ",\"still\":");
        put_json(&b, still);
        puts_(&b, ",\"original\":");
        put_json(&b, photo ? still : "");
        puts_(&b, ",\"rendered\":");
        put_json(&b, video);
        putf(&b, ",\"motion_offset_ms\":%.0f,\"motion_span_ms\":%.0f,\"in_ms\":%.0f,\"len_ms\":%.0f,\"fps\":%.0f,\"motion\":", num(get(shot, "motion_offset_ms"), 0),
            num(get(shot, "motion_span_ms"), 0), num(get(shot, "trim_in_ms"), 0), num(get(shot, "duration_ms"), 0), num(get(get(project, "format"), "fps"), 30));
        put_value(&b, motion);
        puts_(&b, "}}");
        size_t room = 8 << 20;
        uint8_t *px = zalloc(room);
        int side = compare && num(get(m, "side"), 0) == 1;
        uint64_t n = panel_preview(&p->frames[side], (uint8_t *)b.p, b.n, px, room);
        if (n > 1 && n <= room) put(out, px, n - 1); // its last bracket is ours to write
        else puts_(out, "{\"error\":\"Try a smaller preview.\"");
        free(px);
        free(b.p);
    }
    free(folder);
    puts_(out, ",\"type\":\"preview\",\"id\":");
    put_value(out, get(m, "id"));
    puts_(out, "}");
}

/// Copies a picture into the project. The page gets the place of the copy.
static void pick_image(Panel *p) {
    const char *why = NULL, *folder = str(get(p->doc.root, "assets"));
    char *file = choose_one("Choose a picture", "Choose", "Pictures", "png jpg jpeg svg heic webp tif tiff", &why), *to = NULL;
    const char *name = file ? file : "";
    for (const char *c = name; *c; c++) if (*c == '/' || *c == '\\') name = c + 1;
    const char *end = strrchr(name, '.');
    Frame f = { 0 };
    if (file && end) {
        char id[33];
        FILE *in = file_open(file, "rb"), *out = NULL;
        if (in && unguessable(id)) out = file_open(to = format("%s/%s%s", folder, id, end), "wb");
        char part[65536];
        size_t n = 0;
        bool ok = out;
        while (ok && (n = fread(part, 1, sizeof part, in))) ok = fwrite(part, 1, n, out) == n;
        if (in) { ok = ok && !ferror(in); fclose(in); }
        if (out) ok = !fclose(out) && ok;
        if (!ok) why = "The picture could not be copied into the project.";
        else if (!still_read(to, 512, 512, &f)) why = "Crimson cannot read this picture.";
        if (why && to) remove_file(to);
    } else if (file) why = "Crimson cannot read this picture.";
    Buf b = { 0 };
    puts_(&b, "{\"type\":\"pickImage\",\"path\":");
    put_json(&b, to && !why ? to : "");
    puts_(&b, ",\"name\":");
    put_json(&b, name);
    if (why) { puts_(&b, ",\"error\":"); put_json(&b, why); }
    putf(&b, ",\"width\":%d,\"height\":%d}", f.w, f.h);
    tell(p, b.p);
    free((void *)f.plane[0]);
    free(file);
    free(to);
}

static void copy_exports(Panel *p) {
    const char *why = NULL;
    char *folder = choose_one("Copy the last export to a folder", "Copy here", "", "", &why);
    Buf b = { 0 };
    if (folder) {
        begin(p, "copyExports", &b);
        puts_(&b, ",\"path\":");
        put_json(&b, folder);
        puts_(&b, "}");
        answer(b.p); // src/panels.blood copies, and says how that went
    } else {
        puts_(&b, "{\"type\":\"copied\",\"error\":");
        put_json(&b, why ? why : "");
        puts_(&b, "}");
        tell(p, b.p);
    }
    free(folder);
}

typedef void Later(Panel *p);
/// Does what the page asks for. What takes a dialog comes back: it is done once the page has its answer.
static Later *obey(Panel *p, const J *m, Buf *out) {
    const char *type = str(get(m, "type")), *kind = p->kind;
    char *word = format(" %s ", type);
    Later *later = NULL;
    Buf b = { 0 };
    if (!strcmp(type, "cancel")) finish(p, copy_str("{\"type\":\"cancel\"}"));
    else if (!strcmp(type, "stay")) answer(copy_str("{\"type\":\"stay\"}"));
    else if (!strcmp(type, "bye")) {
        lock(g.l);
        p->bye = true;
        p->lost = now_ms();
        unlock(g.l);
    }
    else if ((!strcmp(kind, "motion") || !strcmp(kind, "compare")) && !strcmp(type, "preview")) preview(p, m, out);
    else if (!strcmp(kind, "compare") && !strcmp(type, "chooseTake") && comparison_take(p, m)) {
        begin(p, type, &b);
        puts_(&b, ",\"shotId\":");
        put_json(&b, str(get(p->doc.root, "selectedId")));
        puts_(&b, ",\"takeId\":");
        put_json(&b, str(get(m, "takeId")));
        puts_(&b, "}");
        finish(p, b.p);
    }
    else if (!strcmp(kind, "motion") && !strcmp(type, "pickImage")) later = pick_image;
    else if (!strcmp(kind, "output") && !strcmp(type, "copyExports")) later = copy_exports;
    else if (!strcmp(kind, "providers") && !strcmp(type, "models")) {
        begin(p, type, &b);
        putf(&b, ",\"provider\":\"%s\"}", strcmp(str(get(m, "provider")), "zen") ? "" : "zen");
        answer(b.p);
    } else if (*type && !strchr(type, ' ') && strstr(kinds[kind_of(kind)].says, word)) {
        begin(p, type, &b);
        for (const J *c = m->child; c; c = c->next) {
            if (!strcmp(c->key, "type") || !strcmp(c->key, "project_id") || !strcmp(c->key, "path") || !strcmp(c->key, "error")) continue;
            puts_(&b, ",");
            put_json(&b, c->key);
            puts_(&b, ":");
            put_value(&b, c);
        }
        puts_(&b, "}");
        finish(p, b.p);
    }
    free(word);
    return later;
}

// ---- The server -------------------------------------------------------------------------------

static bool send_all(Socket s, const void *data, size_t n) {
    for (const char *p = data; n;) {
#ifdef _WIN32
        int sent = send(s, p, n > 1 << 20 ? 1 << 20 : (int)n, 0);
#else
        ssize_t sent = send(s, p, n, MSG_NOSIGNAL);
#endif
        if (sent <= 0) return false;
        p += sent;
        n -= (size_t)sent;
    }
    return true;
}
static void respond(Socket s, const char *status, const char *type, const char *more, const void *body, size_t n) {
    char *head = format("HTTP/1.1 %s\r\nContent-Type: %s\r\nContent-Length: %zu\r\nConnection: close\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\n"
        "Referrer-Policy: no-referrer\r\nCross-Origin-Resource-Policy: same-origin\r\nContent-Security-Policy: frame-ancestors 'self'\r\n%s\r\n", status, type, n, more);
    if (send_all(s, head, strlen(head))) send_all(s, body, n);
    free(head);
}
static void refuse(Socket s, const char *status) { respond(s, status, "text/plain", "", status, strlen(status)); }
static void respond_json(Socket s, const Buf *b) { respond(s, "200 OK", "application/json", "", b->n ? b->p : "{}", b->n ? b->n : 2); }

static char *header(const char *head, const char *name) {
    size_t n = strlen(name);
    for (const char *line = strstr(head, "\r\n"); line; line = strstr(line + 2, "\r\n")) {
        if (strncasecmp(line + 2, name, n) || line[2 + n] != ':') continue;
        line += 3 + n;
        line += strspn(line, " \t");
        return format("%.*s", (int)strcspn(line, "\r\n"), line);
    }
    return copy_str("");
}

/// Only pages of the editor folders, which have plain names.
static void send_page(Socket s, const char *name) {
    static const char *const types[][2] = { { ".html", "text/html; charset=utf-8" }, { ".js", "text/javascript; charset=utf-8" }, { ".css", "text/css; charset=utf-8" } };
    const char *plain = "abcdefghijklmnopqrstuvwxyz", *file = strchr(name, '/'), *type = NULL;
    size_t n = file ? strspn(file + 1, plain) : 0;
    const char *end = n ? file + 1 + n : "";
    for (int i = 0; i < 3; i++) if (!strcmp(end, types[i][0])) type = types[i][1];
    bool ours = !strncmp(name, "panel/", 6) || !strncmp(name, "motion/", 7) || !strncmp(name, "compare/", 8) || !strncmp(name, "output/", 7);
    lock(g.l);
    char *path = ours && type ? format("%s/%s", g.web, name) : NULL;
    unlock(g.l);
    FILE *f = path ? file_open(path, "rb") : NULL;
    free(path);
    if (!f) { refuse(s, "404 Not Found"); return; }
    Buf b = { 0 };
    char part[16384];
    size_t got;
    while ((got = fread(part, 1, sizeof part, f))) put(&b, part, got);
    fclose(f);
    respond(s, "200 OK", type, "", b.p ? b.p : "", b.n);
    free(b.p);
}

/// The open editor, if this page shows it. To be dropped.
static Panel *shown_by(int page) {
    lock(g.l);
    Panel *p = g.panel && page && g.panel->page == page ? g.panel : NULL;
    if (p) p->refs++;
    unlock(g.l);
    return p;
}

/// A new page asks what to show.
static void welcome(Socket s) {
    Buf b = { 0 };
    lock(g.l);
    Panel *p = g.panel;
    if (p) {
        p->refs++;
        p->page = ++g.pages;
        p->ears = 0;
        p->lost = now_ms();
        p->bye = false;
        putf(&b, "{\"page\":%d,\"title\":\"%s\",\"payload\":", p->page, kinds[kind_of(p->kind)].name);
        wake_all(g.l);
    }
    unlock(g.l);
    if (p) {
        puts_(&b, p->text);
        puts_(&b, "}");
        drop(p);
    }
    respond_json(s, &b);
    free(b.p);
}

/// Stays open and tells the page what there is to tell, at last that the editor is closed. When nobody is there to hear
/// it any more, somebody has closed the window.
static void tell_all(Socket s, int page) {
    lock(g.l);
    Panel *p = g.panel && page && g.panel->page == page ? g.panel : NULL;
    if (p) { p->refs++; p->ears++; }
    unlock(g.l);
    const char *head = "HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nCache-Control: no-store\r\nConnection: close\r\nX-Content-Type-Options: nosniff\r\n\r\nretry: 500\n\n";
    for (bool open = send_all(s, head, strlen(head)) && p; open;) {
        lock(g.l);
        if (!p->lines && g.panel == p && p->page == page) wait_on(g.l, 500);
        bool mine = p->page == page;
        Line *n = mine ? p->lines : NULL;
        if (mine) p->lines = NULL;
        open = g.panel == p && mine;
        unlock(g.l);
        if (!n && open && !send_all(s, ":\n\n", 3)) break;
        for (Line *next; n; n = next) {
            next = n->next;
            char *event = format("data: %s\n\n", n->json);
            if (!send_all(s, event, strlen(event))) open = false;
            free(event);
            free(n->json);
            free(n);
        }
    }
    char *last = format("data: %s\n\n", closed);
    send_all(s, last, strlen(last));
    free(last);
    if (!p) return;
    lock(g.l);
    if (p->page == page && --p->ears == 0) p->lost = now_ms();
    unlock(g.l);
    drop(p);
}

/// Whether `a` begins with `b`. Takes no longer for a good guess than for a bad one.
static bool begins(const char *a, const char *b) {
    size_t n = strlen(b), same = 0;
    if (strlen(a) < n) return false;
    for (size_t i = 0; i < n; i++) same += a[i] == b[i];
    return same == n;
}

static void serve(Socket s) {
    char head[HEAD + 1], *end = NULL;
    size_t n = 0;
    while (!end) {
        int got = n < HEAD ? (int)recv(s, head + n, (int)(HEAD - n), 0) : 0;
        if (got <= 0) return;
        n += (size_t)got;
        head[n] = 0;
        end = strstr(head, "\r\n\r\n");
    }
    end[2] = 0;
    const char *body = end + 4;
    size_t have = n - (size_t)(body - head);
    char *host = header(head, "Host"), *origin = header(head, "Origin"), *length = header(head, "Content-Length");
    char *me = format("127.0.0.1:%d", g.port), *home = format("http://%s", me);
    bool post = !strncmp(head, "POST /", 6);
    char *path = head + (post ? 6 : 5);
    // Another site cannot be this one: not by a name that points here, nor by sending a form.
    bool ours = (post || !strncmp(head, "GET /", 5)) && !strcmp(host, me) && (post || *origin ? !strcmp(origin, home) : true);
    path[strcspn(path, " \r\n")] = 0;
    free(host);
    free(origin);
    free(me);
    free(home);
    long long size = atoll(length);
    free(length);
    if (!ours) { refuse(s, "403 Forbidden"); return; }
    lock(g.l);
    bool door = !post && *g.door && !strcmp(path, g.door);
    if (door) *g.door = 0;
    unlock(g.l);
    if (door) {
        char *to = format("Location: /%s/\r\n", g.token);
        respond(s, "303 See Other", "text/plain", to, "", 0);
        free(to);
        return;
    }
    if (!begins(path, g.token) || path[32] != '/') { refuse(s, "404 Not Found"); return; }
    path += 33;
    if (!post) {
        lock(g.l);
        if (!*path && g.panel && !g.panel->asked) g.panel->asked = now_ms();
        unlock(g.l);
        if (!strncmp(path, "hear?", 5)) tell_all(s, atoi(path + 5));
        else send_page(s, *path ? path : "panel/index.html");
        return;
    }
    if (size < 0 || size > BODY || (size_t)size < have) { refuse(s, "413 Content Too Large"); return; }
    uint8_t *data = zalloc((size_t)size + 1);
    memcpy(data, body, have);
    for (int got; have < (size_t)size; have += (size_t)got) {
        size_t left = (size_t)size - have;
        got = (int)recv(s, (char *)data + have, left > 1 << 20 ? 1 << 20 : (int)left, 0);
        if (got <= 0) { free(data); return; }
    }
    Panel *p = !strncmp(path, "say?", 4) ? shown_by(atoi(path + 4)) : NULL;
    Buf b = { 0 };
    Doc d;
    if (!strcmp(path, "hello")) welcome(s);
    else if (p && doc_read(&d, data, (size_t)size)) {
        Later *later = obey(p, d.root, &b);
        respond_json(s, &b);
        doc_free(&d);
        if (later) { shutdown(s, 2); later(p); }
    } else respond_json(s, &(Buf){ .p = (char *)closed, .n = sizeof closed - 1 }); // to a window that has done its part
    if (p) drop(p);
    free(b.p);
    free(data);
}

static atomic_int g_guests;
static void visit(void *arg) {
    Socket s = (Socket)(intptr_t)arg;
#ifdef _WIN32
    DWORD wait = 20000;
#else
    struct timeval wait = { 20, 0 };
#endif
    setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, (const char *)&wait, sizeof wait);
    setsockopt(s, SOL_SOCKET, SO_SNDTIMEO, (const char *)&wait, sizeof wait);
    serve(s);
    // Lets the other side read to the end before the connection is gone.
    shutdown(s, 1);
    char rest[512];
    for (int i = 0; i < 64 && recv(s, rest, sizeof rest, 0) > 0; i++) {}
    closesocket(s);
    atomic_fetch_sub(&g_guests, 1);
}
static void receive(void *arg) {
    Socket door = (Socket)(intptr_t)arg;
    for (;;) {
#ifdef _WIN32
        Socket s = accept(door, NULL, NULL);
        if (s == INVALID_SOCKET) { sleep_ms(50); continue; }
        SetHandleInformation((HANDLE)s, HANDLE_FLAG_INHERIT, 0);
#else
        Socket s = accept4(door, NULL, NULL, SOCK_CLOEXEC);
        if (s < 0) { sleep_ms(50); continue; }
#endif
        if (atomic_fetch_add(&g_guests, 1) >= GUESTS) { closesocket(s); atomic_fetch_sub(&g_guests, 1); }
        else spawn_thread(visit, (void *)(intptr_t)s);
    }
}
static void start_server(void) {
    g.l = lock_new();
#ifdef _WIN32
    WSADATA about;
    if (WSAStartup(MAKEWORD(2, 2), &about) != 0) return;
    Socket s = WSASocketW(AF_INET, SOCK_STREAM, 0, NULL, 0, WSA_FLAG_OVERLAPPED | WSA_FLAG_NO_HANDLE_INHERIT);
    if (s == INVALID_SOCKET) return;
    int size = sizeof(struct sockaddr_in), alone = 1;
    setsockopt(s, SOL_SOCKET, SO_EXCLUSIVEADDRUSE, (const char *)&alone, sizeof alone);
#else
    Socket s = socket(AF_INET, SOCK_STREAM | SOCK_CLOEXEC, 0);
    if (s < 0) return;
    socklen_t size = sizeof(struct sockaddr_in);
#endif
    struct sockaddr_in at = { .sin_family = AF_INET, .sin_addr.s_addr = htonl(INADDR_LOOPBACK) };
    if (!unguessable(g.token) || bind(s, (struct sockaddr *)&at, size) != 0 || listen(s, 16) != 0 || getsockname(s, (struct sockaddr *)&at, &size) != 0) {
        closesocket(s);
        return;
    }
    g.port = ntohs(at.sin_port);
    spawn_thread(receive, (void *)(intptr_t)s);
}

// ---- The window -------------------------------------------------------------------------------

/// For the browser's own files, so that it is not the one people surf with. One from Ubuntu's snap store sees no hidden
/// folders (as in bridges/web/record.py).
static char *browser_dir(void) {
    char *cache = cache_dir(), *dir = NULL;
#ifndef _WIN32
    char *real = realpath(browser(), NULL), *home = env("HOME");
    if (real && home && strstr(real, "snap")) dir = format("%s/snap/chromium/common/crimson", home);
    free(real);
    free(home);
#endif
    if (!dir) dir = format("%s/panel", cache);
    free(cache);
    make_dirs(dir);
#ifndef _WIN32
    chmod(dir, 0700);
#endif
    return dir;
}

/// A browser window without anything of a browser. The address stays out of the command line, where others can read it:
/// a page on the disk leads there. As it always has the same name, the browser knows the window again. Escape on the way
/// only stops the browser, so the page goes on, to say that the editor is not wanted.
static Proc *open_window(int k) {
    char *dir = browser_dir(), *file = format("%s/%s.html", dir, kinds[k].kind);
    FILE *f = file_open(file, "wb");
    Proc *p = NULL;
    if (f) {
        fprintf(f, "<!doctype html><meta charset=utf-8><meta name=theme-color content=\"#161617\"><style>html{background:#161617}</style><title>%s</title>"
            "<script>const there='http://127.0.0.1:%d/%s/';navigation.onnavigateerror=()=>setTimeout(()=>location.replace(there+'#cancel'));location.replace(there)</script>",
            kinds[k].name, g.port, g.token);
        fclose(f);
        char *url = file_url(file), *app = format("--app=%s", url), *own = format("--user-data-dir=%s/browser", dir), *size = format("--window-size=%d,%d", kinds[k].w, kinds[k].h + 32); // and the title bar
        char *x = env("DISPLAY"), *wayland = env("WAYLAND_DISPLAY"); // without the first it looks for the second only when told to
        p = run((const char *[]){
#ifndef _WIN32
            // On Wayland the window's class is made of the page's place, whatever --class says. This goes before it.
            "env", "CHROME_WEB_APP_DESKTOP_ID_PREFIX=crimson-",
#endif
            browser(), app, own, size, "--class=crimson", "--no-first-run", "--no-default-browser-check", "--disable-sync", "--disable-extensions",
            "--disable-background-networking", "--disable-component-update", "--password-store=basic", "--hide-crash-restore-bubble", wayland && !x ? "--ozone-platform=wayland" : NULL, NULL }, 0);
        free(x);
        free(wayland);
        free(url);
        free(app);
        free(own);
        free(size);
    }
    free(file);
    free(dir);
    return p;
}
/// Any other browser, in a tab. What others could read on the command line opens once, and for the browser first.
static Proc *open_tab(void) {
    char way[33];
    if (!unguessable(way)) return NULL;
    lock(g.l);
    memcpy(g.door, way, sizeof way);
    unlock(g.l);
    char *url = format("http://127.0.0.1:%d/%s", g.port, way);
#ifdef _WIN32
    Proc *p = run((const char *[]){ "explorer", url, NULL }, 0); // it always says that it failed
#else
    Proc *p = run((const char *[]){ "xdg-open", url, NULL }, 0);
#endif
    free(url);
    return p;
}

/// Opens the window, and does not wait for a page that never comes.
static void show(void *arg) {
    Panel *p = arg;
    bool tab = !browser(), open = true, asked = false, seen = false;
    Proc *b = tab ? open_tab() : open_window(kind_of(p->kind));
    int code = b ? 0 : 1;
    for (double last = now_ms() + 60000; open && !seen && !code && now_ms() < last;) {
        lock(g.l);
        wait_on(g.l, 250);
        open = g.panel == p;
        seen = p->page;
        asked = p->asked;
        if (asked) last = fmin(last, p->asked + 5000); // it has all it needs, unless Escape stopped it
        unlock(g.l);
        if (!b || !proc_over(b)) continue;
        // It ends with its last window, or at once when one was already open, which then shows the page.
        code = proc_end(b);
        b = NULL;
        if (!tab) last = fmin(last, now_ms() + 10000);
#ifdef _WIN32
        else code = 0; // explorer always says that it failed
#endif
    }
    if (open && !seen) {
        char *why = NULL; // somebody has closed or stopped it
        if (code && tab) why = copy_str("This editor opens in a browser. Install Chromium, Google Chrome, Microsoft Edge, Brave or Firefox.");
        else if (code) why = format("%s did not start. Open it once by itself to see why.", browser());
        else if (!asked && (b || tab)) why = copy_str("The browser did not open this editor. Open it once by itself, then try again.");
        finish(p, why ? trouble(why) : copy_str("{\"type\":\"cancel\"}"));
        free(why);
    }
    // Without its page the window would stay empty, as nothing can close it.
    // ponytail: it takes the window of a second Crimson along that opened one in this browser meanwhile. A profile for each would keep them apart.
    if (b && !tab && !seen) proc_kill(b);
    drop(p); // The browser can outlive the panel. Don't keep its decoders open while waiting.
    if (b) proc_end(b);
}

/// Notices when the window is closed.
static void watch(void *arg) {
    Panel *p = arg;
    for (bool open = true, gone = false; open && !gone;) {
        lock(g.l);
        wait_on(g.l, 250);
        open = g.panel == p;
        gone = p->page && (p->bye || !p->ears) && now_ms() - p->lost > (p->bye ? 1000 : 2500);
        unlock(g.l);
        if (gone) finish(p, copy_str("{\"type\":\"cancel\"}"));
    }
    drop(p);
}

/// Where the system lets a program do that.
static bool bring_forward(const Panel *p) {
#ifdef _WIN32
    char *title = format("%s – Crimson", kinds[kind_of(p->kind)].name);
    wchar_t *w = wide(title);
    HWND it = FindWindowW(L"Chrome_WidgetWin_1", w);
    free(w);
    free(title);
    if (!it) return false;
    if (IsIconic(it)) ShowWindow(it, SW_RESTORE);
    return SetForegroundWindow(it);
#else
    (void)p;
    return false;
#endif
}

/// Opens an editor, or tells the open one something: "catalog" and "copied" go to the page as they are, "close" asks it to
/// close and "raise" brings its window forward. 0 when that cannot be done, 2 for an editor in a window of its own.
uint64_t crimson_av_panel(const uint8_t *json, size_t n) {
    static atomic_int started;
    Doc d;
    if (!doc_read(&d, json, n)) return 0;
    const char *kind = str(get(d.root, "kind"));
    if (!strcmp(kind, "capture")) { // has no page
        uint64_t able = capture(d.root);
        doc_free(&d);
        return able;
    }
    once(&started, start_server);
    int k = kind_of(kind);
    lock(g.l);
    Panel *p = g.panel;
    if (p) p->refs++;
    unlock(g.l);
    uint64_t done = 0;
    if (k >= 0 && !p && g.port) {
        p = zalloc(sizeof *p);
        *p = (Panel){ .refs = 3, .doc = d, .text = format("%.*s", (int)n, (const char *)json), .kind = kind, .id = str(get(get(d.root, "project"), "id")) };
        lock(g.l);
        free(g.web);
        g.web = format("%s/web", str(get(d.root, "repo_root")));
        g.panel = p;
        unlock(g.l);
        spawn_thread(show, p);
        spawn_thread(watch, p);
        return 2;
    }
    if (p && (!strcmp(kind, "catalog") || !strcmp(kind, "copied"))) {
        tell(p, format("{\"type\":\"%s\",\"data\":%.*s}", kind, (int)n, (const char *)json));
        done = 1;
    } else if (p && !strcmp(kind, "close")) {
        if (!strcmp(p->kind, "motion") && p->page) { // it asks first when there is something to lose
            tell(p, copy_str("{\"type\":\"cancel\"}"));
            bring_forward(p);
        } else finish(p, copy_str("{\"type\":\"cancel\"}"));
        done = 1;
    } else if (p) done = bring_forward(p);
    if (p) drop(p);
    doc_free(&d);
    return done;
}
