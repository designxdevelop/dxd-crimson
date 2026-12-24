#import "crimson_viewer.h"
#import "crimson_render.h"

// AVPlayer remains the sound and transport clock. Keep compositing off its callback and off
// the main thread. Replacing an edit releases its preview as soon as the in-flight frame ends.
@implementation CrimsonViewer {
    NSDictionary *_edit;
    CGSize _size;
    void (^_wake)(void);
    dispatch_queue_t _queue;
    CrimsonFrames *_reader;
    int64_t _submitted;
    BOOL _busy;
    CVPixelBufferRef _ready;
}

+ (instancetype)viewerForEdit:(NSDictionary *)edit wake:(void (^)(void))wake {
    BOOL advanced = [edit[@"layers"] count] > 0;
    for (NSDictionary *clip in edit[@"video"]) {
        if (([clip[@"motion"] isKindOfClass:NSDictionary.class] && [clip[@"motion"] count]) || [clip[@"fade_ms"] doubleValue] > 0) advanced = YES;
    }
    if (!advanced) return nil;
    CrimsonViewer *v = [CrimsonViewer new];
    v->_edit = edit;
    v->_reader = [CrimsonFrames new];
    v->_reader.draft = YES;
    v->_wake = [wake copy];
    v->_queue = dispatch_queue_create("com.designxdevelop.crimson.viewer", DISPATCH_QUEUE_SERIAL);
    v->_submitted = -1;
    double w = [edit[@"w"] doubleValue], h = [edit[@"h"] doubleValue];
    double scale = MIN(1, 1920.0 / MAX(1, MAX(w,h)));
    v->_size = CGSizeMake(MAX(1, round(w * scale)), MAX(1, round(h * scale)));
    return v;
}

- (void)dealloc { if (_ready) CVPixelBufferRelease(_ready); }

- (CVPixelBufferRef)render:(int64_t)frame CF_RETURNS_RETAINED {
    double fps = MAX(1, [_edit[@"fps"] doubleValue]);
    NSArray<NSDictionary *> *clips = _edit[@"video"];
    for (NSUInteger i = 0; i < clips.count; i++) {
        int64_t start = [clips[i][@"at"] longLongValue];
        if (frame < start || frame >= start + [clips[i][@"len"] longLongValue]) continue;
        CIImage *result = [_reader picture:clips at:i layers:_edit[@"layers"] size:_size local:(frame - start) * 1000.0 / fps
                                    global:frame * 1000.0 / fps hdr:NO alpha:NO graphicsOnly:NO];
        if (!result || !CrimsonContext()) return NULL;
        CVPixelBufferRef pb = NULL;
        NSDictionary *attrs = @{(id)kCVPixelBufferIOSurfacePropertiesKey:@{},(id)kCVPixelBufferMetalCompatibilityKey:@YES};
        if (CVPixelBufferCreate(NULL, _size.width, _size.height, kCVPixelFormatType_32BGRA, (__bridge CFDictionaryRef)attrs, &pb) != kCVReturnSuccess) return NULL;
        CGColorSpaceRef space = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
        [CrimsonContext() render:result toCVPixelBuffer:pb bounds:(CGRect){CGPointZero,_size} colorSpace:space];
        CGColorSpaceRelease(space);
        return pb;
    }
    return NULL;
}

- (CVPixelBufferRef)copyFrameAt:(int64_t)frame {
    @synchronized (self) {
        CVPixelBufferRef result = _ready;
        _ready = NULL;
        if (!_busy && _submitted != frame) {
            _busy = YES;
            _submitted = frame;
            dispatch_async(_queue, ^{
                @autoreleasepool {
                    CVPixelBufferRef pb = NULL;
                    @try { pb = [self render:frame]; }
                    @catch (NSException *e) { NSLog(@"Crimson preview: %@", e.reason); }
                    @synchronized (self) {
                        self->_ready = pb;
                        self->_busy = NO;
                    }
                    self->_wake();
                }
            });
        }
        return result;
    }
}
@end
