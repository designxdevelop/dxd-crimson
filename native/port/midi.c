// MIDI 1.0 channel input. Only a port the user picked is opened.
#ifndef _WIN32
#define _GNU_SOURCE
#endif
#include "../crimson_midi.h"
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#include <mmsystem.h>
#include <stdatomic.h>

static HMIDIIN input;
static MIDIINCAPSW selected;
static atomic_ullong started;

uint64_t crimson_av_midi_clock(void) {
    LARGE_INTEGER now, hz;
    QueryPerformanceCounter(&now);
    QueryPerformanceFrequency(&hz);
    return (uint64_t)(now.QuadPart / hz.QuadPart) * 1000u +
        (uint64_t)(now.QuadPart % hz.QuadPart) * 1000u / (uint64_t)hz.QuadPart;
}

static void CALLBACK midi_in(HMIDIIN handle, UINT msg, DWORD_PTR gen, DWORD_PTR data, DWORD_PTR timestamp) {
    (void)handle;
    if (msg == MIM_CLOSE) { crimson_midi_lost((unsigned)gen); return; }
    if (msg != MIM_DATA && msg != MIM_MOREDATA) return;
    crimson_midi_receive((unsigned)gen, atomic_load(&started) + (DWORD)timestamp, data & 255,
                         (data >> 8) & 255, (data >> 16) & 255);
}

void crimson_midi_enumerate(void) {
    UINT n = midiInGetNumDevs();
    for (UINT i = 0; i < n; ++i) {
        MIDIINCAPSW caps = {0};
        if (midiInGetDevCapsW(i, &caps, sizeof caps) != MMSYSERR_NOERROR) continue;
        char name[MAXPNAMELEN * 4] = {0};
        caps.szPname[MAXPNAMELEN - 1] = 0;
        WideCharToMultiByte(CP_UTF8, 0, caps.szPname, -1, name, sizeof name, NULL, NULL);
        crimson_midi_add(i, name);
    }
}

bool crimson_midi_connect(uintptr_t id, unsigned generation) {
    UINT device = (UINT)id;
    if (midiInGetDevCapsW(device, &selected, sizeof selected) != MMSYSERR_NOERROR) return false;
    if (midiInOpen(&input, device, (DWORD_PTR)midi_in, generation, CALLBACK_FUNCTION) != MMSYSERR_NOERROR) return false;
    atomic_store(&started, crimson_av_midi_clock());
    return midiInStart(input) == MMSYSERR_NOERROR;
}

void crimson_midi_disconnect(void) {
    if (!input) return;
    midiInStop(input);
    midiInReset(input);
    midiInClose(input);
    input = NULL;
}

static bool midi_same_device(UINT index) {
    MIDIINCAPSW caps = {0};
    return midiInGetDevCapsW(index, &caps, sizeof caps) == MMSYSERR_NOERROR &&
        selected.wMid == caps.wMid && selected.wPid == caps.wPid &&
        !wcsncmp(selected.szPname, caps.szPname, MAXPNAMELEN);
}

bool crimson_midi_alive(void) {
    // Device numbers can change when a different USB controller goes away.
    UINT current;
    if (!input || midiInGetID(input, &current) != MMSYSERR_NOERROR) return false;
    if (midi_same_device(current)) return true;
    // Some drivers keep the original index on a still-live handle.
    UINT count = midiInGetNumDevs();
    for (UINT i = 0; i < count; ++i) if (i != current && midi_same_device(i)) return true;
    return false;
}
#else
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <pthread.h>
#include <sound/asequencer.h>
#include <sys/eventfd.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>

// ALSA sequencer UAPI, so both virtual ports and USB hardware are visible.
// No server, extra package or raw/exclusive access to a controller is needed.
static int input = -1;
static struct snd_seq_port_subscribe connection;
static int reader_stop = -1;
static pthread_t reader;
static bool midi_start_reader(unsigned generation);

uint64_t crimson_av_midi_clock(void) {
    struct timespec now = {0};
    clock_gettime(CLOCK_MONOTONIC, &now);
    return (uint64_t)now.tv_sec * 1000u + (uint64_t)now.tv_nsec / 1000000u;
}

void crimson_midi_enumerate(void) {
    int fd = open("/dev/snd/seq", O_RDWR | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return;
    struct snd_seq_client_info client = { .client = -1 };
    const unsigned need = SNDRV_SEQ_PORT_CAP_READ | SNDRV_SEQ_PORT_CAP_SUBS_READ;
    while (!ioctl(fd, SNDRV_SEQ_IOCTL_QUERY_NEXT_CLIENT, &client)) {
        if (client.client == SNDRV_SEQ_CLIENT_SYSTEM) continue;
        struct snd_seq_port_info port = { .addr = { .client = (unsigned char)client.client, .port = 255 } };
        while (!ioctl(fd, SNDRV_SEQ_IOCTL_QUERY_NEXT_PORT, &port)) {
            if ((port.capability & need) != need || (port.capability & SNDRV_SEQ_PORT_CAP_NO_EXPORT)) continue;
            port.name[sizeof port.name - 1] = 0;
            crimson_midi_add((uintptr_t)port.addr.client << 8 | port.addr.port, port.name);
        }
    }
    close(fd);
}

bool crimson_midi_connect(uintptr_t id, unsigned generation) {
    input = open("/dev/snd/seq", O_RDWR | O_NONBLOCK | O_CLOEXEC);
    if (input < 0) return false;
    int client = -1;
    if (ioctl(input, SNDRV_SEQ_IOCTL_CLIENT_ID, &client)) return false;
    struct snd_seq_port_info dest = { .name = "Crimson Music", .addr.client = (unsigned char)client,
        .capability = SNDRV_SEQ_PORT_CAP_WRITE | SNDRV_SEQ_PORT_CAP_SUBS_WRITE,
        .type = SNDRV_SEQ_PORT_TYPE_MIDI_GENERIC | SNDRV_SEQ_PORT_TYPE_APPLICATION, .midi_channels = 16 };
    if (ioctl(input, SNDRV_SEQ_IOCTL_CREATE_PORT, &dest)) return false;
    connection = (struct snd_seq_port_subscribe){ .sender = { (unsigned char)(id >> 8), (unsigned char)id }, .dest = dest.addr };
    return !ioctl(input, SNDRV_SEQ_IOCTL_SUBSCRIBE_PORT, &connection) && midi_start_reader(generation);
}

void crimson_midi_disconnect(void) {
    if (reader_stop >= 0) {
        while (eventfd_write(reader_stop, 1) < 0 && errno == EINTR) {}
        pthread_join(reader, NULL);
        close(reader_stop);
        reader_stop = -1;
    }
    if (input >= 0) close(input); // also removes our subscription and private port
    input = -1;
}

bool crimson_midi_alive(void) {
    struct snd_seq_port_subscribe sub = connection;
    return input >= 0 && !ioctl(input, SNDRV_SEQ_IOCTL_GET_SUBSCRIPTION, &sub);
}

static void midi_seq_event(unsigned generation, uint64_t ms, const struct snd_seq_event *e) {
    if (e->source.client != connection.sender.client || e->source.port != connection.sender.port) return;
    if (e->type == SNDRV_SEQ_EVENT_NOTEON || e->type == SNDRV_SEQ_EVENT_NOTEOFF) {
        const struct snd_seq_ev_note *n = &e->data.note;
        crimson_midi_receive(generation, ms, (e->type == SNDRV_SEQ_EVENT_NOTEON ? 0x90 : 0x80) | (n->channel & 15), n->note, n->velocity);
    } else if (e->type == SNDRV_SEQ_EVENT_CONTROLLER) {
        const struct snd_seq_ev_ctrl *c = &e->data.control;
        crimson_midi_receive(generation, ms, 0xb0 | (c->channel & 15), c->param, (unsigned)c->value);
    }
}

static bool midi_seq_read(unsigned generation) {
    // Discard variable-length SysEx payloads before inspecting the next event.
    unsigned char bytes[8192];
    ssize_t n = read(input, bytes, sizeof bytes);
    if (n < 0) return errno == EAGAIN || errno == EINTR;
    if (n == 0) return false;
    uint64_t ms = crimson_av_midi_clock();
    for (size_t pos = 0; pos + sizeof(struct snd_seq_event) <= (size_t)n;) {
        struct snd_seq_event e;
        memcpy(&e, bytes + pos, sizeof e);
        pos += sizeof e;
        if ((e.flags & SNDRV_SEQ_EVENT_LENGTH_MASK) != SNDRV_SEQ_EVENT_LENGTH_FIXED) {
            if (e.data.ext.len > (size_t)n - pos) break;
            pos += e.data.ext.len;
        } else midi_seq_event(generation, ms, &e);
    }
    return true;
}

// Timestamp at the sequencer, independently of the editor's frame rate.
// poll immediately returns for the next batch even when none of the
// previous batch's events were notes. Check the stop fd between batches.
static void *midi_seq_reader(void *arg) {
    unsigned generation = (unsigned)(uintptr_t)arg;
    struct pollfd fds[] = { { .fd = input, .events = POLLIN }, { .fd = reader_stop, .events = POLLIN } };
    for (;;) {
        int count = poll(fds, 2, -1);
        if (count < 0 && errno == EINTR) continue;
        if (fds[1].revents) return NULL;
        if (count < 0 || !(fds[0].revents & POLLIN) || !midi_seq_read(generation)) break;
    }
    crimson_midi_lost(generation);
    return NULL;
}

static bool midi_start_reader(unsigned generation) {
    reader_stop = eventfd(0, EFD_CLOEXEC | EFD_NONBLOCK);
    if (reader_stop < 0) return false;
    if (pthread_create(&reader, NULL, midi_seq_reader, (void *)(uintptr_t)generation) == 0) return true;
    close(reader_stop);
    reader_stop = -1;
    return false;
}
#endif
