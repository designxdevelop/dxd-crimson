// Turns the icon drawing into an .icns with every size macOS asks for.
import AppKit

guard CommandLine.arguments.count == 3, let art = NSImage(contentsOfFile: CommandLine.arguments[1]) else {
    fputs("usage: swift make-icon.swift <icon.svg> <output.icns>\n", stderr)
    exit(2)
}

let set = FileManager.default.temporaryDirectory.appendingPathComponent("crimson-\(UUID().uuidString).iconset")
try FileManager.default.createDirectory(at: set, withIntermediateDirectories: true)
defer { try? FileManager.default.removeItem(at: set) }

for side in [16, 32, 128, 256, 512] {
    for scale in [1, 2] {
        let px = side * scale
        let rep = NSBitmapImageRep(
            bitmapDataPlanes: nil, pixelsWide: px, pixelsHigh: px, bitsPerSample: 8, samplesPerPixel: 4,
            hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0
        )!.retagging(with: .sRGB)!
        NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
        art.draw(in: NSRect(x: 0, y: 0, width: px, height: px))
        NSGraphicsContext.current?.flushGraphics()
        let name = "icon_\(side)x\(side)\(scale == 2 ? "@2x" : "").png"
        try rep.representation(using: .png, properties: [:])!.write(to: set.appendingPathComponent(name))
    }
}

let tool = try Process.run(URL(fileURLWithPath: "/usr/bin/iconutil"), arguments: ["-c", "icns", set.path, "-o", CommandLine.arguments[2]])
tool.waitUntilExit()
if tool.terminationStatus != 0 { exit(1) }
print("Made \(CommandLine.arguments[2])")
