// Keep footage in Core Image, in the caller's working space. Only the graphic elements
// themselves are rasterized as sRGB. A preview and a 4K export can share the same instructions.
#import "crimson_motion.h"
#import <AppKit/AppKit.h>
#import <CoreText/CoreText.h>
#import <ImageIO/ImageIO.h>

static double limit(double x, double lo, double hi) { return fmin(fmax(x, lo), hi); }
static BOOL numeric(id x) { return [x isKindOfClass:NSNumber.class] && isfinite([x doubleValue]); }
static double num(id x, double fallback) { return numeric(x) ? [x doubleValue] : fallback; }
static double percent(id x, double fallback) { return limit(num(x, fallback), -100000, 100000) / 100; }
static NSDictionary *dict(id x) { return [x isKindOfClass:NSDictionary.class] ? x : nil; }
static NSArray *list(id x) { return [x isKindOfClass:NSArray.class] ? x : nil; }
static NSString *str(id x) { return [x isKindOfClass:NSString.class] ? x : @""; }
static CGRect bounds(CGSize size) { return (CGRect){ CGPointZero, size }; }
static CIImage *empty(CGSize size) { return [CIImage.clearImage imageByCroppingToRect:bounds(size)]; }

// ---- Time ---------------------------------------------------------------------------------

static double cubic(double a, double b, double t) {
    double u = 1 - t;
    return 3 * u * t * (u * a + t * b) + t * t * t;
}

static double ease(NSDictionary *key, double t) {
    NSString *mode = str(key[@"easing"]);
    if ([mode isEqual:@"hold"]) return 0;
    if ([mode isEqual:@"easeIn"]) return t * t;
    if ([mode isEqual:@"easeOut"]) return 1 - (1 - t) * (1 - t);
    if ([mode isEqual:@"easeInOut"]) return t * t * (3 - 2 * t);
    if ([mode isEqual:@"spring"]) return 1 - exp(-7 * t) * cos(12 * t);
    NSArray *curve = list(key[@"curve"]);
    if ([mode isEqual:@"bezier"] && curve.count == 4) {
        // The input is elapsed time (x), not the curve parameter. Subdivision also handles
        // vertical tangents and allows the y handles to overshoot.
        double x1 = limit(num(curve[0], .25), 0, 1), x2 = limit(num(curve[2], .25), 0, 1);
        double lo = 0, hi = 1;
        for (int i = 0; i < 20; i++) {
            double mid = (lo + hi) / 2;
            if (cubic(x1, x2, mid) < t) lo = mid; else hi = mid;
        }
        return cubic(num(curve[1], .1), num(curve[3], 1), (lo + hi) / 2);
    }
    return t;
}

static NSDictionary *forAspect(NSDictionary *spec, CGSize canvas) {
    NSDictionary *overrides = dict(spec[@"overrides"]);
    if (!overrides.count) return spec;
    NSDictionary *patch = nil;
    // Preview textures can be rounded by a pixel. Prefer the closest matching ratio.
    double best = 1.1 / MIN(canvas.width, canvas.height);
    for (NSString *ratio in overrides) {
        NSArray *sides = [str(ratio) componentsSeparatedByString:@":"];
        if (sides.count != 2 || [sides[0] doubleValue] <= 0 || [sides[1] doubleValue] <= 0) continue;
        double error = fabs(canvas.height * [sides[0] doubleValue] / (canvas.width * [sides[1] doubleValue]) - 1);
        if (error < best) { best = error; patch = dict(overrides[ratio]); }
    }
    if (!patch) return spec;
    NSMutableDictionary *copy = [spec mutableCopy];
    [copy addEntriesFromDictionary:patch];
    if (!patch[@"keyframes"] && list(spec[@"keyframes"]).count) {
        NSMutableArray *inherited = [NSMutableArray array];
        for (id raw in list(spec[@"keyframes"])) {
            if (!patch[str(dict(raw)[@"property"])]) [inherited addObject:raw];
        }
        copy[@"keyframes"] = inherited;
    }
    return copy;
}

static NSDictionary *atTime(NSDictionary *spec, double ms) {
    NSArray *keys = list(spec[@"keyframes"]);
    NSDictionary *beat = dict(spec[@"beat"]);
    if (!keys.count && !beat) return spec;
    // Keyframes on different properties can be interleaved or unsorted. At an exact
    // key, use that value (including on a hold). Before and after the track, hold the end.
    NSMutableDictionary *before = [NSMutableDictionary dictionary], *after = [NSMutableDictionary dictionary];
    for (id raw in keys) {
        NSDictionary *k = dict(raw);
        NSString *p = str(k[@"property"]);
        if (!p.length || !numeric(k[@"time"]) || !numeric(k[@"value"])) continue;
        double t = [k[@"time"] doubleValue];
        if (t <= ms) {
            if (!before[p] || t >= [before[p][@"time"] doubleValue]) before[p] = k;
        } else if (!after[p] || t <= [after[p][@"time"] doubleValue]) after[p] = k;
    }
    NSMutableDictionary *d = [spec mutableCopy];
    for (NSString *p in after) d[p] = after[p][@"value"];
    for (NSString *p in before) {
        NSDictionary *a = before[p], *b = after[p];
        double value = [a[@"value"] doubleValue], t0 = [a[@"time"] doubleValue];
        if (b && ms > t0) {
            double t = (ms - t0) / ([b[@"time"] doubleValue] - t0);
            value += ([b[@"value"] doubleValue] - value) * ease(a, t);
        }
        d[p] = @(value);
    }
    double delta = ms - num(beat[@"offset"], 0), bpm = num(beat[@"bpm"], 0);
    if (bpm > 0 && delta >= 0) {
        NSString *p = str(beat[@"property"]);
        if (!p.length) p = @"scale";
        double base = [p isEqual:@"scale"] || [p isEqual:@"opacity"] ? 100 : 0;
        double phase = fmod(delta * bpm / 60000, 1);
        d[p] = @(num(d[p], base) + num(beat[@"amount"], 8) * exp(-7 * phase));
    }
    return d;
}

// ---- Artwork ------------------------------------------------------------------------------

// NSCache is thread-safe. Keep immutable artwork only, never a frame of the viewer or an edit
// list. Movement, rotation and effects can all be animated without laying out text again.
static NSCache *artCache(void) {
    static NSCache *cache;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        cache = [NSCache new];
        cache.countLimit = 160;
        cache.totalCostLimit = 96 * 1024 * 1024;
    });
    return cache;
}

static CGColorSpaceRef sRGB(void) {
    static CGColorSpaceRef space;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ space = CGColorSpaceCreateWithName(kCGColorSpaceSRGB); });
    return space;
}

static CGColorRef newColor(id value, NSString *fallback) CF_RETURNS_RETAINED {
    NSString *hex = str(value);
    if ([hex hasPrefix:@"#"]) hex = [hex substringFromIndex:1];
    unsigned long long n = 0;
    NSScanner *scanner = [NSScanner scannerWithString:hex];
    if (![scanner scanHexLongLong:&n] || !scanner.isAtEnd ||
        (hex.length != 3 && hex.length != 4 && hex.length != 6 && hex.length != 8)) {
        n = strtoull(fallback.UTF8String, NULL, 16);  // fallbacks always have eight digits
    } else if (hex.length <= 4) {
        if (hex.length == 3) n = (n << 4) | 15;
        n = ((n & 0xf000) << 12 | (n & 0xf00) << 8 | (n & 0xf0) << 4 | (n & 15)) * 17;
    } else if (hex.length == 6) n = (n << 8) | 255;
    CGFloat rgba[] = { (n >> 24 & 255) / 255., (n >> 16 & 255) / 255., (n >> 8 & 255) / 255., (n & 255) / 255. };
    return CGColorCreate(sRGB(), rgba);
}

static CIImage *solid(CGSize size, id value, NSString *fallback) {
    CGColorRef color = newColor(value, fallback);
    CIColor *c = [CIColor colorWithCGColor:color];
    CGColorRelease(color);
    return [[CIImage imageWithColor:c] imageByCroppingToRect:bounds(size)];
}

static void roundRect(CGContextRef ctx, CGRect rect, CGFloat radius) {
    CGFloat r = limit(radius, 0, MIN(rect.size.width, rect.size.height) * .5);
    CGPathRef path = CGPathCreateWithRoundedRect(rect, r, r, NULL);
    CGContextAddPath(ctx, path);
    CGPathRelease(path);
}

static NSFont *fontFor(NSDictionary *d, CGFloat size) {
    NSString *name = str(d[@"font"]);
    double weight = limit(num(d[@"weight"], 700), 100, 900);
    const CGFloat weights[] = { NSFontWeightUltraLight, NSFontWeightThin, NSFontWeightLight,
        NSFontWeightRegular, NSFontWeightMedium, NSFontWeightSemibold, NSFontWeightBold,
        NSFontWeightHeavy, NSFontWeightBlack };
    CGFloat trait = weights[(int)round(weight / 100) - 1];
    if (name.length) {
        NSFontDescriptor *descriptor = [NSFontDescriptor fontDescriptorWithFontAttributes:@{
            NSFontFamilyAttribute: name, NSFontTraitsAttribute: @{ NSFontWeightTrait: @(trait) }
        }];
        NSFont *family = [NSFont fontWithDescriptor:descriptor size:size];
        if (family && [family.familyName caseInsensitiveCompare:name] == NSOrderedSame) return family;
        NSFont *named = [NSFont fontWithName:name size:size];
        if (named) return named;
    }
    return [NSFont systemFontOfSize:size weight:trait];
}

static void drawText(CGContextRef ctx, CGSize size, NSDictionary *d, double canvasHeight) {
    BOOL panel = ![d[@"type"] isEqual:@"text"];
    double side = MIN(size.width, size.height);
    if (panel || str(d[@"background"]).length) {
        CGColorRef bg = newColor(d[@"background"], panel ? @"151518e6" : @"00000000");
        CGContextSetFillColorWithColor(ctx, bg);
        CGColorRelease(bg);
        roundRect(ctx, bounds(size), side * percent(d[@"radius"], 10));
        CGContextFillPath(ctx);
    }
    NSString *text = str(d[@"text"]);
    if (!text.length || num(d[@"reveal"], 100) <= 0) return;
    double inset = side * limit(percent(d[@"padding"], 8), 0, .49);
    CGRect box = CGRectInset(bounds(size), inset, inset);
    double pointSize = limit(canvasHeight * percent(d[@"fontSize"], 6), 1, 8192);
    NSString *align = str(d[@"align"]);
    CTTextAlignment alignment = [align isEqual:@"left"] ? kCTTextAlignmentLeft :
        [align isEqual:@"right"] ? kCTTextAlignmentRight : kCTTextAlignmentCenter;
    CTParagraphStyleSetting option = { kCTParagraphStyleSpecifierAlignment, sizeof(alignment), &alignment };
    CTParagraphStyleRef style = CTParagraphStyleCreate(&option, 1);
    CGColorRef fg = newColor(d[@"color"], @"ffffffff");
    NSMutableAttributedString *rich = [[NSMutableAttributedString alloc] initWithString:text attributes:@{
        (id)kCTParagraphStyleAttributeName: (__bridge id)style, (id)kCTForegroundColorAttributeName: (__bridge id)fg }];
    CFRelease(style);
    CGColorRelease(fg);
    NSInteger word = floor(limit(num(d[@"activeWord"], -1), -1, text.length) + .5);
    NSRange whole = NSMakeRange(0, text.length);
    if (word >= 0) {
        // WebVTT imports track whitespace-delimited words, including their punctuation.
        static NSRegularExpression *words;
        static dispatch_once_t once;
        dispatch_once(&once, ^{
            words = [NSRegularExpression regularExpressionWithPattern:@"\\S+" options:0 error:nil];
        });
        __block NSInteger index = 0;
        [words enumerateMatchesInString:text options:0 range:whole
            usingBlock:^(NSTextCheckingResult *match, NSMatchingFlags flags __unused, BOOL *stop) {
                if (index++ != word) return;
                CGColorRef highlight = newColor(d[@"highlight"], @"ff2e4cff");
                [rich addAttribute:(id)kCTForegroundColorAttributeName value:(__bridge id)highlight range:match.range];
                CGColorRelease(highlight);
                *stop = YES;
            }];
    }
    // Hide complete graphemes, keeping the full string in the layout to avoid rewrapping on reveal.
    double reveal = limit(percent(d[@"reveal"], 100), 0, 1);
    if (reveal < 1) {
        __block NSUInteger visible = 0;
        NSRange target = NSMakeRange(0, (NSUInteger)round(reveal * text.length));
        [text enumerateSubstringsInRange:whole options:NSStringEnumerationByComposedCharacterSequences | NSStringEnumerationSubstringNotRequired
            usingBlock:^(NSString *s __unused, NSRange range, NSRange enclosing __unused, BOOL *stop) {
                if (NSMaxRange(range) > target.length) *stop = YES;
                else visible = NSMaxRange(range);
            }];
        CGColorRef clear = CGColorGetConstantColor(kCGColorClear);
        [rich addAttribute:(id)kCTForegroundColorAttributeName value:(__bridge id)clear range:NSMakeRange(visible, text.length - visible)];
    }
    // Fit to the layer box, preserving the requested size when the text fits at that size.
    CTFramesetterRef setter = NULL;
    CGSize used = CGSizeZero;
    for (int pass = 0; pass < 10; pass++) {
        if (setter) CFRelease(setter);
        [rich addAttribute:(id)kCTFontAttributeName value:fontFor(d, pointSize) range:whole];
        [rich addAttribute:(id)kCTKernAttributeName value:@(pointSize * percent(d[@"tracking"], 0)) range:whole];
        setter = CTFramesetterCreateWithAttributedString((__bridge CFAttributedStringRef)rich);
        used = CTFramesetterSuggestFrameSizeWithConstraints(setter, CFRangeMake(0, 0), NULL,
            CGSizeMake(box.size.width, CGFLOAT_MAX), NULL);
        if ((used.height <= box.size.height && used.width <= box.size.width) || pointSize <= 1) break;
        pointSize = MAX(1, pointSize * limit(sqrt(box.size.height / MAX(used.height, 1)), .1, .94));
    }
    double height = MIN(ceil(used.height) + 1, box.size.height);
    CGRect layout = CGRectMake(box.origin.x, CGRectGetMidY(box) - height / 2, box.size.width, height);
    CGPathRef path = CGPathCreateWithRect(layout, NULL);
    CTFrameRef frame = CTFramesetterCreateFrame(setter, CFRangeMake(0, 0), path, NULL);
    CGContextSetTextMatrix(ctx, CGAffineTransformIdentity);
    CTFrameDraw(frame, ctx);
    CFRelease(frame);
    CGPathRelease(path);
    CFRelease(setter);
}

// Polyline progress is measured in distance so unevenly spaced vertices draw at a steady speed.
static void drawPath(CGContextRef ctx, CGRect box, NSArray *raw, double trim, BOOL closed) {
    NSUInteger n = MIN(raw.count, 8192u);
    if (n < 2 || trim <= 0) return;
    CGPoint *points = calloc(n + 1, sizeof(CGPoint));
    if (!points) return;
    double total = 0;
    for (NSUInteger i = 0; i < n; i++) {
        NSArray *pair = list(raw[i]);
        if (pair.count < 2) { free(points); return; }
        points[i] = CGPointMake(box.origin.x + percent(pair[0], 0) * box.size.width,
                                CGRectGetMaxY(box) - percent(pair[1], 0) * box.size.height);
    }
    if (closed) { points[n] = points[0]; n++; }
    for (NSUInteger i = 1; i < n; i++)
        total += hypot(points[i].x - points[i-1].x, points[i].y - points[i-1].y);
    double left = total * trim;
    CGContextMoveToPoint(ctx, points[0].x, points[0].y);
    for (NSUInteger i = 1; i < n && left > 0; i++) {
        double dx = points[i].x - points[i-1].x, dy = points[i].y - points[i-1].y;
        double length = hypot(dx, dy);
        if (length < .0001) continue;
        double f = MIN(left / length, 1);
        CGContextAddLineToPoint(ctx, points[i-1].x + f * dx, points[i-1].y + f * dy);
        left -= length;
    }
    if (closed && trim == 1) CGContextClosePath(ctx);
    free(points);
}

static void drawShape(CGContextRef ctx, CGSize size, NSDictionary *d) {
    NSString *shape = str(d[@"shape"]);
    BOOL cursor = [d[@"type"] isEqual:@"cursor"], arrow = [shape isEqual:@"arrow"];
    BOOL line = [shape isEqual:@"line"] || arrow, path = [shape isEqual:@"path"];
    BOOL open = line || (path && !num(d[@"closed"], 0));
    double trim = limit(percent(d[@"trim"], 100), 0, 1);
    if (trim <= 0) return;
    double side = MIN(size.width, size.height);
    double width = side * limit(percent(d[@"strokeWidth"], open ? 5 : cursor ? 4 : 0), 0, .95);
    CGColorRef fill = newColor(d[@"color"], @"ffffffff");
    CGColorRef edge = newColor(d[@"stroke"], @"161619ff");
    // Filled artwork is revealed across its box. Hollow ellipses and paths trace
    // their perimeter. Open strokes always draw in the order of the supplied points.
    if (!open && trim < 1 && (CGColorGetAlpha(fill) > 0 || (!path && ![shape isEqual:@"ellipse"]))) {
        CGContextClipToRect(ctx, CGRectMake(0, 0, size.width * trim, size.height));
        trim = 1;
    }
    CGContextSetFillColorWithColor(ctx, fill);
    CGContextSetStrokeColorWithColor(ctx, open && !str(d[@"stroke"]).length ? fill : edge);
    CGColorRelease(fill);
    CGColorRelease(edge);
    CGContextSetLineWidth(ctx, width);
    CGContextSetLineJoin(ctx, kCGLineJoinRound);
    CGContextSetLineCap(ctx, kCGLineCapRound);
    CGRect box = CGRectInset(bounds(size), width / 2, width / 2);
    if (cursor) {
        drawPath(ctx, box, @[@[@0,@0],@[@3,@79],@[@25,@61],@[@45,@99],@[@62,@91],@[@43,@55],@[@78,@53]], 1, YES);
    } else if ([shape isEqual:@"ellipse"]) {
        if (trim < 1) {
            CGContextSaveGState(ctx);
            CGContextTranslateCTM(ctx, CGRectGetMidX(box), CGRectGetMidY(box));
            CGContextScaleCTM(ctx, box.size.width / 2, box.size.height / 2);
            CGContextAddArc(ctx, 0, 0, 1, M_PI_2, M_PI_2 - 2 * M_PI * trim, true);
            CGContextRestoreGState(ctx);
            open = YES;
        } else CGContextAddEllipseInRect(ctx, box);
    } else if ([shape isEqual:@"star"]) {
        for (int i = 0; i < 10; i++) {
            double a = i * M_PI / 5, r = i % 2 ? .21 : .5;
            double x = CGRectGetMidX(box) + sin(a) * box.size.width * r;
            double y = CGRectGetMidY(box) + cos(a) * box.size.height * r;
            if (i == 0) CGContextMoveToPoint(ctx, x, y);
            else CGContextAddLineToPoint(ctx, x, y);
        }
        CGContextClosePath(ctx);
    } else if (path) {
        drawPath(ctx, box, list(d[@"points"]), trim, !open);
        if (trim < 1) open = YES;
    } else if (line) {
        double x = box.origin.x + trim * box.size.width, y = CGRectGetMidY(box);
        CGContextMoveToPoint(ctx, box.origin.x, y);
        CGContextAddLineToPoint(ctx, x, y);
        if (arrow && trim > 0) {
            double r = MIN(side * .4, (x - box.origin.x) / 2);
            CGContextMoveToPoint(ctx, x - r, y + r);
            CGContextAddLineToPoint(ctx, x, y);
            CGContextAddLineToPoint(ctx, x - r, y - r);
        }
    } else {
        roundRect(ctx, box, side * percent(d[@"radius"], 0));
    }
    if (open && width == 0) return;
    CGContextDrawPath(ctx, open ? kCGPathStroke : width > 0 ? kCGPathFillStroke : kCGPathFill);
}

static CIImage *artwork(NSDictionary *d, CGSize size, double canvasHeight, double ms) {
    // A malformed or extremely large layer must not allocate an unbounded bitmap.
    // Supersample small vector artwork so rotated strokes and title push-ins stay sharp.
    double requested = size.width * size.height <= 1048576 ? 2 : 1;
    double factor = MIN(requested, MIN(8192 / MAX(size.width, size.height), sqrt(16777216 / (size.width * size.height))));
    size_t w = MAX(1, ceil(size.width * factor)), h = MAX(1, ceil(size.height * factor));
    NSMutableDictionary *style = [NSMutableDictionary dictionary];
    for (NSString *key in @[@"type", @"shape", @"color", @"stroke", @"strokeWidth", @"radius",
        @"points", @"closed", @"trim", @"background", @"text", @"font", @"fontSize", @"weight",
        @"align", @"padding", @"tracking", @"activeWord", @"highlight", @"reveal"]) {
        if (d[key]) style[key] = d[key];
    }
    NSArray *times = list(d[@"wordTimes"]);
    if (times.count && !numeric(d[@"activeWord"])) {
        NSInteger active = -1;
        for (NSUInteger i = 0; i < times.count; i++) if (num(times[i], INFINITY) <= ms) active = i;
        style[@"activeWord"] = @(active);
    }
    NSArray *key = @[@"art", @(size.width), @(size.height), @(canvasHeight), style];
    CIImage *old = [artCache() objectForKey:key];
    if (old) return old;
    CGContextRef ctx = CGBitmapContextCreate(NULL, w, h, 8, 0, sRGB(), (CGBitmapInfo)kCGImageAlphaPremultipliedLast);
    if (!ctx) return nil;
    CGContextScaleCTM(ctx, w / size.width, h / size.height);
    if ([d[@"type"] isEqual:@"shape"] || [d[@"type"] isEqual:@"cursor"]) drawShape(ctx, size, style);
    else drawText(ctx, size, style, canvasHeight);
    CGImageRef bitmap = CGBitmapContextCreateImage(ctx);
    CGContextRelease(ctx);
    if (!bitmap) return nil;
    CIImage *image = [CIImage imageWithCGImage:bitmap];
    CGImageRelease(bitmap);
    if (w != size.width || h != size.height)
        image = [image imageByApplyingTransform:CGAffineTransformMakeScale(size.width / w, size.height / h)];
    [artCache() setObject:image forKey:key cost:w * h * 4];
    return image;
}

static CIImage *localImage(NSString *path, CGSize size) {
    if (!path.absolutePath) return nil;
    NSDictionary *attrs = [NSFileManager.defaultManager attributesOfItemAtPath:path error:nil];
    if (![attrs.fileType isEqual:NSFileTypeRegular]) return nil;
    BOOL vector = [path.pathExtension.lowercaseString isEqual:@"svg"];
    NSArray *key = @[@"file", path, attrs.fileModificationDate ?: @0, @(attrs.fileSize),
                     @(vector ? size.width : 0), @(vector ? size.height : 0)];
    CIImage *image = [artCache() objectForKey:key];
    if (image) return image;
    NSURL *url = [NSURL fileURLWithPath:path];
    if (vector) {
        NSImage *svg = [[NSImage alloc] initWithContentsOfURL:url];
        if (svg.size.width <= 0 || svg.size.height <= 0) return nil;
        double scale = MIN(4096 / MAX(svg.size.width, svg.size.height),
                           MAX(size.width / svg.size.width, size.height / svg.size.height));
        CGRect proposed = CGRectMake(0, 0, ceil(svg.size.width * scale), ceil(svg.size.height * scale));
        CGImageRef bitmap = [svg CGImageForProposedRect:&proposed context:nil hints:nil];
        if (bitmap) image = [CIImage imageWithCGImage:bitmap];
    } else {
        image = [CIImage imageWithContentsOfURL:url options:@{ kCIImageApplyOrientationProperty:@YES }];
    }
    if (!image || CGRectIsEmpty(image.extent) || CGRectIsInfinite(image.extent)) return nil;
    if (image.extent.size.width * image.extent.size.height <= 24000000)
        [artCache() setObject:image forKey:key cost:image.extent.size.width * image.extent.size.height * 4];
    return image;
}

// ---- Compositing --------------------------------------------------------------------------

static CIImage *opacity(CIImage *image, double value) {
    if (value >= 1) return image;
    return [image imageByApplyingFilter:@"CIColorMatrix" withInputParameters:@{
        @"inputAVector": [CIVector vectorWithX:0 Y:0 Z:0 W:MAX(0, value)] }];
}

static CIImage *cropped(CIImage *image, NSDictionary *d) {
    if (!image) return nil;
    CGRect r = image.extent;
    double left = limit(percent(d[@"cropLeft"], 0), 0, 1), right = limit(percent(d[@"cropRight"], 0), 0, 1);
    double top = limit(percent(d[@"cropTop"], 0), 0, 1), bottom = limit(percent(d[@"cropBottom"], 0), 0, 1);
    if (left + right >= 1 || top + bottom >= 1) return nil;
    if (left + right + top + bottom == 0) return image;
    return [image imageByCroppingToRect:CGRectMake(r.origin.x + left * r.size.width, r.origin.y + bottom * r.size.height,
        (1 - left - right) * r.size.width, (1 - top - bottom) * r.size.height)];
}

static CIImage *place(CIImage *image, CGRect source, CGSize canvas, NSDictionary *d, NSString *fit) {
    double sx = 1, sy = 1;
    if (fit) {
        sx = canvas.width / source.size.width;
        sy = canvas.height / source.size.height;
        if (![fit isEqual:@"stretch"]) sx = sy = [fit isEqual:@"fit"] ? MIN(sx, sy) : MAX(sx, sy);
    }
    double zoom = limit(percent(d[@"scale"], 100), 0, 100);
    if (zoom < .0001) return empty(canvas);
    // JSON coordinates run from top to bottom, Core Image from bottom to top.
    CGAffineTransform t = CGAffineTransformMakeTranslation(percent(d[@"x"], 50) * canvas.width,
        (1 - percent(d[@"y"], 50)) * canvas.height);
    t = CGAffineTransformRotate(t, -num(d[@"rotation"], 0) * (M_PI / 180));
    t = CGAffineTransformScale(t, sx * zoom, sy * zoom);
    t = CGAffineTransformTranslate(t, -source.origin.x - percent(d[@"anchorX"], 50) * source.size.width,
        -source.origin.y - (1 - percent(d[@"anchorY"], 50)) * source.size.height);
    return [image imageByApplyingTransform:t highQualityDownsample:YES];
}

static CIImage *masked(CIImage *image, CIImage *outside, CGRect box, NSDictionary *d) {
    NSString *kind = str(d[@"mask"]);
    BOOL ellipse = [kind isEqual:@"ellipse"];
    if (!ellipse && ![kind isEqual:@"rect"]) return image;
    BOOL invert = num(d[@"maskInvert"], 0);
    double w = limit(percent(d[@"maskWidth"], 100), 0, 10) * box.size.width;
    double h = limit(percent(d[@"maskHeight"], 100), 0, 10) * box.size.height;
    if (w < .01 || h < .01) return invert ? image : outside;
    double x = box.origin.x + percent(d[@"maskX"], 50) * box.size.width - w / 2;
    double y = box.origin.y + (1 - percent(d[@"maskY"], 50)) * box.size.height - h / 2;
    double mw = ellipse ? MAX(w, h) : w, mh = ellipse ? mw : h;
    double r = ellipse ? mw / 2 : MIN(w, h) * limit(percent(d[@"maskRadius"], 0), 0, .5);
    CIImage *mask = [CIFilter filterWithName:@"CIRoundedRectangleGenerator" withInputParameters:@{
        kCIInputExtentKey:[CIVector vectorWithX:0 Y:0 Z:mw W:mh], kCIInputRadiusKey:@(r), kCIInputColorKey:CIColor.whiteColor
    }].outputImage;
    mask = [mask imageByApplyingTransform:CGAffineTransformMake(w / mw, 0, 0, h / mh, x, y)];
    double sigma = limit(num(d[@"maskFeather"], 0) * box.size.height / 1000, 0, 300);
    if (sigma > 0) mask = [mask imageByApplyingGaussianBlurWithSigma:sigma];
    return [[(invert ? outside : image) imageByApplyingFilter:@"CIBlendWithAlphaMask" withInputParameters:@{
        kCIInputMaskImageKey:mask, kCIInputBackgroundImageKey:(invert ? image : outside)
    }] imageByCroppingToRect:box];
}

// Multiplicative, monochrome film grain keeps the alpha channel and HDR headroom. A fixed
// random field translated at 24 Hz gives repeatable frames when scrubbing or exporting.
static CIImage *filmGrain(CIImage *image, double amount, double ms) {
    static CIImage *field;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        const int side = 1024;
        NSMutableData *data = [NSMutableData dataWithLength:side * side];
        uint8_t *pixels = data.mutableBytes;
        uint32_t state = 0x6d7137;
        for (int i = 0; i < side * side; i++) {
            state ^= state << 13; state ^= state >> 17; state ^= state << 5;
            pixels[i] = state >> 24;
        }
        field = [CIImage imageWithBitmapData:data bytesPerRow:side size:CGSizeMake(side, side)
                                     format:kCIFormatL8 colorSpace:nil];
    });
    CIImage *noise = [field imageByApplyingFilter:@"CIAffineTile"];
    double tick = floor(ms * .024);
    noise = [noise imageByApplyingTransform:CGAffineTransformMakeTranslation(fmod(tick * 571, 4096), fmod(tick * 631, 4096))];
    CIVector *rgb = [CIVector vectorWithX:amount Y:0 Z:0 W:0];
    double bias = 1 - amount / 2;
    noise = [noise imageByApplyingFilter:@"CIColorMatrix" withInputParameters:@{
        @"inputRVector":rgb, @"inputGVector":rgb, @"inputBVector":rgb,
        @"inputBiasVector":[CIVector vectorWithX:bias Y:bias Z:bias W:1],
        @"inputAVector":[CIVector vectorWithX:0 Y:0 Z:0 W:0] }];
    return [image imageByApplyingFilter:@"CIMultiplyCompositing" withInputParameters:@{
        kCIInputBackgroundImageKey:[noise imageByCroppingToRect:image.extent] }];
}

static CIImage *effects(CIImage *image, NSDictionary *d, double height, BOOL clamp, double ms) {
    CGRect box = image.extent;
    double exposure = limit(num(d[@"exposure"], 0), -10, 10);
    if (exposure) image = [image imageByApplyingFilter:@"CIExposureAdjust" withInputParameters:@{ kCIInputEVKey:@(exposure) }];
    double brightness = limit(percent(d[@"brightness"], 0), -1, 1);
    double saturation = limit(percent(d[@"saturation"], 100), 0, 4);
    double contrast = limit(percent(d[@"contrast"], 100), 0, 4);
    if (brightness != 0 || saturation != 1 || contrast != 1) {
        image = [image imageByApplyingFilter:@"CIColorControls" withInputParameters:@{
            kCIInputBrightnessKey:@(brightness), kCIInputSaturationKey:@(saturation), kCIInputContrastKey:@(contrast)
        }];
    }
    double sigma = limit(num(d[@"blur"], 0) * height / 1000, 0, 300);
    double glow = limit(percent(d[@"glow"], 0), 0, 1);
    if (sigma > 0 || glow > 0) {
        if (clamp) image = [image imageByClampingToExtent];
        if (sigma > 0) image = [image imageByApplyingGaussianBlurWithSigma:sigma];
        if (glow > 0) image = [image imageByApplyingFilter:@"CIBloom" withInputParameters:@{
            kCIInputIntensityKey:@(glow), kCIInputRadiusKey:@(height * .02) }];
        if (clamp) image = [image imageByCroppingToRect:box];
    }
    double vignette = limit(percent(d[@"vignette"], 0), 0, 1);
    if (vignette > 0) image = [image imageByApplyingFilter:@"CIVignette" withInputParameters:@{
        kCIInputIntensityKey:@(vignette * 2), kCIInputRadiusKey:@1 }];
    double grain = limit(percent(d[@"grain"], 0), 0, 1);
    if (grain > 0) image = filmGrain(image, grain * .5, ms);
    return image;
}

static CIImage *over(CIImage *image, CIImage *under, NSDictionary *d) {
    NSString *mode = str(d[@"blend"]);
    if (mode.length) {
        NSString *filter = @{ @"screen":@"CIScreenBlendMode", @"multiply":@"CIMultiplyBlendMode",
            @"overlay":@"CIOverlayBlendMode", @"add":@"CIAdditionCompositing", @"difference":@"CIDifferenceBlendMode" }[mode];
        if (filter) return [image imageByApplyingFilter:filter withInputParameters:@{ kCIInputBackgroundImageKey:under }];
    }
    return [image imageByCompositingOverImage:under];
}

// A camera transforms the composite below it. Both camera and shot share the same crop, mask
// and placement math. Keep their original source extents separate from the filter graph's extent.
static CIImage *frame(CIImage *source, CGSize canvas, NSDictionary *d, double ms) {
    CIImage *image = cropped(source, d);
    if (!image || CGRectIsEmpty(image.extent) || CGRectIsInfinite(image.extent)) return empty(canvas);
    CGRect box = image.extent;
    image = masked(image, [CIImage.clearImage imageByCroppingToRect:box], box, d);
    image = place(image, box, canvas, d, str(d[@"fit"]));
    image = effects(image, d, canvas.height, !str(d[@"mask"]).length && CGRectContainsRect(image.extent, bounds(canvas)), ms);
    return [opacity(image, percent(d[@"opacity"], 100)) imageByCroppingToRect:bounds(canvas)];
}

static CIImage *stack(CIImage *scene, CGSize canvas, CGSize root, NSArray *layers, double clock, int depth) {
    if (depth >= 12) return scene;
    for (id raw in layers) {
        @autoreleasepool {
            NSDictionary *spec = forAspect(dict(raw), root);
            double ms = clock - num(spec[@"start_ms"], 0), duration = num(spec[@"duration_ms"], 0);
            if (!spec || num(spec[@"hidden"], 0) || ms < 0 || (duration > 0 && ms >= duration)) continue;
            NSDictionary *d = atTime(spec, ms);
            NSString *type = str(d[@"type"]);
            double alpha = limit(percent(d[@"opacity"], 100), 0, 1);
            if ([type isEqual:@"camera"]) {
                scene = [frame(scene, canvas, d, ms) imageByCompositingOverImage:empty(canvas)];
                continue;
            }
            if (alpha == 0) continue;
            if ([type isEqual:@"adjustment"] || [type isEqual:@"mask"]) {
                CIImage *result;
                if ([type isEqual:@"mask"]) result = masked(scene, empty(canvas), bounds(canvas), d);
                else result = masked(effects(scene, d, canvas.height, YES, ms), scene, bounds(canvas), d);
                if (alpha < 1) result = [scene imageByApplyingFilter:@"CIDissolveTransition" withInputParameters:@{
                    kCIInputTargetImageKey:result, kCIInputTimeKey:@(alpha) }];
                scene = [result imageByCroppingToRect:bounds(canvas)];
                continue;
            }
            BOOL group = [type isEqual:@"group"], cursor = [type isEqual:@"cursor"];
            BOOL text = [type isEqual:@"text"] || [type isEqual:@"caption"] || [type isEqual:@"callout"];
            double w = percent(d[@"width"], group ? 100 : text ? 60 : cursor ? 5 : 25) * canvas.width;
            double h = percent(d[@"height"], group ? 100 : text ? 16 : cursor ? 8 : 20) * canvas.height;
            CGSize size = CGSizeMake(MIN(16384, w), MIN(16384, h));
            if (size.width < .1 || size.height < .1) continue;
            CIImage *image;
            if (group) {
                image = stack(empty(size), size, root, list(d[@"layers"]), ms, depth + 1);
            } else if ([type isEqual:@"image"] || [type isEqual:@"video"]) {
                // Who calls this decodes the films and puts their pictures in (see CrimsonFrames).
                id film = d[@"picture"];
                image = [type isEqual:@"image"] ? localImage(str(d[@"path"]), size) : [film isKindOfClass:CIImage.class] ? film : nil;
                image = cropped(image, d);
                if (!image || CGRectIsEmpty(image.extent)) continue;
                NSString *fit = str(d[@"fit"]);
                image = place(image, image.extent, size, nil, fit.length ? fit : @"fit");
                image = [image imageByCroppingToRect:bounds(size)];
            } else if (text || cursor || [type isEqual:@"shape"]) {
                image = artwork(d, size, canvas.height, ms);
                if (!image) continue;
                double pulse = limit(percent(d[@"pulse"], 0), 0, 1);
                if (cursor && pulse > 0 && pulse < 1) {
                    double r = size.width * (.15 + pulse * .84);
                    CIImage *ring = artwork(@{@"type":@"shape", @"shape":@"ellipse", @"color":@"#00000000",
                        @"stroke":d[@"highlight"] ?: @"#ff2e4c", @"strokeWidth":@6}, CGSizeMake(2 * r, 2 * r), canvas.height, 0);
                    ring = [ring imageByApplyingTransform:CGAffineTransformMakeTranslation(-r, size.height - r)];
                    if (ring) image = [image imageByCompositingOverImage:opacity(ring, 1 - pulse)];
                }
            } else continue;
            image = masked(image, empty(size), bounds(size), d);
            image = place(image, bounds(size), canvas, d, nil);
            image = effects(image, d, canvas.height, NO, ms);
            scene = [over(opacity(image, alpha), scene, d) imageByCroppingToRect:bounds(canvas)];
        }
    }
    return scene;
}

CIImage *CrimsonComposite(CIImage *source, CGSize size, NSDictionary *motion, NSArray *layers,
                          double localMS, double globalMS, BOOL transparent) {
    if (!isfinite(size.width) || !isfinite(size.height) || size.width <= 0 || size.height <= 0) return CIImage.emptyImage;
    NSDictionary *d = atTime(forAspect(dict(motion), size), localMS);
    CIImage *back = transparent ? empty(size) : [CIImage.blackImage imageByCroppingToRect:bounds(size)];
    if (!transparent && str(d[@"background"]).length)
        back = [solid(size, d[@"background"], @"000000ff") imageByCompositingOverImage:back];
    CIImage *scene = back;
    if (source && !num(d[@"hidden"], 0)) scene = [frame(source, size, d, localMS) imageByCompositingOverImage:back];
    scene = stack(scene, size, size, list(layers), globalMS, 0);
    if (!transparent) scene = [scene imageByCompositingOverImage:back];
    return [scene imageByCroppingToRect:bounds(size)];
}
