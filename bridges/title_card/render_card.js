#!/usr/bin/env osascript -l JavaScript
// Headless macOS CoreText/Cocoa marketing title card & lower-third PNG renderer for DXD Crimson.
// Usage: osascript -l JavaScript bridges/title_card/render_card.js <config.json> <out.png>

ObjC.import("Cocoa");
ObjC.import("Foundation");

function hexToColor(hex, alpha, fb) {
  var h = (hex || fb || "#ffffff").trim().replace(/^#/, "");
  if (h.length !== 6) h = (fb || "ffffff").replace(/^#/, "");
  var r = parseInt(h.slice(0, 2), 16) / 255.0;
  var g = parseInt(h.slice(2, 4), 16) / 255.0;
  var b = parseInt(h.slice(4, 6), 16) / 255.0;
  return $.NSColor.colorWithRedGreenBlueAlpha(r, g, b, alpha);
}

function run(argv) {
  if (argv.length < 2) {
    throw new Error("usage: render_card.js <config.json> <out.png>");
  }
  var cfgPath = argv[0];
  var outPath = argv[1];

  var data = $.NSData.dataWithContentsOfFile(cfgPath);
  if (!data) throw new Error("failed reading config: " + cfgPath);
  var jsonStr = $.NSString.alloc.initWithDataEncoding(data, $.NSUTF8StringEncoding).js;
  var cfg = JSON.parse(jsonStr);

  var w = cfg.width || 1920;
  var h = cfg.height || 1080;
  var mode = cfg.mode || "card";
  var headline = cfg.headline || "DXD CRIMSON";
  var subheadline = cfg.subheadline || "";
  var brand = cfg.brand || "DXD";

  var rep = $.NSBitmapImageRep.alloc.initWithBitmapDataPlanesPixelsWidePixelsHighBitsPerSampleSamplesPerPixelHasAlphaIsPlanarColorSpaceNameBytesPerRowBitsPerPixel(
    null, w, h, 8, 4, true, false, $.NSCalibratedRGBColorSpace, 0, 0
  );
  var ctx = $.NSGraphicsContext.graphicsContextWithBitmapImageRep(rep);
  $.NSGraphicsContext.setCurrentContext(ctx);

  var primary = hexToColor(cfg.primary_color, 1.0, "#ff2e4c");
  var accent = hexToColor(cfg.accent_color, 1.0, "#f4f4f8");
  var muted = hexToColor(cfg.accent_color, 0.72, "#c8c8d8");

  if (mode === "lower_third") {
    // Transparent canvas with a crisp editorial lower-third bar
    $.NSColor.clearColor.setFill;
    $.NSBezierPath.fillRect($.NSMakeRect(0, 0, w, h));

    var padX = Math.round(w * 0.04);
    var padY = Math.round(h * 0.06);
    var barH = Math.round(h * 0.13);
    var barW = Math.round(w * 0.56);

    hexToColor(cfg.bg_color, 0.82, "#0b0b10").setFill;
    $.NSBezierPath.fillRect($.NSMakeRect(padX, padY, barW, barH));

    primary.setFill;
    $.NSBezierPath.fillRect($.NSMakeRect(padX, padY, Math.max(6, Math.round(w * 0.004)), barH));

    var leftStyle = $.NSMutableParagraphStyle.alloc.init;
    leftStyle.setAlignment($.NSTextAlignmentLeft);
    var titleSize = Math.max(22, Math.round(h * 0.044));
    var subSize = Math.max(14, Math.round(h * 0.022));

    var hAttrs = $({
      NSFont: $.NSFont.boldSystemFontOfSize(titleSize),
      NSColor: accent,
      NSParagraphStyle: leftStyle,
    });
    $(headline).drawInRectWithAttributes(
      $.NSMakeRect(padX + 26, padY + barH * 0.36, barW - 44, titleSize * 1.4),
      hAttrs
    );

    if (subheadline) {
      var sAttrs = $({
        NSFont: $.NSFont.systemFontOfSizeWeight(subSize, 0.0),
        NSColor: muted,
        NSParagraphStyle: leftStyle,
      });
      $(subheadline).drawInRectWithAttributes(
        $.NSMakeRect(padX + 26, padY + barH * 0.12, barW - 44, subSize * 1.5),
        sAttrs
      );
    }
  } else {
    // Full-frame obsidian editorial marketing title card
    var bg = hexToColor(cfg.bg_color, 1.0, "#0b0b10");
    bg.setFill;
    $.NSBezierPath.fillRect($.NSMakeRect(0, 0, w, h));

    // Subtle radial-feel accent glow bar along top edge & framed vignette lines
    hexToColor(cfg.primary_color, 0.16, "#ff2e4c").setFill;
    $.NSBezierPath.fillRect($.NSMakeRect(0, h - Math.round(h * 0.008), w, Math.round(h * 0.008)));

    // Subtle outer hairline studio frame
    hexToColor(cfg.accent_color, 0.10, "#ffffff").setStroke;
    var margin = Math.round(Math.min(w, h) * 0.045);
    var frame = $.NSBezierPath.bezierPathWithRect($.NSMakeRect(margin, margin, w - margin * 2, h - margin * 2));
    frame.setLineWidth(1.5);
    frame.stroke;

    var centerStyle = $.NSMutableParagraphStyle.alloc.init;
    centerStyle.setAlignment($.NSTextAlignmentCenter);

    // Top brand kicker
    var kickerSize = Math.max(14, Math.round(h * 0.022));
    var kickerAttrs = $({
      NSFont: $.NSFont.monospacedSystemFontOfSizeWeight(kickerSize, 0.3),
      NSColor: primary,
      NSParagraphStyle: centerStyle,
    });
    $(brand.toUpperCase() + "  //  CRIMSON").drawInRectWithAttributes(
      $.NSMakeRect(margin * 2, h * 0.64, w - margin * 4, kickerSize * 1.8),
      kickerAttrs
    );

    // Bold center headline
    var titleSize2 = Math.max(36, Math.round(h * 0.082));
    var titleAttrs = $({
      NSFont: $.NSFont.boldSystemFontOfSize(titleSize2),
      NSColor: accent,
      NSParagraphStyle: centerStyle,
    });
    $(headline).drawInRectWithAttributes(
      $.NSMakeRect(margin * 2, h * 0.46, w - margin * 4, titleSize2 * 1.45),
      titleAttrs
    );

    // Signature crimson accent rule
    var ruleW = Math.round(w * 0.11);
    var ruleH = Math.max(4, Math.round(h * 0.0055));
    primary.setFill;
    $.NSBezierPath.fillRect($.NSMakeRect((w - ruleW) / 2, h * 0.43, ruleW, ruleH));

    // Subheadline
    if (subheadline) {
      var subSize2 = Math.max(18, Math.round(h * 0.032));
      var subAttrs = $({
        NSFont: $.NSFont.systemFontOfSizeWeight(subSize2, 0.0),
        NSColor: muted,
        NSParagraphStyle: centerStyle,
      });
      $(subheadline).drawInRectWithAttributes(
        $.NSMakeRect(margin * 2, h * 0.33, w - margin * 4, subSize2 * 2.2),
        subAttrs
      );
    }
  }

  $.NSGraphicsContext.setCurrentContext(null);
  var png = rep.representationUsingTypeProperties($.NSBitmapImageFileTypePNG, $({}));
  if (!png.writeToFileAtomically(outPath, true)) {
    throw new Error("failed writing PNG to " + outPath);
  }
  return JSON.stringify({ ok: true, out: outPath, width: w, height: h, mode: mode });
}
