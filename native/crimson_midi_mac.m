#import <AVFoundation/AVFoundation.h>
#import <CoreMIDI/CoreMIDI.h>
#include <mach/mach_time.h>
#include <string.h>
#include "crimson_midi.h"

static MIDIClientRef client;
static MIDIPortRef port;
static MIDIEndpointRef source;
static mach_timebase_info_data_t scale;
static AVAudioEngine *monitor;

static uint64_t ms_from_ticks(uint64_t ticks) {
    return (uint64_t)((double)ticks * scale.numer / (scale.denom * 1000000.0));
}

uint64_t crimson_av_midi_clock(void) {
    if (!scale.denom) mach_timebase_info(&scale);
    return ms_from_ticks(mach_absolute_time());
}

void crimson_midi_enumerate(void) {
    @autoreleasepool {
        ItemCount count = MIDIGetNumberOfSources();
        for (ItemCount i = 0; i < count; ++i) {
            MIDIEndpointRef endpoint = MIDIGetSource(i);
            SInt32 offline = 0;
            if (!endpoint || (MIDIObjectGetIntegerProperty(endpoint, kMIDIPropertyOffline, &offline) == noErr && offline)) continue;
            CFStringRef name = NULL;
            MIDIObjectGetStringProperty(endpoint, kMIDIPropertyDisplayName, &name);
            crimson_midi_add(endpoint, name ? [(__bridge NSString *)name UTF8String] : NULL);
            if (name) CFRelease(name);
        }
    }
}

bool crimson_midi_connect(uintptr_t id, unsigned generation) {
    source = (MIDIEndpointRef)id;
    (void)crimson_av_midi_clock();
    if (MIDIClientCreate(CFSTR("Crimson"), NULL, NULL, &client) != noErr) return false;
    OSStatus err = MIDIInputPortCreateWithProtocol(client, CFSTR("Crimson Music"), kMIDIProtocol_1_0, &port,
        ^(const MIDIEventList *list, void *ref) {
            (void)ref;
            static const uint8_t words[16] = {1,1,1,2,2,4,1,1,2,2,2,3,3,4,4,4};
            const MIDIEventPacket *packet = &list->packet[0];
            for (UInt32 i = 0; i < list->numPackets; ++i) {
                uint64_t ms = ms_from_ticks(packet->timeStamp ? packet->timeStamp : mach_absolute_time());
                for (UInt32 j = 0; j < packet->wordCount;) {
                    UInt32 word = packet->words[j];
                    unsigned type = word >> 28;
                    if (type == 2) crimson_midi_receive(generation, ms, (word >> 16) & 255, (word >> 8) & 255, word & 255);
                    j += words[type];
                }
                packet = MIDIEventPacketNext(packet);
            }
        });
    return err == noErr && MIDIPortConnectSource(port, source, NULL) == noErr;
}

void crimson_midi_disconnect(void) {
    if (port && source) MIDIPortDisconnectSource(port, source);
    if (port) MIDIPortDispose(port);
    if (client) MIDIClientDispose(client);
    client = 0;
    port = 0;
    source = 0;
}

bool crimson_midi_alive(void) {
    SInt32 offline = 0;
    if (!source || (MIDIObjectGetIntegerProperty(source, kMIDIPropertyOffline, &offline) == noErr && offline)) return false;
    ItemCount count = MIDIGetNumberOfSources();
    for (ItemCount i = 0; i < count; ++i) if (MIDIGetSource(i) == source) return true;
    return false;
}

bool crimson_midi_output(bool enabled) {
    @autoreleasepool {
        if (!enabled) { [monitor stop]; monitor = nil; return true; }
        if (monitor.running) return true;
        monitor = nil;
        @try {
            AVAudioFormat *format = [[AVAudioFormat alloc] initStandardFormatWithSampleRate:48000 channels:2];
            AVAudioSourceNode *sourceNode = [[AVAudioSourceNode alloc] initWithFormat:format
                renderBlock:^OSStatus(BOOL *silent, const AudioTimeStamp *when, AVAudioFrameCount count, AudioBufferList *buffers) {
                    (void)when;
                    for (UInt32 i = 0; i < buffers->mNumberBuffers; ++i)
                        memset(buffers->mBuffers[i].mData, 0, buffers->mBuffers[i].mDataByteSize);
                    if (buffers->mNumberBuffers == 2) {
                        crimson_midi_mix(buffers->mBuffers[0].mData, buffers->mBuffers[1].mData, 1, count);
                        *silent = NO;
                    }
                    return noErr;
                }];
            AVAudioEngine *engine = [AVAudioEngine new];
            [engine attachNode:sourceNode];
            [engine connect:sourceNode to:engine.mainMixerNode format:format];
            if (![engine startAndReturnError:NULL]) return false;
            monitor = engine;
            return true;
        } @catch (NSException *exception) { (void)exception; return false; }
    }
}

bool crimson_midi_output_ready(void) {
    // A configuration change can stop the engine. Rebuild its graph from
    // the UI poll, never on AVAudioEngine's notification queue.
    return crimson_midi_output(true);
}
