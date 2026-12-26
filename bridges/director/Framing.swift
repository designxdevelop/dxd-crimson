#if os(macOS) && arch(arm64) && canImport(FoundationModels) && !CRIMSON_DISABLE_APPLE_DIRECTOR
import Foundation
import simd

// The on-device writer chooses the lens, gesture and subject. Solve the
// physical camera position on the assembled set, in metres. This runs before
// serialization, never on an artist's existing camera or a saved project.
private struct Envelope {
    let center, half, right, front: Point
    let hollow: Bool

    init(_ layout: Layout, _ i: Int, _ parts: [Part]) {
        center = layout.global(i)
        half = layout.poses[i].size / 2
        right = layout.global(i, Point(1, 0, 0)) - center
        front = Point(-right.y, right.x, 0)
        let part = parts[i - 1]
        hollow = part.finish == "glass" || ["hoop", "coil", "tube", "filaments", "grid", "hexGrid", "assembly"].contains(part.shape)
    }

    func local(_ p: Point) -> Point {
        Point(simd_dot(p, right), simd_dot(p, front), p.z)
    }

    var corners: [Point] {
        (0..<8).map { k in
            let a = center + right * (k & 1 == 0 ? half.x : -half.x)
            let b = a + front * (k & 2 == 0 ? half.y : -half.y)
            return b + Point(0, 0, k & 4 == 0 ? half.z : -half.z)
        }
    }

    // Test in the part's frame. Rotated components and moving parents must
    // not be treated as if they were still aligned with the room.
    func entry(from: Point, direction: Point, padding: Double = 0) -> Double? {
        let origin = local(from - center), d = local(direction)
        var near = -Double.infinity, far = Double.infinity
        for k in 0..<3 {
            let h = half[k] + padding
            if abs(d[k]) < 1e-9 {
                if abs(origin[k]) > h { return nil }
            } else {
                let t0 = (-h - origin[k]) / d[k], t1 = (h - origin[k]) / d[k]
                near = max(near, min(t0, t1))
                far = min(far, max(t0, t1))
                if near > far { return nil }
            }
        }
        return far > 0 ? max(0, near) : nil
    }
}

private struct Frustum {
    let axis, right, up: Point
    init(angle: Double, pitch: Double) {
        axis = viewpoint(angle, pitch, 1)
        right = Point(cos(radians(angle)), sin(radians(angle)), 0)
        up = simd_cross(axis, right)
    }
    // The camera has a 36 mm horizontal gate. Account for perspective at
    // every corner, not just width at the centre. This matters for shallow
    // props on a table and for vertical formats.
    func distance(_ corners: [Point], target: Point, ratio: Double, lens: Double, fill: Double) -> Double {
        let slope = lens / (18 * fill)
        return corners.reduce(0.025) { result, p in
            let v = p - target
            let edge = max(abs(simd_dot(v, right)), abs(simd_dot(v, up)) * ratio)
            return max(result, simd_dot(v, axis) + max(0.018, edge * slope))
        }
    }
}

@available(macOS 26.0, *)
struct Framing {
    let camera: Record
    let note: String

    init(_ cut: Cut, frame: String, ratio: Double, subject: Int, stage: Stage, start: Layout, end: Layout) {
        let a = start.bounds(subject), b = end.bounds(subject)
        let fixed = cut.camera == "hold"
        let span = max(start.bounds(0).size.span, end.bounds(0).size.span)
        let detail = frame == "detail"
        let lens = Double(cut.lens)
        let fill = frame == "wide" ? 0.73 : (detail ? 0.94 : 0.81)
        let indices = Array(start.poses.indices.dropFirst())
        let first = indices.map { Envelope(start, $0, stage.parts) }
        let last = indices.map { Envelope(end, $0, stage.parts) }
        let focused = subject > 0 ? [subject - 1] : Array(first.indices)
        let opening = focused.flatMap { first[$0].corners }
        let closing = focused.flatMap { last[$0].corners }
        var eye = a.center, aim = fixed ? a.center : b.center
        let angle = Double(cut.angle), elevation = Double(cut.elevation)
        let turn: Double = cut.camera == "arcLeft" ? -21 : (cut.camera == "arcRight" ? 21 : 0)
        let rise: Double = cut.camera == "rise" ? 14 : (cut.camera == "descend" ? -14 : 0)
        let scale = cut.camera == "push" ? 0.82 : (cut.camera == "pull" ? 1.35 : 1.0)
        let boundedPitch = { (p: Double) in min(86.0, max(3.0, p)) }
        let width = max(a.size.x, a.size.y, a.size.z * ratio)
        let product = stage.product
        let safe = max(0.024, 0.65 * lens / 1000.0)
        let baseline = max(safe, span * (detail ? 0.095 : 0.19) * lens / 36)
        // ProductPlan supplies its own macro ratios and separate hero focus.
        let studioDistance = max(0.008, max(width / (detail ? 0.92 : (frame == "wide" ? 0.67 : 0.76)),
                                  span * (detail ? 0.11 : 0.32)) * lens / 36 + a.size.span * 0.31, span * 0.23)

        func solve(_ offset: Double, _ height: Double) -> (Point, Point, Double, Double) {
            let head = Frustum(angle: angle + offset, pitch: boundedPitch(elevation + height))
            let tail = Frustum(angle: angle + offset + turn, pitch: boundedPitch(elevation + height + rise))
            if product != nil { return (head.axis, tail.axis, studioDistance, studioDistance * scale) }
            let d0 = head.distance(opening, target: eye, ratio: ratio, lens: lens, fill: fill)
            let d1 = tail.distance(closing, target: aim, ratio: ratio, lens: lens, fill: fill)
            var length = max(baseline, d0, d1 / (detail ? max(1, scale) : scale))
            // A tiny part on a large housing can otherwise put the lens
            // inside the housing. Move back along the requested axis first.
            for (parts, target, normal, factor) in [(first, eye, head.axis, 1.0), (last, aim, tail.axis, scale)] {
                let limit = span * 3 + safe
                for e in parts {
                    if let d = e.entry(from: target + normal * limit, direction: -normal, padding: 0.014) {
                        length = max(length, (limit - d + safe) / factor)
                    }
                }
            }
            // Arc chords run slightly inside a perfectly circular path.
            length /= cos(radians(hypot(turn, rise) / 2))
            return (head.axis, tail.axis, length, length * scale)
        }

        // A part buried behind an opaque housing cannot be recovered just by
        // moving the lens back. Test a few nearby views of its actual faces.
        func visibility(_ parts: [Envelope], _ location: Point) -> Int {
            let hero = parts[subject - 1]
            let samples = [hero.center] + hero.corners.map { hero.center + ($0 - hero.center) * 0.8 }
            return samples.enumerated().reduce(0) { score, ray in
                let v = simd_normalize(ray.element - location)
                guard let far = hero.entry(from: location, direction: v) else { return score }
                for (i, e) in parts.enumerated() where i != subject - 1 && !e.hollow {
                    if let d = e.entry(from: location, direction: v), d + 0.0001 < far { return score }
                }
                return score + (ray.offset == 0 ? 4 : 1)
            }
        }

        var (n0, n1, d0, d1) = solve(0, 0)
        var advice = ""
        if subject > 0 && product == nil {
            func score(_ v0: Point, _ v1: Point) -> Int {
                min(visibility(first, v0), visibility(last, fixed ? v0 : v1))
            }
            var best = score(eye + n0 * d0, aim + n1 * d1)
            if best < 6 {
                for (yaw, pitch) in [(0.0, 14.0), (0, -15), (-26, 0), (26, 0), (0, 34), (-48, 12), (48, 12), (0, -35)] {
                    let (x, y, a, b) = solve(yaw, pitch)
                    let trial = score(eye + x * a, aim + y * b)
                    if trial > best {
                        best = trial
                        (n0, n1, d0, d1) = (x, y, a, b)
                        advice = "Shifted the view to keep the moving part visible."
                    }
                    if best >= 9 { break }
                }
                if best < 3 {
                    // An internal component may be wholly enclosed. Retain the
                    // motion and show the assembly that contains it.
                    let before = start.bounds(0), after = end.bounds(0)
                    eye = before.center
                    aim = fixed ? eye : after.center
                    let full = max(before.size.span, after.size.span)
                    d0 = max(d0, full * (0.53 + lens * max(1, ratio) / 30) / min(scale, 1))
                    d1 = d0 * scale
                    advice = "The target may be hidden. Opened the frame to include the surrounding assembly."
                }
            }
        }
        let p0 = eye + n0 * d0, p1 = aim + n1 * d1
        func focus(_ parts: [Envelope], _ location: Point, _ axis: Point, _ distance: Double) -> Double {
            if let study = product { return max(0.01, distance - Double(study.piece.radius) * 0.00052) }
            guard subject > 0 else { return distance }
            let front = parts[subject - 1].entry(from: location, direction: -axis) ?? distance
            return max(0.012, distance - max(0, distance - front) * (detail ? 0.89 : 0.64))
        }
        let aperture: Double = product != nil ? (detail ? 6.3 : 9.0) : (detail ? 7.1 : (frame == "wide" ? 8.0 : 5.6))
        var data: Record = ["position": p0.xyz, "target": eye.xyz, "lens": cut.lens, "aperture": aperture,
                            "focus": focus(first, p0, n0, d0)]
        if !fixed && (p0 != p1 || eye != aim) {
            data["keys"] = [["t": 1, "position": p1.xyz, "target": aim.xyz, "focus": focus(last, p1, n1, d1)] as Record]
        }
        camera = data
        note = advice
    }
}
#endif
