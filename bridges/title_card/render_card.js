#!/usr/bin/env osascript -l JavaScript
// Draws the words of a clip as a PNG: a full title card, a see-through layer for words on a picture, or
// the strip that carries the words under a filmed page.
// Usage: osascript -l JavaScript bridges/title_card/render_card.js <config.json> <out.png>

ObjC.import("Cocoa");

function color(hex, alpha, fallback) {
  var m = /^#?([0-9a-f]{6})$/i.exec((hex || "").trim()) || [0, fallback];
  var c = [0, 2, 4].map(function (i) { return parseInt(m[1].slice(i, i + 2), 16) / 255; });
  return $.NSColor.colorWithSRGBRedGreenBlueAlpha(c[0], c[1], c[2], alpha);
}

// The typeface of the 3D scenes, so every clip of a video speaks with one voice.
function styled(body, name, size, ink) {
  var font = $.NSFont.fontWithNameSize(name, size);
  if (font.isNil()) font = $.NSFont.boldSystemFontOfSize(size);
  return { body: $(body), font: font, look: $({ NSFont: font, NSColor: ink }) };
}
function widthOf(line) { return line.body.sizeWithAttributes(line.look).width; }

// The brand's own typeface when this Mac has it. Weights run from 1 to 15: 9 is bold, 6 medium.
function face(family, weight, fallback) {
  var font = family ? $.NSFontManager.sharedFontManager.fontWithFamilyTraitsWeightSize(family, 0, weight, 100) : null;
  return font && !font.isNil() ? font.fontName.js : fallback;
}

// Every line count is tried and the one giving the largest type wins.
function layout(body, name, ink, maxW, maxH, most, rowsLimit) {
  var words = body.trim().split(/\s+/), best = null;
  for (var n = 1; n <= Math.min(words.length, rowsLimit || 4); n++) {
    var rows = [""];
    words.forEach(function (word) {
      var row = rows[rows.length - 1];
      if (row && rows.length < n && row.length + word.length / 2 > body.length / n) rows.push(word);
      else rows[rows.length - 1] = row ? row + " " + word : word;
    });
    var widest = Math.max.apply(null, rows.map(function (r) { return widthOf(styled(r, name, 100, ink)); }));
    var size = Math.min(most, (100 * maxW) / widest, maxH / (rows.length * LEADING));
    if (!best || size > best.size * 1.15) best = { size: size, rows: rows };
  }
  best.lines = best.rows.map(function (r) { return styled(r, name, best.size, ink); });
  return best;
}
var LEADING = 1.02;

// A drop with its foot at x, y and its tip h above it.
function droplet(x, y, h, ink) {
  var path = $.NSBezierPath.bezierPath;
  for (var i = 0; i < 64; i++) {
    var t = (i / 32) * Math.PI;
    var p = $.NSMakePoint(x + (Math.sin(t) * Math.pow(Math.sin(t / 2), 1.5) * h) / 2, y + ((Math.cos(t) + 1) * h) / 2);
    if (i) path.lineToPoint(p); else path.moveToPoint(p);
  }
  path.closePath;
  ink.setFill;
  path.fill;
}

function run(argv) {
  if (argv.length < 2) throw new Error("usage: render_card.js <config.json> <out.png>");
  var data = $.NSData.dataWithContentsOfFile(argv[0]);
  if (data.isNil()) throw new Error("failed reading config: " + argv[0]);
  var cfg = JSON.parse($.NSString.alloc.initWithDataEncoding(data, $.NSUTF8StringEncoding).js);

  var w = cfg.width || 1920, h = cfg.height || 1080, short = Math.min(w, h), wide = w > h;
  var display = cfg.mode === "display";
  var card = cfg.mode === "card" || display, band = cfg.mode === "band", mask = cfg.mode === "mask";
  // Bloodshot extrudes this alpha silhouette. Give the lettering its own tight
  // canvas, with enough clear padding for italic overhang and descenders.
  if (mask) {
    var maskText = layout(cfg.headline, face(cfg.font, 9, "AvenirNext-Bold"), $.NSColor.whiteColor,
                          1460, wide ? 540 : 1060, 540, wide ? 1 : 2);
    var margin = Math.max(5, Math.ceil(maskText.size * 0.06));
    w = Math.ceil(Math.max.apply(null, maskText.lines.map(widthOf))) + margin * 2;
    h = Math.ceil(maskText.size * (1.12 + (maskText.lines.length - 1) * LEADING)) + margin * 2;
  }
  if (band) h = 2 * Math.round((h * (wide ? 0.19 : w < h ? 0.16 : 0.22)) / 2);
  var rep = $.NSBitmapImageRep.alloc.initWithBitmapDataPlanesPixelsWidePixelsHighBitsPerSampleSamplesPerPixelHasAlphaIsPlanarColorSpaceNameBytesPerRowBitsPerPixel(
    null, w, h, 8, 4, true, false, $.NSDeviceRGBColorSpace, 0, 0
  );
  $.NSGraphicsContext.setCurrentContext($.NSGraphicsContext.graphicsContextWithBitmapImageRep(rep));

  var ink = color(cfg.accent_color, 1, "f4f4f8"), dim = color(cfg.accent_color, 0.68, "f4f4f8");
  var primary = color(cfg.primary_color, 1, "ff2e4c");
  var pad = Math.round(short * 0.08);
  var logo = card && cfg.image ? $.NSImage.alloc.initWithContentsOfFile(cfg.image) : null;
  if (logo && logo.isNil()) throw new Error("this picture cannot be opened: " + cfg.image);
  var fit = logo ? Math.min((w * (wide ? 0.5 : 0.74)) / logo.size.width, (h * 0.42) / logo.size.height) : 0;
  // In a wide strip the name stands on the left and what it is on the right, on one line.
  var row = band && wide && cfg.headline && cfg.subheadline, room = w - 2 * pad;
  var head = mask ? maskText : cfg.headline && !logo ? layout(cfg.headline, face(cfg.font, 9, "AvenirNext-Bold"), ink, row ? room * 0.6 : room, h * (band ? 0.62 : 0.5), short * (display ? 0.38 : card ? 0.15 : 0.085)) : { size: 0, lines: [] };
  var subSize = short * (display ? 0.088 : card ? 0.042 : 0.036), drop = cfg.droplet ? subSize * 0.82 : 0;
  var sub = cfg.subheadline ? layout(cfg.subheadline, face(cfg.font, 6, "AvenirNext-Medium"), dim, (row ? room * 0.36 : room) - drop, h * (band ? 0.5 : 0.2), subSize) : { size: 0, lines: [] };
  var gap = (logo || head.lines.length) && sub.lines.length ? short * (logo ? 0.05 : card ? 0.03 : 0.008) : 0;
  var tall = (logo ? logo.size.height * fit : 0) + (head.size * head.lines.length + sub.size * sub.lines.length) * LEADING + gap;

  if (card) {
    color(cfg.bg_color, 1, "0b0b10").setFill;
    $.NSBezierPath.fillRect($.NSMakeRect(0, 0, w, h));
  } else if (!band && !mask) {
    // Shade that keeps the words readable on a bright picture.
    $.NSGradient.alloc.initWithStartingColorEndingColor($.NSColor.colorWithWhiteAlpha(0, 0.72), $.NSColor.colorWithWhiteAlpha(0, 0))
      .drawInRectAngle($.NSMakeRect(0, 0, w, Math.min(h, tall + pad * 3.2)), 90);
  }

  // From the top line down; type sits on its baseline, which is `descender` above the foot of its box.
  var y = mask ? h - margin : band ? (h + (row ? head.size * head.lines.length * LEADING : tall)) / 2 : card ? (h + tall) / 2 : pad + tall;
  if (logo) {
    y -= logo.size.height * fit;
    logo.drawInRect($.NSMakeRect((w - logo.size.width * fit) / 2, y, logo.size.width * fit, logo.size.height * fit));
  }
  [head, sub].forEach(function (block, i) {
    // Both end on the same baseline.
    if (row && i === 1) y += gap + head.size * 0.24 - sub.size * 0.24 + sub.size * sub.lines.length * LEADING;
    block.lines.forEach(function (line, j) {
      y -= block.size * LEADING;
      var tail = i === 1 && j === block.lines.length - 1 ? drop : 0;
      var x = card || mask ? (w - widthOf(line) - tail) / 2 : row && i === 1 ? w - pad - widthOf(line) - tail : pad;
      var base = y + block.size * (mask ? 0.20 : 0.24);
      line.body.drawAtPointWithAttributes($.NSMakePoint(x, base + line.font.descender), line.look);
      if (tail) droplet(x + widthOf(line) + tail * 0.68, base - block.size * 0.02, tail, primary);
    });
    if (i === 0) y -= gap;
  });

  $.NSGraphicsContext.setCurrentContext(null);
  var png = rep.representationUsingTypeProperties($.NSBitmapImageFileTypePNG, $({}));
  if (!png.writeToFileAtomically(argv[1], true)) throw new Error("failed writing PNG to " + argv[1]);
  return JSON.stringify({ ok: true, out: argv[1], width: w, height: h, mode: cfg.mode });
}
