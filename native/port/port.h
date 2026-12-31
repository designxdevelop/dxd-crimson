// The native side of Crimson on Linux and Windows. The Mac has its own in native/*.m, on Apple's frameworks.
// Media is read and written by the ffmpeg program; pictures, type and sound are put together here.
#pragma once
#include <stdatomic.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

// ---- Memory and text (sys.c) ----
void *zalloc(size_t bytes);
char *copy_str(const char *s);
char *format(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
typedef struct { char *p; size_t n, cap; } Buf;
void put(Buf *b, const void *data, size_t n);
void puts_(Buf *b, const char *s);
void putf(Buf *b, const char *fmt, ...) __attribute__((format(printf, 2, 3)));
void put_json(Buf *b, const char *s); // with quotes

// ---- Threads (sys.c) ----
typedef struct Lock Lock;
Lock *lock_new(void);
void lock(Lock *l);
void unlock(Lock *l);
void wait_on(Lock *l, int ms); // releases it while waiting; ms < 0 waits until wake_all
void wake_all(Lock *l);
void spawn_thread(void (*run)(void *), void *arg);
void once(atomic_int *state, void (*fn)(void)); // state starts at 0; every caller returns after fn is done
void sleep_ms(double ms);
double now_ms(void); // steady clock
int cores(void);
/// Calls `work(ctx, from, to)` on slices of [0, n), on all cores, and returns when all are done.
void parallel(int n, int least, void (*work)(void *ctx, int from, int to), void *ctx);

// ---- Files and programs (sys.c) ----
typedef struct { int64_t size, mtime_ms; bool dir; } FileInfo;
bool file_info(const char *path, FileInfo *out);
FILE *file_open(const char *path, const char *mode); // UTF-8 paths, never inherited by a program
bool make_dirs(const char *path);
bool make_dir(const char *path); // false when it exists
bool remove_file(const char *path);
bool replace_file(const char *from, const char *to);
char *cache_dir(void); // ends without a slash
char *program_path(void);
char *env(const char *name); // a copy, NULL when unset or empty
#ifdef _WIN32
wchar_t *wide(const char *utf8);
char *narrow(const wchar_t *w);
#endif
typedef struct Proc Proc;
enum { P_IN = 1, P_OUT = 2, P_ERR = 4 };
Proc *run(const char *const *argv, int pipes); // NULL when it cannot be started
bool proc_wait(Proc *p, int ms); // until there is something to read, or its end; false when nothing came for `ms`, unless that is below 0
size_t proc_read(Proc *p, void *dst, size_t n);  // fills dst unless the program is done
size_t proc_read_err(Proc *p, void *dst, size_t n, int ms); // what is there; 0 at the end, or when nothing came for `ms`, unless that is below 0
bool proc_write(Proc *p, const void *src, size_t n);
void proc_close_in(Proc *p);
void proc_kill(Proc *p);
bool proc_over(Proc *p); // whether it has ended by now
int proc_end(Proc *p); // waits, frees, returns the exit code
/// Runs a program and returns what it prints; NULL when it fails.
char *run_text(const char *const *argv, size_t *len);
void configure_tools(const char *encoder, const char *chrome);
const char *tool(const char *name); // "ffmpeg" or "ffprobe", from where FFMPEG_BIN is when it is set
bool ffmpeg_has(const char *list, const char *name); // in what it prints for "-encoders" or "-filters"
char *last_line(char *text); // the last one that says something
char *find_program(const char *name); // on the PATH; NULL when there is none
const char *browser(void); // a Chromium of some kind, NULL without one
/// Takes a picture of a page's upper left corner, at least w x h pixels, with what is behind it clear.
bool browser_picture(const char *url, const char *png, int w, int h);
char *file_url(const char *path);

// ---- JSON (json.c) ----
typedef enum { J_NULL, J_FALSE, J_TRUE, J_NUM, J_STR, J_LIST, J_DICT } JType;
typedef struct J { JType type; uint32_t count; const char *key; double num; const char *str; struct J *child, *next; } J;
typedef struct { J *root; void *blocks; } Doc;
#ifdef _WIN32
bool terminal(const char *dir, const J *args);
#endif
bool doc_read(Doc *d, const uint8_t *json, size_t len);
void doc_free(Doc *d);
const J *get(const J *d, const char *key);        // NULL unless d is a dict with that key
bool numeric(const J *v);                         // numbers and booleans
double num(const J *v, double fallback);
const char *str(const J *v);                      // "" unless a string
#define PI 3.14159265358979323846
static inline double limit(double x, double lo, double hi) { return x < lo ? lo : x > hi ? hi : x; }

// ---- Colors (color.c) ----
/// Everything is put together in linear light with Rec.2020 primaries; 1 is SDR white, 203 nits.
typedef enum { CURVE_SRGB, CURVE_PQ, CURVE_HLG } Curve;
typedef struct { bool hdr, hlg; } Range; // of the output
/// One upright picture as decoded, in its own colors.
typedef struct {
    int w, h, stride[4];
    const uint8_t *plane[4];  // Y Cb Cr A, or RGBA interleaved in plane 0 when `rgb`
    bool rgb, alpha, premultiplied;
    bool full;                // full range numbers
    bool light;               // pixels are mixed as light when it is scaled, not as numbers
    int depth, hs, vs;        // bits per sample; chroma subsampling shifts
    int matrix, primaries;    // 601, 709, 2020; primaries 525, 625, 709, 432 (P3), 2020
    Curve curve;
    double peak;              // brightest light in nits, for tone mapping
    double aspect;            // of a pixel
} Frame;
/// `c` holds three rows of sampled numbers as stored (0-1 after the depth is taken out), `alpha` coverage and alpha.
/// Writes n premultiplied linear pixels. The rows are changed.
void to_light(const Frame *f, Range range, float *const c[3], float *alpha, int n, float *rgba);
typedef enum { OUT_SRGB, OUT_PQ, OUT_HLG } Out;
/// n premultiplied linear pixels to display numbers 0-1, three rows. With `straight` the alpha is divided out.
void from_light(const float *rgba, int n, Out space, bool straight, float *const c[3]);
void srgb_light(const uint8_t rgba[4], float out[4]); // straight 8 bit color to one premultiplied pixel

// ---- Pictures (motion.c, type.c) ----
/// Premultiplied light in 4 floats per pixel; rows run down. The data begins at pixel (x, y) of its canvas.
typedef struct { int x, y, w, h; float *px; } Pic;
typedef struct { double x, y, w, h; } Box;
void pic_free(Pic *p);
/// What a clip comes in over, on its own clock, and how much of the clip is there already (0-1).
typedef struct { const Frame *source; const J *motion, *spec; double ms, amount; } Under;
typedef struct Reader Reader;
typedef struct { Reader *reader; double step; bool draft; } Exposure;
/// `source` and `under` may be NULL. All distances are relative to the canvas; time is in milliseconds. See docs/motion.md.
Pic composite(const Frame *source, int w, int h, const J *motion, const J *layers, double local_ms, double global_ms,
              bool transparent, Range range, const Under *under, Exposure exposure);

typedef struct { int w, h; uint8_t *px; } Art; // premultiplied sRGB, rows run down
typedef struct { double x, y; } Point;
/// A text part's offsets, scale, rotation, opacity and blur, in the units of the Motion editor.
typedef struct { double x, y, scale, rotation, opacity, blur; } Pose;
bool animate(const J *animator, int n, double ms, double duration, Pose *out);
typedef struct Text {
    const char *text, *font, *align;
    double size, weight, tracking, reveal; // canvas pixels, 100-900, share of size, 0-1
    int word;                              // highlighted, -1 for none
    uint8_t ink[4], highlight[4];
    Box box;                               // to fit into
    Point scale;                           // art pixels per canvas pixel
    const J *animator;
    double ms, duration;
    Box panel;
    uint8_t background[4];
    double radius;
    bool hug;
    bool line;                             // no box: lines as they are, the first with its baseline at box.y
} Text;
/// Returns the width of the widest line. Without art nothing is drawn.
double draw_text(Art *a, const Text *t);
void text_panel(Art *a, const Text *t, Box box);
void blur_text(Art *a, const Art *layer, double sigma);
char *font_path(const char *name, int weight); // the file of a font; NULL when this computer does not have it
void draw_polygon(Art *a, const Point *p, int n, const uint8_t rgba[4]);
/// Lines with round ends and corners, `radius` to each side; `counts` says how many points each has.
void draw_line(Art *a, const Point *p, const int *counts, int lines, bool closed, double radius, const uint8_t rgba[4]);
static inline void ink(uint8_t *p, const uint8_t rgba[4], float cover) { // over, in 8 bit numbers like CoreGraphics
    float a = (float)rgba[3] / 255 * cover, k = 1 - a;
    for (int i = 0; i < 3; i++) p[i] = (uint8_t)((float)rgba[i] * a + (float)p[i] * k + .5f);
    p[3] = (uint8_t)(255 * a + (float)p[3] * k + .5f);
}

// ---- Media (media.c) ----
typedef struct {
    int w, h, rotate;                 // as shown: rotation applied, pixels as stored
    double fps, duration, start;      // seconds; `start` is the file's time at 0 on the clip's clock
    double file_start;                // of what ffmpeg counts its -ss from
    bool video, audio, still, alpha, rgb, full;
    bool h264;
    int heavy;                        // which kind of footage that is hard to decode, from 1 on; 0 for all other
    int depth, hs, vs, matrix, primaries;
    Curve curve;
    double peak, aspect;
    char screen[96];                  // it was made on, in x265's words; empty when unknown
    int level[2];                     // MaxCLL and MaxFALL
    char pix[24];                     // what to ask ffmpeg for
    size_t bytes;                     // of one frame in that format
} Media;
bool media_probe(const char *path, Media *out);
/// A photo or drawing, upright; free plane 0. A drawing is made to cover w x h.
bool still_read(const char *path, double w, double h, Frame *out);
/// Pictures of a file, in or against the clock. Not for use by two threads at a time.
enum { WINDOW = 256, WHOLE = 1 << 20 };
/// Videos come smaller, so that no side is longer than `most`, and a graphics card may decode them. With 0 they come as they
/// are, and always from the processor: what is exported does not depend on a driver. With WHOLE VA-API may decode them, too.
Reader *reader_new(int most);
void reader_free(Reader *r);
/// As soon as `quit` is set, the reader gives up what it is at: reader_frame returns NULL, which is no error.
void reader_quits(Reader *r, const atomic_bool *quit);
/// A film in a layer stays open between pictures, separately from the main clip and every other layer.
const Frame *reader_layer(Reader *r, const J *layer, const char *path, double seconds);
void reader_finish_layers(Reader *r);
const char *reader_error(Reader *r); // NULL when all is well
bool reader_size(const Reader *r, int *w, int *h); // of the file that is open, as shown; false without one
/// The picture under `seconds`; the last one past the end. NULL with an empty path or on an error. To go backwards, `back`
/// says how many pictures to read and keep at a time, up to WINDOW: many are quicker in the end, few are there sooner.
const Frame *reader_frame(Reader *r, const char *path, double seconds, int back);
/// Whether that picture is at hand, or nearly so, without starting anew.
bool reader_near(const Reader *r, const char *path, double seconds);
double reader_first(const Reader *r); // where the first picture at hand begins
void frame_layout(const Media *m, const uint8_t *data, Frame *f);
Media media_sized(const Media *m, int w, int h); // the same, as ffmpeg hands it out when it is scaled
/// Where a clip's own clock stands, with speed changes. `past` is for a clip that runs on below a fade: it keeps the
/// speed it ended with.
double source_time(const J *clip, const J *motion, double local_ms, bool past);
double past_end(const J *clip, double ms); // so long after the end of a clip, on its clock
bool retimed(const J *motion);
const char *clip_path(const J *clip);

// ---- Finished pictures (render.c, card.c) ----
bool png_save(const char *path, int w, int h, const uint8_t *rgba); // straight alpha
void screen_pixels(const Pic *p, uint8_t *rgba, bool clear); // `clear` keeps the alpha, straight; else it is solid
/// Both return what went wrong. `cfg` is what bridges/title_card/render_card.js reads.
char *title_card(const J *cfg, const char *out);
char *photo_png(const char *path, const char *out, double most); // upright, no side longer than `most`; 0 keeps its size
/// A clip and its reader; `back` as for reader_frame.
typedef struct { Reader *r; const J *clip; int back; } Take;
/// What the viewer shows of the first clip: w x h pixels of RGBA, for a screen. Times in milliseconds, on the clip's clock
/// and the project's. The second one is the clip before it, or NULL.
void screen_picture(const Take takes[2], const J *layers, int w, int h, double local, double global, uint8_t *out);

// ---- The editor's window (player.c, sound.c, strip.c, desk.c, panel.c, capture.c) -------------
enum { SLOT_VIEWER = 1, SLOT_TIMELINE = 2 }; // see src/player.blood
bool show_pixels(int slot, const uint8_t *rgba, int w, int h); // only on the window's thread
void poke(void);       // wakes the window, which then asks crimson_av_pull what is new
void poke_media(void); // the same, and the timeline has more to show
void answer(char *json); // for src/panels.blood to read; takes the text
bool answered(void);
/// One file, or a folder without `types`, from the desktop's own dialog; NULL without one. `types` are the ends of names,
/// one space apart, and `kind` is what such files are. `why` says what went wrong when there is no dialog.
char *choose_one(const char *title, const char *button, const char *kind, const char *types, const char **why);
uint64_t crimson_av_preview(const uint8_t *json, size_t n, uint8_t *dst, size_t cap);
/// Keep the decoder for subsequent preview frames. The panel frees it when it closes.
uint64_t panel_preview(Reader **reader, const uint8_t *json, size_t n, uint8_t *dst, size_t cap);
void hear_signals(void); // Linux: from now on a signal closes the window, as its button does
void desk_open(void);
enum { SOUND_RATE = 48000 };
/// The sounds of an edit. Files are read in the background; until one is there it stays silent.
typedef struct Mix Mix;
Mix *mix_new(const J *edit);
void mix_drop(Mix *m);
void mix_into(Mix *m, double seconds, double speed, float *stereo, int n); // adds; forwards only
/// Keeps the sound card asking play_into (player.c) for more. Without a card a clock does it.
void speakers(bool on);
bool speakers_missing(void); // a clock can advance the timeline even without audio hardware
void play_into(float *stereo, int n); // holds silence before
/// The microphone, or what the computer plays, into a file of stereo samples with 16 bits. NULL and why when it cannot be.
typedef struct Ear Ear;
Ear *ear_open(bool computer, const char *path, const char **why);
void ear_begin(Ear *e); // from now on it is kept
void ear_close(Ear *e, double seconds); // which the file then has; e may be NULL
/// Recording the screen. `ask` is a RecorderCall of src/recorder.blood; what comes of it is told by answer().
uint64_t capture(const J *ask);
/// Keeps the screen on. Both on the same thread.
unsigned keep_awake(void);
void sleep_again(unsigned awake);
/// What people let Crimson see of their Wayland desktop: a connection to PipeWire, and there the node with the pictures.
typedef struct { int fd; uint32_t node; char *session; void *loop; unsigned heard; bool closed; } Share;
bool share_possible(void);
int share_screen(bool cursor, Share *s); // asks; 0 when they chose something, more when not, -1 when nobody can ask them
bool share_closed(Share *s); // they ended it in their desktop; from the thread that asked
void share_end(Share *s);
void share_cancel(void); // whoever is being asked now
