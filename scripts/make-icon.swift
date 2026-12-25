// Turns the icon drawing into an .icns with every size macOS asks for, or into an .ico for Windows:
//   swift scripts/make-icon.swift macos/AppIcon.svg scripts/crimson.ico
import AppKit

guard CommandLine.arguments.count == 3, let art = NSImage(contentsOfFile: CommandLine.arguments[1]) else {
    fputs("usage: swift make-icon.swift <icon.svg> <output.icns|output.ico>\n", stderr)
    exit(2)
}
let output = URL(fileURLWithPath: CommandLine.arguments[2])

/// `part` of the drawing, as a PNG that is `px` wide.
func png(_ px: Int, _ part: NSRect = .zero) -> Data {
    let rep = NSBitmapImageRep(
        bitmapDataPlanes: nil, pixelsWide: px, pixelsHigh: px, bitsPerSample: 8, samplesPerPixel: 4,
        hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0
    )!.retagging(with: .sRGB)!
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    NSGraphicsContext.current?.imageInterpolation = .high
    art.draw(in: NSRect(x: 0, y: 0, width: px, height: px), from: part, operation: .sourceOver, fraction: 1)
    NSGraphicsContext.current?.flushGraphics()
    return rep.representation(using: .png, properties: [:])!
}

if output.pathExtension == "ico" {
    // A Mac icon has air around it, a Windows icon has none.
    let sides = [16, 20, 24, 32, 40, 48, 64, 96, 256]
    let pictures = sides.map { png($0, NSRect(x: 92, y: 92, width: 840, height: 840)) }
    var list = Data([0, 0, 1, 0, UInt8(sides.count), 0]), at = 6 + 16 * sides.count
    for (side, picture) in zip(sides, pictures) {
        list += [UInt8(side % 256), UInt8(side % 256), 0, 0, 1, 0, 32, 0]
        for n in [picture.count, at] { withUnsafeBytes(of: UInt32(n).littleEndian) { list += $0 } }
        at += picture.count
    }
    try (list + pictures.joined()).write(to: output)
} else {
    let set = FileManager.default.temporaryDirectory.appendingPathComponent("crimson-\(UUID().uuidString).iconset")
    try FileManager.default.createDirectory(at: set, withIntermediateDirectories: true)
    defer { try? FileManager.default.removeItem(at: set) }
    for side in [16, 32, 128, 256, 512] {
        for scale in [1, 2] {
            try png(side * scale).write(to: set.appendingPathComponent("icon_\(side)x\(side)\(scale == 2 ? "@2x" : "").png"))
        }
    }
    let tool = try Process.run(URL(fileURLWithPath: "/usr/bin/iconutil"), arguments: ["-c", "icns", set.path, "-o", output.path])
    tool.waitUntilExit()
    if tool.terminationStatus != 0 { exit(1) }
}
print("Made \(output.path)")
