// The timeline's pictures and waves on Linux and Windows. Small pictures of the footage and the loudness of the sounds
// are read in the background; crimson_av_paint puts together what is there, and says what it is still missing.
#include "port.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

/// A file on the timeline, as long as it stays as it is.
/// ponytail: never let go of; an hour of sound takes 360 KB.
typedef struct Source {
    struct Source *more;
    uint64_t id;
    char *path;
    bool known, film, still; // whether it was looked at yet, and what it is then
    int64_t last;            // of its pictures, in ms
    bool heard;
    uint8_t *top;            // the loudest of every 10 ms
    size_t have, room;
} Source;
/// A picture of a film, as large as its place on the timeline. Without pixels it cannot be read.
typedef struct { const Source *of; int64_t ms; int w, h; uint8_t *px; bool clear; uint64_t used; } Thumb; // clear: with alpha
typedef struct { enum { LOOK, WAVE, FILM } kind; Source *of; int64_t from, to; int w, h; } Job;

enum { STEP = 250, THUMBS = 600, WORKERS = 3, WANTED = 256 };
static Lock *l; // for all that follows
static Source *sources;
static Thumb thumbs[THUMBS];
static uint64_t paints;
static Job wanted[WANTED], working[WORKERS];
static int wanted_count, workers;
static double poked;
static bool unseen;

// ---- Reading --------------------------------------------------------------------------------

/// There is more to show. Not every small picture is worth a new round.
static void more_to_show(bool now) {
    unseen = true;
    if (!now && now_ms() - poked < 80) return;
    unseen = false;
    poked = now_ms();
    poke_media();
}

static void keep(const Job *j, int64_t ms, uint8_t *px, bool clear) {
    lock(l);
    Thumb *t = &thumbs[0];
    for (int i = 0; i < THUMBS; i++) {
        Thumb *o = &thumbs[i];
        if (o->of == j->of && o->ms == ms && o->w == j->w && o->h == j->h) { t = o; break; }
        if (o->used < t->used) t = o;
    }
    free(t->px);
    *t = (Thumb){ j->of, ms, j->w, j->h, px, clear, paints };
    more_to_show(false);
    unlock(l);
}
static uint8_t *small(const Frame *f, int w, int h) {
    Pic p = composite(f, w, h, NULL, NULL, 0, 0, f->alpha, (Range){ 0 }, NULL, (Exposure){ 0 });
    uint8_t *px = zalloc((size_t)w * (size_t)h * 4);
    screen_pixels(&p, px, f->alpha);
    pic_free(&p);
    return px;
}

static void read_film(const Job *j) {
    Media m;
    Frame f = { 0 };
    int count = (int)((j->to - j->from + STEP - 1) / STEP) + 1, i = 0;
    uint8_t *px = NULL;
    size_t size = (size_t)j->w * (size_t)j->h * 4;
    bool ok = media_probe(j->of->path, &m);
    if (ok && m.still) {
        if (still_read(j->of->path, j->w, j->h, &f)) {
            px = small(&f, j->w, j->h);
            free((void *)f.plane[0]);
        }
    } else if (ok) {
        double k = fmin(1, fmax(j->w / (m.w * m.aspect), j->h / (double)m.h)), at = fmin((double)j->from / 1000, m.duration - 1.5 / m.fps);
        Media s = media_sized(&m, ((int)ceil(m.w * k * fmax(1, m.aspect)) + 3) & ~3, ((int)ceil(m.h * k) + 3) & ~3);
        // Reading begins a little earlier, because the picture under a point in time began before it.
        double skip = fmax(0, at + m.start - m.file_start), lead = fmin(skip, 1.5 / m.fps);
        char *from = format("%.6f", skip - lead), *most = format("%d", count), *threads = format("%d", cores() / WORKERS + 1);
        char *filter = format("fps=4:start_time=%.6f:round=up,scale=%d:%d:flags=area", lead, s.w, s.h);
        const char *argv[] = { tool("ffmpeg"), "-nostdin", "-v", "error", "-threads", threads, "-ss", from, "-i", j->of->path, "-map", "0:V:0", "-an", "-sn", "-dn",
            "-vf", filter, "-frames:v", most, "-f", "rawvideo", "-pix_fmt", s.pix, "-", NULL };
        uint8_t *data = zalloc(s.bytes);
        Proc *p = run(argv, P_OUT);
        while (p && i < count && proc_read(p, data, s.bytes) == s.bytes) {
            frame_layout(&s, data, &f);
            free(px);
            px = small(&f, j->w, j->h);
            if (++i < count) keep(j, j->from + (i - 1) * STEP, memcpy(zalloc(size), px, size), f.alpha);
        }
        if (p) { proc_kill(p); proc_end(p); }
        free(data);
        free(from);
        free(most);
        free(threads);
        free(filter);
    }
    // The last one holds until the end.
    for (i = i ? i - 1 : 0; i < count; i++) keep(j, i == count - 1 ? j->to : j->from + i * STEP, px ? memcpy(zalloc(size), px, size) : NULL, f.alpha);
    free(px);
}

static void read_wave(Source *s) {
    const char *argv[] = { tool("ffmpeg"), "-nostdin", "-v", "error", "-i", s->path, "-map", "0:a:0", "-ac", "1", "-ar", "8000", "-f", "f32le", "-", NULL };
    enum { SECOND = 8000, SPAN = 80 };
    static _Thread_local float part[SECOND];
    Proc *p = run(argv, P_OUT);
    for (size_t got = sizeof part; p && got == sizeof part;) {
        got = proc_read(p, part, sizeof part);
        uint8_t tops[SECOND / SPAN];
        size_t n = got / sizeof *part / SPAN;
        for (size_t i = 0; i < n; i++) {
            float top = 0;
            for (int k = 0; k < SPAN; k++) top = fmaxf(top, fabsf(part[i * SPAN + (size_t)k]));
            tops[i] = (uint8_t)limit(top * 256, 0, 255);
        }
        lock(l);
        if (s->have + n > s->room) {
            uint8_t *old = s->top;
            s->room = (s->room + SECOND) * 2;
            s->top = zalloc(s->room);
            if (old) memcpy(s->top, old, s->have);
            free(old);
        }
        memcpy(s->top + s->have, tops, n);
        s->have += n;
        more_to_show(false);
        unlock(l);
    }
    if (p) proc_end(p);
}

static void work(void *unused) {
    (void)unused;
    lock(l);
    int me = workers++;
    for (;;) {
        if (!wanted_count) { wait_on(l, -1); continue; }
        Job j = working[me] = wanted[0];
        memmove(wanted, wanted + 1, (size_t)--wanted_count * sizeof *wanted);
        if (j.kind == WAVE) j.of->heard = true;
        unlock(l);
        Media m = { 0 };
        if (j.kind == LOOK) media_probe(j.of->path, &m);
        else if (j.kind == WAVE) read_wave(j.of);
        else read_film(&j);
        lock(l);
        if (j.kind == LOOK) {
            j.of->known = true;
            j.of->film = m.video;
            j.of->still = m.still;
            j.of->last = m.still ? 0 : (int64_t)fmax(0, m.duration * 1000 - 50);
        }
        working[me].of = NULL;
        if (unseen || j.kind == LOOK) more_to_show(true);
    }
}
static void begin(void) {
    l = lock_new();
    for (int i = 0; i < WORKERS; i++) spawn_thread(work, NULL);
}

/// Neighbours come from one run of ffmpeg.
static void want(Job j) {
    for (int i = 0; i < WORKERS + wanted_count; i++) {
        const Job *o = i < WORKERS ? &working[i] : &wanted[i - WORKERS];
        if (o->of == j.of && o->kind == j.kind && (j.kind != FILM || (o->w == j.w && o->h == j.h && j.from >= o->from && j.to <= o->to))) return;
    }
    Job *b = wanted_count ? &wanted[wanted_count - 1] : NULL;
    if (b && j.kind == FILM && b->kind == FILM && b->of == j.of && b->w == j.w && b->h == j.h && j.from > b->to && j.from - b->to <= 4000 && j.from - b->from <= 15000) b->to = j.to;
    else if (wanted_count < WANTED) wanted[wanted_count++] = j;
}

// ---- Painting -------------------------------------------------------------------------------

typedef struct { uint8_t *px; int w, h; double k; } Sheet; // k: pixels per point

static Source *source_of(const char *path) {
    FileInfo info;
    if (!*path || !file_info(path, &info)) return NULL;
    uint64_t id = 14695981039346656037u;
    for (const char *c = path; *c; c++) id = (id ^ (uint8_t)*c) * 1099511628211u;
    id = ((id ^ (uint64_t)info.size) * 1099511628211u ^ (uint64_t)info.mtime_ms) * 1099511628211u;
    Source *s = sources;
    while (s && s->id != id) s = s->more;
    if (!s) {
        s = zalloc(sizeof *s);
        *s = (Source){ .more = sources, .id = id, .path = copy_str(path) };
        sources = s;
    }
    return s;
}

/// `r` is in points, below the clip's name.
static void draw_film(Sheet *s, Source *of, Box r, double aspect, double in_ms, double px_ms, double view) {
    if (!of->known) { want((Job){ .kind = LOOK, .of = of }); return; }
    if (!of->film) return;
    double tw = fmax(12, r.h * fmax(.2, aspect)), k = s->k;
    int w = (int)ceil(tw * k) + 1, h = (int)ceil(r.h * k), y0 = (int)lround(r.y * k), end = (int)fmin(s->w, ceil((r.x + r.w) * k)), below = (int)fmin(s->h, ceil((r.y + r.h) * k));
    for (int64_t i = r.x < 0 ? (int64_t)floor(-r.x / tw) : 0; (double)i * tw < r.w && r.x + (double)i * tw < view; i++) {
        int64_t ms = (int64_t)(in_ms + ((double)i + .5) * tw / px_ms) / STEP * STEP + STEP / 2;
        if (of->still || ms > of->last) ms = of->last;
        // Until its own picture is there, the nearest one of the film stands in for it.
        Thumb *t = NULL, *nearest = NULL;
        for (int n = 0; n < THUMBS && !t; n++) {
            Thumb *o = &thumbs[n];
            if (o->of != of || o->w != w || o->h != h) continue;
            if (o->ms == ms) t = o;
            else if (o->px && (!nearest || llabs(o->ms - ms) < llabs(nearest->ms - ms))) nearest = o;
        }
        if (t) t->used = paints;
        else want((Job){ FILM, of, ms, ms, w, h });
        if (!t || !t->px) t = nearest;
        if (!t) continue;
        int left = (int)lround((r.x + (double)i * tw) * k), from = left < 0 ? 0 : left, to = (int)fmin(end, lround((r.x + (double)(i + 1) * tw) * k));
        if (to > left + w) to = left + w;
        for (int y = 0; from < to && y < h && y0 + y < below; y++) {
            uint8_t *to_ = s->px + ((size_t)(y0 + y) * (size_t)s->w + (size_t)from) * 4;
            const uint8_t *px = t->px + ((size_t)y * (size_t)w + (size_t)(from - left)) * 4;
            if (!t->clear) memcpy(to_, px, (size_t)(to - from) * 4);
            else for (int x = 0; x < to - from; x++) ink(to_ + x * 4, px + x * 4, 1);
        }
    }
}

static void draw_wave(Sheet *s, Source *of, Box r, const J *it, double in_ms, double px_ms, double view) {
    uint32_t rgb = (uint32_t)num(get(it, "ink"), 0);
    double gain = num(get(it, "gain"), 1), in = num(get(it, "fade_in"), 0), out = num(get(it, "fade_out"), 0);
    if (!of->heard) want((Job){ .kind = WAVE, .of = of });
    const uint8_t color[4] = { (uint8_t)(rgb >> 16), (uint8_t)(rgb >> 8), (uint8_t)rgb, 255 };
    double k = s->k, half = r.h / 2 - 2, mid = r.y + r.h / 2;
    if (!of->have) return;
    for (double x = r.x < 0 ? -floor(r.x / 2) * 2 : 0; x < r.w && r.x + x < view; x += 2) {
        int64_t a = (int64_t)((in_ms + x / px_ms) / 10), z = (int64_t)((in_ms + (x + 2) / px_ms) / 10);
        int top = 0;
        for (int64_t i = a < 0 ? 0 : a; (i < z || i == a) && i < (int64_t)of->have; i++) if (of->top[i] > top) top = of->top[i];
        double h = half * fmin(1, sqrt(top / 255.) * gain); // square root: quiet speech stays visible
        if (in > 0) h *= fmin(1, x / in);
        if (out > 0) h *= fmin(1, (r.w - x) / out);
        h = fmax(.5, h);
        double x0 = (r.x + x) * k, x1 = x0 + 1.25 * k, y0 = (mid - h) * k, y1 = (mid + h) * k;
        for (int py = (int)fmax(0, floor(y0)); py < y1 && py < s->h; py++) for (int px = (int)fmax(0, floor(x0)); px < x1 && px < s->w; px++)
            ink(s->px + ((size_t)py * (size_t)s->w + (size_t)px) * 4, color, (float)((fmin(px + 1, x1) - fmax(px, x0)) * (fmin(py + 1, y1) - fmax(py, y0))));
    }
}

/// How much of a pixel lies in a box with round corners.
static float inside(Box b, double r, int px, int py) {
    double x = px + .5, y = py + .5, dx = fmax(b.x + r - x, x - (b.x + b.w - r)), dy = fmax(b.y + r - y, y - (b.y + b.h - r));
    return (float)limit(.5 + r - (dx > 0 && dy > 0 ? hypot(dx, dy) : fmax(dx, dy)), 0, 1);
}

static void draw_item(Sheet *s, uint8_t *behind, const J *it, double view) {
    Box r = { num(get(it, "x"), 0), num(get(it, "y"), 0), num(get(it, "w"), 0), num(get(it, "h"), 0) };
    double px_ms = num(get(it, "px_ms"), 0), in_ms = num(get(it, "in_ms"), 0), top = num(get(it, "top"), 0), k = s->k, radius = fmin(3, r.w / 2) * k;
    if (r.w < 1 || r.h <= 0 || px_ms <= 0 || r.x > view || r.x + r.w < 0) return;
    Box b = { r.x * k, r.y * k, r.w * k, r.h * k };
    int x0 = (int)limit(floor(b.x), 0, s->w), x1 = (int)limit(ceil(b.x + b.w), 0, s->w), y0 = (int)limit(floor(b.y), 0, s->h), y1 = (int)limit(ceil(b.y + b.h), 0, s->h);
    uint32_t rgb = (uint32_t)num(get(it, "fill"), 0);
    const uint8_t color[4] = { (uint8_t)(rgb >> 16), (uint8_t)(rgb >> 8), (uint8_t)rgb, 255 };
    uint32_t solid;
    memcpy(&solid, color, 4);
    // Everything is painted over the edges, and then what was behind them comes back.
    for (int y = y0; y < y1; y++) {
        size_t at = ((size_t)y * (size_t)s->w + (size_t)x0) * 4;
        memcpy(behind + at, s->px + at, (size_t)(x1 - x0) * 4);
        uint32_t *row = (uint32_t *)(s->px + at);
        for (int x = 0; x < x1 - x0; x++) row[x] = solid;
    }
    Source *of = source_of(str(get(it, "path")));
    Box media = { r.x, r.y + top, r.w, r.h - top };
    if (of && media.h > 0) {
        const J *wave = get(it, "wave");
        if (wave && wave->type == J_TRUE) draw_wave(s, of, media, it, in_ms, px_ms, view);
        else draw_film(s, of, media, num(get(it, "aspect"), 1), in_ms, px_ms, view);
    }
    for (int y = y0; y < y1; y++) {
        bool all = y < b.y || y + 1 > b.y + b.h;
        for (int x = x0; x < x1; x++) {
            if (!all && x > b.x + radius && x + 1 < b.x + b.w - radius) x = (int)fmax(x, floor(b.x + b.w - radius) - 1);
            float in = inside(b, radius, x, y);
            if (in >= 1) continue;
            uint8_t *p = s->px + ((size_t)y * (size_t)s->w + (size_t)x) * 4, *q = behind + (p - s->px);
            for (int i = 0; i < 3; i++) p[i] = (uint8_t)(q[i] + (float)(p[i] - q[i]) * in + .5f);
        }
    }
}

// {w, h, scale, bg, items: [{wave, path, x, y, w, h, top, in_ms, px_ms, aspect, gain, fill, ink}]}, in points and 0xRRGGBB.
// `top` keeps a band for the clip's name free above the pictures or the wave.
uint64_t crimson_av_paint(const uint8_t *json, size_t len) {
    static atomic_int state;
    Doc d;
    if (!doc_read(&d, json, len)) return 0;
    double k = fmax(1, num(get(d.root, "scale"), 1)), w = num(get(d.root, "w"), 0), h = num(get(d.root, "h"), 0);
    Sheet s = { .w = (int)limit(ceil(w * k), 0, 1 << 20), .h = (int)limit(ceil(h * k), 0, 1 << 20), .k = k };
    bool ok = s.w >= 1 && s.h >= 1 && s.w <= 16384 && s.h <= 4096;
    if (ok) {
        size_t size = (size_t)s.w * (size_t)s.h * 4;
        uint32_t rgb = (uint32_t)num(get(d.root, "bg"), 0), solid;
        const uint8_t color[4] = { (uint8_t)(rgb >> 16), (uint8_t)(rgb >> 8), (uint8_t)rgb, 255 };
        uint8_t *behind = zalloc(size);
        s.px = zalloc(size);
        memcpy(&solid, color, 4);
        for (size_t i = 0; i < size / 4; i++) ((uint32_t *)s.px)[i] = solid;
        once(&state, begin);
        lock(l);
        paints++;
        wanted_count = 0; // what nobody looks at any more need not be read
        const J *items = get(d.root, "items");
        for (const J *it = items ? items->child : NULL; it; it = it->next) draw_item(&s, behind, it, w);
        if (wanted_count) wake_all(l);
        unlock(l);
        ok = show_pixels(SLOT_TIMELINE, s.px, s.w, s.h);
        free(behind);
        free(s.px);
    }
    doc_free(&d);
    return ok;
}
