// The words of a clip as a PNG: a full title card, a see-through layer for words on a picture ("lower_third"), or the
// strip that carries the words under a filmed page ("band"). Laid out as bridges/title_card/render_card.js does it on
// the Mac. And photos as plain PNGs, which the Mac makes with sips.
#include "port.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

#define LEADING 1.02

static void color(const char *hex, double alpha, uint32_t fallback, uint8_t out[4]) {
    char *end;
    while (*hex == ' ' || *hex == '#') hex++;
    unsigned long v = strtoul(hex, &end, 16);
    if (end - hex != 6) v = fallback;
    for (int i = 0; i < 3; i++) out[i] = (uint8_t)(v >> (16 - 8 * i));
    out[3] = (uint8_t)lround(alpha * 255);
}

/// Words in one face and color. The rows are pieces of `body`.
typedef struct { char *body, *rows[4]; int n, weight; double wide[4], size; const char *font; uint8_t ink[4]; } Block;

static double set(Art *a, const Block *b, const char *words, double size, double x, double base) {
    Text t = { .text = words, .font = b->font, .align = "left", .size = size, .weight = b->weight, .reveal = 1, .word = -1, .box = { x, base, 0, 0 }, .scale = { 1, 1 }, .line = true };
    memcpy(t.ink, b->ink, 4);
    return draw_text(a, &t);
}
static size_t letters(const char *s) { // as JavaScript counts them
    size_t n = 0;
    for (; *s; s++) n += ((*s & 0xc0) != 0x80) + ((uint8_t)*s >= 0xf0);
    return n;
}

/// Every line count is tried and the one giving the largest type wins.
static Block layout(const char *body, const char *font, int weight, const uint8_t ink[4], double max_w, double max_h, double most) {
    Block best = { .font = font, .weight = weight };
    memcpy(best.ink, ink, 4);
    char *words = copy_str(body), **word = zalloc((strlen(body) + 1) * sizeof *word);
    int count = 0;
    for (char *c = words, *next = c; *c; c = next) {
        size_t gap = !strncmp(c, "\u00a0", 2) ? 2 : strchr(" \t\r\n\f\v", *c) ? 1 : 0;
        next = c + (gap ? gap : 1);
        if (gap) memset(c, 0, gap);
        else if (c == words || !c[-1]) word[count++] = c;
    }
    double each = (double)letters(body);
    for (int n = 1; n <= count && n <= 4; n++) {
        Block b = best;
        b.body = zalloc(strlen(body) + (size_t)count + 1);
        b.n = 0;
        char *to = b.body;
        for (int i = 0; i < count; i++) {
            if (b.n && !(b.n < n && (double)letters(b.rows[b.n - 1]) + (double)letters(word[i]) / 2 > each / n)) *to++ = ' ';
            else {
                if (b.n) to++; // keeps the 0 behind the row
                b.rows[b.n++] = to;
            }
            memcpy(to, word[i], strlen(word[i]));
            to += strlen(word[i]);
        }
        double widest = 0;
        for (int i = 0; i < b.n; i++) widest = fmax(widest, b.wide[i] = set(NULL, &b, b.rows[i], 100, 0, 0) / 100);
        b.size = fmin(most, fmin(widest > 0 ? max_w / widest : most, max_h / (b.n * LEADING)));
        if (!best.n || b.size > best.size * 1.15) { free(best.body); best = b; }
        else free(b.body);
    }
    free(words);
    free(word);
    return best;
}

/// A drop with its foot at x, y and its tip h above it.
static void droplet(Art *a, double x, double y, double h, const uint8_t ink[4]) {
    Point p[64];
    for (int i = 0; i < 64; i++) {
        double t = i / 32. * PI;
        p[i] = (Point){ x + sin(t) * pow(sin(t / 2), 1.5) * h / 2, y - (cos(t) + 1) * h / 2 };
    }
    draw_polygon(a, p, 64, ink);
}

/// Premultiplied to straight, for a file.
static void straighten(Art *a) {
    for (uint8_t *p = a->px, *end = p + (size_t)a->w * (size_t)a->h * 4; p < end; p += 4)
        for (int i = 0; i < 3 && p[3] && p[3] < 255; i++) p[i] = (uint8_t)limit((p[i] * 255. + p[3] / 2.) / p[3], 0, 255);
}

typedef struct { const Pic *p; Art *a; bool over; } Lay;
static void lay_rows(void *ctx, int from, int to) { // light to numbers; `over` what is there or in its place
    const Lay *l = ctx;
    int w = l->p->w;
    float *m = zalloc((size_t)w * 3 * sizeof *m), *c[3] = { m, m + w, m + 2 * w };
    for (int y = from; y < to; y++) {
        const float *px = l->p->px + (size_t)y * (size_t)w * 4;
        uint8_t *o = l->a->px + (size_t)y * (size_t)w * 4;
        from_light(px, w, OUT_SRGB, true, c);
        for (int x = 0; x < w; x++, o += 4) {
            uint8_t rgba[4] = { 0, 0, 0, (uint8_t)(limit(px[x * 4 + 3], 0, 1) * 255 + .5) };
            for (int i = 0; i < 3; i++) rgba[i] = (uint8_t)(limit(c[i][x], 0, 1) * 255 + .5);
            if (l->over) ink(o, rgba, 1);
            else memcpy(o, rgba, 4);
        }
    }
    free(m);
}

char *title_card(const J *cfg, const char *out) {
    int w = (int)num(get(cfg, "width"), 1920), h = (int)num(get(cfg, "height"), 1080);
    if (w < 16 || h < 16 || w > 16384 || h > 16384) return copy_str("the size is not possible");
    double narrow = w < h ? w : h;
    bool broad = w > h, card = !strcmp(str(get(cfg, "mode")), "card"), band = !strcmp(str(get(cfg, "mode")), "band"), drop_on = num(get(cfg, "droplet"), 0) != 0;
    if (band) h = 2 * (int)round(h * (broad ? .19 : w < h ? .16 : .22) / 2);
    const char *headline = str(get(cfg, "headline")), *below = str(get(cfg, "subheadline")), *image = card ? str(get(cfg, "image")) : "", *font = str(get(cfg, "font"));
    uint8_t ink_[4], dim[4], primary[4];
    color(str(get(cfg, "accent_color")), 1, 0xf4f4f8, ink_);
    color(str(get(cfg, "accent_color")), .68, 0xf4f4f8, dim);
    color(str(get(cfg, "primary_color")), 1, 0xff2e4c, primary);
    double pad = round(narrow * .08), room = w - 2 * pad, logo_w = 0, logo_h = 0;
    if (*image) {
        Frame f = { 0 };
        if (!still_read(image, w, h, &f)) return format("this picture cannot be opened: %s", image);
        double iw = f.w * (f.aspect > 0 ? f.aspect : 1), ih = f.h, fit = fmin(w * (broad ? .5 : .74) / iw, h * .42 / ih);
        logo_w = iw * fit;
        logo_h = ih * fit;
        free((void *)f.plane[0]);
    }
    // In a wide strip the name stands on the left and what it is on the right, on one line.
    bool row = band && broad && *headline && *below;
    Block head = { 0 }, sub = { 0 };
    if (*headline && !*image) head = layout(headline, font, 700, ink_, row ? room * .6 : room, h * (band ? .62 : .5), narrow * (card ? .15 : .085));
    double sub_size = narrow * (card ? .042 : .036), drop = drop_on ? sub_size * .82 : 0;
    if (*below) sub = layout(below, font, 500, dim, (row ? room * .36 : room) - drop, h * (band ? .5 : .2), sub_size);
    double gap = (*image || head.n) && sub.n ? narrow * (*image ? .05 : card ? .03 : .008) : 0;
    double tall = logo_h + (head.size * head.n + sub.size * sub.n) * LEADING + gap;

    Art a = { w, h, zalloc((size_t)w * (size_t)h * 4) };
    if (card) {
        uint8_t bg[4];
        color(str(get(cfg, "bg_color")), 1, 0x0b0b10, bg);
        for (size_t i = 0; i < (size_t)w * (size_t)h; i++) memcpy(a.px + i * 4, bg, 4);
    } else if (!band) { // shade that keeps the words readable on a bright picture
        double high = fmin(h, tall + pad * 3.2);
        for (int y = 0; y < h; y++) {
            double t = (h - y - .5) / high;
            if (t < 1) for (int x = 0; x < w; x++) a.px[((size_t)y * (size_t)w + (size_t)x) * 4 + 3] = (uint8_t)(.72 * (1 - t) * 255 + .5);
        }
    }
    // From the top line down; type sits on its baseline, which is .24 of its size above the foot of its box. y runs up.
    double y = band ? (h + (row ? head.size * head.n * LEADING : tall)) / 2 : card ? (h + tall) / 2 : pad + tall;
    if (*image) {
        y -= logo_h;
        Buf b = { 0 };
        puts_(&b, "[{\"type\":\"image\",\"fit\":\"stretch\",\"path\":");
        put_json(&b, image);
        putf(&b, ",\"width\":%.9f,\"height\":%.9f,\"y\":%.9f}]", logo_w / w * 100, logo_h / h * 100, (h - y - logo_h / 2) / h * 100);
        Doc d;
        if (doc_read(&d, (const uint8_t *)b.p, b.n)) {
            Pic p = composite(NULL, w, h, NULL, d.root, 0, 0, true, (Range){ 0 }, NULL, (Exposure){ 0 });
            parallel(h, 16, lay_rows, &(Lay){ &p, &a, true });
            pic_free(&p);
            doc_free(&d);
        }
        free(b.p);
    }
    for (int i = 0; i < 2; i++) {
        Block *b = i ? &sub : &head;
        // Both end on the same baseline.
        if (row && i) y += gap + head.size * .24 - sub.size * .24 + sub.size * sub.n * LEADING;
        for (int j = 0; j < b->n; j++) {
            y -= b->size * LEADING;
            double tail = i && j == b->n - 1 ? drop : 0, wide = b->wide[j] * b->size;
            double x = card ? (w - wide - tail) / 2 : row && i ? w - pad - wide - tail : pad, base = h - (y + b->size * .24);
            set(&a, b, b->rows[j], b->size, x, base);
            if (tail > 0) droplet(&a, x + wide + tail * .68, base + b->size * .02, tail, primary);
        }
        if (!i) y -= gap;
        free(b->body);
    }
    straighten(&a);
    char *error = png_save(out, w, h, a.px) ? NULL : format("%s cannot be written", out);
    free(a.px);
    return error;
}

/// Without an answer all went well.
char *photo_png(const char *path, const char *out, double most) {
    Frame f = { 0 };
    if (!still_read(path, 0, 0, &f)) return format("The picture %s cannot be read.", path);
    double iw = f.w * (f.aspect > 0 ? f.aspect : 1), k = most > 0 && fmax(iw, f.h) > most ? most / fmax(iw, f.h) : 1;
    int w = (int)fmax(1, round(iw * k)), h = (int)fmax(1, round(f.h * k));
    Pic p = composite(&f, w, h, NULL, NULL, 0, 0, true, (Range){ 0 }, NULL, (Exposure){ 0 });
    Art a = { w, h, zalloc((size_t)w * (size_t)h * 4) };
    parallel(h, 16, lay_rows, &(Lay){ &p, &a, false });
    char *error = png_save(out, w, h, a.px) ? NULL : format("%s cannot be written", out);
    free(a.px);
    pic_free(&p);
    free((void *)f.plane[0]);
    return error;
}
