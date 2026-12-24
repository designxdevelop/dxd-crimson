// Standalone native regression tests. Run ./tests/test_motion.sh on macOS. Uses synthetic
// linear-light source pixels, no desktop, captured media, network or project workspace.
#import "../native/crimson_motion.h"
#import "../native/crimson_render.h"
#import <assert.h>
#import <stdio.h>

uint64_t crimson_av_encode(const uint8_t *plan, size_t n, uint8_t *error, size_t cap);

typedef struct { float r, g, b, a; } Pixel;
static CIContext *context;
static CGColorSpaceRef linear;
static CGSize canvas = { 200, 100 };

static CIImage *source(CGSize size, float red, float green, float blue, float alpha) {
    CIColor *color = [CIColor colorWithRed:red green:green blue:blue alpha:alpha colorSpace:linear];
    return [[CIImage imageWithColor:color] imageByCroppingToRect:(CGRect){CGPointZero, size}];
}

static Pixel pixel(CIImage *image, int x, int y) {
    assert(CGRectEqualToRect(image.extent, (CGRect){CGPointZero, canvas}));
    Pixel p = {};
    [context render:image toBitmap:&p rowBytes:sizeof(p) bounds:CGRectMake(x, canvas.height - y - 1, 1, 1)
              format:kCIFormatRGBAf colorSpace:linear];
    return p;
}

#define near(a, b) do { \
    double got = (a), want = (b); \
    if (!(fabs(got - want) < .025)) { \
        fprintf(stderr, "line %d: expected %s ≈ %.3f, got %.3f\n", __LINE__, #a, want, got); \
        abort(); \
    } \
} while (0)

static CIImage *layers(NSArray *items, double ms) { return CrimsonComposite(nil, canvas, @{}, items, 0, ms, YES); }

static void testFraming(void) {
    CIImage *square = source(CGSizeMake(100, 100), 1, 0, 0, 1);
    CIImage *fill = CrimsonComposite(square, canvas, @{}, nil, 0, 0, NO);
    near(pixel(fill, 20, 30).r, 1);
    CIImage *fit = CrimsonComposite(square, canvas, @{@"fit":@"fit", @"background":@"#0f0"}, nil, 0, 0, NO);
    near(pixel(fit, 20, 30).g, 1);
    near(pixel(fit, 60, 30).r, 1);
    CIImage *anchor = CrimsonComposite(square, canvas, @{@"fit":@"fit", @"x":@10, @"y":@20,
        @"anchorX":@0, @"anchorY":@0, @"scale":@40, @"rotation":@90}, nil, 0, 0, YES);
    near(pixel(anchor, 10, 30).r, 1);
    near(pixel(anchor, 10, 15).a, 0);
    near(pixel(anchor, 30, 30).a, 0);
    CIImage *half = [source(CGSizeMake(50,100), 0, 1, 0, 1) imageByCompositingOverImage:square];
    CIImage *crop = CrimsonComposite(half, canvas, @{@"cropLeft":@50, @"fit":@"stretch"}, nil, 0, 0, YES);
    near(pixel(crop, 15, 40).r, 1);
    near(pixel(crop, 185, 80).r, 1);
    near(pixel(CrimsonComposite(half, canvas, @{@"cropLeft":@100}, nil, 0, 0, YES), 100, 50).a, 0);
}

static void testHDR(void) {
    CIImage *hdr = source(canvas, 4, .5, 1.5, 1);
    CIImage *frame = CrimsonComposite(hdr, canvas, @{}, nil, 0, 0, NO);
    near(pixel(frame, 100, 50).r, 4);
    near(pixel(frame, 100, 50).b, 1.5);
    CIImage *opaque = CrimsonComposite(hdr, canvas, @{@"opacity":@50}, nil, 0, 0, NO);
    near(pixel(opaque, 100, 50).r, 2);
    near(pixel(opaque, 100, 50).a, 1);
    CIImage *transparent = CrimsonComposite(hdr, canvas, @{@"opacity":@50}, nil, 0, 0, YES);
    near(pixel(transparent, 100, 50).a, .5);
    near(pixel(transparent, 100, 50).r, 2);
    CIImage *text = CrimsonComposite(hdr, canvas, @{}, @[@{@"type":@"shape", @"color":@"#0f0", @"opacity":@50}], 0, 0, NO);
    near(pixel(text, 100, 50).r, 2);
    near(pixel(text, 100, 50).g, .75);
    near(pixel(text, 10, 5).r, 4);
}

static void testTiming(void) {
    NSDictionary *block = @{@"type":@"shape", @"width":@10, @"height":@10, @"start_ms":@200, @"duration_ms":@2000,
        @"keyframes":@[@{@"property":@"x", @"time":@1000, @"value":@75},
                       @{@"property":@"opacity", @"time":@0, @"value":@100, @"easing":@"hold"},
                       @{@"property":@"x", @"time":@0, @"value":@25, @"easing":@"easeIn"},
                       @{@"property":@"opacity", @"time":@1000, @"value":@30}]};
    near(pixel(layers(@[block], 199), 50, 50).a, 0);
    near(pixel(layers(@[block], 200), 50, 50).a, 1);
    near(pixel(layers(@[block], 700), 75, 50).a, 1);
    near(pixel(layers(@[block], 1200), 150, 50).a, .3);
    near(pixel(layers(@[block], 2199), 150, 50).a, .3);
    near(pixel(layers(@[block], 2200), 150, 50).a, 0);
    NSDictionary *clip = @{@"keyframes":@[@{@"property":@"opacity", @"time":@0, @"value":@0,
        @"easing":@"bezier", @"curve":@[@0,@0,@1,@1]}, @{@"property":@"opacity", @"time":@100, @"value":@100}]};
    near(pixel(CrimsonComposite(source(canvas, 1, 0, 0, 1), canvas, clip, nil, 25, 70, YES), 80, 50).a, .25);
    NSDictionary *beat = @{@"type":@"shape", @"opacity":@50, @"beat":@{@"bpm":@120, @"property":@"opacity", @"amount":@50}};
    near(pixel(layers(@[beat], 500), 100, 50).a, 1);
    near(pixel(layers(@[beat], 495), 100, 50).a, .5);
}

static void testGroups(void) {
    NSDictionary *group = @{@"type":@"group", @"start_ms":@150, @"width":@50, @"height":@50, @"x":@25,
        @"layers":@[@{@"type":@"shape", @"start_ms":@50, @"color":@"#0000ff", @"x":@30,
            @"overrides":@{@"2:1":@{@"x":@70}}, @"keyframes":@[@{@"property":@"x", @"time":@0, @"value":@5}]}]};
    near(pixel(layers(@[group], 199), 70, 50).a, 0);
    near(pixel(layers(@[group], 200), 70, 50).b, 1);
    near(pixel(layers(@[group], 200), 30, 50).a, 0);
    NSArray *stack = @[group, @{@"type":@"camera", @"x":@75}, @{@"type":@"shape",@"x":@35,@"color":@"#ff0000"}];
    near(pixel(layers(stack, 200), 120, 50).b, 1);
    near(pixel(layers(stack, 200), 70, 50).r, 1);
}

static void testMask(void) {
    NSArray *masked = @[@{@"type":@"shape", @"color":@"#ffffff", @"mask":@"ellipse", @"width":@50, @"height":@60}];
    near(pixel(layers(masked, 0), 53, 24).a, 0);
    near(pixel(layers(masked, 0), 100, 50).a, 1);
    CIImage *under = source(canvas, 2, 0, 0, 1);
    NSArray *fx = @[@{@"type":@"adjustment", @"exposure":@-1, @"mask":@"rect", @"maskWidth":@40,
                      @"maskInvert":@YES, @"opacity":@50}];
    CIImage *adjusted = CrimsonComposite(under, canvas, @{}, fx, 0, 0, YES);
    near(pixel(adjusted, 100, 50).r, 2);
    near(pixel(adjusted, 20, 50).r, 1.5);
}

static void testPaths(void) {
    NSDictionary *line = @{@"type":@"shape", @"shape":@"path", @"points":@[@[@0,@50],@[@10,@50],@[@100,@50]],
        @"width":@80, @"height":@60, @"strokeWidth":@10, @"trim":@50};
    near(pixel(layers(@[line], 0), 78, 50).a, 1);
    near(pixel(layers(@[line], 0), 130, 50).a, 0);
    NSDictionary *polygon = @{@"type":@"shape", @"shape":@"path", @"closed":@YES, @"trim":@50,
        @"points":@[@[@0,@0],@[@0,@100],@[@100,@100],@[@100,@0]], @"color":@"#f00"};
    near(pixel(layers(@[polygon], 0), 90, 50).r, 1);
    near(pixel(layers(@[polygon], 0), 110, 50).a, 0);
    NSDictionary *cursor = @{@"type":@"cursor",@"width":@30,@"height":@75,@"anchorX":@0,@"anchorY":@0,
        @"x":@20,@"y":@10,@"pulse":@50};
    near(pixel(layers(@[cursor], 0), 52, 38).r, 1);
}

static void testText(void) {
    NSMutableDictionary *text = [@{@"type":@"text", @"text":@"Two-word caption", @"fontSize":@17,
        @"width":@98, @"height":@60, @"highlight":@"#00ff00", @"wordTimes":@[@0,@500],
        @"font":@"Helvetica Neue", @"weight":@700, @"color":@"#f00"} mutableCopy];
    Pixel *pixels = calloc((size_t)(canvas.width * canvas.height), sizeof(Pixel));
    assert(pixels);
    for (int i = 0; i < 3; i++) {
        if (i == 2) text[@"reveal"] = @0;
        [context render:layers(@[text], i * 500) toBitmap:pixels rowBytes:sizeof(Pixel) * canvas.width
            bounds:(CGRect){CGPointZero, canvas} format:kCIFormatRGBAf colorSpace:linear];
        int greenL = 0, greenR = 0, redL = 0, redR = 0;
        for (int y = 0; y < canvas.height; y++) {
            for (int x = 0; x < canvas.width; x++) {
                Pixel p = pixels[(int)(y * canvas.width + x)];
                if (p.g > .8) { if (x < canvas.width / 2) greenL++; else greenR++; }
                if (p.r > .8) { if (x < canvas.width / 2) redL++; else redR++; }
            }
        }
        if (i == 0) assert(greenL > 30 && redR > 30);
        if (i == 1) assert(redL > 30 && greenR > 30);
        if (i == 2) assert(redL + redR + greenL + greenR == 0);
    }
    free(pixels);
    // The box behind the words: all of the layer, or only what they need.
    NSMutableDictionary *caption = [@{@"type":@"caption", @"text":@"Hi", @"fontSize":@17, @"width":@98, @"height":@60,
        @"color":@"#fff", @"background":@"#00f"} mutableCopy];
    near(pixel(layers(@[caption], 0), 30, 50).b, 1);
    caption[@"hug"] = @YES;
    near(pixel(layers(@[caption], 0), 30, 50).a, 0);
    near(pixel(layers(@[caption], 0), 86, 50).b, 1);
}

static void testImages(NSString *directory) {
    NSURL *url = [NSURL fileURLWithPath:[directory stringByAppendingPathComponent:@"logo.png"]];
    NSError *err = nil;
    assert([context writePNGRepresentationOfImage:source(CGSizeMake(100, 100), 0, 0, 1, 1)
        toURL:url format:kCIFormatRGBA8 colorSpace:linear options:@{} error:&err]);
    NSDictionary *logo = @{@"type":@"image", @"path":url.path, @"width":@80, @"height":@60};
    near(pixel(layers(@[logo], 0), 100, 50).b, 1);
    near(pixel(layers(@[logo], 0), 30, 50).a, 0);
    NSString *file = [directory stringByAppendingPathComponent:@"shape.svg"];
    NSString *svg = @"<svg xmlns='http://www.w3.org/2000/svg' width='100' height='100'><circle cx='50' cy='50' r='49' fill='red'/></svg>";
    assert([svg writeToFile:file atomically:YES encoding:NSUTF8StringEncoding error:&err]);
    NSDictionary *vector = @{@"type":@"image", @"path":file, @"width":@80, @"height":@60};
    near(pixel(layers(@[vector], 0), 100, 50).r, 1);
    near(pixel(layers(@[vector], 0), 72, 22).a, 0);
}

static void testPreview(NSString *directory) {
    // A rendered photo has already been cropped to the project aspect ratio. Selecting
    // Fit must go back to the photo, including on the first unsaved edit in the panel.
    NSString *original = [directory stringByAppendingPathComponent:@"logo.png"];
    NSURL *render = [NSURL fileURLWithPath:[directory stringByAppendingPathComponent:@"cropped.png"]];
    NSError *err = nil;
    assert([context writePNGRepresentationOfImage:source(canvas, 1, 0, 0, 1)
        toURL:render format:kCIFormatRGBA8 colorSpace:linear options:@{} error:&err]);
    NSMutableDictionary *shot = [@{@"kind":@"media", @"video_path":render.path,
        @"image_path":original, @"duration_ms":@500, @"fps":@60} mutableCopy];
    NSDictionary *clip = CrimsonClip(shot);
    assert([clip[@"path"] isEqual:render.path] && [clip[@"fps"] isEqual:@60]);
    CrimsonFrames *reader = [CrimsonFrames new];
    NSDictionary *fit = @{@"fit":@"fit"};
    NSDictionary *preview = [reader preview:@{@"width":@200, @"height":@100, @"motion":fit} clip:clip];
    assert(!preview[@"error"] && ![preview[@"note"] length]);
    assert([preview[@"sourceWidth"] intValue] == 100 && [preview[@"sourceHeight"] intValue] == 100);
    assert([preview[@"dataURL"] hasPrefix:@"data:image/jpeg;base64,"]);
    shot[@"motion"] = fit;
    clip = CrimsonClip(shot);
    assert([clip[@"path"] isEqual:original]);
    CIImage *image = [reader picture:@[clip] at:0 layers:nil size:canvas local:0 global:0 hdr:NO alpha:YES graphicsOnly:NO];
    near(pixel(image, 20, 20).a, 0);
    near(pixel(image, 100, 50).b, 1);
    preview = [reader preview:@{@"width":@200, @"height":@100, @"motion":@{}} clip:clip];
    assert([preview[@"sourceWidth"] intValue] == 200);
    shot[@"headline"] = @"Important title";
    assert([CrimsonClip(shot)[@"path"] isEqual:render.path]);
    assert(([reader preview:@{@"width":@0, @"height":@100} clip:clip][@"error"]));
    assert(([reader preview:@{@"width":@2049, @"height":@100} clip:clip][@"error"]));
}

static NSString *export(NSString *path, NSArray<NSDictionary *> *clips, NSArray *layers, BOOL alpha) {
    int frames = 0;
    for (NSDictionary *clip in clips) frames += [clip[@"frames"] intValue];
    NSData *plan = [NSJSONSerialization dataWithJSONObject:@{@"fps":@30, @"num":@30, @"den":@1, @"frames":@(frames),
        @"width":@(canvas.width), @"height":@(canvas.height), @"path":path, @"clips":clips, @"layers":layers, @"live":@NO,
        @"delivery":@{@"codec":@"prores4444", @"color":@"sdr", @"alpha":@(alpha), @"graphics_only":@NO}} options:0 error:nil];
    uint8_t error[512] = {};
    if (crimson_av_encode(plan.bytes, plan.length, error, sizeof(error) - 1)) { fprintf(stderr, "export: %s\n", error); abort(); }
    return path;
}

static void testFade(NSString *directory) {
    NSDictionary *(^cut)(NSString *, int, int, int, NSDictionary *) = ^(NSString *path, int in, int frames, int fade, NSDictionary *motion) {
        return @{@"path":path, @"in_ms":@((in * 1000 + 29) / 30), @"frames":@(frames), @"len_ms":@(frames * 1000 / 30), @"fps":@30,
                 @"fade_ms":@(fade), @"motion":motion};
    };
    Pixel (^at)(NSArray *, int, int) = ^(NSArray *clips, int frame, int x) {
        static CrimsonFrames *reader; // One for all, so that every look also jumps, forward and back.
        if (!reader) reader = [CrimsonFrames new];
        int index = 0, start = 0;
        while (frame >= start + [clips[index][@"frames"] intValue]) start += [clips[index++][@"frames"] intValue];
        Pixel p = pixel([reader picture:clips at:index layers:nil size:canvas local:(frame - start) * 1000. / 30 global:0
                                    hdr:NO alpha:YES graphicsOnly:NO], x, 50);
        assert(!reader.error);
        return p;
    };
    NSMutableArray<NSString *> *stills = [NSMutableArray new];
    for (int i = 0; i < 3; i++) {
        [stills addObject:[directory stringByAppendingFormat:@"/color-%d.png", i]];
        assert([context writePNGRepresentationOfImage:source(canvas, i == 0, i == 1, i == 2, 1) toURL:[NSURL fileURLWithPath:stills[i]]
            format:kCIFormatRGBA8 colorSpace:linear options:@{} error:nil]);
    }
    NSString *red = stills[0], *green = stills[1], *blue = stills[2];

    // Red to blue in 15 frames, in linear light, below a white shape. The export and the viewer draw with the same call.
    NSDictionary *badge = @{@"type":@"shape", @"color":@"#ffffff", @"x":@10, @"width":@10, @"height":@100};
    NSString *file = export([directory stringByAppendingPathComponent:@"fade.mov"],
        @[cut(red, 0, 20, 500, @{}), cut(blue, 0, 30, 500, @{})], @[badge], NO);
    NSArray *video = @[cut(file, 0, 50, 0, @{})];
    for (int i = 0; i < 15; i++) {
        near(at(video, i, 100).r, (i + .5) / 15); // The first clip comes up from the background.
        near(at(video, 20 + i, 100).r, 1 - (i + .5) / 15);
        near(at(video, 20 + i, 100).b, (i + .5) / 15);
        near(at(video, 20 + i, 20).g, 1);
    }
    near(at(video, 19, 100).r, 1);
    near(at(video, 35, 100).b, 1);
    near(at(video, 35, 100).r, 0);

    // Footage goes on below the fade: ten frames of red, of which the cut ends, and then ten of green.
    NSString *footage = export([directory stringByAppendingPathComponent:@"footage.mov"], @[cut(red, 0, 10, 0, @{}), cut(green, 0, 10, 0, @{})], @[], NO);
    NSArray *edits = @[@[cut(footage, 0, 10, 0, @{}), cut(blue, 0, 30, 500, @{})],
        @[cut(footage, 10, 10, 0, @{}), cut(blue, 0, 30, 500, @{})], // Nothing left: the last frame holds.
        @[cut(footage, 0, 5, 0, @{@"speed":@200}), cut(blue, 0, 30, 500, @{})],
        @[cut(footage, 10, 10, 0, @{@"reverse":@YES}), cut(blue, 0, 30, 500, @{})]];
    for (NSUInteger i = 0; i < edits.count; i++) {
        int start = [edits[i][0][@"frames"] intValue];
        Pixel before = at(edits[i], start - 1, 100), first = at(edits[i], start, 100), middle = at(edits[i], start + 7, 100);
        near(i % 2 ? before.g : before.r, 1);
        near(i == 3 ? first.r : first.g, 1 - 1 / 30.);
        near(i == 3 ? middle.r : middle.g, .5);
        near(middle.b, .5);
    }

    // Three clips and two fades, with a clip that is half as large: what was clear stays clear.
    NSDictionary *small = @{@"scale":@50};
    file = export([directory stringByAppendingPathComponent:@"clear.mov"],
        @[cut(red, 0, 10, 0, small), cut(footage, 0, 20, 366, @{}), cut(blue, 0, 20, 366, small)], @[], YES);
    video = @[cut(file, 0, 50, 0, @{})];
    near(at(video, 5, 10).a, 0);
    near(at(video, 35, 10).a, .5);
    near(at(video, 35, 10).g, .5);
    near(at(video, 35, 100).a, 1);
    near(at(video, 35, 100).b, .5);
    near(at(video, 15, 10).a, .5);
    near(at(video, 45, 10).a, 0);
    near(at(video, 45, 100).b, 1);
}

static void testEffects(void) {
    CIImage *hdr = source(canvas, 2, .5, 1.5, .5);
    CIImage *a = CrimsonComposite(hdr, canvas, @{@"grain":@100}, nil, 0, 0, YES);
    CIImage *b = CrimsonComposite(hdr, canvas, @{@"grain":@100}, nil, 0, 0, YES);
    CIImage *c = CrimsonComposite(hdr, canvas, @{@"grain":@100}, nil, 500, 0, YES);
    near(pixel(a, 30, 35).a, .5);
    near(pixel(a, 30, 35).r, pixel(b, 30, 35).r);
    assert(fabs(pixel(a, 30, 35).r - pixel(c, 30, 35).r) > .001);
    assert(pixel(a, 30, 35).r > .73 && pixel(a, 30, 35).r < 1.27);
    CIImage *fx = CrimsonComposite(hdr, canvas, @{@"vignette":@50, @"contrast":@130,
        @"glow":@35, @"blur":@20, @"saturation":@75, @"brightness":@4}, nil, 0, 0, NO);
    Pixel p = pixel(fx, 100, 50);
    assert(isfinite(p.r) && p.r > .1 && p.a == 1);
}

static void testSizing(void) {
    CGSize original = canvas;
    canvas = CGSizeMake(3840, 2160);
    CIImage *input = source(CGSizeMake(640, 360), 4, 0, 0, 1);
    NSDictionary *badge = @{@"type":@"shape", @"color":@"#ffffff", @"x":@25, @"y":@20,
        @"width":@10, @"height":@10, @"overrides":@{@"9:16":@{@"x":@75}}};
    CIImage *wide = CrimsonComposite(input, canvas, @{}, @[badge], 0, 0, NO);
    near(pixel(wide, 960, 432).g, 1);
    near(pixel(wide, 1280, 432).r, 4);
    near(pixel(wide, 0, 0).r, 4);
    near(pixel(wide, 3839, 2159).r, 4);
    canvas = CGSizeMake(2160, 3840);
    CIImage *tall = CrimsonComposite(input, canvas, @{}, @[badge], 0, 0, NO);
    near(pixel(tall, 1620, 768).g, 1);
    near(pixel(tall, 540, 768).r, 4);
    canvas = original;
}

static double covered(CIImage *image, CGRect box, double *left, double *top) {
    // The alpha in a part of the canvas, and where its middle lies.
    static Pixel pixels[200 * 100];
    [context render:image toBitmap:pixels rowBytes:200 * sizeof(Pixel) bounds:(CGRect){CGPointZero, canvas} format:kCIFormatRGBAf colorSpace:linear];
    double sum = 0, x = 0, y = 0;
    for (int j = (int)CGRectGetMinY(box); j < CGRectGetMaxY(box); j++) for (int i = (int)CGRectGetMinX(box); i < CGRectGetMaxX(box); i++) {
        double a = pixels[j * 200 + i].a;
        sum += a; x += a * i; y += a * j;
    }
    if (left) *left = x / sum;
    if (top) *top = y / sum;
    return sum;
}
static const CGRect everywhere = { { 0, 0 }, { 200, 100 } };

static void testParents(void) {
    NSMutableDictionary *null = [@{@"id":@"n", @"type":@"null"} mutableCopy];
    NSDictionary *dot = @{@"id":@"d", @"parent":@"n", @"type":@"shape", @"width":@5, @"height":@10, @"x":@70, @"y":@50};
    near(pixel(layers(@[dot, null], 0), 140, 50).a, 1); // A parent at rest changes nothing.
    [null addEntriesFromDictionary:@{@"x":@30, @"rotation":@90, @"scale":@50, @"opacity":@0, @"hidden":@YES, @"duration_ms":@1}];
    near(pixel(layers(@[null, dot], 5), 60, 70).a, 1);  // 40 to the right of the middle: half as far, and down.
    near(pixel(layers(@[null, dot], 5), 60, 74).a, 0);
    near(pixel(layers(@[null, dot], 5), 140, 50).a, 0);
    NSDictionary *loose = @{@"id":@"n", @"type":@"null", @"parent":@"d", @"x":@10};
    near(pixel(layers(@[loose, dot], 0), 140, 50).a, 1); // A circle counts as no parent.
    NSArray *lens = @[@{@"type":@"shape", @"width":@10, @"height":@20}, @{@"id":@"n", @"type":@"null", @"x":@75}, @{@"type":@"camera", @"parent":@"n"}];
    near(pixel(layers(lens, 0), 150, 50).a, 1);
    near(pixel(layers(lens, 0), 100, 50).a, 0);
}

static void testMattes(void) {
    NSDictionary *key = @{@"id":@"k", @"type":@"shape", @"width":@50, @"height":@100, @"x":@25, @"color":@"#808080", @"hidden":@YES};
    CIImage *(^cut)(id, id) = ^(id mode, id layer) {
        return layers(@[key, @{@"type":@"shape", @"width":@100, @"height":@100, @"color":@"#f00", @"matte":@{@"layer":layer, @"mode":mode}}], 0);
    };
    near(pixel(cut(@"alpha", @"k"), 50, 50).a, 1);
    near(pixel(cut(@"alpha", @"k"), 50, 50).r, 1);
    near(pixel(cut(@"alpha", @"k"), 150, 50).a, 0);
    near(pixel(cut(@"alphaInverted", @"k"), 50, 50).a, 0);
    near(pixel(cut(@"alphaInverted", @"k"), 150, 50).a, 1);
    near(pixel(cut(@"luma", @"k"), 50, 50).a, .5);       // Half gray is half open, also in linear light.
    near(pixel(cut(@"luma", @"k"), 150, 50).a, 0);
    near(pixel(cut(@"lumaInverted", @"k"), 50, 50).a, .5);
    near(pixel(cut(@"lumaInverted", @"k"), 150, 50).a, 1);
    near(pixel(cut(@"alpha", @"gone"), 150, 50).a, 1);
    near(pixel(cut(@"upside down", @"k"), 150, 50).a, 1);
    near(pixel(layers(@[@{@"id":@"a", @"type":@"shape", @"matte":@{@"layer":@"b"}}, @{@"id":@"b", @"type":@"shape", @"matte":@{@"layer":@"a"}}], 0), 100, 50).a, 0);
    NSDictionary *look = @{@"type":@"adjustment", @"exposure":@-1, @"matte":@{@"layer":@"k"}};
    CIImage *under = CrimsonComposite(source(canvas, 1, 1, 1, 1), canvas, @{}, @[key, look], 0, 0, YES);
    near(pixel(under, 50, 50).r, .5);
    near(pixel(under, 150, 50).r, 1);
}

static void testBlur(void) {
    // 100 pixels a second, seen for half of a 200 ms frame: 10 pixels, 5 to each side of where it is.
    NSMutableDictionary *dot = [@{@"type":@"shape", @"width":@10, @"height":@20, @"keyframes":@[
        @{@"property":@"x", @"time":@0, @"value":@0}, @{@"property":@"x", @"time":@2000, @"value":@100}]} mutableCopy];
    CIImage *(^at)(double, BOOL) = ^(double ms, BOOL draft) { return CrimsonCompositeFrame(nil, canvas, @{}, @[dot], 0, ms, YES, 200, draft); };
    double sharp = covered(at(1000, NO), everywhere, NULL, NULL), x, y;
    near(pixel(at(1000, NO), 88, 50).a, 0);
    dot[@"motionBlur"] = @YES;
    for (int draft = 0; draft < 2; draft++) {
        double soft = covered(at(1000, draft), everywhere, &x, &y);
        assert(fabs(soft / sharp - 1) < .02 && fabs(x - 99.5) < .5); // The same light in the same place.
        double edge = pixel(at(1000, draft), 90, 50).a;
        assert(edge > .3 && edge < .7);
        near(pixel(at(1000, draft), 100, 50).a, 1);
    }
    near(pixel(at(5000, NO), 191, 50).a, 1); // At rest the edge is hard again.
    near(pixel(at(5000, NO), 188, 50).a, 0);
    dot[@"shutter"] = @0;
    near(pixel(at(1000, NO), 88, 50).a, 0);
    // A child takes the blur of its parent's move, and a clip that of its own, without losing light above white.
    NSDictionary *null = @{@"id":@"n", @"type":@"null", @"keyframes":dot[@"keyframes"]};
    CIImage *child = CrimsonCompositeFrame(nil, canvas, @{}, @[null, @{@"type":@"shape", @"width":@10, @"height":@20, @"parent":@"n", @"motionBlur":@YES}], 0, 1000, YES, 200, NO);
    double edge = pixel(child, 90, 50).a;
    assert(edge > .3 && edge < .7);
    CIImage *shot = CrimsonCompositeFrame(source(canvas, 4, 4, 4, 1), canvas, @{@"motionBlur":@YES, @"keyframes":dot[@"keyframes"]}, nil, 1000, 0, NO, 200, NO);
    near(pixel(shot, 100, 50).r, 4);
}

static void testAnimators(void) {
    NSMutableDictionary *text = [@{@"type":@"text", @"text":@"AVATAR To wrap", @"font":@"Helvetica Neue", @"fontSize":@30,
        @"width":@75, @"height":@90, @"padding":@0, @"color":@"#ffffff", @"duration_ms":@4000} mutableCopy];
    CIImage *(^at)(NSDictionary *, double) = ^(NSDictionary *animator, double ms) { text[@"animator"] = animator; return layers(@[text], ms); };
    double x, y, still = covered(at(nil, 2000), everywhere, &x, &y);
    // Every part drawn on its own at full strength is the still text: same kerning, same lines.
    for (NSString *by in @[@"character", @"word", @"line"]) {
        NSDictionary *hardly = @{@"by":by, @"in":@{@"duration":@4000, @"stagger":@0, @"y":@.001, @"easing":@"linear"}};
        double u, v, sum = covered(at(hardly, 1000), everywhere, &u, &v);
        assert(fabs(sum / still - 1) < .01 && fabs(u - x) < .25 && fabs(v - y) < .1); // Small still letters sit on quarter pixels.
        assert(covered(at(hardly, 4000), everywhere, NULL, NULL) == 0); // Over.
        assert(fabs(covered(at(@{@"by":by, @"in":@{}}, 3000), everywhere, NULL, NULL) - still) < .01);
    }
    // One letter after the other. Half way, the first half of the text is there.
    NSDictionary *type = @{@"by":@"character", @"in":@{@"duration":@0, @"stagger":@100, @"opacity":@0}};
    CIImage *half = at(type, 550);
    assert(covered(half, CGRectMake(0, 0, 200, 50), NULL, NULL) > 100 && covered(half, CGRectMake(0, 52, 200, 48), NULL, NULL) < 1);
    // From outside its own box, and cut off at the line with clip.
    NSMutableDictionary *rise = [@{@"y":@60, @"duration":@1000, @"stagger":@0, @"easing":@"linear"} mutableCopy];
    double low;
    covered(at(@{@"by":@"word", @"in":rise}, 1), everywhere, NULL, &low);
    assert(fabs(low - y - 18) < .5);
    rise[@"y"] = @130;
    assert(covered(at(@{@"by":@"word", @"clip":@YES, @"in":rise}, 1), everywhere, NULL, NULL) < still * .02);
    // Blur keeps the light, spreads it, and fades with the letters.
    CIImage *soft = at(@{@"by":@"character", @"in":@{@"blur":@30, @"duration":@1000, @"stagger":@0}}, 1);
    assert(fabs(covered(soft, everywhere, NULL, NULL) / still - 1) < .1); // Drawn at half the size, where letters are a little bolder.
    assert(pixel(soft, 100, 25).a < .8);
    // The end of a layer, and one that says nothing about its end.
    NSDictionary *out = @{@"out":@{@"opacity":@0, @"duration":@500, @"stagger":@0}};
    near(covered(at(out, 3000), everywhere, NULL, NULL) / still, 1);
    assert(covered(at(out, 3750), everywhere, NULL, NULL) < still * .55);
    text[@"duration_ms"] = @0;
    near(covered(at(out, 3750), everywhere, NULL, NULL) / still, 1);
    for (id bad in @[@"text", @{@"in":@"text"}, @{@"by":@4, @"in":@{@"duration":@"long", @"stagger":@-5, @"order":@9, @"scale":@-900}}]) pixel(at(bad, 50), 1, 1);
}

static void testConcurrentFrames(void) {
    // UI scrub requests and playback can ask for the same artwork at once.
    dispatch_apply(24, dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^(size_t i) {
        @autoreleasepool {
            NSDictionary *label = @{@"type":@"text", @"text":@"Hello, motion", @"weight":@600,
                @"width":@80, @"y":@80, @"fontSize":@9};
            CIImage *frame = CrimsonComposite(source(canvas, 1, 0, 0, 1), canvas, @{}, @[label], 0, i*10, NO);
            near(pixel(frame, 100, 10).r, 1);
        }
    });
}

static void testBadData(void) {
    NSArray *list = @[NSNull.null, @{}, @42, @{@"type":@"image", @"path":NSNull.null},
        @{@"type":@"group", @"layers":@"bad"},
        @{@"type":@"text", @"text":NSNull.null, @"width":@0},
        @{@"type":@"shape", @"shape":@"path", @"points":@[@1,@2], @"width":@(-10)},
        @{@"type":@"shape", @"hidden":@YES}, @{@"type":@"image", @"path":@"https://localhost/example.png"}];
    NSDictionary *motion = @{@"overrides":@{@"bad":@{@"x":@1}}, @"keyframes":@[NSNull.null, @{}, @3]};
    CIImage *scene = CrimsonComposite(nil, canvas, motion, list, 0, 0, YES);
    near(pixel(scene, 100, 50).a, 0);
}

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        linear = CGColorSpaceCreateWithName(kCGColorSpaceExtendedLinearSRGB);
        context = [CIContext contextWithOptions:@{ kCIContextWorkingColorSpace:(__bridge id)linear,
            kCIContextWorkingFormat:@(kCIFormatRGBAh) }];
        assert(context != nil && "A working Core Image context is required to verify rendered pixels.");
        testFraming();
        testHDR();
        testTiming();
        testGroups();
        testMask();
        testPaths();
        testText();
        assert(argc == 2);
        testImages([NSString stringWithUTF8String:argv[1]]);
        testPreview([NSString stringWithUTF8String:argv[1]]);
        testFade([NSString stringWithUTF8String:argv[1]]);
        testEffects();
        testSizing();
        testParents();
        testMattes();
        testBlur();
        testAnimators();
        testConcurrentFrames();
        testBadData();
        CGColorSpaceRelease(linear);
        puts("Crimson compositor tests passed");
    }
}
