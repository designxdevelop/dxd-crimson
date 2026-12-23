// No sharing picker, stream start, audio or screen access. --layout constructs a hidden panel.
// Compile by itself. Importing the implementation exposes its private state machine to the fakes.
#import "../native/crimson_capture.m"
#include <assert.h>

@interface FakeStream : NSObject
@property NSUInteger stops;
@property BOOL detached;
@property (copy) void (^reply)(NSError *);
@end
@implementation FakeStream
- (void)stopCaptureWithCompletionHandler:(void (^)(NSError *))callback {
    self.stops++;
    self.reply = callback;
}
- (BOOL)removeRecordingOutput:(id)output error:(NSError **)error {
    self.detached = YES;
    return YES;
}
@end

@interface FakePicker : NSObject
@property BOOL active, removed;
@property id defaultConfiguration, maximumStreamCount;
@end
@implementation FakePicker
- (void)removeObserver:(id)observer { self.removed = YES; }
@end

@interface FakeSource : NSObject
@property SCShareableContentStyle style;
@property CGRect contentRect;
@property float pointPixelScale;
@end
@implementation FakeSource
@end

@interface Result : NSObject
@property NSUInteger calls;
@property (copy) NSString *path, *error;
@end
@implementation Result
@end

static NSString *directory, *destination, *staging;
static Result *result;
static FakeStream *stream;
static SCRecordingOutput *output;
static NSFileManager *files;

static void drain(void) {
    __block BOOL done = NO;
    dispatch_async(dispatch_get_main_queue(), ^{ done = YES; });
    for (int i = 0; !done && i < 20; i++) CFRunLoopRunInMode(kCFRunLoopDefaultMode, 0.01, true);
    assert(done);
}

static void writeMovie(NSString *path, NSString *movie) {
    assert([movie writeToFile:path atomically:YES encoding:NSUTF8StringEncoding error:nil]);
}

static NSString *readMovie(NSString *path) {
    return [NSString stringWithContentsOfFile:path encoding:NSUTF8StringEncoding error:nil];
}

static CrimsonRecorder *fixture(void) {
    assert(!CrimsonIsCapturing());
    CrimsonRecorder *r = [CrimsonRecorder new];
    currentRecorder = r;
    atomic_store(&captureBusy, true);
    result = [Result new];
    Result *answer = result;
    r.completion = ^(NSString *path, NSString *error) {
        assert(NSThread.isMainThread && !CrimsonIsCapturing());
        assert(++answer.calls == 1);
        answer.path = path;
        answer.error = error;
    };
    destination = [directory stringByAppendingPathComponent:[NSUUID.UUID.UUIDString stringByAppendingString:@".mp4"]];
    staging = [directory stringByAppendingPathComponent:[NSUUID.UUID.UUIDString stringByAppendingString:@".mp4"]];
    stream = [FakeStream new];
    output = (SCRecordingOutput *)[NSObject new];
    r.destination = destination;
    r.staging = staging;
    r.stream = (SCStream *)stream;
    r.output = output;
    r.phase = Starting;
    return r;
}

static CrimsonRecorder *recording(void) {
    CrimsonRecorder *r = fixture();
    [r startedWithError:nil];
    [r recordingOutputDidStartRecording:output];
    drain();
    assert(r.phase == Recording && CrimsonIsCapturing());
    writeMovie(staging, @"take");
    return r;
}

static void sizingAndSettings(void) {
    assert(CGSizeEqualToSize(captureSize(CGSizeMake(1920, 1080), 2, 2160), CGSizeMake(3840, 2160)));
    assert(CGSizeEqualToSize(captureSize(CGSizeMake(2880, 5120), 1, 2160), CGSizeMake(2160, 3840)));
    assert(CGSizeEqualToSize(captureSize(CGSizeMake(1600, 900), 2, 1440), CGSizeMake(2560, 1440)));
    assert(CGSizeEqualToSize(captureSize(CGSizeMake(1600, 1600), 2, 1080), CGSizeMake(1080, 1080)));
    assert(CGSizeEqualToSize(captureSize(CGSizeMake(901, 359), 1, 1080), CGSizeMake(900, 358)));
    assert(CGSizeEqualToSize(captureSize(CGSizeMake(NAN, 32), 1, 1080), CGSizeZero));
    assert(CGSizeEqualToSize(captureSize(CGSizeMake(512, 512), 0, 1080), CGSizeZero));
    assert([clockText(3599.5) isEqual:@"59:59"]);
    assert([clockText(3601) isEqual:@"1:00:01"]);
    assert([clockText(NAN) isEqual:@"00:00"]);

    SCStreamConfiguration *c = streamConfiguration(CGSizeMake(3840, 2160), (CaptureOptions){ .fps = 60, .clicks = YES });
    assert(c.width == 3840 && c.height == 2160);
    assert(CMTimeCompare(c.minimumFrameInterval, CMTimeMake(1, 60)) == 0);
    assert(!c.capturesAudio && !c.captureMicrophone && c.excludesCurrentProcessAudio);
    assert(!c.showsCursor && c.showMouseClicks && c.pixelFormat == kCVPixelFormatType_32BGRA);
    assert(c.captureDynamicRange == SCCaptureDynamicRangeSDR && !c.includeChildWindows && c.preservesAspectRatio);
    c = streamConfiguration(CGSizeMake(640, 480), (CaptureOptions){ .fps = 30, .cursor = YES, .macAudio = YES, .microphone = YES });
    assert(c.capturesAudio && c.captureMicrophone && c.showsCursor && !c.showMouseClicks);
    assert([captureError([NSError errorWithDomain:SCStreamErrorDomain code:SCStreamErrorUserDeclined userInfo:nil])
        containsString:@"System Settings"]);
}

static void rejectInvalidStarts(void) {
    __block NSUInteger errors = 0;
    CrimsonCaptureCompletion reject = ^(NSString *path, NSString *message) {
        assert(!path && message.length && NSThread.isMainThread);
        errors++;
    };
    NSString *existing = [directory stringByAppendingPathComponent:@"old.mp4"];
    writeMovie(existing, @"old");
    CrimsonStartCapture(existing, reject);
    CrimsonStartCapture(@"relative.mp4", reject);
    CrimsonStartCapture([directory stringByAppendingPathComponent:@"test.mov"], reject);
    assert(errors == 3 && [readMovie(existing) isEqual:@"old"] && !CrimsonIsCapturing());

    CrimsonRecorder *r = fixture();
    r.phase = Picking;
    CrimsonStartCapture(destination, reject);
    assert(errors == 4 && currentRecorder == r);
    FakePicker *picker = [FakePicker new];
    r.picker = (SCContentSharingPicker *)picker;
    r.previousStreamCount = @3;
    picker.active = YES;
    [r contentSharingPicker:r.picker didCancelForStream:nil];
    drain();
    assert(picker.removed && !picker.active && [picker.maximumStreamCount isEqual:@3]);
    assert(result.calls == 1 && !result.path && !result.error && !stream.stops);
    CrimsonStopCapture();
    CrimsonCancelCapture();
    assert(!CrimsonIsCapturing());

    r = fixture();
    r.phase = Picking;
    r.picker = (SCContentSharingPicker *)picker;
    FakeSource *source = [FakeSource new];
    source.style = SCShareableContentStyleApplication;
    [r contentSharingPicker:r.picker didUpdateWithFilter:(SCContentFilter *)source forStream:nil];
    drain();
    assert(result.calls == 1 && [result.error containsString:@"one window"]);

    r = fixture();
    r.phase = Picking;
    r.picker = (SCContentSharingPicker *)picker;
    source.style = SCShareableContentStyleWindow;
    [r contentSharingPicker:r.picker didUpdateWithFilter:(SCContentFilter *)source forStream:nil];
    drain();
    assert(result.calls == 1 && [result.error containsString:@"too small"]);

    r = fixture();
    r.phase = Countdown;
    CrimsonStopCapture();
    assert(result.calls == 1 && !result.path && !result.error && !stream.stops);
}

static void stopAndPublish(void) {
    CrimsonRecorder *r = recording();
    CrimsonStopCapture();
    CrimsonStopCapture();
    assert(stream.stops == 1 && !result.calls);
    stream.reply(nil);
    drain();
    assert(!result.calls && ![files fileExistsAtPath:destination]);
    [r recordingOutputDidFinishRecording:output];
    [r recordingOutputDidFinishRecording:output];
    [r recordingOutput:output didFailWithError:[NSError errorWithDomain:@"late" code:1 userInfo:nil]];
    drain();
    assert(result.calls == 1 && !result.error && [result.path isEqual:destination]);
    assert([readMovie(destination) isEqual:@"take"] && ![files fileExistsAtPath:staging]);

    r = recording();
    writeMovie(destination, @"from another process");
    [r recordingOutputDidFinishRecording:output];
    drain();
    assert(!result.calls && stream.stops == 1);
    stream.reply(nil);
    drain();
    assert(result.calls == 1 && [readMovie(destination) isEqual:@"from another process"]);
    assert([result.path isEqual:staging] && [readMovie(staging) isEqual:@"take"]);

    r = recording();
    [r stream:(SCStream *)stream didStopWithError:[NSError errorWithDomain:SCStreamErrorDomain code:SCStreamErrorUserStopped userInfo:nil]];
    drain();
    assert(!result.calls && stream.stops == 0);
    [r recordingOutputDidFinishRecording:output];
    drain();
    assert(result.calls == 1 && !result.error && [readMovie(destination) isEqual:@"take"]);
}

static void cancellationAndErrors(void) {
    CrimsonRecorder *r = fixture();
    CrimsonCancelCapture();
    assert(!result.calls && stream.stops == 0);
    [r startedWithError:nil]; // user cancelled while waiting for start
    assert(stream.stops == 1);
    writeMovie(staging, @"discarded");
    [r recordingOutputDidFinishRecording:output];
    stream.reply(nil);
    drain();
    assert(result.calls == 1 && !result.path && !result.error && ![files fileExistsAtPath:staging]);

    r = fixture();
    [r startedWithError:[NSError errorWithDomain:SCStreamErrorDomain code:SCStreamErrorFailedToStartAudioCapture userInfo:nil]];
    assert(result.calls == 1 && !result.path && [result.error containsString:@"Mac audio"]);

    r = recording();
    [r recordingOutput:output didFailWithError:[NSError errorWithDomain:@"writer" code:1 userInfo:nil]];
    drain();
    assert(!result.calls && stream.stops == 1);
    stream.reply(nil);
    drain();
    assert(result.calls == 1 && !result.path && [result.error containsString:staging]);
    assert([readMovie(staging) isEqual:@"take"] && ![files fileExistsAtPath:destination]);

    r = recording();
    writeMovie(staging, @"");
    [r recordingOutputDidFinishRecording:output];
    drain();
    stream.reply(nil);
    drain();
    assert(result.calls == 1 && !result.path && [result.error containsString:@"empty"] && ![files fileExistsAtPath:staging]);

    r = recording();
    CrimsonStopCapture();
    stream.reply([NSError errorWithDomain:SCStreamErrorDomain code:SCStreamErrorInternalError userInfo:nil]);
    drain();
    assert(!result.calls && stream.detached && stream.stops == 2);
    [r recordingOutputDidFinishRecording:output];
    drain();
    assert(result.calls == 1 && [readMovie(destination) isEqual:@"take"]);
}

static void checkLayout(void) {
    [NSApplication.sharedApplication setActivationPolicy:NSApplicationActivationPolicyProhibited];
    CrimsonRecorder *r = [CrimsonRecorder new];
    NSPanel *panel = [r optionsPanel];
    NSView *root = panel.contentView;
    [root layoutSubtreeIfNeeded];
    assert(!panel.visible && !root.hasAmbiguousLayout);
    assert(r.macAudio.state == NSControlStateValueOff && r.microphone.state == NSControlStateValueOff);
    assert(r.delay.selectedSegment == 1 && r.size.selectedSegment == 2);
    for (NSControl *control in @[r.size, r.rate, r.delay, r.macAudio, r.microphone, r.cursor, r.clicks, r.menuBar]) {
        assert(!control.hasAmbiguousLayout);
        NSRect box = [control convertRect:control.bounds toView:root];
        assert(NSContainsRect(root.bounds, box) && NSWidth(box) >= control.fittingSize.width);
    }
    assert(NSMinX([r.clicks convertRect:r.clicks.bounds toView:root]) ==
           NSMinX([r.microphone convertRect:r.microphone.bounds toView:root]));
}

int main(int argc, const char **argv) {
    @autoreleasepool {
        files = NSFileManager.defaultManager;
        directory = [NSTemporaryDirectory() stringByAppendingPathComponent:NSUUID.UUID.UUIDString];
        assert([files createDirectoryAtPath:directory withIntermediateDirectories:NO attributes:nil error:nil]);
        sizingAndSettings();
        rejectInvalidStarts();
        stopAndPublish();
        cancellationAndErrors();
        if (argc == 2 && strcmp(argv[1], "--layout") == 0) checkLayout();
        assert([files removeItemAtPath:directory error:nil]);
        puts("Crimson capture checks passed (synthetic events only)");
    }
}
