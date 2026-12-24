// Type and filled outlines. HarfBuzz picks and places the glyphs, FreeType draws them; lines are set the way
// CoreText does it for native/crimson_motion.m.
#include "port.h"
#include <ft2build.h>
#include FT_FREETYPE_H
#include FT_COLOR_H
#include FT_MULTIPLE_MASTERS_H
#include FT_OUTLINE_H
#include FT_STROKER_H
#include FT_TRUETYPE_TABLES_H
#include <hb.h>
#include <hb-ot.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#else
#include <fontconfig/fontconfig.h>
#endif

static FT_Library library;
static Lock *type_lock; // for everything here: FreeType's library and faces belong to one thread at a time
static void type_ready(void) {
    type_lock = lock_new();
    if (FT_Init_FreeType(&library)) library = NULL;
}
static void type_begin(void) {
    static atomic_int state;
    once(&state, type_ready);
    lock(type_lock);
}

// ---- Outlines -------------------------------------------------------------------------------

typedef struct { Art *a; const uint8_t *rgba; } Paint;
static void paint_spans(int y, int count, const FT_Span *s, void *user) {
    Paint *p = user;
    uint8_t *row = p->a->px + (size_t)(p->a->h - 1 - y) * (size_t)p->a->w * 4;
    for (int i = 0; i < count; i++) for (int x = s[i].x; x < s[i].x + s[i].len; x++) ink(row + x * 4, p->rgba, (float)s[i].coverage / 255);
}
static void fill(Art *a, FT_Outline *o, const uint8_t rgba[4]) { // y runs up in here
    if (rgba[3]) FT_Outline_Render(library, o, &(FT_Raster_Params){ .flags = FT_RASTER_FLAG_AA | FT_RASTER_FLAG_DIRECT | FT_RASTER_FLAG_CLIP,
        .gray_spans = paint_spans, .user = &(Paint){ a, rgba }, .clip_box = { 0, 0, a->w, a->h } });
}

static FT_Vector at(const Art *a, Point p) { return (FT_Vector){ lround(limit(p.x, -30000, 30000) * 64), lround(limit(a->h - p.y, -30000, 30000) * 64) }; }
void draw_line(Art *a, const Point *p, const int *counts, int lines, bool closed, double radius, const uint8_t rgba[4]) {
    FT_Stroker pen;
    FT_Outline o;
    FT_UInt points, contours;
    type_begin();
    if (library && !FT_Stroker_New(library, &pen)) {
        FT_Stroker_Set(pen, lround(radius * 64), FT_STROKER_LINECAP_ROUND, FT_STROKER_LINEJOIN_ROUND, 0);
        for (int l = 0; l < lines; p += counts[l++]) {
            if (counts[l] < 2) continue;
            FT_Vector v = at(a, p[0]);
            FT_Stroker_BeginSubPath(pen, &v, !closed);
            for (int i = 1; i < counts[l]; i++) { v = at(a, p[i]); FT_Stroker_LineTo(pen, &v); }
            FT_Stroker_EndSubPath(pen);
        }
        if (!FT_Stroker_GetCounts(pen, &points, &contours) && points && points < 32767 && !FT_Outline_New(library, points, (FT_Int)contours, &o)) {
            o.n_points = 0;
            o.n_contours = 0;
            FT_Stroker_Export(pen, &o);
            fill(a, &o, rgba);
            o.n_points = (__typeof__(o.n_points))points;
            o.n_contours = (__typeof__(o.n_contours))contours;
            FT_Outline_Done(library, &o);
        }
        FT_Stroker_Done(pen);
        if (points >= 32767 && *counts > 2) { // too much for one outline
            const Point *all = p - *counts;
            int half = *counts / 2;
            unlock(type_lock);
            draw_line(a, all, (int[]){ half + 1 }, 1, false, radius, rgba);
            draw_line(a, all + half, (int[]){ *counts - half }, 1, false, radius, rgba);
            if (closed) draw_line(a, (Point[]){ all[*counts - 1], all[0] }, (int[]){ 2 }, 1, false, radius, rgba);
            return;
        }
    }
    unlock(type_lock);
}

void draw_polygon(Art *a, const Point *p, int n, const uint8_t rgba[4]) {
    if (n < 3) return;
    FT_Vector *v = zalloc((size_t)n * sizeof *v);
    void *tags = zalloc((size_t)n);
    memset(tags, FT_CURVE_TAG_ON, (size_t)n);
    for (int i = 0; i < n; i++) v[i] = at(a, p[i]);
    FT_Outline o = { 0 };
    __typeof__(*o.contours) last = (__typeof__(last))(n - 1); // signed in older versions
    o.n_contours = 1;
    o.n_points = (__typeof__(o.n_points))n;
    o.points = v;
    o.tags = tags;
    o.contours = &last;
    type_begin();
    fill(a, &o, rgba);
    unlock(type_lock);
    free(v);
    free(tags);
}

// ---- Fonts ----------------------------------------------------------------------------------

/// Stands in for the Mac's system font. SIL Open Font License, see fonts/OFL.txt.
static const uint8_t bundled[] = {
#embed "../../fonts/NunitoSans.ttf"
};
#define BUNDLED "Nunito Sans"

typedef struct Data { char *path; uint8_t *bytes; size_t size; struct Data *next; } Data; // a font file
typedef struct Font { const uint8_t *bytes; size_t size; int index, weight; FT_Face face; hb_font_t *hb; double em; struct Font *next; } Font; // `em`: its size at size 1
static Font *fonts;

static Font *font_open(const uint8_t *bytes, size_t size, int index, int weight) {
    for (Font *f = fonts; f; f = f->next) if (f->bytes == bytes && f->index == index && f->weight == weight) return f->face ? f : NULL;
    Font *f = zalloc(sizeof *f);
    *f = (Font){ bytes, size, index, weight, NULL, NULL, 1, fonts };
    fonts = f; // also when it cannot be read, so that is not tried again
    if (!library || FT_New_Memory_Face(library, bytes, (FT_Long)size, index & 0xffff, &f->face)) { f->face = NULL; return NULL; }
    hb_blob_t *blob = hb_blob_create((const char *)bytes, (unsigned)size, HB_MEMORY_MODE_READONLY, NULL, NULL);
    hb_face_t *face = hb_face_create(blob, (unsigned)index & 0xffff);
    f->hb = hb_font_create(face);
    if (FT_HAS_FIXED_SIZES(f->face) && FT_HAS_COLOR(f->face)) f->em = .8; // pictures of emoji are wider than the Mac's
    hb_blob_destroy(blob);
    hb_face_destroy(face);
    FT_MM_Var *axes = NULL;
    if (FT_HAS_MULTIPLE_MASTERS(f->face) && !FT_Get_MM_Var(f->face, &axes)) {
        FT_Fixed at[16] = { 0 };
        for (FT_UInt i = 0; i < axes->num_axis && i < 16; i++) at[i] = axes->axis[i].tag == FT_MAKE_TAG('w', 'g', 'h', 't')
            ? (FT_Fixed)limit(weight * 65536., (double)axes->axis[i].minimum, (double)axes->axis[i].maximum) : axes->axis[i].def;
        FT_Set_Var_Design_Coordinates(f->face, axes->num_axis < 16 ? axes->num_axis : 16, at);
        hb_font_set_variations(f->hb, &(hb_variation_t){ HB_TAG('w', 'g', 'h', 't'), (float)weight }, 1);
        FT_Done_MM_Var(library, axes);
    }
    return f;
}

static bool same_name(const char *a, const char *b) { // letter case aside
    for (; *a && *b; a++, b++) if ((*a >= 'A' && *a <= 'Z' ? *a + 32 : *a) != (*b >= 'A' && *b <= 'Z' ? *b + 32 : *b)) return false;
    return !*a && !*b;
}

#ifndef _WIN32
static Data *files;
static Data *font_file(const char *path) {
    for (Data *d = files; d; d = d->next) if (!strcmp(d->path, path)) return d->bytes ? d : NULL;
    Data *d = zalloc(sizeof *d);
    *d = (Data){ copy_str(path), NULL, 0, files };
    files = d;
    FileInfo info;
    FILE *f = file_info(path, &info) && info.size > 0 && info.size < 1 << 30 ? file_open(path, "rb") : NULL;
    if (!f) return NULL;
    uint8_t *bytes = zalloc((size_t)info.size);
    d->size = fread(bytes, 1, (size_t)info.size, f);
    fclose(f);
    d->bytes = bytes;
    return d;
}

enum { BY_FAMILY, BY_FULL_NAME, BY_CHAR, BY_COLOR };
/// The font of the system that fits best. `exact` is false when it only stands in for that name.
static Font *system_font(const char *name, int weight, uint32_t c, int by, bool *exact) {
    FcPattern *p = FcPatternCreate(), *found = NULL;
    if (by == BY_COLOR) { FcPatternAddString(p, FC_FAMILY, (const FcChar8 *)"emoji"); FcPatternAddBool(p, FC_COLOR, FcTrue); }
    else if (*name) FcPatternAddString(p, by == BY_FULL_NAME ? FC_FULLNAME : FC_FAMILY, (const FcChar8 *)name);
    FcPatternAddDouble(p, FC_WEIGHT, FcWeightFromOpenTypeDouble(weight));
    if (c) {
        FcCharSet *set = FcCharSetCreate();
        FcCharSetAddChar(set, c);
        FcPatternAddCharSet(p, FC_CHARSET, set);
        FcCharSetDestroy(set);
    }
    FcConfigSubstitute(NULL, p, FcMatchPattern);
    FcDefaultSubstitute(p);
    FcResult result;
    found = FcFontMatch(NULL, p, &result);
    FcPatternDestroy(p);
    if (!found) return NULL;
    FcChar8 *path, *s;
    int index = 0;
    *exact = false;
    for (int i = 0; FcPatternGetString(found, by == BY_FULL_NAME ? FC_FULLNAME : FC_FAMILY, i, &s) == FcResultMatch; i++) *exact |= same_name((const char *)s, name);
    if (by == BY_FULL_NAME && !*exact && FcPatternGetString(found, FC_POSTSCRIPT_NAME, 0, &s) == FcResultMatch) *exact = same_name((const char *)s, name);
    Font *f = NULL;
    if (FcPatternGetString(found, FC_FILE, 0, &path) == FcResultMatch) {
        FcPatternGetInteger(found, FC_INDEX, 0, &index);
        Data *d = font_file((const char *)path);
        if (d) f = font_open(d->bytes, d->size, index, weight);
    }
    FcPatternDestroy(found);
    return f;
}
static Font *named_font(const char *name, int weight) {
    bool exact;
    Font *f = system_font(name, weight, 0, BY_FAMILY, &exact);
    if (f && exact) return f;
    Font *full = system_font(name, weight, 0, BY_FULL_NAME, &exact);
    if (full && exact) return full;
    // Fontconfig knows stand-ins with the same widths for some names. For all others it has one general answer.
    Font *any = system_font("Crimson has no such font", weight, 0, BY_FAMILY, &exact);
    return f != any ? f : NULL;
}
static Font *font_with(uint32_t c, int weight, bool color) {
    bool exact;
    Font *f = system_font("", weight, c, color ? BY_COLOR : BY_CHAR, &exact);
    return f && FT_Get_Char_Index(f->face, c) ? f : color ? font_with(c, weight, false) : NULL;
}
#else
static Font *gdi_font(const wchar_t *family, int weight) {
    LOGFONTW want = { .lfHeight = -64, .lfWeight = weight, .lfCharSet = DEFAULT_CHARSET, .lfOutPrecision = OUT_TT_ONLY_PRECIS };
    if (wcslen(family) >= LF_FACESIZE) return NULL;
    wcscpy(want.lfFaceName, family);
    HDC dc = CreateCompatibleDC(NULL);
    HFONT made = CreateFontIndirectW(&want);
    HGDIOBJ old = SelectObject(dc, made);
    wchar_t got[LF_FACESIZE + 1] = { 0 };
    GetTextFaceW(dc, LF_FACESIZE, got);
    Font *f = NULL;
    if (!_wcsicmp(got, family)) {
        // Collections come whole. The font's place in one shows by how much of the file follows its directory.
        const DWORD ttcf = 0x66637474;
        DWORD all = GetFontData(dc, ttcf, 0, NULL, 0), own = GetFontData(dc, 0, 0, NULL, 0), table = all != GDI_ERROR ? ttcf : 0, size = table ? all : own;
        static struct { wchar_t name[LF_FACESIZE + 1]; int weight; uint8_t *bytes; DWORD size; int index; } seen[256];
        static int count;
        int at = 0;
        while (at < count && (seen[at].weight != weight || _wcsicmp(seen[at].name, got))) at++;
        if (at == count && count < 256 && size != GDI_ERROR && size > 12) {
            uint8_t *bytes = zalloc(size);
            if (GetFontData(dc, table, 0, bytes, size) == size) {
                int index = 0;
                if (table) for (int i = 0, n = bytes[11]; i < n && i < 64 && 12 + i * 4 + 4 <= (int)size; i++) {
                    const uint8_t *o = bytes + 12 + i * 4;
                    if (((DWORD)o[0] << 24 | (DWORD)o[1] << 16 | (DWORD)o[2] << 8 | o[3]) == all - own) index = i;
                }
                // Another weight can be the same file.
                for (int i = 0; i < count; i++) if (seen[i].size == size && !memcmp(seen[i].bytes, bytes, size)) { free(bytes); bytes = seen[i].bytes; break; }
                wcscpy(seen[count].name, got);
                seen[count].weight = weight;
                seen[count].bytes = bytes;
                seen[count].size = size;
                seen[count++].index = index;
            } else free(bytes);
        }
        if (at < count) f = font_open(seen[at].bytes, seen[at].size, seen[at].index, weight);
    }
    SelectObject(dc, old);
    DeleteObject(made);
    DeleteDC(dc);
    return f;
}
static Font *named_font(const char *name, int weight) {
    static const char *const same[][2] = { { "Helvetica Neue", "Arial" }, { "Helvetica", "Arial" }, { "Menlo", "Consolas" }, { "Monaco", "Consolas" }, { "Times", "Times New Roman" }, { "Courier", "Courier New" } };
    wchar_t *w = wide(name);
    Font *f = gdi_font(w, weight);
    free(w);
    for (size_t i = 0; i < sizeof same / sizeof *same && !f; i++) if (same_name(name, same[i][0])) return named_font(same[i][1], weight);
    return f;
}
static Font *font_with(uint32_t c, int weight, bool color) {
    static const wchar_t *const all[] = { L"Segoe UI Emoji", L"Segoe UI", L"Segoe UI Symbol", L"Microsoft YaHei UI", L"Yu Gothic UI", L"Malgun Gothic", L"Microsoft JhengHei UI",
        L"Nirmala UI", L"Leelawadee UI", L"Ebrima", L"Gadugi", L"Sylfaen", L"Microsoft Himalaya", L"Myanmar Text", L"Mongolian Baiti", L"Cambria Math", L"Segoe UI Historic", L"Segoe UI Emoji" };
    for (size_t i = color ? 0 : 1; i < sizeof all / sizeof *all; i++) {
        Font *f = gdi_font(all[i], weight);
        if (f && FT_Get_Char_Index(f->face, c)) return f;
    }
    return NULL;
}
#endif

static Font *main_font(const char *name, int weight) {
    static struct { char *name; int weight; Font *f; } seen[64];
    static int next;
    Font *own = font_open(bundled, sizeof bundled, 0, weight);
    if (!*name || same_name(name, BUNDLED)) return own;
    for (int i = 0; i < 64; i++) if (seen[i].name && seen[i].weight == weight && !strcmp(seen[i].name, name)) return seen[i].f;
    Font *f = named_font(name, weight);
    free(seen[next].name);
    seen[next].name = copy_str(name);
    seen[next].weight = weight;
    seen[next].f = f ? f : own;
    next = (next + 1) % 64;
    return f ? f : own;
}
char *font_path(const char *name, int weight) {
    char *path = NULL;
    type_begin();
    Font *f = *name ? named_font(name, weight) : NULL;
#ifdef _WIN32
    if (f) { // Windows hands out the font, not where it is
        char *dir = cache_dir();
        path = format("%s/font-%d-%s.ttf", dir, weight, name);
        for (char *c = path + strlen(dir) + 1; *c; c++) if (strchr("<>:\"/\\|?*", *c)) *c = '-';
        free(dir);
        FILE *out = file_open(path, "wb");
        bool ok = out && fwrite(f->bytes, 1, f->size, out) == f->size;
        if (out) ok = !fclose(out) && ok;
        if (!ok) { free(path); path = NULL; }
    }
#else
    for (Data *d = files; f && d; d = d->next) if (d->bytes == f->bytes) { path = copy_str(d->path); break; }
#endif
    unlock(type_lock);
    return path;
}
static Font *fallback(uint32_t c, int weight, bool color, Font *otherwise) {
    static struct { uint32_t c; int weight; bool color; Font *f; } seen[1024];
    uint32_t at = (c * 7 + (uint32_t)weight + color) % 1024;
    if (seen[at].c != c || seen[at].weight != weight || seen[at].color != color) {
        seen[at].c = c;
        seen[at].weight = weight;
        seen[at].color = color;
        seen[at].f = font_with(c, weight, color);
    }
    return seen[at].f ? seen[at].f : otherwise;
}

// ---- Characters -----------------------------------------------------------------------------

static bool blank(uint32_t c) {
    return (c >= 9 && c <= 13) || c == 32 || c == 0x85 || c == 0xa0 || c == 0x1680 || (c >= 0x2000 && c <= 0x200a) || c == 0x2028 || c == 0x2029 || c == 0x202f || c == 0x205f || c == 0x3000;
}
static bool newline(uint32_t c) { return (c >= 10 && c <= 13) || c == 0x85 || c == 0x2028 || c == 0x2029; }
static bool digit(uint32_t c) { return c >= '0' && c <= '9'; }
static bool in(uint32_t c, const char *utf8) { // is c one of these
    char one[5] = { 0 };
    if (c < 0x80) one[0] = (char)c;
    else if (c < 0x800) { one[0] = (char)(0xc0 | c >> 6); one[1] = (char)(0x80 | (c & 63)); }
    else if (c < 0x10000) { one[0] = (char)(0xe0 | c >> 12); one[1] = (char)(0x80 | (c >> 6 & 63)); one[2] = (char)(0x80 | (c & 63)); }
    else return false;
    return c && strstr(utf8, one);
}
static bool ideographic(uint32_t c) { // lines may break on both sides
    return (c >= 0x2e80 && c <= 0x9fff && !(c >= 0x3000 && c <= 0x3003)) || (c >= 0xac00 && c <= 0xd7a3) || (c >= 0xf900 && c <= 0xfaff) || (c >= 0xff01 && c <= 0xff9f) || (c >= 0x1f000 && c <= 0x3ffff);
}
static bool emoji(uint32_t c) { // drawn in color unless the text asks for a plain sign
    return (c >= 0x1f000 && c <= 0x1faff && !(c >= 0x1f100 && c <= 0x1f18d)) || in(c, "⌚⌛⏩⏪⏫⏬⏰⏳◽◾☔☕♈♉♊♋♌♍♎♏♐♑♒♓♿⚓⚡⚪⚫⚽⚾⛄⛅⛎⛔⛪⛲⛳⛵⛺⛽✅✊✋✨❌❎❓❔❕❗➕➖➗➰➿⬛⬜⭐⭕");
}
static bool can_break(uint32_t before, uint32_t a, uint32_t b) { // a line between a and b; the Unicode rules in short
    if (blank(b) || b == 0x200b || a == 0xa0 || a == 0x202f || a == 0x2060 || b == 0x2060 || a == 0x200d || b == 0x200d) return false;
    if (blank(a) || a == 0x200b) return true;
    if (in(b, ")]},.!?;:'\"%»›”’…、。，．！？：；）」』】〕〉》ーぁぃぅぇぉっゃゅょァィゥェォッャュョ々") || in(a, "([{'\"«‹“‘「『（【〔〈《$£€¥")) return false;
    if (ideographic(a) || ideographic(b)) return true;
    if (a == '-') return !blank(before) && before && !digit(b);
    if (a == '/') return !digit(b) && b != '/';
    return in(a, "‐‒–—|") || b == 0x2014;
}
static bool joins(uint32_t before, uint32_t a, uint32_t b) { // a and b look like one character
    hb_unicode_funcs_t *u = hb_unicode_funcs_get_default();
    hb_unicode_general_category_t g = hb_unicode_general_category(u, b);
    if (g == HB_UNICODE_GENERAL_CATEGORY_NON_SPACING_MARK || g == HB_UNICODE_GENERAL_CATEGORY_ENCLOSING_MARK || g == HB_UNICODE_GENERAL_CATEGORY_SPACING_MARK) return true;
    if (a == '\r' && b == '\n') return true;
    if (b == 0x200d || a == 0x200d || (b >= 0x1f3fb && b <= 0x1f3ff) || (b >= 0xe0020 && b <= 0xe007f)) return true;
    if (b >= 0x1160 && b <= 0x11ff) return a >= 0x1100 && a <= 0x11ff;
    bool flag = a >= 0x1f1e6 && a <= 0x1f1ff && b >= 0x1f1e6 && b <= 0x1f1ff;
    return flag && !(before >= 0x1f1e6 && before <= 0x1f1ff); // ponytail: three flags in a row pair up wrong
}
static bool rtl(uint32_t c) { return (c >= 0x590 && c <= 0x8ff) || (c >= 0xfb1d && c <= 0xfdff) || (c >= 0xfe70 && c <= 0xfeff) || (c >= 0x10800 && c <= 0x10fff) || (c >= 0x1e800 && c <= 0x1efff); }
static bool letter(uint32_t c) {
    hb_unicode_general_category_t g = hb_unicode_general_category(hb_unicode_funcs_get_default(), c);
    return g >= HB_UNICODE_GENERAL_CATEGORY_LOWERCASE_LETTER && g <= HB_UNICODE_GENERAL_CATEGORY_UPPERCASE_LETTER;
}

/// One character of the text.
typedef struct {
    uint32_t c;
    int u16;        // where it begins in UTF-16, which is what `reveal` counts
    bool head;      // begins a grapheme
    bool can;       // a line may begin here
    int word;       // counted from 0; -1 for a blank
    int part;       // a letter or word in animated text
    uint8_t level;  // even runs left to right
    Font *font;
    hb_script_t script;
    double width;   // in sizes, held by the first of a cluster
} Char;
typedef struct { Font *font; hb_codepoint_t id; int at; double x, y, dx, dy; } Glyph; // `at` is its first character; in sizes
typedef struct { int from, to, first, count; uint8_t level; } Run; // characters, glyphs in the order of the eye

// ---- Drawing --------------------------------------------------------------------------------

static void stamp(Art *a, const FT_Bitmap *b, double x, double y, double kx, double ky, float alpha, double turn, Point origin) { // k: art pixels per bitmap pixel
    double c = cos(turn), s = sin(turn);
    double mx = x + b->width * kx / 2 - origin.x, my = y + b->rows * ky / 2 - origin.y;
    double cx = origin.x + c * mx - s * my, cy = origin.y + s * mx + c * my;
    double rw = (fabs(c) * b->width * kx + fabs(s) * b->rows * ky) / 2;
    double rh = (fabs(s) * b->width * kx + fabs(c) * b->rows * ky) / 2;
    int x0 = (int)limit(floor(cx - rw), 0, a->w), x1 = (int)limit(ceil(cx + rw), 0, a->w);
    int y0 = (int)limit(floor(cy - rh), 0, a->h), y1 = (int)limit(ceil(cy + rh), 0, a->h);
    for (int j = y0; j < y1; j++) for (int i = x0; i < x1; i++) { // the mean of what lies under the pixel, at least one pixel wide
        double dx = i + .5 - origin.x, dy = j + .5 - origin.y;
        double u = (origin.x + c * dx + s * dy - x) / kx, v = (origin.y - s * dx + c * dy - y) / ky, rx = fmax(.5 / kx, .5), ry = fmax(.5 / ky, .5), sum[4] = { 0 }, area = 0;
        for (int q = (int)floor(v - ry); q < v + ry; q++) for (int p = (int)floor(u - rx); p < u + rx; p++) {
            double part = (fmin(p + 1, u + rx) - fmax(p, u - rx)) * (fmin(q + 1, v + ry) - fmax(q, v - ry));
            if (part <= 0) continue;
            area += part;
            if (p < 0 || q < 0 || p >= (int)b->width || q >= (int)b->rows) continue;
            const uint8_t *s = b->buffer + (ptrdiff_t)q * b->pitch + p * 4;
            for (int k = 0; k < 4; k++) sum[k] += s[k] * part;
        }
        uint8_t *d = a->px + ((size_t)j * (size_t)a->w + (size_t)i) * 4;
        double cover = alpha / area, rest = 1 - sum[3] * cover / 255;
        for (int k = 0; k < 3; k++) d[k] = (uint8_t)(sum[2 - k] * cover + d[k] * rest + .5);
        d[3] = (uint8_t)(sum[3] * cover + d[3] * rest + .5);
    }
}
/// Places a glyph `size` pixels high the way CoreGraphics does: .6 pixels wider and higher than its outline, less when
/// small, and on whole pixels, on fractions of one only when small.
static void draw_outline(Art *a, FT_Face face, FT_UInt id, double x, double y, double size, double turn, const uint8_t rgba[4]) {
    if (FT_Load_Glyph(face, id, FT_LOAD_NO_HINTING | FT_LOAD_NO_BITMAP) || face->glyph->format != FT_GLYPH_FORMAT_OUTLINE) return;
    FT_Outline *o = &face->glyph->outline;
    double nx = limit(ceil(100 / (3 * size)), 1, 5), ny = limit(ceil(25 / (3 * size)), 1, 5), fat = fmin(.6, size * .0316);
    FT_Outline_Embolden(o, lround(fat * 64)); // to the right and up
    if (turn) {
        FT_Fixed c = lround(cos(turn) * 65536), s = lround(sin(turn) * 65536);
        FT_Outline_Transform(o, &(FT_Matrix){ c, s, -s, c }); // FreeType's y axis runs up.
        nx = ny = 64;
    }
    FT_Outline_Translate(o, lround((floor(x * nx + 1e-6) / nx - fat / 2) * 64), lround(floor((a->h - y) * ny + 1e-6) / ny * 64));
    fill(a, o, rgba);
}
static void draw_glyph(Art *a, Font *f, FT_UInt id, double x, double y, double size, Point k, double turn, const uint8_t rgba[4]) {
    if (!(size > .001) || !rgba[3] || fabs(x) > 1000000 || fabs(y) > 1000000) return;
    FT_Face face = f->face;
    if (face->num_fixed_sizes && FT_HAS_COLOR(face)) { // pictures of emoji
        int best = 0;
        for (int i = 1; i < face->num_fixed_sizes; i++) if (face->available_sizes[i].y_ppem > face->available_sizes[best].y_ppem) best = i;
        double zoom = size * 64 / (double)face->available_sizes[best].y_ppem;
        if (!FT_Select_Size(face, best) && !FT_Load_Glyph(face, id, FT_LOAD_COLOR) && face->glyph->bitmap.pixel_mode == FT_PIXEL_MODE_BGRA) {
            stamp(a, &face->glyph->bitmap, x + face->glyph->bitmap_left * zoom * k.x, y - face->glyph->bitmap_top * zoom * k.y, zoom * k.x, zoom * k.y, (float)rgba[3] / 255, turn, (Point){ x, y });
            return;
        }
    }
    if (FT_Set_Char_Size(face, lround(size * k.x * 64), lround(size * k.y * 64), 72, 72)) return;
    FT_LayerIterator layers = { 0 };
    FT_Color *palette = NULL;
    FT_UInt layer, color;
    bool any = false;
    if (FT_HAS_COLOR(face) && !FT_Palette_Select(face, 0, &palette) && palette) while (FT_Get_Color_Glyph_Layer(face, id, &layer, &color, &layers)) {
        const FT_Color *c = palette + color;
        any = true;
        draw_outline(a, face, layer, x, y, size * k.y, turn, color == 0xffff ? rgba : (uint8_t[]){ c->red, c->green, c->blue, (uint8_t)(c->alpha * rgba[3] / 255) });
    }
    if (!any) draw_outline(a, face, id, x, y, size * k.y, turn, rgba);
}

// ---- Setting --------------------------------------------------------------------------------

static int decode(const char *s, Char *out) {
    int n = 0, u16 = 0;
    for (const uint8_t *p = (const uint8_t *)s; *p; n++) { // the reader of the JSON let only valid UTF-8 in
        int more = *p < 0x80 ? 0 : *p < 0xe0 ? 1 : *p < 0xf0 ? 2 : 3;
        uint32_t c = more == 0 ? *p : more == 1 ? *p & 31u : more == 2 ? *p & 15u : *p & 7u;
        for (p++; more-- && (*p & 0xc0) == 0x80; p++) c = c << 6 | (*p & 63u);
        out[n] = (Char){ .c = c, .u16 = u16 };
        u16 += c > 0xffff ? 2 : 1;
    }
    return n;
}

static void levels(Char *t, int n) { // which way each character runs, for one paragraph
    uint8_t base = 0;
    for (int i = 0; i < n; i++) if (rtl(t[i].c) || letter(t[i].c)) { base = rtl(t[i].c); break; }
    enum { LEFT, RIGHT, NUMBER, NEITHER };
    uint8_t *kind = zalloc((size_t)n + 1);
    int strong = base ? RIGHT : LEFT;
    for (int i = 0; i < n; i++) {
        uint32_t c = t[i].c;
        kind[i] = rtl(c) ? RIGHT : letter(c) ? LEFT : digit(c) ? NUMBER : NEITHER;
        if (kind[i] == NEITHER && i && kind[i - 1] == NUMBER && i + 1 < n && digit(t[i + 1].c) && in(c, ",.:/-+")) kind[i] = NUMBER;
        if (!t[i].head && i) kind[i] = kind[i - 1];
        if (kind[i] == LEFT || kind[i] == RIGHT) strong = kind[i];
        if (kind[i] == NUMBER && strong == LEFT) kind[i] = LEFT;
    }
    for (int i = 0; i < n;) {
        int end = i;
        while (end < n && kind[end] == NEITHER) end++;
        if (end > i) {
            int a = i ? kind[i - 1] : base, b = end < n ? kind[end] : base;
            uint8_t side = (a != LEFT) == (b != LEFT) ? a != LEFT : base;
            for (; i < end; i++) kind[i] = side ? RIGHT : LEFT;
        } else i++;
    }
    for (int i = 0; i < n; i++) t[i].level = kind[i] == RIGHT ? 1 : kind[i] == NUMBER ? 2 : base ? 2 : 0;
    free(kind);
}

typedef struct { Char *t; int n; Glyph *g; int count, room; Run *runs; int run_count, run_room; } Set;
static void shape(Set *s, int start, int end, const uint32_t *codes, bool kern) { // a paragraph
    hb_buffer_t *buf = hb_buffer_create();
    for (int i = start, stop; i < end; i = stop) {
        Char *c = s->t + i;
        for (stop = i + 1; stop < end && s->t[stop].font == c->font && s->t[stop].level == c->level && s->t[stop].script == c->script; stop++) {}
        hb_buffer_clear_contents(buf);
        hb_buffer_add_codepoints(buf, codes + start, end - start, (unsigned)(i - start), stop - i);
        hb_buffer_set_direction(buf, c->level & 1 ? HB_DIRECTION_RTL : HB_DIRECTION_LTR);
        hb_buffer_set_script(buf, c->script);
        hb_buffer_set_language(buf, hb_language_get_default());
        hb_shape(c->font->hb, buf, &(hb_feature_t){ HB_TAG('k', 'e', 'r', 'n'), 0, HB_FEATURE_GLOBAL_START, HB_FEATURE_GLOBAL_END }, kern ? 0 : 1);
        unsigned n;
        const hb_glyph_info_t *info = hb_buffer_get_glyph_infos(buf, &n);
        const hb_glyph_position_t *at = hb_buffer_get_glyph_positions(buf, &n);
        double unit = c->font->em / hb_face_get_upem(hb_font_get_face(c->font->hb));
        if (s->count + (int)n > s->room) {
            Glyph *more = zalloc((size_t)(s->room = (s->count + (int)n) * 2) * sizeof *more);
            if (s->count) memcpy(more, s->g, (size_t)s->count * sizeof *more);
            free(s->g);
            s->g = more;
        }
        if (s->run_count == s->run_room) {
            Run *more = zalloc((size_t)(s->run_room = s->run_room * 2 + 16) * sizeof *more);
            if (s->run_count) memcpy(more, s->runs, (size_t)s->run_count * sizeof *more);
            free(s->runs);
            s->runs = more;
        }
        s->runs[s->run_count++] = (Run){ i, stop, s->count, (int)n, c->level };
        for (unsigned k = 0; k < n; k++) {
            int first = start + (int)info[k].cluster;
            s->g[s->count++] = (Glyph){ c->font, info[k].codepoint, first, at[k].x_offset * unit, at[k].y_offset * unit, at[k].x_advance * unit, 0 };
            s->t[first].width += at[k].x_advance * unit;
        }
    }
    hb_buffer_destroy(buf);
}

typedef struct { int from, to; double width, y, down, up; } Line; // width without blanks at the end; y of the baseline
/// Fills lines of `width`, everything in canvas pixels. Returns the height.
static double wrap(const Set *s, double size, double tracking, double width, const Font *otherwise, Line *lines, int *count, double *widest) {
    double y = 0, after = 0;
    *count = 0;
    *widest = 0;
#define WIDTH(i) (s->t[i].width > 0 ? (s->t[i].width + tracking) * size : 0)
    for (int from = 0; from < s->n || (from == s->n && from && 0);) {
        int to = from, good = from;
        double x = 0;
        while (to < s->n && !newline(s->t[to].c)) {
            if (to > from && s->t[to].can) good = to;
            if (!blank(s->t[to].c) && x + WIDTH(to) > width + 1e-6 && to > from) break;
            x += WIDTH(to);
            to++;
        }
        if (to < s->n && !newline(s->t[to].c)) {
            if (good > from) to = good;
            else while (to > from + 1 && !(s->t[to].head && s->t[to].width > 0)) to--; // a word that is too long
        } else if (to < s->n) to += s->t[to].c == '\r' && to + 1 < s->n && s->t[to + 1].c == '\n' ? 2 : 1;
        int end = to;
        while (end > from && blank(s->t[end - 1].c)) end--;
        double w = 0, up = 0, down = 0, gap = 0;
        for (int i = from; i < end; i++) w += WIDTH(i);
        for (int i = from; i < to || i == from; i++) {
            const Font *f = i < s->n && s->t[i].font ? s->t[i].font : otherwise;
            double em = size * f->em / f->face->units_per_EM;
            if (!f->face->units_per_EM) continue; // only pictures
            up = fmax(up, f->face->ascender * em);
            down = fmax(down, -f->face->descender * em);
            gap = fmax(gap, (f->face->height - f->face->ascender + f->face->descender) * em);
        }
        y += after + round(up);
        lines[(*count)++] = (Line){ from, to, w, y, ceil(down - 1e-6), up };
        after = round(down) + round(gap);
        *widest = fmax(*widest, w);
        from = to;
    }
    return *count ? y + lines[*count - 1].down : 0;
}

// Shape and wrap once. Glyphs in a moving word or line share a pivot, even
// across fonts or writing directions. A revealed part keeps its original width.
typedef struct { double left, right; int line; } Span;
typedef struct { const Glyph *g; const uint8_t *color; int part, line; double x, y, pivot; } Letter;

static void moving_text(Art *a, const Text *t, const Line *lines, const Pose *poses, Letter *letters, int count, double size, double top) {
    enum { blurs = 6 };
    double most = fmax(num(get(get(t->animator, "in"), "blur"), 0), num(get(get(t->animator, "out"), "blur"), 0));
    most = limit(most, 0, 1000);
    bool clip = num(get(t->animator, "clip"), 0) != 0;
    for (int level = 0; level <= blurs; level++) {
        Art layer = { a->w, a->h, NULL };
        for (int i = 0; i < count; i++) {
            const Letter *l = letters + i;
            const Glyph *g = l->g;
            const Pose *p = poses + l->part;
            if (p->opacity <= 0 || p->scale <= 0) continue;
            int band = most > 0 ? (int)limit(round(sqrt(p->blur / most) * blurs), 0, blurs) : 0;
            if (band != level) continue;
            if (level && !layer.px) layer.px = zalloc((size_t)a->w * (size_t)a->h * 4);
            Art dest = level ? layer : *a;
            const Line *line = lines + l->line;
            double baseline = top + line->y;
            int start = 0;
            if (clip) {
                start = (int)limit(floor((baseline - line->up) * t->scale.y), 0, dest.h);
                dest.h = (int)limit(ceil((baseline + line->down) * t->scale.y), start, dest.h) - start;
                if (!dest.h) continue;
                dest.px += (size_t)start * (size_t)dest.w * 4;
            }
            double em = size * g->font->em, cap = .7 * em;
            FT_Face face = g->font->face;
            TT_OS2 *os2 = FT_Get_Sfnt_Table(face, ft_sfnt_os2);
            if (os2 && os2->version >= 2 && os2->sCapHeight > 0 && face->units_per_EM) cap = os2->sCapHeight * em / face->units_per_EM;
            double cx = l->pivot, cy = baseline - cap / 2, turn = p->rotation * PI / 180;
            double zoom = limit(p->scale / 100, 0, 100), dx = l->x - cx, dy = l->y - cy;
            double x = cx + p->x * size / 100 + zoom * (cos(turn) * dx - sin(turn) * dy);
            double y = cy + p->y * size / 100 + zoom * (sin(turn) * dx + cos(turn) * dy);
            uint8_t ink[4] = { l->color[0], l->color[1], l->color[2], (uint8_t)round(l->color[3] * p->opacity / 100) };
            draw_glyph(&dest, g->font, g->id, x * t->scale.x, y * t->scale.y - start, em * zoom, t->scale, turn, ink);
        }
        if (layer.px) {
            double sigma = limit(most * level * level / (blurs * blurs) * size / 100, 0, 300);
            blur_text(a, &layer, sigma * t->scale.y);
            free(layer.px);
        }
    }
}

double draw_text(Art *a, const Text *t) {
    size_t bytes = strlen(t->text);
    if (!bytes || (!t->line && (!(t->box.w > 0) || !(t->box.h > 0)))) return 0;
    type_begin();
    int weight = (int)limit(round(t->weight / 100) * 100, 100, 900);
    Font *font = main_font(t->font, weight);
    if (!font) { unlock(type_lock); return 0; }
    Set s = { .t = zalloc((bytes + 1) * sizeof *s.t) };
    s.n = decode(t->text, s.t);
    uint32_t *codes = zalloc((size_t)(s.n + 1) * sizeof *codes);
    int word = -1;
    hb_unicode_funcs_t *u = hb_unicode_funcs_get_default();
    for (int i = 0; i < s.n; i++) {
        Char *c = s.t + i;
        uint32_t prev = i ? s.t[i - 1].c : 0, before = i > 1 ? s.t[i - 2].c : 0;
        c->head = !i || !joins(before, prev, c->c);
        c->can = c->head && i && can_break(before, prev, c->c);
        if (!blank(c->c) && (!i || blank(prev))) word++;
        c->word = blank(c->c) ? -1 : word;
        codes[i] = newline(c->c) || c->c == '\t' ? ' ' : c->c;
        c->script = hb_unicode_script(u, c->c);
        bool common = c->script == HB_SCRIPT_COMMON || c->script == HB_SCRIPT_INHERITED || c->script == HB_SCRIPT_UNKNOWN;
        if (common && i) c->script = s.t[i - 1].script;
        else if (!common && i && (s.t[i - 1].script == HB_SCRIPT_COMMON || s.t[i - 1].script == HB_SCRIPT_UNKNOWN))
            for (int k = i - 1; k >= 0 && (s.t[k].script == HB_SCRIPT_COMMON || s.t[k].script == HB_SCRIPT_UNKNOWN); k--) s.t[k].script = c->script;
        if (c->head) {
            uint32_t wish = i + 1 < s.n ? s.t[i + 1].c : 0;
            bool color = wish == 0xfe0f || (wish != 0xfe0e && emoji(c->c));
            c->font = !color && (c->c < 32 || blank(c->c) || FT_Get_Char_Index(font->face, c->c)) ? font : fallback(c->c, weight, color, font);
        } else c->font = s.t[i - 1].font;
    }
    for (int i = 0, end; i < s.n; i = end) {
        for (end = i; end < s.n && !newline(s.t[end].c); end++) {}
        levels(s.t + i, end - i);
        if (end > i) shape(&s, i, end, codes, t->line || t->tracking != 0);
        if (end < s.n) end++;
    }

    // Fit to the box, preserving the requested size when the text fits at that size.
    Line *lines = zalloc((size_t)(s.n + 1) * sizeof *lines);
    int count = 0;
    double size = t->size, high = 0, widest;
    for (int pass = 0; pass < 10; pass++) {
        high = wrap(&s, size, t->tracking, t->line ? INFINITY : t->box.w, font, lines, &count, &widest);
        if (t->line || (high <= t->box.h && widest <= t->box.w) || size <= 1) break;
        if (pass < 9) size = fmax(1, size * limit(sqrt(t->box.h / fmax(high, 1)), .1, .94));
    }
    double room = t->line ? INFINITY : fmin(ceil(high) + 1, t->box.h), top = t->line ? t->box.y - lines[0].y : t->box.y + (t->box.h - room) / 2;

    // Hide complete graphemes, but keep them in the lines.
    int all = s.n ? s.t[s.n - 1].u16 + (s.t[s.n - 1].c > 0xffff ? 2 : 1) : 0, target = (int)round(t->reveal * all), visible = 0;
    for (int i = 1; i <= s.n; i++) if ((i == s.n || s.t[i].head) && (i == s.n ? all : s.t[i].u16) <= target) visible = i;

    if (t->hug && a && count) {
        double align = !strcmp(t->align, "left") ? 0 : !strcmp(t->align, "right") ? 1 : .5;
        double x = t->box.x + (t->box.w - widest) * align;
        double x0 = fmax(t->panel.x, x - size * .5), y0 = fmax(t->panel.y, top - size * .22);
        double x1 = fmin(t->panel.x + t->panel.w, x + widest + size * .5);
        double y1 = fmin(t->panel.y + t->panel.h, top + high + size * .22);
        // The panel draws a polygon, which takes the same FreeType lock. The
        // shaped runs are local and their fonts live for the whole process.
        unlock(type_lock);
        text_panel(a, t, (Box){ x0, y0, x1 - x0, y1 - y0 });
        type_begin();
    }
    Pose *poses = NULL;
    Letter *letters = NULL;
    Span *spans = NULL;
    int used = 0;
    if (a && t->animator && t->animator->type == J_DICT) {
        const char *by = str(get(t->animator, "by"));
        int n = 0;
        if (!strcmp(by, "line")) {
            for (int l = 0; l < count; l++) for (int i = lines[l].from; i < lines[l].to; i++) s.t[i].part = l;
            n = count;
        } else if (!strcmp(by, "word")) {
            for (int i = 0; i < s.n; i++) s.t[i].part = s.t[i].word;
            n = word + 1;
        } else {
            for (int i = 0; i < s.n; i++) {
                if (s.t[i].head && !blank(s.t[i].c)) n++;
                s.t[i].part = n - 1;
            }
        }
        poses = zalloc((size_t)n * sizeof *poses);
        if (animate(t->animator, n, t->ms, t->duration, poses)) {
            letters = zalloc((size_t)s.count * sizeof *letters);
            spans = zalloc((size_t)n * sizeof *spans);
        }
    }
    for (int l = 0; l < count && a; l++) {
        int first = used;
        const Line *line = lines + l;
        if (line->y + line->down > room + .01) break;
        // Runs of this line, in the order of the eye.
        int n = 0, highest = 0;
        Run *part = zalloc((size_t)(s.run_count + 1) * sizeof *part);
        for (int r = 0; r < s.run_count; r++) {
            int from = s.runs[r].from > line->from ? s.runs[r].from : line->from, to = s.runs[r].to < line->to ? s.runs[r].to : line->to;
            if (from >= to) continue;
            part[n++] = (Run){ from, to, s.runs[r].first, s.runs[r].count, s.runs[r].level };
            if (s.runs[r].level > highest) highest = s.runs[r].level;
        }
        for (int level = highest; level > 0; level--) for (int i = 0; i < n; i++) if (part[i].level >= level) {
            int end = i;
            while (end < n && part[end].level >= level) end++;
            for (int p = i, q = end - 1; p < q; p++, q--) { Run swap = part[p]; part[p] = part[q]; part[q] = swap; }
            i = end;
        }
        bool right = !strcmp(t->align, "right"), left = !strcmp(t->align, "left");
        double x = t->box.x + (t->box.w - line->width) * (left ? 0 : right ? 1 : .5);
        // Blanks at the end of the line hang out, on the left if that is where it ends.
        int end = line->to;
        while (end > line->from && blank(s.t[end - 1].c)) end--;
        for (int i = 0; i < n; i++) for (int k = part[i].first; k < part[i].first + part[i].count; k++) {
            const Glyph *g = s.g + k;
            if (g->at < part[i].from || g->at >= part[i].to || g->at >= end) continue;
            double size_x = x + g->x * size;
            const uint8_t *color = t->word >= 0 && s.t[g->at].word == t->word ? t->highlight : t->ink;
            if (g->at < visible && !blank(s.t[g->at].c)) {
                double y = top + line->y - g->y * size;
                int index = s.t[g->at].part;
                if (letters && index >= 0) {
                    Span *span = spans + index;
                    if (span->line != l + 1) *span = (Span){ INFINITY, -INFINITY, l + 1 };
                    span->left = fmin(span->left, size_x);
                    span->right = fmax(span->right, size_x + g->dx * size);
                    letters[used++] = (Letter){ g, color, index, l, size_x, y, 0 };
                } else draw_glyph(a, g->font, g->id, size_x * t->scale.x, y * t->scale.y, size * g->font->em, t->scale, 0, color);
            }
            x += g->dx * size + (g->dx > 0 ? t->tracking * size : 0);
        }
        for (int i = first; i < used; i++) {
            Span span = spans[letters[i].part];
            letters[i].pivot = (span.left + span.right) / 2;
        }
        free(part);
    }
    if (used) moving_text(a, t, lines, poses, letters, used, size, top);
    free(letters);
    free(spans);
    free(poses);
    unlock(type_lock);
    free(lines);
    free(codes);
    free(s.g);
    free(s.runs);
    free(s.t);
    return widest;
}
