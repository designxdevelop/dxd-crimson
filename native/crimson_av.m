// Crimson's playback engine. Builds an AVFoundation composition from the edit list, hands frames
// to Blood's Metal window as external textures, and draws filmstrips and waveforms for the timeline.
// Everything runs on the UI thread except media decoding, which wakes the UI through a pipe.
#import <objc/runtime.h>
#import "crimson_viewer.h"
#import <AVFoundation/AVFoundation.h>
#import <AppKit/AppKit.h>
#import <CoreGraphics/CoreGraphics.h>
#import <CoreVideo/CoreVideo.h>
#import <ImageIO/ImageIO.h>
#import <MediaToolbox/MediaToolbox.h>
#include <crt_externs.h>
#include <fcntl.h>
#include <mach-o/dyld.h>
#include <poll.h>
#include <stdatomic.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>

#pragma clang diagnostic ignored "-Wdeprecated-declarations" // the synchronous AVAsset getters: local files only

// Never return keys to a web view, a project file, logs or the clipboard. The only consumer
// of this synchronous reply is the native credential store. 1 means forget, 0 means cancel.
static BOOL textShortcut(NSEvent *event) {
    if ((event.modifierFlags & NSEventModifierFlagDeviceIndependentFlagsMask) != NSEventModifierFlagCommand) return NO;
    NSString *name = @{@"a":@"selectAll:",@"c":@"copy:",@"v":@"paste:",@"x":@"cut:"}[event.charactersIgnoringModifiers.lowercaseString];
    return name && [NSApp sendAction:NSSelectorFromString(name) to:nil from:nil];
}
@interface CrimsonSecret : NSSecureTextField @end
@implementation CrimsonSecret
- (BOOL)performKeyEquivalent:(NSEvent *)e { return textShortcut(e) || [super performKeyEquivalent:e]; }
@end

uint64_t crimson_av_key(const uint8_t *json, size_t len, uint8_t *out, size_t cap) {
    @autoreleasepool {
        NSDictionary *info = [NSJSONSerialization JSONObjectWithData:[NSData dataWithBytes:json length:len] options:0 error:nil];
        NSAlert *alert = [NSAlert new];
        alert.messageText = [info[@"name"] stringByAppendingString:@" API key"];
        alert.informativeText = @"Saved in your Mac’s Keychain. An environment variable takes precedence over a saved key.";
        CrimsonSecret *field = [[CrimsonSecret alloc] initWithFrame:NSMakeRect(0,0,350,26)];
        field.placeholderString = @"Paste a new key";
        field.bezelStyle = NSTextFieldRoundedBezel;
        alert.accessoryView = field;
        [alert addButtonWithTitle:@"Save"];
        [alert addButtonWithTitle:@"Cancel"];
        if ([info[@"ready"] boolValue]) [alert addButtonWithTitle:@"Forget saved key"];
        alert.window.initialFirstResponder = field;
        NSModalResponse action = alert.runModal;
        if (action == NSAlertThirdButtonReturn) return 1;
        if (action != NSAlertFirstButtonReturn) return 0;
        NSString *secret = [field.stringValue stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
        field.stringValue = @"";
        NSData *data = [secret dataUsingEncoding:NSUTF8StringEncoding];
        if (data.length < 2 || data.length > cap || [secret rangeOfCharacterFromSet:NSCharacterSet.controlCharacterSet].location != NSNotFound)
            return cap + 1;
        memcpy(out,data.bytes,data.length);
        return data.length;
    }
}


extern uint64_t blood_mac_set_external_texture(uint64_t host, uint64_t slot, uint64_t kind, uint64_t object, uint64_t flags);

enum { SLOT_VIEWER = 1, SLOT_TIMELINE = 2, KIND_PIXEL_BUFFER = 1 };

// crimson_av_pull(): the playhead frame in the low 32 bits, these flags above it.
static const uint64_t PULL_PLAYING = 1uLL << 32, PULL_ENDED = 1uLL << 33, PULL_MEDIA = 1uLL << 34, PULL_TYPED = 1uLL << 35, PULL_LEFT = 1uLL << 36, PULL_SETTINGS = 1uLL << 37, PULL_UPDATE = 1uLL << 38, PULL_REPLY = 1uLL << 39, PULL_SENT = 1uLL << 40, PULL_MENU = 1uLL << 41;
static const uint64_t PULL_AUDITION_DONE = 1uLL << 43, PULL_AUDITION_FAILED = 1uLL << 44;

static uint64_t g_host;
static int g_pipe[2] = { -1, -1 };
static AVPlayer *g_player;
static CrimsonViewer *g_viewer;
static AVPlayerItemVideoOutput *g_out;
static id g_ticker, g_end_note;
static int32_t g_fps = 30;
static int64_t g_frames, g_want = -1;
static float g_rate;
static bool g_seeking;
static int g_retries;
static atomic_bool g_seek_done, g_ended, g_media;
enum { CRIMSON_METER_SLOTS = 16 };
static _Atomic uint64_t g_track_levels[CRIMSON_METER_SLOTS];
static _Atomic uint64_t g_track_stamp_ms[CRIMSON_METER_SLOTS];
static atomic_uint g_meter_slot_next;
static bool g_typed, g_left;

static uint64_t meter_now_ms(void) {
    return (uint64_t)(CFAbsoluteTimeGetCurrent() * 1000.0);
}

static void crimson_meter_clear(void) {
    atomic_store_explicit(&g_meter_slot_next, 0, memory_order_relaxed);
    for (int i = 0; i < CRIMSON_METER_SLOTS; i++) {
        atomic_store_explicit(&g_track_levels[i], 0, memory_order_relaxed);
        atomic_store_explicit(&g_track_stamp_ms[i], 0, memory_order_relaxed);
    }
}

static void crimson_meter_store_slot(unsigned slot, float pl, float pr, float rl, float rr) {
    slot = slot % CRIMSON_METER_SLOTS;
    uint64_t qpl = (uint64_t)fmin(65535.0, fmax(0.0, round(pl * 65535.0)));
    uint64_t qpr = (uint64_t)fmin(65535.0, fmax(0.0, round(pr * 65535.0)));
    uint64_t qrl = (uint64_t)fmin(65535.0, fmax(0.0, round(rl * 65535.0)));
    uint64_t qrr = (uint64_t)fmin(65535.0, fmax(0.0, round(rr * 65535.0)));
    atomic_store_explicit(&g_track_levels[slot], qpl | (qpr << 16) | (qrl << 32) | (qrr << 48), memory_order_relaxed);
    atomic_store_explicit(&g_track_stamp_ms[slot], meter_now_ms(), memory_order_relaxed);
}

static void crimson_tap_init(MTAudioProcessingTapRef tap, void *clientInfo, void **tapStorageOut) {
    (void)tap;
    *tapStorageOut = clientInfo;
}

static void crimson_tap_process(MTAudioProcessingTapRef tap, CMItemCount numberFrames, MTAudioProcessingTapFlags flags, AudioBufferList *bufferListInOut, CMItemCount *numberFramesOut, MTAudioProcessingTapFlags *flagsOut) {
    (void)flags;
    OSStatus status = MTAudioProcessingTapGetSourceAudio(tap, numberFrames, bufferListInOut, flagsOut, NULL, numberFramesOut);
    if (status != noErr || !bufferListInOut || *numberFramesOut <= 0) return;
    unsigned slot = (unsigned)(uintptr_t)MTAudioProcessingTapGetStorage(tap);
    CMItemCount n = *numberFramesOut;
    float pl = 0.0f, pr = 0.0f;
    double sl = 0.0, sr = 0.0;
    if (bufferListInOut->mNumberBuffers >= 2 && bufferListInOut->mBuffers[0].mData && bufferListInOut->mBuffers[1].mData) {
        const float *cl = (const float *)bufferListInOut->mBuffers[0].mData;
        const float *cr = (const float *)bufferListInOut->mBuffers[1].mData;
        for (CMItemCount i = 0; i < n; i++) {
            float l = fabsf(cl[i]), r = fabsf(cr[i]);
            if (l > pl) pl = l;
            if (r > pr) pr = r;
            sl += (double)l * (double)l;
            sr += (double)r * (double)r;
        }
    } else if (bufferListInOut->mNumberBuffers == 1 && bufferListInOut->mBuffers[0].mData) {
        const AudioBuffer *b = &bufferListInOut->mBuffers[0];
        const float *src = (const float *)b->mData;
        UInt32 ch = b->mNumberChannels;
        if (ch >= 2) {
            for (CMItemCount i = 0; i < n; i++) {
                float l = fabsf(src[i * ch]), r = fabsf(src[i * ch + 1]);
                if (l > pl) pl = l;
                if (r > pr) pr = r;
                sl += (double)l * (double)l;
                sr += (double)r * (double)r;
            }
        } else {
            for (CMItemCount i = 0; i < n; i++) {
                float v = fabsf(src[i]);
                if (v > pl) pl = v;
                sl += (double)v * (double)v;
            }
            pr = pl;
            sr = sl;
        }
    }
    crimson_meter_store_slot(slot, pl, pr, sqrtf((float)(sl / (double)n)), sqrtf((float)(sr / (double)n)));
}

static void attach_meter_tap(AVMutableAudioMixInputParameters *params) {
    unsigned slot = atomic_fetch_add_explicit(&g_meter_slot_next, 1, memory_order_relaxed) % CRIMSON_METER_SLOTS;
    MTAudioProcessingTapCallbacks cb = {
        .version = kMTAudioProcessingTapCallbacksVersion_0,
        .clientInfo = (void *)(uintptr_t)slot,
        .init = crimson_tap_init,
        .finalize = NULL,
        .prepare = NULL,
        .unprepare = NULL,
        .process = crimson_tap_process,
    };
    MTAudioProcessingTapRef tap = NULL;
    if (MTAudioProcessingTapCreate(kCFAllocatorDefault, &cb, kMTAudioProcessingTapCreationFlag_PostEffects, &tap) == noErr && tap) {
        params.audioTapProcessor = tap;
        CFRelease(tap);
    }
}

uint64_t crimson_av_levels(void) {
    uint64_t now = meter_now_ms();
    double pl = 0.0, pr = 0.0, rms_l2 = 0.0, rms_r2 = 0.0;
    for (int i = 0; i < CRIMSON_METER_SLOTS; i++) {
        uint64_t ts = atomic_load_explicit(&g_track_stamp_ms[i], memory_order_relaxed);
        if (ts == 0 || now > ts + 150) continue;
        uint64_t v = atomic_load_explicit(&g_track_levels[i], memory_order_relaxed);
        double tpl = (double)(v & 0xFFFFu) / 65535.0;
        double tpr = (double)((v >> 16) & 0xFFFFu) / 65535.0;
        double trl = (double)((v >> 32) & 0xFFFFu) / 65535.0;
        double trr = (double)((v >> 48) & 0xFFFFu) / 65535.0;
        if (tpl > pl) pl = tpl;
        if (tpr > pr) pr = tpr;
        rms_l2 += trl * trl;
        rms_r2 += trr * trr;
    }
    uint64_t qpl = (uint64_t)fmin(65535.0, fmax(0.0, round(pl * 65535.0)));
    uint64_t qpr = (uint64_t)fmin(65535.0, fmax(0.0, round(pr * 65535.0)));
    uint64_t qrl = (uint64_t)fmin(65535.0, fmax(0.0, round(sqrt(fmin(1.0, rms_l2)) * 65535.0)));
    uint64_t qrr = (uint64_t)fmin(65535.0, fmax(0.0, round(sqrt(fmin(1.0, rms_r2)) * 65535.0)));
    return qpl | (qpr << 16) | (qrl << 32) | (qrr << 48);
}
static NSMutableDictionary<NSString *, AVURLAsset *> *g_assets;

static void poke(void) {
    char b = 1;
    if (g_pipe[1] >= 0) (void)!write(g_pipe[1], &b, 1); // non-blocking: a full pipe already wakes the reader
}

// Path plus modification time, so a re-rendered file is never served from a cache. Nil when missing.
static NSString *file_key(NSString *path) {
    NSDate *mod = path.length ? [[NSFileManager.defaultManager attributesOfItemAtPath:path error:nil] fileModificationDate] : nil;
    return mod ? [NSString stringWithFormat:@"%@|%.3f", path, mod.timeIntervalSince1970] : nil;
}

static AVURLAsset *asset_for(NSString *path) {
    NSString *key = file_key(path);
    if (!key) return nil;
    if (!g_assets) g_assets = [NSMutableDictionary new];
    AVURLAsset *a = g_assets[key];
    if (!a) {
        a = [AVURLAsset URLAssetWithURL:[NSURL fileURLWithPath:path] options:@{ AVURLAssetPreferPreciseDurationAndTimingKey: @YES }];
        g_assets[key] = a;
    }
    return a;
}

static AVAssetTrack *track_of(NSString *path, AVMediaType type) {
    return [asset_for(path) tracksWithMediaType:type].firstObject;
}

static NSView *canvas_view(void);

// ---- The app menu ---------------------------------------------------------------------------
// The toolkit's own menu hides and quits. A Mac app also says there what it is and has its settings.

static uint64_t g_picked; // PULL_ flags
static NSNotificationName const UPDATE_NOTE = @"com.designxdevelop.crimson.update";

@interface CrimsonMenu : NSObject
@end
@implementation CrimsonMenu
- (void)about:(id)sender {
    NSMutableParagraphStyle *para = [NSMutableParagraphStyle new];
    para.alignment = NSTextAlignmentCenter;
    para.lineSpacing = 3;
    NSMutableAttributedString *who = [[NSMutableAttributedString alloc] initWithString:@"By Design X Develop\nPowered by Blood 🩸\nSource code"
        attributes:@{ NSFontAttributeName: [NSFont systemFontOfSize:NSFont.smallSystemFontSize], NSForegroundColorAttributeName: NSColor.labelColor, NSParagraphStyleAttributeName: para }];
    NSDictionary *links = @{ @"Design X Develop": @"https://designxdevelop.com/tools/crimson/", @"Blood": @"https://blood-lang.org/", @"Source code": @"https://github.com/designxdevelop/dxd-crimson" };
    for (NSString *words in links) [who addAttribute:NSLinkAttributeName value:links[words] range:[who.string rangeOfString:words]];
    // The version is in the bundle twice; an empty build number keeps it from being shown twice.
    [NSApp orderFrontStandardAboutPanelWithOptions:@{ NSAboutPanelOptionCredits: who, NSAboutPanelOptionVersion: @"" }];
}
- (void)settings:(id)sender {
    g_picked |= PULL_SETTINGS;
    poke();
}
- (void)update:(id)sender {
    g_picked |= PULL_UPDATE;
    poke();
}
@end

// Blood takes Cmd+V and its kin straight from the keyboard, so the Edit menu stayed gray over its one-line
// fields. Its view borrows these methods: an item picked with the mouse presses the same keys.
@interface CrimsonEdit : NSView
@end
@implementation CrimsonEdit
static void press(NSString *key, unsigned short code, NSEventModifierFlags more) {
    [NSApp postEvent:[NSEvent keyEventWithType:NSEventTypeKeyDown location:NSZeroPoint modifierFlags:NSEventModifierFlagCommand | more
        timestamp:NSProcessInfo.processInfo.systemUptime windowNumber:canvas_view().window.windowNumber context:nil
        characters:key charactersIgnoringModifiers:key isARepeat:NO keyCode:code] atStart:NO];
}
- (void)undo:(id)sender { press(@"z", 6, 0); }
- (void)redo:(id)sender { press(@"z", 6, NSEventModifierFlagShift); }
- (void)cut:(id)sender { press(@"x", 7, 0); }
- (void)copy:(id)sender { press(@"c", 8, 0); }
- (void)paste:(id)sender { press(@"v", 9, 0); }
- (void)selectAll:(id)sender { press(@"a", 0, 0); }
- (BOOL)validateMenuItem:(NSMenuItem *)item {
    if (NSApp.currentEvent.type == NSEventTypeKeyDown) return NO; // the keys have to get past the menu
    if (item.action == @selector(undo:) || item.action == @selector(redo:)) {
        item.title = item.action == @selector(undo:) ? @"Undo" : @"Redo"; // a prompt leaves "Undo Typing" behind
        return YES;
    }
    return YES; // the timeline takes them too
}
@end

// Blood gets no right clicks from its Mac shell. AppKit still brings them to its view.
static uint64_t g_spot;
static void right_down(NSView *self, SEL cmd, NSEvent *e) {
    NSPoint p = [self convertPoint:e.locationInWindow fromView:nil];
    NSSize size = self.bounds.size;
    if (!NSPointInRect(p, self.bounds)) return;
    if (!self.isFlipped) p.y = size.height - p.y;
    g_spot = (uint64_t)(p.x / size.width * 65535) << 16 | (uint64_t)(p.y / size.height * 65535);
    g_picked |= PULL_MENU;
    poke();
}

// Where the last right click was: across and down, each in 1/65535 of the window.
uint64_t crimson_av_spot(void) {
    return g_spot;
}

static void fill_app_menu(void) {
    static CrimsonMenu *target;
    NSMenu *menu = NSApp.mainMenu.itemArray.firstObject.submenu;
    if (target || !menu) return;
    target = [CrimsonMenu new];
    for (NSString *name in @[ @"undo:", @"redo:", @"cut:", @"copy:", @"paste:", @"selectAll:", @"validateMenuItem:" ]) {
        Method m = class_getInstanceMethod(CrimsonEdit.class, NSSelectorFromString(name));
        class_addMethod(NSClassFromString(@"UiMetalView"), method_getName(m), method_getImplementation(m), method_getTypeEncoding(m));
    }
    class_addMethod(NSClassFromString(@"UiMetalView"), @selector(rightMouseDown:), (IMP)right_down, "v@:@");
    [menu insertItemWithTitle:@"About Crimson" action:@selector(about:) keyEquivalent:@"" atIndex:0].target = target;
    [menu insertItemWithTitle:@"Check for Updates…" action:@selector(update:) keyEquivalent:@"" atIndex:1].target = target;
    [menu insertItem:NSMenuItem.separatorItem atIndex:2];
    [menu insertItemWithTitle:@"Settings…" action:@selector(settings:) keyEquivalent:@"," atIndex:3].target = target;
    [menu insertItem:NSMenuItem.separatorItem atIndex:4];
    [NSDistributedNotificationCenter.defaultCenter addObserver:target selector:@selector(update:) name:UPDATE_NOTE object:nil suspensionBehavior:NSNotificationSuspensionBehaviorDeliverImmediately];
}

// ---- Updates --------------------------------------------------------------------------------
// The editor, the `crimson` command and the MCP server are the same program in different processes.

uint64_t crimson_av_prepare(void) { return 0; } // only native/port/desk.c has something to do
uint64_t crimson_av_belong(void) { return 0; }

uint64_t crimson_av_is_app(void) {
    return NSBundle.mainBundle.bundleIdentifier != nil;
}

uint64_t crimson_av_tell(void) {
    @autoreleasepool {
        [NSDistributedNotificationCenter.defaultCenter postNotificationName:UPDATE_NOTE object:nil userInfo:nil deliverImmediately:YES];
        return 1;
    }
}

// Lasts as long as the editor. `crimson update` sees it and leaves the app alone.
static void hold_program(void) {
    char me[PATH_MAX];
    uint32_t size = sizeof me;
    int fd = _NSGetExecutablePath(me, &size) == 0 ? open(me, O_RDONLY | O_CLOEXEC) : -1;
    if (fd >= 0) flock(fd, LOCK_SH | LOCK_NB);
}

// An MCP server runs for days. The request it waited for stays unread, so the new program answers it.
uint64_t crimson_av_follow(void) {
    static char me[PATH_MAX];
    static struct stat was;
    struct stat now;
    uint32_t size = sizeof me;
    if (!was.st_ino && (_NSGetExecutablePath(me, &size) != 0 || stat(me, &was) != 0)) return 0;
    struct pollfd in = { .fd = STDIN_FILENO, .events = POLLIN };
    poll(&in, 1, -1);
    if (stat(me, &now) == 0 && now.st_ino != was.st_ino) execv(me, *_NSGetArgv());
    return 0;
}

#import "crimson_documents.h"

static void enqueue_reply(NSDictionary *reply);
static void send_document(NSString *action, NSString *path) {
    enqueue_reply(@{@"type":@"document", @"action":action, @"path":path ?: @""});
}

uint64_t crimson_av_document(const uint8_t *json, size_t len) {
    @autoreleasepool {
        NSDictionary *request = [NSJSONSerialization JSONObjectWithData:[NSData dataWithBytes:json length:len] options:0 error:nil];
        if (!request) return 0;
        NSString *action = request[@"action"];
        if ([action isEqual:@"note"]) {
            CrimsonNoteDocument(request[@"path"], request[@"name"]);
        } else {
            CrimsonPickProject(action, request[@"path"], request[@"name"], ^(NSString *selection) {
                if (selection.length) send_document(action, selection);
            });
        }
        return 1;
    }
}

uint64_t crimson_av_recent(uint8_t *out, size_t cap) {
    @autoreleasepool {
        NSData *paths = [NSJSONSerialization dataWithJSONObject:CrimsonRecentDocuments() options:0 error:nil];
        if (paths && paths.length <= cap) memcpy(out, paths.bytes, paths.length);
        return paths.length;
    }
}

uint64_t crimson_av_open(uint64_t host) {
    g_host = host;
    @autoreleasepool { fill_app_menu(); }
    if (g_pipe[0] < 0) {
        if (pipe(g_pipe) != 0) return 0;
        for (int i = 0; i < 2; i++) {
            fcntl(g_pipe[i], F_SETFL, O_NONBLOCK);
            fcntl(g_pipe[i], F_SETFD, FD_CLOEXEC);
        }
        hold_program();
    }
    @autoreleasepool {
        CrimsonInstallDocuments(^(NSString *action, NSString *path) { send_document(action, path); });
    }
    return (uint64_t)g_pipe[0];
}

// Where the window's own buttons end, in points from its left edge; 0 in full screen, where they hide.
// The toolkit draws under a transparent title bar, so the top bar has to know what to stay clear of.
uint64_t crimson_av_inset(void) {
    @autoreleasepool {
        // Not only a visible window: the first frame is drawn before the window is shown.
        NSWindow *w = NSApp.mainWindow;
        for (NSWindow *other in NSApp.windows) {
            if (!w && [other standardWindowButton:NSWindowZoomButton]) w = other;
        }
        NSButton *zoom = [w standardWindowButton:NSWindowZoomButton];
        if (!zoom || zoom.hidden || (w.styleMask & NSWindowStyleMaskFullScreen)) return 0;
        return (uint64_t)ceil(NSMaxX([zoom convertRect:zoom.bounds toView:nil]));
    }
}

// The top bar is drawn by the toolkit, so AppKit does not see a title bar being double-clicked there.
uint64_t crimson_av_fill(void) {
    @autoreleasepool {
        NSString *wish = [NSUserDefaults.standardUserDefaults stringForKey:@"AppleActionOnDoubleClick"]; // System Settings > Desktop & Dock
        if ([wish isEqualToString:@"None"]) return 0;
        SEL act = [wish isEqualToString:@"Minimize"] ? @selector(performMiniaturize:) : @selector(performZoom:);
        return [NSApp sendAction:act to:nil from:nil];
    }
}

// ---- Playback -------------------------------------------------------------------------------

// A preview never replaces the player's edit. Device startup and shutdown can
// block, so the audio engine and its node belong to a serial queue. Tickets
// keep a late completion from stopping a newer sound.
static dispatch_queue_t g_audition_queue;
static AVAudioEngine *g_audition_engine;
static AVAudioPlayerNode *g_audition_node;
static _Atomic uint64_t g_audition; // current ticket, 0 when done, UINT64_MAX on device failure
static bool g_audition_pending; // only the UI thread reads and writes this

static void stop_audition(void) {
    [g_audition_node stop];
    [g_audition_engine stop];
    g_audition_node = nil;
    g_audition_engine = nil;
}

static void finish_audition(uint64_t ticket, bool failed) {
    if (atomic_compare_exchange_strong(&g_audition, &ticket, failed ? UINT64_MAX : 0)) {
        poke();
        stop_audition();
    }
}

static void interrupt_audition(void) {
    if (atomic_exchange(&g_audition, 0)) {
        dispatch_async(g_audition_queue, ^{ stop_audition(); });
        poke();
    }
}

static void start_audition(AVAudioPCMBuffer *pcm, uint64_t ticket) {
    if (g_audition != ticket) return;
    @try {
        [g_audition_node stop];
        if (!g_audition_engine) {
            AVAudioEngine *engine = [AVAudioEngine new];
            AVAudioPlayerNode *node = [AVAudioPlayerNode new];
            [engine attachNode:node];
            [engine connect:node to:engine.mainMixerNode format:pcm.format];
            g_audition_engine = engine;
            g_audition_node = node;
        }
        if (!g_audition_engine.running && ![g_audition_engine startAndReturnError:nil]) {
            finish_audition(ticket, true);
            return;
        }
        if (g_audition != ticket) return;
        [g_audition_node scheduleBuffer:pcm completionCallbackType:AVAudioPlayerNodeCompletionDataPlayedBack
            completionHandler:^(AVAudioPlayerNodeCompletionCallbackType type) {
                (void)type;
                dispatch_async(g_audition_queue, ^{ finish_audition(ticket, false); });
            }];
        [g_audition_node play];
    } @catch (NSException *error) {
        // A missing audio component or a disconnected output can raise in AVFAudio.
        finish_audition(ticket, true);
    }
}

uint64_t crimson_av_audition(const float *samples, size_t count) {
    if (!count) { interrupt_audition(); return 1; }
    if (!g_host || g_rate != 0 || !samples || count % 2 || count > 16 * 48000 * 2) return 0;
    @autoreleasepool {
        AVAudioFormat *format = [[AVAudioFormat alloc] initStandardFormatWithSampleRate:48000 channels:2];
        if (!format) return 0;
        AVAudioFrameCount frames = (AVAudioFrameCount)(count / 2);
        AVAudioPCMBuffer *pcm = [[AVAudioPCMBuffer alloc] initWithPCMFormat:format frameCapacity:frames];
        if (!pcm) return 0;
        pcm.frameLength = frames;
        float *const *channels = pcm.floatChannelData;
        for (size_t i = 0; i < frames; i++) {
            channels[0][i] = samples[i * 2];
            channels[1][i] = samples[i * 2 + 1];
        }
        static uint64_t next;
        uint64_t ticket = ++next;
        if (!g_audition_queue) g_audition_queue = dispatch_queue_create("crimson.audition", DISPATCH_QUEUE_SERIAL_WITH_AUTORELEASE_POOL);
        g_audition_pending = true;
        g_audition = ticket;
        dispatch_async(g_audition_queue, ^{ start_audition(pcm, ticket); });
        return 1;
    }
}

// A second of silence: one sample of it at the end keeps the composition as long as the edit, even
// when the last shots have no media yet.
static AVAssetTrack *silence_track(void) {
    static NSString *path;
    if (!path) {
        uint32_t rate = 48000, bytes = rate * 2;
        NSMutableData *d = [NSMutableData dataWithLength:44 + bytes];
        uint8_t *h = d.mutableBytes;
        uint32_t riff = 36 + bytes, fmt = 16, byte_rate = rate * 2;
        uint16_t pcm = 1, ch = 1, align = 2, bits = 16;
        memcpy(h, "RIFF", 4); memcpy(h + 4, &riff, 4); memcpy(h + 8, "WAVEfmt ", 8); memcpy(h + 16, &fmt, 4);
        memcpy(h + 20, &pcm, 2); memcpy(h + 22, &ch, 2); memcpy(h + 24, &rate, 4); memcpy(h + 28, &byte_rate, 4);
        memcpy(h + 32, &align, 2); memcpy(h + 34, &bits, 2); memcpy(h + 36, "data", 4); memcpy(h + 40, &bytes, 4);
        path = [NSTemporaryDirectory() stringByAppendingPathComponent:[NSString stringWithFormat:@"crimson-silence-%d.wav", getpid()]];
        [d writeToFile:path atomically:YES];
    }
    return track_of(path, AVMediaTypeAudio);
}

// Lays [in, in + len) of `src` at `at`. With `hold`, a source that runs out holds its last frame,
// which is what the export does too.
static void lay(AVMutableCompositionTrack *dst, AVAssetTrack *src, CMTime in, CMTime at, CMTime len, bool hold) {
    CMTime end = CMTimeRangeGetEnd(src.timeRange);
    CMTime have = CMTimeMinimum(len, CMTimeMaximum(kCMTimeZero, CMTimeSubtract(end, in)));
    if (CMTimeCompare(have, kCMTimeZero) > 0) [dst insertTimeRange:CMTimeRangeMake(in, have) ofTrack:src atTime:at error:nil];
    CMTime rest = CMTimeSubtract(len, have);
    if (!hold || CMTimeCompare(rest, CMTimeMake(1, 1000)) <= 0) return;
    CMTime one = CMTIME_IS_NUMERIC(src.minFrameDuration) && src.minFrameDuration.value > 0 ? src.minFrameDuration : CMTimeMake(1, 30);
    CMTime tail = CMTimeAdd(at, have);
    if ([dst insertTimeRange:CMTimeRangeMake(CMTimeSubtract(end, one), one) ofTrack:src atTime:tail error:nil])
        [dst scaleTimeRange:CMTimeRangeMake(tail, one) toDuration:rest];
}

static CGAffineTransform fill_transform(AVAssetTrack *t, CGSize out) {
    CGRect r = CGRectApplyAffineTransform((CGRect){ CGPointZero, t.naturalSize }, t.preferredTransform);
    if (r.size.width < 1 || r.size.height < 1) return CGAffineTransformIdentity;
    CGFloat k = MAX(out.width / r.size.width, out.height / r.size.height);
    CGAffineTransform m = CGAffineTransformConcat(t.preferredTransform, CGAffineTransformMakeTranslation(-r.origin.x, -r.origin.y));
    m = CGAffineTransformConcat(m, CGAffineTransformMakeScale(k, k));
    return CGAffineTransformConcat(m, CGAffineTransformMakeTranslation((out.width - r.size.width * k) / 2, (out.height - r.size.height * k) / 2));
}

// Edit list: {w, h, fps, frames, video: [{path, at, len, in_ms, gain}], audio: [{path, at_ms, len_ms, in_ms, env: [{ms, gain}]}]}.
// `at` and `len` are frames; `env` is a piecewise-linear gain curve on the timeline's clock.
uint64_t crimson_av_load(const uint8_t *json, size_t len) {
    @autoreleasepool {
        NSDictionary *e = [NSJSONSerialization JSONObjectWithData:[NSData dataWithBytes:json length:len] options:0 error:nil];
        if (![e isKindOfClass:NSDictionary.class]) return 0;
        interrupt_audition();
        CGSize size = CGSizeMake([e[@"w"] doubleValue], [e[@"h"] doubleValue]);
        g_fps = MAX(1, [e[@"fps"] intValue]);
        g_frames = [e[@"frames"] longLongValue];
        g_viewer = [CrimsonViewer viewerForEdit:e wake:^{ poke(); }];
        g_rate = 0;
        crimson_meter_clear();
        [g_player pause];
        if (g_frames <= 0 || size.width < 2 || size.height < 2) {
            [g_player replaceCurrentItemWithPlayerItem:nil];
            g_out = nil;
            return 1;
        }

        AVMutableComposition *comp = [AVMutableComposition composition];
        AVMutableCompositionTrack *vt = [comp addMutableTrackWithMediaType:AVMediaTypeVideo preferredTrackID:kCMPersistentTrackID_Invalid];
        AVMutableCompositionTrack *at = [comp addMutableTrackWithMediaType:AVMediaTypeAudio preferredTrackID:kCMPersistentTrackID_Invalid];
        AVMutableAudioMixInputParameters *clip_gain = [AVMutableAudioMixInputParameters audioMixInputParametersWithTrack:at];
        attach_meter_tap(clip_gain);
        NSMutableArray *gains = [NSMutableArray arrayWithObject:clip_gain];
        NSMutableArray *instructions = [NSMutableArray new];

        for (NSDictionary *c in e[@"video"]) {
            CMTime start = CMTimeMake([c[@"at"] longLongValue], g_fps), dur = CMTimeMake([c[@"len"] longLongValue], g_fps);
            CMTime in = CMTimeMake([c[@"in_ms"] longLongValue], 1000);
            if (dur.value <= 0) continue;
            AVMutableVideoCompositionInstruction *ins = [AVMutableVideoCompositionInstruction videoCompositionInstruction];
            ins.timeRange = CMTimeRangeMake(start, dur);
            ins.layerInstructions = @[];
            AVAssetTrack *v = track_of(c[@"path"], AVMediaTypeVideo);
            if (v && !g_viewer) {
                lay(vt, v, in, start, dur, true);
                AVMutableVideoCompositionLayerInstruction *l = [AVMutableVideoCompositionLayerInstruction videoCompositionLayerInstructionWithAssetTrack:vt];
                [l setTransform:fill_transform(v, size) atTime:start];
                ins.layerInstructions = @[ l ];
            }
            if (v && [c[@"gain"] doubleValue] > 0) {
                AVAssetTrack *a = track_of(c[@"path"], AVMediaTypeAudio);
                if (a) {
                    lay(at, a, in, start, dur, false);
                    [clip_gain setVolume:[c[@"gain"] floatValue] atTime:start];
                }
            }
            [instructions addObject:ins];
        }

        CMTime total = CMTimeMake(g_frames, g_fps);
        for (NSDictionary *c in e[@"audio"]) {
            AVAssetTrack *a = track_of(c[@"path"], AVMediaTypeAudio);
            CMTime start = CMTimeMake([c[@"at_ms"] longLongValue], 1000), dur = CMTimeMake([c[@"len_ms"] longLongValue], 1000);
            dur = CMTimeMinimum(dur, CMTimeSubtract(total, start));
            if (!a || CMTimeCompare(dur, kCMTimeZero) <= 0) continue;
            AVMutableCompositionTrack *t = [comp addMutableTrackWithMediaType:AVMediaTypeAudio preferredTrackID:kCMPersistentTrackID_Invalid];
            lay(t, a, CMTimeMake([c[@"in_ms"] longLongValue], 1000), start, dur, false);
            AVMutableAudioMixInputParameters *g = [AVMutableAudioMixInputParameters audioMixInputParametersWithTrack:t];
            attach_meter_tap(g);
            NSDictionary *prev = nil;
            for (NSDictionary *p in c[@"env"]) {
                CMTime pt = CMTimeMake([p[@"ms"] longLongValue], 1000);
                if (!prev) [g setVolume:[p[@"gain"] floatValue] atTime:kCMTimeZero];
                else {
                    CMTime t0 = CMTimeMake([prev[@"ms"] longLongValue], 1000);
                    if (CMTimeCompare(pt, t0) > 0)
                        [g setVolumeRampFromStartVolume:[prev[@"gain"] floatValue] toEndVolume:[p[@"gain"] floatValue] timeRange:CMTimeRangeFromTimeToTime(t0, pt)];
                }
                prev = p;
            }
            [gains addObject:g];
        }

        AVAssetTrack *quiet = silence_track();
        if (quiet) {
            AVMutableCompositionTrack *t = [comp addMutableTrackWithMediaType:AVMediaTypeAudio preferredTrackID:kCMPersistentTrackID_Invalid];
            CMTime one = CMTimeMake(1, g_fps);
            lay(t, quiet, kCMTimeZero, CMTimeSubtract(total, one), one, false);
        }

        AVMutableVideoComposition *vc = [AVMutableVideoComposition videoComposition];
        vc.renderSize = size;
        vc.renderScale = (float)MIN(1.0, 1920.0 / MAX(size.width, size.height));
        vc.frameDuration = CMTimeMake(1, g_fps);
        vc.colorPrimaries = AVVideoColorPrimaries_ITU_R_709_2;
        vc.colorTransferFunction = AVVideoTransferFunction_ITU_R_709_2;
        vc.colorYCbCrMatrix = AVVideoYCbCrMatrix_ITU_R_709_2;
        vc.instructions = instructions;
        AVMutableAudioMix *mix = [AVMutableAudioMix audioMix];
        mix.inputParameters = gains;

        AVPlayerItem *item = [AVPlayerItem playerItemWithAsset:comp];
        if (instructions.count && !g_viewer) item.videoComposition = vc;
        item.audioMix = mix;
        g_out = g_viewer ? nil : [[AVPlayerItemVideoOutput alloc] initWithPixelBufferAttributes:@{
            (id)kCVPixelBufferPixelFormatTypeKey: @(kCVPixelFormatType_32BGRA),
            (id)kCVPixelBufferIOSurfacePropertiesKey: @{},
            (id)kCVPixelBufferMetalCompatibilityKey: @YES,
        }];
        if (g_out) [item addOutput:g_out];

        if (!g_player) {
            g_player = [AVPlayer new];
            g_player.actionAtItemEnd = AVPlayerActionAtItemEndPause;
            g_player.automaticallyWaitsToMinimizeStalling = NO; // local files
        }
        if (g_ticker) [g_player removeTimeObserver:g_ticker];
        if (g_end_note) [NSNotificationCenter.defaultCenter removeObserver:g_end_note];
        [g_player replaceCurrentItemWithPlayerItem:item];
        g_ticker = [g_player addPeriodicTimeObserverForInterval:CMTimeMake(1, g_fps) queue:dispatch_get_global_queue(QOS_CLASS_USER_INTERACTIVE, 0) usingBlock:^(CMTime t) { (void)t; poke(); }];
        g_end_note = [NSNotificationCenter.defaultCenter addObserverForName:AVPlayerItemDidPlayToEndTimeNotification object:item queue:nil usingBlock:^(NSNotification *n) {
            (void)n;
            g_ended = true;
            poke();
        }];
        g_seeking = false;
        g_seek_done = false;
        g_ended = false;
        return 1;
    }
}

// One seek in flight at a time; while it runs only the newest target is kept.
static void seek_next(void) {
    if (g_seeking || g_want < 0 || !g_player.currentItem) return;
    int64_t f = MAX(0, MIN(g_want, g_frames - 1));
    g_want = -1;
    g_seeking = true;
    // A hair past the frame edge, so rounding cannot show the frame before.
    [g_player seekToTime:CMTimeMake(f * 100 + 1, g_fps * 100) toleranceBefore:kCMTimeZero toleranceAfter:kCMTimeZero completionHandler:^(BOOL done) {
        (void)done;
        g_seek_done = true;
        poke();
    }];
}

uint64_t crimson_av_seek(uint64_t frame) {
    @autoreleasepool {
        interrupt_audition();
        g_want = (int64_t)frame;
        g_ended = false;
        seek_next();
    }
    return 1;
}

// `percent` is the speed times 100; 0 pauses, a negative speed plays backwards.
uint64_t crimson_av_play(int64_t percent) {
    @autoreleasepool {
        interrupt_audition();
        g_rate = (float)percent / 100.0f;
        if (g_rate == 0) {
            crimson_meter_clear();
            [g_player pause];
        } else if (!g_seeking && g_want < 0) g_player.rate = g_rate;
    }
    return g_player.currentItem != nil;
}

uint64_t crimson_av_pull(void) {
    char scratch[256];
    while (read(g_pipe[0], scratch, sizeof scratch) > 0) {}
    uint64_t flags = 0;
    @autoreleasepool {
        if (atomic_exchange(&g_seek_done, false)) {
            g_seeking = false;
            g_retries = 60;
            seek_next();
            if (!g_seeking && g_rate != 0) g_player.rate = g_rate;
        }
        CMTime now = g_player ? g_player.currentTime : kCMTimeZero;
        if (g_viewer && CMTIME_IS_NUMERIC(now) && !g_seeking) {
            int64_t index = CMTimeConvertScale(now, g_fps, kCMTimeRoundingMethod_RoundTowardZero).value;
            CVPixelBufferRef pb = [g_viewer copyFrameAt:MAX(0, MIN(index, g_frames - 1))];
            if (pb) {
                blood_mac_set_external_texture(g_host, SLOT_VIEWER, KIND_PIXEL_BUFFER, (uint64_t)(uintptr_t)pb, 0);
                CVPixelBufferRelease(pb);
                g_retries = 0;
            }
        } else if (g_out && [g_out hasNewPixelBufferForItemTime:now]) {
            CVPixelBufferRef pb = [g_out copyPixelBufferForItemTime:now itemTimeForDisplay:NULL];
            if (pb) {
                blood_mac_set_external_texture(g_host, SLOT_VIEWER, KIND_PIXEL_BUFFER, (uint64_t)(uintptr_t)pb, 0);
                CVPixelBufferRelease(pb);
                g_retries = 0;
            }
        } else if (g_retries > 0) {
            // The seek is done but its frame is still being composited.
            g_retries--;
            dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 8 * NSEC_PER_MSEC), dispatch_get_global_queue(QOS_CLASS_USER_INTERACTIVE, 0), ^{ poke(); });
        }
        if (atomic_exchange(&g_ended, false)) {
            flags |= PULL_ENDED;
            g_rate = 0;
            crimson_meter_clear();
        }
        if (g_rate != 0) flags |= PULL_PLAYING;
        if (g_audition_pending) {
            uint64_t ticket = g_audition;
            if (!ticket || ticket == UINT64_MAX) {
                g_audition_pending = false;
                g_audition = 0;
                flags |= PULL_AUDITION_DONE;
                if (ticket) flags |= PULL_AUDITION_FAILED;
            }
        }
        if (atomic_exchange(&g_media, false)) flags |= PULL_MEDIA;
        if (g_typed) flags |= PULL_TYPED;
        if (g_left) flags |= PULL_LEFT;
        g_left = false;
        flags |= g_picked;
        g_picked = 0;
        int64_t f = CMTIME_IS_NUMERIC(now) ? CMTimeConvertScale(now, g_fps, kCMTimeRoundingMethod_RoundTowardZero).value : 0;
        return flags | (uint64_t)MAX(0, MIN(f, MAX(0, g_frames - 1)));
    }
}

// ---- Timeline media -------------------------------------------------------------------------

static NSCache<NSString *, id> *g_thumbs;                    // "file|ms" -> CGImage
static NSMutableDictionary<NSString *, NSData *> *g_peaks;   // file -> one byte per 10 ms
static NSMutableSet<NSString *> *g_pending;                  // guarded by @synchronized(g_pending)
static NSMutableDictionary<NSString *, AVAssetImageGenerator *> *g_gens;

static void media_ready(NSString *key) {
    @synchronized(g_pending) { [g_pending removeObject:key]; }
    g_media = true;
    poke();
}

// True for the first caller; later ones wait for media_ready.
static bool claim(NSString *key) {
    @synchronized(g_pending) {
        if ([g_pending containsObject:key]) return false;
        [g_pending addObject:key];
        return true;
    }
}

static CGImageRef thumb_at(NSString *path, NSString *file, int64_t ms) {
    AVAssetTrack *v = track_of(path, AVMediaTypeVideo);
    // Past the end of the footage the last frame holds, as it does in the export: one picture for all of it.
    int64_t last = v ? MAX(0, (int64_t)(CMTimeGetSeconds(CMTimeRangeGetEnd(v.timeRange)) * 1000) - 50) : 0;
    ms = v ? MIN(ms / 250 * 250 + 125, last) : 0;
    NSString *key = [NSString stringWithFormat:@"%@|%lld", file, ms];
    id hit = [g_thumbs objectForKey:key];
    if (hit) return hit == NSNull.null ? NULL : (__bridge CGImageRef)hit;
    if (!claim(key)) return NULL;
    if (!v) { // a still
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            CGImageSourceRef src = CGImageSourceCreateWithURL((__bridge CFURLRef)[NSURL fileURLWithPath:path], NULL);
            CGImageRef img = src ? CGImageSourceCreateThumbnailAtIndex(src, 0, (__bridge CFDictionaryRef)@{
                (id)kCGImageSourceCreateThumbnailFromImageAlways: @YES, (id)kCGImageSourceThumbnailMaxPixelSize: @320 }) : NULL;
            [g_thumbs setObject:img ? (__bridge id)img : (id)NSNull.null forKey:key];
            if (img) CGImageRelease(img);
            if (src) CFRelease(src);
            media_ready(key);
        });
        return NULL;
    }
    AVAssetImageGenerator *gen = g_gens[file];
    if (!gen) {
        gen = [AVAssetImageGenerator assetImageGeneratorWithAsset:v.asset];
        gen.appliesPreferredTrackTransform = YES;
        gen.maximumSize = CGSizeMake(320, 320);
        gen.requestedTimeToleranceBefore = gen.requestedTimeToleranceAfter = CMTimeMake(1, 4);
        g_gens[file] = gen;
    }
    CMTime t = CMTimeMake(ms, 1000);
    [gen generateCGImagesAsynchronouslyForTimes:@[ [NSValue valueWithCMTime:t] ] completionHandler:^(CMTime rt, CGImageRef img, CMTime at, AVAssetImageGeneratorResult r, NSError *err) {
        (void)rt; (void)at; (void)err;
        [g_thumbs setObject:r == AVAssetImageGeneratorSucceeded && img ? (__bridge id)img : (id)NSNull.null forKey:key];
        media_ready(key);
    }];
    return NULL;
}

static NSData *read_peaks(NSString *path) {
    AVURLAsset *a = [AVURLAsset URLAssetWithURL:[NSURL fileURLWithPath:path] options:nil];
    AVAssetTrack *t = [a tracksWithMediaType:AVMediaTypeAudio].firstObject;
    AVAssetReader *r = t ? [AVAssetReader assetReaderWithAsset:a error:nil] : nil;
    if (!r) return NSData.data;
    AVAssetReaderTrackOutput *o = [AVAssetReaderTrackOutput assetReaderTrackOutputWithTrack:t outputSettings:@{
        AVFormatIDKey: @(kAudioFormatLinearPCM), AVSampleRateKey: @8000, AVNumberOfChannelsKey: @1,
        AVLinearPCMBitDepthKey: @16, AVLinearPCMIsFloatKey: @NO, AVLinearPCMIsBigEndianKey: @NO, AVLinearPCMIsNonInterleaved: @NO }];
    if (![r canAddOutput:o]) return NSData.data;
    [r addOutput:o];
    if (![r startReading]) return NSData.data;
    NSMutableData *peaks = [NSMutableData new];
    int run = 0, top = 0;
    CMSampleBufferRef sb;
    while ((sb = [o copyNextSampleBuffer])) {
        CMBlockBufferRef bb = CMSampleBufferGetDataBuffer(sb);
        size_t n = bb ? CMBlockBufferGetDataLength(bb) : 0;
        NSMutableData *d = [NSMutableData dataWithLength:n];
        if (n && CMBlockBufferCopyDataBytes(bb, 0, n, d.mutableBytes) == kCMBlockBufferNoErr) {
            const int16_t *s = d.bytes;
            for (size_t i = 0; i < n / 2; i++) {
                top = MAX(top, abs((int)s[i]));
                if (++run == 80) {
                    uint8_t b = (uint8_t)MIN(255, top >> 7);
                    [peaks appendBytes:&b length:1];
                    run = top = 0;
                }
            }
        }
        CFRelease(sb);
    }
    return peaks;
}

static NSData *peaks_for(NSString *path, NSString *file) {
    @synchronized(g_peaks) {
        NSData *hit = g_peaks[file];
        if (hit) return hit;
    }
    if (claim(file)) {
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            @autoreleasepool {
                NSData *p = read_peaks(path);
                @synchronized(g_peaks) { g_peaks[file] = p; }
                media_ready(file);
            }
        });
    }
    return nil;
}

static void fill_rgb(CGContextRef c, uint32_t rgb, CGFloat a) {
    CGContextSetRGBFillColor(c, ((rgb >> 16) & 255) / 255.0, ((rgb >> 8) & 255) / 255.0, (rgb & 255) / 255.0, a);
}

static void draw_film(CGContextRef c, NSDictionary *it, CGRect r, NSString *path, NSString *file, CGFloat px_ms, CGFloat view_w) {
    CGFloat tw = MAX(12.0, r.size.height * MAX(0.2, [it[@"aspect"] doubleValue]));
    double in_ms = [it[@"in_ms"] doubleValue];
    int64_t first = r.origin.x < 0 ? (int64_t)floor(-r.origin.x / tw) : 0;
    for (int64_t i = first; i * tw < r.size.width && r.origin.x + i * tw < view_w; i++) {
        CGRect cell = CGRectMake(r.origin.x + i * tw, r.origin.y, tw, r.size.height);
        CGImageRef img = thumb_at(path, file, (int64_t)(in_ms + (i + 0.5) * tw / px_ms));
        if (!img) continue;
        CGFloat iw = CGImageGetWidth(img), ih = CGImageGetHeight(img), k = MAX(tw / iw, cell.size.height / ih);
        CGContextSaveGState(c);
        CGContextClipToRect(c, cell);
        CGContextTranslateCTM(c, 0, CGRectGetMidY(cell) * 2); // images draw bottom-up
        CGContextScaleCTM(c, 1, -1);
        CGContextDrawImage(c, CGRectMake(CGRectGetMidX(cell) - iw * k / 2, CGRectGetMidY(cell) - ih * k / 2, iw * k, ih * k), img);
        CGContextRestoreGState(c);
    }
}

static void draw_wave(CGContextRef c, NSDictionary *it, CGRect r, NSString *path, NSString *file, CGFloat px_ms, CGFloat view_w) {
    NSData *p = peaks_for(path, file);
    if (!p.length) return;
    const uint8_t *b = p.bytes;
    double in_ms = [it[@"in_ms"] doubleValue], gain = [it[@"gain"] doubleValue], half = r.size.height / 2 - 2;
    double in = [it[@"fade_in"] doubleValue], out = [it[@"fade_out"] doubleValue];
    fill_rgb(c, [it[@"ink"] unsignedIntValue], 1.0);
    for (CGFloat x = MAX(0, -floor(r.origin.x / 2) * 2); x < r.size.width && r.origin.x + x < view_w; x += 2) {
        int64_t a = (int64_t)((in_ms + x / px_ms) / 10), z = MAX(a + 1, (int64_t)((in_ms + (x + 2) / px_ms) / 10));
        int top = 0;
        for (int64_t i = MAX(0, a); i < z && i < (int64_t)p.length; i++) top = MAX(top, b[i]);
        CGFloat h = half * MIN(1.0, sqrt(top / 255.0) * gain); // square root: quiet speech stays visible
        if (in > 0) h *= MIN(1.0, x / in);
        if (out > 0) h *= MIN(1.0, (r.size.width - x) / out);
        h = MAX(0.5, h);
        CGContextFillRect(c, CGRectMake(r.origin.x + x, CGRectGetMidY(r) - h, 1.25, h * 2));
    }
}

// Draws the media of the visible clips: {w, h, scale, bg, items: [{wave, path, x, y, w, h, top, in_ms, px_ms, aspect, gain, fill, ink}]}.
// `top` keeps a band for the clip's name free above the pictures or the wave.
// Clips still decoding are left plain; PULL_MEDIA asks for a repaint once they are ready.
uint64_t crimson_av_paint(const uint8_t *json, size_t len) {
    @autoreleasepool {
        NSDictionary *e = [NSJSONSerialization JSONObjectWithData:[NSData dataWithBytes:json length:len] options:0 error:nil];
        if (![e isKindOfClass:NSDictionary.class]) return 0;
        if (!g_thumbs) {
            g_thumbs = [NSCache new];
            g_thumbs.countLimit = 1500;
            g_peaks = [NSMutableDictionary new];
            g_pending = [NSMutableSet new];
            g_gens = [NSMutableDictionary new];
        }
        CGFloat scale = MAX(1.0, [e[@"scale"] doubleValue]), w = [e[@"w"] doubleValue], h = [e[@"h"] doubleValue];
        size_t pw = (size_t)ceil(w * scale), ph = (size_t)ceil(h * scale);
        if (pw < 1 || ph < 1 || pw > 16384 || ph > 4096) return 0;
        CVPixelBufferRef pb = NULL;
        CVPixelBufferCreate(NULL, pw, ph, kCVPixelFormatType_32BGRA, (__bridge CFDictionaryRef)@{
            (id)kCVPixelBufferIOSurfacePropertiesKey: @{}, (id)kCVPixelBufferMetalCompatibilityKey: @YES }, &pb);
        if (!pb) return 0;
        CVPixelBufferLockBaseAddress(pb, 0);
        CGColorSpaceRef srgb = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
        CGContextRef c = CGBitmapContextCreate(CVPixelBufferGetBaseAddress(pb), pw, ph, 8, CVPixelBufferGetBytesPerRow(pb), srgb,
                                               kCGImageAlphaPremultipliedFirst | (CGBitmapInfo)kCGBitmapByteOrder32Little);
        bool ok = c != NULL;
        if (c) {
            CGContextTranslateCTM(c, 0, ph);
            CGContextScaleCTM(c, scale, -scale); // points, top-down
            CGContextSetInterpolationQuality(c, kCGInterpolationMedium);
            fill_rgb(c, [e[@"bg"] unsignedIntValue], 1.0);
            CGContextFillRect(c, CGRectMake(0, 0, w, h));
            for (NSDictionary *it in e[@"items"]) {
                CGRect r = CGRectMake([it[@"x"] doubleValue], [it[@"y"] doubleValue], [it[@"w"] doubleValue], [it[@"h"] doubleValue]);
                CGFloat px_ms = [it[@"px_ms"] doubleValue], radius = MIN(3.0, r.size.width / 2);
                if (r.size.width < 1 || px_ms <= 0 || r.origin.x > w || CGRectGetMaxX(r) < 0) continue;
                CGContextSaveGState(c);
                CGPathRef path = CGPathCreateWithRoundedRect(r, radius, radius, NULL);
                CGContextAddPath(c, path);
                CGContextClip(c);
                CGPathRelease(path);
                fill_rgb(c, [it[@"fill"] unsignedIntValue], 1.0);
                CGContextFillRect(c, r);
                NSString *p = it[@"path"], *file = file_key(p);
                CGFloat top = [it[@"top"] doubleValue];
                CGRect media = CGRectMake(r.origin.x, r.origin.y + top, r.size.width, r.size.height - top);
                if (file) {
                    if ([it[@"wave"] boolValue]) draw_wave(c, it, media, p, file, px_ms, w);
                    else draw_film(c, it, media, p, file, px_ms, w);
                }
                CGContextRestoreGState(c);
            }
            CGContextRelease(c);
        }
        CGColorSpaceRelease(srgb);
        CVPixelBufferUnlockBaseAddress(pb, 0);
        if (ok) ok = blood_mac_set_external_texture(g_host, SLOT_TIMELINE, KIND_PIXEL_BUFFER, (uint64_t)(uintptr_t)pb, 0) == 1;
        CVPixelBufferRelease(pb);
        return ok;
    }
}

// ---- The prompt box ------------------------------------------------------------------------
// The toolkit only has one-line fields. A prompt is written in a real text view laid over the spot where
// Blood draws the text, so wrapping, selection, undo, dictation and spelling work like everywhere else.

@interface CrimsonText : NSTextView
@property (copy) NSAttributedString *hint;
@property BOOL sends;
@end

static NSScrollView *g_box;
static CrimsonText *g_text;
static NSString *g_box_key;

static NSView *canvas_view(void) {
    for (NSWindow *w in NSApp.windows)
        for (NSView *v in w.contentView.subviews)
            if ([v isKindOfClass:NSClassFromString(@"UiMetalView")]) return v;
    return nil;
}

@implementation CrimsonText
- (void)leave {
    [self.window makeFirstResponder:canvas_view()];
}
- (void)drawRect:(NSRect)r {
    [super drawRect:r];
    if (!self.string.length) [self.hint drawInRect:NSInsetRect(self.bounds, self.textContainerInset.width, self.textContainerInset.height)];
}
- (void)didChangeText {
    [super didChangeText];
    self.needsDisplay = YES; // the hint comes and goes with the first letter
    g_typed = true;
    poke();
}
- (BOOL)resignFirstResponder {
    BOOL ok = [super resignFirstResponder];
    if (ok) {
        g_left = true;
        poke();
    }
    return ok;
}
- (void)cancelOperation:(id)sender {
    [self leave];
}
- (void)insertTab:(id)sender {
    [self leave];
}
// With nothing written, as after a message was sent, Cmd+Z is for the video. The menu would take it for the box.
- (BOOL)performKeyEquivalent:(NSEvent *)e {
    if (!self.sends || self.string.length || self.window.firstResponder != self || !(e.modifierFlags & NSEventModifierFlagCommand)
        || ![e.charactersIgnoringModifiers.lowercaseString isEqual:@"z"]) return [super performKeyEquivalent:e];
    [self leave];
    [NSApp postEvent:e atStart:YES];
    return YES;
}
- (void)keyDown:(NSEvent *)e {
    bool cmd = e.modifierFlags & NSEventModifierFlagCommand;
    bool enter = e.keyCode == 36 || e.keyCode == 76;
    // While a word is still being composed, as in Japanese, Return finishes that word.
    if (enter && self.sends && !self.hasMarkedText && !(e.modifierFlags & (NSEventModifierFlagShift | NSEventModifierFlagOption))) {
        g_picked |= PULL_SENT;
        poke();
    } else if (cmd && e.keyCode == 36) [self leave]; // Cmd+Return
    else if (cmd && [@[ @"i", @"e", @"d" ] containsObject:e.charactersIgnoringModifiers]) {
        // Import, export and duplicate are Blood's, which only listens to its own view.
        [self leave];
        [NSApp postEvent:e atStart:YES];
    } else [super keyDown:e];
}
@end

static NSColor *color_of(uint32_t rgb) {
    return [NSColor colorWithSRGBRed:(rgb >> 16 & 255) / 255.0 green:(rgb >> 8 & 255) / 255.0 blue:(rgb & 255) / 255.0 alpha:1];
}

// {key, text, hint, x, y, w, h, size, line, pad_x, pad_y, ink, faint, bg, caret}. A new key opens the box and gives it the keyboard;
// an empty one closes it.
uint64_t crimson_text_show(const uint8_t *json, size_t len) {
    @autoreleasepool {
        NSDictionary *d = [NSJSONSerialization JSONObjectWithData:[NSData dataWithBytes:json length:len] options:0 error:nil];
        NSView *canvas = canvas_view();
        NSString *key = d[@"key"];
        if (![key isKindOfClass:NSString.class] || !canvas) return 0;
        if (!key.length) {
            if (g_text && g_text.window.firstResponder == g_text) [g_text leave];
            g_box.hidden = YES;
            g_box_key = nil;
            return 1;
        }
        if (!g_box) {
            g_box = [NSScrollView new];
            g_box.drawsBackground = YES;
            g_box.hasVerticalScroller = YES;
            g_box.scrollerStyle = NSScrollerStyleOverlay;
            g_box.appearance = [NSAppearance appearanceNamed:NSAppearanceNameDarkAqua];
            g_box.wantsLayer = YES;
            g_box.layer.cornerRadius = 4;
            g_text = [[CrimsonText alloc] initWithFrame:NSMakeRect(0, 0, 100, 100)];
            g_text.richText = NO;
            g_text.allowsUndo = YES;
            g_text.verticallyResizable = YES;
            g_text.autoresizingMask = NSViewWidthSizable;
            g_text.textContainer.widthTracksTextView = YES;
            g_text.textContainer.lineFragmentPadding = 0;
            g_text.maxSize = NSMakeSize(CGFLOAT_MAX, CGFLOAT_MAX);
            g_box.documentView = g_text;
        }
        if (g_box.superview != canvas.superview) [canvas.superview addSubview:g_box positioned:NSWindowAbove relativeTo:nil];
        NSRect r = NSMakeRect([d[@"x"] doubleValue], [d[@"y"] doubleValue], [d[@"w"] doubleValue], [d[@"h"] doubleValue]);
        g_box.frame = [canvas.superview convertRect:r fromView:canvas];
        g_text.minSize = NSMakeSize(0, r.size.height);
        g_box.hidden = NO;
        g_text.sends = [d[@"sends"] boolValue];
        bool fresh = ![key isEqualToString:g_box_key ?: @""];
        if (fresh) {
            g_box_key = key;
            g_typed = g_left = false;
            NSMutableParagraphStyle *para = [NSMutableParagraphStyle new];
            para.minimumLineHeight = para.maximumLineHeight = [d[@"line"] doubleValue];
            NSColor *ink = color_of([d[@"ink"] unsignedIntValue]);
            NSDictionary *look = @{ NSFontAttributeName: [NSFont systemFontOfSize:[d[@"size"] doubleValue]], NSForegroundColorAttributeName: ink, NSParagraphStyleAttributeName: para };
            g_box.backgroundColor = g_text.backgroundColor = color_of([d[@"bg"] unsignedIntValue]);
            g_text.insertionPointColor = color_of([d[@"caret"] unsignedIntValue]);
            g_text.textContainerInset = NSMakeSize([d[@"pad_x"] doubleValue], [d[@"pad_y"] doubleValue]);
            g_text.defaultParagraphStyle = para;
            g_text.typingAttributes = look;
            NSMutableDictionary *faint = [look mutableCopy];
            faint[NSForegroundColorAttributeName] = color_of([d[@"faint"] unsignedIntValue]);
            g_text.hint = [[NSAttributedString alloc] initWithString:d[@"hint"] ?: @"" attributes:faint];
            [g_text.textStorage setAttributedString:[[NSAttributedString alloc] initWithString:d[@"text"] attributes:look]];
            [g_text.undoManager removeAllActions];
            [g_text.window makeFirstResponder:g_text];
            // Start where the click was; opened any other way, start at the end.
            NSPoint at = [g_text convertPoint:g_text.window.mouseLocationOutsideOfEventStream fromView:nil];
            NSUInteger n = g_text.string.length;
            g_text.selectedRange = NSMakeRange(NSPointInRect(at, g_text.bounds) ? MIN(n, [g_text characterIndexForInsertionAtPoint:at]) : n, 0);
        } else if (!g_typed && ![g_text.string isEqualToString:d[@"text"]]) {
            g_text.string = d[@"text"]; // changed from outside: a preset, the Director
            [g_text.undoManager removeAllActions];
        }
        return 1;
    }
}

// Copies out what the box holds and returns its length in bytes. When that is more than `cap` nothing is
// copied, and the caller comes back with more room.
uint64_t crimson_text_read(uint8_t *out, size_t cap) {
    @autoreleasepool {
        NSData *d = [g_text.string dataUsingEncoding:NSUTF8StringEncoding];
        if (d.length <= cap) {
            memcpy(out, d.bytes, d.length);
            g_typed = false;
        }
        return d.length;
    }
}

// A single notification pipe services playback, recording and editor sheets. Keep the replies
// queued until Blood has read them; a capture can finish while a different sheet is open.
#import "crimson_capture.h"

static NSMutableArray<NSData *> *g_replies;

static void enqueue_reply(NSDictionary *reply) {
    NSData *data = [NSJSONSerialization dataWithJSONObject:reply options:0 error:nil];
    if (!data) return;
    if (!g_replies) g_replies = [NSMutableArray new];
    [g_replies addObject:data];
    g_picked |= PULL_REPLY;
    poke();
}

uint64_t crimson_av_panel(const uint8_t *json, size_t len) {
    @autoreleasepool {
        NSDictionary *payload = [NSJSONSerialization JSONObjectWithData:[NSData dataWithBytes:json length:len] options:0 error:nil];
        if (!payload) return 0;
        NSString *project = payload[@"project"][@"id"];
        if (![payload[@"kind"] isEqual:@"capture"]) return 0;
        if (CrimsonIsCapturing()) { CrimsonStopCapture(); return 1; }
        NSString *name = [NSString stringWithFormat:@"Recording %@.mp4", NSUUID.UUID.UUIDString];
        NSString *path = [payload[@"assets"] stringByAppendingPathComponent:name];
        CrimsonStartCapture(path, ^(NSString *file, NSString *message) {
            enqueue_reply(@{@"type":@"capture", @"project_id":project, @"path":file ?: @"", @"error":message ?: @""});
        });
        return 1;
    }
}

uint64_t crimson_av_reply(uint8_t *out, size_t cap) {
    @autoreleasepool {
        NSData *data = g_replies.firstObject;
        if (data.length > cap || !data) return data.length;
        memcpy(out, data.bytes, data.length);
        [g_replies removeObjectAtIndex:0];
        if (g_replies.count) { g_picked |= PULL_REPLY; poke(); }
        return data.length;
    }
}
