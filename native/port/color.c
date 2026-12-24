// Curves, primaries and tone mapping. The numbers follow what Core Image does on the Mac, measured there.
// A film needs a picture every 33 ms, so eight pixels are done at a time, with polynomials and quotients of them in place of
// the curves. "Off by" is their largest error in display numbers from 0 to 1: a step of 8 bits is .0039, one of 10 bits .00098.
// tests/test_curves.c has the formulas of the standards and compares.
#include "port.h"
#include <math.h>
#include <string.h>

typedef float V8 __attribute__((ext_vector_type(8), aligned(4)));
typedef int I8 __attribute__((ext_vector_type(8), aligned(4)));
typedef float V32 __attribute__((ext_vector_type(32), aligned(4)));

#define WHITE 203.
#define HLG_PEAK 1000.

static inline V8 least(V8 a, V8 b) { return a < b ? a : b; }
static inline V8 most(V8 a, V8 b) { return a > b ? a : b; }
static inline V8 root(V8 x) {
#if __has_builtin(__builtin_elementwise_sqrt)
    return __builtin_elementwise_sqrt(x);
#else // clang before 17
    for (int i = 0; i < 8; i++) x[i] = sqrtf(x[i]);
    return x;
#endif
}
static inline V8 poly(V8 x, const float *k, int n) {
    V8 y = k[n - 1];
    for (int i = n - 2; i >= 0; i--) y = y * x + k[i];
    return y;
}
/// k0 + k1 x + k2 x^2 ..
#define POLY(x, ...) poly(x, (const float[]){ __VA_ARGS__ }, (int)(sizeof((const float[]){ __VA_ARGS__ }) / sizeof(float)))

/// Off by 1.3e-5. A float is a power of 2 and a number from 1 to 2: only that one needs the polynomial. Gives -127 for 0, less below.
static inline V8 log_2(V8 x) {
    I8 bits = (I8)x;
    return __builtin_convertvector((bits >> 23) - 127, V8) + POLY((V8)((bits & 0x7fffff) | 0x3f800000), -2.8003638f, 5.09171f, -3.550792f, 1.6311482f, -.4165635f, .044873588f);
}
/// Off by 2.6e-6 of the result, for x from -127 to 127.
static inline V8 exp_2(V8 x) {
    I8 whole = __builtin_convertvector(x + 127, I8);
    return (V8)(whole << 23) * POLY(x - (__builtin_convertvector(whole, V8) - 127), 1.0000026f, .69300383f, .24144276f, .052011457f, .013534169f);
}

/// sRGB numbers to light, off by 1.0e-5; straight on below 0, like the Mac.
static inline V8 srgb_in(V8 v) {
    v = least(most(v, -.25f), 1.25f);
    return v <= .04045f ? v * (1 / 12.92f) : POLY(v, .00086417365f, .034827881f, .49329011f, .80357833f, -.64441035f, .49714482f, -.23170509f, .046410702f);
}
/// Light to sRGB numbers, off by 3.6e-5.
static inline V8 srgb_out(V8 l) {
    l = least(most(l, 0), 1);
    return l <= .0031308f ? l * 12.92f : POLY(root(l), -.044935404f, 1.6650018f, -2.9577594f, 9.865627f, -23.220096f, 35.155613f, -32.446742f, 16.554192f, -3.5709018f);
}
/// PQ numbers to light, by its root. Off by 1.1e-5, and 5.5e-5 below .02, which is black.
static inline V8 pq_in(V8 v) {
    v = least(most(v, 0), 1);
    v *= POLY(v, .48297989f, 81.716837f, 206.67491f, -6.8919418f, 74.594036f) / POLY(v, 1, 294.1112f, -374.43423f, 147.67991f, -17.552571f);
    return v * v;
}
/// Light to PQ numbers, by its fourth root. Off by 1.5e-6.
static inline V8 pq_out(V8 l) {
    V8 q = root(root(least(most(l * (float)(WHITE / 10000), 0), 1)));
    return POLY(q, 6.4084459e-07f, .01080943f, 4.065986f, 2084.9488f, 3072.4093f) / POLY(q, 1, 50.247907f, 744.14031f, 2585.4784f, 1806.2514f, -25.683213f);
}
/// HLG numbers to the light of the scene, by its root. Off by 1.8e-6.
static inline V8 hlg_in(V8 v) {
    v = least(most(v, 0), 1);
    v = v <= .5f ? v * .57735027f : POLY(v, .12920304f, .37857309f, -.97377773f, 2.3383255f, -1.644851f, .77252701f);
    return v * v;
}
/// The light of the scene to HLG numbers, with the formula of the standard and log_2.
static inline V8 hlg_out(V8 l) {
    l = least(most(l, 0), 1);
    return l <= 1 / 12.f ? root(3 * l) : .17883277f * .69314718f * log_2(12 * l - (1 - 4 * .17883277f)) + .55991073f;
}
/// The light of a Rec.709 screen, up to 2, to the light that sRGB has for the same number. Off by 3.2e-5, and 3.3e-4 below .003.
static inline V8 screen(V8 l) {
    V8 q = root(least(most(l, 0), 2));
    return q <= .021287f ? q * POLY(q, .23052691f, -10.800708f, 540.25869f, -10214.879f)
        : POLY(q, .00090416114f, .083835565f, .97062083f, -.136092f, .14211978f, -.078843793f, .017457293f);
}

static const float from_709[9] = { .627403896f, .329283038f, .043313066f, .069097289f, .919540395f, .011362316f, .016391439f, .088013308f, .895595253f };
static const float to_709[9] = { 1.660491002f, -.587641139f, -.072849863f, -.124550475f, 1.132899897f, -.008349422f, -.018150763f, -.100578898f, 1.118729661f };
static const float from_p3[9] = { .753833034f, .198597369f, .047569597f, .045743849f, .941777220f, .012478931f, -.001210340f, .017601717f, .983608623f };
static const float from_525[9] = { .595254206f, .349313920f, .055431874f, .081243662f, .891503296f, .027253043f, .015512341f, .081911642f, .902576017f };
static const float from_625[9] = { .655036777f, .302160965f, .042802258f, .072140556f, .916631129f, .011228315f, .017113370f, .097853470f, .885033160f };
static inline void turn(const float m[9], V8 *r, V8 *g, V8 *b) {
    V8 x = *r, y = *g, z = *b;
    *r = m[0] * x + m[1] * y + m[2] * z;
    *g = m[3] * x + m[4] * y + m[5] * z;
    *b = m[6] * x + m[7] * y + m[8] * z;
}

/// Four rows of eight to eight pixels.
static inline void weave(V8 r, V8 g, V8 b, V8 a, float *rgba) {
    typedef float V16 __attribute__((ext_vector_type(16)));
    V16 rg = __builtin_shufflevector(r, g, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15);
    V16 ba = __builtin_shufflevector(b, a, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15);
    *(V32 *)rgba = __builtin_shufflevector(rg, ba, 0, 8, 16, 24, 1, 9, 17, 25, 2, 10, 18, 26, 3, 11, 19, 27, 4, 12, 20, 28, 5, 13, 21, 29, 6, 14, 22, 30, 7, 15, 23, 31);
}

/// The Mac's CIToneMapHeadroom: one gain for all three channels, from the brightest. `from` and `to` are headrooms.
typedef struct { float from, to, white, dim, power, a, b, ya, yb; } Tone;
static Tone tone(double from, double to) {
    double white = 1, power = 0;
    if (to <= 1) {
        double stops = fmin(log2(from), 3);
        white = 1 - .65 * stops / 3;
        power = stops / 30;
    }
    double x = 1 + (.65 + .7 * power) * (to - white) / white, y = white + (.65 + .2 * power) * (to - white);
    return (Tone){ (float)from, (float)to, (float)white, (float)log2(white), (float)power,
        (float)(1 - 2 * x + from), (float)(2 * x - 2), (float)(white - 2 * y + to), (float)(2 * y - 2 * white) };
}
static inline V8 tone_gain(const Tone *t, V8 x) {
    // Up to white it is white * x^-power, and at most 1. Above, it runs along a curve with s from 0 to 1, where a s^2 + b s = x - 1.
    V8 dark = exp_2(least(t->dim - t->power * log_2(x), 0));
    V8 c = 2 * (least(x, t->from) - 1), d = t->b + root(t->b * t->b + 2 * t->a * c), dd = d * d; // s = c / d
    return x <= 1 ? dark : least(t->white * dd + c * (t->yb * d + t->ya * c), t->to * dd) / (dd * x);
}

/// So many times eight pixels go through one step before the next: a single one would wait for the end of each step.
enum { MANY = 8 };
#define EACH for (int j = 0; j < many; j++)
#define ALL for (int k = 0; k < 3; k++) EACH

void to_light(const Frame *f, Range range, float *const c[3], float *alpha, int n, float *rgba) {
    if (n % 8) { // the end of the row, filled up
        int at = n - n % 8;
        size_t rest = (size_t)(n - at) * sizeof(float);
        float end[4][8] = { 0 }, light[32];
        for (int k = 0; k < 4; k++) memcpy(end[k], (k < 3 ? c[k] : alpha) + at, rest);
        to_light(f, range, (float *[3]){ end[0], end[1], end[2] }, end[3], 8, light);
        memcpy(rgba + at * 4, light, rest * 4);
        n = at;
    }
    double kr = f->matrix == 601 ? .299 : f->matrix == 2020 ? .2627 : .2126, kb = f->matrix == 601 ? .114 : f->matrix == 2020 ? .0593 : .0722;
    // Samples arrive divided by the largest number of their depth.
    double top = (1 << f->depth) - 1, unit = 1 << (f->depth - 8);
    float y0 = f->full ? 0 : (float)(16 * unit / top), ys = f->full ? 1 : (float)(top / (219 * unit));
    float c0 = (float)(128 * unit / top), cs = f->full ? 1 : (float)(top / (224 * unit));
    float rv = (float)(2 * (1 - kr)) * cs, bu = (float)(2 * (1 - kb)) * cs, kg = (float)(1 - kr - kb);
    float gu = (float)kb * bu / kg, gv = (float)kr * rv / kg;
    float weigh[3] = { .2627f, .6780f, .0593f };
    if (f->primaries == 709) { weigh[0] = .2126f; weigh[1] = .7152f; weigh[2] = .0722f; }
    const float *m = f->primaries == 709 ? from_709 : f->primaries == 432 ? from_p3 : f->primaries == 525 ? from_525 : f->primaries == 625 ? from_625 : NULL;
    double from = (f->curve == CURVE_HLG ? HLG_PEAK : f->peak >= WHITE && f->peak <= 10000 ? f->peak : 10000) / WHITE;
    double to = f->curve == CURVE_SRGB ? 0 : !range.hdr ? 1 : range.hlg ? HLG_PEAK / WHITE : 0;
    bool less = to > 0 && from > to;
    Tone t = less ? tone(from, to) : (Tone){ 0 };
    for (int i = 0; i < n; i += 8 * MANY) {
        _Alignas(32) V8 v[3][MANY], *r = v[0], *g = v[1], *b = v[2];
        const V8 *a = (const V8 *)(alpha + i);
        int many = n - i < 8 * MANY ? (n - i) / 8 : MANY;
        ALL v[k][j] = ((const V8 *)(c[k] + i))[j];
        if (!f->rgb) EACH {
            V8 y = (r[j] - y0) * ys, u = g[j] - c0, w = b[j] - c0;
            r[j] = y + rv * w;
            g[j] = y - gu * u - gv * w;
            b[j] = y + bu * u;
        }
        if (f->premultiplied) ALL v[k][j] *= a[j] > 0 ? 1 / a[j] : 0;
        if (f->curve == CURVE_SRGB) ALL v[k][j] = srgb_in(v[k][j]);
        else if (f->curve == CURVE_PQ) ALL v[k][j] = pq_in(v[k][j]);
        else {
            ALL v[k][j] = hlg_in(v[k][j]);
            EACH {
                V8 y = weigh[0] * r[j] + weigh[1] * g[j] + weigh[2] * b[j];
                V8 gain = (float)(HLG_PEAK / WHITE) * exp_2(.2f * log_2((most(r[j], most(g[j], b[j])) + y) * .5f));
                r[j] *= gain; g[j] *= gain; b[j] *= gain;
            }
        }
        if (m) EACH turn(m, &r[j], &g[j], &b[j]);
        if (less) EACH {
            V8 gain = tone_gain(&t, most(r[j], most(g[j], b[j])));
            r[j] *= gain; g[j] *= gain; b[j] *= gain;
        }
        if (to == 1) { // Its light becomes SDR numbers by the curve of a Rec.709 screen.
            EACH turn(to_709, &r[j], &g[j], &b[j]);
            ALL v[k][j] = screen(v[k][j]);
            EACH turn(from_709, &r[j], &g[j], &b[j]);
        }
        EACH weave(r[j] * a[j], g[j] * a[j], b[j] * a[j], a[j], rgba + (i + j * 8) * 4);
    }
}

void from_light(const float *rgba, int n, Out space, bool straight, float *const c[3]) {
    if (n % 8) { // the end of the row, filled up
        int at = n - n % 8;
        size_t rest = (size_t)(n - at) * sizeof(float);
        float light[32] = { 0 }, end[3][8];
        memcpy(light, rgba + at * 4, rest * 4);
        from_light(light, 8, space, straight, (float *[3]){ end[0], end[1], end[2] });
        for (int k = 0; k < 3; k++) memcpy(c[k] + at, end[k], rest);
        n = at;
    }
    for (int i = 0; i < n; i += 8 * MANY) {
        _Alignas(32) V8 v[3][MANY], *r = v[0], *g = v[1], *b = v[2];
        int many = n - i < 8 * MANY ? (n - i) / 8 : MANY;
        EACH {
            V32 p = ((const V32 *)(rgba + i * 4))[j];
            V8 a = __builtin_shufflevector(p, p, 3, 7, 11, 15, 19, 23, 27, 31), s = 1;
            if (straight) s = a > 0 ? 1 / a : 1;
            r[j] = s * __builtin_shufflevector(p, p, 0, 4, 8, 12, 16, 20, 24, 28);
            g[j] = s * __builtin_shufflevector(p, p, 1, 5, 9, 13, 17, 21, 25, 29);
            b[j] = s * __builtin_shufflevector(p, p, 2, 6, 10, 14, 18, 22, 26, 30);
        }
        if (space == OUT_SRGB) EACH turn(to_709, &r[j], &g[j], &b[j]);
        if (space == OUT_HLG) EACH {
            V8 l = (most(r[j], most(g[j], b[j])) + .2627f * r[j] + .6780f * g[j] + .0593f * b[j]) * (float)(WHITE / HLG_PEAK / 2);
            V8 gain = (float)(WHITE / HLG_PEAK) * (l > 0 ? exp_2(-1 / 6.f * log_2(l)) : 1);
            r[j] *= gain; g[j] *= gain; b[j] *= gain;
        }
        ALL ((V8 *)(c[k] + i))[j] = space == OUT_SRGB ? srgb_out(v[k][j]) : space == OUT_PQ ? pq_out(v[k][j]) : hlg_out(v[k][j]);
    }
}

void srgb_light(const uint8_t rgba[4], float out[4]) {
    float r = rgba[0] / 255.f, g = rgba[1] / 255.f, b = rgba[2] / 255.f, a = rgba[3] / 255.f;
    float *c[3] = { &r, &g, &b };
    to_light(&(Frame){ .rgb = true, .depth = 8, .primaries = 709 }, (Range){ 0 }, c, &a, 1, out);
}
