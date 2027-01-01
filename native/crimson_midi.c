#include "crimson_midi.h"
#include <stdatomic.h>
#include <stdlib.h>
#include <string.h>

// Never allocate, wait, synthesize or call back into the editor in a driver
// callback. Discard late messages from a previous port after reconnecting.
enum { MIDI_PORTS = 64, MIDI_NAME = 256, MIDI_EVENTS = 512, MIDI_NO_OUTPUT = 0xfd, MIDI_OVERFLOW = 0xfe, MIDI_UNPLUGGED = 0xff };
static struct { uintptr_t id; char name[MIDI_NAME]; } ports[MIDI_PORTS];
static unsigned port_count;
static uint64_t queue[MIDI_EVENTS], check_at;
static atomic_uint generation, head, tail;
static atomic_flag writing = ATOMIC_FLAG_INIT;
static atomic_bool overflow, lost;
static bool connected, monitoring;

void crimson_midi_receive(unsigned gen, uint64_t ms, unsigned status, unsigned key, unsigned value) {
    unsigned kind = status & 0xf0;
    if (status > 255 || key > 127 || value > 127 || (kind != 0x80 && kind != 0x90 && kind != 0xb0)) return;
    if (kind == 0xb0 && key != 64 && key != 120 && key != 123) return;
    if (gen != atomic_load(&generation)) return;
    if (atomic_flag_test_and_set(&writing)) { atomic_store(&overflow, true); return; }
    if (gen == atomic_load(&generation)) {
        unsigned h = atomic_load(&head), next = (h + 1) % MIDI_EVENTS;
        if (next == atomic_load(&tail)) atomic_store(&overflow, true);
        else {
            queue[h] = ms << 24 | (uint64_t)value << 16 | key << 8 | status;
            atomic_store(&head, next);
        }
    }
    atomic_flag_clear(&writing);
}

void crimson_midi_lost(unsigned gen) {
    if (gen == atomic_load(&generation)) atomic_store(&lost, true);
}

void crimson_midi_add(uintptr_t endpoint, const char *name) {
    if (port_count == MIDI_PORTS) return;
    if (!name || !*name) name = "MIDI input";
    char *out = ports[port_count].name;
    size_t i = 0;
    for (; i + 1 < MIDI_NAME && name[i]; i++) out[i] = (unsigned char)name[i] < 32 ? ' ' : name[i];
    out[i] = 0;
    ports[port_count++].id = endpoint;
}

uint64_t crimson_av_midi_inputs(uint8_t *dst, size_t capacity) {
    port_count = 0;
    if (!dst || capacity < MIDI_PORTS * MIDI_NAME) return 0;
    crimson_midi_enumerate();
    size_t used = 0;
    for (unsigned i = 0; i < port_count; ++i) {
        size_t len = strlen(ports[i].name);
        memcpy(dst + used, ports[i].name, len);
        used += len;
        dst[used++] = '\n';
    }
    return used;
}

// The editor supplies samples from the selected instrument. The audio thread
// mixes up to 24 overlapping notes and one count-in / backing part at 48 kHz.
// A missed lock never blocks the audio callback. Allocation and disposal are
// confined to the control thread, outside the short slot swap.
enum { MIDI_SLOTS = 64, MIDI_KEYS = 41, MIDI_BACKING = 63, MIDI_VOICES = 24, MIDI_RELEASE = 720 };
// Hold ringing keyboard sounds across the end of the two-second monitor
// render. Crossfade between two interior sections, away from attack and release.
enum { HOLD_START = 48000, HOLD_END = 76800, HOLD_FADE = 4800 };
typedef struct { float *pcm; size_t frames; bool sustain; } Sample;
typedef struct {
    unsigned key, slot, release;
    double at, rate;
    float gain;
    uint64_t serial;
} Voice;
static Sample samples[MIDI_SLOTS];
static Voice voices[MIDI_VOICES + 1];
static uint64_t sequence, backing_start;
static atomic_flag mixing = ATOMIC_FLAG_INIT;

static void control_lock(void) { while (atomic_flag_test_and_set(&mixing)) {} }

uint64_t crimson_av_midi_panic(void) {
    control_lock();
    memset(voices, 0, sizeof voices);
    atomic_flag_clear(&mixing);
    return 1;
}

// CC120 is scoped to the input channel. The separate backing voice
// (index MIDI_VOICES) belongs to the transport and must keep playing.
uint64_t crimson_av_midi_silence(uint64_t channel) {
    if (channel < 1 || channel > 16) return 0;
    control_lock();
    for (size_t i = 0; i < MIDI_VOICES; ++i) {
        if (voices[i].key / 128 == channel - 1) voices[i].serial = 0;
    }
    atomic_flag_clear(&mixing);
    return 1;
}

static bool sustained_sample(uint64_t slot, const float *pcm, size_t frames) {
    if (slot < MIDI_KEYS || slot >= MIDI_BACKING || frames < HOLD_END + HOLD_FADE) return false;
    // Leave natural decays alone. A pluck that has nearly died away should
    // not keep jumping back to a louder point in its tail.
    double start = 0, end = 0;
    for (size_t i = 0; i < 2 * HOLD_FADE; ++i) {
        float a = pcm[2 * HOLD_START + i], b = pcm[2 * HOLD_END + i];
        start += a * a;
        end += b * b;
    }
    return end > 0.01 && end >= start * 0.25;
}

uint64_t crimson_av_midi_sample(uint64_t slot, const float *pcm, size_t count) {
    if (slot >= MIDI_SLOTS || count % 2 || (count && !pcm) || count > (slot == MIDI_BACKING ? 21u : 3u) * 96000u) return 0;
    float *copy = count ? malloc(count * sizeof(float)) : NULL;
    if (count && !copy) return 0;
    if (count) memcpy(copy, pcm, count * sizeof(float));
    bool sustain = sustained_sample(slot, copy, count / 2);
    control_lock();
    float *old = samples[slot].pcm;
    for (size_t i = 0; i <= MIDI_VOICES; i++) if (voices[i].slot == slot) voices[i].serial = 0;
    samples[slot] = (Sample){ copy, count / 2, sustain };
    atomic_flag_clear(&mixing);
    free(old);
    return 1;
}

// Velocity zero releases a pitched key. Percussion is a one-shot, and its
// tail can overlap a subsequent hit from the same physical pad.
uint64_t crimson_av_midi_play(uint64_t key, uint64_t slot, uint64_t velocity, uint64_t rate) {
    if (slot >= MIDI_SLOTS || key > 2048 || velocity > 127 || (velocity && (rate < 1250 || rate > 80000))) return 0;
    control_lock();
    if (velocity && !samples[slot].frames) { atomic_flag_clear(&mixing); return 0; }
    size_t next = 0;
    for (size_t i = 0; i < MIDI_VOICES; ++i) {
        Voice *v = &voices[i];
        if (v->serial && v->slot >= MIDI_KEYS && v->key == key && !v->release) v->release = MIDI_RELEASE;
        if (v->serial && (slot == 4 || slot == 14) && v->slot == 5 && !v->release) v->release = MIDI_RELEASE;
        if (v->serial < voices[next].serial) next = i;
    }
    if (velocity) {
        if (slot == MIDI_BACKING) {
            next = MIDI_VOICES;
            backing_start = crimson_av_midi_clock();
        }
        voices[next] = (Voice){ .key = (unsigned)key, .slot = (unsigned)slot, .rate = (double)rate / 10000,
            .gain = (float)velocity / 127.0f * (slot == MIDI_BACKING ? 1.0f : 0.85f), .serial = ++sequence };
    }
    atomic_flag_clear(&mixing);
    return 1;
}

void crimson_midi_mix(float *left, float *right, size_t stride, size_t frames) {
    if (!left || !right || !stride || atomic_flag_test_and_set(&mixing)) return;
    for (size_t i = 0; i <= MIDI_VOICES; ++i) {
        Voice *v = &voices[i];
        if (!v->serial) continue;
        Sample s = samples[v->slot];
        // After a route change, resume the click at the recording clock.
        // Ordinary buffers advance sample by sample, without rounding to ms.
        if (i == MIDI_VOICES) {
            uint64_t now = crimson_av_midi_clock();
            double expected = now > backing_start ? (double)(now - backing_start) * 48.0 : 0;
            if (expected > v->at + 4800) v->at = expected;
        }
        for (size_t f = 0; f < frames; ++f) {
            if (s.sustain && v->at >= HOLD_END + HOLD_FADE) v->at -= HOLD_END - HOLD_START;
            size_t at = (size_t)v->at;
            if (at >= s.frames) { v->serial = 0; break; }
            size_t b = at + 1 < s.frames ? at + 1 : at;
            float t = (float)(v->at - at), g = v->gain;
            if (v->release) g *= (float)v->release / MIDI_RELEASE;
            float l = s.pcm[at*2] + (s.pcm[b*2] - s.pcm[at*2]) * t;
            float r = s.pcm[at*2+1] + (s.pcm[b*2+1] - s.pcm[at*2+1]) * t;
            if (s.sustain && at >= HOLD_END) {
                size_t k = (at - (HOLD_END - HOLD_START)) * 2;
                float blend = (float)(v->at - HOLD_END) / HOLD_FADE;
                float x = s.pcm[k] + (s.pcm[k + 2] - s.pcm[k]) * t;
                float y = s.pcm[k + 1] + (s.pcm[k + 3] - s.pcm[k + 1]) * t;
                l += (x - l) * blend;
                r += (y - r) * blend;
            }
            left[f*stride] += l * g;
            right[f*stride] += r * g;
            v->at += v->rate;
            if (v->release && !--v->release) { v->serial = 0; break; }
        }
    }
    atomic_flag_clear(&mixing);
    for (size_t f = 0; f < frames; ++f) {
        float l = left[f*stride], r = right[f*stride];
        left[f*stride] = l > 1 ? 1 : l < -1 ? -1 : l;
        right[f*stride] = r > 1 ? 1 : r < -1 ? -1 : r;
    }
}

uint64_t crimson_av_midi_monitor(uint64_t enable) {
    if ((enable != 0) == monitoring) return 1;
    if (!enable) {
        crimson_av_midi_panic();
        crimson_av_midi_sample(MIDI_BACKING, NULL, 0);
    }
    if (!crimson_midi_output(enable != 0)) return 0;
    monitoring = enable != 0;
    return 1;
}

uint64_t crimson_av_midi_next(void) {
    if (!connected) return 0;
    uint64_t now = crimson_av_midi_clock();
    if (now >= check_at) {
        check_at = now + 500;
        if (monitoring && !crimson_midi_output_ready()) {
            crimson_av_midi_monitor(0);
            return MIDI_NO_OUTPUT;
        }
        if (!crimson_midi_alive()) atomic_store(&lost, true);
    }
    if (atomic_load(&lost)) return MIDI_UNPLUGGED;
    unsigned t = atomic_load(&tail);
    if (atomic_exchange(&overflow, false)) {
        atomic_store(&tail, atomic_load(&head));
        return MIDI_OVERFLOW;
    }
    if (t == atomic_load(&head)) return 0;
    uint64_t msg = queue[t];
    atomic_store(&tail, (t + 1) % MIDI_EVENTS);
    return msg;
}

uint64_t crimson_av_midi_close(void) {
    atomic_fetch_add(&generation, 1);
    if (connected) crimson_midi_disconnect();
    connected = false;
    crimson_av_midi_monitor(0);
    crimson_av_midi_panic();
    for (unsigned i = 0; i < MIDI_SLOTS; ++i) if (samples[i].pcm) crimson_av_midi_sample(i, NULL, 0);
    return 1;
}

uint64_t crimson_av_midi_open(uint64_t port) {
    if (!port || port > port_count) return 0;
    crimson_av_midi_close();
    while (atomic_flag_test_and_set(&writing)) {}
    atomic_store(&head, 0);
    atomic_store(&tail, 0);
    atomic_store(&lost, false);
    atomic_store(&overflow, false);
    atomic_flag_clear(&writing);
    check_at = 0;
    connected = crimson_midi_connect(ports[port-1].id, atomic_load(&generation));
    if (!connected) crimson_midi_disconnect();
    return connected;
}
