// Use miniaudio's actual null device. Timeline playback can use this clock,
// but the MIDI controller must stay usable without claiming it is audible.
#define MA_ENABLE_ONLY_SPECIFIC_BACKENDS
#define MA_ENABLE_NULL
#include "../native/port/sound.c"
#include <assert.h>

static atomic_uint callbacks, warnings;
void play_into(float *out, int n) { (void)out; (void)n; ++callbacks; }
void poke(void) { ++warnings; }
bool media_probe(const char *path, Media *out) { (void)path; (void)out; abort(); }
void crimson_midi_mix(float *left, float *right, size_t stride, size_t frames) {
    (void)left; (void)right; (void)stride; (void)frames;
}

int main(void) {
    assert(!crimson_midi_output(true));
    assert(!crimson_midi_output_ready() && warnings == 1);
    speakers(true);
    unsigned initial = callbacks;
    double deadline = now_ms() + 3000;
    while (callbacks == initial && now_ms() < deadline) sleep_ms(2);
    assert(callbacks > initial && speakers_missing());
    assert(!crimson_midi_output(true)); // a running null clock is still silent
    assert(!crimson_midi_output_ready());
    speakers(false);
    assert(crimson_midi_output(false));
    return 0;
}
