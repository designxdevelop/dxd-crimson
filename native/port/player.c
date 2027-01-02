// The player behind the viewer on Linux and Windows. The sound card is its clock. One thread puts pictures of a moderate
// size together, each one ahead of its time; another makes a good one wherever the playhead rests. The window takes them
// when crimson_av_pull is called. See src/player.blood.
#define _GNU_SOURCE
#include "port.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
extern uint64_t blood_ui_post_event(uint64_t host, uint64_t kind, uint64_t mods, int64_t a, int64_t b);
extern uint64_t blood_ui_clear_external_texture(uint64_t host, uint64_t slot);
extern uint64_t blood_ui_upload_external_pixels(uint64_t host, uint64_t slot, const uint8_t *pixels, uint64_t n, uint64_t w, uint64_t h, uint64_t row_bytes, uint64_t order);
#else
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <unistd.h>
extern uint64_t blood_linux_image(uint64_t host, uint64_t image, const uint8_t *rgba, uint64_t n, uint64_t w, uint64_t h);
#endif

// crimson_av_pull(): the playhead's frame in the low 32 bits, these above it.
#define PLAYING (1uLL << 32)
#define ENDED (1uLL << 33)
#define MEDIA (1uLL << 34)
#define REPLY (1uLL << 39)
#define QUIT (1uLL << 42)
#define AUDITION_DONE (1uLL << 43)
#define AUDITION_FAILED (1uLL << 44)

enum { MOVING = 1280, STILL = 1920, REST = 100, REVERSE_BATCH = 24, FRAME_CACHE_SLOTS = 32, FRAME_CACHE_BUDGET = 64 << 20 }; // bounded playback LRU cache (64 MiB max)
typedef struct { atomic_int refs; Doc doc; const J *clips, *layers; int w, h; double fps; int64_t frames; Mix *mix; } Edit;

typedef struct { uint8_t *px; int w, h; } Shot;
typedef struct { uint64_t gen; int64_t frame; int quality; uint64_t stamp; size_t bytes; Shot shot; } CacheEntry;
static CacheEntry g_cache[FRAME_CACHE_SLOTS];
static size_t g_cache_bytes;
static uint64_t g_cache_clock, g_edit_gen;

static void cache_clear_locked(void) {
    for (int i = 0; i < FRAME_CACHE_SLOTS; i++) {
        free(g_cache[i].shot.px);
        g_cache[i] = (CacheEntry){ .frame = -1 };
    }
    g_cache_bytes = 0;
}

static bool cache_get_locked(uint64_t gen, int64_t frame, int min_quality, Shot *out) {
    for (int i = 0; i < FRAME_CACHE_SLOTS; i++) {
        if (g_cache[i].shot.px && g_cache[i].gen == gen && g_cache[i].frame == frame && g_cache[i].quality >= min_quality) {
            g_cache[i].stamp = ++g_cache_clock;
            size_t n = g_cache[i].bytes;
            uint8_t *copy = malloc(n);
            if (!copy) return false;
            memcpy(copy, g_cache[i].shot.px, n);
            *out = (Shot){ copy, g_cache[i].shot.w, g_cache[i].shot.h };
            return true;
        }
    }
    return false;
}

static void cache_put_locked(uint64_t gen, int64_t frame, int quality, Shot s) {
    if (!s.px || s.w < 1 || s.h < 1) return;
    size_t n = (size_t)s.w * (size_t)s.h * 4;
    if (n > FRAME_CACHE_BUDGET / 2) return;
    int slot = -1;
    for (int i = 0; i < FRAME_CACHE_SLOTS; i++) {
        if (g_cache[i].shot.px && g_cache[i].gen == gen && g_cache[i].frame == frame) { slot = i; break; }
    }
    while (slot < 0 && g_cache_bytes + n > FRAME_CACHE_BUDGET) {
        int oldest = -1;
        for (int i = 0; i < FRAME_CACHE_SLOTS; i++) {
            if (g_cache[i].shot.px && (oldest < 0 || g_cache[i].stamp < g_cache[oldest].stamp)) oldest = i;
        }
        if (oldest < 0) break;
        g_cache_bytes -= g_cache[oldest].bytes;
        free(g_cache[oldest].shot.px);
        g_cache[oldest] = (CacheEntry){ .frame = -1 };
    }
    if (slot < 0) {
        int oldest = 0;
        for (int i = 0; i < FRAME_CACHE_SLOTS; i++) {
            if (!g_cache[i].shot.px) { slot = i; break; }
            if (g_cache[i].stamp < g_cache[oldest].stamp) oldest = i;
        }
        if (slot < 0) slot = oldest;
    }
    uint8_t *copy = malloc(n);
    if (!copy) return;
    memcpy(copy, s.px, n);
    if (g_cache[slot].shot.px) {
        g_cache_bytes -= g_cache[slot].bytes;
        free(g_cache[slot].shot.px);
    }
    g_cache[slot] = (CacheEntry){ .gen = gen, .frame = frame, .quality = quality, .stamp = ++g_cache_clock, .bytes = n, .shot = { copy, s.w, s.h } };
    g_cache_bytes += n;
}

static uint64_t g_host;
static Lock *g_lock;             // for all that follows
static Edit *g_edit;
static double g_rate;            // 1 is real time, 0 rests
static double g_base, g_next, g_mark, g_span; // the last buffer: its frames from and to, when it was asked for, how long it is
static double g_hold;            // the clock waits for a picture until then
static double g_asked, g_fine;   // when the playhead was put to rest somewhere, and the last time that a good picture was made for it
static bool g_jump, g_alone;     // the hand was still before the last seek; its good picture comes first, and at once
static atomic_bool g_drop_good, g_drop_next; // what a decoder is at is of no use any more: a good picture, getting ready to play
static unsigned g_serial;        // counts loads and seeks
static bool g_blank, g_ended, g_fade_in, g_fade_out; // blank: a new edit, and nobody has said yet where to look
static struct { unsigned serial; int64_t frame; } g_shown = { .frame = -1 };
static Shot g_ready;             // for the window to take
static atomic_bool g_media, g_quit;
typedef struct { float *samples; size_t at, count; } Audition;
static Audition g_audition;
static atomic_uint_fast64_t g_audio_levels;

static void meter_stereo(const float *out, int n) {
    if (!out || n <= 0) {
        atomic_store_explicit(&g_audio_levels, 0, memory_order_relaxed);
        return;
    }
    float pl = 0.0f, pr = 0.0f;
    double sl = 0.0, sr = 0.0;
    for (int i = 0; i < n; i++) {
        float l = fabsf(out[i * 2]);
        float r = fabsf(out[i * 2 + 1]);
        if (l > pl) pl = l;
        if (r > pr) pr = r;
        sl += (double)l * (double)l;
        sr += (double)r * (double)r;
    }
    float rl = sqrtf((float)(sl / (double)n));
    float rr = sqrtf((float)(sr / (double)n));
    uint64_t qpl = (uint64_t)limit(round(pl * 65535.0), 0.0, 65535.0);
    uint64_t qpr = (uint64_t)limit(round(pr * 65535.0), 0.0, 65535.0);
    uint64_t qrl = (uint64_t)limit(round(rl * 65535.0), 0.0, 65535.0);
    uint64_t qrr = (uint64_t)limit(round(rr * 65535.0), 0.0, 65535.0);
    uint64_t packed = qpl | (qpr << 16) | (qrl << 32) | (qrr << 48);
    atomic_store_explicit(&g_audio_levels, packed, memory_order_relaxed);
}

uint64_t crimson_av_levels(void) {
    return atomic_load_explicit(&g_audio_levels, memory_order_relaxed);
}

static void drop(Edit *e) {
    if (!e || atomic_fetch_sub(&e->refs, 1) != 1) return;
    mix_drop(e->mix);
    doc_free(&e->doc);
    free(e);
}
static Edit *hold(Edit *e) { atomic_fetch_add(&e->refs, 1); return e; }

// ---- The window -----------------------------------------------------------------------------

#ifdef _WIN32
// Windows cannot watch a pipe. The window takes this event as if descriptor 3 had something to read.
static atomic_bool g_posted;
void poke(void) { if (!atomic_exchange(&g_posted, true)) blood_ui_post_event(g_host, 0x4001, 0, 3, 0); }
static uint64_t begin_poking(void) { return 3; }
static void take_pokes(void) { atomic_store(&g_posted, false); }
bool show_pixels(int slot, const uint8_t *rgba, int w, int h) {
    return blood_ui_upload_external_pixels(g_host, (uint64_t)slot, rgba, (uint64_t)w * (uint64_t)h * 4, (uint64_t)w, (uint64_t)h, (uint64_t)w * 4, 0) == 1;
}
#else
static int g_pipe[2] = { -1, -1 };
void poke(void) { if (g_pipe[1] >= 0) (void)!write(g_pipe[1], "", 1); } // a full pipe already wakes the reader
static uint64_t begin_poking(void) { return g_pipe[0] >= 0 || pipe2(g_pipe, O_NONBLOCK | O_CLOEXEC) == 0 ? (uint64_t)g_pipe[0] : 0; }
static void take_pokes(void) { char some[256]; while (read(g_pipe[0], some, sizeof some) > 0) {} }

// The end of a session, `kill` or Ctrl-C: the window closes as if by its button, so it saves first. Each signal is caught
// only once: a second one ends an editor that hangs, or that stays open because it cannot save.
static void close_soon(int sig) {
    int e = errno;
    if (g_pipe[1] < 0) raise(sig); // no window yet, and nothing to save
    atomic_store(&g_quit, true);
    poke();
    errno = e;
}
void hear_signals(void) {
    struct sigaction was, now = { .sa_handler = close_soon, .sa_flags = SA_RESETHAND | SA_RESTART };
    for (const int *s = (int[]){ SIGTERM, SIGINT, SIGHUP, 0 }; *s; s++)
        if (sigaction(*s, NULL, &was) == 0 && was.sa_handler != SIG_IGN) sigaction(*s, &now, NULL); // nohup has turned one off
}
bool show_pixels(int slot, const uint8_t *rgba, int w, int h) {
    return blood_linux_image(g_host, 0x80000000u | (unsigned)slot, rgba, (uint64_t)w * (uint64_t)h * 4, (uint64_t)w, (uint64_t)h) != 0;
}
#endif
void poke_media(void) {
    atomic_store(&g_media, true);
    poke();
}

// ---- The clock ------------------------------------------------------------------------------

/// The playhead in frames. The card asks for a buffer at a time; in between it moves on by itself. With the lock held.
static double position(void) {
    return g_span > 0 ? g_base + (g_next - g_base) * limit((now_ms() - g_mark) / g_span, 0, 1) : g_next;
}
static void put_head(double at) {
    g_base = g_next = at;
    g_span = 0;
}
static int64_t frame_of(const Edit *e, double at) { return (int64_t)limit(floor(at + 1e-6), 0, (double)(e->frames - 1)); }

// The preview borrows the speakers, never the timeline clock. Only the window
// allocates or frees samples. The callback copies one buffer under the player's lock.
static void interrupt_audition(void) {
    if (g_audition.at < g_audition.count) {
        g_audition.at = g_audition.count;
        poke();
    }
}

uint64_t crimson_av_audition(const float *samples, size_t count) {
    if (!g_lock) return count == 0;
    if (!count) {
        lock(g_lock);
        interrupt_audition();
        unlock(g_lock);
        return 1;
    }
    if (!samples || count % 2 || count > 16 * SOUND_RATE * 2) return 0;
    float *copy = malloc(count * sizeof(float));
    if (!copy) return 0;
    memcpy(copy, samples, count * sizeof(float));
    lock(g_lock);
    if (g_rate != 0) {
        unlock(g_lock);
        free(copy);
        return 0;
    }
    float *old = g_audition.samples;
    g_audition = (Audition){ .samples = copy, .count = count };
    g_fade_out = false;
    unlock(g_lock);
    free(old);
    speakers(true);
    return 1;
}

void play_into(float *out, int n) {
    lock(g_lock);
    if (g_audition.at < g_audition.count && !speakers_missing()) {
        const size_t requested = (size_t)n * 2;
        size_t take = requested;
        if (take > g_audition.count - g_audition.at) take = g_audition.count - g_audition.at;
        memcpy(out, g_audition.samples + g_audition.at, take * sizeof(float));
        if (take < requested) memset(out + take, 0, (requested - take) * sizeof(float));
        g_audition.at += take;
        bool finished = g_audition.at == g_audition.count;
        unlock(g_lock);
        meter_stereo(out, n);
        if (finished) poke();
        return;
    }
    double now = now_ms(), rate = g_rate, from = g_next;
    bool runs = g_edit && rate != 0 && now >= g_hold, out_ = !runs && g_edit && g_fade_out, in = runs && g_fade_in;
    Edit *e = runs || out_ ? hold(g_edit) : NULL;
    g_fade_out = false;
    if (runs) {
        double to = from + rate * e->fps * n / SOUND_RATE;
        g_fade_in = false;
        g_base = from;
        g_next = limit(to, 0, (double)e->frames);
        g_mark = now;
        g_span = n * 1000. / SOUND_RATE;
        if (to >= (double)e->frames) {
            g_ended = true;
            g_rate = 0;
            put_head((double)e->frames);
            g_asked = now - REST;
            wake_all(g_lock);
        }
    }
    unlock(g_lock);
    if (!e) {
        atomic_store_explicit(&g_audio_levels, 0, memory_order_relaxed);
        return;
    }
    // Backwards and at several times the speed there is nothing to understand.
    if (out_) {
        if (n > 240) n = 240;
        rate = 1;
    }
    if (rate > 0 && rate <= 2) mix_into(e->mix, from / e->fps, rate, out, n);
    if (in || out_) for (int i = 0; i < n && i < 240; i++) for (int k = 0; k < 2; k++) out[i * 2 + k] *= (float)(in ? i : n - i) / 240; // no clicks
    meter_stereo(out, n);
    if (runs && (floor(from) != floor(from + rate * e->fps * n / SOUND_RATE) || g_ended)) poke();
    drop(e);
}

// ---- The pictures ---------------------------------------------------------------------------

// What comes next is read while the pictures before it are still being shown: the beginning of the next clip, or when the
// footage runs backwards, the stretch before the one at hand.
static struct { Lock *l; Reader *r; char *path; double at; int back; enum { IDLE, WANTED, WORKING, DONE } state; } g_spare;
static void read_ahead(void *unused) {
    (void)unused;
    lock(g_spare.l);
    for (;;) {
        if (g_spare.state != WANTED) { wait_on(g_spare.l, -1); continue; }
        g_spare.state = WORKING;
        unlock(g_spare.l);
        reader_frame(g_spare.r, g_spare.path, g_spare.at, g_spare.back);
        lock(g_spare.l);
        g_spare.state = DONE;
        wake_all(g_spare.l);
    }
}
static void prepare(const char *path, double at, int back) {
    lock(g_spare.l);
    if (*path && g_spare.state != WORKING && !(g_spare.path && !strcmp(g_spare.path, path) && g_spare.at == at && !g_spare.back == !back)) {
        free(g_spare.path);
        g_spare.path = copy_str(path);
        g_spare.at = at;
        g_spare.back = back;
        g_spare.state = WANTED;
        wake_all(g_spare.l);
    }
    unlock(g_spare.l);
}

static const J *motion_of(const J *clip) { const J *m = get(clip, "motion"); return m && m->type == J_DICT ? m : NULL; }
/// Whether the footage runs backwards while the playhead goes `way`.
static bool runs_back(const J *clip, int way) {
    const J *v = get(motion_of(clip), "reverse");
    return (way < 0) != (v && (v->type == J_TRUE || (v->type == J_NUM && v->num != 0)));
}
typedef struct { Reader *r; double used; } Own;
/// The reader that is closest to a picture. Two of them take turns, as two clips can come from the same file. `busy` is
/// already in use for this picture.
static Reader *reader_for(Own own[2], const char *path, double at, bool back, const Reader *busy) {
    Own *o = own[0].r != busy && (own[0].used <= own[1].used || own[1].r == busy) ? &own[0] : &own[1];
    bool close_by = false;
    for (int i = 0; i < 2 && !close_by; i++) if (own[i].r != busy && (close_by = reader_near(own[i].r, path, at))) o = &own[i];
    // Reading on to a later place of the same file takes longer than what was read ahead for it.
    if (!close_by || (!back && at > reader_first(o->r) + .1)) {
        lock(g_spare.l);
        if (g_spare.path && !strcmp(g_spare.path, path) && (back || !g_spare.back) && at < g_spare.at + .5 && at > g_spare.at - (g_spare.back ? g_spare.back / 24. : .5)) {
            while (g_spare.state != DONE) wait_on(g_spare.l, -1);
            if (reader_near(g_spare.r, path, at)) {
                // Backwards the batch that was shown makes place, so that only two of them take up memory.
                for (int i = 0; i < 2 && back; i++) if (own[i].r != busy && own[i].used > o->used) o = &own[i];
                Reader *mine = o->r;
                o->r = g_spare.r;
                g_spare.r = mine;
                g_spare.state = IDLE;
                free(g_spare.path);
                g_spare.path = NULL;
            }
        }
        unlock(g_spare.l);
    }
    o->used = now_ms();
    return o->r;
}

/// The clip at a frame, the one before it and where it begins; NULL when there is none.
static const J *clip_at(const Edit *e, int64_t frame, const J **before, double *begin) {
    *begin = 0;
    *before = NULL;
    for (const J *c = e->clips ? e->clips->child : NULL; c; *before = c, c = c->next) {
        double len = num(get(c, "len"), 0);
        if ((double)frame < *begin + len) return c;
        *begin += len;
    }
    return NULL;
}
static Shot shot_new(const Edit *e, double most) {
    double k = fmin(1, most / fmax(e->w, e->h));
    Shot s = { NULL, (int)fmax(1, round(e->w * k)), (int)fmax(1, round(e->h * k)) };
    s.px = zalloc((size_t)s.w * (size_t)s.h * 4);
    return s;
}
/// The picture of the edit at a frame, while the playhead goes `way`; without pixels when no clip is there.
static Shot draw(Own own[2], const Edit *e, int64_t frame, int way, double rate) {
    double begin, ms = 1000 / e->fps;
    const J *before, *clip = clip_at(e, frame, &before, &begin), *motion = motion_of(clip), *next = way < 0 ? before : clip ? clip->next : NULL;
    if (!clip) return (Shot){ 0 };
    const char *path = clip_path(clip);
    // A backward seek at rest needs one picture, not the whole reverse-playback buffer.
    bool back = rate != 0 && runs_back(clip, way);
    double len = num(get(clip, "len"), 0), local = ((double)frame - begin) * ms, fade = num(get(clip, "fade_ms"), 0), at = source_time(clip, motion, local, false);
    Reader *r = reader_for(own, path, at, back, NULL);
    Take takes[2] = { { r, clip, back ? REVERSE_BATCH : 0 }, { NULL, before, rate != 0 && before && runs_back(before, way) ? REVERSE_BATCH : 0 } };
    if (before && local < fade) takes[1].r = reader_for(own, clip_path(before), source_time(before, motion_of(before), past_end(before, local), true), takes[1].back, r);
    Shot s = shot_new(e, MOVING);
    screen_picture(takes, e->layers, s.w, s.h, local, (double)frame * ms, s.px);
    if (rate == 0) return s;
    // Backwards, the clip before shows as soon as this one begins to fade.
    double left = way < 0 ? local - fade : len * ms - local, end = source_time(clip, motion, way < 0 ? 0 : (len - 1) * ms, false), first = reader_first(r);
    // Each batch decodes from the key frame before it, up to ten seconds back. It has to last until the next one is there,
    // but the first one after a rest is a short one, to be there soon.
    if (back && first > end + .001) prepare(path, first - .0015, (int)(REVERSE_BATCH * (at - first > .3 ? fmax(1, fabs(rate)) : 1))); // see EARLY in media.c
    else if (next && left >= 0 && left < 1500 * fmax(1, fabs(rate)))
        prepare(clip_path(next), way < 0 ? source_time(next, motion_of(next), past_end(next, fade - ms), true) : source_time(next, motion_of(next), 0, false), runs_back(next, way) ? REVERSE_BATCH : 0);
    return s;
}
/// Whether a picture of the edit can be made soon, without starting ffmpeg anew.
static bool at_hand(const Own own[2], const Edit *e, int64_t frame) {
    double begin;
    const J *before, *clip = clip_at(e, frame, &before, &begin);
    if (!clip || !*clip_path(clip)) return true;
    double at = source_time(clip, motion_of(clip), ((double)frame - begin) * 1000 / e->fps, false);
    return reader_near(own[0].r, clip_path(clip), at) || reader_near(own[1].r, clip_path(clip), at);
}
static void show(Shot s) { // with the lock held
    free(g_ready.px);
    g_ready = s;
    poke();
}

static void make_pictures(void *unused) {
    (void)unused;
    Own own[2] = { { reader_new(MOVING), 0 }, { reader_new(MOVING), 0 } };
    for (int i = 0; i < 2; i++) reader_quits(own[i].r, &g_drop_next);
    double cost = 15; // ms for one picture
    int way = 1;
    lock(g_lock);
    for (;;) {
        Edit *e = g_edit;
        if (!e || g_blank) { wait_on(g_lock, -1); continue; }
        double now = now_ms(), rate = g_rate, at = position();
        unsigned serial = g_serial;
        bool fresh = g_shown.serial != serial, moves = rate != 0 && now >= g_hold;
        int64_t want = frame_of(e, at);
        way = rate > 0 ? 1 : rate < 0 ? -1 : want > g_shown.frame ? 1 : want < g_shown.frame ? -1 : way;
        if (moves && !fresh) { // made ahead, and in time
            want = frame_of(e, at + rate * e->fps * cost / 1000);
            if ((want - g_shown.frame) * way <= 0) want = g_shown.frame + way;
            if (want < 0 || want >= e->frames) { wait_on(g_lock, 10); continue; }
        } else if (rate == 0) {
            if (!fresh && g_shown.frame == want) { wait_on(g_lock, -1); continue; }
            // Two at once would each take longer than the good picture alone. This reader follows, to be ready to play.
            if (g_jump && g_fine != g_asked && !at_hand(own, e, want)) {
                g_alone = true;
                wake_all(g_lock);
            }
            g_jump = false;
            if (g_alone && g_fine != g_asked) { wait_on(g_lock, -1); continue; }
        } else if (!fresh) { // waits for its picture, which is there
            g_hold = 0;
            continue;
        }
        atomic_store(&g_drop_next, false);
        uint64_t gen = g_edit_gen;
        Shot cached = { 0 };
        bool hit = (rate == 0) && cache_get_locked(gen, want, 0, &cached);
        hold(e);
        unlock(g_lock);
        Shot s = hit ? cached : draw(own, e, want, way, rate);
        lock(g_lock);
        bool dropped = atomic_load(&g_drop_next);
        if (!hit && s.px && !dropped && g_edit == e && g_edit_gen == gen) cache_put_locked(gen, want, 0, s);
        if (moves && !fresh) cost = cost * .8 + fmin(now_ms() - now, 200) * .2; // the first one waited for ffmpeg
        // Nothing sounds backwards, so there the clock waits for a late batch. Otherwise it leaves out what the batch is for.
        if (rate < 0 && !dropped && g_edit == e && g_serial == serial && g_rate == rate && (position() - (double)want) / (rate * e->fps) > .1) put_head((double)want + 1);
        while (moves && !fresh && g_edit == e && g_serial == serial && g_rate == rate) {
            double left = ((double)(want + (way < 0)) - position()) / (rate * e->fps) * 1000; // backwards a frame begins at its end
            if (left <= 0) break; // never early: whoever takes the picture reads the clock with it
            wait_on(g_lock, (int)left + 1);
        }
        // A picture for a place the playhead has left is still better than an older one, unless it was made ahead.
        bool good = g_edit == e && !dropped && (rate == 0 || (g_serial == serial && g_rate == rate) || frame_of(e, position()) == want);
        if (good || (!s.px && g_edit == e)) {
            g_shown.serial = serial;
            g_shown.frame = want;
        }
        if (good && s.px && !(g_rate == 0 && g_fine == g_asked)) {
            show(s);
            s.px = NULL;
        }
        if (g_serial == serial && !dropped) g_hold = 0;
        free(s.px);
        drop(e);
    }
}

/// Where the playhead rests, the picture is made again from the file as it is, and as large as a screen shows it.
static void make_good(void *unused) {
    (void)unused;
    Reader *r[2] = { reader_new(WHOLE), reader_new(WHOLE) };
    for (int i = 0; i < 2; i++) reader_quits(r[i], &g_drop_good);
    lock(g_lock);
    for (;;) {
        Edit *e = g_edit;
        double asked = g_asked, left = g_alone ? 0 : asked + REST - now_ms(), begin;
        if (!e || g_blank || g_rate != 0 || g_fine == asked) { wait_on(g_lock, -1); continue; }
        if (left > 0) { wait_on(g_lock, (int)left + 1); continue; }
        int64_t frame = frame_of(e, position());
        uint64_t gen = g_edit_gen;
        Shot cached_good = { 0 };
        bool hit_good = cache_get_locked(gen, frame, 1, &cached_good);
        atomic_store(&g_drop_good, false);
        hold(e);
        unlock(g_lock);
        Shot s = hit_good ? cached_good : (Shot){ 0 };
        if (!hit_good) {
            const J *before, *clip = clip_at(e, frame, &before, &begin);
            double ms = 1000 / e->fps;
            if (clip) {
                double local = ((double)frame - begin) * ms;
                int k = reader_near(r[1], clip_path(clip), source_time(clip, motion_of(clip), local, false));
                s = shot_new(e, STILL);
                screen_picture((Take[2]){ { r[k], clip, 0 }, { r[!k], before, 0 } }, e->layers, s.w, s.h, local, (double)frame * ms, s.px);
            }
        }
        lock(g_lock);
        bool dropped_good = atomic_load(&g_drop_good);
        if (!hit_good && s.px && !dropped_good && g_edit == e && g_edit_gen == gen && g_asked == asked && g_rate == 0) {
            cache_put_locked(gen, frame, 1, s);
        }
        if (g_edit == e && g_asked == asked && g_rate == 0 && !dropped_good) {
            g_fine = asked;
            wake_all(g_lock);
            if (s.px) show(s);
        } else free(s.px);
        drop(e);
    }
}

// ---- What the editor asks for ---------------------------------------------------------------

uint64_t crimson_av_open(uint64_t host) {
#ifdef _WIN32
    if (!host) return blood_ui_clear_external_texture(g_host, SLOT_VIEWER); // the window closes: waits until its pictures are through
#endif
    g_host = host;
    if (!g_lock) {
        g_lock = lock_new();
        g_spare.l = lock_new();
        g_spare.r = reader_new(MOVING);
        reader_quits(g_spare.r, &g_drop_next); // it takes turns with those of make_pictures
        spawn_thread(make_pictures, NULL);
        spawn_thread(make_good, NULL);
        spawn_thread(read_ahead, NULL);
        desk_open();
    }
    return begin_poking();
}

uint64_t crimson_av_load(const uint8_t *json, size_t n) {
    Doc d;
    if (!g_lock || !doc_read(&d, json, n)) return 0;
    Edit *e = zalloc(sizeof *e);
    *e = (Edit){ .refs = 1, .doc = d, .clips = get(d.root, "video"), .layers = get(d.root, "layers"), .w = (int)num(get(d.root, "w"), 0), .h = (int)num(get(d.root, "h"), 0),
        .fps = fmax(1, num(get(d.root, "fps"), 0)), .frames = (int64_t)num(get(d.root, "frames"), 0) };
    e->mix = mix_new(d.root);
    if (e->frames < 1 || e->w < 2 || e->h < 2) { drop(e); e = NULL; }
    lock(g_lock);
    interrupt_audition();
    Edit *old = g_edit;
    g_edit = e;
    g_edit_gen++;
    cache_clear_locked();
    g_serial++;
    g_blank = true;
    g_ended = false;
    g_rate = g_hold = 0;
    put_head(0);
    free(g_ready.px);
    g_ready.px = NULL;
    unlock(g_lock);
    drop(old);
    return 1;
}

uint64_t crimson_av_seek(uint64_t frame) {
    if (!g_lock) return 0;
    lock(g_lock);
    interrupt_audition();
    if (g_edit) put_head((double)frame_of(g_edit, (double)frame) + .001); // a hair past the edge
    g_serial++;
    g_blank = g_ended = g_alone = false;
    g_jump = now_ms() - g_asked > 150;
    atomic_store(&g_drop_good, true);
    atomic_store(&g_drop_next, g_rate == 0 && (g_jump || g_fine == g_asked));
    g_asked = now_ms();
    if (g_rate != 0) { g_hold = g_asked + 500; g_fade_in = true; }
    wake_all(g_lock);
    unlock(g_lock);
    return 1;
}

// `percent` is the speed times 100; 0 pauses, less plays backwards.
uint64_t crimson_av_play(int64_t percent) {
    if (!g_lock) return 0;
    lock(g_lock);
    interrupt_audition();
    double rate = g_edit ? (double)percent / 100 : 0, now = now_ms();
    if (rate == 0 && g_rate != 0) {
        atomic_store_explicit(&g_audio_levels, 0, memory_order_relaxed);
        put_head(position());
        g_fade_out = g_rate == 1;
        g_asked = now - REST / 2.;
        free(g_ready.px); // of a later place
        g_ready.px = NULL;
    } else if (rate != 0 && g_rate == 0) {
        g_fade_in = true;
        if (g_shown.serial != g_serial) g_hold = now + 500;
    }
    if (rate != 0) {
        atomic_store(&g_drop_good, true);
        if (rate < 0 && g_rate == 0 && g_fine == g_asked && g_shown.serial != g_serial) atomic_store(&g_drop_next, true); // it was to go forwards
        g_alone = false;
    }
    g_rate = rate;
    g_blank = false;
    bool ok = g_edit;
    wake_all(g_lock);
    unlock(g_lock);
    speakers(rate != 0);
    return ok;
}

uint64_t crimson_av_pull(void) {
    if (!g_lock) return 0;
    take_pokes();
    lock(g_lock);
    uint64_t flags = (g_rate != 0 ? PLAYING : 0) | (g_ended ? ENDED : 0);
    float *finished = NULL;
    if (g_audition.samples && (g_audition.at == g_audition.count || speakers_missing())) {
        if (g_audition.at < g_audition.count) flags |= AUDITION_FAILED;
        finished = g_audition.samples;
        g_audition = (Audition){0};
        flags |= AUDITION_DONE;
    }
    uint64_t frame = g_edit ? (uint64_t)frame_of(g_edit, position()) : 0;
    // Silent shuttle has no audio to follow. Keep its clock and a split on the visible frame
    // while the next reverse batch decodes. The internal clock still sets the playback rate.
    if ((g_rate < 0 || g_rate > 2) && g_shown.serial == g_serial && g_shown.frame >= 0)
        frame = (uint64_t)g_shown.frame;
    Shot s = g_ready;
    g_ready.px = NULL;
    g_ended = false;
    unlock(g_lock);
    if (finished) {
        if (!(flags & PLAYING)) speakers(false);
        free(finished);
    }
    if (s.px) show_pixels(SLOT_VIEWER, s.px, s.w, s.h);
    free(s.px);
    if (atomic_exchange(&g_media, false)) flags |= MEDIA;
    if (answered()) flags |= REPLY;
    if (atomic_exchange(&g_quit, false)) flags |= QUIT;
    return flags | frame;
}

uint64_t crimson_av_voice(const uint8_t *a, size_t n, const uint8_t *k, size_t m, uint8_t *o, size_t c) { return 0; }
uint64_t crimson_av_recent(uint8_t *o, size_t c) { return 0; } // src/documents.blood remembers them itself
uint64_t crimson_av_key(const uint8_t *a, size_t n, uint8_t *o, size_t c) { return 0; }
uint64_t crimson_av_inset(void) { return 0; } // the window's own buttons are above it, not in it
uint64_t crimson_av_fill(void) { return 0; }
uint64_t crimson_av_is_app(void) {
#ifdef _WIN32
    // Crimson.exe is the app, crimson.exe the same program for a console.
    const uint8_t *me = (const uint8_t *)GetModuleHandleW(NULL);
    const IMAGE_NT_HEADERS *head = (const void *)(me + ((const IMAGE_DOS_HEADER *)me)->e_lfanew);
    return head->OptionalHeader.Subsystem == IMAGE_SUBSYSTEM_WINDOWS_GUI;
#else
    return 1;
#endif
}
uint64_t crimson_av_tell(void) { return 0; } // src/update.blood has a file for that
uint64_t crimson_text_show(const uint8_t *a, size_t n) { return 1; }
uint64_t crimson_text_read(uint8_t *o, size_t c) { return 0; }
