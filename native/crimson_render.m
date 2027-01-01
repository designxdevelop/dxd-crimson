// The video part of a delivery. Decode in source colour, composite in extended linear Rec.2020,
// then let Core Image encode into the target colour space. FFmpeg muxes the existing audio mix
// with the resulting video without a second picture encode.
#import "crimson_render.h"
#import "crimson_motion.h"
#import "crimson_blood.h"
#import <VideoToolbox/VideoToolbox.h>
#import <CoreImage/CIFilterBuiltins.h>
#import <ImageIO/ImageIO.h>
#import <AppKit/AppKit.h>

#pragma clang diagnostic ignored "-Wdeprecated-declarations" // synchronous local asset access, off the UI thread

// A translucent ProRes 4444 export should retain straight RGB at partially transparent
// edges. Context creation and the shader cache are shared by all frames in each mode.
static CIContext *renderContext(BOOL straight) {
    CGColorSpaceRef working = CGColorSpaceCreateWithName(kCGColorSpaceExtendedLinearITUR_2020);
    if (!working) return nil;
    CIContext *ctx = [CIContext contextWithOptions:@{kCIContextWorkingColorSpace:(__bridge id)working,
        kCIContextWorkingFormat:@(kCIFormatRGBAh), kCIContextCacheIntermediates:@NO,
        kCIContextOutputPremultiplied:@(!straight)}];
    CGColorSpaceRelease(working);
    return ctx;
}

static CIContext *straightContext(void) {
    static CIContext *ctx;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ ctx = renderContext(YES); });
    return ctx;
}

CIContext *CrimsonContext(void) {
    static CIContext *ctx;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ ctx = renderContext(NO); });
    return ctx;
}

static NSDictionary *object(id v) {
    return [v isKindOfClass:NSDictionary.class] ? v : @{};
}

static double speed(id value, double fallback) {
    if (![value isKindOfClass:NSNumber.class]) return fallback;
    return MIN(16, MAX(0, [value doubleValue] / 100.0));
}

static NSArray *speedPoints(NSDictionary *motion) {
    id raw = motion[@"speedPoints"];
    return [raw isKindOfClass:NSArray.class] && [raw count] ? raw : nil;
}

BOOL CrimsonRetimed(NSDictionary *motion) {
    motion = object(motion);
    if (speed(motion[@"speed"], 1) != 1 || speed(motion[@"endSpeed"], 1) != 1 || [motion[@"reverse"] isEqual:@YES]) return YES;
    NSArray *pts = speedPoints(motion);
    for (id item in pts) {
        if ([item isKindOfClass:NSDictionary.class] && fabs(speed(item[@"speed"], 1) - 1.0) > 1e-4) return YES;
    }
    return NO;
}

// Project durations are stored in whole milliseconds (rounded down) and trim
// offsets are rounded up. Reconstruct the original frame boundaries before
// integrating a speed ramp. A 166 ms, 30 fps shot must reverse from frame 4.
static double wholeFrames(NSDictionary *clip, double ms) {
    double frameMS = 1000.0 / MAX(1, [clip[@"fps"] doubleValue]);
    return MAX(1, ceil(ms / frameMS - 1e-8)) * frameMS;
}

static double integrateSpeedPoints(NSArray *pts, double len, double t, BOOL past) {
    double flat[48];
    int n = 0;
    for (id item in pts) {
        if (![item isKindOfClass:NSDictionary.class] || n >= 24) continue;
        flat[n * 2] = MIN(1, MAX(0, [item[@"t"] doubleValue]));
        flat[n * 2 + 1] = speed(item[@"speed"], 1) * 100.0;
        n++;
    }
    if (!n) return MAX(0, t);
    return crimson_blood_speed_source_ms(flat, (size_t)(n * 2), (uint64_t)n, len, t, past ? 1 : 0);
}

// The area below the speed curve is the distance into the source. Holding the final source
// frame, rather than wrapping, also covers footage shorter than the requested edit. `past` is for a clip that
// runs on below a fade: it keeps the speed it ended with.
static double sourceTime(NSDictionary *clip, NSDictionary *m, double localMS, BOOL past) {
    double a = speed(m[@"speed"], 1), b = speed(m[@"endSpeed"], a);
    double offset = [clip[@"motion_offset_ms"] doubleValue];
    double span = [clip[@"motion_span_ms"] doubleValue];
    if (!CrimsonRetimed(m)) return ([clip[@"in_ms"] doubleValue] + localMS) / 1000.0;
    double frameMS = 1000.0 / MAX(1, [clip[@"fps"] doubleValue]);
    double len = wholeFrames(clip, span > 0 ? span : [clip[@"len_ms"] doubleValue]);
    double t = localMS + round(offset / frameMS) * frameMS;
    if (!past) t = MIN(len, MAX(0, t));
    if ([m[@"reverse"] isEqual:@YES]) t = len - t - frameMS;
    NSArray *pts = speedPoints(m);
    if (pts.count >= 2) {
        return MAX(0, MAX(0, [clip[@"in_ms"] doubleValue] - offset) + integrateSpeedPoints(pts, len, t, past)) / 1000.0;
    }
    double on = MIN(len, MAX(0, t)), beyond = past ? (t - on) * (t > len ? b : a) : 0;
    return MAX(0, MAX(0, [clip[@"in_ms"] doubleValue] - offset) + on * (a + (b - a) * on / (2 * len)) + beyond) / 1000.0;
}

static NSString *string(id value) {
    return [value isKindOfClass:NSString.class] ? value : @"";
}

NSDictionary *CrimsonClip(NSDictionary *shot) {
    NSString *video = string(shot[@"video_path"]), *still = string(shot[@"image_path"]);
    NSDictionary *m = object(shot[@"motion"]);
    BOOL photo = still.length && ([shot[@"kind"] isEqual:@"media"] || [shot[@"kind"] isEqual:@"gemini_image"]) &&
        !string(shot[@"headline"]).length && !string(shot[@"subheadline"]).length;
    // Match motion_source in player.blood. Keep both choices for a live first edit or reset.
    NSMutableDictionary *d = [@{@"path":photo && m.count ? still : video.length ? video : still, @"still":still,
             @"original":photo ? still : @"", @"rendered":video,
             @"motion_offset_ms":shot[@"motion_offset_ms"] ?: @0, @"motion_span_ms":shot[@"motion_span_ms"] ?: @0,
             @"in_ms":shot[@"trim_in_ms"] ?: @0, @"len_ms":shot[@"duration_ms"] ?: @0,
             @"fps":shot[@"fps"] ?: @30, @"motion":m} mutableCopy];
    NSDictionary *ts = object(shot[@"transition_spec"]);
    if (ts.count) d[@"transition_spec"] = ts;
    return d;
}

// Core Image uses 203 nits for normalized HDR reference white. Prefer the measured maximum
// (MaxCLL), then the mastering display peak. Unlabelled PQ can extend all the way to 10,000
// nits. Assuming 1,000 there would clip highlights on higher-peak masters.
static const double whiteNits = 203;
static const double hlgPeak = 1000;
static double pqPeak(CVPixelBufferRef pb) {
    NSData *light = CFBridgingRelease(CVBufferCopyAttachment(pb, kCVImageBufferContentLightLevelInfoKey, NULL));
    if ([light isKindOfClass:NSData.class] && light.length == 4) {
        const uint8_t *bytes = light.bytes;
        double peak = (bytes[0] << 8) | bytes[1];
        if (peak >= whiteNits && peak <= 10000) return peak;
    }
    NSData *master = CFBridgingRelease(CVBufferCopyAttachment(pb, kCVImageBufferMasteringDisplayColorVolumeKey, NULL));
    if ([master isKindOfClass:NSData.class] && master.length == 24) {
        uint32_t peakBE;
        [master getBytes:&peakBE range:NSMakeRange(16, 4)];
        double peak = CFSwapInt32BigToHost(peakBE) / 10000.;
        if (peak >= whiteNits && peak <= 10000) return peak;
    }
    return 10000;
}

static id named(CFStringRef space) { return CFBridgingRelease(CGColorSpaceCreateWithName(space)); }

static CIImage *toneMap(CIImage *image, double source, double target) {
    if (target <= 0 || source <= target) return image;
    CIFilter<CIToneMapHeadroom> *map = [CIFilter toneMapHeadroomFilter];
    map.inputImage = image;
    map.sourceHeadroom = source;
    map.targetHeadroom = target;
    return map.outputImage;
}

@interface CrimsonFrames ()
@property(nonatomic) BOOL outputHLG;
@end

// A picture is shown that much before its time. Films out of Matroska and WebM keep whole milliseconds and QuickTime
// often 600ths of a second: a third of their pictures came a frame late, and the ones after them not at all.
static const double early = .001;

@implementation CrimsonFrames {
    NSString *_path;
    AVAssetReader *_reader;
    AVAssetReaderTrackOutput *_output;
    AVAssetTrack *_track;
    AVURLAsset *_asset;
    CIImage *_current, *_next, *_still;
    double _time, _nextTime, _duration;
    BOOL _hdr;
    // A small window lets reverse play read each GOP forward, staying bounded even at UHD.
    NSMutableArray<CIImage *> *_reverseFrames;
    NSMutableArray<NSNumber *> *_reverseTimes;
    NSUInteger _reverseCapacity;
    OSType _decodeFormat;
    CGAffineTransform _orientation;
    CrimsonFrames *_other;
    // The films over the video that are on now, by their place among the layers.
    NSMutableDictionary<NSString *, CrimsonFrames *> *_films;
    // Synced alpha_file matte reader for background removal / custom matte masks.
    CrimsonFrames *_matte;
}

- (void)reset {
    [_reader cancelReading];
    _reader = nil; _output = nil; _current = nil; _next = nil;
    _time = -1; _nextTime = INFINITY;
    _reverseTimes = nil; _reverseFrames = nil;
}

- (void)dealloc { [_reader cancelReading]; }

- (void)open:(NSString *)path hdr:(BOOL)hdr {
    if ([_path isEqual:path] && _hdr == hdr && !_error) return;
    [self reset];
    _hdr = hdr; _path = path; _error = nil; _sourceSize = CGSizeZero;
    _still = nil; _track = nil; _asset = nil;
    if (!path.length) return;
    NSURL *url = [NSURL fileURLWithPath:path];
    _asset = [AVURLAsset URLAssetWithURL:url options:@{AVURLAssetPreferPreciseDurationAndTimingKey:@YES}];
    _track = [_asset tracksWithMediaType:AVMediaTypeVideo].firstObject;
    if (!_track) {
        _still = [CIImage imageWithContentsOfURL:url options:@{kCIImageApplyOrientationProperty:@YES, kCIImageToneMapHDRtoSDR:@(!hdr), kCIImageExpandToHDR:@(hdr)}];
        if (!_still) _error = [NSString stringWithFormat:@"Cannot read %@. Use a QuickTime-compatible video or image.", path.lastPathComponent];
        if (hdr && _outputHLG) _still = toneMap(_still, _still.contentHeadroom, hlgPeak / whiteNits);
        _sourceSize = _still ? _still.extent.size : CGSizeZero;
        return;
    }
    _duration = CMTimeGetSeconds(CMTimeRangeGetEnd(_track.timeRange));
    if (!isfinite(_duration) || _duration <= 0) _error = @"The video has no readable duration.";
    _orientation = _track.preferredTransform;
    _sourceSize = CGRectApplyAffineTransform((CGRect){CGPointZero, _track.naturalSize}, _orientation).size;
    CMFormatDescriptionRef format = (__bridge CMFormatDescriptionRef)_track.formatDescriptions.firstObject;
    OSType type = format ? CMFormatDescriptionGetMediaSubType(format) : 0;
    BOOL alpha = [_track hasMediaCharacteristic:AVMediaCharacteristicContainsAlphaChannel] ||
                 type == kCMVideoCodecType_AppleProRes4444 || type == kCMVideoCodecType_AppleProRes4444XQ;
    BOOL prores422 = type == kCMVideoCodecType_AppleProRes422HQ || type == kCMVideoCodecType_AppleProRes422 ||
                     type == kCMVideoCodecType_AppleProRes422LT || type == kCMVideoCodecType_AppleProRes422Proxy;
    NSNumber *depth = format ? (__bridge NSNumber *)CMFormatDescriptionGetExtension(format,
        kCMFormatDescriptionExtension_BitsPerComponent) : nil;
    BOOL eight = [depth isKindOfClass:NSNumber.class] && depth.intValue == 8;
    _decodeFormat = alpha ? kCVPixelFormatType_64RGBAHalf :
        prores422 ? kCVPixelFormatType_422YpCbCr10BiPlanarVideoRange :
        eight ? kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange : kCVPixelFormatType_420YpCbCr10BiPlanarVideoRange;
    // Nine UHD half-float frames alone cost 570 MiB. Retain a shorter backwards
    // window for large frames and account for the denser ProRes formats.
    double bytes = _sourceSize.width * _sourceSize.height * (alpha ? 8 : prores422 ? 4 : eight ? 1.5 : 3);
    _reverseCapacity = MAX(1, MIN(9, floor(160 * 1024 * 1024 / MAX(1, bytes))));
}

- (CIImage *)image:(CVPixelBufferRef)pb {
    id tf = CFBridgingRelease(CVBufferCopyAttachment(pb, kCVImageBufferTransferFunctionKey, NULL));
    id primaries = CFBridgingRelease(CVBufferCopyAttachment(pb, kCVImageBufferColorPrimariesKey, NULL));
    BOOL pq = [tf isEqual:(id)kCVImageBufferTransferFunction_SMPTE_ST_2084_PQ];
    BOOL hlg = [tf isEqual:(id)kCVImageBufferTransferFunction_ITU_R_2100_HLG];
    BOOL p3 = [primaries isEqual:(id)kCVImageBufferColorPrimaries_P3_D65];
    BOOL rec709 = [primaries isEqual:(id)kCVImageBufferColorPrimaries_ITU_R_709_2];

    // SDR keeps its numbers: video of any primaries is read with sRGB's curve, like photos, type and shapes,
    // and written with it too. CG's own Rec.709 space has another curve, which made those lighter in a
    // video, and video darker in a layered preview or a PNG.
    id space = nil;
    if (pq) space = named(p3 ? kCGColorSpaceDisplayP3_PQ : rec709 ? kCGColorSpaceITUR_709_PQ : kCGColorSpaceITUR_2100_PQ);
    else if (hlg) space = named(p3 ? kCGColorSpaceDisplayP3_HLG : rec709 ? kCGColorSpaceITUR_709_HLG : kCGColorSpaceITUR_2100_HLG);
    else if (!tf || [tf isEqual:(id)kCVImageBufferTransferFunction_ITU_R_709_2] || [tf isEqual:(id)kCVImageBufferTransferFunction_sRGB])
        space = CFBridgingRelease(CVImageBufferCreateColorSpaceFromAttachments((__bridge CFDictionaryRef)@{
            (id)kCVImageBufferColorPrimariesKey:primaries ?: (id)kCVImageBufferColorPrimaries_ITU_R_709_2,
            (id)kCVImageBufferTransferFunctionKey:(id)kCVImageBufferTransferFunction_sRGB}));
    NSMutableDictionary *options = [@{kCIImageToneMapHDRtoSDR:@NO} mutableCopy];
    if (space) options[kCIImageColorSpace] = space;
    CIImage *image = [CIImage imageWithCVPixelBuffer:pb options:options];
    if (pq || hlg) {
        double target = !_hdr ? 1 : _outputHLG ? hlgPeak / whiteNits : 0;
        if (target) image = toneMap(image, (pq ? pqPeak(pb) : hlgPeak) / whiteNits, target);
        // Its light becomes SDR numbers by the curve of a Rec.709 screen.
        if (!_hdr) image = [[image imageByColorMatchingWorkingSpaceToColorSpace:(__bridge CGColorSpaceRef)named(kCGColorSpaceITUR_709)]
            imageByColorMatchingColorSpaceToWorkingSpace:(__bridge CGColorSpaceRef)named(kCGColorSpaceSRGB)];
    }
    // An encoded frame may include padding or non-square pixels. Normalize its
    // clean aperture before applying the track's top-down display transform.
    CGRect clean = CVImageBufferGetCleanRect(pb);
    CGSize display = CVImageBufferGetDisplaySize(pb);
    if (!CGRectIsEmpty(clean) && display.width > 0 && display.height > 0 &&
        CGRectContainsRect(image.extent, clean) && (!CGRectEqualToRect(clean, image.extent) || !CGSizeEqualToSize(clean.size, display))) {
        CGAffineTransform resize = CGAffineTransformMakeScale(display.width / clean.size.width, display.height / clean.size.height);
        image = [[image imageByCroppingToRect:clean] imageByApplyingTransform:
            CGAffineTransformTranslate(resize, -clean.origin.x, -clean.origin.y)];
    }
    // Convert a top-down display transform to Core Image's lower-left coordinates.
    CGAffineTransform t = _orientation;
    if (!CGAffineTransformIsIdentity(t)) {
        image = [image imageByApplyingTransform:CGAffineTransformMake(t.a, -t.b, -t.c, t.d, 0, 0)];
        image = [image imageByApplyingTransform:CGAffineTransformMakeTranslation(-image.extent.origin.x, -image.extent.origin.y)];
    }
    if (image) _sourceSize = image.extent.size;
    return image;
}

- (void)readNext {
    _next = nil; _nextTime = INFINITY;
    CMSampleBufferRef sample = [_output copyNextSampleBuffer];
    if (sample) {
        CVPixelBufferRef pb = CMSampleBufferGetImageBuffer(sample);
        @try {
            _nextTime = CMTimeGetSeconds(CMSampleBufferGetPresentationTimeStamp(sample));
            if (pb && isfinite(_nextTime)) _next = [self image:pb];
            if (!_next) _error = @"A video frame could not be decoded.";
        } @finally { CFRelease(sample); }
    }
    if (_reader.status == AVAssetReaderStatusFailed) _error = _reader.error.localizedDescription ?: @"Video decoding failed.";
}

- (void)startAt:(double)t {
    [self reset];
    NSError *error = nil;
    _reader = [[AVAssetReader alloc] initWithAsset:_asset error:&error];
    if (!_reader) { _error = error.localizedDescription ?: @"Cannot open video."; return; }
    _output = [[AVAssetReaderTrackOutput alloc] initWithTrack:_track outputSettings:@{(id)kCVPixelBufferPixelFormatTypeKey:@(_decodeFormat),
        (id)kCVPixelBufferIOSurfacePropertiesKey:@{}}];
    _output.alwaysCopiesSampleData = NO;
    if (![_reader canAddOutput:_output]) { _error = @"Cannot decode this source format."; return; }
    [_reader addOutput:_output];
    if (t > 0) _reader.timeRange = CMTimeRangeMake(CMTimeMakeWithSeconds(t, 60000), kCMTimePositiveInfinity);
    if (![_reader startReading]) { _error = _reader.error.localizedDescription ?: @"Cannot start video decoder."; return; }
    [self readNext];
}

- (CIImage *)frame:(double)seconds reverse:(BOOL)back {
    if (_error || !_track) return _still;
    double t = MAX(0, MIN(seconds, _duration - .00001));
    if (back && _reverseTimes.count && t >= _reverseTimes.firstObject.doubleValue && t <= _time) {
        for (NSInteger i = (NSInteger)_reverseTimes.count - 1; i >= 0; --i)
            if (_reverseTimes[i].doubleValue <= t + early) return _reverseFrames[i];
    }
    if (!_reader || t + early < _time || (_next && t >= _nextTime && t > _time + 1.5)) {
        // Sparse screen captures can pause between samples for seconds. Widen
        // a seek until it includes the frame under the playhead, instead of
        // displaying the next change early or decoding a long video from zero.
        double preroll = back ? MAX(1, _reverseCapacity - 1) / MAX(_track.nominalFrameRate, 24) : .08;
        for (;;) {
            double begin = MAX(0, t - preroll);
            [self startAt:begin];
            if (_error || begin == 0 || (_next && _nextTime <= t + early)) break;
            preroll *= 4;
        }
        if (back) { _reverseTimes = [NSMutableArray new]; _reverseFrames = [NSMutableArray new]; }
    }
    while (_next && (!_current || _nextTime <= t + early)) {
        @autoreleasepool {
            _current = _next; _time = _nextTime;
            if (back) {
                if (_reverseTimes.count >= _reverseCapacity) { [_reverseTimes removeObjectAtIndex:0]; [_reverseFrames removeObjectAtIndex:0]; }
                [_reverseTimes addObject:@(_time)]; [_reverseFrames addObject:_current];
            }
            [self readNext];
        }
    }
    if (!_current && !_error) _error = [NSString stringWithFormat:@"No video frames in %@.", _path.lastPathComponent];
    return _current;
}

- (CIImage *)picture:(NSDictionary *)clip past:(BOOL)past layers:(NSArray *)layers size:(CGSize)size
               local:(double)localMS global:(double)globalMS hdr:(BOOL)hdr
               alpha:(BOOL)alpha graphicsOnly:(BOOL)graphicsOnly {
    NSDictionary *m = object(clip[@"motion"]);
    NSString *path = clip[@"path"];
    if (![path isKindOfClass:NSString.class] || !path.length) path = clip[@"still"];
    if (![path isKindOfClass:NSString.class] || graphicsOnly) path = @"";
    [self open:path hdr:hdr];
    double srcTime = sourceTime(clip, m, localMS, past);
    BOOL rev = [m[@"reverse"] isEqual:@YES];
    CIImage *source = nil;
    NSString *interp = string(m[@"interp"]);
    if (!graphicsOnly && _track && CrimsonRetimed(m) && ([interp isEqual:@"blend"] || [interp isEqual:@"optical_flow"])) {
        double srcFps = _track.nominalFrameRate > 1.0 ? _track.nominalFrameRate : MAX(1.0, [clip[@"fps"] doubleValue]);
        double step = 1.0 / srcFps;
        double t0 = floor(srcTime / step) * step;
        double frac = MIN(1.0, MAX(0.0, (srcTime - t0) / step));
        if (frac > 0.02 && frac < 0.98) {
            CIImage *img0 = [self frame:t0 reverse:rev];
            CIImage *img1 = [self frame:t0 + step reverse:rev];
            if (img0 && img1) {
                if ([interp isEqual:@"optical_flow"] && !CGRectIsEmpty(img0.extent)) {
                    CGRect origExt = img0.extent;
                    int rw = (int)MIN(1920, MAX(1, round(origExt.size.width)));
                    int rh = (int)MIN(1080, MAX(1, round(origExt.size.height)));
                    size_t total = (size_t)rw * (size_t)rh * 4;
                    float *buf0 = calloc(total, sizeof(float));
                    float *buf1 = calloc(total, sizeof(float));
                    float *outb = calloc(total, sizeof(float));
                    if (buf0 && buf1 && outb) {
                        CGRect ext = CGRectMake(0, 0, rw, rh);
                        CGColorSpaceRef cs = CGColorSpaceCreateWithName(kCGColorSpaceExtendedLinearITUR_2020);
                        CIContext *ctx = CrimsonContext();
                        CGAffineTransform toBuf = CGAffineTransformConcat(
                            CGAffineTransformMakeTranslation(-origExt.origin.x, -origExt.origin.y),
                            CGAffineTransformMakeScale((CGFloat)rw / origExt.size.width, (CGFloat)rh / origExt.size.height));
                        CIImage *s0 = [img0 imageByApplyingTransform:toBuf];
                        CIImage *s1 = [img1 imageByApplyingTransform:toBuf];
                        [ctx render:s0 toBitmap:buf0 rowBytes:(size_t)rw * 16 bounds:ext format:kCIFormatRGBAf colorSpace:cs];
                        [ctx render:s1 toBitmap:buf1 rowBytes:(size_t)rw * 16 bounds:ext format:kCIFormatRGBAf colorSpace:cs];
                        crimson_blood_optical_flow_blend(outb, total, buf0, total, buf1, total, rw, rh, (float)frac);
                        NSData *data = [NSData dataWithBytesNoCopy:outb length:total * sizeof(float) freeWhenDone:YES];
                        outb = NULL;
                        CIImage *blended = [CIImage imageWithBitmapData:data bytesPerRow:(size_t)rw * 16 size:CGSizeMake(rw, rh) format:kCIFormatRGBAf colorSpace:cs];
                        CGAffineTransform toOrig = CGAffineTransformConcat(
                            CGAffineTransformMakeScale(origExt.size.width / (CGFloat)rw, origExt.size.height / (CGFloat)rh),
                            CGAffineTransformMakeTranslation(origExt.origin.x, origExt.origin.y));
                        source = [blended imageByApplyingTransform:toOrig];
                        CGColorSpaceRelease(cs);
                    }
                    free(buf0);
                    free(buf1);
                    free(outb);
                }
                if (!source) {
                    source = [[img0 imageByApplyingFilter:@"CIDissolveTransition" withInputParameters:@{
                        kCIInputTargetImageKey: img1, kCIInputTimeKey: @(frac)}] imageByCroppingToRect:img0.extent];
                }
            }
        }
    }
    if (!source) source = [self frame:srcTime reverse:rev];
    NSDictionary *useMotion = graphicsOnly ? @{} : m;
    NSDictionary *mdict = [m[@"mask"] isKindOfClass:NSDictionary.class] ? m[@"mask"] : nil;
    if (!graphicsOnly && mdict && [string(mdict[@"type"]) isEqual:@"alpha_file"]) {
        NSString *mpath = string(mdict[@"maskPath"]);
        if (mpath.length) {
            if (!_matte) { _matte = [CrimsonFrames new]; _matte.outputHLG = _outputHLG; }
            [_matte open:mpath hdr:NO];
            CIImage *mt = [_matte frame:srcTime reverse:[m[@"reverse"] isEqual:@YES]];
            if (mt) {
                NSMutableDictionary *copy = [m mutableCopy];
                copy[@"_maskPicture"] = mt;
                useMotion = copy;
            }
        }
    }
    return CrimsonCompositeFrame(source, size, useMotion, layers, localMS + [clip[@"motion_offset_ms"] doubleValue], globalMS, alpha || graphicsOnly,
                                 1000 / MAX(1, [clip[@"fps"] doubleValue]), _draft);
}

/// The layers with the picture of this moment in every film. Motion does not decode; it places what it is given.
- (NSArray *)filmed:(NSArray *)layers at:(double)ms hdr:(BOOL)hdr place:(NSString *)place on:(NSMutableSet *)on {
    if (![layers isKindOfClass:NSArray.class] || place.length > 60) return layers;
    NSMutableArray *out;
    for (NSUInteger i = 0; i < layers.count; i++) {
        NSDictionary *layer = object(layers[i]);
        double local = ms - [object(layer)[@"start_ms"] doubleValue], length = [layer[@"duration_ms"] doubleValue];
        BOOL group = [layer[@"type"] isEqual:@"group"], film = [layer[@"type"] isEqual:@"video"];
        if ((!group && !film) || [layer[@"hidden"] boolValue] || local < 0 || (length > 0 && local >= length)) continue;
        NSString *here = [place stringByAppendingFormat:@"/%lu", (unsigned long)i];
        id value;
        if (group) value = [self filmed:layer[@"layers"] at:local hdr:hdr place:here on:on];
        else {
            [on addObject:here];
            CrimsonFrames *reader = _films[here];
            if (!reader) { reader = [CrimsonFrames new]; reader.outputHLG = _outputHLG; _films[here] = reader; }
            [reader open:string(layer[@"path"]) hdr:hdr];
            value = [reader frame:([layer[@"trim_in_ms"] doubleValue] + local) / 1000 reverse:NO];
            if (reader.error) _layerError = reader.error;
        }
        if (!value) continue;
        if (!out) out = [layers mutableCopy];
        NSMutableDictionary *with = [layer mutableCopy];
        with[group ? @"layers" : @"picture"] = value;
        out[i] = with;
    }
    return out ?: layers;
}

static double easeTransition(double t, NSString *easing) {
    int32_t kind = 3;
    if ([easing isEqual:@"linear"]) kind = 0;
    else if ([easing isEqual:@"ease_in"] || [easing isEqual:@"easeIn"] || [easing isEqual:@"cubic_in"]) kind = 1;
    else if ([easing isEqual:@"ease_out"] || [easing isEqual:@"easeOut"] || [easing isEqual:@"cubic_out"]) kind = 2;
    else if ([easing isEqual:@"snap"]) kind = 4;
    else if ([easing isEqual:@"whip"]) kind = 5;
    else if ([easing isEqual:@"expo_out"]) kind = 6;
    else if ([easing isEqual:@"cubic_in_out"]) kind = 7;
    else if ([easing isEqual:@"back_out"]) kind = 8;
    return crimson_blood_ease(t, kind);
}

static CIColor *parseHexColor(NSString *hex) {
    const char *utf8 = hex ? hex.UTF8String : "";
    uint32_t v = crimson_blood_parse_hex((const uint8_t *)utf8, utf8 ? strlen(utf8) : 0, 0x000000ffu);
    return [CIColor colorWithRed:((v >> 24) & 0xff) / 255.0
                           green:((v >> 16) & 0xff) / 255.0
                            blue:((v >> 8) & 0xff) / 255.0
                           alpha:(v & 0xff) / 255.0];
}

static CIImage *zoomImage(CIImage *img, CGSize size, double scale) {
    if (!img || fabs(scale - 1.0) < 1e-4) return img;
    double cx = size.width * 0.5, cy = size.height * 0.5;
    CGAffineTransform t = CGAffineTransformIdentity;
    t = CGAffineTransformTranslate(t, cx, cy);
    t = CGAffineTransformScale(t, scale, scale);
    t = CGAffineTransformTranslate(t, -cx, -cy);
    return [[img imageByClampingToExtent] imageByApplyingTransform:t];
}

static CIImage *applyTransition(CIImage *under, CIImage *over, NSDictionary *spec, double rawU, CGSize size) {
    CGRect box = (CGRect){CGPointZero, size};
    if (!spec.count) {
        return [[under imageByApplyingFilter:@"CIDissolveTransition" withInputParameters:@{
            kCIInputTargetImageKey:over, kCIInputTimeKey:@(rawU)}] imageByCroppingToRect:box];
    }
    NSString *kind = string(spec[@"kind"]);
    if (!kind.length || [kind isEqual:@"fade"] || [kind isEqual:@"dissolve"]) {
        NSString *easing = string(spec[@"easing"]);
        double u = easing.length ? easeTransition(rawU, easing) : rawU;
        return [[under imageByApplyingFilter:@"CIDissolveTransition" withInputParameters:@{
            kCIInputTargetImageKey:over, kCIInputTimeKey:@(u)}] imageByCroppingToRect:box];
    }
    double u = easeTransition(rawU, string(spec[@"easing"]));
    NSString *dir = string(spec[@"direction"]);
    if (!dir.length) dir = @"left";
    if ([kind isEqual:@"dip"]) {
        CIImage *solid = [[CIImage imageWithColor:parseHexColor(string(spec[@"color"]))] imageByCroppingToRect:box];
        if (u < 0.5) {
            return [[under imageByApplyingFilter:@"CIDissolveTransition" withInputParameters:@{
                kCIInputTargetImageKey:solid, kCIInputTimeKey:@(u * 2.0)}] imageByCroppingToRect:box];
        }
        return [[solid imageByApplyingFilter:@"CIDissolveTransition" withInputParameters:@{
            kCIInputTargetImageKey:over, kCIInputTimeKey:@((u - 0.5) * 2.0)}] imageByCroppingToRect:box];
    }
    if ([kind isEqual:@"wipe"] || [kind isEqual:@"mask_wipe"]) {
        double feather = MIN(0.5, MAX(0.005, spec[@"feather"] ? [spec[@"feather"] doubleValue] : 0.08));
        double w = size.width, h = size.height;
        CIImage *mask = nil;
        if ([dir isEqual:@"in"] || [dir isEqual:@"out"]) {
            double maxR = hypot(w * 0.5, h * 0.5);
            double r = ([dir isEqual:@"in"] ? u : (1.0 - u)) * (maxR + feather * maxR);
            double r0 = MAX(0, r - feather * maxR);
            double r1 = r + 1.0;
            CIColor *c0 = [dir isEqual:@"in"] ? CIColor.whiteColor : CIColor.blackColor;
            CIColor *c1 = [dir isEqual:@"in"] ? CIColor.blackColor : CIColor.whiteColor;
            mask = [[CIFilter filterWithName:@"CIRadialGradient" withInputParameters:@{
                @"inputCenter":[CIVector vectorWithX:w * 0.5 Y:h * 0.5],
                @"inputRadius0":@(r0), @"inputRadius1":@(r1),
                @"inputColor0":c0, @"inputColor1":c1
            }].outputImage imageByCroppingToRect:box];
        } else {
            double f = feather * ([dir isEqual:@"up"] || [dir isEqual:@"down"] ? h : w);
            double span = ([dir isEqual:@"up"] || [dir isEqual:@"down"] ? h : w);
            double edge = u * (span + f) - f * 0.5;
            CIVector *p0, *p1;
            if ([dir isEqual:@"right"]) { p0 = [CIVector vectorWithX:edge - f * 0.5 Y:0]; p1 = [CIVector vectorWithX:edge + f * 0.5 Y:0]; }
            else if ([dir isEqual:@"down"]) { p0 = [CIVector vectorWithX:0 Y:h - (edge - f * 0.5)]; p1 = [CIVector vectorWithX:0 Y:h - (edge + f * 0.5)]; }
            else if ([dir isEqual:@"up"]) { p0 = [CIVector vectorWithX:0 Y:edge - f * 0.5]; p1 = [CIVector vectorWithX:0 Y:edge + f * 0.5]; }
            else { p0 = [CIVector vectorWithX:w - (edge - f * 0.5) Y:0]; p1 = [CIVector vectorWithX:w - (edge + f * 0.5) Y:0]; }
            mask = [[CIFilter filterWithName:@"CILinearGradient" withInputParameters:@{
                @"inputPoint0":p0, @"inputPoint1":p1,
                @"inputColor0":CIColor.whiteColor, @"inputColor1":CIColor.blackColor
            }].outputImage imageByCroppingToRect:box];
        }
        return [[over imageByApplyingFilter:@"CIBlendWithMask" withInputParameters:@{
            kCIInputBackgroundImageKey:under, kCIInputMaskImageKey:mask}] imageByCroppingToRect:box];
    }
    if ([kind isEqual:@"slide"]) {
        double dxA = 0, dyA = 0, dxB = 0, dyB = 0;
        if ([dir isEqual:@"right"]) { dxA = u * size.width; dxB = -(1 - u) * size.width; }
        else if ([dir isEqual:@"up"]) { dyA = u * size.height; dyB = -(1 - u) * size.height; }
        else if ([dir isEqual:@"down"]) { dyA = -u * size.height; dyB = (1 - u) * size.height; }
        else { dxA = -u * size.width; dxB = (1 - u) * size.width; }
        CIImage *a = [[under imageByApplyingTransform:CGAffineTransformMakeTranslation(dxA, dyA)] imageByCroppingToRect:box];
        CIImage *b = [[over imageByApplyingTransform:CGAffineTransformMakeTranslation(dxB, dyB)] imageByCroppingToRect:box];
        return [[b imageByCompositingOverImage:a] imageByCroppingToRect:box];
    }
    if ([kind isEqual:@"zoom"]) {
        double sA = [dir isEqual:@"out"] ? (1.0 - 0.25 * u) : (1.0 + 0.35 * u);
        double sB = [dir isEqual:@"out"] ? (1.25 - 0.25 * u) : (0.75 + 0.25 * u);
        CIImage *a = [zoomImage(under, size, sA) imageByCroppingToRect:box];
        CIImage *b = [zoomImage(over, size, sB) imageByCroppingToRect:box];
        return [[a imageByApplyingFilter:@"CIDissolveTransition" withInputParameters:@{
            kCIInputTargetImageKey:b, kCIInputTimeKey:@(u)}] imageByCroppingToRect:box];
    }
    if ([kind isEqual:@"blur"] || [kind isEqual:@"custom"]) {
        double sigma = MAX(2.0, MIN(size.width, size.height) * ([kind isEqual:@"custom"] ? 0.016 : 0.025)) * sin(M_PI * u);
        CIImage *a = under, *b = over;
        if ([kind isEqual:@"custom"]) {
            a = zoomImage(a, size, 1.0 + 0.16 * u);
            b = zoomImage(b, size, 0.86 + 0.14 * u);
        }
        if (sigma > 0.2) {
            a = [[a imageByClampingToExtent] imageByApplyingFilter:@"CIGaussianBlur" withInputParameters:@{kCIInputRadiusKey:@(sigma)}];
            b = [[b imageByClampingToExtent] imageByApplyingFilter:@"CIGaussianBlur" withInputParameters:@{kCIInputRadiusKey:@(sigma)}];
        }
        return [[[a imageByCroppingToRect:box] imageByApplyingFilter:@"CIDissolveTransition" withInputParameters:@{
            kCIInputTargetImageKey:[b imageByCroppingToRect:box], kCIInputTimeKey:@(u)}] imageByCroppingToRect:box];
    }
    return [[under imageByApplyingFilter:@"CIDissolveTransition" withInputParameters:@{
        kCIInputTargetImageKey:over, kCIInputTimeKey:@(u)}] imageByCroppingToRect:box];
}

- (CIImage *)picture:(NSArray<NSDictionary *> *)clips at:(NSUInteger)index layers:(NSArray *)layers size:(CGSize)size
               local:(double)localMS global:(double)globalMS hdr:(BOOL)hdr
               alpha:(BOOL)alpha graphicsOnly:(BOOL)graphicsOnly {
    _layerError = nil;
    if (!_films) _films = [NSMutableDictionary new];
    NSMutableSet *on = [NSMutableSet new];
    layers = [self filmed:layers at:globalMS hdr:hdr place:@"" on:on];
    for (NSString *place in _films.allKeys) if (![on containsObject:place]) [_films removeObjectForKey:place];
    // Two decoders take turns at every fade, so the clip before is still open where it ended.
    BOOL turn = NO;
    for (NSUInteger i = 1; i <= index; i++) turn ^= [clips[i][@"fade_ms"] doubleValue] > 0;
    if (!_other) { _other = [CrimsonFrames new]; _other.outputHLG = _outputHLG; }
    _other.draft = _draft;
    CrimsonFrames *reader = turn ? _other : self, *below = turn ? self : _other;
    NSDictionary *clip = clips[index], *before = index ? clips[index - 1] : nil;
    double fade = graphicsOnly ? 0 : [clip[@"fade_ms"] doubleValue];
    BOOL fading = localMS < fade;
    CIImage *scene = [reader picture:clip past:NO layers:fading ? nil : layers size:size local:localMS global:globalMS
                                 hdr:hdr alpha:alpha graphicsOnly:graphicsOnly];
    if (fading) {
        CIImage *under = before ? [below picture:before past:YES layers:nil size:size
            local:localMS + wholeFrames(before, [before[@"len_ms"] doubleValue]) global:globalMS hdr:hdr alpha:alpha graphicsOnly:NO]
            : CrimsonComposite(nil, size, object(clip[@"motion"]), nil, localMS, globalMS, alpha);
        // Counted from the middle of a frame: the first one shows a little of this clip, the last a little of the one before.
        double amount = MIN(1, (localMS + 500 / MAX(1, [clip[@"fps"] doubleValue])) / fade);
        scene = applyTransition(under, scene, object(clip[@"transition_spec"]), amount, size);
        scene = CrimsonCompositeFrame(scene, size, @{}, layers, localMS, globalMS, alpha, 1000 / MAX(1, [clip[@"fps"] doubleValue]), _draft);
    }
    if (turn || fading) _error = _error ?: _other.error;
    return scene;
}

- (NSDictionary *)preview:(NSDictionary *)request clip:(NSDictionary *)clip {
    double w = [request[@"width"] doubleValue], h = [request[@"height"] doubleValue];
    if (!isfinite(w) || !isfinite(h) || w < 1 || h < 1 || w > 2048 || h > 2048) return @{@"error":@"Choose a preview up to 2048 pixels."};
    NSMutableDictionary *c = [clip mutableCopy];
    c[@"motion"] = object(request[@"motion"] ?: clip[@"motion"]);
    if ([clip[@"original"] length]) c[@"path"] = [c[@"motion"] count] ? clip[@"original"] : clip[@"rendered"];
    double local = [request[@"localMS"] doubleValue], global = [request[@"timeMS"] doubleValue];
    double frameMS = 1000.0 / MAX(1, [clip[@"fps"] doubleValue]);
    double nearest = round(local / frameMS) * frameMS;
    if (fabs(local - nearest) < 1) local = nearest;
    CIImage *picture = [self picture:@[c] at:0 layers:request[@"layers"] ?: @[] size:CGSizeMake(round(w),round(h))
                                 local:local global:global hdr:NO alpha:NO graphicsOnly:NO];
    if (!picture) return @{@"error":_error ?: @"The frame could not be drawn."};
    CGColorSpaceRef srgb = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    if (!srgb) return @{@"error":@"Cannot create the preview color space."};
    NSData *jpeg = [CrimsonContext() JPEGRepresentationOfImage:picture colorSpace:srgb options:@{(id)kCGImageDestinationLossyCompressionQuality:@.86}];
    CGColorSpaceRelease(srgb);
    if (!jpeg) return @{@"error":@"The preview could not be encoded."};
    return @{@"sourceWidth":@(_sourceSize.width ?: w), @"sourceHeight":@(_sourceSize.height ?: h),
             @"dataURL":[@"data:image/jpeg;base64," stringByAppendingString:[jpeg base64EncodedStringWithOptions:0]],
             @"note":_error ?: _layerError ?: (_path.length ? @"" : @"Make this clip to see the picture.")};
}
@end

/// Only carry mastering metadata across an ungraded, unaltered PQ source. Once a layer,
/// grade, crop or cut changes the program, the old light measurements no longer describe it.
/// Never invent display coordinates or MaxCLL/MaxFALL for a composition.
static void carryHDR10(NSMutableDictionary *compression, NSDictionary *plan) {
    NSArray *clips = plan[@"clips"];
    if (clips.count != 1 || [plan[@"layers"] count] || [plan[@"delivery"][@"graphics_only"] boolValue]) return;
    NSDictionary *clip = clips.firstObject;
    NSString *path = string(clip[@"path"]);
    if (!path.length || object(clip[@"motion"]).count || [clip[@"in_ms"] doubleValue] != 0 || [clip[@"fade_ms"] doubleValue] > 0) return;
    AVURLAsset *asset = [AVURLAsset URLAssetWithURL:[NSURL fileURLWithPath:path] options:nil];
    AVAssetTrack *track = [asset tracksWithMediaType:AVMediaTypeVideo].firstObject;
    CMFormatDescriptionRef format = (__bridge CMFormatDescriptionRef)track.formatDescriptions.firstObject;
    if (!format) return;
    NSDictionary *ext = (__bridge NSDictionary *)CMFormatDescriptionGetExtensions(format);
    if (![ext[(id)kCMFormatDescriptionExtension_TransferFunction] isEqual:(id)kCVImageBufferTransferFunction_SMPTE_ST_2084_PQ] ||
        ![ext[(id)kCMFormatDescriptionExtension_ColorPrimaries] isEqual:(id)kCVImageBufferColorPrimaries_ITU_R_2020]) return;
    NSData *display = ext[(id)kCMFormatDescriptionExtension_MasteringDisplayColorVolume];
    if ([display isKindOfClass:NSData.class] && display.length == 24)
        compression[(id)kVTCompressionPropertyKey_MasteringDisplayColorVolume] = display;
    CGSize natural = CGRectApplyAffineTransform((CGRect){CGPointZero, track.naturalSize}, track.preferredTransform).size;
    double seconds = [plan[@"frames"] doubleValue] / [plan[@"fps"] doubleValue];
    if (natural.width != [plan[@"width"] doubleValue] || natural.height != [plan[@"height"] doubleValue] ||
        fabs(CMTimeGetSeconds(track.timeRange.duration) - seconds) > .001 ||
        fabs(track.nominalFrameRate - [plan[@"num"] doubleValue] / [plan[@"den"] doubleValue]) > .001) return;
    NSData *light = ext[(id)kCMFormatDescriptionExtension_ContentLightLevelInfo];
    if ([light isKindOfClass:NSData.class] && light.length == 4)
        compression[(id)kVTCompressionPropertyKey_ContentLightLevelInfo] = light;
}

// The adaptor normally infers the final sample duration from its neighbour. With
// only one picture there is no neighbour, so pass the exact duration explicitly.
static BOOL appendSingle(AVAssetWriterInput *input, CVPixelBufferRef buffer, CMTime duration) {
    CMVideoFormatDescriptionRef description = NULL;
    CMSampleBufferRef frame = NULL;
    CMSampleTimingInfo timing = {duration, kCMTimeZero, kCMTimeInvalid};
    if (CMVideoFormatDescriptionCreateForImageBuffer(NULL, buffer, &description) != noErr) return NO;
    @try {
        if (CMSampleBufferCreateReadyWithImageBuffer(NULL, buffer, description, &timing, &frame) != noErr) return NO;
        return [input appendSampleBuffer:frame];
    } @finally {
        if (frame) CFRelease(frame);
        CFRelease(description);
    }
}

static NSString *encodeVideo(NSDictionary *plan) {
    NSDictionary *settings = plan[@"delivery"];
    int width = [plan[@"width"] intValue], height = [plan[@"height"] intValue];
    int fps = [plan[@"fps"] intValue], num = [plan[@"num"] intValue], den = [plan[@"den"] intValue];
    int64_t frames = [plan[@"frames"] longLongValue];
    NSString *color = settings[@"color"], *codec = settings[@"codec"];
    BOOL pq = [color isEqual:@"pq"], hlg = [color isEqual:@"hlg"], hdr = pq || hlg;
    BOOL png = [codec isEqual:@"png"], h264 = [codec isEqual:@"h264"], hevc = [codec isEqual:@"hevc"];
    BOOL rgba = [codec isEqual:@"prores4444"];
    BOOL alpha = [settings[@"alpha"] boolValue] || [settings[@"graphics_only"] boolValue];
    CIContext *context = rgba && alpha ? straightContext() : CrimsonContext();
    if (!context) return @"Core Image is unavailable. Check that macOS can access the GPU.";
    NSArray *clips = plan[@"clips"];
    if (!clips.count || width < 2 || height < 2 || fps < 1 || num < 1 || den < 1 || frames < 1)
        return @"No frames to encode.";
    CGSize size = CGSizeMake(width, height);
    int64_t count = MAX(1, llround((double)frames * num / (fps * den)));
    NSURL *out = [NSURL fileURLWithPath:plan[@"path"]];
    NSError *err = nil;
    AVAssetWriter *writer = nil;
    AVAssetWriterInput *input = nil;
    AVAssetWriterInputPixelBufferAdaptor *adaptor = nil;
    NSString *primaries = hdr ? AVVideoColorPrimaries_ITU_R_2020 : AVVideoColorPrimaries_ITU_R_709_2;
    NSString *transfer = pq ? AVVideoTransferFunction_SMPTE_ST_2084_PQ : hlg ? AVVideoTransferFunction_ITU_R_2100_HLG : AVVideoTransferFunction_ITU_R_709_2;
    NSString *matrix = hdr ? AVVideoYCbCrMatrix_ITU_R_2020 : AVVideoYCbCrMatrix_ITU_R_709_2;
    NSDictionary *tags = @{AVVideoColorPrimariesKey:primaries, AVVideoTransferFunctionKey:transfer, AVVideoYCbCrMatrixKey:matrix};
    if (png) {
        if (![NSFileManager.defaultManager createDirectoryAtURL:out withIntermediateDirectories:NO attributes:nil error:&err])
            return err.localizedDescription;
    } else {
        writer = [[AVAssetWriter alloc] initWithURL:out fileType:AVFileTypeQuickTimeMovie error:&err];
        if (!writer) return err.localizedDescription ?: @"Could not create the output file.";
        AVVideoCodecType format = hevc ? AVVideoCodecTypeHEVC : h264 ? AVVideoCodecTypeH264 :
                                  rgba ? AVVideoCodecTypeAppleProRes4444 : AVVideoCodecTypeAppleProRes422HQ;
        NSMutableDictionary *video = [@{AVVideoCodecKey:format, AVVideoWidthKey:@(width), AVVideoHeightKey:@(height),
                                          AVVideoColorPropertiesKey:tags} mutableCopy];
        if (hevc || h264) {
            double bpp = [@{@"draft":@.042,@"standard":@.085,@"high":@.16,@"maximum":@.32}[settings[@"quality"]] doubleValue];
            double rate = (double)num / den;
            double target = [settings[@"mbps"] doubleValue] * 1000000;
            if (!target) target = MIN(250000000, MAX(500000, round(width * height * rate * bpp * (hevc ? .75 : 1))));
            NSString *profile = h264 ? AVVideoProfileLevelH264HighAutoLevel : (__bridge NSString *)kVTProfileLevel_HEVC_Main10_AutoLevel;
            NSMutableDictionary *compression = [@{AVVideoAverageBitRateKey:@((NSInteger)target), AVVideoProfileLevelKey:profile,
                AVVideoExpectedSourceFrameRateKey:@(rate), AVVideoMaxKeyFrameIntervalDurationKey:@2} mutableCopy];
            // Very short movies can leave reordered samples with DTS later than
            // PTS, causing a copy-only mux to drop frames. Keep those in display order.
            if (count < 6) compression[AVVideoAllowFrameReorderingKey] = @NO;
            if (hevc && pq) carryHDR10(compression, plan);
            video[AVVideoCompressionPropertiesKey] = compression;
        }
        if (![writer canApplyOutputSettings:video forMediaType:AVMediaTypeVideo])
            return @"This Mac cannot encode the chosen format at this size. Try HEVC, or reduce the dimensions.";
        input = [AVAssetWriterInput assetWriterInputWithMediaType:AVMediaTypeVideo outputSettings:video];
        writer.movieTimeScale = num;
        input.mediaTimeScale = num;
        OSType pixel = rgba ? kCVPixelFormatType_64RGBAHalf : h264 ? kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange :
            hevc ? kCVPixelFormatType_420YpCbCr10BiPlanarVideoRange : kCVPixelFormatType_422YpCbCr10BiPlanarVideoRange;
        adaptor = [AVAssetWriterInputPixelBufferAdaptor assetWriterInputPixelBufferAdaptorWithAssetWriterInput:input
            sourcePixelBufferAttributes:@{(id)kCVPixelBufferPixelFormatTypeKey:@(pixel), (id)kCVPixelBufferWidthKey:@(width),
                                          (id)kCVPixelBufferHeightKey:@(height), (id)kCVPixelBufferIOSurfacePropertiesKey:@{},
                                          (id)kCVPixelBufferMetalCompatibilityKey:@YES}];
        if (![writer canAddInput:input]) return @"Cannot add this codec to the movie.";
        [writer addInput:input];
        if (![writer startWriting]) return writer.error.localizedDescription ?: @"Could not start the encoder.";
        [writer startSessionAtSourceTime:kCMTimeZero];
    }
    id outputColor = CFBridgingRelease(CGColorSpaceCreateWithName(pq ? kCGColorSpaceITUR_2100_PQ :
        hlg ? kCGColorSpaceITUR_2100_HLG : kCGColorSpaceSRGB));
    if (!outputColor) { [writer cancelWriting]; return @"Cannot create the export color space."; }
    CrimsonFrames *reader = [CrimsonFrames new];
    reader.outputHLG = hlg;
    NSUInteger index = 0;
    int64_t start = 0;
    for (int64_t i = 0; i < count; i++) @autoreleasepool {
        double projectFrame = (double)i * den * fps / num;
        while (index + 1 < clips.count && projectFrame >= start + [clips[index][@"frames"] longLongValue])
            start += [clips[index++][@"frames"] longLongValue];
        CIImage *picture = [reader picture:clips at:index layers:plan[@"layers"] size:size
            local:(projectFrame - start) * 1000 / fps global:projectFrame * 1000 / fps hdr:hdr
            alpha:[settings[@"alpha"] boolValue] graphicsOnly:[settings[@"graphics_only"] boolValue]];
        if (reader.error || reader.layerError || !picture) {
            [writer cancelWriting];
            return reader.error ?: reader.layerError ?: @"Failed to draw a frame.";
        }
        if (png) {
            NSString *file = [NSString stringWithFormat:@"frame-%07lld.png", i+1];
            if (![context writePNGRepresentationOfImage:picture toURL:[out URLByAppendingPathComponent:file]
                 format:kCIFormatRGBA16 colorSpace:(__bridge CGColorSpaceRef)outputColor options:@{} error:&err])
                return err.localizedDescription ?: @"Could not save PNG frame.";
        } else {
            // Backpressure matters at 4K. Never let unconsumed decoded frames accumulate.
            NSTimeInterval deadline = NSProcessInfo.processInfo.systemUptime + 60;
            while (!input.readyForMoreMediaData && writer.status == AVAssetWriterStatusWriting &&
                   NSProcessInfo.processInfo.systemUptime < deadline) [NSThread sleepForTimeInterval:.002];
            if (writer.status != AVAssetWriterStatusWriting || !input.readyForMoreMediaData) {
                NSString *error = writer.error.localizedDescription ?: @"The video encoder stopped accepting frames.";
                [writer cancelWriting];
                return error;
            }
            CVPixelBufferRef buffer = NULL;
            if (!adaptor.pixelBufferPool || CVPixelBufferPoolCreatePixelBuffer(NULL, adaptor.pixelBufferPool, &buffer) != kCVReturnSuccess) {
                [writer cancelWriting];
                return @"Could not allocate a video frame. Try a smaller output.";
            }
            BOOL written = NO;
            @try {
                CVBufferSetAttachment(buffer, kCVImageBufferColorPrimariesKey, (__bridge CFStringRef)primaries, kCVAttachmentMode_ShouldPropagate);
                CVBufferSetAttachment(buffer, kCVImageBufferTransferFunctionKey, (__bridge CFStringRef)transfer, kCVAttachmentMode_ShouldPropagate);
                if (!rgba) CVBufferSetAttachment(buffer, kCVImageBufferYCbCrMatrixKey, (__bridge CFStringRef)matrix, kCVAttachmentMode_ShouldPropagate);
                if (rgba && alpha) CVBufferSetAttachment(buffer, kCVImageBufferAlphaChannelModeKey, kCVImageBufferAlphaChannelMode_StraightAlpha, kCVAttachmentMode_ShouldPropagate);
                [context render:picture toCVPixelBuffer:buffer bounds:(CGRect){CGPointZero, size} colorSpace:(__bridge CGColorSpaceRef)outputColor];
                written = count == 1 ? appendSingle(input, buffer, CMTimeMake(den, num)) :
                    [adaptor appendPixelBuffer:buffer withPresentationTime:CMTimeMake(i * den, num)];
            } @finally { CVPixelBufferRelease(buffer); }
            if (!written) {
                NSString *error = writer.error.localizedDescription ?: @"Unable to encode video frame.";
                [writer cancelWriting];
                return error;
            }
        }
        if ([plan[@"live"] boolValue] && (i % 6 == 0 || i + 1 == count)) {
            printf("frame=%lld\n", (i + 1) * frames / count);
            fflush(stdout);
        }
    }
    if (png) return nil;
    [writer endSessionAtSourceTime:CMTimeMake(count * den, num)];
    [input markAsFinished];
    dispatch_semaphore_t done = dispatch_semaphore_create(0);
    [writer finishWritingWithCompletionHandler:^{ dispatch_semaphore_signal(done); }];
    if (dispatch_semaphore_wait(done, dispatch_time(DISPATCH_TIME_NOW, 120 * NSEC_PER_SEC)) != 0) {
        [writer cancelWriting];
        return @"The encoder did not finish writing the file.";
    }
    return writer.status == AVAssetWriterStatusCompleted ? nil : writer.error.localizedDescription ?: @"Video encode failed.";
}

static uint64_t reply(NSData *data, uint8_t *dst, size_t cap) {
    size_t n = MIN(data.length, cap);
    if (n) memcpy(dst, data.bytes, n);
    return n;
}

uint64_t crimson_av_encode(const uint8_t *plan, size_t n, uint8_t *dst, size_t cap) {
    @autoreleasepool {
        NSString *error;
        @try {
            NSDictionary *spec = [NSJSONSerialization JSONObjectWithData:[NSData dataWithBytes:plan length:n] options:0 error:nil];
            error = spec ? encodeVideo(spec) : @"Invalid delivery settings.";
        } @catch (NSException *e) { error = e.reason ?: @"Export failed."; }
        return reply([error dataUsingEncoding:NSUTF8StringEncoding], dst, cap);
    }
}

// Browser previews use a single serial exchange. Keep the decoder between adjacent frames.
uint64_t crimson_av_preview(const uint8_t *json, size_t n, uint8_t *dst, size_t cap) {
    @autoreleasepool {
        static CrimsonFrames *reader;
        static dispatch_once_t once;
        dispatch_once(&once, ^{ reader = [CrimsonFrames new]; });
        NSDictionary *result;
        @try {
            NSDictionary *p = [NSJSONSerialization JSONObjectWithData:[NSData dataWithBytes:json length:n] options:0 error:nil];
            @synchronized (reader) { result = [reader preview:p[@"request"] clip:p[@"clip"]]; }
        } @catch (NSException *e) { result = @{@"error":e.reason ?: @"Preview failed."}; }
        NSData *data = [NSJSONSerialization dataWithJSONObject:result options:0 error:nil];
        if (data.length > cap) data = [@"{\"error\":\"Reduce preview size.\"}" dataUsingEncoding:NSUTF8StringEncoding];
        return reply(data, dst, cap);
    }
}
