import AppKit
import Foundation

guard CommandLine.arguments.count >= 2 else {
    fputs("usage: swift make-icon.swift <output.icns>\n", stderr)
    exit(2)
}

let outPath = CommandLine.arguments[1]
let fm = FileManager.default
let tmpDir = URL(fileURLWithPath: NSTemporaryDirectory())
    .appendingPathComponent("crimson-iconset-\(UUID().uuidString).iconset")

try fm.createDirectory(at: tmpDir, withIntermediateDirectories: true)
defer { try? fm.removeItem(at: tmpDir) }

func renderIcon(size px: Int) -> Data {
    let w = CGFloat(px)
    let h = CGFloat(px)
    let rep = NSBitmapImageRep(
        bitmapDataPlanes: nil,
        pixelsWide: px,
        pixelsHigh: px,
        bitsPerSample: 8,
        samplesPerPixel: 4,
        hasAlpha: true,
        isPlanar: false,
        colorSpaceName: .deviceRGB,
        bytesPerRow: 0,
        bitsPerPixel: 0
    )!

    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    let ctx = NSGraphicsContext.current!.cgContext

    // Standard macOS icon inset & continuous rounded squircle
    let inset = w * 0.085
    let cardRect = CGRect(x: inset, y: inset, width: w - inset * 2, height: h - inset * 2)
    let cornerRadius = cardRect.width * 0.225
    let cardPath = NSBezierPath(roundedRect: cardRect, xRadius: cornerRadius, yRadius: cornerRadius)

    // Subtle drop shadow under the icon tile
    ctx.saveGState()
    ctx.setShadow(offset: CGSize(width: 0, height: -w * 0.015), blur: w * 0.035, color: NSColor(white: 0, alpha: 0.42).cgColor)
    NSColor(red: 0.055, green: 0.055, blue: 0.078, alpha: 1.0).setFill()
    cardPath.fill()
    ctx.restoreGState()

    // Clip inside squircle tile
    ctx.saveGState()
    cardPath.addClip()

    // Deep obsidian vertical gradient
    let bgGrad = NSGradient(colors: [
        NSColor(red: 0.095, green: 0.092, blue: 0.128, alpha: 1.0),
        NSColor(red: 0.042, green: 0.042, blue: 0.060, alpha: 1.0),
    ])!
    bgGrad.draw(in: cardRect, angle: -90)

    // Soft crimson atmospheric glow centered behind the emblem
    let glowCenter = CGPoint(x: w * 0.5, y: h * 0.52)
    let glowColors = [
        NSColor(red: 1.0, green: 0.18, blue: 0.30, alpha: 0.40).cgColor,
        NSColor(red: 0.85, green: 0.06, blue: 0.20, alpha: 0.12).cgColor,
        NSColor(red: 0.85, green: 0.06, blue: 0.20, alpha: 0.0).cgColor,
    ] as CFArray
    let glowGrad = CGGradient(colorsSpace: CGColorSpaceCreateDeviceRGB(), colors: glowColors, locations: [0.0, 0.52, 1.0])!
    ctx.drawRadialGradient(
        glowGrad,
        startCenter: glowCenter, startRadius: 0,
        endCenter: glowCenter, endRadius: cardRect.width * 0.54,
        options: []
    )

    // Subtle horizontal film-frame precision hairlines
    NSColor(white: 1.0, alpha: 0.06).setStroke()
    let frameInset = w * 0.175
    let innerFrame = NSBezierPath(
        roundedRect: CGRect(x: frameInset, y: frameInset, width: w - frameInset * 2, height: h - frameInset * 2),
        xRadius: cornerRadius * 0.52,
        yRadius: cornerRadius * 0.52
    )
    innerFrame.lineWidth = max(1.0, w * 0.004)
    innerFrame.stroke()

    // Crimson dual-chevron cinema aperture mark (matches Crimson SVG brand emblem)
    let markW = cardRect.width * 0.56
    let markH = cardRect.height * 0.44
    let mx = (w - markW) / 2.0
    let my = (h - markH) / 2.0
    let sx = markW / 20.0
    let sy = markH / 16.0

    let leftWing = NSBezierPath()
    leftWing.move(to: CGPoint(x: mx + 0 * sx, y: my + 16 * sy))
    leftWing.line(to: CGPoint(x: mx + 4 * sx, y: my + 16 * sy))
    leftWing.appendArc(
        withCenter: CGPoint(x: mx + 4 * sx, y: my + 8 * sy),
        radius: 8 * sy,
        startAngle: 90,
        endAngle: -90,
        clockwise: true
    )
    leftWing.line(to: CGPoint(x: mx + 0 * sx, y: my + 0 * sy))
    leftWing.line(to: CGPoint(x: mx + 5 * sx, y: my + 8 * sy))
    leftWing.close()

    let rightWing = NSBezierPath()
    rightWing.move(to: CGPoint(x: mx + 20 * sx, y: my + 16 * sy))
    rightWing.line(to: CGPoint(x: mx + 16 * sx, y: my + 16 * sy))
    rightWing.appendArc(
        withCenter: CGPoint(x: mx + 16 * sx, y: my + 8 * sy),
        radius: 8 * sy,
        startAngle: 90,
        endAngle: 270,
        clockwise: false
    )
    rightWing.line(to: CGPoint(x: mx + 20 * sx, y: my + 0 * sy))
    rightWing.line(to: CGPoint(x: mx + 15 * sx, y: my + 8 * sy))
    rightWing.close()

    let wingGrad = NSGradient(colors: [
        NSColor(red: 1.0, green: 0.27, blue: 0.38, alpha: 1.0),
        NSColor(red: 0.86, green: 0.08, blue: 0.22, alpha: 1.0),
    ])!
    wingGrad.draw(in: leftWing, angle: -90)
    wingGrad.draw(in: rightWing, angle: -90)

    // Crisp center crimson record dot
    let dotR = w * 0.032
    let dotRect = CGRect(x: w * 0.5 - dotR, y: h * 0.5 - dotR, width: dotR * 2, height: dotR * 2)
    NSColor(red: 0.98, green: 0.98, blue: 1.0, alpha: 0.96).setFill()
    NSBezierPath(ovalIn: dotRect).fill()

    // Top inner rim sheen
    NSColor(white: 1.0, alpha: 0.14).setStroke()
    let borderPath = NSBezierPath(
        roundedRect: cardRect.insetBy(dx: max(1.0, w * 0.004), dy: max(1.0, w * 0.004)),
        xRadius: cornerRadius,
        yRadius: cornerRadius
    )
    borderPath.lineWidth = max(1.0, w * 0.007)
    borderPath.stroke()

    ctx.restoreGState()
    NSGraphicsContext.restoreGraphicsState()

    return rep.representation(using: .png, properties: [:])!
}

let sizes: [(String, Int)] = [
    ("icon_16x16.png", 16),
    ("icon_16x16@2x.png", 32),
    ("icon_32x32.png", 32),
    ("icon_32x32@2x.png", 64),
    ("icon_128x128.png", 128),
    ("icon_128x128@2x.png", 256),
    ("icon_256x256.png", 256),
    ("icon_256x256@2x.png", 512),
    ("icon_512x512.png", 512),
    ("icon_512x512@2x.png", 1024),
]

for (name, px) in sizes {
    let png = renderIcon(size: px)
    try png.write(to: tmpDir.appendingPathComponent(name))
}

let proc = Process()
proc.executableURL = URL(fileURLWithPath: "/usr/bin/iconutil")
proc.arguments = ["-c", "icns", tmpDir.path, "-o", outPath]
try proc.run()
proc.waitUntilExit()
if proc.terminationStatus != 0 {
    fputs("iconutil failed with status \(proc.terminationStatus)\n", stderr)
    exit(1)
}
print("Generated icon: \(outPath)")
