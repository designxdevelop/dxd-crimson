// Clips, layers and effects put together into one picture, the way native/crimson_motion.m does it with Core Image.
// The filters follow measurements of the Mac's.
#include "port.h"
#include "../crimson_blood.h"
#include <limits.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

typedef float V4 __attribute__((vector_size(16), aligned(4)));
static inline V4 *px(const Pic *p, int x, int y) { return (V4 *)(p->px + ((size_t)y * (size_t)p->w + (size_t)x) * 4); }
static inline float unit(double x) { return x <= 0 ? 0 : x >= 1 ? 1 : (float)x; }
static double percent(double x) { return limit(x, -100000, 100000) / 100; }

// ---- Time -----------------------------------------------------------------------------------

static double ease(const J *key, double t) {
    const char *mode = str(get(key, "easing"));
    int32_t code = 0;
    double x1 = 0.25, y1 = 0.1, x2 = 0.25, y2 = 1.0;
    if (!strcmp(mode, "hold")) code = 1;
    else if (!strcmp(mode, "easeIn")) code = 2;
    else if (!strcmp(mode, "easeOut")) code = 3;
    else if (!strcmp(mode, "easeInOut")) code = 4;
    else if (!strcmp(mode, "spring")) code = 5;
    else if (!strcmp(mode, "bounce")) code = 6;
    else if (!strcmp(mode, "bezier")) {
        const J *curve = get(key, "curve");
        if (curve && curve->type == J_LIST && curve->count == 4) {
            const J *a = curve->child, *b = a->next, *c = b->next;
            code = 7;
            x1 = num(a, .25);
            y1 = num(b, .1);
            x2 = num(c, .25);
            y2 = num(c->next, 1);
        }
    }
    return crimson_blood_keyframe_ease(t, code, x1, y1, x2, y2);
}

/// The settings of a clip or layer at a moment: its own, changed for the shape of the canvas and moved by keyframes.
typedef struct { const J *base, *patch; double ms; } Spec;

static Spec for_aspect(const J *base, double w, double h) {
    Spec s = { base, NULL, 0 };
    const J *all = get(base, "overrides");
    double best = 1.1 / fmin(w, h); // sizes can be rounded by a pixel
    for (const J *o = all && all->type == J_DICT ? all->child : NULL; o; o = o->next) {
        const char *colon = strchr(o->key, ':');
        if (!colon || strchr(colon + 1, ':')) continue;
        double a = strtod(o->key, NULL), b = strtod(colon + 1, NULL), error;
        if (a <= 0 || b <= 0 || (error = fabs(h * a / (w * b) - 1)) >= best) continue;
        best = error;
        s.patch = o->type == J_DICT ? o : NULL;
    }
    return s;
}
static const J *raw(const Spec *s, const char *key) {
    const J *v = s->patch ? get(s->patch, key) : NULL;
    return v ? v : get(s->base, key);
}
// These draws have to be identical to the native Motion editor, including overflow at 32 bits.
static uint32_t draw_number(uint32_t seed, uint32_t n) {
    uint32_t v = (seed ^ (n * 0x9e3779b1u)) * 0x85ebca6bu;
    v = (v ^ (v >> 13)) * 0xc2b2ae35u;
    return v ^ (v >> 16);
}
static uint32_t seed_of(const J *v) { return (uint32_t)(int64_t)limit(num(v, 0), -9e15, 9e15); }
static double chance(uint32_t seed, int64_t i) { return draw_number(seed, (uint32_t)i) / 2147483647.5 - 1; }

static double unset(const Spec *d, const char *key) {
    static const struct { const char *name; double value; } defaults[] = {
        { "x", 50 }, { "y", 50 }, { "scale", 100 }, { "opacity", 100 }, { "anchorX", 50 }, { "anchorY", 50 },
        { "speed", 100 }, { "maskWidth", 100 }, { "maskHeight", 100 }, { "maskX", 50 }, { "maskY", 50 },
        { "contrast", 100 }, { "saturation", 100 }, { "trim", 100 }, { "padding", 8 }, { "reveal", 100 },
        { "fontSize", 6 }, { "weight", 700 }, { "activeWord", -1 }
    };
    for (size_t i = 0; i < sizeof defaults / sizeof *defaults; i++) if (!strcmp(key, defaults[i].name)) return defaults[i].value;
    const char *type = str(raw(d, "type"));
    bool panel = !strcmp(type, "caption") || !strcmp(type, "callout");
    if (panel && !strcmp(key, "radius")) return 10;
    bool width = !strcmp(key, "width");
    if (!width && strcmp(key, "height")) return 0;
    if (panel || !strcmp(type, "text")) return width ? 60 : 16;
    if (!strcmp(type, "shape") || !strcmp(type, "image") || !strcmp(type, "video")) return width ? 25 : 20;
    if (!strcmp(type, "cursor")) return width ? 5 : 8;
    if (!strcmp(type, "null")) return width ? 4.5 : 8;
    return 100;
}

static double key_time(const Spec *s, const J *keys, const char *key) {
    const J *loop = raw(s, "loop");
    const char *mode = str(loop && loop->type == J_DICT ? get(loop, key) : loop);
    bool cycle = !strcmp(mode, "cycle");
    if (!cycle && strcmp(mode, "pingpong")) return s->ms;
    double first = INFINITY, last = -INFINITY;
    for (const J *k = keys && keys->type == J_LIST ? keys->child : NULL; k; k = k->next) {
        if (strcmp(str(get(k, "property")), key) || !numeric(get(k, "value")) || !numeric(get(k, "time"))) continue;
        double t = num(get(k, "time"), 0);
        first = fmin(first, t);
        last = fmax(last, t);
    }
    if (s->ms <= last || first >= last) return s->ms;
    double span = last - first, phase = fmod(s->ms - first, cycle ? span : 2 * span);
    return first + (phase > span ? 2 * span - phase : phase);
}

static bool moving(const Spec *s, const char *key, double *out) {
    const J *keys = raw(s, "keyframes"), *a = NULL, *b = NULL;
    bool hit = false;
    // A setting for this shape of canvas also replaces the movement it had, unless that comes along.
    if (s->patch && !get(s->patch, "keyframes") && get(s->patch, key)) keys = NULL;
    double now = key_time(s, keys, key);
    for (const J *k = keys && keys->type == J_LIST ? keys->child : NULL; k; k = k->next) {
        const J *time = get(k, "time");
        if (strcmp(str(get(k, "property")), key) || !numeric(time) || !numeric(get(k, "value"))) continue;
        double t = num(time, 0);
        if (t <= now) { if (!a || t >= num(get(a, "time"), 0)) a = k; }
        else if (!b || t <= num(get(b, "time"), 0)) b = k;
    }
    if (a) {
        double t0 = num(get(a, "time"), 0);
        *out = num(get(a, "value"), 0);
        if (b && now > t0) *out += (num(get(b, "value"), 0) - *out) * ease(a, (now - t0) / (num(get(b, "time"), 0) - t0));
        hit = true;
    } else if (b) { *out = num(get(b, "value"), 0); hit = true; }
    const J *beat = raw(s, "beat");
    double bpm = num(get(beat, "bpm"), 0), delta = s->ms - num(get(beat, "offset"), 0);
    const char *property = str(get(beat, "property"));
    if (bpm > 0 && delta >= 0 && !strcmp(*property ? property : "scale", key)) {
        double start = !strcmp(key, "scale") || !strcmp(key, "opacity") ? 100 : 0;
        *out = (hit ? *out : num(raw(s, key), start)) + num(get(beat, "amount"), 8) * exp(-7 * fmod(delta * bpm / 60000, 1));
        hit = true;
    }
    const J *wiggle = raw(s, "wiggle");
    bool list = wiggle && wiggle->type == J_LIST;
    int n = 0;
    for (const J *v = list ? wiggle->child : wiggle; v && n < 16; v = list ? v->next : NULL, n++) {
        if (strcmp(str(get(v, "property")), key) || !numeric(get(v, "amount"))) continue;
        double speed = limit(num(get(v, "perSecond"), 0), 0, 1000);
        if (speed <= 0) continue;
        uint32_t seed = seed_of(get(v, "seed"));
        for (const char *p = key; *p; p++) seed = draw_number(seed, (uint8_t)*p);
        double t = (s->ms - num(get(v, "offset"), 0)) * speed / 1000, u = t - floor(t);
        int64_t i = (int64_t)limit(floor(t), -9e15, 9e15);
        double l = chance(seed, i - 1), m = chance(seed, i), r = chance(seed, i + 1), e = chance(seed, i + 2);
        double at = m + u / 2 * (r - l + u * (2 * l - 5 * m + 4 * r - e + u * (3 * (m - r) + e - l)));
        *out = (hit ? *out : num(raw(s, key), unset(s, key))) + num(get(v, "amount"), 0) * at;
        hit = true;
    }
    return hit;
}
static double val(const Spec *s, const char *key, double fallback) {
    double v;
    return moving(s, key, &v) ? v : num(raw(s, key), fallback);
}
static double pct(const Spec *s, const char *key, double fallback) { return percent(val(s, key, fallback)); }
static const char *word(const Spec *s, const char *key) { return str(raw(s, key)); }

typedef struct { uint32_t key; int i; } DrawOrder;
static int draw_order(const void *a, const void *b) {
    const DrawOrder *p = a, *q = b;
    return p->key != q->key ? (p->key < q->key ? -1 : 1) : p->i - q->i;
}

bool animate(const J *animator, int n, double ms, double duration, Pose *out) {
    if (n <= 0) return false;
    for (int i = 0; i < n; i++) out[i] = (Pose){ 0, 0, 100, 0, 100, 0 };
    const J *phases[] = { get(animator, "in"), duration > 0 ? get(animator, "out") : NULL };
    double length[2] = { 0 }, gap[2] = { 0 }, span[2] = { 0 };
    const char *order[2] = { 0 };
    for (int k = 0; k < 2; k++) {
        const J *p = phases[k];
        if (!p || p->type != J_DICT) continue;
        order[k] = str(get(p, "order"));
        length[k] = limit(num(get(p, "duration"), 500), 0, 600000);
        gap[k] = limit(num(get(p, "stagger"), 40), 0, 600000);
        span[k] = length[k] + gap[k] * (!strcmp(order[k], "center") ? (n - 1) / 2 : n - 1);
    }
    double pace = duration > 0 ? fmax(1, (span[0] + span[1]) / duration) : 1;
    bool any = false;
    for (int k = 0; k < 2; k++) if (order[k]) {
        const J *p = phases[k];
        uint32_t seed = seed_of(get(p, "seed"));
        bool scatter = num(get(p, "scatter"), 0) != 0;
        DrawOrder *draws = NULL;
        if (!strcmp(order[k], "random")) {
            draws = zalloc((size_t)n * sizeof *draws);
            for (int i = 0; i < n; i++) draws[i] = (DrawOrder){ draw_number(seed, (uint32_t)i), i };
            qsort(draws, (size_t)n, sizeof *draws, draw_order);
        }
        for (int j = 0; j < n; j++) {
            int i = draws ? draws[j].i : j;
            int rank = !strcmp(order[k], "backward") ? n - 1 - j : !strcmp(order[k], "center") ? abs(2 * j - (n - 1)) / 2 : j;
            double elapsed = ms * pace - (k ? duration * pace - span[1] : 0) - rank * gap[k];
            double t = length[k] > 0 ? limit(elapsed / length[k], 0, 1) : elapsed >= 0;
            if (t == (k ? 0 : 1)) continue;
            any = true;
            double eased = t <= 0 || t >= 1 ? t : get(p, "easing") ? ease(p, t) : k ? t * t : 1 - (1 - t) * (1 - t);
            double away = k ? eased : 1 - eased;
            out[i].x += num(get(p, "x"), 0) * away * (scatter ? chance(seed + 1, i) : 1);
            out[i].y += num(get(p, "y"), 0) * away * (scatter ? chance(seed + 2, i) : 1);
            out[i].rotation += num(get(p, "rotation"), 0) * away * (scatter ? chance(seed + 4, i) : 1);
            out[i].scale += (num(get(p, "scale"), 100) - 100) * away;
            out[i].opacity += (num(get(p, "opacity"), 100) - 100) * (k ? t : 1 - t);
            out[i].blur += num(get(p, "blur"), 0) * away;
        }
        free(draws);
    }
    for (int i = 0; i < n; i++) {
        out[i].opacity = limit(out[i].opacity, 0, 100);
        out[i].scale = fmax(0, out[i].scale);
        out[i].blur = fmax(0, out[i].blur);
    }
    return any;
}

// ---- Pictures in memory ---------------------------------------------------------------------

// Frames follow each other at the same size. Fresh pages from the system would cost more than the drawing.
static struct { float *px; size_t size; } spare[8];
static atomic_flag spare_busy = ATOMIC_FLAG_INIT;

static void clear_rows(void *p, int from, int to) { memset(px(p, 0, from), 0, (size_t)(to - from) * (size_t)((Pic *)p)->w * 16); }
static Pic pic_new(int x, int y, int w, int h, bool clear) {
    Pic p = { x, y, w > 0 ? w : 0, h > 0 ? h : 0, NULL };
    size_t size = (size_t)p.w * (size_t)p.h * 16 + 16;
    while (atomic_flag_test_and_set(&spare_busy)) {}
    for (int i = 0; i < 8 && !p.px; i++) if (spare[i].px && spare[i].size == size) { p.px = spare[i].px; spare[i].px = NULL; }
    atomic_flag_clear(&spare_busy);
    if (!p.px) p.px = zalloc(size);
    else if (clear) parallel(p.h, 64, clear_rows, &p);
    return p;
}
void pic_free(Pic *p) {
    if (!p->px) return;
    static int next;
    float *old;
    while (atomic_flag_test_and_set(&spare_busy)) {}
    old = spare[next].px;
    spare[next].px = p->px;
    spare[next].size = (size_t)p->w * (size_t)p->h * 16 + 16;
    next = (next + 1) % 8;
    atomic_flag_clear(&spare_busy);
    free(old);
    p->px = NULL;
}

// ---- Blur -----------------------------------------------------------------------------------

typedef struct { const Pic *src; Pic *dst; const float *w; int r, f; bool clamp; } Pass;

static void shrink_rows(void *ctx, int from, int to) { // the mean of f x f pixels
    Pass *p = ctx;
    const Pic *s = p->src;
    int f = p->f;
    for (int y = from; y < to; y++) for (int x = 0; x < p->dst->w; x++) {
        V4 sum = { 0 };
        for (int j = y * f; j < (y + 1) * f; j++) {
            if (j >= s->h && !p->clamp) break;
            const V4 *row = px(s, 0, j < s->h ? j : s->h - 1);
            for (int i = x * f; i < (x + 1) * f; i++) {
                if (i < s->w) sum += row[i];
                else if (p->clamp) sum += row[s->w - 1];
            }
        }
        *px(p->dst, x, y) = sum / (float)(f * f);
    }
}
static void across_rows(void *ctx, int from, int to) {
    Pass *p = ctx;
    int w = p->src->w, r = p->r;
    for (int y = from; y < to; y++) {
        const V4 *s = px(p->src, 0, y);
        V4 *d = px(p->dst, 0, y);
        for (int x = 0; x < w; x++) {
            V4 sum = s[x] * p->w[0];
            if (x >= r && x + r < w) for (int i = 1; i <= r; i++) sum += (s[x - i] + s[x + i]) * p->w[i];
            else for (int i = 1; i <= r; i++) {
                if (x - i >= 0 || p->clamp) sum += s[x - i > 0 ? x - i : 0] * p->w[i];
                if (x + i < w || p->clamp) sum += s[x + i < w ? x + i : w - 1] * p->w[i];
            }
            d[x] = sum;
        }
    }
}
static void down_rows(void *ctx, int from, int to) {
    Pass *p = ctx;
    int w = p->src->w, h = p->src->h;
    for (int y = from; y < to; y++) {
        V4 *d = px(p->dst, 0, y);
        const V4 *s = px(p->src, 0, y);
        for (int x = 0; x < w; x++) d[x] = s[x] * p->w[0];
        for (int i = 1; i <= p->r; i++) for (int side = -1; side < 2; side += 2) {
            int at = y + side * i;
            if ((at < 0 || at >= h) && !p->clamp) continue;
            s = px(p->src, 0, at < 0 ? 0 : at < h ? at : h - 1);
            for (int x = 0; x < w; x++) d[x] += s[x] * p->w[i];
        }
    }
}
static void grow_rows(void *ctx, int from, int to) { // between the means again
    Pass *p = ctx;
    const Pic *s = p->src;
    for (int y = from; y < to; y++) {
        float v = ((float)y + .5f) / (float)p->f - .5f;
        int j = (int)floorf(v), j0 = j < 0 ? 0 : j, j1 = j + 1 < s->h ? j + 1 : s->h - 1;
        const V4 *a = px(s, 0, j0), *b = px(s, 0, j1);
        v -= (float)j;
        V4 *d = px(p->dst, 0, y);
        for (int x = 0; x < p->dst->w; x++) {
            float u = ((float)x + .5f) / (float)p->f - .5f;
            int i = (int)floorf(u), i0 = i < 0 ? 0 : i, i1 = i + 1 < s->w ? i + 1 : s->w - 1;
            u -= (float)i;
            d[x] = (a[i0] * (1 - u) + a[i1] * u) * (1 - v) + (b[i0] * (1 - u) + b[i1] * u) * v;
        }
    }
}

/// Outside of the picture is its edge with `clamp`, nothing without.
static void blur(Pic *p, double sigma, bool clamp) {
    if (sigma <= 0 || !p->w || !p->h) return;
    int f = 1;
    while (sigma / f > 6) f *= 2;
    // Taking means and drawing lines between them blurs too.
    double s = f == 1 ? sigma : sqrt((sigma * sigma + 1 / 12. - (f * f - 1) / 12. - f * f / 6.) / (f * f) - 1 / 12.);
    float w[24], total = 0;
    int r = (int)fmin(ceil(s * 3.2), 23);
    // What the curve holds between the edges of a pixel, like the Mac.
    for (int i = 0; i <= r; i++) total += (w[i] = (float)(erf((i + .5) / (s * 1.4142135623731)) - erf((i - .5) / (s * 1.4142135623731)))) * (i ? 2 : 1);
    for (int i = 0; i <= r; i++) w[i] /= total;
    Pic small = *p, half = pic_new(0, 0, (p->w + f - 1) / f, (p->h + f - 1) / f, false);
    if (f > 1) {
        small = pic_new(0, 0, half.w, half.h, false);
        parallel(small.h, 8, shrink_rows, &(Pass){ p, &small, NULL, 0, f, clamp });
    }
    parallel(half.h, 8, across_rows, &(Pass){ &small, &half, w, r, 1, clamp });
    parallel(half.h, 8, down_rows, &(Pass){ &half, &small, w, r, 1, clamp });
    if (f > 1) {
        parallel(p->h, 16, grow_rows, &(Pass){ &small, p, NULL, 0, f, clamp });
        pic_free(&small);
    }
    pic_free(&half);
}

// ---- Masks ----------------------------------------------------------------------------------

typedef struct {
    bool on, none, ellipse, invert;
    double x, y, w, h, r;
    int adv; // 0 = legacy rect/ellipse, 1 = polygon, 2 = linear
    Point poly[64];
    int poly_n;
    double lin_angle, lin_pos, lin_feather;
    Pic soft;
    double k;
} Mask;

static bool point_in_poly(const Point *p, int n, double x, double y) {
    bool inside = false;
    for (int i = 0, j = n - 1; i < n; j = i++) {
        if (((p[i].y > y) != (p[j].y > y)) &&
            (x < (p[j].x - p[i].x) * (y - p[i].y) / (p[j].y - p[i].y + 1e-12) + p[i].x))
            inside = !inside;
    }
    return inside;
}

static float mask_shape(const Mask *m, double x, double y, double scale) { // the edge is 1 / scale units wide
    if (m->adv == 1) {
        return point_in_poly(m->poly, m->poly_n, x, y) ? 1.0f : 0.0f;
    }
    if (m->adv == 2) {
        double a = m->lin_angle * 3.14159265358979 / 180.0;
        double dx = cos(a), dy = sin(a);
        double span = fmax(1.0, hypot(m->w, m->h));
        double proj = ((x - m->x) * dx + (y - m->y) * dy) / span;
        double f = fmax(0.005, m->lin_feather);
        return unit(0.5 - proj / f);
    }
    double rx = m->w / 2, ry = m->h / 2, dx = fabs(x - m->x), dy = fabs(y - m->y), d;
    if (m->ellipse) {
        d = (hypot(dx / rx, dy / ry) - 1) * fmax(rx, ry); // the Mac stretches a circle
    } else {
        dx -= rx - m->r;
        dy -= ry - m->r;
        d = hypot(fmax(dx, 0), fmax(dy, 0)) + fmin(fmax(dx, dy), 0) - m->r;
    }
    return unit(.5 - d * scale);
}
static float mask_at(const Mask *m, double x, double y) {
    float v = 0;
    if (m->none) {}
    else if (m->soft.px) {
        double u = x * m->k - m->soft.x - .5, w = y * m->k - m->soft.y - .5;
        int i = (int)floor(u), j = (int)floor(w);
        float fu = (float)(u - i), fw = (float)(w - j), c[4];
        for (int n = 0; n < 4; n++) {
            int a = i + (n & 1), b = j + (n >> 1);
            c[n] = a < 0 || b < 0 || a >= m->soft.w || b >= m->soft.h ? 0 : (*px(&m->soft, a, b))[3];
        }
        v = (c[0] * (1 - fu) + c[1] * fu) * (1 - fw) + (c[2] * (1 - fu) + c[3] * fu) * fw;
    } else v = mask_shape(m, x, y, 1);
    return m->invert ? 1 - v : v;
}
static void soft_rows(void *ctx, int from, int to) {
    Mask *m = ctx;
    for (int y = from; y < to; y++) for (int x = 0; x < m->soft.w; x++) {
        float v = mask_shape(m, (m->soft.x + x + .5) / m->k, (m->soft.y + y + .5) / m->k, m->k);
        *px(&m->soft, x, y) = (V4){ v, v, v, v };
    }
}
static Mask mask_new(const Spec *d, Box box) {
    const J *md = raw(d, "mask");
    if (md && md->type == J_DICT) {
        const char *mtype = str(get(md, "type"));
        Mask m = { .invert = num(get(md, "invert"), 0) != 0, .w = box.w, .h = box.h, .x = box.x + box.w * 0.5, .y = box.y + box.h * 0.5 };
        if (!strcmp(mtype, "polygon")) {
            const J *pts = get(md, "points");
            for (const J *it = pts && pts->type == J_LIST ? pts->child : NULL; it && m.poly_n < 64; it = it->next) {
                if (it->type == J_LIST && it->count >= 2) {
                    m.poly[m.poly_n++] = (Point){ box.x + num(it->child, 0) * box.w, box.y + num(it->child->next, 0) * box.h };
                }
            }
            if (m.poly_n >= 3) {
                m.on = true;
                m.adv = 1;
                double sigma = limit(num(get(md, "feather"), 0.0) * box.h, 0, 200);
                if (sigma > 0.2) {
                    m.k = fmin(1, fmax(4 / sigma, 64 / fmax(box.w, box.h)));
                    m.soft = pic_new((int)floor(box.x * m.k), (int)floor(box.y * m.k), (int)ceil(box.w * m.k), (int)ceil(box.h * m.k), false);
                    parallel(m.soft.h, 8, soft_rows, &m);
                    blur(&m.soft, sigma * m.k, true);
                }
            }
            return m;
        }
        if (!strcmp(mtype, "linear")) {
            m.on = true;
            m.adv = 2;
            m.lin_angle = num(get(md, "angle"), 0);
            m.lin_pos = limit(num(get(md, "position"), 0.5), 0, 1);
            m.lin_feather = limit(num(get(md, "feather"), 0.15), 0.005, 0.5);
            m.x = box.x + m.lin_pos * box.w;
            m.y = box.y + m.lin_pos * box.h;
            return m;
        }
        if (!strcmp(mtype, "rect") || !strcmp(mtype, "ellipse")) {
            m.ellipse = !strcmp(mtype, "ellipse");
            m.on = true;
            m.w = limit(num(get(md, "w"), 1.0), 0, 10) * box.w;
            m.h = limit(num(get(md, "h"), 1.0), 0, 10) * box.h;
            m.none = m.w < .01 || m.h < .01;
            m.x = box.x + num(get(md, "x"), 0.5) * box.w;
            m.y = box.y + num(get(md, "y"), 0.5) * box.h;
            m.r = m.ellipse ? 0 : fmin(m.w, m.h) * limit(num(get(md, "radius"), 0), 0, .5);
            return m;
        }
        return (Mask){ 0 };
    }
    const char *kind = word(d, "mask");
    Mask m = { .ellipse = !strcmp(kind, "ellipse") };
    m.on = m.ellipse || !strcmp(kind, "rect");
    if (!m.on) return m;
    m.invert = val(d, "maskInvert", 0) != 0;
    m.w = limit(pct(d, "maskWidth", 100), 0, 10) * box.w;
    m.h = limit(pct(d, "maskHeight", 100), 0, 10) * box.h;
    m.none = m.w < .01 || m.h < .01;
    m.x = box.x + pct(d, "maskX", 50) * box.w;
    m.y = box.y + pct(d, "maskY", 50) * box.h;
    m.r = m.ellipse ? 0 : fmin(m.w, m.h) * limit(pct(d, "maskRadius", 0), 0, .5);
    double sigma = limit(val(d, "maskFeather", 0) * box.h / 1000, 0, 300);
    if (sigma > 0 && !m.none) {
        m.k = fmin(1, fmax(4 / sigma, 64 / fmax(m.w, m.h)));
        double pad = sigma * 3.2;
        int x = (int)floor((m.x - m.w / 2 - pad) * m.k), y = (int)floor((m.y - m.h / 2 - pad) * m.k);
        // Only what can lie over the picture.
        x = (int)fmax(x, floor((box.x - pad) * m.k));
        y = (int)fmax(y, floor((box.y - pad) * m.k));
        int right = (int)ceil(fmin(m.x + m.w / 2 + pad, box.x + box.w + pad) * m.k), below = (int)ceil(fmin(m.y + m.h / 2 + pad, box.y + box.h + pad) * m.k);
        if (right <= x || below <= y) { m.none = true; return m; }
        m.soft = pic_new(x, y, right - x, below - y, false);
        parallel(m.soft.h, 8, soft_rows, &m);
        blur(&m.soft, sigma * m.k, true);
    }
    return m;
}

// ---- Placing --------------------------------------------------------------------------------

typedef struct { double a, b, c, d, x, y; } Affine; // x' = a x + c y + x, y' = b x + d y + y
static Affine then(Affine first, Affine next) {
    return (Affine){ next.a * first.a + next.c * first.b, next.b * first.a + next.d * first.b, next.a * first.c + next.c * first.d,
        next.b * first.c + next.d * first.d, next.a * first.x + next.c * first.y + next.x, next.b * first.x + next.d * first.y + next.y };
}
static Affine back(Affine m) {
    double e = 1 / (m.a * m.d - m.b * m.c);
    return (Affine){ m.d * e, -m.b * e, -m.c * e, m.a * e, (m.c * m.y - m.d * m.x) * e, (m.b * m.x - m.a * m.y) * e };
}
static Point move(Affine m, double x, double y) { return (Point){ m.a * x + m.c * y + m.x, m.b * x + m.d * y + m.y }; }
static Box around(Affine m, Box b) {
    Box r = { INFINITY, INFINITY, -INFINITY, -INFINITY };
    for (int i = 0; i < 4; i++) {
        Point p = move(m, b.x + (i & 1) * b.w, b.y + (i >> 1) * b.h);
        r = (Box){ fmin(r.x, p.x), fmin(r.y, p.y), fmax(r.w, p.x), fmax(r.h, p.y) };
    }
    r.w -= r.x;
    r.h -= r.y;
    return r;
}

/// What is drawn: a decoded frame in its own colors, a picture already in light, or everything below a camera and
/// inside of a group. `box` is the part of it that counts.
typedef struct Scene Scene;
typedef struct { const Frame *frame; const Pic *pic; const Scene *scene; Box box; } Source;
typedef struct {
    Pic *dst;
    const Source *src;
    Affine in;            // from the pixels of dst to the source's samples
    double x0, y0, x1, y1;// the part that counts, in samples
    bool hard;            // its edges are out of sight, or go on for ever
    const Mask *mask;
    Affine to_mask;
    double opacity;
    Range range;
    int left, right;      // columns of dst
} Draw;

/// One plane or channel under n points. In a row of an upright picture all points share the same v.
static void fetch(const Frame *f, int plane, int channel, int channels, bool sub, const float *u, const float *v, int n, bool upright, float *out, float *line) {
    int w = f->w, h = f->h, stride = f->stride[plane];
    float us = 1, vs = 1;
    if (sub) { // chroma counts for the middle of its pixels, whatever the file says, as on the Mac
        w = (w + (1 << f->hs) - 1) >> f->hs;
        h = (h + (1 << f->vs) - 1) >> f->vs;
        us = 1.f / (float)(1 << f->hs);
        vs = 1.f / (float)(1 << f->vs);
    }
    const uint8_t *data = f->plane[plane];
    float top = 1 / (float)((1 << f->depth) - 1);
#define AT(x, y) (f->depth > 8 ? (float)((const uint16_t *)(data + (ptrdiff_t)(y) * stride))[(x) * channels + channel] \
                               : (float)(data + (ptrdiff_t)(y) * stride)[(x) * channels + channel])
#define SPLIT(value, count, i0, i1, part) \
    float part##_ = (value) - .5f; int i0 = (int)floorf(part##_); float part = part##_ - (float)i0; int i1 = i0 + 1; \
    if (i0 < 0) i0 = 0; if (i0 >= (count)) i0 = (count) - 1; if (i1 < 0) i1 = 0; if (i1 >= (count)) i1 = (count) - 1
    if (upright) {
        SPLIT(v[0] * vs, h, y0, y1, fy);
        float first = u[0] * us, last = u[n - 1] * us;
        int from = (int)floorf(first - .5f), to = (int)floorf(last - .5f) + 2;
        if (from < 0) from = 0;
        if (from > w - 1) from = w - 1;
        if (to > w) to = w;
        if (to <= from) to = from + 1;
        float a = (1 - fy) * top, b = fy * top;
        if (f->depth > 8) {
            const uint16_t *p = (const uint16_t *)(data + (ptrdiff_t)y0 * stride) + channel, *q = (const uint16_t *)(data + (ptrdiff_t)y1 * stride) + channel;
            for (int x = from; x < to; x++) line[x] = (float)p[x * channels] * a + (float)q[x * channels] * b;
        } else {
            const uint8_t *p = data + (ptrdiff_t)y0 * stride + channel, *q = data + (ptrdiff_t)y1 * stride + channel;
            for (int x = from; x < to; x++) line[x] = (float)p[x * channels] * a + (float)q[x * channels] * b;
        }
        for (int i = 0; i < n; i++) {
            SPLIT(u[i] * us, w, x0, x1, fx);
            out[i] = line[x0] + (line[x1] - line[x0]) * fx;
        }
    } else for (int i = 0; i < n; i++) {
        SPLIT(u[i] * us, w, x0, x1, fx);
        SPLIT(v[i] * vs, h, y0, y1, fy);
        float a = AT(x0, y0), b = AT(x1, y0), c = AT(x0, y1), d = AT(x1, y1);
        out[i] = (a + (b - a) * fx + (c + (d - c) * fx - a - (b - a) * fx) * fy) * top;
    }
}

/// The light under n points, premultiplied.
static void sample(const Frame *f, Range range, const float *u, const float *v, int n, bool upright, float *const c[3], float *alpha, float *line, float *rgba) {
    for (int k = 0; k < 3; k++) fetch(f, f->rgb ? 0 : k, f->rgb ? k : 0, f->rgb ? 4 : 1, !f->rgb && k, u, v, n, upright, c[k], line);
    if (f->alpha) fetch(f, f->rgb ? 0 : 3, f->rgb ? 3 : 0, f->rgb ? 4 : 1, false, u, v, n, upright, alpha, line);
    else for (int i = 0; i < n; i++) alpha[i] = 1;
    to_light(f, range, c, alpha, n, rgba);
}
/// The same with the four nearest pixels mixed as light instead of as numbers. `room` holds 6 n floats.
static void sample_light(const Frame *f, Range range, const float *u, const float *v, int n, bool upright, float *const c[3], float *alpha, float *line, float *rgba, float *room) {
    float *x = room, *y = room + n, *part = room + 2 * n;
    memset(rgba, 0, (size_t)n * 16);
    for (int corner = 0; corner < 4; corner++) {
        bool any = false;
        for (int i = 0; i < n; i++) {
            x[i] = floorf(u[i] - .5f) + .5f + (float)(corner & 1);
            y[i] = floorf(v[i] - .5f) + .5f + (float)(corner >> 1);
            any |= fabsf(x[i] - u[i]) < .999f && fabsf(y[i] - v[i]) < .999f;
        }
        if (!any) continue; // every point is the middle of a pixel
        sample(f, range, x, y, n, upright, c, alpha, line, part);
        for (int i = 0; i < n; i++) ((V4 *)rgba)[i] += ((V4 *)part)[i] * ((1 - fabsf(x[i] - u[i])) * (1 - fabsf(y[i] - v[i])));
    }
}

static void draw_rows(void *ctx, int from, int to) {
    const Draw *d = ctx;
    const Frame *f = d->src->frame;
    const Pic *p = d->src->pic;
    bool there = d->src->scene; // drawn where it goes
    int n = d->right - d->left, wide = f ? f->w + 1 : 0;
    float *room = zalloc(((size_t)n * 17 + (size_t)wide + 4) * sizeof *room);
    float *rgba = room, *more = rgba + n * 4, *u = more + n * 6, *v = u + n, *cover = v + n, *c[3] = { cover + n, cover + n * 2, cover + n * 3 }, *alpha = c[2] + n, *line = alpha + n;
    bool upright = d->in.b == 0 && d->in.c == 0 && d->in.a > 0;
    for (int y = from; y < to; y++) {
        double cy = d->dst->y + y + .5, cx = d->dst->x + d->left + .5;
        Point at = move(d->in, cx, cy);
        for (int i = 0; i < n; i++) {
            u[i] = (float)(at.x + i * d->in.a);
            v[i] = (float)(at.y + i * d->in.b);
        }
        if (d->hard) for (int i = 0; i < n; i++) cover[i] = (float)d->opacity;
        else {
            float x0 = (float)d->x0 - .5f, x1 = (float)d->x1 + .5f, y0 = (float)d->y0 - .5f, y1 = (float)d->y1 + .5f, o = (float)d->opacity;
            for (int i = 0; i < n; i++) {
                float l = u[i] - x0, r = x1 - u[i], t = v[i] - y0, b = y1 - v[i];
                l = l < 0 ? 0 : l > 1 ? 1 : l;
                r = r < 0 ? 0 : r > 1 ? 1 : r;
                t = t < 0 ? 0 : t > 1 ? 1 : t;
                b = b < 0 ? 0 : b > 1 ? 1 : b;
                cover[i] = l * r * t * b * o;
            }
        }
        if (d->mask && d->mask->on) {
            Point m = move(d->to_mask, cx, cy);
            for (int i = 0; i < n; i++) if (cover[i] > 0) cover[i] *= mask_at(d->mask, m.x + i * d->to_mask.a, m.y + i * d->to_mask.b);
        }
        int a = 0, b = n; // only where there is something
        while (a < b && cover[a] <= 0) a++;
        while (b > a && cover[b - 1] <= 0) b--;
        if (a == b) continue;
        { // outside of the samples that count there is nothing to mix in
            float x0 = (float)floor(d->x0 + 1e-4) + .5f, x1 = (float)ceil(d->x1 - 1e-4) - .5f, y0 = (float)floor(d->y0 + 1e-4) + .5f, y1 = (float)ceil(d->y1 - 1e-4) - .5f;
            for (int i = a; i < b; i++) {
                u[i] = x1 < x0 ? (x0 + x1) / 2 : u[i] < x0 ? x0 : u[i] > x1 ? x1 : u[i];
                v[i] = y1 < y0 ? (y0 + y1) / 2 : v[i] < y0 ? y0 : v[i] > y1 ? y1 : v[i];
            }
        }
        V4 *out = px(d->dst, d->left, y);
        if (f) {
            float *part[3] = { c[0] + a, c[1] + a, c[2] + a };
            if (f->light) sample_light(f, d->range, u + a, v + a, b - a, upright, part, alpha + a, line, rgba + a * 4, more);
            else sample(f, d->range, u + a, v + a, b - a, upright, part, alpha + a, line, rgba + a * 4);
            const V4 *s = (const V4 *)rgba;
            for (int i = a; i < b; i++) {
                V4 color = s[i] * cover[i];
                out[i] = color + out[i] * (1 - color[3]);
            }
        } else if (there) {
            const V4 *t = px(p, 0, (int)limit(d->dst->y + y - p->y, 0, p->h - 1));
            for (int i = a, x = d->dst->x + d->left - p->x; i < b; i++) {
                V4 color = t[(int)limit(x + i, 0, p->w - 1)] * cover[i];
                out[i] = color + out[i] * (1 - color[3]);
            }
        } else for (int i = a; i < b; i++) {
            SPLIT(u[i] - (float)p->x, p->w, x0, x1, fx);
            SPLIT(v[i] - (float)p->y, p->h, y0, y1, fy);
            const V4 *t = px(p, 0, y0), *l = px(p, 0, y1);
            V4 color = ((t[x0] * (1 - fx) + t[x1] * fx) * (1 - fy) + (l[x0] * (1 - fx) + l[x1] * fx) * fy) * cover[i];
            out[i] = color + out[i] * (1 - color[3]);
        }
    }
    free(room);
}

/// A canvas, and how it lies in the picture that is being made. A camera and a group are canvases inside of others.
typedef struct { double w, h; Affine view, out; double zoom; Range range; double root_w, root_h; } Canvas;

static bool covers(const Box *b, Affine m, double w, double h) { // the corners of w x h, moved, lie in the box
    for (int i = 0; i < 4; i++) {
        Point p = move(m, (i & 1) * w, (i >> 1) * h);
        if (p.x < b->x - 1e-4 || p.y < b->y - 1e-4 || p.x > b->x + b->w + 1e-4 || p.y > b->y + b->h + 1e-4) return false;
    }
    return true;
}
static void render(const Scene *s, Pic *dst, Affine view);
static double scene_reach(const Scene *s);

/// Draws over what is there. `m` leads from the source's units (square pixels) to the pixels of dst, `to_mask` from those
/// to the units of the mask. With `clamp` the edges go on outside of the source. They also do when it covers all of a
/// `canvas` that lies inside of another: that one is cut out at the same place.
static void draw(Pic *dst, Source src, Affine m, const Mask *mask, Affine to_mask, double opacity, bool clamp, const Canvas *canvas, Range range) {
    if (src.box.w <= 0 || src.box.h <= 0 || !dst->w || !dst->h || fabs(m.a * m.d - m.b * m.c) < 1e-12) return;
    double aspect = src.frame && src.frame->aspect > 0 ? src.frame->aspect : 1;
    m = then((Affine){ aspect, 0, 0, 1, 0, 0 }, m);
    src.box.x /= aspect;
    src.box.w /= aspect;
    Pic made = { 0 };
    if (src.scene) {
        double more = scene_reach(src.scene) * sqrt(fabs(m.a * m.d - m.b * m.c));
        Box e = around(m, src.box);
        double x0 = fmax(floor(e.x), dst->x - ceil(more)), y0 = fmax(floor(e.y), dst->y - ceil(more));
        double x1 = fmin(ceil(e.x + e.w), dst->x + dst->w + ceil(more)), y1 = fmin(ceil(e.y + e.h), dst->y + dst->h + ceil(more));
        if (x1 <= x0 || y1 <= y0) return;
        made = pic_new((int)x0, (int)y0, (int)(x1 - x0), (int)(y1 - y0), true);
        render(src.scene, &made, m);
        src.pic = &made;
    }
    // Like the Mac: halve while it is drawn at less than 7/16 of its size, then take the four nearest pixels.
    else for (;;) {
        double sx = hypot(m.a, m.b), sy = hypot(m.c, m.d);
        int fx = sx < .4375 ? 2 : 1, fy = sy < .4375 ? 2 : 1;
        if (fx == 1 && fy == 1) break;
        int x = (int)floor(src.box.x / fx), y = (int)floor(src.box.y / fy);
        Pic next = pic_new(x, y, (int)ceil((src.box.x + src.box.w) / fx) - x, (int)ceil((src.box.y + src.box.h) / fy) - y, true);
        Draw d = { &next, &src, { fx, 0, 0, fy, 0, 0 }, src.box.x, src.box.y, src.box.x + src.box.w, src.box.y + src.box.h, false, NULL, { 0 }, 1, range, 0, next.w };
        parallel(next.h, 8, draw_rows, &d);
        pic_free(&made);
        made = next;
        src = (Source){ NULL, &made, NULL, { src.box.x / fx, src.box.y / fy, src.box.w / fx, src.box.h / fy } };
        m = then((Affine){ fx, 0, 0, fy, 0, 0 }, m);
    }
    Affine in = back(m);
    if (fabs(in.b) < 1e-9 && fabs(in.c) < 1e-9) in.b = in.c = 0;
    bool hard = clamp || covers(&src.box, then((Affine){ 1, 0, 0, 1, dst->x, dst->y }, in), dst->w, dst->h) ||
        (canvas && covers(&src.box, then(canvas->view, in), canvas->w, canvas->h));
    Draw d = { dst, &src, in, src.box.x, src.box.y, src.box.x + src.box.w, src.box.y + src.box.h, hard,
        mask, to_mask, opacity, range, 0, dst->w };
    int top = 0, below = dst->h;
    if (!d.hard) {
        Box e = around(m, (Box){ src.box.x - .5, src.box.y - .5, src.box.w + 1, src.box.h + 1 });
        d.left = (int)limit(floor(e.x) - dst->x, 0, dst->w);
        d.right = (int)limit(ceil(e.x + e.w) - dst->x, d.left, dst->w);
        top = (int)limit(floor(e.y) - dst->y, 0, dst->h);
        below = (int)limit(ceil(e.y + e.h) - dst->y, top, dst->h);
    }
    if (d.right > d.left && below > top) {
        Pic part = { dst->x, dst->y + top, dst->w, below - top, dst->px + (size_t)top * (size_t)dst->w * 4 };
        d.dst = &part;
        parallel(part.h, 8, draw_rows, &d);
    }
    pic_free(&made);
}

/// Where a box (in its own units) goes on a canvas.
static Affine place(Box box, double w, double h, const Spec *d, const char *fit, bool parent) {
    double sx = 1, sy = 1;
    if (fit) {
        sx = w / box.w;
        sy = h / box.h;
        if (strcmp(fit, "stretch")) sx = sy = !strcmp(fit, "fit") ? fmin(sx, sy) : fmax(sx, sy);
    }
    double zoom = d ? limit(pct(d, "scale", 100), 0, 100) : 1, turn = d ? val(d, "rotation", 0) * (PI / 180) : 0;
    if (zoom < .0001) return (Affine){ 0 };
    double c = cos(turn), s = sin(turn), ax = d && !parent ? pct(d, "anchorX", 50) : .5, ay = d && !parent ? pct(d, "anchorY", 50) : .5;
    Affine m = { c * sx * zoom, s * sx * zoom, -s * sy * zoom, c * sy * zoom, (d ? pct(d, "x", 50) : .5) * w, (d ? pct(d, "y", 50) : .5) * h };
    return then((Affine){ 1, 0, 0, 1, -box.x - ax * box.w, -box.y - ay * box.h }, m);
}

static Box whole(Box b) { // the Mac's pictures end at whole pixels
    double x = floor(b.x + 1e-6), y = floor(b.y + 1e-6);
    return (Box){ x, y, ceil(b.x + b.w - 1e-6) - x, ceil(b.y + b.h - 1e-6) - y };
}
/// The part that is left, w is 0 for nothing. Its edges lie where they are; it is placed as if they were at whole pixels.
static Box cropped(Box r, const Spec *d) {
    double left = limit(pct(d, "cropLeft", 0), 0, 1), right = limit(pct(d, "cropRight", 0), 0, 1);
    double top = limit(pct(d, "cropTop", 0), 0, 1), bottom = limit(pct(d, "cropBottom", 0), 0, 1);
    if (left + right >= 1 || top + bottom >= 1) return (Box){ 0 };
    return (Box){ r.x + left * r.w, r.y + top * r.h, (1 - left - right) * r.w, (1 - top - bottom) * r.h };
}

// ---- Effects --------------------------------------------------------------------------------

typedef struct {
    double exposure, brightness, saturation, contrast, sigma, glow, vignette, grain;
    double temperature, tint, shadows, highlights;
    double lift[3], gamma[3], gain[3];
    const char *lut_path;
    double lut_intensity;
    bool has_grade, any;
} Fx;

static void read_vec3(const J *v, double out[3], double def) {
    out[0] = out[1] = out[2] = def;
    if (!v || v->type != J_LIST || v->count < 3) return;
    int i = 0;
    for (const J *it = v->child; it && i < 3; it = it->next, i++) out[i] = num(it, def);
}

static Fx fx_for(const Spec *d, double height) {
    Fx f = { limit(val(d, "exposure", 0), -10, 10), limit(pct(d, "brightness", 0), -1, 1), limit(pct(d, "saturation", 100), 0, 4),
        limit(pct(d, "contrast", 100), 0, 4), limit(val(d, "blur", 0) * height / 1000, 0, 300), limit(pct(d, "glow", 0), 0, 1),
        limit(pct(d, "vignette", 0), 0, 1), limit(pct(d, "grain", 0), 0, 1),
        limit(val(d, "temperature", 0), -100, 100) / 100.0, limit(val(d, "tint", 0), -100, 100) / 100.0,
        limit(val(d, "shadows", 0), -100, 100) / 100.0, limit(val(d, "highlights", 0), -100, 100) / 100.0,
        {0,0,0}, {1,1,1}, {1,1,1}, word(d, "lutPath"), limit(val(d, "lutIntensity", 1), 0, 1), false, false };
    read_vec3(raw(d, "lift"), f.lift, 0.0);
    read_vec3(raw(d, "gamma"), f.gamma, 1.0);
    read_vec3(raw(d, "gain"), f.gain, 1.0);
    for (int i = 0; i < 3; i++) { f.gamma[i] = fmax(0.2, f.gamma[i]); f.gain[i] = fmax(0.0, f.gain[i]); }
    f.has_grade = fabs(f.temperature) > 0.001 || fabs(f.tint) > 0.001 || fabs(f.shadows) > 0.001 || fabs(f.highlights) > 0.001 ||
        fabs(f.lift[0]) > 0.001 || fabs(f.lift[1]) > 0.001 || fabs(f.lift[2]) > 0.001 ||
        fabs(f.gamma[0] - 1) > 0.001 || fabs(f.gamma[1] - 1) > 0.001 || fabs(f.gamma[2] - 1) > 0.001 ||
        fabs(f.gain[0] - 1) > 0.001 || fabs(f.gain[1] - 1) > 0.001 || fabs(f.gain[2] - 1) > 0.001 ||
        (f.lut_path && *f.lut_path && f.lut_intensity > 0.001);
    f.any = f.exposure != 0 || f.brightness != 0 || f.saturation != 1 || f.contrast != 1 || f.sigma > 0 || f.glow > 0 || f.vignette > 0 || f.grain > 0 || f.has_grade;
    return f;
}

typedef struct { char *path; int64_t mtime, size; int n; float *data; float dom[6]; } CubeCache;
static CubeCache cube_cache[4];
static Lock *cube_lock;
static void cube_lock_init(void) { cube_lock = lock_new(); }

static const CubeCache *get_cube_lut(const char *path) {
    if (!path || !*path) return NULL;
    FileInfo fi;
    if (!file_info(path, &fi) || fi.dir) return NULL;
    static atomic_int st;
    once(&st, cube_lock_init);
    lock(cube_lock);
    for (int i = 0; i < 4; i++) {
        if (cube_cache[i].path && !strcmp(cube_cache[i].path, path) && cube_cache[i].mtime == fi.mtime_ms && cube_cache[i].size == fi.size) {
            unlock(cube_lock);
            return &cube_cache[i];
        }
    }
    unlock(cube_lock);
    FILE *fp = fopen(path, "rb");
    if (!fp) return NULL;
    fseek(fp, 0, SEEK_END);
    long sz = ftell(fp);
    if (sz <= 0 || sz > 64L * 1024L * 1024L) { fclose(fp); return NULL; }
    fseek(fp, 0, SEEK_SET);
    size_t raw_len = (size_t)sz;
    uint8_t *raw = malloc(raw_len);
    if (!raw || fread(raw, 1, raw_len, fp) != raw_len) { free(raw); fclose(fp); return NULL; }
    fclose(fp);
    int32_t side = crimson_blood_cube_size(raw, raw_len, 65u);
    if (side < 2 || side > 65) { free(raw); return NULL; }
    int size = (int)side;
    size_t cap = (size_t)size * (size_t)size * (size_t)size;
    float *data = zalloc(cap * 3 * sizeof(float));
    float dom[6] = { 0, 0, 0, 1, 1, 1 };
    int32_t loaded = crimson_blood_cube_load(raw, raw_len, 65u, 0, data, cap * 3, dom, 6);
    free(raw);
    if (loaded != side) { free(data); return NULL; }
    lock(cube_lock);
    int slot = 0;
    for (int i = 0; i < 4; i++) if (!cube_cache[i].path) { slot = i; break; }
    free(cube_cache[slot].path);
    free(cube_cache[slot].data);
    cube_cache[slot] = (CubeCache){ copy_str(path), fi.mtime_ms, fi.size, size, data, { dom[0], dom[1], dom[2], dom[3], dom[4], dom[5] } };
    unlock(cube_lock);
    return &cube_cache[slot];
}

static inline float lin_to_srgb_c(float c) {
    if (c <= 0.0f) return 0.0f;
    return c <= 0.0031308f ? c * 12.92f : 1.055f * powf(c, 1.0f / 2.4f) - 0.055f;
}

typedef struct {
    Pic *p;
    float params[14];
    uint32_t side;
    const float *rgb;
    size_t rgb_len;
    const float *dom;
    size_t dom_len;
} GradeJob;

static void grade_rows(void *ctx, int from, int to) {
    const GradeJob *j = ctx;
    uint64_t count = (uint64_t)(to - from) * (uint64_t)j->p->w;
    crimson_blood_grade_rgba((float *)px(j->p, 0, from), (size_t)count * 4, count,
                             j->params, 14, j->side, j->rgb, j->rgb_len, j->dom, j->dom_len);
}

static void apply_grade_c(Pic *p, const Fx *f) {
    const CubeCache *lut = (f->lut_path && *f->lut_path && f->lut_intensity > 0.001) ? get_cube_lut(f->lut_path) : NULL;
    GradeJob job = {
        .p = p,
        .params = {
            (float)f->temperature, (float)f->tint, (float)f->shadows, (float)f->highlights,
            (float)f->lift[0], (float)f->lift[1], (float)f->lift[2],
            (float)f->gamma[0], (float)f->gamma[1], (float)f->gamma[2],
            (float)f->gain[0], (float)f->gain[1], (float)f->gain[2],
            (float)f->lut_intensity,
        },
        .side = lut ? (uint32_t)lut->n : 0u,
        .rgb = lut ? lut->data : NULL,
        .rgb_len = lut ? (size_t)lut->n * (size_t)lut->n * (size_t)lut->n * 3 : 0,
        .dom = lut ? lut->dom : NULL,
        .dom_len = lut ? 6 : 0,
    };
    parallel(p->h, 16, grade_rows, &job);
}

typedef struct { Pic *p; float lo, hi, soft; int32_t invert; } LumaJob;
static void luma_rows(void *ctx, int from, int to) {
    const LumaJob *j = ctx;
    uint64_t count = (uint64_t)(to - from) * (uint64_t)j->p->w;
    crimson_blood_luma_key((float *)px(j->p, 0, from), (size_t)count * 4, count, j->lo, j->hi, j->soft, j->invert);
}

typedef struct { Pic *p; uint32_t key; float tol, soft, spill; int32_t invert; } ChromaJob;
static void chroma_rows(void *ctx, int from, int to) {
    const ChromaJob *j = ctx;
    uint64_t count = (uint64_t)(to - from) * (uint64_t)j->p->w;
    crimson_blood_chroma_key((float *)px(j->p, 0, from), (size_t)count * 4, count, j->key, j->tol, j->soft, j->spill, j->invert);
}

static void color_of(const char *hex, uint32_t fallback, uint8_t out[4]);
static void apply_pixel_mask_c(Pic *p, const J *md, Reader *reader, double local_ms) {
    if (!md || md->type != J_DICT) return;
    const char *mtype = str(get(md, "type"));
    bool invert = num(get(md, "invert"), 0) != 0;
    if (!strcmp(mtype, "luma")) {
        double lo = limit(num(get(md, "min"), 0.15), 0, 1), hi = limit(num(get(md, "max"), 1.0), 0, 1);
        double soft = limit(num(get(md, "softness"), 0.08), 0.005, 0.5);
        LumaJob job = { p, (float)lo, (float)hi, (float)soft, invert ? 1 : 0 };
        parallel(p->h, 16, luma_rows, &job);
    } else if (!strcmp(mtype, "chroma")) {
        uint8_t rgba[4]; color_of(str(get(md, "color")), 0x00ff00ff, rgba);
        double tol = limit(num(get(md, "tolerance"), 0.28), 0.02, 0.9);
        double soft = limit(num(get(md, "softness"), 0.12), 0.01, 0.5);
        float spill = (float)limit(num(get(md, "spill"), 0.6), 0, 1);
        uint32_t key_u32 = ((uint32_t)rgba[0] << 24) | ((uint32_t)rgba[1] << 16) | ((uint32_t)rgba[2] << 8) | (uint32_t)rgba[3];
        ChromaJob job = { p, key_u32, (float)tol, (float)soft, spill, invert ? 1 : 0 };
        parallel(p->h, 16, chroma_rows, &job);
    } else if (!strcmp(mtype, "alpha_file") && reader) {
        const char *mpath = str(get(md, "maskPath"));
        if (*mpath) {
            const Frame *mf = reader_layer(reader, md, mpath, local_ms / 1000.0);
            if (mf && mf->w > 0 && mf->h > 0) {
                for (int y = 0; y < p->h; y++) {
                    int my = (int)limit((double)y * mf->h / p->h, 0, mf->h - 1);
                    V4 *row = px(p, 0, y);
                    for (int x = 0; x < p->w; x++) {
                        int mx = (int)limit((double)x * mf->w / p->w, 0, mf->w - 1);
                        float u = (float)mx, v = (float)my, c0[3], line[4], out_rgba[4], al = 1.0f;
                        float *cp[3] = { &c0[0], &c0[1], &c0[2] };
                        sample(mf, (Range){ false, false }, &u, &v, 1, false, cp, &al, line, out_rgba);
                        float a = limit(0.2126f * lin_to_srgb_c(out_rgba[0]) + 0.7152f * lin_to_srgb_c(out_rgba[1]) + 0.0722f * lin_to_srgb_c(out_rgba[2]), 0, 1);
                        if (invert) a = 1 - a;
                        row[x] *= a;
                    }
                }
            }
        }
    }
}
static double reach(const Fx *f, double height) { return ceil(3.2 * f->sigma + (f->glow > 0 ? 3.2 * height * .02 : 0)); }

// Multiplicative film grain: a fixed random field, moved 24 times a second, gives the same frames again.
// The Mac's CIAffineTile shrinks it to 2/5 of its size.
enum { GRAIN = 1024 };
static uint8_t grain_field[GRAIN * GRAIN];
static void grain_fill(void) {
    uint32_t state = 0x6d7137;
    for (int i = 0; i < GRAIN * GRAIN; i++) {
        state ^= state << 13; state ^= state >> 17; state ^= state << 5;
        grain_field[(GRAIN - 1 - i / GRAIN) * GRAIN + i % GRAIN] = (uint8_t)(state >> 24); // the first row is the top one
    }
}
static inline float grain_at(double x, double y) { // y runs up
    x = x / .4 - .5;
    y = y / .4 - .5;
    int i = (int)floor(x), j = (int)floor(y), i0 = i & (GRAIN - 1), i1 = (i + 1) & (GRAIN - 1);
    float u = (float)(x - i), v = (float)(y - j);
    const uint8_t *a = grain_field + (j & (GRAIN - 1)) * GRAIN, *b = grain_field + ((j + 1) & (GRAIN - 1)) * GRAIN;
    return (((float)a[i0] * (1 - u) + (float)a[i1] * u) * (1 - v) + ((float)b[i0] * (1 - u) + (float)b[i1] * u) * v) / 255;
}

typedef struct { Pic *p; const Pic *glow; const Fx *f; Box ext; double height, ms; Affine out; } Color; // `out` leads to the canvas
static void tune_rows(void *ctx, int from, int to) { // exposure, brightness, contrast, saturation
    Color *c = ctx;
    const Fx *f = c->f;
    float gain = (float)exp2(f->exposure), sat = (float)f->saturation, con = (float)f->contrast, off = (float)(.5 - .5 * f->contrast + f->brightness);
    bool controls = f->brightness != 0 || f->saturation != 1 || f->contrast != 1;
    for (int y = from; y < to; y++) {
        V4 *p = px(c->p, 0, y);
        for (int x = 0; x < c->p->w; x++) {
            V4 v = p[x];
            float a = v[3];
            if (a <= 0) continue;
            v *= (V4){ gain, gain, gain, 1 };
            if (controls) {
                float l = (.2125f * v[0] + .7154f * v[1] + .0721f * v[2]) * (1 - sat), o = off * a;
                v = (v * sat + (V4){ l, l, l, 0 }) * con + (V4){ o, o, o, 0 };
                v[3] = a;
            }
            p[x] = v;
        }
    }
}
static void glow_rows(void *ctx, int from, int to) {
    Color *c = ctx;
    float g = (float)c->f->glow;
    for (int y = from; y < to; y++) {
        V4 *p = px(c->p, 0, y);
        const V4 *b = px(c->glow, 0, y);
        for (int x = 0; x < c->p->w; x++) for (int k = 0; k < 4; k++) if (b[x][k] > p[x][k]) p[x][k] += (b[x][k] - p[x][k]) * g;
    }
}
static void film_rows(void *ctx, int from, int to) { // vignette, then grain
    Color *c = ctx;
    const Fx *f = c->f;
    double cx = c->ext.x + c->ext.w / 2, cy = c->ext.y + c->ext.h / 2, r = 1 / (1.5 * fmin(c->ext.w, c->ext.h)), power = f->vignette * 4;
    double tick = floor(c->ms * .024), tx = fmod(tick * 571, 4096), ty = fmod(tick * 631, 4096);
    float amount = (float)f->grain * .5f;
    for (int y = from; y < to; y++) {
        V4 *p = px(c->p, 0, y);
        Point at = move(c->out, c->p->x + .5, c->p->y + y + .5);
        for (int x = 0; x < c->p->w; x++) {
            double u = at.x + x * c->out.a, v = at.y + x * c->out.b;
            float k = 1;
            if (power > 0) {
                double du = (u - cx) * r, dv = (v - cy) * r, t = 1 - du * du - dv * dv;
                k = t <= 0 ? 0 : (float)pow(t, power);
            }
            if (amount > 0) k *= 1 + amount * (grain_at(u - tx, c->height - v - ty) - .5f); // the Mac counts from the bottom
            p[x] *= (V4){ k, k, k, 1 };
        }
    }
}

/// `ext` is the frame of what was drawn, which can be larger than the part in the picture.
static void effects(Pic *p, Box ext, const Fx *f, const Canvas *canvas, bool clamp, double ms) {
    Color c = { p, NULL, f, ext, canvas->h, ms, canvas->out };
    if (f->exposure != 0 || f->brightness != 0 || f->saturation != 1 || f->contrast != 1) parallel(p->h, 16, tune_rows, &c);
    if (f->has_grade) apply_grade_c(p, f);
    if (f->sigma > 0) blur(p, f->sigma * canvas->zoom, clamp);
    if (f->glow > 0) {
        Pic b = pic_new(p->x, p->y, p->w, p->h, false);
        memcpy(b.px, p->px, (size_t)p->w * (size_t)p->h * 16);
        blur(&b, canvas->h * .02 * canvas->zoom, clamp);
        c.glow = &b;
        parallel(p->h, 16, glow_rows, &c);
        pic_free(&b);
    }
    if (f->vignette > 0 || f->grain > 0) {
        double grown = clamp ? 0 : (f->sigma > 0 ? ceil(3 * f->sigma - .5) : 0) + (f->glow > 0 ? ceil(3 * canvas->h * .02 - .5) : 0);
        c.ext = (Box){ ext.x - grown, ext.y - grown, ext.w + 2 * grown, ext.h + 2 * grown };
        static atomic_int made;
        once(&made, grain_fill);
        parallel(p->h, 16, film_rows, &c);
    }
}

// ---- Artwork --------------------------------------------------------------------------------

static void color_of(const char *hex, uint32_t fallback, uint8_t out[4]) {
    uint32_t v = crimson_blood_parse_hex((const uint8_t *)(hex ? hex : ""), hex ? strlen(hex) : 0, fallback);
    for (int i = 0; i < 4; i++) out[i] = (uint8_t)(v >> (24 - i * 8));
}

/// Cuts a line after a share of its length.
static int cut(Point *p, int n, double share) {
    double left = 0;
    for (int i = 1; i < n; i++) left += hypot(p[i].x - p[i - 1].x, p[i].y - p[i - 1].y);
    left *= share;
    for (int i = 1; i < n; i++) {
        double dx = p[i].x - p[i - 1].x, dy = p[i].y - p[i - 1].y, length = hypot(dx, dy);
        if (length >= left) {
            if (length > 0) p[i] = (Point){ p[i - 1].x + dx * left / length, p[i - 1].y + dy * left / length };
            return i + 1;
        }
        left -= length;
    }
    return n;
}

enum { ROUND = 64, POINTS = 8192 }; // steps of a quarter circle
/// Part of an ellipse, clockwise from `turn` quarters after the top. Like CoreGraphics it is made of cubic curves, which
/// lie a little outside of the true shape.
static int arc(Point *out, double x, double y, double rx, double ry, double turn, double quarters, Point k) {
    int n = 0;
    for (; quarters > 1e-9; turn++, quarters--) {
        double a = turn * PI / 2, sweep = fmin(quarters, 1) * PI / 2, b = a + sweep, c = 4. / 3 * tan(sweep / 4);
        for (int i = n ? 1 : 0; i <= ROUND; i++) {
            double t = (double)i / ROUND, u = 1 - t, p = u * u * (u + 3 * t), q = 3 * u * u * t * c, r = 3 * u * t * t * c, s = t * t * (t + 3 * u);
            out[n++] = (Point){ (x + (sin(a) * p + cos(a) * q - cos(b) * r + sin(b) * s) * rx) * k.x, (y - (cos(a) * p - sin(a) * q + sin(b) * r + cos(b) * s) * ry) * k.y };
        }
    }
    return n;
}
static int round_rect(Point *out, double x, double y, double w, double h, double r, Point k) {
    r = limit(r, 0, fmin(w, h) / 2);
    if (r == 0) {
        for (int i = 0; i < 4; i++) out[i] = (Point){ (x + (i == 1 || i == 2 ? w : 0)) * k.x, (y + (i > 1 ? h : 0)) * k.y };
        return 4;
    }
    int n = 0;
    for (int i = 0; i < 4; i++) n += arc(out + n, i < 2 ? x + w - r : x + r, i == 1 || i == 2 ? y + h - r : y + r, r, r, i, 1, k);
    return n;
}
static void draw_shape(Art *a, double w, double h, Point k, const Spec *d) {
    const char *shape = word(d, "shape"), *type = word(d, "type");
    bool cursor = !strcmp(type, "cursor"), arrow = !strcmp(shape, "arrow"), path = !strcmp(shape, "path"), ellipse = !strcmp(shape, "ellipse"), star = !strcmp(shape, "star");
    if (cursor) arrow = path = ellipse = star = false;
    bool line = !cursor && (arrow || !strcmp(shape, "line")), closed = !line && (!path || val(d, "closed", 0) != 0);
    double trim = limit(pct(d, "trim", 100), 0, 1), side = fmin(w, h), clip = 1;
    if (trim <= 0) return;
    double width = side * limit(pct(d, "strokeWidth", !closed ? 5 : cursor ? 4 : 0), 0, .95);
    uint8_t fill[4], edge[4];
    color_of(word(d, "color"), 0xffffffff, fill);
    color_of(word(d, "stroke"), 0x161619ff, edge);
    // Filled artwork is revealed across its box. Hollow ellipses and paths trace their edge.
    if (closed && trim < 1 && (fill[3] > 0 || (!path && !ellipse))) { clip = trim; trim = 1; }
    if (!closed && !*word(d, "stroke")) memcpy(edge, fill, 4);
    Point *p = zalloc((POINTS + 8) * sizeof *p);
    double x = width / 2, y = width / 2, bw = w - width, bh = h - width;
    int n = 0, head = 0; // points of the line, and of the head of an arrow after it
#define ADD(px, py) (p[n++] = (Point){ (px) * k.x, (py) * k.y })
    if (cursor || path) {
        static const double hand[][2] = { { 0, 0 }, { 3, 79 }, { 25, 61 }, { 45, 99 }, { 62, 91 }, { 43, 55 }, { 78, 53 } };
        if (cursor) for (int i = 0; i < 7; i++) ADD(x + hand[i][0] / 100 * bw, y + hand[i][1] / 100 * bh);
        const J *points = cursor ? NULL : raw(d, "points");
        for (const J *q = points && points->type == J_LIST ? points->child : NULL; q && n < POINTS; q = q->next) {
            if (q->type != J_LIST || q->count < 2) { n = 0; break; }
            ADD(x + percent(num(q->child, 0)) * bw, y + percent(num(q->child->next, 0)) * bh);
        }
        if (n < 2) { free(p); return; }
    } else if (ellipse) {
        // Part of one ends at an angle, not at a distance.
        n = arc(p, x + bw / 2, y + bh / 2, bw / 2, bh / 2, 0, trim * 4, k);
        if (trim < 1) closed = false;
        trim = 1;
    } else if (star) {
        for (int i = 0; i < 10; i++) {
            double r = i % 2 ? .21 : .5;
            ADD(x + bw / 2 + sin(i * PI / 5) * bw * r, y + bh / 2 - cos(i * PI / 5) * bh * r);
        }
    } else if (line) {
        double end = x + trim * bw, mid = y + bh / 2;
        ADD(x, mid); ADD(end, mid);
        if (arrow) {
            double r = fmin(side * .4, (end - x) / 2);
            ADD(end - r, mid - r); ADD(end, mid); ADD(end - r, mid + r);
            head = 3;
            n = 2;
        }
    } else {
        n = round_rect(p, x, y, bw, bh, side * pct(d, "radius", 0), k);
    }
    if (closed && trim >= 1) draw_polygon(a, p, n, fill);
    if (trim < 1 && !line) {
        if (closed) { p[n] = p[0]; n++; }
        closed = false;
        n = cut(p, n, trim);
    }
    if (width > 0) draw_line(a, p, (int[]){ n, head }, head ? 2 : 1, closed, width * (k.x + k.y) / 4, edge);
    if (clip < 1) for (int row = 0; row < a->h; row++) {
        double stop = a->w * clip;
        int from = (int)stop;
        uint8_t *q = a->px + (size_t)row * (size_t)a->w * 4;
        if (from < a->w) for (int i = 0; i < 4; i++) q[from * 4 + i] = (uint8_t)(q[from * 4 + i] * (stop - from) + .5);
        if (from + 1 < a->w) memset(q + (from + 1) * 4, 0, (size_t)(a->w - from - 1) * 4);
    }
    free(p);
}

void text_panel(Art *a, const Text *t, Box b) {
    if (!t->background[3] || b.w <= 0 || b.h <= 0) return;
    Point p[(ROUND + 1) * 4];
    int n = round_rect(p, b.x, b.y, b.w, b.h, fmin(b.w, b.h) * t->radius, t->scale);
    draw_polygon(a, p, n, t->background);
}

// Blur a set of glyphs together, including their alpha, then lay them over the sharper letters.
void blur_text(Art *a, const Art *layer, double sigma) {
    Pic soft = pic_new(0, 0, a->w, a->h, false);
    size_t pixels = (size_t)a->w * (size_t)a->h;
    for (size_t i = 0; i < pixels * 4; i++) soft.px[i] = layer->px[i];
    blur(&soft, sigma, false);
    for (size_t i = 0; i < pixels; i++) {
        float *p = soft.px + i * 4;
        uint8_t *out = a->px + i * 4;
        float k = 1 - unit(p[3] / 255);
        for (int j = 0; j < 4; j++) out[j] = (uint8_t)limit(p[j] + out[j] * k + .5, 0, 255);
    }
    pic_free(&soft);
}

static void draw_words(Art *a, double w, double h, Point k, const Spec *d, double canvas, double active, double margin) {
    bool panel = strcmp(word(d, "type"), "text") != 0;
    double side = fmin(w, h);
    double reveal = limit(pct(d, "reveal", 100), 0, 1), inset = side * limit(pct(d, "padding", 8), 0, .49);
    Text t = { .text = word(d, "text"), .font = word(d, "font"), .align = word(d, "align"), .size = limit(canvas * pct(d, "fontSize", 6), 1, 8192),
        .weight = limit(val(d, "weight", 700), 100, 900), .tracking = pct(d, "tracking", 0), .reveal = reveal,
        .word = (int)floor(limit(active, -1, 1e6) + .5), .box = { margin + inset, margin + inset, w - inset * 2, h - inset * 2 }, .scale = k,
        .animator = raw(d, "animator"), .ms = d->ms, .duration = num(raw(d, "duration_ms"), 0),
        .panel = { margin, margin, w, h }, .radius = pct(d, "radius", 10), .hug = val(d, "hug", 0) != 0 };
    color_of(word(d, "background"), panel ? 0x151518e6 : 0, t.background);
    if (!t.hug) text_panel(a, &t, t.panel);
    if (!*t.text || reveal <= 0) return;
    color_of(word(d, "color"), 0xffffffff, t.ink);
    color_of(word(d, "highlight"), 0xff2e4cff, t.highlight);
    draw_text(a, &t);
}

// Finished artwork and photos. Movement and effects can all change without drawing type again.
typedef struct Kept { char *key; Frame f; size_t cost; int users; uint64_t used; struct Kept *next; } Kept;
static Kept *kept;
static Lock *kept_lock;
static void kept_ready(void) { kept_lock = lock_new(); }

static void kept_trim(void) { // with the lock held
    for (;;) {
        size_t cost = 0;
        int count = 0;
        Kept **oldest = NULL;
        for (Kept **k = &kept; *k; k = &(*k)->next) {
            cost += (*k)->cost;
            count++;
            if (!(*k)->users && (!oldest || (*k)->used < (*oldest)->used)) oldest = k;
        }
        if (!oldest || (count <= 160 && cost <= 192u << 20)) return;
        Kept *gone = *oldest;
        *oldest = gone->next;
        free(gone->key);
        free((void *)gone->f.plane[0]);
        free(gone);
    }
}
static Kept *kept_find(const char *key) {
    static atomic_int state;
    static uint64_t clock;
    once(&state, kept_ready);
    lock(kept_lock);
    Kept *k = kept;
    while (k && strcmp(k->key, key)) k = k->next;
    if (k) { k->users++; k->used = ++clock; }
    unlock(kept_lock);
    return k;
}
static Kept *kept_add(char *key, Frame f) { // takes both over
    Kept *k = zalloc(sizeof *k);
    *k = (Kept){ key, f, (size_t)f.stride[0] * (size_t)f.h, 1, 0, NULL };
    lock(kept_lock);
    k->used = ~0ull >> 1;
    k->next = kept;
    kept = k;
    kept_trim();
    unlock(kept_lock);
    return k;
}
static void kept_done(Kept *k) {
    if (!k) return;
    lock(kept_lock);
    k->users--;
    kept_trim();
    unlock(kept_lock);
}

static void put_value(Buf *b, const J *v) {
    if (!v) return;
    if (v->type == J_STR) put_json(b, v->str);
    else if (v->type == J_LIST) for (const J *i = v->child; i; i = i->next) { put_value(b, i); puts_(b, ";"); }
    else if (v->type == J_DICT) {
        puts_(b, "{");
        for (const J *i = v->child; i; i = i->next) { put_json(b, i->key); put_value(b, i); puts_(b, ";"); }
        puts_(b, "}");
    } else putf(b, "%.9g", num(v, 0));
}

static Kept *artwork(const Spec *d, double w, double h, double canvas, Affine *unscale) {
    // Small artwork is drawn at twice its size, so it stays sharp when it turns or grows.
    const J *animator = raw(d, "animator");
    double margin = 0;
    if (animator && animator->type == J_DICT) {
        double em = canvas * pct(d, "fontSize", 6);
        for (int i = 0; i < 2; i++) {
            const J *p = get(animator, i ? "out" : "in");
            double move = fmax(fabs(num(get(p, "x"), 0)), fabs(num(get(p, "y"), 0)));
            double grow = fmax(0, num(get(p, "scale"), 100) / 100 - 1);
            margin = fmax(margin, em * (1 + move / 100) + grow * (!strcmp(str(get(animator, "by")), "character") ? em : w));
        }
        margin = ceil(limit(margin, 0, 2 * fmax(w, canvas)));
    }
    double aw = w + 2 * margin, ah = h + 2 * margin;
    double wanted = aw * ah <= 1048576 && !animator ? 2 : 1, factor = fmin(wanted, fmin(8192 / fmax(aw, ah), sqrt(16777216 / (aw * ah))));
    int pw = (int)fmax(1, ceil(aw * factor)), ph = (int)fmax(1, ceil(ah * factor));
    *unscale = (Affine){ aw / pw, 0, 0, ah / ph, -margin, -margin };
    double active = val(d, "activeWord", -1), last = -1;
    const J *times = raw(d, "wordTimes");
    if (times && times->type == J_LIST && times->count && !numeric(raw(d, "activeWord"))) {
        int i = 0;
        for (const J *t = times->child; t; t = t->next, i++) if (num(t, INFINITY) <= d->ms) last = i;
        active = last;
    }
    static const char *const style[] = { "type", "shape", "color", "stroke", "strokeWidth", "radius", "points", "closed", "trim", "background",
        "text", "font", "fontSize", "weight", "align", "padding", "tracking", "highlight", "reveal", "hug" };
    Buf key = { 0 };
    putf(&key, "%.6f %.6f %.6f %.2f", w, h, canvas, active);
    if (animator) {
        putf(&key, " %.9f %.9f ", d->ms, num(raw(d, "duration_ms"), 0));
        put_value(&key, animator);
    }
    for (size_t i = 0; i < sizeof style / sizeof *style; i++) {
        double v;
        putf(&key, "|%zu ", i);
        if (moving(d, style[i], &v)) putf(&key, "%.9g", v);
        else put_value(&key, raw(d, style[i]));
    }
    Kept *k = kept_find(key.p);
    if (k) { free(key.p); return k; }
    Art a = { pw, ph, zalloc((size_t)pw * (size_t)ph * 4) };
    const char *type = word(d, "type");
    Point scale = { pw / aw, ph / ah };
    if (!strcmp(type, "shape") || !strcmp(type, "cursor")) draw_shape(&a, w, h, scale, d);
    else draw_words(&a, w, h, scale, d, canvas, active, margin);
    return kept_add(key.p, (Frame){ .w = pw, .h = ph, .stride = { pw * 4 }, .plane = { a.px }, .rgb = true, .alpha = true, .premultiplied = true, .depth = 8, .primaries = 709 });
}

static Kept *photo(const char *path, double w, double h) {
    FileInfo info;
    if (!*path || !file_info(path, &info) || info.dir) return NULL;
    size_t n = strlen(path);
    bool vector = n > 4 && (!strcmp(path + n - 4, ".svg") || !strcmp(path + n - 4, ".SVG"));
    char *key = format("%s|%lld|%lld|%d|%d", path, (long long)info.mtime_ms, (long long)info.size, vector ? (int)w : 0, vector ? (int)h : 0);
    Kept *k = kept_find(key);
    if (k) { free(key); return k; }
    Frame f;
    if (!still_read(path, vector ? w : 0, vector ? h : 0, &f)) { free(key); return NULL; }
    return kept_add(key, f);
}

// ---- Compositing ----------------------------------------------------------------------------

enum { OVER, SCREEN, MULTIPLY, OVERLAY, ADD_LIGHT, DIFFERENCE };
static int blend_mode(const Spec *d) {
    static const char *const names[] = { "", "screen", "multiply", "overlay", "add", "difference" };
    const char *mode = word(d, "blend");
    for (int i = 1; i < 6; i++) if (!strcmp(mode, names[i])) return i;
    return OVER;
}
// The matte is rendered in the same view as the scene. For luma, composite over
// black and measure the visible brightness, not the linear light level.
typedef struct { Pic pic; bool luma, inverted; } Matte;
static float visible_light(float v) {
    return v <= .0031308f ? 12.92f * unit(v) : 1.055f * powf(unit(v), 1 / 2.4f) - .055f;
}
static inline float through(const Matte *m, int x, int y) {
    if (!m) return 1;
    V4 p = *px(&m->pic, x, y);
    float a = m->luma ? .2126f * visible_light(p[0]) + .7152f * visible_light(p[1]) + .0722f * visible_light(p[2]) : unit(p[3]);
    return m->inverted ? 1 - a : a;
}
typedef struct { Pic *scene; const Pic *top; float opacity; int mode; const Matte *matte; } Blend;
static void blend_rows(void *ctx, int from, int to) {
    Blend *b = ctx;
    int left = b->top->x > b->scene->x ? b->top->x : b->scene->x, end = b->top->x + b->top->w, right = b->scene->x + b->scene->w;
    if (end < right) right = end;
    for (int y = from; y < to; y++) {
        int row = b->scene->y + y - b->top->y;
        if (row < 0 || row >= b->top->h) continue;
        V4 *under = px(b->scene, 0, y);
        const V4 *over = px(b->top, 0, row);
        for (int x = left; x < right; x++) {
            V4 s = over[x - b->top->x] * (b->opacity * through(b->matte, x - b->scene->x, y)), u = under[x - b->scene->x], o;
            float sa = s[3], ua = u[3];
            if (b->mode == OVER) o = s + u * (1 - sa);
            else if (b->mode == SCREEN) o = s + u - s * u;
            else if (b->mode == MULTIPLY) o = s * u + s * (1 - ua) + u * (1 - sa);
            else if (b->mode == ADD_LIGHT) o = s + u;
            else {
                V4 p = b->mode == DIFFERENCE ? s + u : s * (1 - ua) + u * (1 - sa);
                for (int k = 0; k < 3; k++) {
                    if (b->mode == DIFFERENCE) p[k] -= 2 * fminf(s[k] * ua, u[k] * sa);
                    else p[k] += 2 * u[k] <= ua ? 2 * s[k] * u[k] : sa * ua - 2 * (ua - u[k]) * (sa - s[k]);
                }
                o = p;
            }
            if (b->mode != OVER && b->mode != ADD_LIGHT) o[3] = sa + ua - sa * ua;
            under[x - b->scene->x] = o;
        }
    }
}

typedef struct { Pic *scene; const Pic *with; const Mask *mask; Affine out; float alpha; const Matte *matte; } Veil;
static void mix_rows(void *ctx, int from, int to) { // from the scene to `with` (or nothing), inside of a mask
    Veil *m = ctx;
    for (int y = from; y < to; y++) {
        V4 *s = px(m->scene, 0, y);
        const V4 *w = m->with ? px(m->with, 0, y) : NULL;
        for (int x = 0; x < m->scene->w; x++) {
            float c = 1;
            if (m->mask->on) {
                Point at = move(m->out, m->scene->x + x + .5, m->scene->y + y + .5);
                c = mask_at(m->mask, at.x, at.y);
            }
            float alpha = m->alpha * through(m->matte, x, y);
            if (w) s[x] += (w[x] - s[x]) * (c * alpha);
            else s[x] *= 1 - (1 - c) * alpha;
        }
    }
}

/// The clip and the first `count` layers, before they are put anywhere.
struct Scene {
    Exposure exposure;
    const Frame *clip;
    const Spec *motion;
    const J *layers;
    int count, depth;
    double clock, w, h, root_w, root_h;
    Range range;
    bool opaque;
    V4 behind;
    const Scene *below, *over; // instead of a clip: one comes in over another, and `amount` of it is there
    const J *transition_spec;
    float amount;
};
static bool in_time(const Scene *s, const J *layer, Spec *d) {
    if (layer->type != J_DICT) return false;
    *d = for_aspect(layer, s->root_w, s->root_h);
    d->ms = s->clock - num(raw(d, "start_ms"), 0);
    double duration = num(raw(d, "duration_ms"), 0);
    return d->ms >= 0 && !(duration > 0 && d->ms >= duration);
}
static bool active(const Scene *s, const J *layer, Spec *d) {
    return in_time(s, layer, d) && !num(raw(d, "hidden"), 0);
}
static const J *first_layer(const Scene *s) { return s->depth < 12 && s->layers && s->layers->type == J_LIST ? s->layers->child : NULL; }
static const J *named_layer(const Scene *s, const char *id) {
    if (!*id) return NULL;
    const J *found = NULL;
    for (const J *p = first_layer(s); p; p = p->next) if (!strcmp(id, str(get(p, "id")))) found = p;
    return found;
}

// A parent contributes its movement even when hidden or outside its own time range.
// The whole chain is ignored if any ancestor is in a cycle.
static Affine linked(const Scene *s, const Spec *d, Affine m) {
    Affine initial = m;
    const J *p = d->base;
    for (uint32_t i = 0; (p = named_layer(s, str(get(p, "parent")))); i++) {
        if (p == d->base || i >= s->layers->count) return initial;
        Spec parent = for_aspect(p, s->root_w, s->root_h);
        parent.ms = d->ms + num(raw(d, "start_ms"), 0) - num(raw(&parent, "start_ms"), 0);
        m = then(m, place((Box){ 0, 0, s->w, s->h }, s->w, s->h, &parent, NULL, true));
    }
    return m;
}

static double scene_reach(const Scene *s) { // how far around a picture its adjustments look
    double r = 0;
    int i = 0;
    Spec d;
    for (const J *l = first_layer(s); l && i < s->count; l = l->next, i++)
        if (active(s, l, &d) && !strcmp(word(&d, "type"), "adjustment")) r += reach(&(Fx[]){ fx_for(&d, s->h) }[0], s->h);
    return r;
}

typedef struct { Pic *p; V4 color; } Fill;
static void fill_rows(void *ctx, int from, int to) {
    Fill *f = ctx;
    for (int y = from; y < to; y++) for (int x = 0; x < f->p->w; x++) *px(f->p, x, y) = f->color;
}
static void under_rows(void *ctx, int from, int to) {
    Fill *f = ctx;
    for (int y = from; y < to; y++) {
        V4 *p = px(f->p, 0, y);
        for (int x = 0; x < f->p->w; x++) if (p[x][3] != 1) p[x] += f->color * (1 - p[x][3]);
    }
}

typedef struct { Pic *p; const Pic *over; float amount; } Fade;
static void fade_rows(void *ctx, int from, int to) {
    Fade *f = ctx;
    for (int y = from; y < to; y++) {
        V4 *p = px(f->p, 0, y);
        const V4 *o = px((Pic *)f->over, 0, y);
        for (int x = 0; x < f->p->w; x++) p[x] += (o[x] - p[x]) * f->amount;
    }
}

static double ease_tr(double t, const char *easing) {
    int32_t kind = 3;
    if (!strcmp(easing, "linear")) kind = 0;
    else if (!strcmp(easing, "ease_in") || !strcmp(easing, "easeIn") || !strcmp(easing, "cubic_in")) kind = 1;
    else if (!strcmp(easing, "ease_out") || !strcmp(easing, "easeOut") || !strcmp(easing, "cubic_out")) kind = 2;
    else if (!strcmp(easing, "snap")) kind = 4;
    else if (!strcmp(easing, "whip")) kind = 5;
    else if (!strcmp(easing, "expo_out")) kind = 6;
    else if (!strcmp(easing, "cubic_in_out")) kind = 7;
    else if (!strcmp(easing, "back_out")) kind = 8;
    return crimson_blood_ease(t, kind);
}

typedef struct {
    Pic *dst;
    const Pic *over;
    const float *src_a;
    size_t src_a_len;
    size_t total;
    int32_t kind;
    int32_t dir;
    float u;
    float feather;
    float color[4];
} BloodTransJob;

static void blood_trans_rows(void *ctx, int from, int to) {
    const BloodTransJob *j = ctx;
    crimson_blood_transition_rows((float *)j->dst->px, j->total, j->src_a, j->src_a_len,
                                  (const float *)j->over->px, j->total, j->dst->w, j->dst->h,
                                  from, to, j->kind, j->dir, j->u, j->feather, j->color, 4);
}

static void apply_transition_c(Pic *dst, Pic *over, const J *spec, float raw_u) {
    if (!spec || spec->type != J_DICT) {
        parallel(dst->h, 64, fade_rows, &(Fade){ dst, over, raw_u });
        return;
    }
    const char *kind = str(get(spec, "kind"));
    const char *dir = str(get(spec, "direction"));
    if (!*dir) dir = "left";
    float u = (float)ease_tr(raw_u, str(get(spec, "easing")));
    if (!*kind || !strcmp(kind, "fade") || !strcmp(kind, "dissolve")) {
        parallel(dst->h, 64, fade_rows, &(Fade){ dst, over, u });
        return;
    }
    if (!strcmp(kind, "blur") || !strcmp(kind, "custom")) {
        double sigma = fmax(2.0, fmin(dst->w, dst->h) * (!strcmp(kind, "custom") ? 0.016 : 0.025)) * sin(3.14159265358979 * u);
        if (sigma > 0.4) {
            blur(dst, sigma, true);
            blur(over, sigma, true);
        }
    }
    int32_t kind_code = 0;
    if (!strcmp(kind, "dip")) kind_code = 1;
    else if (!strcmp(kind, "wipe") || !strcmp(kind, "mask_wipe")) kind_code = 2;
    else if (!strcmp(kind, "slide")) kind_code = 3;
    else if (!strcmp(kind, "zoom")) kind_code = 4;
    else if (!strcmp(kind, "custom")) kind_code = 5;
    int32_t dir_code = 0;
    if (!strcmp(dir, "right")) dir_code = 1;
    else if (!strcmp(dir, "up")) dir_code = 2;
    else if (!strcmp(dir, "down")) dir_code = 3;
    else if (!strcmp(dir, "in")) dir_code = 4;
    else if (!strcmp(dir, "out")) dir_code = 5;
    uint8_t rgba[4]; float light[4];
    color_of(str(get(spec, "color")), 0x000000ff, rgba);
    srgb_light(rgba, light);
    size_t total = (size_t)dst->w * (size_t)dst->h * 4;
    BloodTransJob job = {
        .dst = dst,
        .over = over,
        .src_a = NULL,
        .src_a_len = 0,
        .total = total,
        .kind = kind_code,
        .dir = dir_code,
        .u = u,
        .feather = (float)num(get(spec, "feather"), 0.08),
        .color = { light[0], light[1], light[2], 1.0f },
    };
    if (kind_code >= 3) {
        Pic copy = pic_new(dst->x, dst->y, dst->w, dst->h, false);
        memcpy(copy.px, dst->px, total * sizeof(float));
        job.src_a = (const float *)copy.px;
        job.src_a_len = total;
        parallel(dst->h, 64, blood_trans_rows, &job);
        pic_free(&copy);
    } else {
        parallel(dst->h, 64, blood_trans_rows, &job);
    }
}

typedef struct { Source src; Affine m; double opacity; } Part; // m leads to the layer's own box

static Affine position(const Scene *s, const Spec *d, Box box, const char *fit, double ms) {
    Spec at = *d;
    at.ms = ms;
    Affine m = place(box, s->w, s->h, &at, fit, false);
    return d == s->motion ? m : linked(s, &at, m);
}

// Follow each corner, including turns and shakes that end where they started.
// As in the Mac compositor, at most 32 samples for export or 6 for the player.
static int samples(const Scene *s, const Spec *d, Box box, const char *fit, double open, bool alive) {
    if (open <= 0) return 1;
    double far = 0;
    Point old[4];
    for (int i = 0; i <= 8; i++) {
        Affine m = position(s, d, box, fit, d->ms + open * (i / 8. - .5));
        double step = 0;
        for (int k = 0; k < 4; k++) {
            Point p = move(m, box.x + (k & 1) * box.w, box.y + (k >> 1) * box.h);
            if (i) step = fmax(step, hypot(p.x - old[k].x, p.y - old[k].y));
            old[k] = p;
        }
        far += step;
    }
    int n = far > .5 ? (int)limit(ceil(far / 2), 2, s->exposure.draft ? 6 : 32) : 1;
    int letters = s->exposure.draft ? 4 : 12;
    return alive && n < letters ? letters : n;
}

static Box together(Box a, Box b) {
    double x = fmin(a.x, b.x), y = fmin(a.y, b.y);
    return (Box){ x, y, fmax(a.x + a.w, b.x + b.w) - x, fmax(a.y + a.h, b.y + b.h) - y };
}

/// Parts of one layer, moved through an exposure, then filtered and blended once.
static void add(const Scene *s, Pic *scene, const Canvas *c, Part *parts, int n, Box box, const Spec *d, const Mask *mask,
                double opacity, int mode, const char *fit, const Matte *matte) {
    Fx f = fx_for(d, c->h);
    const J *animator = raw(d, "animator");
    const char *type = word(d, "type");
    bool alive = animator && animator->type == J_DICT && (!strcmp(type, "text") || !strcmp(type, "caption") || !strcmp(type, "callout"));
    double open = num(raw(d, "motionBlur"), 0) ? limit(s->exposure.step, 0, 1000) * limit(num(raw(d, "shutter"), 180), 0, 720) / 360 : 0;
    int count = samples(s, d, box, fit, open, alive);
    Affine at[32];
    double times[32];
    Box bounds = box, ext = { 0 };
    if (!fit) for (int i = 0; i < n; i++) bounds = together(bounds, around(parts[i].m, parts[i].src.box));
    for (int i = 0; i < count; i++) {
        times[i] = d->ms + open * ((i + .5) / count - .5);
        at[i] = position(s, d, box, fit, times[i]);
        Box e = around(at[i], bounds);
        ext = i ? together(ext, e) : e;
    }
    if (count == 1) {
        if (!at->a && !at->b) return;
        const J *md = raw(d, "mask");
        bool px_mask = md && md->type == J_DICT && (!strcmp(str(get(md, "type")), "chroma") || !strcmp(str(get(md, "type")), "luma") || !strcmp(str(get(md, "type")), "alpha_file"));
        if (!matte && !f.any && !px_mask && mode == OVER && n == 1) {
            draw(scene, parts->src, then(parts->m, then(*at, c->view)), mask, then(c->out, back(*at)), opacity * parts->opacity, false, c, c->range);
            return;
        }
    }
    ext = whole(ext);
    bool clamp = fit && !*word(d, "mask") && ext.x <= 0 && ext.y <= 0 && ext.x + ext.w >= c->w && ext.y + ext.h >= c->h;
    double pad = ceil(reach(&f, c->h) * c->zoom), x0 = scene->x - pad, y0 = scene->y - pad, x1 = scene->x + scene->w + pad, y1 = scene->y + scene->h + pad;
    if (!clamp) {
        Box e = around(c->view, ext);
        x0 = fmax(x0, floor(e.x) - 1 - pad);
        y0 = fmax(y0, floor(e.y) - 1 - pad);
        x1 = fmin(x1, ceil(e.x + e.w) + 1 + pad);
        y1 = fmin(y1, ceil(e.y + e.h) + 1 + pad);
    }
    if (x1 <= x0 || y1 <= y0) return;
    Pic top = pic_new((int)x0, (int)y0, (int)(x1 - x0), (int)(y1 - y0), true);
    Pic sample = { 0 }, still = { 0 };
    if (count > 1) {
        sample = pic_new(top.x, top.y, top.w, top.h, false);
        // Freeze the contents of a camera or group once. Nested shutters should
        // never multiply the number of renders or re-read a video frame.
        if (parts->src.scene) {
            const Scene *inner = parts->src.scene;
            double k = fmin(1, sqrt(16777216 / (inner->w * inner->h)));
            still = pic_new(0, 0, (int)ceil(inner->w * k), (int)ceil(inner->h * k), true);
            render(inner, &still, (Affine){ k, 0, 0, k, 0, 0 });
            Box b = parts->src.box;
            parts->src = (Source){ .pic = &still, .box = { k * b.x, k * b.y, k * b.w, k * b.h } };
            parts->m = (Affine){ 1 / k, 0, 0, 1 / k, 0, 0 };
        }
    }
    for (int j = 0; j < count; j++) {
        Pic *one = j ? &sample : &top;
        if (j) parallel(one->h, 64, clear_rows, one);
        if (at[j].a || at[j].b) {
            Affine to_mask = then(c->out, back(at[j])), view = then(at[j], c->view);
            for (int i = 0; i < n; i++) {
                Part part = parts[i];
                Kept *art = NULL;
                if (alive && times[j] != d->ms) {
                    Spec now = *d;
                    now.ms = times[j];
                    art = artwork(&now, box.w, box.h, c->h, &part.m);
                    part.src = (Source){ .frame = &art->f, .box = { 0, 0, art->f.w, art->f.h } };
                }
                draw(one, part.src, then(part.m, view), mask, to_mask, part.opacity, clamp && count == 1, pad ? NULL : c, c->range);
                kept_done(art);
            }
        }
        if (j) parallel(top.h, 64, fade_rows, &(Fade){ &top, one, 1.f / (float)(j + 1) });
    }
    pic_free(&sample);
    pic_free(&still);
    effects(&top, ext, &f, c, clamp, d->ms);
    apply_pixel_mask_c(&top, raw(d, "mask"), s->exposure.reader, d->ms);
    parallel(scene->h, 16, blend_rows, &(Blend){ scene, &top, (float)opacity, mode, matte });
    pic_free(&top);
}

/// A clip or, for a camera, the scene so far. Both share crop, mask, placement and effects.
static void frame(const Scene *s, Pic *scene, const Canvas *c, Source src, const Spec *d) {
    src.box = cropped(src.box, d);
    double opacity = limit(pct(d, "opacity", 100), 0, 1);
    if (src.box.w <= 0 || src.box.h <= 0 || opacity <= 0) return;
    Box box = whole(src.box);
    Mask mask = mask_new(d, box);
    Part part = { src, { 1, 0, 0, 1, 0, 0 }, 1 };
    add(s, scene, c, &part, 1, box, d, &mask, opacity, OVER, word(d, "fit"), NULL);
    pic_free(&mask.soft);
}

static bool draws(const char *type) {
    return !strcmp(type, "text") || !strcmp(type, "caption") || !strcmp(type, "callout") || !strcmp(type, "shape") ||
        !strcmp(type, "image") || !strcmp(type, "video") || !strcmp(type, "cursor") || !strcmp(type, "group");
}
static const J *matte_of(const Scene *s, const J *layer) {
    const J *matte = get(layer, "matte");
    if (!matte) return NULL;
    const J *other = named_layer(s, str(get(matte, "layer")));
    if (!other || other == layer || !draws(str(get(other, "type")))) return NULL;
    const char *type = str(get(layer, "type"));
    if (!draws(type) && strcmp(type, "adjustment") && strcmp(type, "mask")) return NULL;
    const J *mode = get(matte, "mode");
    const char *m = str(mode);
    if (!mode || mode->type == J_NULL || !strcmp(m, "alpha") || !strcmp(m, "luma") || !strcmp(m, "alphaInverted") || !strcmp(m, "lumaInverted")) return other;
    return NULL;
}
static bool cuts_out(const Scene *s, const J *layer) {
    if (!*str(get(layer, "id"))) return false;
    for (const J *p = first_layer(s); p; p = p->next) if (get(p, "matte") && matte_of(s, p) == layer) return true;
    return false;
}

static void add_layer(const Scene *s, Pic *scene, const Canvas *c, const Spec *d, const Matte *matte) {
    const char *type = word(d, "type");
    double alpha = limit(pct(d, "opacity", 100), 0, 1);
    if (alpha == 0) return;
    if (!strcmp(type, "adjustment") || !strcmp(type, "mask")) {
        Box all = { 0, 0, c->w, c->h };
        Mask mask = mask_new(d, all);
        Pic with = { 0 };
        if (*type == 'a') {
            Fx f = fx_for(d, c->h);
            with = pic_new(scene->x, scene->y, scene->w, scene->h, false);
            memcpy(with.px, scene->px, (size_t)scene->w * (size_t)scene->h * 16);
            effects(&with, whole(all), &f, c, true, d->ms);
        }
        parallel(scene->h, 16, mix_rows, &(Veil){ scene, with.px ? &with : NULL, &mask, c->out, (float)alpha, matte });
        pic_free(&with);
        pic_free(&mask.soft);
        return;
    }
    bool group = !strcmp(type, "group"), cursor = !strcmp(type, "cursor"), image = !strcmp(type, "image");
    bool text = !strcmp(type, "text") || !strcmp(type, "caption") || !strcmp(type, "callout");
    bool video = !strcmp(type, "video");
    if (!group && !image && !video && !text && !cursor && strcmp(type, "shape")) return;
    double w = fmin(16384, pct(d, "width", group ? 100 : text ? 60 : cursor ? 5 : 25) * c->w);
    double h = fmin(16384, pct(d, "height", group ? 100 : text ? 16 : cursor ? 8 : 20) * c->h);
    if (!(w >= .1) || !(h >= .1)) return;
    Box box = { 0, 0, w, h };
    Part parts[2];
    int n = 0;
    Kept *art = NULL, *ring = NULL;
    Scene inner = { .exposure = s->exposure, .layers = raw(d, "layers"), .count = INT_MAX, .depth = s->depth + 1, .clock = d->ms, .w = w, .h = h, .root_w = s->root_w, .root_h = s->root_h, .range = s->range };
    if (group) parts[n++] = (Part){ { .scene = &inner, .box = box }, { 1, 0, 0, 1, 0, 0 }, 1 };
    else if (image || video) {
        const Frame *f;
        if (image) {
            if (!(art = photo(word(d, "path"), w, h))) return;
            f = &art->f;
        } else {
            f = reader_layer(s->exposure.reader, d->base, word(d, "path"), (num(raw(d, "trim_in_ms"), 0) + d->ms) / 1000);
            if (!f) return;
        }
        Box part = cropped((Box){ 0, 0, f->w * (f->aspect > 0 ? f->aspect : 1), f->h }, d);
        const char *fit = word(d, "fit");
        if (part.w > 0) {
            Affine into = place(whole(part), w, h, NULL, *fit ? fit : "fit", false);
            Box seen = around(back(into), box); // what lies inside of the layer's box
            double x0 = fmax(part.x, seen.x), y0 = fmax(part.y, seen.y), x1 = fmin(part.x + part.w, seen.x + seen.w), y1 = fmin(part.y + part.h, seen.y + seen.h);
            if (x1 > x0 && y1 > y0) parts[n++] = (Part){ { .frame = f, .box = { x0, y0, x1 - x0, y1 - y0 } }, into, 1 };
        }
    } else {
        Affine unscale;
        double pulse = cursor ? limit(pct(d, "pulse", 0), 0, 1) : 0;
        if (pulse > 0 && pulse < 1) { // a click spreads out from the tip
            double r = w * (.15 + pulse * .84);
            J look[5] = { { .type = J_STR, .key = "type", .str = "shape" }, { .type = J_STR, .key = "shape", .str = "ellipse" }, { .type = J_STR, .key = "color", .str = "#00000000" },
                { .type = J_STR, .key = "stroke", .str = raw(d, "highlight") ? word(d, "highlight") : "#ff2e4c" }, { .type = J_NUM, .key = "strokeWidth", .num = 6 } };
            for (int i = 0; i < 4; i++) look[i].next = &look[i + 1];
            J all = { .type = J_DICT, .count = 5, .child = look };
            ring = artwork(&(Spec){ &all, NULL, 0 }, 2 * r, 2 * r, c->h, &unscale);
            Affine there = then(unscale, (Affine){ 1, 0, 0, 1, -r, -r });
            parts[n++] = (Part){ { .frame = &ring->f, .box = { 0, 0, ring->f.w, ring->f.h } }, there, 1 - pulse };
        }
        art = artwork(d, w, h, c->h, &unscale);
        parts[n++] = (Part){ { .frame = &art->f, .box = { 0, 0, art->f.w, art->f.h } }, unscale, 1 };
    }
    Mask mask = mask_new(d, box);
    if (n) add(s, scene, c, parts, n, box, d, &mask, alpha, blend_mode(d), NULL, matte);
    pic_free(&mask.soft);
    kept_done(art);
    kept_done(ring);
}

// A matte may itself have a matte. Hidden layers can still cut a hole, but a
// layer outside its time range is transparent. Use the same depth limit as groups.
static void layer_with_matte(const Scene *s, Pic *dst, const Canvas *c, const Spec *d) {
    const J *other = matte_of(s, d->base);
    if (!other) { add_layer(s, dst, c, d, NULL); return; }
    const char *mode = str(get(get(d->base, "matte"), "mode"));
    Matte matte = { pic_new(dst->x, dst->y, dst->w, dst->h, true), !strncmp(mode, "luma", 4), strstr(mode, "Inverted") != NULL };
    Scene inner = *s;
    inner.depth++;
    Spec mask;
    if (inner.depth < 12 && in_time(&inner, other, &mask)) layer_with_matte(&inner, &matte.pic, c, &mask);
    add_layer(s, dst, c, d, &matte);
    pic_free(&matte.pic);
}

/// Draws a scene where `view` puts it. What is below a camera is drawn where the camera shows it, so a move into the
/// picture keeps all the detail of the footage. The Mac's Core Image works that way too.
static void render(const Scene *s, Pic *dst, Affine view) {
    Canvas c = { s->w, s->h, view, back(view), sqrt(fabs(view.a * view.d - view.b * view.c)), s->range, s->root_w, s->root_h };
    Spec d, camera;
    int i = 0, at = -1;
    bool mattes = false;
    for (const J *l = first_layer(s); l; l = l->next, i++) {
        if (get(l, "matte")) mattes = true;
        if (i < s->count && active(s, l, &d) && !strcmp(word(&d, "type"), "camera")) { at = i; camera = d; }
    }
    if (at >= 0) {
        Scene below = *s;
        below.count = at;
        frame(s, dst, &c, (Source){ .scene = &below, .box = whole((Box){ 0, 0, s->w, s->h }) }, &camera);
    } else if (s->below) {
        Pic over = pic_new(dst->x, dst->y, dst->w, dst->h, !s->opaque);
        render(s->below, dst, view);
        render(s->over, &over, view);
        apply_transition_c(dst, &over, s->transition_spec, s->amount);
        pic_free(&over);
    } else {
        if (s->opaque) parallel(dst->h, 64, fill_rows, &(Fill){ dst, s->behind });
        const J *md = s->motion ? raw(s->motion, "mask") : NULL;
        bool has_behind = false;
        for (const J *l = first_layer(s); l; l = l->next) if (num(get(l, "behindSubject"), 0) != 0) has_behind = true;
        if (s->clip && has_behind && md && md->type == J_DICT && num(get(md, "keepBackground"), 0) != 0) {
            // Sandwich: unmasked background -> behindSubject layers -> masked foreground -> normal layers.
            Pic bg = pic_new(dst->x, dst->y, dst->w, dst->h, !s->opaque);
            if (s->opaque) parallel(bg.h, 64, fill_rows, &(Fill){ &bg, s->behind });
            Source src = { .frame = s->clip, .box = { 0, 0, s->clip->w * (s->clip->aspect > 0 ? s->clip->aspect : 1), s->clip->h } };
            Box box = whole(cropped(src.box, s->motion));
            if (box.w > 0 && box.h > 0) {
                Affine m = place(box, s->w, s->h, s->motion, word(s->motion, "fit"), false);
                draw(&bg, src, then(m, c.view), NULL, c.out, 1.0, false, &c, c.range);
            }
            memcpy(dst->px, bg.px, (size_t)dst->w * (size_t)dst->h * 16);
            pic_free(&bg);
            int bi = 0;
            for (const J *l = first_layer(s); l && bi < s->count; l = l->next, bi++)
                if (num(get(l, "behindSubject"), 0) != 0 && active(s, l, &d) && !(mattes && cuts_out(s, l)))
                    layer_with_matte(s, dst, &c, &d);
            frame(s, dst, &c, src, s->motion);
            i = 0;
            for (const J *l = first_layer(s); l && i < s->count; l = l->next, i++)
                if (i > at && num(get(l, "behindSubject"), 0) == 0 && active(s, l, &d) && !(mattes && cuts_out(s, l)))
                    layer_with_matte(s, dst, &c, &d);
            return;
        }
        if (s->clip) frame(s, dst, &c, (Source){ .frame = s->clip, .box = { 0, 0, s->clip->w * (s->clip->aspect > 0 ? s->clip->aspect : 1), s->clip->h } }, s->motion);
    }
    i = 0;
    for (const J *l = first_layer(s); l && i < s->count; l = l->next, i++)
        if (i > at && active(s, l, &d) && !(mattes && cuts_out(s, l))) layer_with_matte(s, dst, &c, &d);
}

static V4 behind(const Spec *d) {
    uint8_t rgba[4];
    float light[4];
    color_of(word(d, "background"), 0x000000ff, rgba);
    srgb_light(rgba, light);
    return (V4){ light[0], light[1], light[2], 1 };
}

Pic composite(const Frame *source, int w, int h, const J *motion, const J *layers, double local_ms, double global_ms, bool transparent, Range range, const Under *under, Exposure exposure) {
    Spec d = for_aspect(motion, w, h), e = { 0 };
    d.ms = local_ms;
    Scene s = { .exposure = exposure, .motion = &d, .layers = layers, .count = INT_MAX, .clock = global_ms, .w = w, .h = h, .root_w = w, .root_h = h, .range = range, .opaque = !transparent };
    if (source && !val(&d, "hidden", 0)) s.clip = source;
    if (!transparent) s.behind = behind(&d);
    Scene over = s, below = s;
    if (under) {
        e = for_aspect(under->motion, w, h);
        e.ms = under->ms;
        over.layers = below.layers = NULL;
        below.motion = &e;
        below.clip = under->source && !val(&e, "hidden", 0) ? under->source : NULL;
        if (!transparent) { below.behind = behind(&e); s.behind = (V4){ 0, 0, 0, 1 }; }
        s.clip = NULL;
        s.below = &below;
        s.over = &over;
        s.transition_spec = under->spec;
        s.amount = (float)under->amount;
    }
    Pic scene = pic_new(0, 0, w, h, transparent || layers);
    render(&s, &scene, (Affine){ 1, 0, 0, 1, 0, 0 });
    if (!transparent) parallel(h, 64, under_rows, &(Fill){ &scene, s.behind });
    return scene;
}
