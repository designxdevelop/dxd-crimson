#if os(macOS) && arch(arm64) && canImport(FoundationModels) && !CRIMSON_DISABLE_APPLE_DIRECTOR
import Foundation
import CryptoKit

func radians(_ degrees: Double) -> Double { degrees * .pi / 180 }

func viewpoint(_ angle: Double, _ elevation: Double, _ distance: Double) -> Point {
    let a = radians(angle), e = radians(elevation)
    return Point(sin(a) * cos(e), -cos(a) * cos(e), sin(e)) * distance
}

struct Pose {
    let parent: Int
    let size: Point
    var position: Point
    var turn = 0.0

    func apply(_ local: Point) -> Point {
        let a = radians(turn)
        return position + Point(local.x * cos(a) - local.y * sin(a), local.x * sin(a) + local.y * cos(a), local.z)
    }
}

struct Bounds {
    let center, size: Point
}

struct Layout {
    // Index 0 is the complete moving assembly. Each part moves its dependants
    // through native parent links. The ground remains independent.
    var poses = [Pose(parent: 0, size: .zero, position: .zero)]

    func global(_ i: Int, _ local: Point = .zero) -> Point {
        let pose = poses[i]
        return i == 0 ? pose.apply(local) : global(pose.parent, pose.apply(local))
    }

    func bounds(_ focus: Int) -> Bounds {
        if focus > 0 { return Bounds(center: global(focus), size: poses[focus].size) }
        var lo = Point(repeating: Double.infinity), hi = -lo
        for i in poses.indices.dropFirst() {
            let half = poses[i].size / 2
            for corner in 0..<8 {
                let point = global(i, Point(corner & 1 == 0 ? half.x : -half.x,
                                           corner & 2 == 0 ? half.y : -half.y,
                                           corner & 4 == 0 ? half.z : -half.z))
                lo = pointwiseMin(lo, point)
                hi = pointwiseMax(hi, point)
            }
        }
        return Bounds(center: (lo + hi) / 2, size: hi - lo)
    }

    // The writer chooses contact relationships. Compute coordinates instead
    // of expecting the language model to perform cumulative 3D arithmetic.
    @available(macOS 26.0, *)
    mutating func install(_ part: Part) -> Pose {
        let s = Point(part.width, part.depth, part.height) / 100
        var anchor = min(part.anchor, poses.count - 1)
        var side = part.mount
        if anchor == 0 && poses.count > 1 {
            let extents = bounds(0)
            let sign = poses.count.isMultiple(of: 2) ? 1.0 : -1.0
            let x = extents.center.x + sign * (extents.size.x + s.x) * 0.56
            let p = Pose(parent: 0, size: s, position: Point(x, 0, s.z / 2))
            poses.append(p)
            return p
        }
        if anchor == 0 { side = "onTop" }
        // Don't allow repeated requests for the same face to bury parts
        // inside one another. Continue outward on the occupied support.
        while side != "inside", let next = poses.indices.dropFirst().first(where: { i in
            let pose = poses[i]
            if pose.parent != anchor { return false }
            switch side {
            case "right": return pose.position.x > 0
            case "left": return pose.position.x < 0
            case "inFront": return pose.position.y < 0
            case "behind": return pose.position.y > 0
            default: return pose.position.z > 0
            }
        }) { anchor = next }
        let d = (poses[anchor].size + s) / 2
        var p = Point(0, 0, d.z)
        switch side {
        case "right": p = Point(d.x, 0, 0)
        case "left": p = Point(-d.x, 0, 0)
        case "inFront": p = Point(0, -d.y, 0)
        case "behind": p = Point(0, d.y, 0)
        case "inside": p = .zero
        default: break
        }
        p.z = max(p.z, s.z / 2 - global(anchor).z)
        let pose = Pose(parent: anchor, size: s, position: p)
        poses.append(pose)
        return pose
    }
}

@available(macOS 26.0, *)
struct World {
    let stage: Stage
    let id: String
    let scene: Record
    let keyDistance: Double
    let keyTarget: Point
    var layout = Layout()
    var keyAngle: Double
    var lastFocus: Int?
    var lastFrame: String?
    var framingNote = ""

    init(_ stage: Stage, index: Int, name: String, request: Request? = nil) throws {
        self.stage = stage
        let d = stage.design
        let study = stage.product
        let glass = study?.piece.surface == "glass"
        let seed = 53 + index * 137
        var objects = [["id": "assembly-0", "type": "group", "position": [0, 0, 0]] as Record]
        var materials: [Record] = []
        guard (1...12).contains(stage.parts.count) else { throw Problem("The writer did not supply a buildable set. Retry the section.") }
        // Bound mesh serialization and traversal costs across the whole set.
        let tileSets = max(1, stage.parts.filter(\.isTiled).count)
        let cells = min(9, Int(sqrt(210.0 / Double(tileSets))))
        for (j, part) in stage.parts.enumerated() {
            let i = j + 1
            guard part.profile.count == 4, part.color.count == 3, part.copies > 0, part.anchor >= 0,
                  part.profile.allSatisfy({ (1...100).contains($0) }),
                  [part.width, part.depth, part.height].allSatisfy({ (0.1...400).contains($0) })
            else { throw Problem("Set \(index), part \(i) has invalid dimensions. Retry the section.") }
            if let assembly = stage.assembly {
                assembly.install(i, layout: &layout, objects: &objects, materials: &materials)
                continue
            }
            let pose = layout.install(part)
            objects.append(["id": "assembly-\(i)", "type": "group", "parent": "assembly-\(pose.parent)",
                            "position": pose.position.xyz])
            var coating = material("finish-\(i)", part.finish, part.color)
            if let study, study.hero == i && glass {
                coating["color"] = "#FFFFFF"
                let path = study.piece.hollow ? 2.55 * study.piece.wallMetres : 0.79 * pose.size.x
                coating["absorption"] = glassMedium(part.color, distance: path)
                coating["grain"] = ["size": 0.012, "height": 0.000024, "roughness": 0.017,
                                    "axis": [0, 0, 1], "aspect": 2.2] as Record
                coating["roughness"] = 0.032
                coating["ior"] = 1.505
            } else if study != nil && part.role == "base" && part.finish == "matte" {
                coating["roughness"] = 0.43
                coating["coat"] = 0.18
                coating["coatRoughness"] = 0.29
                coating.removeValue(forKey: "layers")
                coating["grain"] = ["size": 0.00088, "height": 0.00002, "roughness": 0.11, "contrast": 0.1] as Record
            }
            var medium = part.name
            if let study, study.hero == i, let request {
                let main = request.brief.components(separatedBy: " on a ").first ?? request.brief
                medium += " " + main + " " + request.direction + " " + request.style
            }
            SurfaceDetail(medium).apply(&coating, closed: !["grid", "filaments", "tube", "hexGrid"].contains(part.shape),
                                        turned: ["drum", "lathe", "hoop"].contains(part.shape))
            materials.append(coating)
            if let tint = part.edge, part.isTiled {
                materials.append(material("accent-\(i)", "glow", tint))
            }
            if let members = part.structure(i, size: pose.size, budget: cells) {
                objects += members
                continue
            }
            let count = part.shape == "rock" ? 1 : min(part.copies, 20, max(1, Int(pose.size.x / 0.0003)))
            var size = pose.size
            let spacing = size.x / Double(count)
            if count > 1 { size.x = spacing * 0.72 }
            if part.shape == "hoop" || part.shape == "lathe" {
                size.x = max(size.x, size.y / 96, size.z / 32)
            }
            var object = part.shapeData(size: size, seed: seed + i)
            if let study, i == study.hero {
                // Bloodshot works in decimetres from the base. Baku lathes
                // are in metres about the centre of the moving assembly.
                let product = study.piece
                let profile = product.profile.map { [$0[0] / 10, $0[1] / 10 - size.z / 2] }
                object = ["type": "lathe", "profile": profile, "smooth": true]
                if product.flutes >= 2 {
                    let weights = profile.map { row -> Double in
                        let t = row[1] / size.z + 0.5
                        let blend = min(1, max(0, min(t / 0.18, (1 - t) / 0.12)))
                        return blend * blend * (3 - 2 * blend)
                    }
                    object["flutes"] = ["count": product.flutes, "depth": study.relief, "twist": study.twist,
                                         "weights": weights] as Record
                } else { object["segments"] = 120 }
            }
            object["id"] = "part-\(i)"
            object["parent"] = "assembly-\(i)"
            object["material"] = "finish-\(i)"
            if count > 1 {
                object["position"] = [-Double(count - 1) * spacing / 2, 0, 0]
                object["repeat"] = ["count": count, "offset": [spacing, 0, 0]] as Record
            }
            objects.append(object)
            objects += part.relief(i, size: size)
        }
        let bounds = layout.bounds(0)
        let span = max(0.15, bounds.size.span)
        if d.floor != "none" {
            let (finish, tint) = surface(stage.support, finish: d.floor, pigment: study?.sweepColor ?? d.ground)
            var floor = material("support", finish, tint)
            if study != nil && finish == "matte" {
                floor["roughness"] = 0.48
                floor["coat"] = 0.09
                floor["coatRoughness"] = 0.42
            }
            SurfaceDetail(stage.support).apply(&floor, closed: study == nil)
            materials.append(floor)
            if study != nil { objects.append(cyclorama(span: span)) }
            else {
                let width = span * 96
                objects.append(["id": "floor", "type": "box", "position": [0, 0, -0.05],
                                "size": [width, width, 0.1], "material": "support"])
            }
        }
        keyAngle = d.bearing == 0 ? (glass ? -57 : -27) : Double(d.bearing)
        keyDistance = span * 2.6
        keyTarget = bounds.center
        let area = max(glass ? span * 0.89 : 0, 2 * keyDistance * tan(radians(Double(d.softness)) / 2))
        var key: Record = [
            "id": "key", "type": "area", "position": (keyTarget + viewpoint(keyAngle, 41, keyDistance)).xyz,
            "target": keyTarget.xyz, "color": hex(d.light), "size": area, "power": (glass ? 12.0 : 13.5) * keyDistance * keyDistance
        ]
        if glass { key["size"] = min(span * 0.78, area); key["height"] = span * 2.15 }
        var lights = [key]
        if !glass && stage.parts.contains(where: { ["satinMetal", "chrome", "glass", "steel", "enamel"].contains($0.finish) }) {
            let side = keyAngle < 0 ? 122.0 : -122.0
            lights.append(["id": "edge", "type": "area",
                           "position": (keyTarget + viewpoint(side, 19, keyDistance)).xyz,
                           "target": keyTarget.xyz, "size": span * 0.82, "power": 8.5 * keyDistance * keyDistance])
        }
        if glass {
            let (silk, card) = glassBounce(span: span)
            materials.append(silk)
            objects.append(card)
            // Unequal vertical strips graze both sides of a turning vessel.
            // Light the curved sweep separately from the transmitted beam.
            let side = keyAngle < 0 ? 1.0 : -1.0
            for (id, bearing, width, intensity) in [("edge", 109.0, 0.17, 5.2), ("edge-soft", -131.0, 0.31, 3.5),
                                                   ("transmission", 164.0, 1.21, 7.6)] {
                lights.append(["id": id, "type": "area",
                               "position": (keyTarget + viewpoint(side * bearing, 17, keyDistance)).xyz,
                               "target": keyTarget.xyz, "size": span * width, "height": span * 1.53,
                               "round": id == "transmission",
                               "power": intensity * keyDistance * keyDistance])
            }
            lights.append(["id": "wash", "type": "area", "position": [span * -0.7, span * 1.4, span * 1.94],
                           "target": [0, span * 3.1, span * 0.5], "size": span * 3.8, "height": span * 0.95,
                           "power": 6.5 * keyDistance * keyDistance])
        }
        var environment: Record = [
            "color": hex(study?.sweepColor ?? d.backdrop), "strength": 0.78,
            "panorama": ["source": "studio_window", "turn": keyAngle - 64, "strength": glass ? 0.15 : 0.065] as Record
        ]
        var finish: Record = ["view": d.floor == "unlit" ? "Standard" : "AgX", "shutter": 0.34]
        switch d.grade {
        case "ink": finish["passes"] = [["type": "ink", "color": "#101014", "mix": 0.7] as Record]
        case "grain": finish["passes"] = [["type": "grain", "amount": 0.14, "size": 1.25, "seed": seed] as Record]
        case "duotone":
            let stops: [[Any]] = [[0, hex(d.backdrop)], [0.85, hex(d.light)]]
            finish["passes"] = [["type": "palette", "stops": stops, "interpolation": "smooth", "mix": 0.7] as Record]
        case "stepped": finish["passes"] = [["type": "posterize", "levels": 8] as Record]
        case "glow": finish["bloom"] = 0.28
        default: break
        }
        if let request {
            LightBalance(request).prepare(materials: &materials, lights: &lights, environment: &environment,
                                          finish: &finish, target: keyTarget, span: span, angle: keyAngle,
                                          product: study != nil, glass: glass,
                                          graphic: d.floor == "unlit" || ["ink", "stepped", "duotone"].contains(d.grade))
        }
        let map = stage.parts.enumerated().map { "part-\($0.offset + 1) \(String($0.element.name.prefix(72)))" }.joined(separator: ", ")
        scene = ["version": 1, "seed": seed, "intent": String((name + "\n" + map).prefix(1700)), "objects": objects,
                 "materials": materials, "environment": environment, "lights": lights, "finish": finish]
        // A regenerated board may coexist with parts of the previous edit.
        // Never collide with an unrelated set merely because both were first.
        let data = Data(try json(scene).utf8)
        guard data.count < 980_000 else { throw Problem("This set is too large. Reduce its geometry or split it across locations.") }
        let digest = SHA256.hash(data: data).prefix(10).map { String(format: "%02x", $0) }.joined()
        id = "set-\(index)-\(digest)"
    }
}
#endif
