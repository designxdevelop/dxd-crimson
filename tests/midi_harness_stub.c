// The standalone player and recorder never enable live MIDI monitoring.
// Fail if the sound callback tries to mix it without an attached controller.
#include "../native/crimson_midi.h"
#include <stdlib.h>

void crimson_midi_mix(float *left, float *right, size_t stride, size_t frames) {
    (void)left; (void)right; (void)stride; (void)frames;
    abort();
}
