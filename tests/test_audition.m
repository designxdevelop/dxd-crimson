// Exercise the native player and mixer without connecting to a sound device.
#import <AVFoundation/AVFoundation.h>
#include <assert.h>

static bool unavailable;
@interface OfflineEngine : AVAudioEngine @end
@implementation OfflineEngine
- (instancetype)init {
    self = [super init];
    AVAudioFormat *f = [[AVAudioFormat alloc] initStandardFormatWithSampleRate:48000 channels:2];
    assert([self enableManualRenderingMode:AVAudioEngineManualRenderingModeOffline format:f maximumFrameCount:512 error:nil]);
    return self;
}
- (BOOL)startAndReturnError:(NSError **)error {
    assert(self.isInManualRenderingMode && self.manualRenderingMode == AVAudioEngineManualRenderingModeOffline);
    return !unavailable && [super startAndReturnError:error];
}
@end

// An offline engine has a rendered edge and no hardware playback edge.
#define AVAudioEngine OfflineEngine
#define AVAudioPlayerNodeCompletionDataPlayedBack AVAudioPlayerNodeCompletionDataRendered
#include "../native/crimson_av.m"

uint64_t blood_mac_set_external_texture(uint64_t host, uint64_t slot, uint64_t kind, uint64_t object, uint64_t flags) { abort(); }

static void render(float left, float right) {
    dispatch_sync(g_audition_queue, ^{
        OfflineEngine *e = g_audition_engine;
        if (!e && !left && !right) return;
        assert(e.running);
        AVAudioPCMBuffer *b = [[AVAudioPCMBuffer alloc] initWithPCMFormat:e.manualRenderingFormat frameCapacity:512];
        assert([e renderOffline:512 toBuffer:b error:nil] == AVAudioEngineManualRenderingStatusSuccess);
        assert(b.frameLength == 512);
        assert(b.floatChannelData[0][100] == left && b.floatChannelData[1][100] == right);
    });
}

static void ended(uint64_t flags) {
    dispatch_sync(g_audition_queue, ^{});
    assert(crimson_av_pull() == (PULL_AUDITION_DONE | flags));
    assert(crimson_av_pull() == 0);
    assert(!g_audition_engine);
}

int main(void) {
    @autoreleasepool {
        float x[2048];
        for (int i = 0; i < 2048; i += 2) { x[i] = .25f; x[i + 1] = -.125f; }
        assert(crimson_av_audition(NULL, 0));
        assert(!crimson_av_audition(x, 2048));
        g_host = 1;
        assert(!crimson_av_audition(NULL, 2048));
        assert(!crimson_av_audition(x, 2047));
        assert(!crimson_av_audition(x, 1600000));
        assert(crimson_av_audition(x, 2048));
        x[200] = 0; // Caller no longer owns the copy being played.
        render(.25f, -.125f);
        for (int i = 0; i < 2048; i += 2) { x[i] = -.125f; x[i + 1] = .25f; }
        assert(crimson_av_audition(x, 2048));
        render(-.125f, .25f);
        assert(!crimson_av_pull());
        render(-.125f, .25f);
        for (int i = 0; i < 100 && g_audition; i++) { usleep(10000); render(0, 0); }
        ended(0);

        assert(crimson_av_audition(x, 2048));
        crimson_av_seek(5);
        ended(0);
        assert(crimson_av_audition(x, 2048));
        crimson_av_play(100);
        assert(!crimson_av_audition(x, 2048));
        crimson_av_play(0);
        ended(0);
        assert(crimson_av_audition(x, 2048));
        assert(crimson_av_audition(NULL, 0));
        ended(0);
        unavailable = true;
        assert(crimson_av_audition(x, 2048));
        ended(PULL_AUDITION_FAILED);

        // A stale failure and a queued stop both precede a successful replacement.
        assert(crimson_av_audition(x, 2048));
        dispatch_sync(g_audition_queue, ^{});
        unavailable = false;
        dispatch_suspend(g_audition_queue);
        assert(crimson_av_audition(x, 2048));
        assert(crimson_av_audition(NULL, 0));
        assert(crimson_av_audition(x, 2048));
        assert(!crimson_av_pull());
        dispatch_resume(g_audition_queue);
        render(-.125f, .25f);
        assert(crimson_av_audition(NULL, 0));
        ended(0);
    }
}
