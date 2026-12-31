// Reading of videos and pictures. The ffmpeg program decodes; what comes through the pipe are the numbers as stored in
// the file, so colors are only touched in color.c. The clock of a clip is the one of native/crimson_render.m.
#include "port.h"
#include "../crimson_blood.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

// ---- What is in a file ----------------------------------------------------------------------

static bool one_of(const char *s, const char *list) { // list: "a b c"
    size_t n = strlen(s);
    for (const char *p = list; n && (p = strstr(p, s)); p += n) if ((p == list || p[-1] == ' ') && (!p[n] || p[n] == ' ')) return true;
    return false;
}
static double ratio(const char *s, char mark) { // "30000/1001", "4:3"; 0 when it is none
    char *end;
    double a = strtod(s, &end), b = *end == mark ? strtod(end + 1, NULL) : 0;
    return a > 0 && b > 0 ? a / b : 0;
}
static double text_num(const J *d, const char *key) { // ffprobe writes times as text
    const J *v = get(d, key);
    return v && v->type == J_STR ? strtod(v->str, NULL) : num(v, 0);
}
static size_t plane_width(const Media *m, int plane) { return (size_t)(plane == 1 || plane == 2 ? (m->w + (1 << m->hs) - 1) >> m->hs : m->w); }
static size_t plane_height(const Media *m, int plane) { return (size_t)(plane == 1 || plane == 2 ? (m->h + (1 << m->vs) - 1) >> m->vs : m->h); }

/// Chooses what to ask ffmpeg for: planar YCbCr as it is, everything else as RGBA.
static void choose_format(const char *pix, Media *m) {
    char kind[4] = { 0 }, a[2] = { 0 };
    int depth = 8, used = 0;
    const char *p = pix;
    m->rgb = false;
    if (!strcmp(pix, "nv12") || !strcmp(pix, "nv21")) p = "yuv420p";
    else if (!strcmp(pix, "p010le")) p = "yuv420p10le";
    else if (!strcmp(pix, "p210le")) p = "yuv422p10le";
    if (sscanf(p, "yuv%1[aj]%3[0-9]p%n", a, kind, &used) < 2 || !used) used = 0, a[0] = 0;
    if (!used && (sscanf(p, "yuv%3[0-9]p%n", kind, &used) < 1 || !used)) used = 0;
    if (used) {
        static const struct { const char *name; int hs, vs; } shapes[] = { { "420", 1, 1 }, { "422", 1, 0 }, { "444", 0, 0 }, { "440", 0, 1 }, { "411", 2, 0 }, { "410", 2, 2 } };
        if (p[used]) depth = atoi(p + used);
        for (size_t i = 0; i < sizeof shapes / sizeof *shapes; i++) if (!strcmp(kind, shapes[i].name) && depth >= 8 && depth <= 16) {
            m->hs = shapes[i].hs;
            m->vs = shapes[i].vs;
            m->depth = depth;
            m->alpha = a[0] == 'a';
            if (a[0] == 'j') m->full = true;
            if (depth == 8) snprintf(m->pix, sizeof m->pix, "yuv%s%sp", a, kind);
            else snprintf(m->pix, sizeof m->pix, "yuv%s%sp%dle", a, kind, depth);
            size_t n = 0;
            for (int k = 0; k < (m->alpha ? 4 : 3); k++) n += plane_width(m, k) * plane_height(m, k);
            m->bytes = n * (depth > 8 ? 2 : 1);
            return;
        }
    }
    static const char *const deep[] = { "48", "64", "f32", "f16", "9", "10", "12", "14", "16" };
    m->rgb = m->full = true;
    m->hs = m->vs = 0;
    m->depth = 8;
    for (size_t i = 0; i < sizeof deep / sizeof *deep; i++) if (strstr(pix, deep[i])) m->depth = 16;
    m->alpha = false;
    static const char *const clear[] = { "rgba", "bgra", "argb", "abgr", "gbrap", "ya", "ayuv", "vuya", "pal8" };
    for (size_t i = 0; i < sizeof clear / sizeof *clear; i++) if (strstr(pix, clear[i])) m->alpha = true;
    strcpy(m->pix, m->depth == 8 ? "rgba" : "rgba64le");
    m->bytes = (size_t)m->w * (size_t)m->h * (m->depth == 8 ? 4 : 8);
}

static double measure(const J *d, const char *key) { const char *s = str(get(d, key)); return strchr(s, '/') ? ratio(s, '/') : strtod(s, NULL); }
/// The brightest light of a PQ picture: MaxCLL, else the peak of the screen it was made on.
static double brightest(const J *side, Media *m) {
    double screen = 0;
    for (const J *s = side ? side->child : NULL; s; s = s->next) {
        if (get(s, "max_content")) {
            m->level[0] = (int)num(get(s, "max_content"), 0);
            m->level[1] = (int)num(get(s, "max_average"), 0);
        }
        if (!get(s, "max_luminance")) continue;
        screen = measure(s, "max_luminance");
#define XY(c) (int)lround(measure(s, c "_x") * 50000), (int)lround(measure(s, c "_y") * 50000)
        if (get(s, "white_point_x")) snprintf(m->screen, sizeof m->screen, "G(%d,%d)B(%d,%d)R(%d,%d)WP(%d,%d)L(%.0f,%.0f)", XY("green"), XY("blue"), XY("red"), XY("white_point"), screen * 10000, measure(s, "min_luminance") * 10000);
#undef XY
    }
    return m->level[0] >= 203 && m->level[0] <= 10000 ? m->level[0] : screen >= 203 && screen <= 10000 ? screen : 0;
}

/// Footage with more pixels than that keeps the processor busy, so the player asks the graphics card for it. With less, the
/// card would save little, and it makes every start longer. Only what each ffmpeg from 4.4 on offers to every card is here:
/// anything else it decodes without the card and does not say so. AV1 is missing because the processor is quick at it.
static const struct { const char *codec; int depth, pixels; } heavy[] = {
    { "hevc", 8, 1280 * 720 }, { "hevc", 10, 1280 * 720 }, { "h264", 8, 1920 * 1200 }, { "vp9", 8, 1920 * 1200 }, { "vp9", 10, 1920 * 1200 } };
enum { HEAVY = sizeof heavy / sizeof *heavy };

static bool probe(const char *path, Media *out) {
    *out = (Media){ .aspect = 1, .matrix = 709, .primaries = 709 };
    const char *argv[] = { tool("ffprobe"), "-v", "error", "-of", "json", "-show_streams", "-show_format", path, NULL };
    size_t len;
    char *json = run_text(argv, &len);
    Doc doc;
    if (!json) return false;
    bool ok = doc_read(&doc, (uint8_t *)json, len);
    free(json);
    if (!ok) return false;
    const J *format = get(doc.root, "format"), *list = get(doc.root, "streams"), *v = NULL;
    for (const J *s = list ? list->child : NULL; s; s = s->next) {
        if (!strcmp(str(get(s, "codec_type")), "audio")) out->audio = true;
        if (!v && !strcmp(str(get(s, "codec_type")), "video") && num(get(get(s, "disposition"), "attached_pic"), 0) == 0) v = s;
    }
    const char *container = str(get(format, "format_name")), *brand = str(get(get(format, "tags"), "major_brand"));
    out->duration = text_num(v, "duration");
    if (out->duration <= 0) out->duration = text_num(format, "duration");
    out->file_start = text_num(format, "start_time");
    // The clock of a QuickTime file begins at 0, even when its first picture comes later.
    out->start = strstr(container, "mov") ? 0 : out->file_start;
    if (v) {
        out->video = true;
        out->w = (int)num(get(v, "width"), 0);
        out->h = (int)num(get(v, "height"), 0);
        out->fps = ratio(str(get(v, "avg_frame_rate")), '/');
        if (!(out->fps > 0)) out->fps = ratio(str(get(v, "r_frame_rate")), '/');
        if (!(out->fps > 0)) out->fps = 30;
        double aspect = ratio(str(get(v, "sample_aspect_ratio")), ':');
        if (aspect > 0) out->aspect = aspect;
        const J *side = get(v, "side_data_list");
        double turn = text_num(get(v, "tags"), "rotate");
        for (const J *s = side ? side->child : NULL; s; s = s->next) if (get(s, "rotation")) turn = num(get(s, "rotation"), 0);
        out->rotate = (int)lround(turn);
        if (((out->rotate % 180) + 180) % 180 == 90) { // ffmpeg turns it
            int w = out->w;
            out->w = out->h;
            out->h = w;
            out->aspect = 1 / out->aspect;
        }
        size_t n = strlen(container);
        out->still = (n > 5 && !strcmp(container + n - 5, "_pipe")) || one_of(container, "image2 gif apng") || one_of(brand, "heic heix heim mif1 msf1 avif avis");
        out->full = !strcmp(str(get(v, "color_range")), "pc");
        const char *space = str(get(v, "color_space")), *gamut = str(get(v, "color_primaries")), *curve = str(get(v, "color_transfer"));
        const char *codec = str(get(v, "codec_name"));
        out->matrix = !strncmp(space, "bt2020", 6) ? 2020 : !strcmp(space, "smpte170m") ? 601 : !*space || !strcmp(space, "unknown") ? 0 : 709;
        out->primaries = !strcmp(gamut, "bt2020") ? 2020 : one_of(gamut, "smpte432 smpte431") ? 432 : one_of(gamut, "smpte170m smpte240m") ? 525 : !strcmp(gamut, "bt470bg") ? 625 : !*gamut || !strcmp(gamut, "unknown") ? 0 : 709;
        out->curve = !strcmp(curve, "smpte2084") ? CURVE_PQ : !strcmp(curve, "arib-std-b67") ? CURVE_HLG : CURVE_SRGB;
        if (out->still || !strcmp(codec, "mjpeg")) {
            if (out->matrix != 2020) out->matrix = 601;
            if (!out->primaries) out->primaries = 709;
        } else { // what QuickTime takes for granted when a file does not say it all
            bool small = out->w <= 704 && out->h <= 576;
            if (!strcmp(codec, "prores") && (!out->matrix || !out->primaries || !*curve || !strcmp(curve, "unknown"))) out->matrix = out->primaries = 0;
            if (!out->matrix) out->matrix = out->primaries ? out->primaries == 525 ? 601 : 709 : small ? 601 : 709;
            if (!out->primaries) out->primaries = out->matrix == 601 ? 525 : 709;
        }
        choose_format(str(get(v, "pix_fmt")), out);
        out->h264 = !strcmp(codec, "h264");
        for (int i = 0; i < HEAVY; i++) if (!strcmp(codec, heavy[i].codec) && out->depth == heavy[i].depth && out->hs && out->vs && !out->alpha && (double)out->w * out->h > heavy[i].pixels) out->heavy = i + 1;
        if (out->curve == CURVE_PQ && !(out->peak = brightest(side, out))) { // perhaps in the stream itself
            const char *first[] = { tool("ffprobe"), "-v", "error", "-of", "json", "-select_streams", "V:0", "-read_intervals", "%+#1", "-show_frames", path, NULL };
            Doc more;
            json = run_text(first, &len);
            if (json && doc_read(&more, (uint8_t *)json, len)) {
                const J *frames = get(more.root, "frames");
                if (frames && frames->child) out->peak = brightest(get(frames->child, "side_data_list"), out);
                doc_free(&more);
            }
            free(json);
        }
        if (out->w < 1 || out->h < 1 || out->w > 32768 || out->h > 32768) out->video = false;
    }
    doc_free(&doc);
    return out->video || out->audio;
}
static Lock *known_lock;
static void known_ready(void) { known_lock = lock_new(); }
/// Asking takes a while, so the answers are kept as long as the files stay as they are.
bool media_probe(const char *path, Media *out) {
    static struct { char *path; FileInfo info; Media m; } known[128];
    static atomic_int state;
    static int next;
    enum { MANY = sizeof known / sizeof *known };
    once(&state, known_ready);
    FileInfo info = { 0 };
    if (!file_info(path, &info)) return probe(path, out);
    lock(known_lock);
    for (int i = 0; i < MANY && known[i].path; i++) if (!strcmp(known[i].path, path) && known[i].info.size == info.size && known[i].info.mtime_ms == info.mtime_ms) {
        *out = known[i].m;
        unlock(known_lock);
        return true;
    }
    unlock(known_lock);
    if (!probe(path, out)) return false;
    lock(known_lock);
    free(known[next].path);
    known[next].path = copy_str(path);
    known[next].info = info;
    known[next].m = *out;
    next = (next + 1) % MANY;
    unlock(known_lock);
    return true;
}

Media media_sized(const Media *m, int w, int h) {
    Media s = *m;
    s.aspect = m->aspect * m->w / m->h * h / w;
    s.w = w;
    s.h = h;
    choose_format(m->pix, &s);
    return s;
}
void frame_layout(const Media *m, const uint8_t *data, Frame *f) {
    *f = (Frame){ .w = m->w, .h = m->h, .rgb = m->rgb, .alpha = m->alpha, .full = m->full, .depth = m->depth, .hs = m->hs, .vs = m->vs,
        .matrix = m->matrix, .primaries = m->primaries, .curve = m->curve, .peak = m->peak, .aspect = m->aspect };
    size_t unit = m->depth > 8 ? 2 : 1;
    if (m->rgb) {
        f->plane[0] = data;
        f->stride[0] = (int)((size_t)m->w * 4 * unit);
        return;
    }
    for (int k = 0; k < (m->alpha ? 4 : 3); k++) {
        f->plane[k] = data;
        f->stride[k] = (int)(plane_width(m, k) * unit);
        data += plane_width(m, k) * plane_height(m, k) * unit;
    }
}

// ---- Pictures -------------------------------------------------------------------------------

typedef struct { const uint8_t *p; size_t n; bool big; } Tiff;
static uint32_t read_int(const Tiff *t, size_t at, int bytes) {
    uint32_t v = 0;
    if (at + (size_t)bytes > t->n) return 0;
    for (int i = 0; i < bytes; i++) v |= (uint32_t)t->p[at + (size_t)i] << 8 * (t->big ? bytes - 1 - i : i);
    return v;
}
/// How the camera was held, 1 to 8 as in EXIF.
static int orientation(const uint8_t *p, size_t n, bool heif) {
    if (heif) { // its own words count there: quarter turns to the left
        static const int turns[] = { 1, 8, 3, 6 };
        for (size_t i = 4; i + 5 < n; i++) if (!memcmp(p + i, "irot", 4)) return turns[p[i + 4] & 3];
        return 1;
    }
    size_t at = n;
    if (n > 8 && (!memcmp(p, "II*\0", 4) || !memcmp(p, "MM\0*", 4))) at = 0;
    for (size_t i = 0; at == n && i + 14 < n; i++) {
        if (!memcmp(p + i, "Exif\0\0", 6)) at = i + 6;                           // JPEG, HEIF
        else if (!memcmp(p + i, "eXIf", 4)) at = i + 4;                           // PNG
        else if (!memcmp(p + i, "EXIF", 4)) at = i + (memcmp(p + i + 8, "Exif", 4) ? 8 : 14); // WebP
    }
    if (at + 8 > n) return 1;
    Tiff t = { p + at, n - at, p[at] == 'M' };
    size_t dir = read_int(&t, 4, 4);
    for (uint32_t i = 0, count = read_int(&t, dir, 2); i < count && i < 256; i++) {
        size_t entry = dir + 2 + i * 12;
        if (read_int(&t, entry, 2) != 0x0112) continue;
        uint32_t v = read_int(&t, entry + 8, 2);
        return v >= 1 && v <= 8 ? (int)v : 1;
    }
    return 1;
}
static bool mentions(const uint8_t *p, size_t n, const char *words) { // also in UTF-16, as color profiles write it
    size_t len = strlen(words);
    for (size_t i = 0; i + len * 2 < n; i++) {
        if (p[i] != (uint8_t)words[0]) continue;
        size_t a = 0, b = 0;
        while (a < len && p[i + a] == (uint8_t)words[a]) a++;
        while (b < len && p[i + b * 2] == (uint8_t)words[b] && (b + 1 == len || !p[i + b * 2 + 1])) b++;
        if (a == len || b == len) return true;
    }
    return false;
}

static void upright(Frame *f, int turn) {
    if (turn <= 1) return;
    bool lie = turn > 4;
    size_t unit = (f->rgb ? 4 : 1) * (f->depth > 8 ? 2 : 1), all = 0;
    int planes = f->rgb ? 1 : 3, w[3], h[3];
    for (int k = 0; k < planes; k++) {
        w[k] = k ? (f->w + (1 << f->hs) - 1) >> f->hs : f->w;
        h[k] = k ? (f->h + (1 << f->vs) - 1) >> f->vs : f->h;
        all += (size_t)w[k] * (size_t)h[k] * unit;
    }
    uint8_t *made = zalloc(all), *out = made;
    const uint8_t *old = f->plane[0];
    for (int k = 0; k < planes; k++) {
        const uint8_t *in = f->plane[k];
        int dw = lie ? h[k] : w[k], dh = lie ? w[k] : h[k];
        f->plane[k] = out;
        f->stride[k] = (int)((size_t)dw * unit);
        for (int y = 0; y < dh; y++) for (int x = 0; x < dw; x++, out += unit) {
            int u = lie ? y : x, v = lie ? x : y; // where it comes from
            if (turn == 2 || turn == 3 || turn == 7 || turn == 8) u = w[k] - 1 - u;
            if (turn == 3 || turn == 4 || turn == 6 || turn == 7) v = h[k] - 1 - v;
            memcpy(out, in + ((size_t)v * (size_t)w[k] + (size_t)u) * unit, unit);
        }
    }
    free((void *)old);
    if (!lie) return;
    int t = f->w; f->w = f->h; f->h = t;
    t = f->hs; f->hs = f->vs; f->vs = t;
}
static void premultiply(Frame *f) {
    for (int y = 0; y < f->h; y++) {
        uint8_t *row = (uint8_t *)f->plane[0] + (ptrdiff_t)y * f->stride[0];
        if (f->depth == 8) for (uint8_t *p = row, *end = p + f->w * 4; p < end; p += 4) for (int k = 0; k < 3; k++) p[k] = (uint8_t)((p[k] * p[3] + 127) / 255);
        else for (uint16_t *p = (uint16_t *)row, *end = p + f->w * 4; p < end; p += 4) for (int k = 0; k < 3; k++) p[k] = (uint16_t)(((uint32_t)p[k] * p[3] + 32767) / 65535);
    }
    f->premultiplied = true;
}

/// Runs a program that prints exactly `bytes`; NULL when it does not.
static uint8_t *exactly(const char *const *argv, size_t bytes) {
    Proc *p = run(argv, P_OUT);
    if (!p) return NULL;
    uint8_t *data = zalloc(bytes);
    bool ok = proc_read(p, data, bytes) == bytes;
    if (!ok) proc_kill(p);
    if (proc_end(p) == 0 && ok) return data;
    free(data);
    return NULL;
}
static bool png_read(const char *path, Frame *out) { // one made here
    Media m;
    if (!media_probe(path, &m) || !m.video) return false;
    const char *argv[] = { tool("ffmpeg"), "-nostdin", "-v", "error", "-i", path, "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgba", "-", NULL };
    uint8_t *px = exactly(argv, (size_t)m.w * (size_t)m.h * 4);
    if (px) *out = (Frame){ .w = m.w, .h = m.h, .stride = { m.w * 4 }, .plane = { px }, .rgb = true, .alpha = true, .full = true, .depth = 8, .primaries = 709, .aspect = 1 };
    return px != NULL;
}
static char *scratch(const char *end) { // a new name in the cache folder
    static atomic_int count;
    char *dir = cache_dir(), *path = format("%s/%lld-%d%s", dir, (long long)(now_ms() * 1000), atomic_fetch_add(&count, 1), end);
    make_dirs(dir);
    free(dir);
    return path;
}

static double svg_length(const char *head, const char *name) { // in pixels; 0 for none or a share
    size_t n = strlen(name);
    for (const char *p = head; (p = strstr(p, name)); p += n) {
        if (p == head || !strchr(" \t\r\n", p[-1])) continue;
        const char *q = p + n + strspn(p + n, " \t\r\n");
        if (*q++ != '=') continue;
        q += strspn(q, " \t\r\n\"'");
        char *end;
        double v = strtod(q, &end);
        static const struct { const char *unit; double px; } units[] = { { "pt", 4. / 3 }, { "pc", 16 }, { "in", 96 }, { "cm", 96 / 2.54 }, { "mm", 96 / 25.4 }, { "em", 16 }, { "%", 0 } };
        for (size_t i = 0; i < sizeof units / sizeof *units; i++) if (!strncmp(end, units[i].unit, strlen(units[i].unit))) v *= units[i].px;
        return v > 0 ? v : 0;
    }
    return 0;
}
/// Drawings are made at the size they are shown, by ffmpeg if it can, else by librsvg's program or a browser.
static bool svg_read(const char *path, double w, double h, Frame *out) {
    FileInfo info;
    FILE *f = file_info(path, &info) ? file_open(path, "rb") : NULL;
    if (!f) return false;
    char *text = zalloc(65536);
    fread(text, 1, 65535, f);
    fclose(f);
    char *head = strstr(text, "<svg"), *end = head ? strchr(head, '>') : NULL;
    double sw = 0, sh = 0;
    if (end) {
        *end = 0;
        sw = svg_length(head, "width");
        sh = svg_length(head, "height");
        const char *box = strstr(head, "viewBox");
        double b[4] = { 0 };
        if (box && (box = strpbrk(box, "\"'")) && (sscanf(box + 1, "%lf %lf %lf %lf", b, b + 1, b + 2, b + 3) == 4 || sscanf(box + 1, "%lf , %lf , %lf , %lf", b, b + 1, b + 2, b + 3) == 4) && b[2] > 0 && b[3] > 0) {
            if (!sw && !sh) { sw = b[2]; sh = b[3]; }
            else if (!sw) sw = sh * b[2] / b[3];
            else if (!sh) sh = sw * b[3] / b[2];
        }
        if (!sw) sw = 300;
        if (!sh) sh = 150;
    }
    free(text);
    if (!end) return false;
    double scale = fmin(4096 / fmax(sw, sh), fmax(w / sw, h / sh));
    int pw = (int)ceil(sw * scale), ph = (int)ceil(sh * scale);
    if (pw < 1 || ph < 1) return false;
    char *wide_ = format("%d", pw), *high = format("%d", ph), *picture = scratch(".png");
    const char *argv[] = { tool("ffmpeg"), "-nostdin", "-v", "error", "-width", wide_, "-height", high, "-keep_ar", "0", "-i", path, "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgba", "-", NULL };
    uint8_t *px = exactly(argv, (size_t)pw * (size_t)ph * 4);
    if (px) *out = (Frame){ .w = pw, .h = ph, .stride = { pw * 4 }, .plane = { px }, .rgb = true, .alpha = true, .full = true, .depth = 8, .primaries = 709, .aspect = 1 };
    bool ok = px != NULL;
    if (!ok) {
        const char *rsvg[] = { "rsvg-convert", "-w", wide_, "-h", high, "-o", picture, path, NULL };
        Proc *p = run(rsvg, 0);
        ok = p && proc_end(p) == 0 && png_read(picture, out);
    }
    if (!ok) {
        char *page = scratch(".html"), *url = file_url(path), *here = file_url(page);
        FILE *html = file_open(page, "wb");
        if (html) {
            fprintf(html, "<!doctype html><meta charset=utf-8><style>html,body{margin:0;background:transparent;overflow:hidden}img{display:block;width:%dpx;height:%dpx}</style><img src=\"%s\">", pw, ph, url);
            fclose(html);
            ok = browser_picture(here, picture, pw, ph) && png_read(picture, out) && out->w >= pw && out->h >= ph;
            out->w = pw; // the window can be larger than the drawing
            out->h = ph;
        }
        remove_file(page);
        free(page);
        free(url);
        free(here);
    }
    remove_file(picture);
    free(picture);
    free(wide_);
    free(high);
    return ok;
}

/// Phones store photos in tiles; ffmpeg can tell how they lie from version 7.1 on.
static uint8_t *tiles(const char *path, Media *m) {
    const char *ask[] = { tool("ffprobe"), "-v", "error", "-of", "json", "-show_stream_groups", path, NULL };
    size_t len;
    char *json = run_text(ask, &len);
    Doc d = { 0 };
    uint8_t *px = NULL;
    const J *grid = NULL;
    if (json && doc_read(&d, (uint8_t *)json, len)) {
        const J *list = get(d.root, "stream_groups");
        for (const J *g = list ? list->child : NULL; g && !grid; g = g->next) if (!strcmp(str(get(g, "type")), "Tile Grid") && get(g, "components")) grid = get(g, "components")->child;
    }
    const J *parts = get(grid, "subcomponents");
    if (parts && parts->child) {
        Buf from = { 0 }, at = { 0 };
        int n = 0;
        for (const J *t = parts->child; t; t = t->next, n++) {
            putf(&from, "[0:%d]", (int)num(get(t, "stream_index"), 0));
            putf(&at, "%s%d_%d", n ? "|" : "", (int)num(get(t, "tile_horizontal_offset"), 0), (int)num(get(t, "tile_vertical_offset"), 0));
        }
        if (n > 1) putf(&from, "xstack=inputs=%d:layout=%s,", n, at.p);
        m->w = (int)num(get(grid, "width"), 0);
        m->h = (int)num(get(grid, "height"), 0);
        putf(&from, "crop=%d:%d:%d:%d[o]", m->w, m->h, (int)num(get(grid, "horizontal_offset"), 0), (int)num(get(grid, "vertical_offset"), 0));
        char *pix = copy_str(m->pix);
        choose_format(pix, m);
        const char *argv[] = { tool("ffmpeg"), "-nostdin", "-v", "error", "-i", path, "-filter_complex", from.p, "-map", "[o]", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", pix, "-", NULL };
        if (m->w > 0 && m->h > 0) px = exactly(argv, m->bytes);
        free(pix);
        free(from.p);
        free(at.p);
    }
    if (d.root) doc_free(&d);
    free(json);
    return px;
}

bool still_read(const char *path, double w, double h, Frame *out) {
    size_t n = strlen(path);
    if (n > 4 && (!strcmp(path + n - 4, ".svg") || !strcmp(path + n - 4, ".SVG"))) {
        if (!svg_read(path, w, h, out)) return false;
        premultiply(out);
        return true;
    }
    Media m;
    if (!media_probe(path, &m) || !m.video || !m.still) return false;
    FILE *f = file_open(path, "rb");
    if (!f) return false;
    uint8_t *head = zalloc(1 << 18);
    size_t got = fread(head, 1, 1 << 18, f);
    fclose(f);
    bool heif = got > 12 && !memcmp(head + 4, "ftyp", 4), p3 = mentions(head, got, "Display P3") || mentions(head, got, "P3 D65");
    int turn = orientation(head, got, heif);
    free(head);
    if (((m.rotate % 180) + 180) % 180 == 90) { int t = m.w; m.w = m.h; m.h = t; } // turned here instead
    uint8_t *px = heif ? tiles(path, &m) : NULL;
#ifndef _WIN32
    if (!px && heif && m.w == 512 && m.h == 512) { // one tile of many, to an older ffmpeg
        char *png = scratch(".png");
        const char *const makers[][4] = { { "heif-dec", path, png, NULL }, { "heif-convert", path, png, NULL }, { "magick", path, png, NULL }, { "convert", path, png, NULL } };
        bool ok = false;
        for (size_t i = 0; i < sizeof makers / sizeof *makers && !ok; i++) {
            Proc *p = run(makers[i], 0);
            ok = p && proc_end(p) == 0 && png_read(png, out);
        }
        remove_file(png);
        free(png);
        if (ok) {
            if (p3) out->primaries = 432;
            premultiply(out);
            return true;
        }
    }
#endif
    if (m.alpha && !m.rgb) choose_format(m.depth > 8 ? "rgba64" : "rgba", &m); // to be multiplied
    const char *argv[] = { tool("ffmpeg"), "-nostdin", "-v", "error", "-noautorotate", "-i", path, "-map", "0:V:0", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", m.pix, "-", NULL };
    if (!px) px = exactly(argv, m.bytes);
    if (!px) return false;
    frame_layout(&m, px, out);
    out->aspect = 1;
    if (p3) out->primaries = 432;
    out->light = m.rgb && m.depth == 8;
    if (m.rgb) premultiply(out);
    upright(out, turn);
    return true;
}

// ---- Videos ---------------------------------------------------------------------------------

typedef struct { uint8_t *data; double t; } Held;
/// Reading on is quicker than starting anew at a place up to that many seconds ahead: the picture there builds on
/// earlier ones, up to ten seconds back.
static const double AHEAD = 3, AHEAD_CARD = .7; // the second one where the pictures in between stay on the card, see stays()
/// A picture is shown that much before its time: Matroska and WebM keep whole milliseconds, and QuickTime often 600ths of
/// a second. A third of the pictures of such a film came a frame late, and the ones after them not at all.
static const double EARLY = .001;
/// Ways to reach a graphics card, by ffmpeg's names. The player tries them from the first one on, and the processor comes
/// after the last. ffmpeg's own `auto` looks for every kind of card at each start, and wakes a second one for nothing.
static const char *cards[] = {
#ifdef _WIN32
    "d3d11va", "cuda", NULL
#else
    "vaapi", "cuda", NULL
#endif
};
enum { NO_CARD = sizeof cards / sizeof *cards - 1 };
/// The first one to try, for each Media.heavy. What has failed is not tried again as long as Crimson runs.
static atomic_int first_card[HEAVY + 1] = { NO_CARD };
static atomic_bool card_works; // one of them has given a picture
typedef struct Film {
    const J *layer; // identity within the current picture only
    Reader *reader;
    struct Film *next;
} Film;

struct Reader {
    Film *films;
    int most;           // no side of a picture is longer than that; 0 leaves them as they are
    char *path;
    FileInfo info;
    Media m, s;         // the file, and what ffmpeg hands out of it
    Frame frame;        // the picture handed out
    uint8_t *still;     // of a photo
    Proc *p;
    int card;           // which of `cards` decodes
    double from;        // where another ffmpeg has to go on
    bool stuck;         // this one does not answer
    const atomic_bool *quit; // see reader_quits
    bool gives_up;      // it was set while this reader was at work, and may no longer be
    Buf log;            // what ffmpeg says, up to `read` already used
    size_t read;
    Held held[WINDOW];  // pictures at or before the playhead, oldest first
    int count, room;
    Held next;
    bool ready;         // `next` is one
    char *error;
};

Reader *reader_new(int most) {
    Reader *r = zalloc(sizeof *r);
    r->most = most;
    return r;
}
void reader_quits(Reader *r, const atomic_bool *quit) { r->quit = quit; }
static bool quits(Reader *r) { return r->gives_up = r->gives_up || (r->quit && atomic_load(r->quit)); }
const char *reader_error(Reader *r) {
    if (r->error) return r->error;
    for (Film *f = r->films; f; f = f->next) if (f->reader->error) return f->reader->error;
    return NULL;
}

const Frame *reader_layer(Reader *r, const J *layer, const char *path, double seconds) {
    if (!r || !*path) return NULL;
    Film **at = &r->films;
    while (*at && (*at)->layer && (*at)->layer != layer) at = &(*at)->next;
    if (!*at) {
        *at = zalloc(sizeof **at);
        (*at)->reader = reader_new(r->most);
    }
    (*at)->layer = layer;
    return reader_frame((*at)->reader, path, seconds, 0);
}

void reader_finish_layers(Reader *r) {
    Film **at = &r->films;
    while (*at) {
        Film *f = *at;
        if (f->layer) {
            f->layer = NULL;
            at = &f->next;
        } else {
            *at = f->next;
            reader_free(f->reader);
            free(f);
        }
    }
}
bool reader_size(const Reader *r, int *w, int *h) {
    if (!r->path || r->error) return false;
    *w = (int)lround((r->still ? r->frame.w : r->m.w) * (r->m.aspect > 1 ? r->m.aspect : 1));
    *h = (int)lround((r->still ? r->frame.h : r->m.h) / (r->m.aspect < 1 ? r->m.aspect : 1));
    return true;
}
static void bury(void *p) { proc_end(p); }
/// Ends ffmpeg. True when it had ended by itself, and all was well.
static bool hang_up(Reader *r) {
    Proc *p = r->p;
    r->p = NULL;
    r->log.n = r->read = 0;
    if (r->log.p) *r->log.p = 0;
    if (!p) return false;
    proc_kill(p);
    if (!r->stuck) return proc_end(p) == 0;
    spawn_thread(bury, p); // a program that hangs in a driver may take long to die
    return false;
}
static void stop(Reader *r) {
    hang_up(r);
    r->count = 0;
    r->ready = false;
}
static void forget(Reader *r) {
    stop(r);
    for (int i = 0; i < WINDOW; i++) free(r->held[i].data);
    memset(r->held, 0, sizeof r->held);
    free(r->next.data);
    r->next = (Held){ 0 };
    free(r->still);
    free(r->path);
    free(r->error);
    r->still = NULL;
    r->path = r->error = NULL;
}
void reader_free(Reader *r) {
    if (!r) return;
    forget(r);
    for (Film *f = r->films; f; f = f->next) f->layer = NULL;
    reader_finish_layers(r);
    free(r->log.p);
    free(r);
}
static const char *file_name(const char *path) {
    const char *name = path;
    for (const char *c = path; *c; c++) if (*c == '/' || *c == '\\') name = c + 1;
    return name;
}

/// Puts the time of the picture that was just read into `t`, or leaves what is there when the film has none. ffmpeg
/// prints it before it hands out the picture, so it has come by now; false when it has not.
static bool next_time(Reader *r, double *t) {
    for (;;) {
        char *from = r->log.p ? r->log.p + r->read : NULL, *end = from ? strstr(from, " pts_time:") : NULL;
        if (end) { // the number before it is exact, while old versions round this one to a hundredth after 17 minutes
            char *at = end, *stop;
            while (at > from && at[-1] != ':') at--;
            double us = strtod(at, &stop);
            r->read = (size_t)(end + 10 - r->log.p);
            if (stop == end) *t = us / 1e6 - r->m.start;
            return true;
        }
        char part[8192];
        size_t got = proc_read_err(r->p, part, sizeof part, 2000);
        if (!got) return false;
        if (r->read > 1 << 16) {
            memmove(r->log.p, r->log.p + r->read, r->log.n - r->read);
            r->log.n -= r->read;
            r->read = 0;
        }
        put(&r->log, part, got);
        put(&r->log, "", 1); // keeps it a string
        r->log.n--;
    }
}
/// The Mac's H.264 decoder hands out colors a quarter of a row lower. A film looks the same everywhere, so do that too.
static void lower_colors(const Media *m, uint8_t *data) {
    int w = (int)plane_width(m, 1), h = (int)plane_height(m, 1), turn = ((int)lround(m->rotate / 90.) % 4 + 4) % 4;
    bool lie = turn & 1, up = turn > 1; // where the next row of the file is by now: below, right, above, left
    int lines = lie ? h : w, n = lie ? w : h, step = (lie ? 1 : w) * (up ? -1 : 1), other = lie ? w : 1;
    uint8_t *plane = data + plane_width(m, 0) * plane_height(m, 0);
    for (int k = 0; k < 2; k++, plane += w * h) {
        if (!lie && !up) { // the usual case, a row at a time
            for (uint8_t *p = plane, *end = plane + w * (h - 1); p < end; p++) *p = (uint8_t)((3 * p[0] + p[w] + 2) >> 2);
            continue;
        }
        for (int l = 0; l < lines; l++) {
            uint8_t *p = plane + l * other + (up ? -step * (n - 1) : 0);
            for (int i = 0; i + 1 < n; i++, p += step) *p = (uint8_t)((3 * p[0] + p[step] + 2) >> 2);
        }
    }
}
/// The next picture and its time; false when none comes.
static bool read_one(Reader *r) {
    bool card = cards[r->card];
    if (!r->next.data) r->next.data = zalloc(r->s.bytes);
    // A driver can hang. One that has worked gets more time: a disk that slept takes a while, too, and so does a place far
    // behind a key frame.
    r->stuck = false;
    for (int left = atomic_load(&card_works) ? 10000 : 5000; !proc_wait(r->p, 20); left -= 20) {
        r->stuck = card && left <= 0;
        if (r->stuck || quits(r)) return false;
    }
    if (proc_read(r->p, r->next.data, r->s.bytes) != r->s.bytes) return false;
    r->next.t += 1 / r->m.fps;
    if (!next_time(r, &r->next.t)) { // better none than wrong ones
        if (!card && !r->error) r->error = format("Cannot read %s. This ffmpeg does not say when its pictures are shown.", file_name(r->path));
        return false;
    }
    r->from = r->next.t + EARLY;
    if (r->s.h264 && !r->s.rgb && r->s.depth == 8 && r->s.vs == 1) lower_colors(&r->s, r->next.data);
    return true;
}
/// Whether the pictures on the way to a place are left on the card: copying one from there takes longer than decoding it.
/// Not when ffmpeg turns them: it does so before the filters below, and the card makes other pictures of them.
static bool stays(const Reader *r) { return cards[r->card] && !strcmp(cards[r->card], "vaapi") && !r->m.rotate; }
static double ahead(const Reader *r) { return stays(r) ? AHEAD_CARD : AHEAD; }
static atomic_int *first_for(const Reader *r) { return &first_card[r->most ? r->m.heavy : 0]; }
/// Starts ffmpeg at `from` and reads the first picture, with the next card when one has none, in the end without.
static void launch(Reader *r) {
    double from = r->from, skip = from + r->m.start - r->m.file_start;
    char *at = format("%.6f", skip > 0 ? skip : 0), *size = r->s.w == r->m.w ? copy_str("") : format(",scale=%d:%d:flags=bilinear", r->s.w, r->s.h);
    // Every picture is wanted once, whatever its time says, so they get new times in even steps after the old ones are
    // printed, in millionths of a second. A step is a day long, because ffmpeg 6.1, 8.1 and 9.1 repeat a picture that is
    // there for longer than one, and say its time only once.
    for (;; r->card++) {
        if (r->most == WHOLE && !stays(r)) r->card = NO_CARD; // the processor is quicker than a card that hands out everything
        const char *card = cards[r->card];
        char *filter = format("settb=AVTB,showinfo=checksum=0,settb=100000,setpts=N%s%s", !stays(r) ? "" : r->s.depth > 8 ? ",hwdownload,format=p010le" : ",hwdownload,format=nv12", size);
        // Without -xerror a card that fails only leaves pictures out. Threads for several pictures at once are of no use to a
        // card, but each of them needs memory.
        const char *argv[] = { tool("ffmpeg"), "-hwaccel_output_format", "vaapi", "-xerror", "-hwaccel", card, "-thread_type", "slice", "-nostdin", "-hide_banner", "-nostats", "-loglevel", "info",
            "-copyts", "-ss", at, "-i", r->path, "-map", "0:V:0", "-an", "-sn", "-dn", "-vf", filter, "-r", "1/100000", "-threads", "1", "-f", "rawvideo", "-pix_fmt", r->s.pix, "-", NULL };
        const char **command = argv + (stays(r) ? 0 : card ? 2 : 7);
        *command = argv[0];
        r->from = from;
        r->p = run(command, P_OUT | P_ERR);
        free(filter);
        r->ready = r->p && read_one(r);
        if (quits(r)) break;
        if (!r->p) { free(r->error); r->error = copy_str("ffmpeg is not installed, or cannot be started."); break; }
        // When a card does not know the footage, ffmpeg goes on without it by itself, but slowly, for lack of those threads.
        if (!card || (r->ready && !strstr(r->log.p, "Failed setup for format"))) break;
        if (hang_up(r) && !r->ready) break; // past the end of the film
    }
    if (r->ready && cards[r->card]) atomic_store(&card_works, true);
    if (r->ready && r->most != WHOLE && atomic_load(first_for(r)) < r->card) atomic_store(first_for(r), r->card); // no picture for anybody is not a card's fault
    free(at);
    free(size);
}
static void read_next(Reader *r) {
    r->ready = read_one(r);
    if (r->ready || quits(r) || !cards[r->card] || hang_up(r)) return;
    r->card++; // this one failed in the middle of the film
    launch(r);
}
static void start_at(Reader *r, double t) {
    r->stuck = true; // the old one takes a while to leave the card
    stop(r);
    r->from = t;
    r->next.t = t - 1 / r->m.fps;
    r->card = atomic_load(first_for(r));
    launch(r);
}

static void open_path(Reader *r, const char *path) {
    FileInfo info = { 0 };
    bool there = file_info(path, &info) && !info.dir;
    if (r->path && !strcmp(r->path, path) && info.size == r->info.size && info.mtime_ms == r->info.mtime_ms && !r->error) return;
    forget(r);
    r->path = copy_str(path);
    r->info = info;
    if (!there) { r->error = format("%s is missing.", file_name(path)); return; }
    if (!media_probe(path, &r->m) || !r->m.video) { r->error = format("Cannot read %s. Use a video or a picture that ffmpeg can open.", file_name(path)); return; }
    if (r->m.still) {
        if (!still_read(path, 0, 0, &r->frame)) { r->error = format("Cannot read %s. The picture may be broken.", file_name(path)); return; }
        r->still = (uint8_t *)r->frame.plane[0];
        return;
    }
    if (!(r->m.duration > 0)) r->error = copy_str("The video has no readable duration.");
    double k = r->most ? (double)r->most / (r->m.w > r->m.h ? r->m.w : r->m.h) : 1;
    r->s = k > .8 ? r->m : media_sized(&r->m, (int)fmax(2, round(r->m.w * k / 2) * 2), (int)fmax(2, round(r->m.h * k / 2) * 2));
}

bool reader_near(const Reader *r, const char *path, double seconds) {
    if (!r->path || r->error || strcmp(r->path, path)) return false;
    if (r->still) return true;
    double t = fmax(0, fmin(seconds, r->m.duration - .00001)) + EARLY;
    return r->count && t >= r->held[0].t && (!r->ready || t < r->next.t + ahead(r));
}
double reader_first(const Reader *r) { return r->still || r->error || !r->count ? 0 : r->held[0].t; }
const Frame *reader_frame(Reader *r, const char *path, double seconds, int back) {
    if (!*path) { forget(r); return NULL; }
    open_path(r, path);
    if (r->error) return NULL;
    if (r->still) return &r->frame;
    r->gives_up = false;
    double t = fmax(0, fmin(seconds, r->m.duration - .00001));
    Held *held = r->held;
    if (r->count && t <= held[r->count - 1].t) {
        for (int i = r->count - 1; i >= 0; i--) if (held[i].t <= t + EARLY) { frame_layout(&r->s, held[i].data, &r->frame); return &r->frame; }
    }
    if (!r->count || (r->count && t + EARLY < held[0].t) || (r->ready && t >= r->next.t && r->count && t > r->next.t + ahead(r))) {
        // Screen recordings can pause for seconds between two pictures. Go back further until the one under the
        // playhead is found, instead of showing the next one early or reading a long video from its beginning.
        // Pause lands on the displayed frame, often one or two behind the decoder, and up to ten at four times the speed.
        r->room = back ? (int)limit(floor(160. * 1024 * 1024 / (double)r->s.bytes), 1, back) : r->most && r->most != WHOLE ? 12 : 1;
        for (int i = r->room; i < WINDOW; i++) { free(held[i].data); held[i].data = NULL; }
        double before = back ? fmax(1, r->room - 1) / fmax(r->m.fps, 24) : fmax(.08, 1.5 / r->m.fps);
        for (;;) {
            double begin = fmax(0, t - before);
            start_at(r, begin);
            if (r->error || quits(r) || begin == 0 || (r->ready && r->next.t <= t + EARLY)) break;
            before *= 4;
        }
    }
    while (r->ready && (!r->count || r->next.t <= t + EARLY)) {
        if (r->count == r->room) { // the oldest one makes place
            Held oldest = held[0];
            memmove(held, held + 1, (size_t)(r->room - 1) * sizeof *held);
            held[--r->count] = oldest;
        }
        Held swap = held[r->count];
        held[r->count++] = r->next;
        r->next = (Held){ swap.data, r->next.t };
        read_next(r);
        if (quits(r)) break;
    }
    if (quits(r)) { stop(r); return NULL; }
    if (!r->count) {
        if (!r->error) r->error = format("No video frames in %s.", file_name(path));
        return NULL;
    }
    frame_layout(&r->s, held[r->count - 1].data, &r->frame);
    return &r->frame;
}

// ---- The clock of a clip --------------------------------------------------------------------

static double speed(const J *v, double fallback) { return v && v->type == J_NUM ? limit(v->num / 100, 0, 16) : fallback; }
static bool reversed(const J *motion) { const J *v = get(motion, "reverse"); return v && (v->type == J_TRUE || (v->type == J_NUM && v->num == 1)); }
static const J *speed_points(const J *motion) {
    const J *v = get(motion, "speedPoints");
    return v && v->type == J_LIST && v->count > 0 ? v : NULL;
}
bool retimed(const J *motion) {
    if (speed(get(motion, "speed"), 1) != 1 || speed(get(motion, "endSpeed"), 1) != 1 || reversed(motion)) return true;
    const J *pts = speed_points(motion);
    if (pts) {
        for (const J *it = pts->child; it; it = it->next) {
            if (it->type == J_DICT && fabs(speed(get(it, "speed"), 1) - 1.0) > 1e-4) return true;
        }
    }
    return false;
}

static double integrate_speed_points(const J *pts, double len, double t, bool past) {
    double flat[48];
    int n = 0;
    for (const J *it = pts->child; it && n < 24; it = it->next) {
        if (it->type != J_DICT) continue;
        flat[n * 2] = limit(num(get(it, "t"), 0), 0, 1);
        flat[n * 2 + 1] = speed(get(it, "speed"), 1) * 100.0;
        n++;
    }
    if (!n) return fmax(0, t);
    return crimson_blood_speed_source_ms(flat, (size_t)(n * 2), (uint64_t)n, len, t, past ? 1 : 0);
}

// Durations are stored in whole milliseconds, rounded down, and trims rounded up: this finds the frames again.
static double whole_frames(const J *clip, double ms) {
    double frame = 1000 / fmax(1, num(get(clip, "fps"), 0));
    return fmax(1, ceil(ms / frame - 1e-8)) * frame;
}
double past_end(const J *clip, double ms) { return ms + whole_frames(clip, num(get(clip, "len_ms"), 0)); }
const char *clip_path(const J *clip) {
    const char *path = str(get(clip, "path"));
    return *path ? path : str(get(clip, "still"));
}

// The area below the speed curve is the distance into the source. The last picture stays when the footage is too short.
double source_time(const J *clip, const J *motion, double local_ms, bool past) {
    double in = num(get(clip, "in_ms"), 0), a = speed(get(motion, "speed"), 1), b = speed(get(motion, "endSpeed"), a);
    double offset = num(get(clip, "motion_offset_ms"), 0), span = num(get(clip, "motion_span_ms"), 0);
    if (!retimed(motion)) return (in + local_ms) / 1000;
    double frame = 1000 / fmax(1, num(get(clip, "fps"), 0)), len = whole_frames(clip, span > 0 ? span : num(get(clip, "len_ms"), 0));
    double t = local_ms + round(offset / frame) * frame;
    if (!past) t = limit(t, 0, len);
    if (reversed(motion)) t = len - t - frame;
    const J *pts = speed_points(motion);
    if (pts && pts->count >= 2) {
        return fmax(0, fmax(0, in - offset) + integrate_speed_points(pts, len, t, past)) / 1000;
    }
    double on = limit(t, 0, len), beyond = past ? (t - on) * (t > len ? b : a) : 0;
    return fmax(0, fmax(0, in - offset) + on * (a + (b - a) * on / (2 * len)) + beyond) / 1000;
}
