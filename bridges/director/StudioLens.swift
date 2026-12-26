#if os(macOS) && arch(arm64) && canImport(FoundationModels) && !CRIMSON_DISABLE_APPLE_DIRECTOR
import Foundation

/// Convert the requested composition into a dolly distance. Bloodshot's
/// 24 mm gate is vertical. Its camera orbits the midpoint of the object.
@available(macOS 26.0, *)
extension Studio {
    func compose(_ cut: Cut, _ design: inout Record) {
        let input = instructions.lowercased()
        func matches(_ pattern: String) -> Bool { input.range(of: pattern, options: .regularExpression) != nil }
        let close = single && matches(#"\b(?:close[ -]?(?:up|shot|view|framing|study)|tight (?:shot|composition|framing)|fill(?:s|ing)? the frame)\b"#)
        let full = matches(#"\b(?:no crop(?:ping)?|whole (?:object|product)|head to toe|all edges|fully in frame|entire (?:object|product))\b"#)
        let crop = !full && (cut.frame == "detail" ||
            (single && matches(#"\b(?:extreme close[ -]?up|macro detail|cropped detail)\b"#)))
        let wide = !close && cut.frame == "wide"
        let fill: Double = crop ? 1.30 : close ? 0.885 : wide ? 0.63 : 0.79
        // Preserve a called lens even when the model chose a different one.
        // Never turn a product measurement into a focal length.
        var lens = cut.lens
        if single, let range = input.range(of: #"\b(?:[2-9]\d|1[0-7]\d|180)(?=\s*mm\s+(?:macro\s+|prime\s+|cine\s+)?(?:lens|prime|macro|optics)\b)"#, options: .regularExpression),
           let mm = Int(input[range]) {
            lens = mm
        } else if close && !matches(#"\b(?:wide[ -]?angle|fisheye|\d+\s*mm)\b"#) {
            lens = max(64, lens)
        }
        let angle = (design["elevation"] as? Int) ?? 0
        let crane = (design["crane"] as? Int) ?? 0
        let dolly = (design["dolly"] as? Double) ?? 0
        let height, width, depth: Double
        let outline: [[Double]]
        switch product.shape {
        case "vessel":
            let ribs = product.flutes > 0 ? 1.0 + (design["depth"] as? Double ?? 0.027) : 1.0
            let profile = product.profile
            outline = profile.map { [$0[0] * ribs, $0[1]] }
            height = Double(product.height) * 0.1
            width = 2 * (outline.map { $0[0] }.max() ?? 0.5)
            depth = width
        case "monolith":
            height = 2.54; width = 1.31; depth = 0.32; outline = []
        default:
            height = 2.46; width = 1.54; depth = 0.98; outline = []
        }
        let arm = 2.72 * max(height, width / aspect) + 0.5 * depth
        let slope = Double(lens) / (12 * fill)
        let arc = Double(design["arc"] as? Int ?? 0)
        var required = 0.0
        for step in 0...4 {
            let t = Double(step) / 4
            let pitch = (Double(angle) + t * Double(crane)) * .pi / 180
            let ca = cos(pitch), sa = sin(pitch)
            func include(_ x: Double, _ y: Double, _ z: Double) {
                let forward = z * ca + y * sa
                let edge = max(abs(y * ca - z * sa), abs(x) / aspect)
                required = max(required, (forward + slope * edge) / (1 - dolly * t))
            }
            if outline.isEmpty {
                let az = arc * (t - 0.5) * .pi / 180
                for x in [-width / 2, width / 2] {
                    for y in [-height / 2, height / 2] {
                        for z in [-depth / 2, depth / 2] {
                            include(x * cos(az) - z * sin(az), y, x * sin(az) + z * cos(az))
                        }
                    }
                }
            } else {
                // Every lathe ring is rotationally symmetric. The vertical
                // extrema occur at front/back. The horizontal tangent has a
                // closed-form distance solution even with perspective.
                for row in outline {
                    let r = row[0], y = row[1] - height / 2
                    include(0, y, r)
                    include(0, y, -r)
                    let horizontal = sa * y + r * hypot(ca, slope / aspect)
                    required = max(required, horizontal / (1 - dolly * t))
                }
            }
        }
        design["lens"] = lens
        design["distance"] = min(2.5, max(0.6, required / arm))
        design["frame_safe"] = !crop
    }
}
#endif
