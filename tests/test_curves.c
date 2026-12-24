// The fast curves of native/port/color.c against the formulas they stand in for, from the numbers of a file to those of the
// output. Takes a second; a number behind it makes it more thorough. On x86-64 (elsewhere without -march):
//   clang -std=c23 -O3 -march=x86-64-v3 -Wall -Wextra -Werror tests/test_curves.c -lm -o out/test_curves && out/test_curves
#include "../native/port/color.c"
#include <stdlib.h>

static double srgb_eotf(double v) { return v <= .04045 ? v / 12.92 : pow((v + .055) / 1.055, 2.4); }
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
static double max3(const double v[3]) { return fmax(v[0], fmax(v[1], v[2])); }
static void turned(const float m[9], double v[3]) {
    double x = v[0], y = v[1], z = v[2];
    for (int k = 0; k < 3; k++) v[k] = (double)m[k * 3] * x + (double)m[k * 3 + 1] * y + (double)m[k * 3 + 2] * z;
}
static double toned(double from, double to, double x) { // the gain for a brightest channel of x
    double stops = fmin(log2(from), 3), white = to > 1 ? 1 : 1 - .65 * stops / 3, power = to > 1 ? 0 : stops / 30;
    if (x <= 1) return x <= 0 ? 1 : fmin(white * pow(x, -power), 1);
    double px = 1 + (.65 + .7 * power) * (to - white) / white, py = white + (.65 + .2 * power) * (to - white);
    double a = 1 - 2 * px + from, b = 2 * px - 2, c = fmin(x, from) - 1, s = 2 * c / (b + sqrt(fmax(b * b + 4 * a * c, 0)));
    return fmin(white + s * (2 * py - 2 * white + s * (white - 2 * py + to)), to) / x;
}
static void weights(int matrix, double *kr, double *kb) {
    *kr = matrix == 601 ? .299 : matrix == 2020 ? .2627 : .2126;
    *kb = matrix == 601 ? .114 : matrix == 2020 ? .0593 : .0722;
}
static void exact_out(double v[3], Out space) { // light to numbers
    if (space == OUT_SRGB) turned(to_709, v);
    if (space == OUT_HLG) {
        double m = (max3(v) + .2627 * v[0] + .6780 * v[1] + .0593 * v[2]) / 2 * WHITE / HLG_PEAK, gain = WHITE / HLG_PEAK * (m > 0 ? pow(m, -1 / 6.) : 1);
        for (int k = 0; k < 3; k++) v[k] *= gain;
    }
    for (int k = 0; k < 3; k++) {
        double l = limit(space == OUT_PQ ? v[k] * WHITE / 10000 : v[k], 0, 1);
        v[k] = space == OUT_SRGB ? srgb_oetf(l) : space == OUT_PQ ? pq_oetf(l) : hlg_oetf(l);
    }
}
/// `other` is 0, or -1 or 1 for each channel: to move its number and its light by very little.
#define NUMBER 5e-5 // a twentieth of a 10 bit step
#define LIGHT 1e-6  // of the brightest channel
static void exact(const Frame *f, Range range, Out space, bool straight, const double in[4], const double other[3], double v[3]) {
    double a = in[3];
    for (int k = 0; k < 3; k++) v[k] = in[k];
    if (!f->rgb) {
        double kr, kb, top = (1 << f->depth) - 1, unit = 1 << (f->depth - 8);
        weights(f->matrix, &kr, &kb);
        double y = f->full ? v[0] : (v[0] * top / unit - 16) / 219, mid = 128 * unit / top, wide = f->full ? 1 : top / unit / 224;
        double red = y + 2 * (1 - kr) * (v[2] - mid) * wide, blue = y + 2 * (1 - kb) * (v[1] - mid) * wide;
        v[0] = red; v[1] = (y - kr * red - kb * blue) / (1 - kr - kb); v[2] = blue;
    }
    for (int k = 0; k < 3; k++) {
        if (f->premultiplied) v[k] = a > 0 ? v[k] / a : 0;
        v[k] += other[k] * NUMBER;
        v[k] = f->curve == CURVE_SRGB ? srgb_eotf(limit(v[k], -.25, 1.25)) : f->curve == CURVE_PQ ? pq_eotf(limit(v[k], 0, 1)) * 10000 / WHITE : hlg_eotf(limit(v[k], 0, 1));
    }
    double brightest = max3(v);
    for (int k = 0; k < 3; k++) v[k] += other[k] * LIGHT * brightest;
    if (f->curve == CURVE_HLG) {
        double y = f->primaries == 709 ? .2126 * v[0] + .7152 * v[1] + .0722 * v[2] : .2627 * v[0] + .6780 * v[1] + .0593 * v[2], gain = HLG_PEAK / WHITE * pow((max3(v) + y) / 2, .2);
        for (int k = 0; k < 3; k++) v[k] *= gain;
    }
    if (f->primaries != 2020) turned(f->primaries == 709 ? from_709 : f->primaries == 432 ? from_p3 : f->primaries == 525 ? from_525 : from_625, v);
    if (f->curve != CURVE_SRGB) {
        double from = (f->curve == CURVE_HLG ? HLG_PEAK : f->peak >= WHITE && f->peak <= 10000 ? f->peak : 10000) / WHITE, to = !range.hdr ? 1 : range.hlg ? HLG_PEAK / WHITE : 0;
        double gain = to > 0 && from > to ? toned(from, to, max3(v)) : 1;
        for (int k = 0; k < 3; k++) v[k] *= gain;
        if (!range.hdr) {
            turned(to_709, v);
            for (int k = 0; k < 3; k++) v[k] = srgb_eotf(pow(limit(v[k], 0, 2), 1 / 2.4));
            turned(from_709, v);
        }
    }
    for (int k = 0; k < 3; k++) v[k] *= straight && a > 0 ? 1 : a;
    exact_out(v, space);
}

static uint32_t seed = 1;
static double any(double lo, double hi) { seed ^= seed << 13; seed ^= seed >> 17; seed ^= seed << 5; return lo + (hi - lo) * seed / 4294967295.; }
/// Numbers as a file holds them: grays, colors, dark ones, the corners with 0 and 1, nearly gray. Some lie outside of what there is.
static void footage(const Frame *f, int i, double at, double v[4]) {
    double a = f->alpha ? (i % 7 == 0 ? 0 : i % 7 == 1 ? 1 / 255. : any(0, 1)) : 1, top = (1 << f->depth) - 1, unit = 1 << (f->depth - 8);
    for (int k = 0; k < 3; k++) v[k] = i % 5 == 0 ? at * 1.1 - .05 : i % 5 == 1 ? any(-.3, 1.3) : i % 5 == 2 ? any(0, 1) * any(0, .2) : i % 5 == 3 ? floor(any(0, 4.999)) / 4 : at + any(-.05, .05);
    if (!f->rgb) {
        double kr, kb;
        weights(f->matrix, &kr, &kb);
        double y = kr * v[0] + (1 - kr - kb) * v[1] + kb * v[2], u = (v[2] - y) / (2 * (1 - kb)), w = (v[0] - y) / (2 * (1 - kr));
        v[0] = f->full ? y * top : (16 + 219 * y) * unit;
        v[1] = u * (f->full ? top : 224 * unit) + 128 * unit;
        v[2] = w * (f->full ? top : 224 * unit) + 128 * unit;
        for (int k = 0; k < 3; k++) v[k] = limit(i & 1 ? round(v[k]) : v[k], 0, top) / top;
    } else if (f->premultiplied) for (int k = 0; k < 3; k++) v[k] *= a;
    v[3] = a;
}

int main(int argc, char **argv) {
    int n = argc > 1 ? atoi(argv[1]) : 1000, bad = 0;
    static const char *const names[] = { "sRGB", "PQ", "HLG" };
    static const double peaks[] = { 0, 203, 204, 300, 600, 1000, 1239, 2000, 4000, 10000 };
    float *room = zalloc((size_t)n * 11 * sizeof *room), *c[3] = { room, room + n, room + 2 * n }, *alpha = room + 3 * n, *light = room + 4 * n, *out[3] = { room + 8 * n, room + 9 * n, room + 10 * n };
    double (*in)[4] = zalloc((size_t)n * sizeof *in);
    // From a file to the output. One number may be off by a tenth of a step: of 8 bits in SDR, of 10 bits in PQ and HLG.
    for (int curve = 0; curve < 3; curve++) for (int o = 0; o < 3; o++) {
        double worst = 0, strict = 0;
        long many = 0, edge = 0;
        for (int p = 0; p < (curve == CURVE_PQ ? 10 : 1); p++) for (int form = 0; form < (curve == CURVE_PQ ? 10 : 30); form++) {
            int way = (form + p) % 6;
            Frame f = { .curve = (Curve)curve, .peak = peaks[p], .primaries = (int[]){ 709, 2020, 432, 525, 625 }[form % 5], .matrix = (int[]){ 709, 2020, 601 }[(form + p) % 3],
                .rgb = way > 2, .full = way == 1 || way > 2, .depth = (int[]){ 8, 10, 12, 8, 16, 16 }[way], .alpha = way == 2 || way > 3, .premultiplied = way == 5 };
            Range range = { o != OUT_SRGB, o == OUT_HLG };
            bool straight = form & 1;
            for (int i = 0; i < n; i++) {
                footage(&f, i, i / (n - 1.), in[i]);
                for (int k = 0; k < 4; k++) (k < 3 ? c[k] : alpha)[i] = (float)in[i][k];
            }
            to_light(&f, range, c, alpha, n, light);
            from_light(light, n, (Out)o, straight, out);
            for (int i = 0; i < n; i++) {
                double v[3], step = o ? 1023 : 255;
                exact(&f, range, (Out)o, straight, in[i], (double[3]){ 0 }, v);
                for (int k = 0; k < 3; k++) {
                    double fast = (double)out[k][i], off = fabs(fast - v[k]) * step, lo = v[k], hi = v[k];
                    many++;
                    strict = fmax(strict, off);
                    if (!(off <= .1)) {
                        // On the edge of what the output can show, one channel is what is left of larger ones that cancel each other
                        // out, and the last digits of those move it far: no float can do better. There it has to be what the
                        // formulas give for almost the same color.
                        for (int corner = 0; corner < 8; corner++) {
                            double w[3];
                            exact(&f, range, (Out)o, straight, in[i], (double[3]){ corner & 1 ? 1 : -1, corner & 2 ? 1 : -1, corner & 4 ? 1 : -1 }, w);
                            lo = fmin(lo, w[k]);
                            hi = fmax(hi, w[k]);
                        }
                        off = fmax(lo - fast, fast - hi) * step;
                        edge++;
                    }
                    if (!(off <= worst)) worst = off;
                }
            }
        }
        bool ok = worst <= .1;
        bad += !ok;
        printf("%s %-4s to %-4s off by %.3f of a step; %.4f%% of %ld numbers lie on an edge, where the most is %.2f\n", ok ? "ok " : "BAD", names[curve], names[o], worst, 100. * (double)edge / (double)many, many, strict);
    }
    // From light to the output alone, with much below what a screen can show and much above.
    for (int o = 0; o < 3; o++) {
        double worst = 0;
        for (int i = 0; i < n; i++) {
            double k = pow(10, 12. * i / (n - 1) - 10);
            for (int j = 0; j < 4; j++) light[i * 4 + j] = j == 3 ? 1 : (float)(i % 3 ? k : k * any(0, 1));
        }
        from_light(light, n, (Out)o, false, out);
        for (int i = 0; i < n; i++) {
            double v[3] = { (double)light[i * 4], (double)light[i * 4 + 1], (double)light[i * 4 + 2] };
            if (o == OUT_SRGB && i % 3 == 0) continue; // colors: above
            exact_out(v, (Out)o);
            for (int j = 0; j < 3; j++) { double off = fabs((double)out[j][i] - v[j]) * (o ? 1023 : 255); if (!(off <= worst)) worst = off; }
        }
        bool ok = worst <= .1;
        bad += !ok;
        printf("%s light to %-4s off by %.3f of a step\n", ok ? "ok " : "BAD", names[o], worst);
    }
    // Rows of any length: only what belongs to them is written, and a pixel is the same wherever it stands.
    static float row[4][100], all[4][100], px[400], some[400], back[3][100];
    Frame f = { .depth = 10, .curve = CURVE_PQ, .primaries = 2020, .matrix = 2020, .peak = 1000 };
    int wrong = 0;
    for (int k = 0; k < 4; k++) for (int i = 0; i < 100; i++) all[k][i] = k == 3 ? (float)any(.5, 1) : (float)any(.3, .7);
    memcpy(row, all, sizeof row); // to_light may write into its rows
    to_light(&f, (Range){ 0 }, (float *[3]){ row[0], row[1], row[2] }, row[3], 100, px);
    for (int from = 0; from < 9; from++) for (int m = 1; m < 90; m++) {
        for (int i = 0; i < 400; i++) some[i] = back[i % 3][i % 100] = 7;
        memcpy(row, all, sizeof row);
        to_light(&f, (Range){ 0 }, (float *[3]){ row[0] + from, row[1] + from, row[2] + from }, row[3] + from, m, some + from * 4);
        for (int i = 0; i < 400; i++) wrong += some[i] != (i / 4 >= from && i / 4 < from + m ? px[i] : 7);
        from_light(px + from * 4, m, OUT_PQ, true, (float *[3]){ back[0] + from, back[1] + from, back[2] + from });
        for (int k = 0; k < 3; k++) for (int i = 0; i < 100; i++) wrong += (back[k][i] == 7) == (i >= from && i < from + m);
    }
    bad += wrong != 0;
    printf("%s rows of any length: %d numbers wrong\n", wrong ? "BAD" : "ok ", wrong);
    return bad != 0;
}
void *zalloc(size_t bytes) { return calloc(1, bytes); }
