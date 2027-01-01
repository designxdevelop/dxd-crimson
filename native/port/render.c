// The picture part of a delivery, and single pictures for the panels. Every picture is read in its own colors, put
// together in linear Rec.2020 light and turned into the numbers of the output here; ffmpeg only packs them.
#include "port.h"
#include "../crimson_blood.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>
#define STB_IMAGE_WRITE_IMPLEMENTATION
#define STB_IMAGE_WRITE_STATIC
#define STBI_WRITE_NO_STDIO
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-function"
#include "stb/stb_image_write.h"
#pragma GCC diagnostic pop

static const J *dict(const J *v) { return v && v->type == J_DICT ? v : NULL; }
static bool yes(const J *v) { return v && (v->type == J_TRUE || (v->type == J_NUM && v->num != 0)); }
static int reversed(const J *motion) { return yes(get(motion, "reverse")) ? WINDOW : 0; }

typedef struct { Range range; bool transparent, graphics_only, draft; } Look;
/// The picture of a clip at `local` milliseconds, with the layers of the project at `global`. Without the clip when it
/// cannot be read; the reader knows why. A clip with `fade_ms` comes in over the one before it, which runs on past its
/// cut and then holds its last frame. The first comes in over the background. Layers are not faded.
static Pic picture(const Take takes[2], const char *path, const J *motion, const J *layers, int w, int h, double local, double global, Look look) {
    const J *clip = takes[0].clip, *before = takes[1].clip;
    if (!*path) path = str(get(clip, "still"));
    double src_t = source_time(clip, motion, local, false);
    const char *interp = motion ? str(get(motion, "interp")) : "";
    bool do_interp = !look.graphics_only && *path && motion && retimed(motion) && (!strcmp(interp, "blend") || !strcmp(interp, "optical_flow"));
    double fade = look.graphics_only ? 0 : num(get(clip, "fade_ms"), 0);
    Under under = { .motion = motion, .spec = dict(get(clip, "transition_spec")), .ms = local };
    if (local < fade) {
        // Counted from the middle of a frame: the first one shows a little of this clip, the last a little of the one before.
        under.amount = fmin(1, (local + 500 / fmax(1, num(get(clip, "fps"), 0))) / fade);
        if (before) {
            double on = past_end(before, local);
            under.motion = dict(get(before, "motion"));
            under.source = reader_frame(takes[1].r, clip_path(before), source_time(before, under.motion, on, true), takes[1].back);
            under.ms = on + num(get(before, "motion_offset_ms"), 0);
        }
    }
    if (do_interp) {
        Media m;
        double src_fps = media_probe(path, &m) && m.fps > 1.0 ? m.fps : fmax(1.0, num(get(clip, "fps"), 30));
        double step = 1.0 / src_fps;
        double t0 = floor(src_t / step) * step;
        double alpha = limit((src_t - t0) / step, 0.0, 1.0);
        if (alpha > 0.02 && alpha < 0.98) {
            const Frame *f0 = reader_frame(takes[0].r, path, t0, takes[0].back);
            Pic p0 = composite(f0, w, h, motion, layers, local + num(get(clip, "motion_offset_ms"), 0), global,
                look.transparent || look.graphics_only, look.range, local < fade ? &under : NULL,
                (Exposure){ takes[0].r, 1000 / fmax(1, num(get(clip, "fps"), 30)), look.draft });
            const Frame *f1 = reader_frame(takes[0].r, path, t0 + step, takes[0].back);
            Pic p1 = composite(f1, w, h, motion, layers, local + num(get(clip, "motion_offset_ms"), 0), global,
                look.transparent || look.graphics_only, look.range, local < fade ? &under : NULL,
                (Exposure){ takes[0].r, 1000 / fmax(1, num(get(clip, "fps"), 30)), look.draft });
            reader_finish_layers(takes[0].r);
            if (p0.px && p1.px && p0.w == p1.w && p0.h == p1.h) {
                size_t total = (size_t)p0.w * (size_t)p0.h * 4;
                float *blended = zalloc(total * sizeof(float));
                if (!strcmp(interp, "optical_flow")) {
                    crimson_blood_optical_flow_blend(blended, total, p0.px, total, p1.px, total, p0.w, p0.h, (float)alpha);
                } else {
                    crimson_blood_blend_frames(blended, total, p0.px, total, p1.px, total, (uint64_t)p0.w * (uint64_t)p0.h, (float)alpha);
                }
                free(p0.px);
                p0.px = blended;
            }
            pic_free(&p1);
            return p0;
        }
    }
    const Frame *f = reader_frame(takes[0].r, look.graphics_only ? "" : path, src_t, takes[0].back);
    Pic p = composite(f, w, h, look.graphics_only ? NULL : motion, layers, local + num(get(clip, "motion_offset_ms"), 0), global,
        look.transparent || look.graphics_only, look.range, local < fade ? &under : NULL,
        (Exposure){ takes[0].r, 1000 / fmax(1, num(get(clip, "fps"), 30)), look.draft });
    reader_finish_layers(takes[0].r);
    return p;
}

// ---- To the numbers of a file ---------------------------------------------------------------

typedef struct {
    const Pic *p;
    Out space;
    bool straight, rgb, alpha; // rgb: RGBA in 16 bits, else planar YCbCr
    int depth, hs, vs, matrix;
    uint8_t *out;
} Pack;
static size_t pack_size(const Pack *k) {
    size_t n = (size_t)k->p->w * (size_t)k->p->h, c = (size_t)(k->p->w >> k->hs) * (size_t)(k->p->h >> k->vs);
    return k->rgb ? n * 8 : (n * (k->alpha ? 2 : 1) + 2 * c) * (k->depth > 8 ? 2 : 1);
}
static inline void store(uint8_t *plane, size_t at, bool two, float v, int top) {
    int n = (int)(v + .5f);
    n = n < 0 ? 0 : n > top ? top : n;
    if (two) ((uint16_t *)plane)[at] = (uint16_t)n;
    else plane[at] = (uint8_t)n;
}
static void pack_rows(void *ctx, int from, int to) { // in groups of the rows that share their color samples
    const Pack *k = ctx;
    int w = k->p->w, h = k->p->h, group = 1 << k->vs, top = (1 << k->depth) - 1;
    bool two = k->depth > 8;
    size_t unit = two ? 2 : 1, cw = (size_t)(w >> k->hs), ch = (size_t)(h >> k->vs), luma = (size_t)w * (size_t)h * unit, chroma = cw * ch * unit;
    float *memory = zalloc((size_t)w * 5 * sizeof(float)), *c[3] = { memory, memory + w, memory + 2 * w }, *cb = memory + 3 * w, *cr = memory + 4 * w;
    float kr = k->matrix == 2020 ? .2627f : .2126f, kblue = k->matrix == 2020 ? .0593f : .0722f, scale = (float)(1 << (k->depth - 8));
    for (int g = from; g < to; g++) {
        memset(cb, 0, (size_t)w * 2 * sizeof(float));
        for (int y = g * group; y < (g + 1) * group && y < h; y++) {
            const float *px = k->p->px + (size_t)y * (size_t)w * 4;
            from_light(px, w, k->space, k->straight, c);
            size_t row = (size_t)y * (size_t)w;
            if (k->rgb) {
                uint16_t *o = (uint16_t *)k->out + row * 4;
                for (int x = 0; x < w; x++) {
                    for (int i = 0; i < 3; i++) store((uint8_t *)o, (size_t)x * 4 + (size_t)i, true, c[i][x] * 65535, 65535);
                    store((uint8_t *)o, (size_t)x * 4 + 3, true, px[x * 4 + 3] * 65535, 65535);
                }
                continue;
            }
            for (int x = 0; x < w; x++) {
                float r = c[0][x], b = c[2][x], light = kr * r + (1 - kr - kblue) * c[1][x] + kblue * b;
                store(k->out, row + (size_t)x, two, (16 + 219 * light) * scale, top);
                cb[x] += (b - light) / (2 * (1 - kblue)) / (float)group;
                cr[x] += (r - light) / (2 * (1 - kr)) / (float)group;
            }
            if (k->alpha) for (int x = 0; x < w; x++) store(k->out + luma + 2 * chroma, row + (size_t)x, two, px[x * 4 + 3] * (float)top, top);
        }
        if (k->rgb) continue;
        for (size_t x = 0; x < cw; x++) for (int i = 0; i < 2; i++) {
            const float *v = (i ? cr : cb) + (x << k->hs);
            float mean = k->hs ? (v[0] + v[1]) / 2 : v[0];
            store(k->out + luma + (i ? chroma : 0), (size_t)g * cw + x, two, (128 + 224 * mean) * scale, top);
        }
    }
    free(memory);
}
static void pack(Pack *k) { parallel(k->rgb ? k->p->h : k->p->h >> k->vs, 8, pack_rows, k); }

// ---- Files ----------------------------------------------------------------------------------

/// Measurements of a PQ film are only carried over when it is delivered as it is. Once something is graded, cut or laid
/// over it, they no longer describe it.
static char *light_notes(const J *plan) {
    const J *clip = get(plan, "clips")->child;
    const char *path = str(get(clip, "path"));
    if (clip->next || (get(plan, "layers") && get(plan, "layers")->child) || yes(get(get(plan, "delivery"), "graphics_only")) || !*path
        || (dict(get(clip, "motion")) && get(clip, "motion")->child) || num(get(clip, "in_ms"), 0) != 0 || num(get(clip, "fade_ms"), 0) > 0) return NULL;
    Media m;
    if (!media_probe(path, &m) || m.curve != CURVE_PQ || m.primaries != 2020 || !*m.screen) return NULL;
    double seconds = num(get(plan, "frames"), 0) / num(get(plan, "fps"), 1);
    bool same = m.w == (int)num(get(plan, "width"), 0) && m.h == (int)num(get(plan, "height"), 0) && fabs(m.duration - seconds) <= .001
        && fabs(m.fps - num(get(plan, "num"), 0) / num(get(plan, "den"), 1)) <= .001;
    return same && m.level[0] ? format(":master-display=%s:max-cll=%d,%d", m.screen, m.level[0], m.level[1]) : format(":master-display=%s", m.screen);
}

/// Returns what went wrong, or NULL.
static char *encode_plan(const J *plan) {
    const J *set = get(plan, "delivery"), *clips = get(plan, "clips"), *layers = get(plan, "layers");
    int w = (int)num(get(plan, "width"), 0), h = (int)num(get(plan, "height"), 0);
    double fps = num(get(plan, "fps"), 0), rate_num = num(get(plan, "num"), 0), rate_den = num(get(plan, "den"), 0), frames = num(get(plan, "frames"), 0);
    const char *color = str(get(set, "color")), *codec = str(get(set, "codec")), *quality = str(get(set, "quality")), *path = str(get(plan, "path"));
    bool pq = !strcmp(color, "pq"), hlg = !strcmp(color, "hlg"), hdr = pq || hlg, png = !strcmp(codec, "png"), h264 = !strcmp(codec, "h264"), hevc = !strcmp(codec, "hevc"), rgba = !strcmp(codec, "prores4444");
    Look look = { { hdr, hlg }, yes(get(set, "alpha")), yes(get(set, "graphics_only")), false };
    bool alpha = look.transparent || look.graphics_only;
    if (!clips || !clips->child || w < 2 || h < 2 || w > 16384 || h > 16384 || fps < 1 || rate_num < 1 || rate_den < 1 || frames < 1) return copy_str("No frames to encode.");
    int64_t count = llround(frames * rate_num / (fps * rate_den));
    if (count < 1) count = 1;

    FileInfo there;
    if (file_info(path, &there)) return format("%s already exists.", path);
    if (png && !make_dir(path)) return format("The folder %s could not be made.", path);

    Pack k = { .space = pq ? OUT_PQ : hlg ? OUT_HLG : OUT_SRGB, .straight = png || (rgba && alpha), .rgb = png, .alpha = rgba && alpha,
        .depth = png ? 16 : h264 ? 8 : 10, .hs = !rgba, .vs = h264 || hevc, .matrix = hdr ? 2020 : 709 };
    const char *encoder = h264 ? (ffmpeg_has("-encoders", "libx264") ? "libx264" : "libopenh264") : hevc ? "libx265" : png ? "png" : "prores_ks";
    if (!ffmpeg_has("-encoders", encoder)) return format("The ffmpeg on this computer cannot write %s. Install one with %s, or choose another format.", h264 ? "H.264" : hevc ? "HEVC" : codec, encoder);
    double rate = rate_num / rate_den, bpp = !strcmp(quality, "draft") ? .042 : !strcmp(quality, "high") ? .16 : !strcmp(quality, "maximum") ? .32 : .085;
    double target = num(get(set, "mbps"), 0) * 1e6;
    if (target <= 0) target = limit(round(w * h * rate * bpp * (hevc ? .75 : 1)), 500000, 250000000);

    char *size = format("%dx%d", w, h), *each = format("%.0f/%.0f", rate_num, rate_den), *scale = format("%.0f", rate_num), *keys = format("%d", (int)fmax(1, round(rate * 2)));
    char *bits = format("%.0f", target), *most = format("%.0f", target * 2), *store_ = format("%.0f", target * 4), *names = format("%s/frame-%%07d.png", path);
    char *tags = png ? format("setparams=range=pc:color_primaries=%s:color_trc=%s", hdr ? "bt2020" : "bt709", pq ? "smpte2084" : hlg ? "arib-std-b67" : "iec61966-2-1")
        : format("setparams=range=tv:color_primaries=%s:color_trc=%s:colorspace=%s", hdr ? "bt2020" : "bt709", pq ? "smpte2084" : hlg ? "arib-std-b67" : "bt709", hdr ? "bt2020nc" : "bt709");
    char *notes = hevc && pq ? light_notes(plan) : NULL;
    char *x265 = format("log-level=error:repeat-headers=1%s%s", pq ? ":hdr10-opt=1" : "", notes ? notes : "");
    const char *pix = png ? "rgba64le" : h264 ? "yuv420p" : hevc ? "yuv420p10le" : !rgba ? "yuv422p10le" : alpha ? "yuva444p10le" : "yuv444p10le";
    const char *argv[80] = { tool("ffmpeg"), "-hide_banner", "-v", "error", "-n", "-f", "rawvideo", "-pix_fmt", pix, "-video_size", size, "-framerate", each, "-i", "-", "-vf", tags, "-c:v", encoder };
    int n = 19;
    // Very short films with pictures out of order lose some when they are copied into the final file.
#define ADD(...) do { const char *more[] = { __VA_ARGS__ }; for (size_t i = 0; i < sizeof more / sizeof *more; i++) argv[n++] = more[i]; } while (0)
    if (h264 || hevc) {
        ADD("-b:v", bits, "-maxrate", most, "-bufsize", store_, "-g", keys);
        if (count < 6) ADD("-bf", "0");
        if (strncmp(encoder, "libx", 4) == 0) ADD("-preset", "fast");
        if (h264) ADD("-profile:v", "high");
        else ADD("-profile:v", "main10", "-tag:v", "hvc1", "-x265-params", x265);
    } else if (!png) ADD("-profile:v", rgba ? "4" : "3", "-vendor", "apl0", "-alpha_bits", rgba && alpha ? "16" : "0");
    if (png) ADD("-f", "image2", "-start_number", "1", names);
    else ADD("-video_track_timescale", scale, "-f", "mov", path);
#undef ADD

    char *error = NULL;
    // Two readers take turns at every fade, so the clip before is still open where it ended.
    Reader *readers[2] = { reader_new(0), reader_new(0) };
    Proc *out = run(argv, P_IN | P_ERR);
    if (!out) error = copy_str("ffmpeg is not installed, or cannot be started.");
    const J *clip = clips->child, *before = NULL;
    double start = 0;
    int turn = 0;
    bool live = yes(get(plan, "live")), full = false;
    for (int64_t i = 0; i < count && !error; i++) {
        double at = (double)i * rate_den * fps / rate_num;
        while (clip->next && at >= start + num(get(clip, "frames"), 0)) {
            start += num(get(clip, "frames"), 0);
            before = clip;
            clip = clip->next;
            turn ^= num(get(clip, "fade_ms"), 0) > 0;
        }
        Take takes[2] = { { readers[turn], clip, reversed(dict(get(clip, "motion"))) }, { readers[!turn], before, reversed(dict(get(before, "motion"))) } };
        Pic p = picture(takes, str(get(clip, "path")), dict(get(clip, "motion")), layers, w, h, (at - start) * 1000 / fps, at * 1000 / fps, look);
        const char *why = reader_error(readers[turn]) ? reader_error(readers[turn]) : reader_error(readers[!turn]);
        if (why) { error = copy_str(why); pic_free(&p); break; }
        k.p = &p;
        if (!k.out) k.out = zalloc(pack_size(&k));
        pack(&k);
        full = !proc_write(out, k.out, pack_size(&k));
        pic_free(&p);
        if (full) break;
        if (live && (i % 6 == 0 || i + 1 == count)) {
            printf("frame=%lld\n", (long long)((i + 1) * (int64_t)frames / count));
            fflush(stdout);
        }
    }
    if (out) {
        if (error) proc_kill(out);
        proc_close_in(out);
        char said[4096];
        size_t got, all = 0;
        while (all < sizeof said - 1 && (got = proc_read_err(out, said + all, sizeof said - 1 - all, -1))) all += got;
        said[all] = 0;
        int code = proc_end(out);
        if (!error && (code != 0 || full)) error = all ? format("The video could not be written: %s", last_line(said)) : copy_str("Video encode failed.");
        if (error && !png) remove_file(path);
    }
    for (int i = 0; i < 2; i++) reader_free(readers[i]);
    char *used[] = { size, each, scale, keys, bits, most, store_, names, tags, notes, x265, (char *)k.out };
    for (size_t i = 0; i < sizeof used / sizeof *used; i++) free(used[i]);
    return error;
}

static uint64_t reply(const char *text, size_t n, uint8_t *dst, size_t cap) {
    if (n > cap) n = cap;
    memcpy(dst, text, n);
    return n;
}
uint64_t crimson_av_encode(const uint8_t *plan, size_t n, uint8_t *dst, size_t cap) {
    Doc d;
    char *error = doc_read(&d, plan, n) ? encode_plan(d.root) : copy_str("Invalid delivery settings.");
    if (d.root) doc_free(&d);
    uint64_t sent = error ? reply(error, strlen(error), dst, cap) : 0;
    free(error);
    return sent;
}

// ---- Single pictures ------------------------------------------------------------------------

typedef struct { const Pic *p; uint8_t *out; bool clear; } Eight;
static inline uint32_t eight(float v) { return (uint32_t)(int)(v * 255 + .5f); }
static void eight_rows(void *ctx, int from, int to) {
    const Eight *e = ctx;
    int w = e->p->w;
    bool clear = e->clear;
    float *r = zalloc((size_t)w * 3 * sizeof *r), *g = r + w, *b = g + w;
    for (int y = from; y < to; y++) {
        const float *px = e->p->px + (size_t)y * (size_t)w * 4;
        from_light(px, w, OUT_SRGB, clear, (float *[3]){ r, g, b }); // from 0 to 1
        uint32_t *o = (uint32_t *)e->out + (size_t)y * (size_t)w;
        for (int x = 0; x < w; x++) { // one number for a pixel: that way the compiler does several pixels at a time
            float a = px[x * 4 + 3];
            a = !clear || a > 1 ? 1 : a > 0 ? a : 0;
            o[x] = eight(r[x]) | eight(g[x]) << 8 | eight(b[x]) << 16 | eight(a) << 24;
        }
    }
    free(r);
}
void screen_pixels(const Pic *p, uint8_t *out, bool clear) { parallel(p->h, 16, eight_rows, &(Eight){ p, out, clear }); }
void screen_picture(const Take takes[2], const J *layers, int w, int h, double local, double global, uint8_t *out) {
    Pic p = picture(takes, str(get(takes[0].clip, "path")), dict(get(takes[0].clip, "motion")), layers, w, h, local, global, (Look){ .draft = true });
    screen_pixels(&p, out, false);
    pic_free(&p);
}
static void grow(void *ctx, void *data, int n) { put(ctx, data, (size_t)n); }
bool png_save(const char *path, int w, int h, const uint8_t *rgba) {
    Buf b = { 0 };
    stbi_write_png_compression_level = 4; // twice as fast as 8 and hardly larger
    FILE *f = stbi_write_png_to_func(grow, &b, w, h, 4, rgba, w * 4) ? file_open(path, "wb") : NULL;
    bool ok = f && fwrite(b.p, 1, b.n, f) == b.n;
    if (f) ok = !fclose(f) && ok;
    free(b.p);
    return ok;
}

static void base64(Buf *b, const uint8_t *p, size_t n) {
    static const char set[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    for (size_t i = 0; i < n; i += 3) {
        uint32_t v = (uint32_t)p[i] << 16 | (uint32_t)(i + 1 < n ? p[i + 1] : 0) << 8 | (i + 2 < n ? p[i + 2] : 0);
        char four[4] = { set[v >> 18], set[v >> 12 & 63], i + 1 < n ? set[v >> 6 & 63] : '=', i + 2 < n ? set[v & 63] : '=' };
        put(b, four, 4);
    }
}
static void refuse(Buf *b, const char *why) {
    b->n = 0;
    puts_(b, "{\"error\":");
    put_json(b, why);
    puts_(b, "}");
}
/// A picture of a clip with the settings being tried out, as an answer for a page.
static void preview(Reader *r, const J *request, const J *clip, Buf *b) {
    double w = num(get(request, "width"), 0), h = num(get(request, "height"), 0);
    if (!(w >= 1 && h >= 1 && w <= 2048 && h <= 2048)) { refuse(b, "Choose a preview up to 2048 pixels."); return; }
    const J *motion = dict(get(request, "motion")) ? get(request, "motion") : dict(get(clip, "motion"));
    const char *path = str(get(clip, "path")), *original = str(get(clip, "original"));
    if (*original) path = motion && motion->child ? original : str(get(clip, "rendered"));
    double local = num(get(request, "localMS"), 0), frame = 1000 / fmax(1, num(get(clip, "fps"), 0)), nearest = round(local / frame) * frame;
    if (fabs(local - nearest) < 1) local = nearest;
    int pw = (int)round(w), ph = (int)round(h);
    Take takes[2] = { { r, clip, reversed(motion) ? 12 : 0 } };
    Pic p = picture(takes, path, motion, get(request, "layers"), pw, ph, local, num(get(request, "timeMS"), 0), (Look){ .draft = true });
    uint8_t *px = zalloc((size_t)pw * (size_t)ph * 4);
    Buf jpeg = { 0 };
    screen_pixels(&p, px, false);
    stbi_write_jpg_to_func(grow, &jpeg, pw, ph, 4, px, 86);
    int sw = pw, sh = ph;
    bool any = reader_size(r, &sw, &sh);
    putf(b, "{\"sourceWidth\":%d,\"sourceHeight\":%d,\"note\":", sw, sh);
    put_json(b, reader_error(r) ? reader_error(r) : any ? "" : "Make this clip to see the picture.");
    puts_(b, ",\"dataURL\":\"data:image/jpeg;base64,");
    base64(b, (uint8_t *)jpeg.p, jpeg.n);
    puts_(b, "\"}");
    free(jpeg.p);
    free(px);
    pic_free(&p);
}

static Lock *preview_lock;
static void preview_ready(void) { preview_lock = lock_new(); }
/// A clip as the panels and the timeline describe it, from the project's own words. See CrimsonClip in crimson_render.m.
uint64_t panel_preview(Reader **reader, const uint8_t *json, size_t n, uint8_t *dst, size_t cap) {
    static atomic_int state;
    Doc d;
    Buf b = { 0 };
    if (doc_read(&d, json, n)) {
        once(&state, preview_ready);
        lock(preview_lock);
        if (!*reader) *reader = reader_new(0);
        preview(*reader, get(d.root, "request"), get(d.root, "clip"), &b);
        unlock(preview_lock);
        doc_free(&d);
    } else refuse(&b, "Preview failed.");
    if (b.n > cap) refuse(&b, "Reduce preview size.");
    uint64_t sent = reply(b.p, b.n, dst, cap);
    free(b.p);
    return sent;
}
uint64_t crimson_av_preview(const uint8_t *json, size_t n, uint8_t *dst, size_t cap) {
    static Reader *reader;
    return panel_preview(&reader, json, n, dst, cap);
}
