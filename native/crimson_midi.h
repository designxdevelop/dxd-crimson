// One selected MIDI input per editor. The platform driver only delivers
// timestamped channel messages. The UI owns routing, learning and the score.
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

void crimson_midi_add(uintptr_t endpoint, const char *name);
void crimson_midi_receive(unsigned generation, uint64_t ms, unsigned status, unsigned key, unsigned value);
void crimson_midi_lost(unsigned generation);
void crimson_midi_mix(float *left, float *right, size_t stride, size_t frames);

// The UI thread owns the port. Drivers timestamp and enqueue input on arrival.
uint64_t crimson_av_midi_clock(void);
void crimson_midi_enumerate(void);
bool crimson_midi_connect(uintptr_t endpoint, unsigned generation);
void crimson_midi_disconnect(void);
bool crimson_midi_alive(void);
bool crimson_midi_output(bool enabled);
// UI health check. A device switch may have stopped the audio engine.
bool crimson_midi_output_ready(void);
