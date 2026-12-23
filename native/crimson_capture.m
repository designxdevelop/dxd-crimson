// The picker grants access only to what the person chooses. Keep its filter intact, including
// on display capture. Never read the global window list or install an input event monitor.
#import "crimson_capture.h"
#import <AppKit/AppKit.h>
#import <AVFoundation/AVFoundation.h>
#import <ScreenCaptureKit/ScreenCaptureKit.h>
#include <stdatomic.h>
#include <sys/stdio.h>
#include <unistd.h>

typedef NS_ENUM(NSUInteger, CapturePhase) {
    Configuring, Authorizing, Picking, Countdown, Starting, Recording, Finishing, Finished
};

typedef struct {
    int lines, fps, delay;
    BOOL cursor, clicks, macAudio, microphone, menuBar;
} CaptureOptions;

// Match the Retina backing pixels and orientation. Never upscale a small window to hit a cap.
// Round down to even dimensions for 4:2:0. Reject vanished windows instead of recording black.
static CGSize captureSize(CGSize points, CGFloat pixelScale, int lines) {
    CGFloat w = points.width * pixelScale, h = points.height * pixelScale;
    if (!isfinite(w) || !isfinite(h) || w < 2 || h < 2 || pixelScale <= 0) return CGSizeZero;
    CGFloat k = MIN(1, MIN(lines / MIN(w, h), (lines * 16.0 / 9.0) / MAX(w, h)));
    return CGSizeMake(2 * floor(w * k / 2), 2 * floor(h * k / 2));
}

static SCStreamConfiguration *streamConfiguration(CGSize size, CaptureOptions options) {
    SCStreamConfiguration *c = [SCStreamConfiguration new];
    c.streamName = @"Crimson";
    c.width = (size_t)size.width;
    c.height = (size_t)size.height;
    c.minimumFrameInterval = CMTimeMake(1, options.fps);
    c.captureResolution = SCCaptureResolutionBest;
    c.scalesToFit = YES;
    c.preservesAspectRatio = YES;
    c.ignoreShadowsSingleWindow = YES;
    c.includeChildWindows = NO;
    // The direct file recorder on macOS 15 requires SDR. System click rings require BGRA.
    c.captureDynamicRange = SCCaptureDynamicRangeSDR;
    c.pixelFormat = kCVPixelFormatType_32BGRA;
    c.colorSpaceName = kCGColorSpaceITUR_709;
    c.showsCursor = options.cursor;
    c.showMouseClicks = options.clicks;
    c.capturesAudio = options.macAudio;
    c.excludesCurrentProcessAudio = YES;
    c.captureMicrophone = options.microphone;
    c.sampleRate = 48000;
    c.channelCount = 2;
    return c;
}

static NSString *captureError(NSError *error) {
    if ([error.domain isEqualToString:SCStreamErrorDomain]) {
        switch (error.code) {
            case SCStreamErrorUserDeclined:
                return @"Allow Crimson in System Settings › Privacy & Security › Screen & System Audio Recording, then try again.";
            case SCStreamErrorFailedToStartMicrophoneCapture:
                return @"Check your microphone and allow Crimson in System Settings › Privacy & Security › Microphone, or record without it.";
            case SCStreamErrorFailedToStartAudioCapture:
                return @"Mac audio couldn’t start. Check Screen & System Audio Recording in Privacy & Security or turn off Mac audio.";
            case SCStreamErrorNoCaptureSource:
                return @"That window or display is no longer available. Choose another source.";
        }
    }
    return error.localizedDescription.length ? [@"Screen recording failed. " stringByAppendingString:error.localizedDescription] :
        @"Screen recording failed. Try a smaller size or another window.";
}

static NSString *clockText(NSTimeInterval seconds) {
    NSUInteger n = isfinite(seconds) && seconds >= 0 ? (NSUInteger)seconds : 0;
    if (n >= 3600) return [NSString stringWithFormat:@"%lu:%02lu:%02lu", n / 3600, n / 60 % 60, n % 60];
    return [NSString stringWithFormat:@"%02lu:%02lu", n / 60, n % 60];
}

// The movie is written beside its destination. Publish only after SCRecordingOutput has closed
// it, atomically and without replacing a file another job might have created in the meantime.
static NSString *publishMovie(NSString *staging, NSString *destination) {
    if (renamex_np(staging.fileSystemRepresentation, destination.fileSystemRepresentation, RENAME_EXCL) == 0)
        return destination;
    // Keep the complete recording under its unique name on a collision or an older filesystem.
    return staging;
}

@interface CrimsonRecorder : NSObject <SCContentSharingPickerObserver, SCStreamDelegate, SCRecordingOutputDelegate, NSWindowDelegate>
@property CapturePhase phase;
@property CaptureOptions options;
@property (copy) NSString *destination, *staging, *failure, *streamError;
@property (copy) CrimsonCaptureCompletion completion;
@property NSPanel *panel;
@property NSSegmentedControl *size, *rate, *delay;
@property NSButton *cursor, *clicks, *macAudio, *microphone, *menuBar;
@property NSTextField *countLabel;
@property NSStatusItem *status;
@property NSMenuItem *stopItem, *discardItem;
@property SCContentSharingPicker *picker;
@property SCContentSharingPickerConfiguration *previousConfiguration;
@property NSNumber *previousStreamCount;
@property BOOL previousActive;
@property SCStream *stream;
@property SCRecordingOutput *output;
@property BOOL streamStarted, stopSent, streamStopped, movieReady, discard;
@property NSTimeInterval startTime;
@property id activity;
- (void)requestStopSaving:(BOOL)save;
@end

// AppKit and every state change run on the main queue, including all delegate callbacks.
// Only the read-only busy signal can be observed from another thread.
static CrimsonRecorder *currentRecorder;
static atomic_bool captureBusy;

@implementation CrimsonRecorder

- (void)dismissPanel {
    self.panel.delegate = nil;
    if (self.panel.sheetParent) [self.panel.sheetParent endSheet:self.panel];
    [self.panel orderOut:nil];
    self.panel = nil;
}

- (void)completeWithPath:(NSString *)path error:(NSString *)message {
    if (self.phase == Finished) return;
    self.phase = Finished;
    [self dismissPanel];
    if (self.picker) {
        [self.picker removeObserver:self];
        self.picker.active = self.previousActive;
        self.picker.defaultConfiguration = self.previousConfiguration;
        self.picker.maximumStreamCount = self.previousStreamCount;
        self.picker = nil;
    }
    if (self.status) [NSStatusBar.systemStatusBar removeStatusItem:self.status];
    if (self.activity) [NSProcessInfo.processInfo endActivity:self.activity];
    self.status = nil;
    self.activity = nil;
    self.stream = nil;
    self.output = nil;
    if (!path && self.staging) {
        // A disk error or timeout can arrive after a long take. Leave any recoverable data
        // in the project. Only discard a nonempty movie when explicitly asked.
        if (!self.discard && [NSFileManager.defaultManager attributesOfItemAtPath:self.staging error:nil].fileSize)
            message = [NSString stringWithFormat:@"%@ Unfinished file saved at %@", message ?: @"Recording interrupted.", self.staging];
        else if (unlink(self.staging.fileSystemRepresentation) != 0 && errno != ENOENT)
            message = [@"Couldn’t remove the unfinished recording at " stringByAppendingString:self.staging];
    }
    CrimsonCaptureCompletion done = self.completion;
    self.completion = nil;
    currentRecorder = nil;
    atomic_store(&captureBusy, false);
    done(path, message);
}

- (BOOL)windowShouldClose:(NSWindow *)sender {
    [self requestStopSaving:NO];
    return NO;
}

- (void)cancel:(id)sender { [self requestStopSaving:NO]; }
- (void)save:(id)sender { [self requestStopSaving:YES]; }

// MARK: Recording options

static NSStackView *row(NSArray<NSView *> *items) {
    NSStackView *stack = [NSStackView stackViewWithViews:items];
    stack.orientation = NSUserInterfaceLayoutOrientationHorizontal;
    stack.alignment = NSLayoutAttributeCenterY;
    stack.spacing = 16;
    return stack;
}

static NSButton *checkbox(NSString *title, BOOL on) {
    NSButton *button = [NSButton checkboxWithTitle:title target:nil action:nil];
    button.state = on ? NSControlStateValueOn : NSControlStateValueOff;
    return button;
}

static NSSegmentedControl *choices(NSString *label, NSArray<NSString *> *names, NSInteger index) {
    NSSegmentedControl *control = [NSSegmentedControl segmentedControlWithLabels:names
        trackingMode:NSSegmentSwitchTrackingSelectOne target:nil action:nil];
    control.selectedSegment = index;
    control.accessibilityLabel = label;
    return control;
}

static NSPanel *capturePanel(NSString *title, NSStackView *stack, BOOL countdown) {
    NSWindowStyleMask style = NSWindowStyleMaskTitled | NSWindowStyleMaskClosable;
    if (countdown) style |= NSWindowStyleMaskNonactivatingPanel;
    NSPanel *panel = [[NSPanel alloc] initWithContentRect:NSMakeRect(0, 0, 440, 320)
        styleMask:style backing:NSBackingStoreBuffered defer:YES];
    panel.title = title;
    panel.releasedWhenClosed = NO;
    panel.hidesOnDeactivate = NO;
    panel.appearance = [NSAppearance appearanceNamed:NSAppearanceNameDarkAqua];
    panel.backgroundColor = [NSColor colorWithWhite:0.105 alpha:1];
    NSView *root = panel.contentView;
    stack.translatesAutoresizingMaskIntoConstraints = NO;
    [root addSubview:stack];
    [NSLayoutConstraint activateConstraints:@[
        [stack.topAnchor constraintEqualToAnchor:root.topAnchor constant:18],
        [stack.leadingAnchor constraintEqualToAnchor:root.leadingAnchor constant:22],
        [stack.trailingAnchor constraintEqualToAnchor:root.trailingAnchor constant:-22],
        [stack.bottomAnchor constraintEqualToAnchor:root.bottomAnchor constant:-20],
    ]];
    [panel setContentSize:root.fittingSize];
    return panel;
}

- (NSPanel *)optionsPanel {
    self.size = choices(@"Maximum size", @[@"1080p", @"1440p", @"4K"], 2);
    self.rate = choices(@"Maximum frame rate", @[@"30 fps", @"60 fps"], 0);
    self.delay = choices(@"Countdown", @[@"Off", @"3 sec", @"5 sec"], 1);
    self.cursor = checkbox(@"Show cursor", YES);
    self.clicks = checkbox(@"Highlight clicks", YES);
    self.macAudio = checkbox(@"Mac audio", NO);
    self.microphone = checkbox(@"Microphone", NO);
    self.menuBar = checkbox(@"Include menu bar", NO);
    self.menuBar.toolTip = @"Applies when sharing an entire display.";
    self.macAudio.toolTip = @"Mac audio may include sound from other windows. Crimson’s own playback is excluded.";
    self.microphone.toolTip = @"Use the default microphone selected in System Settings.";
    // A development binary outside Crimson.app has no privacy description. Never prompt from it.
    if (![NSBundle.mainBundle objectForInfoDictionaryKey:@"NSMicrophoneUsageDescription"]) {
        self.microphone.enabled = NO;
        self.microphone.toolTip = @"Open Crimson.app to record your microphone.";
    }
    NSGridView *grid = [NSGridView gridViewWithViews:@[
        @[[NSTextField labelWithString:@"Maximum size"], self.size],
        @[[NSTextField labelWithString:@"Frame rate"], self.rate],
        @[[NSTextField labelWithString:@"Pointer"], row(@[self.cursor, self.clicks])],
        @[[NSTextField labelWithString:@"Sound"], row(@[self.macAudio, self.microphone])],
        @[[NSTextField labelWithString:@"Full display"], self.menuBar],
        @[[NSTextField labelWithString:@"Countdown"], self.delay],
    ]];
    grid.xPlacement = NSGridCellPlacementLeading;
    grid.yPlacement = NSGridCellPlacementCenter;
    [grid columnAtIndex:0].width = 122;
    [self.macAudio.widthAnchor constraintEqualToAnchor:self.cursor.widthAnchor].active = YES;
    grid.columnSpacing = 24;
    grid.rowSpacing = 13;

    NSTextField *info = [NSTextField wrappingLabelWithString:
        @"Crimson saves an SDR MP4 at up to the source size. A full display can include notifications and other apps. Stop from the menu bar timer or return to Crimson."];
    info.textColor = NSColor.secondaryLabelColor;
    info.font = [NSFont systemFontOfSize:12];
    info.preferredMaxLayoutWidth = 394;
    [info.widthAnchor constraintEqualToConstant:394].active = YES;
    NSButton *cancel = [NSButton buttonWithTitle:@"Cancel" target:self action:@selector(cancel:)];
    NSButton *choose = [NSButton buttonWithTitle:@"Choose Window or Display…" target:self action:@selector(choose:)];
    choose.bezelColor = [NSColor colorWithSRGBRed:0.88 green:0.125 blue:0.24 alpha:1];
    choose.keyEquivalent = @"\r";
    cancel.keyEquivalent = @"\e";
    NSView *spacer = [NSView new];
    [spacer setContentHuggingPriority:NSLayoutPriorityDefaultLow forOrientation:NSLayoutConstraintOrientationHorizontal];
    NSStackView *actions = row(@[spacer, cancel, choose]);
    NSStackView *stack = [NSStackView stackViewWithViews:@[grid, info, actions]];
    stack.orientation = NSUserInterfaceLayoutOrientationVertical;
    stack.alignment = NSLayoutAttributeLeading;
    stack.spacing = 19;
    [actions.trailingAnchor constraintEqualToAnchor:stack.trailingAnchor].active = YES;
    return capturePanel(@"Record Screen", stack, NO);
}

- (void)showOptions {
    self.panel = [self optionsPanel];
    self.panel.delegate = self;
    NSWindow *parent = NSApp.mainWindow;
    if (parent && !parent.attachedSheet) [parent beginSheet:self.panel completionHandler:nil];
    else {
        [self.panel center];
        [self.panel makeKeyAndOrderFront:nil];
    }
}

- (void)choose:(id)sender {
    if (self.phase != Configuring) return;
    self.options = (CaptureOptions){
        .lines = self.size.selectedSegment == 0 ? 1080 : self.size.selectedSegment == 1 ? 1440 : 2160,
        .fps = self.rate.selectedSegment == 1 ? 60 : 30,
        .delay = self.delay.selectedSegment == 0 ? 0 : self.delay.selectedSegment == 2 ? 5 : 3,
        .cursor = self.cursor.state == NSControlStateValueOn,
        .clicks = self.clicks.state == NSControlStateValueOn,
        .macAudio = self.macAudio.state == NSControlStateValueOn,
        .microphone = self.microphone.state == NSControlStateValueOn,
        .menuBar = self.menuBar.state == NSControlStateValueOn,
    };
    self.phase = Authorizing;
    [self dismissPanel];
    if (!self.options.microphone) {
        dispatch_async(dispatch_get_main_queue(), ^{
            if (self.phase == Authorizing) [self presentPicker];
        });
        return;
    }
    [AVCaptureDevice requestAccessForMediaType:AVMediaTypeAudio completionHandler:^(BOOL granted) {
        dispatch_async(dispatch_get_main_queue(), ^{
            if (self.phase != Authorizing) return;
            if (granted) [self presentPicker];
            else [self completeWithPath:nil error:@"Allow Crimson in System Settings › Privacy & Security › Microphone or turn off Microphone."];
        });
    }];
}

// MARK: Source selection

- (void)presentPicker {
    self.phase = Picking;
    self.picker = SCContentSharingPicker.sharedPicker;
    self.previousConfiguration = self.picker.defaultConfiguration;
    self.previousStreamCount = self.picker.maximumStreamCount;
    self.previousActive = self.picker.active;
    SCContentSharingPickerConfiguration *config = [SCContentSharingPickerConfiguration new];
    config.allowedPickerModes = SCContentSharingPickerModeSingleWindow | SCContentSharingPickerModeSingleDisplay;
    config.allowsChangingSelectedContent = NO;
    self.picker.defaultConfiguration = config;
    self.picker.maximumStreamCount = @1;
    [self.picker addObserver:self];
    self.picker.active = YES;
    [self.picker present];
}

- (void)contentSharingPicker:(SCContentSharingPicker *)picker didCancelForStream:(SCStream *)stream {
    dispatch_async(dispatch_get_main_queue(), ^{
        if (self.phase == Picking && self.picker == picker && !stream) [self completeWithPath:nil error:nil];
    });
}

- (void)contentSharingPickerStartDidFailWithError:(NSError *)error {
    dispatch_async(dispatch_get_main_queue(), ^{
        if (self.phase == Picking) [self completeWithPath:nil error:captureError(error)];
    });
}

- (void)contentSharingPicker:(SCContentSharingPicker *)picker didUpdateWithFilter:(SCContentFilter *)filter forStream:(SCStream *)stream {
    dispatch_async(dispatch_get_main_queue(), ^{
        if (self.phase != Picking || self.picker != picker || stream) return;
        if (filter.style != SCShareableContentStyleWindow && filter.style != SCShareableContentStyleDisplay) {
            [self completeWithPath:nil error:@"Choose one window or one display."];
            return;
        }
        if (filter.style == SCShareableContentStyleDisplay) filter.includeMenuBar = self.options.menuBar;
        CGSize pixels = captureSize(filter.contentRect.size, filter.pointPixelScale, self.options.lines);
        if (pixels.width < 16 || pixels.height < 16) {
            [self completeWithPath:nil error:@"The selected source is too small to record. Enlarge it or choose another one."];
            return;
        }
        self.phase = Countdown;
        [self showControls:pixels];
        if (!self.status.button) {
            [self completeWithPath:nil error:@"Couldn’t show the recording controls. Try again from Crimson."];
            return;
        }
        [self countDown:self.options.delay filter:filter pixels:pixels];
    });
}

// MARK: Controls that remain available when another app is frontmost

- (void)showControls:(CGSize)size {
    self.status = [NSStatusBar.systemStatusBar statusItemWithLength:NSVariableStatusItemLength];
    NSStatusBarButton *button = self.status.button;
    NSImage *record = [NSImage imageWithSystemSymbolName:@"record.circle" accessibilityDescription:@"Crimson recording controls"];
    button.image = [record imageWithSymbolConfiguration:[NSImageSymbolConfiguration configurationWithPaletteColors:@[NSColor.systemRedColor]]];
    button.imagePosition = NSImageLeading;
    button.font = [NSFont monospacedDigitSystemFontOfSize:13 weight:NSFontWeightMedium];
    button.toolTip = @"Crimson screen recording";
    NSMenu *menu = [NSMenu new];
    menu.autoenablesItems = NO;
    NSString *details = [NSString stringWithFormat:@"Crimson  ·  %.0f × %.0f  ·  %d fps", size.width, size.height, self.options.fps];
    [menu addItemWithTitle:details action:nil keyEquivalent:@""].enabled = NO;
    [menu addItem:NSMenuItem.separatorItem];
    self.stopItem = [menu addItemWithTitle:@"Cancel Countdown" action:@selector(save:) keyEquivalent:@""];
    self.stopItem.target = self;
    self.discardItem = [menu addItemWithTitle:@"Discard Recording" action:nil keyEquivalent:@""];
    self.discardItem.hidden = YES;
    NSMenu *confirm = [NSMenu new];
    [confirm addItemWithTitle:@"Discard This Take" action:@selector(cancel:) keyEquivalent:@""].target = self;
    self.discardItem.submenu = confirm;
    self.status.menu = menu;
}

- (void)countDown:(int)seconds filter:(SCContentFilter *)filter pixels:(CGSize)size {
    if (self.phase != Countdown) return;
    if (seconds == 0) {
        [self dismissPanel];
        [self start:filter pixels:size];
        return;
    }
    if (!self.panel) {
        self.countLabel = [NSTextField labelWithString:@"Recording starts in 5"];
        self.countLabel.font = [NSFont monospacedDigitSystemFontOfSize:17 weight:NSFontWeightSemibold];
        NSButton *cancel = [NSButton buttonWithTitle:@"Cancel" target:self action:@selector(cancel:)];
        self.panel = capturePanel(@"Crimson", row(@[self.countLabel, cancel]), YES);
        self.panel.delegate = self;
        self.panel.floatingPanel = YES;
        self.panel.collectionBehavior = NSWindowCollectionBehaviorCanJoinAllSpaces | NSWindowCollectionBehaviorFullScreenAuxiliary;
        [self.panel center];
        [self.panel orderFrontRegardless];
    }
    self.countLabel.stringValue = [NSString stringWithFormat:@"Recording starts in %d", seconds];
    self.status.button.title = [NSString stringWithFormat:@" %d", seconds];
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_SEC), dispatch_get_main_queue(), ^{
        [self countDown:seconds - 1 filter:filter pixels:size];
    });
}

- (void)updateClock {
    if (self.phase != Recording || !self.status) return;
    // A static desktop may send no frames for a while. Keep the clock moving nonetheless.
    self.status.button.title = [@" " stringByAppendingString:clockText(NSProcessInfo.processInfo.systemUptime - self.startTime)];
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_SEC / 2), dispatch_get_main_queue(), ^{
        [self updateClock];
    });
}

// MARK: File recording

- (void)start:(SCContentFilter *)filter pixels:(CGSize)size {
    self.phase = Starting;
    self.stopItem.title = @"Stop and Add to Timeline";
    self.status.button.title = @" Starting";
    self.activity = [NSProcessInfo.processInfo beginActivityWithOptions:NSActivityUserInitiated | NSActivityIdleSystemSleepDisabled
        reason:@"Recording a screen in Crimson"];

    NSString *name = [NSString stringWithFormat:@"Screen-%@.mp4", NSUUID.UUID.UUIDString];
    self.staging = [self.destination.stringByDeletingLastPathComponent stringByAppendingPathComponent:name];
    SCRecordingOutputConfiguration *file = [SCRecordingOutputConfiguration new];
    file.outputURL = [NSURL fileURLWithPath:self.staging];
    file.outputFileType = AVFileTypeMPEG4;
    file.videoCodecType = [file.availableVideoCodecTypes containsObject:AVVideoCodecTypeHEVC] ? AVVideoCodecTypeHEVC : AVVideoCodecTypeH264;
    self.output = [[SCRecordingOutput alloc] initWithConfiguration:file delegate:self];
    self.stream = [[SCStream alloc] initWithFilter:filter configuration:streamConfiguration(size, self.options) delegate:self];
    NSError *error = nil;
    if (!self.output || ![self.stream addRecordingOutput:self.output error:&error]) {
        [self completeWithPath:nil error:captureError(error)];
        return;
    }
    __weak SCStream *starting = self.stream;
    [self.stream startCaptureWithCompletionHandler:^(NSError *startError) {
        dispatch_async(dispatch_get_main_queue(), ^{
            // The framework may finish starting after a cancellation timed out.
            if (self.phase == Finished && !startError) [starting stopCaptureWithCompletionHandler:nil];
            else [self startedWithError:startError];
        });
    }];
    __weak CrimsonRecorder *recorder = self;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 30 * NSEC_PER_SEC), dispatch_get_main_queue(), ^{
        CrimsonRecorder *r = recorder;
        if (r.phase == Starting) {
            r.failure = @"No video arrived. Make sure the selected window is open and try again.";
            [r requestStopSaving:YES];
        }
    });
}

// SCStream and SCRecordingOutput finish independently. A stop during startup must still stop
// a late successful start, and a successful stop alone does not mean the MP4 is ready to read.
- (void)startedWithError:(NSError *)error {
    if (self.phase == Finished) return;
    if (error) {
        [self completeWithPath:nil error:self.discard ? nil : captureError(error)];
        return;
    }
    self.streamStarted = YES;
    if (self.phase == Finishing) [self settle];
}

- (void)recordingOutputDidStartRecording:(SCRecordingOutput *)recordingOutput {
    dispatch_async(dispatch_get_main_queue(), ^{
        if (self.output != recordingOutput) return;
        self.streamStarted = YES;
        if (self.phase == Starting) {
            self.phase = Recording;
            self.startTime = NSProcessInfo.processInfo.systemUptime;
            self.discardItem.hidden = NO;
            [self updateClock];
        } else if (self.phase == Finishing) [self settle];
    });
}

- (void)recordingOutputDidFinishRecording:(SCRecordingOutput *)recordingOutput {
    dispatch_async(dispatch_get_main_queue(), ^{
        if (self.output != recordingOutput) return;
        self.movieReady = YES;
        self.streamStarted = YES;
        [self requestStopSaving:YES];
    });
}

- (void)recordingOutput:(SCRecordingOutput *)recordingOutput didFailWithError:(NSError *)error {
    dispatch_async(dispatch_get_main_queue(), ^{
        if (self.output != recordingOutput) return;
        self.failure = captureError(error);
        [self requestStopSaving:YES];
    });
}

- (void)stream:(SCStream *)stream didStopWithError:(NSError *)error {
    dispatch_async(dispatch_get_main_queue(), ^{
        if (self.stream != stream) return;
        self.streamStopped = YES;
        // Control Center's Stop button is a request to keep the take, just like our own.
        self.streamError = captureError(error);
        if (!self.streamStarted && !self.movieReady && error.code != SCStreamErrorUserStopped)
            self.failure = self.streamError;
        [self requestStopSaving:YES];
    });
}

- (void)streamDidBecomeInactive:(SCStream *)stream {
    dispatch_async(dispatch_get_main_queue(), ^{
        if (self.stream == stream) [self requestStopSaving:YES];
    });
}

- (void)requestStopSaving:(BOOL)save {
    if (self.phase == Finished) return;
    if (self.phase < Starting) {
        [self completeWithPath:nil error:nil];
        return;
    }
    if (!save) self.discard = YES;
    if (self.phase != Finishing) {
        self.phase = Finishing;
        self.status.button.title = @" Finishing";
        self.stopItem.enabled = NO;
        self.discardItem.hidden = YES;
        __weak CrimsonRecorder *recorder = self;
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 30 * NSEC_PER_SEC), dispatch_get_main_queue(), ^{
            CrimsonRecorder *r = recorder;
            if (r.phase != Finishing) return;
            if (!r.streamStopped) [r.stream stopCaptureWithCompletionHandler:nil];
            [r completeWithPath:nil error:r.discard ? nil : r.failure ?: r.streamError ?: @"Timed out while finishing the screen recording."];
        });
    }
    [self settle];
}

- (void)settle {
    if (self.phase != Finishing) return;
    if (!self.streamStopped) {
        if (self.stopSent || !self.streamStarted) return;
        self.stopSent = YES;
        [self.stream stopCaptureWithCompletionHandler:^(NSError *error) {
            dispatch_async(dispatch_get_main_queue(), ^{
                if (self.phase == Finished) return;
                self.streamStopped = YES;
                if (error && error.code != SCStreamErrorAttemptToStopStreamState) {
                    self.streamError = captureError(error);
                    // Stop writing even if the capture service rejected the first stop.
                    if (!self.movieReady) [self.stream removeRecordingOutput:self.output error:nil];
                    [self.stream stopCaptureWithCompletionHandler:nil];
                }
                [self settle];
            });
        }];
        return;
    }
    if (!self.movieReady && !self.failure) return;
    if (self.discard || self.failure) {
        [self completeWithPath:nil error:self.discard ? nil : self.failure];
        return;
    }
    if (![NSFileManager.defaultManager attributesOfItemAtPath:self.staging error:nil].fileSize) {
        [self completeWithPath:nil error:@"The recording was empty. Keep the selected window visible and try again."];
        return;
    }
    [self completeWithPath:publishMovie(self.staging, self.destination) error:nil];
}
@end

BOOL CrimsonIsCapturing(void) { return atomic_load(&captureBusy); }

void CrimsonStartCapture(NSString *outputPath, CrimsonCaptureCompletion completion) {
    if (!NSThread.isMainThread) {
        dispatch_async(dispatch_get_main_queue(), ^{ CrimsonStartCapture(outputPath, completion); });
        return;
    }
    if (currentRecorder) {
        completion(nil, @"A screen recording is already open.");
        return;
    }
    NSFileManager *files = NSFileManager.defaultManager;
    if (!outputPath.isAbsolutePath || ![outputPath.pathExtension.lowercaseString isEqualToString:@"mp4"] ||
        ![files isWritableFileAtPath:outputPath.stringByDeletingLastPathComponent]) {
        completion(nil, @"Choose a writable project directory for your screen recording.");
        return;
    }
    if ([files fileExistsAtPath:outputPath]) {
        completion(nil, @"A recording with that name already exists. Try again.");
        return;
    }
    currentRecorder = [CrimsonRecorder new];
    currentRecorder.destination = outputPath;
    currentRecorder.completion = completion;
    atomic_store(&captureBusy, true);
    [currentRecorder showOptions];
}

void CrimsonStopCapture(void) {
    if (!NSThread.isMainThread) { dispatch_async(dispatch_get_main_queue(), ^{ CrimsonStopCapture(); }); return; }
    [currentRecorder requestStopSaving:YES];
}

void CrimsonCancelCapture(void) {
    if (!NSThread.isMainThread) { dispatch_async(dispatch_get_main_queue(), ^{ CrimsonCancelCapture(); }); return; }
    [currentRecorder requestStopSaving:NO];
}
