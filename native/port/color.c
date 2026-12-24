// Curves, primaries and tone mapping. The numbers follow what Core Image does on the Mac, measured there.
#include "port.h"
#include <math.h>

enum { STEPS = 4096 };
#define WHITE 203.
#define HLG_PEAK 1000.
static float srgb_in[STEPS * 3 / 2 + 2];  // of v from -.25 to 1.25
static float pq_in[STEPS + 2], hlg_in[STEPS + 2];
static float srgb_out[STEPS + 2];         // of sqrt(light)
static float pq_out[STEPS + 2], hlg_out[STEPS + 2]; // of light^(1/4), up to 10000 nits, and to scene light 1
static float screen[STEPS + 2];           // of light^(1/4), up to 2

static double srgb_eotf(double v) { return v <= .04045 ? v / 12.92 : pow((v + .055) / 1.055, 2.4); } // straight on below 0, like the Mac
static double srgb_oetf(double l) { return l <= .0031308 ? l * 12.92 : 1.055 * pow(l, 1 / 2.4) - .055; }
#define M1 (2610. / 16384)
#define M2 (2523. / 32)
#define C1 (3424. / 4096)
#define C2 (2413. / 128)
#define C3 (2392. / 128)
static double pq_eotf(double v) { double p = pow(v, 1 / M2); return pow(fmax(p - C1, 0) / (C2 - C3 * p), 1 / M1); } // 1 = 10000 nits
static double pq_oetf(double l) { double p = pow(l, M1); return pow((C1 + C2 * p) / (1 + C3 * p), M2); }
#define HA .17883277
#define HB (1 - 4 * HA)
#define HC .55991073
static double hlg_eotf(double v) { return v <= .5 ? v * v / 3 : (exp((v - HC) / HA) + HB) / 12; }
static double hlg_oetf(double l) { return l <= 1. / 12 ? sqrt(3 * l) : HA * log(12 * l - HB) + HC; }

static void tables(void) {
    for (int i = 0; i < STEPS * 3 / 2 + 2; i++) srgb_in[i] = (float)srgb_eotf((double)i / STEPS - .25);
    for (int i = 0; i < STEPS + 2; i++) {
        double t = (double)i / STEPS, q = t * t * t * t;
        pq_in[i] = (float)(pq_eotf(fmin(t, 1)) * 10000 / WHITE);
        hlg_in[i] = (float)hlg_eotf(t);
        srgb_out[i] = (float)srgb_oetf(t * t);
        pq_out[i] = (float)pq_oetf(q);
        hlg_out[i] = (float)hlg_oetf(q);
        screen[i] = (float)srgb_eotf(pow(q * 2, 1 / 2.4));
    }
}
static void ready(void) {
    static atomic_int state;
    once(&state, tables);
}
static inline float look(const float *table, float at, int last) { // at in steps, from 0
    if (!(at > 0)) at = 0;
    if (at > (float)last) at = (float)last;
    int i = (int)at;
    return table[i] + (table[i + 1] - table[i]) * (at - (float)i);
}

static const float from_709[9] = { .627403896f, .329283038f, .043313066f, .069097289f, .919540395f, .011362316f, .016391439f, .088013308f, .895595253f };
static const float to_709[9] = { 1.660491002f, -.587641139f, -.072849863f, -.124550475f, 1.132899897f, -.008349422f, -.018150763f, -.100578898f, 1.118729661f };
static const float from_p3[9] = { .753833034f, .198597369f, .047569597f, .045743849f, .941777220f, .012478931f, -.001210340f, .017601717f, .983608623f };
static const float from_525[9] = { .595254206f, .349313920f, .055431874f, .081243662f, .891503296f, .027253043f, .015512341f, .081911642f, .902576017f };
static const float from_625[9] = { .655036777f, .302160965f, .042802258f, .072140556f, .916631129f, .011228315f, .017113370f, .097853470f, .885033160f };

/// The Mac's CIToneMapHeadroom: one gain for all three channels, from the brightest. `from` and `to` are headrooms.
typedef struct { double from, to, white, power, a, b, ya, yb; } Tone;
static Tone tone(double from, double to) {
    Tone t = { .from = from, .to = to, .white = 1 };
    if (to <= 1) {
        double stops = fmin(log2(from), 3);
        t.white = 1 - .65 * stops / 3;
        t.power = stops / 30;
    }
    double x = 1 + (.65 + .7 * t.power) * (to - t.white) / t.white, y = t.white + (.65 + .2 * t.power) * (to - t.white);
    t.a = 1 - 2 * x + from;
    t.b = 2 * x - 2;
    t.ya = t.white - 2 * y + to;
    t.yb = 2 * y - 2 * t.white;
    return t;
}
static float tone_gain(const Tone *t, double x) {
    if (x <= 1) return x <= 0 ? 1 : (float)fmin(t->white * (t->power > 0 ? pow(x, -t->power) : 1), 1);
    double c = fmin(x, t->from), s = fabs(t->a) < 1e-9 ? (c - 1) / t->b : (sqrt(fmax(t->b * t->b + 4 * t->a * (c - 1), 0)) - t->b) / (2 * t->a);
    return (float)(fmin(t->white + s * (t->yb + s * t->ya), t->to) / x);
}

void to_light(const Frame *f, Range range, float *const c[3], float *alpha, int n, float *rgba) {
    ready();
    float *r = c[0], *g = c[1], *b = c[2];
    if (!f->rgb) {
        double kr = f->matrix == 601 ? .299 : f->matrix == 2020 ? .2627 : .2126, kb = f->matrix == 601 ? .114 : f->matrix == 2020 ? .0593 : .0722;
        // Samples arrive divided by the largest number of their depth.
        double top = (1 << f->depth) - 1, unit = 1 << (f->depth - 8);
        float y0 = f->full ? 0 : (float)(16 * unit / top), ys = f->full ? 1 : (float)(top / (219 * unit));
        float c0 = (float)(128 * unit / top), cs = f->full ? 1 : (float)(top / (224 * unit));
        float rv = (float)(2 * (1 - kr)) * cs, bu = (float)(2 * (1 - kb)) * cs, kg = (float)(1 - kr - kb);
        float gu = (float)kb * bu / kg, gv = (float)kr * rv / kg;
        for (int i = 0; i < n; i++) {
            float y = (r[i] - y0) * ys, u = g[i] - c0, v = b[i] - c0;
            r[i] = y + rv * v;
            g[i] = y - gu * u - gv * v;
            b[i] = y + bu * u;
        }
    }
    if (f->premultiplied) for (int i = 0; i < n; i++) {
        float a = alpha[i] > 0 ? 1 / alpha[i] : 0;
        r[i] *= a; g[i] *= a; b[i] *= a;
    }
    float weigh[3] = { .2627f, .6780f, .0593f };
    if (f->primaries == 709) { weigh[0] = .2126f; weigh[1] = .7152f; weigh[2] = .0722f; }
    if (f->curve == CURVE_SRGB) {
        for (int k = 0; k < 3; k++) for (int i = 0; i < n; i++) c[k][i] = look(srgb_in, (c[k][i] + .25f) * STEPS, STEPS * 3 / 2);
    } else if (f->curve == CURVE_PQ) {
        for (int k = 0; k < 3; k++) for (int i = 0; i < n; i++) c[k][i] = look(pq_in, c[k][i] * STEPS, STEPS);
    } else {
        for (int k = 0; k < 3; k++) for (int i = 0; i < n; i++) c[k][i] = look(hlg_in, c[k][i] * STEPS, STEPS);
        for (int i = 0; i < n; i++) {
            float m = fmaxf(r[i], fmaxf(g[i], b[i])), y = weigh[0] * r[i] + weigh[1] * g[i] + weigh[2] * b[i];
            float gain = (float)(HLG_PEAK / WHITE) * powf((m + y) / 2, .2f);
            r[i] *= gain; g[i] *= gain; b[i] *= gain;
        }
    }
    const float *m = f->primaries == 709 ? from_709 : f->primaries == 432 ? from_p3 : f->primaries == 525 ? from_525 : f->primaries == 625 ? from_625 : NULL;
    if (m) for (int i = 0; i < n; i++) {
        float x = r[i], y = g[i], z = b[i];
        r[i] = m[0] * x + m[1] * y + m[2] * z;
        g[i] = m[3] * x + m[4] * y + m[5] * z;
        b[i] = m[6] * x + m[7] * y + m[8] * z;
    }
    if (f->curve != CURVE_SRGB) {
        double from = (f->curve == CURVE_HLG ? HLG_PEAK : f->peak >= WHITE && f->peak <= 10000 ? f->peak : 10000) / WHITE;
        double to = !range.hdr ? 1 : range.hlg ? HLG_PEAK / WHITE : 0;
        if (to > 0 && from > to) {
            Tone t = tone(from, to);
            for (int i = 0; i < n; i++) {
                float gain = tone_gain(&t, fmaxf(r[i], fmaxf(g[i], b[i])));
                r[i] *= gain; g[i] *= gain; b[i] *= gain;
            }
        }
        // Its light becomes SDR numbers by the curve of a Rec.709 screen.
        if (!range.hdr) for (int i = 0; i < n; i++) {
            float x = r[i], y = g[i], z = b[i], v[3];
            for (int k = 0; k < 3; k++) {
                float l = to_709[k * 3] * x + to_709[k * 3 + 1] * y + to_709[k * 3 + 2] * z;
                v[k] = look(screen, sqrtf(sqrtf(fmaxf(l, 0) / 2)) * STEPS, STEPS);
            }
            r[i] = from_709[0] * v[0] + from_709[1] * v[1] + from_709[2] * v[2];
            g[i] = from_709[3] * v[0] + from_709[4] * v[1] + from_709[5] * v[2];
            b[i] = from_709[6] * v[0] + from_709[7] * v[1] + from_709[8] * v[2];
        }
    }
    for (int i = 0; i < n; i++) {
        float a = alpha[i];
        rgba[i * 4] = r[i] * a;
        rgba[i * 4 + 1] = g[i] * a;
        rgba[i * 4 + 2] = b[i] * a;
        rgba[i * 4 + 3] = a;
    }
}

void from_light(const float *rgba, int n, Out space, bool straight, float *const c[3]) {
    ready();
    for (int i = 0; i < n; i++, rgba += 4) {
        float s = straight && rgba[3] > 0 ? 1 / rgba[3] : 1, x = rgba[0] * s, y = rgba[1] * s, z = rgba[2] * s, v[3] = { x, y, z };
        if (space == OUT_SRGB) {
            for (int k = 0; k < 3; k++) {
                float l = to_709[k * 3] * x + to_709[k * 3 + 1] * y + to_709[k * 3 + 2] * z;
                c[k][i] = look(srgb_out, sqrtf(fmaxf(l, 0)) * STEPS, STEPS);
            }
            continue;
        }
        float gain = (float)(WHITE / 10000);
        if (space == OUT_HLG) {
            float m = (fmaxf(x, fmaxf(y, z)) + .2627f * x + .6780f * y + .0593f * z) / 2 * (float)(WHITE / HLG_PEAK);
            gain = (float)(WHITE / HLG_PEAK) * (m > 0 ? powf(m, -1 / 6.f) : 1);
        }
        for (int k = 0; k < 3; k++) c[k][i] = look(space == OUT_PQ ? pq_out : hlg_out, sqrtf(sqrtf(fmaxf(v[k] * gain, 0))) * STEPS, STEPS);
    }
}

void srgb_light(const uint8_t rgba[4], float out[4]) {
    float r = rgba[0] / 255.f, g = rgba[1] / 255.f, b = rgba[2] / 255.f, a = rgba[3] / 255.f;
    float *c[3] = { &r, &g, &b };
    to_light(&(Frame){ .rgb = true, .depth = 8, .primaries = 709 }, (Range){ 0 }, c, &a, 1, out);
}
