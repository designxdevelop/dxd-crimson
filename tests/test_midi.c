// Exercise the real event queue and mixer without opening a user's device.
#ifndef _WIN32
#define _GNU_SOURCE
#endif
#include <assert.h>
#include <math.h>
#include "../native/crimson_midi.c"
#ifdef _WIN32
#include <windows.h>
#include <mmsystem.h>
// Model two inputs and let an unrelated one disappear during a take.
static UINT device_count = 2, handle_index = 1, keyboard_index = 1;
static MMRESULT test_caps(UINT_PTR index, MIDIINCAPSW *caps, UINT size) {
    assert(size == sizeof *caps);
    if (index >= device_count) return MMSYSERR_BADDEVICEID;
    *caps = (MIDIINCAPSW){ .wPid = (WORD)(index == keyboard_index ? 7 : 8) };
    return MMSYSERR_NOERROR;
}
static MMRESULT test_id(HMIDIIN handle, UINT *index) {
    if (!handle || handle_index == UINT_MAX) return MMSYSERR_INVALHANDLE;
    *index = handle_index;
    return MMSYSERR_NOERROR;
}
#define midiInGetDevCapsW test_caps
#define midiInGetID test_id
#define midiInGetNumDevs() device_count
#elif defined(__linux__)
#include <sys/socket.h>
#endif

#ifndef __APPLE__
#include "../native/port/midi.c"
static bool output_available = true;
bool crimson_midi_output(bool enabled) { return !enabled || output_available; }
bool crimson_midi_output_ready(void) { return output_available; }
#endif

static void events(void) {
    uint8_t names[MIDI_PORTS * MIDI_NAME];
    assert(!crimson_av_midi_inputs(NULL, 0));
    assert(crimson_av_midi_inputs(names, sizeof names) <= sizeof names);
    assert(!crimson_av_midi_open(0) && !crimson_av_midi_open(MIDI_PORTS + 1));
    connected = true;
    check_at = UINT64_MAX;
    unsigned gen = atomic_load(&generation);
    crimson_midi_receive(gen, 7, 0xf8, 0, 0); // real-time clock
    crimson_midi_receive(gen, 8, 0x90, 128, 80);
    crimson_midi_receive(gen, 8, 0xb0, 7, 127);
    crimson_midi_receive(gen - 1, 9, 0x90, 60, 127);
    assert(head == tail);
#ifdef _WIN32
    atomic_store(&started, 100);
    midi_in(NULL, MIM_DATA, gen, 0x642499, 25);
    midi_in(NULL, MIM_MOREDATA, gen, 0x002499, 42);
#elif defined(__linux__)
    struct snd_seq_event e = { .type = SNDRV_SEQ_EVENT_NOTEON, .data.note = { .channel = 9, .note = 36, .velocity = 100 } };
    midi_seq_event(gen, 125, &e);
    e.data.note.velocity = 0;
    midi_seq_event(gen, 142, &e);
#else
    crimson_midi_receive(gen, 125, 0x99, 36, 100);
    crimson_midi_receive(gen, 142, 0x99, 36, 0);
#endif
    assert(crimson_av_midi_next() == ((125ull << 24) | 0x642499));
    assert(crimson_av_midi_next() == ((142ull << 24) | 0x002499));
    crimson_midi_receive(gen, 150, 0xb2, 64, 127);
    assert(crimson_av_midi_next() == ((150ull << 24) | 0x7f40b2));
    for (int i = 0; i < MIDI_EVENTS + 1; ++i) crimson_midi_receive(gen, 200, 0x90, 64, 100);
    assert(crimson_av_midi_next() == MIDI_OVERFLOW && head == tail);
    crimson_midi_lost(gen - 1);
    assert(!lost);
    crimson_midi_lost(gen);
    assert(crimson_av_midi_next() == MIDI_UNPLUGGED);
    assert(crimson_av_midi_close());
    crimson_midi_receive(gen, 202, 0x90, 64, 100);
    assert(!crimson_av_midi_next() && head == tail);
}

#ifdef _WIN32
static void reordered_input(void) {
    input = (HMIDIIN)(uintptr_t)0x1234;
    assert(test_caps(1, &selected, sizeof selected) == MMSYSERR_NOERROR && crimson_midi_alive());
    device_count = 1;
    keyboard_index = 0;
    assert(crimson_midi_alive()); // driver still reporting the old index
    handle_index = 0;
    assert(crimson_midi_alive());
    handle_index = UINT_MAX;
    assert(!crimson_midi_alive()); // closed handle with another matching port
    handle_index = 0;
    keyboard_index = 1;
    assert(!crimson_midi_alive()); // the keyboard itself was removed
    input = NULL;
}
#elif defined(__linux__)
static void await_event(unsigned count) {
    uint64_t deadline = crimson_av_midi_clock() + 2000;
    while (atomic_load(&head) != count && crimson_av_midi_clock() < deadline) sched_yield();
    assert(atomic_load(&head) == count);
}

static void asynchronous_input(void) {
    int pair[2];
    assert(socketpair(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0, pair) == 0);
    input = pair[0];
    atomic_store(&head, 0);
    atomic_store(&tail, 0);
    atomic_store(&lost, false);
    check_at = UINT64_MAX;
    connected = true;
    connection.sender = (struct snd_seq_addr){ .client = 35, .port = 2 };
    assert(midi_start_reader(atomic_load(&generation)));
    struct snd_seq_event clock[200] = {0};
    for (size_t i = 0; i < 200; ++i) {
        clock[i].type = SNDRV_SEQ_EVENT_CLOCK;
        clock[i].source = connection.sender;
    }
    for (int i = 0; i < 3; ++i) assert(write(pair[1], clock, sizeof clock) == sizeof clock);
    struct snd_seq_event hit = { .type = SNDRV_SEQ_EVENT_NOTEON, .source = connection.sender,
        .data.note = { .channel = 9, .note = 36, .velocity = 88 } };
    assert(write(pair[1], &hit, sizeof hit) == sizeof hit);
    await_event(1);
    // Leave the UI stalled across two attacks. Both must already have
    // distinct timestamps when the first UI poll happens.
    assert(poll(NULL, 0, 25) == 0);
    hit.data.note.note = 38;
    assert(write(pair[1], &hit, sizeof hit) == sizeof hit);
    await_event(2);
    uint64_t first = crimson_av_midi_next(), second = crimson_av_midi_next();
    assert((first & 0xffffff) == 0x582499 && (second & 0xffffff) == 0x582699);
    assert((second >> 24) >= (first >> 24) + 15);
    assert(crimson_av_midi_close()); // wake and join while poll is blocked
    assert(input == -1 && reader_stop == -1);
    close(pair[1]);

    assert(socketpair(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0, pair) == 0);
    input = pair[0];
    connected = true;
    assert(midi_start_reader(atomic_load(&generation)));
    close(pair[1]);
    uint64_t deadline = crimson_av_midi_clock() + 2000;
    while (!atomic_load(&lost) && crimson_av_midi_clock() < deadline) sched_yield();
    assert(crimson_av_midi_next() == MIDI_UNPLUGGED);
    assert(crimson_av_midi_close());
}
#endif

static void sampler(void) {
    float a[2048], b[2048], out[2048] = {0}, l[1024] = {0}, r[1024] = {0};
    for (int i = 0; i < 2048; ++i) { a[i] = i % 2 ? -0.25f : 0.25f; b[i] = 0.125f; }
    assert(!crimson_av_midi_sample(64, a, 2) && !crimson_av_midi_sample(41, NULL, 2));
    assert(!crimson_av_midi_sample(41, a, 1) && !crimson_av_midi_sample(41, a, 300000));
    assert(!crimson_av_midi_play(0, 41, 80, 10000));
    assert(crimson_av_midi_sample(41, a, 2048) && crimson_av_midi_sample(0, b, 2048));
    a[0] = 0; // the renderer can let go of its source buffer
    assert(crimson_av_midi_play(60, 41, 127, 10000));
    assert(crimson_av_midi_play(36, 0, 64, 10000));
    crimson_midi_mix(out, out + 1, 2, 1);
    assert(out[0] > 0.26f && out[0] < 0.27f && out[1] < -0.15f);
    assert(crimson_av_midi_play(60, 0, 0, 0));
    assert(crimson_av_midi_play(36, 0, 0, 0));
    crimson_midi_mix(l, r, 1, 800);
    assert(l[0] == out[0] && r[0] == out[1]);
    assert(l[400] > l[720] && l[720] > 0 && l[720] == r[720]); // released key, one-shot pad still ringing
    assert(crimson_av_midi_panic());
    crimson_midi_mix(out, out + 1, 2, 2);
    assert(!out[2] && !out[3]);
    float ramp[8] = {0, 0, 0.2f, -0.2f, 0.4f, -0.4f, 0.6f, -0.6f};
    assert(crimson_av_midi_sample(44, ramp, 8));
    assert(crimson_av_midi_play(48, 44, 127, 5000));
    memset(out, 0, sizeof out);
    crimson_midi_mix(out, out + 1, 2, 10);
    assert(fabsf(out[2] - 0.085f) < 0.00001f && out[3] == -out[2] && !out[16]);
    assert(crimson_av_midi_sample(63, b, 2048));
    assert(crimson_av_midi_play(2048, 63, 127, 10000));
    for (int i = 0; i < MIDI_VOICES * 2; ++i) assert(crimson_av_midi_play(i, 0, 127, 10000));
    memset(out, 0, sizeof out);
    crimson_midi_mix(out, out + 1, 2, 4);
    assert(out[0] == 1.0f && voices[MIDI_VOICES].at == 4); // the click never gets stolen
    assert(crimson_av_midi_sample(0, NULL, 0));
    crimson_midi_mix(out + 8, out + 9, 2, 4);
    assert(out[8] == 0.125f);
    assert(crimson_av_midi_close());
    for (int i = 0; i < MIDI_SLOTS; ++i) assert(!samples[i].pcm);
}

#ifndef __APPLE__
static void output_failure(void) {
    connected = true;
    atomic_store(&lost, false);
    check_at = 0;
    output_available = false;
    assert(!crimson_av_midi_monitor(1) && !monitoring);
    output_available = true;
    assert(crimson_av_midi_monitor(1) && monitoring);
    float pcm[64] = {0};
    assert(crimson_av_midi_sample(MIDI_BACKING, pcm, 64));
    assert(crimson_av_midi_play(2048, MIDI_BACKING, 127, 10000));
    crimson_midi_receive(atomic_load(&generation), 378, 0x99, 38, 60);
    output_available = false;
    assert(crimson_av_midi_next() == MIDI_NO_OUTPUT);
    assert(connected && !monitoring && !voices[MIDI_VOICES].serial && !samples[MIDI_BACKING].pcm);
    assert(crimson_av_midi_next() == ((378ull << 24) | 0x3c2699));
    assert(!crimson_av_midi_next()); // failed output reported just once
    output_available = true;
    assert(crimson_av_midi_monitor(1) && monitoring);
    assert(crimson_av_midi_close());
}
#endif

static void backing_recovery(void) {
    static float part[48000];
    for (size_t i = 0; i < 48000; ++i) part[i] = i >= 19200 ? 0.5f : 0.1f;
    assert(crimson_av_midi_sample(MIDI_BACKING, part, 48000));
    assert(crimson_av_midi_play(2048, MIDI_BACKING, 127, 10000));
    float out[4] = {0};
    crimson_midi_mix(out, out + 1, 2, 1);
    assert(out[0] == 0.1f);
    backing_start -= 200; // the device was stopped while the take kept going
    crimson_midi_mix(out + 2, out + 3, 2, 1);
    assert(out[2] == 0.5f);
    assert(crimson_av_midi_close());
}

static void channel_sound_off(void) {
    float sample[64], out[8] = {0};
    for (size_t i = 0; i < 64; ++i) sample[i] = 0.125f;
    assert(crimson_av_midi_sample(0, sample, 64));
    assert(crimson_av_midi_sample(41, sample, 64));
    assert(crimson_av_midi_sample(MIDI_BACKING, sample, 64));
    assert(crimson_av_midi_play(36, 0, 127, 10000));
    assert(crimson_av_midi_play(60, 41, 127, 10000));
    assert(crimson_av_midi_play(128 + 60, 41, 127, 10000));
    assert(crimson_av_midi_play(2048, MIDI_BACKING, 127, 10000));
    assert(!crimson_av_midi_silence(0) && !crimson_av_midi_silence(17));
    assert(crimson_av_midi_silence(1));
    crimson_midi_mix(out, out + 1, 2, 1);
    assert(fabsf(out[0] - 0.125f * 1.85f) < 0.00001f);
    assert(crimson_av_midi_silence(2));
    crimson_midi_mix(out + 2, out + 3, 2, 1);
    assert(out[2] == 0.125f && voices[MIDI_VOICES].at == 2);
    assert(crimson_av_midi_close());
}

static void sustain(void) {
    static float stereo[2 * 96000];
    float output[2 * 240];
    for (size_t i = 0; i < 96000; ++i) {
        stereo[i*2] = 0.125f;
        stereo[i*2+1] = -0.125f;
    }
    assert(crimson_av_midi_sample(47, stereo, 2 * 96000) && samples[47].sustain);
    assert(crimson_av_midi_sample(4, stereo, 2 * 96000) && !samples[4].sustain);
    assert(crimson_av_midi_sample(MIDI_BACKING, stereo, 2 * 96000) && !samples[MIDI_BACKING].sustain);
    assert(crimson_av_midi_play(60, 47, 127, 11892));
    for (int i = 0; i < 1200; ++i) { // six seconds while the pedal is down
        memset(output, 0, sizeof output);
        crimson_midi_mix(output, output + 1, 2, 240);
        for (int k = 0; k < 240; ++k) assert(output[k*2] > 0.10f && output[k*2+1] == -output[k*2]);
    }
    assert(crimson_av_midi_play(60, 0, 0, 0));
    for (int i = 0; i < 4; ++i) {
        memset(output, 0, sizeof output);
        crimson_midi_mix(output, output + 1, 2, 240);
        assert((output[0] > 0) == (i < 3));
    }
    memset(stereo + HOLD_END * 2, 0, (96000 - HOLD_END) * 2 * sizeof(float));
    assert(crimson_av_midi_sample(47, stereo, 2 * 96000) && !samples[47].sustain);
    assert(crimson_av_midi_close());
}

int main(void) {
    events();
#ifdef _WIN32
    reordered_input();
#elif defined(__linux__)
    asynchronous_input();
#endif
    sampler();
#ifndef __APPLE__
    output_failure();
#endif
    backing_recovery();
    channel_sound_off();
    sustain();
    return 0;
}
