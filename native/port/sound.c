// The sounds of an edit, and the sound card. Files are decoded once, by ffmpeg, with the same filters as in a delivery,
// and mixed while they play.
#include "port.h"
#include "../crimson_midi.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>
#define MA_NO_DECODING
#define MA_NO_ENCODING
#define MA_NO_GENERATION
#define MA_NO_ENGINE
#define MA_NO_NODE_GRAPH
#define MA_NO_RESOURCE_MANAGER
#define MA_API static
#define MINIAUDIO_IMPLEMENTATION
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-function"
#include "miniaudio/miniaudio.h"
#pragma GCC diagnostic pop

// ---- Files ----------------------------------------------------------------------------------

/// A part of a file in memory, in pieces of one second, stereo with 16 bits. It is played while it is still coming in.
typedef struct Sound {
    struct Sound *more;
    char *path;
    FileInfo info;
    double from, to;              // seconds of the file
    int refs, pieces;             // refs: tracks that play it, and the thread that reads it
    int16_t *_Atomic *piece;
    atomic_llong have;            // samples that can be played
    double used;                  // when it was last let go
} Sound;
enum { KEPT = 512 << 20, PIECE = SOUND_RATE * 4 };
static Sound *sounds;
static Lock *shelf;
static atomic_int shelf_state;
static void shelf_ready(void) { shelf = lock_new(); }

static void let_go(Sound *s) {
    lock(shelf);
    s->refs--;
    s->used = now_ms();
    for (;;) { // the oldest go when there are too many
        size_t all = 0;
        Sound **old = NULL;
        for (Sound **p = &sounds; *p; p = &(*p)->more) {
            all += (size_t)(*p)->pieces * PIECE;
            if (!(*p)->refs && (!old || (*p)->used < (*old)->used)) old = p;
        }
        if (all <= KEPT || !old) break;
        Sound *gone = *old;
        *old = gone->more;
        for (int i = 0; i < gone->pieces; i++) free(atomic_load(&gone->piece[i]));
        free(gone->piece);
        free(gone->path);
        free(gone);
    }
    unlock(shelf);
}

/// Finds the sound that covers a part of a file, or makes an empty one that the caller has to fill.
static Sound *sound_for(const char *path, double in, double len, bool *fresh) {
    FileInfo info;
    Media m;
    *fresh = false;
    if (!file_info(path, &info) || !media_probe(path, &m) || !m.audio) return NULL;
    // Clips get cut and moved all the time. All of a song is there at once then; of an hour of footage, what is around.
    double end = m.duration > 0 ? m.duration : in + len, from = end <= 900 ? 0 : fmax(0, in - 30), to = end <= 900 ? end : fmin(end, in + len + 30);
    if (in >= end) return NULL;
    lock(shelf);
    Sound *s = sounds;
    while (s && !(!strcmp(s->path, path) && s->info.size == info.size && s->info.mtime_ms == info.mtime_ms && s->from <= in && s->to >= fmin(in + len, end))) s = s->more;
    if (!s) {
        *fresh = true;
        s = zalloc(sizeof *s);
        *s = (Sound){ .more = sounds, .path = copy_str(path), .info = info, .from = from, .to = to, .pieces = (int)ceil(to - from) + 2 };
        s->piece = zalloc((size_t)s->pieces * sizeof *s->piece);
        sounds = s;
    }
    s->refs += 1 + *fresh;
    unlock(shelf);
    return s;
}

static void read_sound(Sound *s) {
    char *from = format("%.6f", s->from), *most = format("%d", s->pieces);
    const char *argv[] = { tool("ffmpeg"), "-nostdin", "-v", "error", "-ss", from, "-t", most, "-i", s->path, "-map", "0:a:0",
        "-af", "aresample=48000:async=1:first_pts=0,aformat=sample_fmts=fltp:channel_layouts=stereo", "-f", "s16le", "-", NULL };
    Proc *p = run(argv, P_OUT);
    for (int i = 0; p && i < s->pieces; i++) {
        int16_t *data = zalloc(PIECE);
        atomic_store(&s->piece[i], data);
        size_t got = 0, n;
        do { // a tenth of a second at a time, so that playing need not wait
            n = proc_read(p, (uint8_t *)data + got, PIECE / 10);
            got += n;
            atomic_store(&s->have, (long long)i * SOUND_RATE + (long long)(got / 4));
        } while (n == PIECE / 10 && got < PIECE);
        if (got < PIECE) break;
    }
    if (p) { proc_kill(p); proc_end(p); }
    free(from);
    free(most);
}

// ---- The mix --------------------------------------------------------------------------------

typedef struct { double at; float gain; } Knob;
typedef struct { const char *path; double at, len, in; float pan_l, pan_r; Knob *knobs; int count; Sound *_Atomic sound; } Track; // seconds
struct Mix { atomic_int refs; int n; Track track[]; };
typedef struct { Mix *m; Track *t; } Fetch;

void mix_drop(Mix *m) {
    if (!m || atomic_fetch_sub(&m->refs, 1) != 1) return;
    for (int i = 0; i < m->n; i++) {
        Sound *s = atomic_load(&m->track[i].sound);
        if (s) let_go(s);
        free(m->track[i].knobs);
        free((char *)m->track[i].path);
    }
    free(m);
}
static void fetch(void *arg) {
    static int busy;
    Fetch f = *(Fetch *)arg;
    free(arg);
    lock(shelf);
    while (busy >= 4) wait_on(shelf, -1);
    busy++;
    unlock(shelf);
    bool fresh;
    Sound *s = sound_for(f.t->path, f.t->in, f.t->len, &fresh);
    atomic_store(&f.t->sound, s);
    mix_drop(f.m);
    if (fresh) { read_sound(s); let_go(s); }
    lock(shelf);
    busy--;
    wake_all(shelf);
    unlock(shelf);
}

static void track(Mix *m, const char *path, double at, double len, double in, const J *env, float gain, double pan) {
    if (!*path || len <= 0) return;
    double norm = fmin(1.0, fmax(0.0, (pan + 1.0) * 0.5));
    double angle = norm * 1.57079632679;
    float pl = pan == 0.0 ? 1.0f : (float)(cos(angle) * 1.41421356);
    float pr = pan == 0.0 ? 1.0f : (float)(sin(angle) * 1.41421356);
    Track *t = &m->track[m->n++];
    *t = (Track){ .path = copy_str(path), .at = at, .len = len, .in = in, .pan_l = pl, .pan_r = pr, .count = env ? (int)env->count : 1 };
    t->knobs = zalloc((size_t)t->count * sizeof *t->knobs);
    t->knobs[0].gain = gain;
    int i = 0;
    for (const J *k = env ? env->child : NULL; k; k = k->next) t->knobs[i++] = (Knob){ num(get(k, "ms"), 0) / 1000, (float)num(get(k, "gain"), 0) };
}
Mix *mix_new(const J *edit) {
    once(&shelf_state, shelf_ready);
    const J *video = get(edit, "video"), *audio = get(edit, "audio");
    double fps = fmax(1, num(get(edit, "fps"), 0)), end = num(get(edit, "frames"), 0) / fps;
    Mix *m = zalloc(sizeof *m + (size_t)((video ? video->count : 0) + (audio ? audio->count : 0)) * sizeof(Track));
    for (const J *c = video ? video->child : NULL; c; c = c->next) {
        float gain = (float)num(get(c, "gain"), 0);
        if (gain > 0) track(m, str(get(c, "path")), num(get(c, "at"), 0) / fps, num(get(c, "len"), 0) / fps, num(get(c, "in_ms"), 0) / 1000, NULL, gain, 0.0);
    }
    for (const J *c = audio ? audio->child : NULL; c; c = c->next) {
        double at = num(get(c, "at_ms"), 0) / 1000;
        const J *env = get(c, "env");
        if (env && env->child) track(m, str(get(c, "path")), at, fmin(num(get(c, "len_ms"), 0) / 1000, end - at), num(get(c, "in_ms"), 0) / 1000, env, 0, num(get(c, "pan"), 0));
    }
    atomic_store(&m->refs, 1 + m->n);
    for (int i = 0, n = m->n; i < n; i++) {
        Fetch *f = zalloc(sizeof *f);
        *f = (Fetch){ m, &m->track[i] };
        spawn_thread(fetch, f);
    }
    return m;
}

static float gain_at(const Track *t, double at) {
    const Knob *k = t->knobs;
    int i = 0;
    while (i < t->count && k[i].at <= at) i++;
    if (i == 0 || i == t->count) return k[i ? i - 1 : 0].gain;
    return k[i - 1].gain + (k[i].gain - k[i - 1].gain) * (float)((at - k[i - 1].at) / (k[i].at - k[i - 1].at));
}
static inline float sample(const Sound *s, long long i, long long have, int side) {
    return i < 0 || i >= have ? 0 : (float)atomic_load_explicit(&s->piece[i / SOUND_RATE], memory_order_relaxed)[i % SOUND_RATE * 2 + side] / 32768;
}
void mix_into(Mix *m, double at, double speed, float *out, int n) {
    double step = speed / SOUND_RATE;
    for (int k = 0; k < m->n; k++) {
        const Track *t = &m->track[k];
        const Sound *s = atomic_load(&t->sound);
        double local = at - t->at, from = fmax(0, ceil(-local / step)), to = fmin(n, ceil((t->len - local) / step));
        if (!s || from >= to) continue;
        long long have = atomic_load(&s->have);
        double begin = (t->in + local - s->from) * SOUND_RATE;
        if (speed == 1) begin = round(begin);
        for (int i = (int)from; i < (int)to;) { // the volume moves in straight lines between whole milliseconds
            int end = i + 48 < (int)to ? i + 48 : (int)to;
            float g = gain_at(t, at + i * step), more = (gain_at(t, at + end * step) - g) / (float)(end - i);
            for (; i < end; i++, g += more) {
                double p = begin + i * speed;
                long long whole = (long long)floor(p);
                float part = (float)(p - (double)whole);
                for (int side = 0; side < 2; side++) {
                    float v = sample(s, whole, have, side);
                    if (part > 0) v += (sample(s, whole + 1, have, side) - v) * part;
                    out[i * 2 + side] += v * g * (side == 0 ? t->pan_l : t->pan_r);
                }
            }
        }
    }
}

// ---- The sound card -------------------------------------------------------------------------

static struct { Lock *l; bool on, broken, ours, live; atomic_bool silent, midi; } card; // ours: it stops because we said so
bool speakers_missing(void) { return atomic_load(&card.silent); }
static void want(ma_device *d, void *out, const void *in, ma_uint32 n) {
    (void)d; (void)in;
    play_into(out, (int)n);
    if (atomic_load(&card.midi) && n) crimson_midi_mix(out, (float *)out + 1, 2, n);
}
static void note(const ma_device_notification *n) {
    if (n->type != ma_device_notification_type_stopped) return;
    lock(card.l);
    if (!card.ours) { card.broken = true; card.live = false; } // unplugged
    wake_all(card.l);
    unlock(card.l);
}
static void keep_playing(void *unused) {
    (void)unused;
    static ma_device device;
    bool open = false, runs = false;
    ma_context_config names = ma_context_config_init();
    names.pulse.pApplicationName = "Crimson";
    names.jack.pClientName = "Crimson";
    ma_device_config c = ma_device_config_init(ma_device_type_playback);
    c.playback.format = ma_format_f32;
    c.playback.channels = 2;
    c.sampleRate = SOUND_RATE;
    c.dataCallback = want;
    c.notificationCallback = note;
    lock(card.l);
    for (double off = 0;;) {
        if ((card.on || card.midi) && !card.broken && runs) { off = 0; wait_on(card.l, -1); continue; }
        if (!card.on && !card.midi) { // stays ready for a while, so that the next start is a quick one
            if (!off) off = now_ms();
            double left = card.silent ? 0 : off + 3000 - now_ms();
            if (!runs || left > 0) { wait_on(card.l, runs ? (int)left + 1 : -1); continue; }
        }
        bool on = card.on || card.midi, broken = card.broken;
        card.broken = false;
        card.ours = true;
        card.live = false;
        unlock(card.l);
        if (broken && open) { ma_device_uninit(&device); open = runs = false; sleep_ms(200); }
        if (!on) {
            if (runs) ma_device_stop(&device);
            runs = false;
            if (open && card.silent) { // try real outputs again next time
                ma_device_uninit(&device);
                open = false;
                card.silent = false;
            }
        } else {
            // The null backend is a clock without a card. Its first callback
            // can run inside ma_device_start, even for a one-buffer preview.
            if (!open) open = ma_device_init_ex(NULL, 0, &names, &c, &device) == MA_SUCCESS;
            card.silent = open && device.pContext->backend == ma_backend_null;
            runs = open && ma_device_start(&device) == MA_SUCCESS;
            if (!runs) card.silent = true;
            if (card.silent) poke();
            if (open && !runs) { ma_device_uninit(&device); open = false; }
        }
        lock(card.l);
        card.ours = false;
        card.live = runs && !card.silent;
        // The null backend is a valid transport clock, never a monitor.
        // A MIDI-only request must not keep retrying an unavailable device.
        if (on && !card.live) card.midi = false;
        wake_all(card.l);
        if (on && !runs) {
            if (card.on) wait_on(card.l, 500);
            card.silent = false;
        }
    }
}
static void card_ready(void) {
    card.l = lock_new();
    spawn_thread(keep_playing, NULL);
}
static atomic_int card_state;
void speakers(bool on) {
    once(&card_state, card_ready);
    lock(card.l);
    card.on = on;
    if (on && card.silent) poke();
    wake_all(card.l);
    unlock(card.l);
}

// Keep the device warm for overlapping MIDI voices, independently of
// transport and one-off clip preview completion notifications.
bool crimson_midi_output(bool enabled) {
    once(&card_state, card_ready);
    lock(card.l);
    if (enabled && card.silent && !card.ours) {
        if (card.on) { unlock(card.l); return false; }
        card.broken = true; // retry a recently stopped null device
    }
    card.midi = enabled;
    wake_all(card.l);
    // Only connect/retry waits for the first start. wait_on releases the
    // device lock, and neither the audio callback nor MIDI polling waits.
    double deadline = now_ms() + 1500;
    while (enabled && card.midi && !card.live) {
        double left = deadline - now_ms();
        if (left <= 0) { card.midi = false; wake_all(card.l); break; }
        wait_on(card.l, (int)left + 1);
    }
    bool ok = !enabled || card.midi;
    unlock(card.l);
    return ok;
}

bool crimson_midi_output_ready(void) {
    return atomic_load(&card.midi);
}

// ---- For a recording of the screen -----------------------------------------------------------

struct Ear { ma_context context; ma_device device; FILE *f; Lock *l; double from; long long n; }; // from: when it began; n: samples

static void silence(Ear *e, long long to) {
    static const int16_t none[4096];
    while (e->n < to) {
        long long some = to - e->n < 2048 ? to - e->n : 2048;
        fwrite(none, 4, (size_t)some, e->f);
        e->n += some;
    }
}
/// The clock says where a sample goes, not the sound card: that one says nothing at all while nothing plays, and its idea of
/// a second is its own.
static void hear(ma_device *d, void *out, const void *in, ma_uint32 count) {
    (void)out;
    Ear *e = d->pUserData;
    const int16_t *from = in;
    long long n = count;
    lock(e->l);
    if (e->from > 0) {
        long long at = (long long)((now_ms() - e->from) * SOUND_RATE / 1000) - n;
        if (at < 0) { from -= at * 2; n += at; at = 0; } // heard before it began
        if (at > e->n + SOUND_RATE / 10) silence(e, at);
        if (n > 0 && at > e->n - SOUND_RATE / 10) { fwrite(from, 4, (size_t)n, e->f); e->n += n; }
    }
    unlock(e->l);
}
Ear *ear_open(bool computer, const char *path, const char **why) {
    Ear *e = zalloc(sizeof *e);
#ifdef _WIN32
    static const ma_backend ways[] = { ma_backend_wasapi };
    int count = 1;
    ma_device_config c = ma_device_config_init(computer ? ma_device_type_loopback : ma_device_type_capture);
    *why = computer ? "Windows does not let Crimson hear what the computer plays. Turn off Computer sound to record without it."
        : "There is no microphone, or Windows does not let apps use it. Look in Settings, Privacy & security, Microphone.";
    c.wasapi.loopbackProcessID = computer ? GetCurrentProcessId() : 0; // all but Crimson
    c.wasapi.loopbackProcessExclude = computer;
#else
    static const ma_backend ways[] = { ma_backend_pulseaudio, ma_backend_alsa };
    static const ma_device_id speakers_too = { .pulse = "@DEFAULT_MONITOR@" };
    int count = computer ? 1 : 2; // only a sound server knows what everyone plays
    ma_device_config c = ma_device_config_init(ma_device_type_capture);
    if (computer) c.capture.pDeviceID = &speakers_too;
    *why = computer ? "Computer sound needs PulseAudio, or PipeWire with pipewire-pulse. Turn it off to record without it."
        : "There is no microphone. Connect one, or turn it off to record without it.";
#endif
    c.capture.format = ma_format_s16;
    c.capture.channels = 2;
    c.sampleRate = SOUND_RATE;
    c.dataCallback = hear;
    c.pUserData = e;
    ma_context_config names = ma_context_config_init();
    names.pulse.pApplicationName = "Crimson";
    e->l = lock_new();
    e->f = file_open(path, "wb");
    if (!e->f) *why = "The sound has no place in the project folder. Check that the disk is not full.";
    if (e->f && ma_context_init(ways, (ma_uint32)count, &names, &e->context) == MA_SUCCESS) {
        bool open = ma_device_init(&e->context, &c, &e->device) == MA_SUCCESS;
#ifdef _WIN32
        if (!open && computer) { // Windows 10 cannot leave a program out
            c.wasapi.loopbackProcessID = 0;
            open = ma_device_init(&e->context, &c, &e->device) == MA_SUCCESS;
        }
#endif
        if (open && ma_device_start(&e->device) == MA_SUCCESS) return e;
        if (open) ma_device_uninit(&e->device);
        ma_context_uninit(&e->context);
    }
    if (e->f) { fclose(e->f); remove_file(path); }
    free(e);
    return NULL;
}
void ear_begin(Ear *e) {
    lock(e->l);
    e->from = now_ms();
    unlock(e->l);
}
void ear_close(Ear *e, double seconds) {
    if (!e) return;
    ma_device_uninit(&e->device);
    ma_context_uninit(&e->context);
    silence(e, llround(seconds * SOUND_RATE));
    fclose(e->f);
    free(e);
}
