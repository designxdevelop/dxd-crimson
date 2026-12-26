#if os(macOS) && arch(arm64) && canImport(FoundationModels) && !CRIMSON_DISABLE_APPLE_DIRECTOR
import Foundation

typealias Point = SIMD3<Double>

extension Point {
    var xyz: [Double] { [x, y, z] }
    var span: Double { Swift.max(x, y, z) }
}

func hex(_ rgb: [Int]) -> String {
    "#" + rgb.map { String(format: "%02X", $0) }.joined()
}

func pigment(_ color: String, or fallback: [Int]) -> String {
    if color.count == 7 && color.first == "#" && color.dropFirst().allSatisfy({ $0.isHexDigit && $0.isASCII }) {
        return color
    }
    return hex(fallback)
}

// Separate overall transmission from chromatic absorption. Repeated
// crossings of smoky glass need a higher value at each boundary, but
// lifting all channels independently washes out the intended hue.
func glassTint(_ pigment: [Int]) -> [Int] {
    let peak = max(1, Double(pigment.max() ?? 255))
    let light = 255 * pow(peak / 255, 0.22)
    return pigment.map { channel in
        Int((light * max(0.43, pow(Double(channel) / peak, 1.06))).rounded())
    }
}

// The reflected highlight stays the colour of the light. Measure the tint
// over a representative path through two walls, or the bulk of a solid.
func glassMedium(_ pigment: [Int], distance: Double) -> Record {
    let peak = max(1, Double(pigment.max() ?? 255))
    let light = 255 * pow(peak / 255, 0.32)
    let dye = pigment.map { channel in
        Int((light * max(0.31, pow(Double(channel) / peak, 1.68))).rounded())
    }
    return ["color": hex(dye), "distance": max(0.0001, distance)]
}

// A graduated studio bounce card seen through a vessel. Keep the stage,
// shadows and front-surface reflections independent of this backlight.
func glassBounce(span: Double) -> (Record, Record) {
    let ramp: (String, Double, Double, Double, Double) -> Record = { axis, low, high, strength, opacity in
        ["type": "gradient", "space": "generated", "axis": axis, "range": [low, high],
         "strength": strength, "opacity": opacity]
    }
    let silk: Record = ["id": "diffuser", "type": "unlit", "color": "#FFFDF5", "strength": 0.11,
                        "layers": [ramp("Z", 0.07, 0.42, 0.55, 1), ramp("Z", 0.49, 0.88, 0.048, 1),
                                   ramp("X", 0.39, 0.517, 0.053, 0.86), ramp("X", 0.595, 0.8, 0.22, 0.82)]]
    let card: Record = ["id": "refracted-sweep", "type": "box", "material": "diffuser",
                        "size": [6.8 * span, 0.005 * span, 2.14 * span], "position": [0, span, 1.10 * span],
                        "rays": ["camera": false, "diffuse": false, "glossy": false, "shadow": false, "volume": false]]
    return (silk, card)
}

// One continuous floor-to-wall tangent. A box behind a floor leaves a
// diagonal line in the lens and another in the glass at almost every angle.
func cyclorama(span: Double) -> Record {
    var vertices = [[Double]](), faces = [[Int]]()
    func row(_ distance: Double, _ height: Double) {
        let n = vertices.count
        vertices.append([-22 * span, distance * span, height * span])
        vertices.append([22 * span, distance * span, height * span])
        if n > 0 { faces.append([n-2, n-1, n+1, n]) }
    }
    row(-22, 0)
    row(1.6, 0)
    for i in 0...32 {
        let a = Double(i) * .pi / 64
        row(1.8 + 1.6 * sin(a), 1.6 * (1 - cos(a)))
    }
    row(3.4, 1.8)
    row(3.4, 8)
    return ["id": "floor", "type": "mesh", "vertices": vertices, "faces": faces, "smooth": true, "material": "support"]
}

func material(_ id: String, _ finish: String, _ rgb: [Int]) -> Record {
    let color = hex(rgb)
    var m: Record = ["id": id, "color": color]
    switch finish {
    case "unlit":
        m["type"] = "unlit"
    case "mirror", "chrome":
        m["metallic"] = 1
        m["roughness"] = finish == "mirror" ? 0.045 : 0.135
    case "satinMetal":
        m["metallic"] = 0.96
        m["roughness"] = 0.26
        m["anisotropy"] = 0.48
        m["grain"] = ["size": 0.00069, "aspect": 45, "axis": [1, 0, 0], "height": 0.000014,
                      "roughness": 0.105, "contrast": 0.073] as Record
    case "glass":
        m["roughness"] = 0.07
        m["transmission"] = 1
        m["ior"] = 1.49
    case "enamel":
        m["roughness"] = 0.31
        m["coat"] = 0.52
        m["coatRoughness"] = 0.17
        m["layers"] = [["type": "noise", "scale": 270, "space": "object", "bump": 0.000024] as Record]
    case "glow":
        m["emission"] = color
        m["strength"] = 1.8
    case "walnut", "fiber", "steel", "plaster", "stone":
        let source = ["fiber": "jute", "stone": "shore"][finish] ?? finish
        m["texture"] = ["source": "scan:\(source)", "matchColor": true, "relief": 0.78] as Record
        m["roughness"] = 0.5
        if finish == "steel" { m["metallic"] = 1 }
        if finish == "fiber" { m["sheen"] = 0.38 }
    default:
        m["roughness"] = 0.76
        m["layers"] = [["type": "noise", "scale": 95, "bump": 0.00007, "space": "object"] as Record]
    }
    return m
}

@available(macOS 26.0, *)
extension Part {
    // Make the cells as indexed, chamfered solids. A separate band on the
    // face can emit light without turning the whole surface into a lamp.
    private func tiles(_ i: Int, _ extent: Point, budget: Int) -> [Record] {
        let open = shape == "hexGrid"
        let hexagonal = shape == "honeycomb" || open
        let sides = hexagonal ? 6 : 4
        let cols = min(budget, copies > 1 ? max(2, copies) : 7)
        let rows = min(budget, max(2, Int((Double(cols) * extent.z / extent.x).rounded())))
        let w = extent.x / (Double(cols - 1) * (hexagonal ? 1.5 : 2) + 2)
        let h = extent.z / (Double(rows * 2) + (hexagonal ? 1 : 0))
        let d = extent.y * 0.5
        var vertices = [[Double]](), faces = [[Int]](), trim = [[Double]](), outline = [[Int]]()
        for col in 0..<cols {
            let x = -extent.x / 2 + w + Double(col) * w * (hexagonal ? 1.5 : 2)
            for row in 0..<rows {
                let z = -extent.z / 2 + h * Double(1 + row * 2 + (hexagonal ? col % 2 : 0))
                let start = vertices.count
                let band = trim.count
                let depth = d * (0.77 + 0.21 * sin(Double(col) * 1.7 + Double(row) * 0.96))
                let scales = open ? [0.79, 0.967, 0.967, 0.79] : [0.84, 0.954, 0.954]
                let depths = open ? [-depth, -depth, d, d] : [-depth, -depth * 0.78, d]
                for step in scales.indices {
                    for k in 0..<sides {
                        let a = Double(k) * 2 * .pi / Double(sides)
                        let dx = w * (hexagonal ? cos(a) : (k == 0 || k == 3 ? 1.0 : -1.0))
                        let dz = h * (hexagonal ? sin(a) / sin(.pi / 3) : (k < 2 ? 1.0 : -1.0))
                        let scale = scales[step]
                        vertices.append([x + scale * dx, depths[step], z + scale * dz])
                        if step < 2 && edge != nil {
                            let ring = step == 0 ? 0.79 : 0.832
                            trim.append([x + ring * dx, -depth - d * 0.008, z + ring * dz])
                        }
                    }
                }
                if !open {
                    faces.append(Array(start..<(start + sides)))
                    faces.append(Array((start + 2 * sides..<(start + 3 * sides)).reversed()))
                }
                for k in 0..<sides {
                    let j = (k + 1) % sides
                    for step in 0..<(open ? 4 : 2) {
                        let l = start + step * sides
                        let next = start + ((step + 1) % scales.count) * sides
                        faces.append([l + k, next + k, next + j, l + j])
                    }
                    if edge != nil { outline.append([band + k, band + k + sides, band + j + sides, band + j]) }
                }
            }
        }
        var shapes = [["id": "part-\(i)", "parent": "assembly-\(i)", "material": "finish-\(i)", "type": "mesh",
                       "vertices": vertices, "faces": faces] as Record]
        if edge != nil {
            shapes.append(["id": "edge-\(i)", "parent": "assembly-\(i)", "material": "accent-\(i)", "type": "mesh",
                           "vertices": trim, "faces": outline])
        }
        return shapes
    }

    // Open geometry keeps negative space between members and gives a moving
    // camera real parallax. Each curve remains independently editable.
    func structure(_ i: Int, size: Point, budget: Int) -> [Record]? {
        if isTiled { return tiles(i, size, budget: budget) }
        guard ["grid", "filaments", "coil"].contains(shape) else { return nil }
        let x = size.x * 0.5, y = size.y * 0.5, h = size.z * 0.5
        var items: [Record] = []
        func add(_ spec: Record) {
            var member = spec
            member["id"] = items.isEmpty ? "part-\(i)" : "strand-\(i)-\(items.count)"
            member["parent"] = "assembly-\(i)"
            member["material"] = "finish-\(i)"
            items.append(member)
        }
        if shape == "grid" {
            let count = min(16, copies > 1 ? max(2, copies) : 11)
            let length = min(x, h)
            let rail = max(0.00024, length * 0.018)
            let inset = min(rail, y)
            let spacing = Double(count - 1)
            add(["type": "box", "size": [rail, inset * 2, size.z], "bevel": min(rail, inset) * 0.21,
                 "position": [-x + rail / 2, -inset, 0],
                 "repeat": ["count": count, "offset": [(size.x - rail) / spacing, 0, 0]] as Record])
            add(["type": "box", "size": [size.x, inset * 2, rail], "bevel": min(rail, inset) * 0.21,
                 "position": [0, inset, -h + rail / 2],
                 "repeat": ["count": count, "offset": [0, 0, (size.z - rail) / spacing]] as Record])
        } else {
            let coil = shape == "coil"
            let count = coil ? 1 : min(8, copies > 1 ? copies : 8)
            let radius = max(0.00012, min(x, h) * (coil ? 0.054 : 0.018))
            let steps = coil ? 72 : 18
            let bias = i.isMultiple(of: 2) ? -1.0 : 1.0
            let turns = coil ? Double(min(10, copies > 1 ? copies : 4)) : 1.0
            for k in 0..<count {
                let phase = Double(k) * 2 * Double.pi / Double(count)
                var points = [[Double]]()
                for j in 0...steps {
                    let t = Double(j) / Double(steps)
                    let u = min(2, Int(t * 3))
                    let width = Double(profile[u]) + Double(profile[u+1] - profile[u]) * (t * 3 - Double(u))
                    let modulation = 0.52 + 0.48 * width / Double(profile.max() ?? 100)
                    let theta = phase + bias * t * 2 * .pi * turns
                    points.append([x * modulation * cos(theta), y * modulation * sin(theta), (t * 2 - 1) * (h - radius)])
                }
                add(["type": "curve", "points": points, "radius": radius, "smooth": true])
            }
        }
        return items
    }

    // Relief is modelled at the actual contact surface. Linked ribs and
    // screws move with the part and use the very same material datablock.
    func relief(_ i: Int, size: Point) -> [Record] {
        guard copies == 1, size.span >= 0.018, finish != "unlit" else { return [] }
        var trims: [Record] = []
        let parent = "assembly-\(i)"
        let finishID = "finish-\(i)"
        let x = size.x / 2, y = size.y / 2, h = size.z / 2
        func add(_ shape: Record) {
            var spec = shape
            spec["id"] = "detail-\(i)-\(trims.count + 1)"
            spec["parent"] = parent
            spec["material"] = finishID
            trims.append(spec)
        }
        let machined = ["satinMetal", "steel", "chrome"].contains(finish)
        if shape == "drum" && (machined || detail == "grooved" || detail == "seam") {
            let lip = min(h * 0.12, x * 0.044)
            for sign in [-1.0, 1.0] {
                add(["type": "cylinder", "size": [size.x + lip, size.y + lip, lip * 2],
                     "bevel": lip * 0.37, "position": [0, 0, sign * (h - lip * 2.4)], "segments": 56])
            }
        }
        if (shape == "drum" || shape == "lathe") && (detail == "ribbed" || detail == "grooved") {
            add(["type": "cylinder", "size": [size.x * 1.025, size.y * 1.025, h * 0.066],
                 "position": [0, 0, -0.67 * h], "bevel": h * 0.012, "segments": 48,
                 "repeat": ["count": 10, "offset": [0, 0, h * 0.144]] as Record])
        } else if shape == "hoop" && machined && tilt != 0 {
            for side in [-1.0, 1.0] {
                let delta = side * x * 0.048
                add(["type": "torus", "tube": x * 0.009, "radius": x * 0.95, "segments": 64, "smooth": true,
                     "rotation": [tilt, 0, 0], "position": [0, -sin(radians(tilt)) * delta, cos(radians(tilt)) * delta]])
            }
        } else if shape == "lathe" && (role == "cap" || detail == "lip") && x >= 0.01 && y / x < 100 {
            let r = x * Double(profile[0]) / Double(profile.max() ?? 100)
            if r > 0.01 {
                add(["type": "torus", "radius": r * 0.99, "tube": min(h * 0.03, r * 0.022), "segments": 64,
                     "position": [0, 0, -0.96 * h], "smooth": true, "scale": [1, y / x, 1]])
            }
        } else if shape == "box" {
            if detail == "rivets" || (role == "base" && machined) {
                let dia = min(x, y) * 0.106
                for side in [-1.0, 1.0] {
                    add(["type": "cylinder", "size": [dia, dia, dia * 0.45], "position": [-0.82 * x, side * y * 0.73, h],
                         "bevel": dia * 0.10, "segments": 18, "repeat": ["count": 2, "offset": [1.64 * x, 0, 0]] as Record])
                }
            } else if detail == "ribbed" || detail == "inset" || detail == "seam" {
                add(["type": "box", "size": [x * 0.092, y * 0.078, h * 1.68], "position": [-0.77 * x, -y, 0],
                     "bevel": min(x, y, h) * 0.014, "repeat": ["count": 10, "offset": [x * 0.17, 0, 0]] as Record])
            }
        }
        return trims
    }

    // Use the authored profile as a cross-section, normalised to the stated
    // dimensions. Avoid a zero-radius shoulder or a repeated axial vertex.
    func shapeData(size s: Point, seed: Int) -> Record {
        let x = s.x / 2, y = s.y / 2, h = s.z / 2
        let bevel = min(x, y, h) * (role == "button" ? 0.42 : 0.12)
        let width = Double(profile.max() ?? 100)
        let radii = profile.map { x * Double($0) / width }
        let levels = [-h, -h * 0.38, h * 0.38, h]
        switch shape {
        case "lathe":
            var contour = [[0, -h], [radii[0] * 0.92, -h], [radii[0], -0.97 * h]]
            contour += [[radii[1], levels[1]], [radii[2], levels[2]]]
            contour += [[radii[3], 0.97 * h], [radii[3] * 0.92, h], [0, h]]
            if role == "cap" && profile == [100, 97, 76, 11] {
                contour = [[0, -h], [x * 0.95, -h], [x, -0.95 * h]]
                for i in 0...20 {
                    let a = Double(i) / 20 * .pi / 2
                    contour.append([x * cos(a), h * (1.88 * sin(a) - 0.88)])
                }
                contour[contour.count - 1] = [0, h]
            }
            return ["type": "lathe", "profile": contour, "scale": [1, y / x, 1], "segments": 64, "smooth": true]
        case "hexagon":
            var points: [[Double]] = [], faces: [[Int]] = []
            for z in [-h, h] {
                for i in 0..<6 {
                    let a = Double(i) * .pi / 3
                    points.append([x * cos(a), y * sin(a), z])
                }
            }
            faces += [Array((0..<6).reversed()), Array(6..<12)]
            for i in 0..<6 {
                let next = (i + 1) % 6
                faces.append([i, next, next + 6, i + 6])
            }
            return ["type": "mesh", "vertices": points, "faces": faces]
        case "extrusion":
            var points: [[Double]] = [], faces: [[Int]] = []
            for depth in [-y, y] {
                for i in 0..<4 { points.append([radii[i], depth, levels[i]]) }
                for i in (0..<4).reversed() { points.append([-radii[i], depth, levels[i]]) }
            }
            faces += [Array(0..<8), Array((8..<16).reversed())]
            for i in 0..<8 {
                let next = (i + 1) % 8
                faces.append([i, i + 8, next + 8, next])
            }
            return ["type": "mesh", "vertices": points, "faces": faces]
        case "tube":
            let radius = min(x, y, h) * 0.35
            let points = profile.enumerated().map { i, value in
                [Double(value - 50) * (x - radius) / 50, 0, levels[i] * (h - radius) / h]
            }
            return ["type": "curve", "points": points, "radius": radius, "smooth": true]
        case "hoop":
            if tilt != 0 {
                return ["type": "torus", "radius": x * 0.948, "tube": x * 0.052, "segments": 80,
                        "smooth": true, "rotation": [tilt, 0, 0]]
            }
            let tube = min(x * 0.36, h)
            return ["type": "torus", "radius": x - tube, "tube": tube, "segments": 56, "smooth": true,
                    "scale": [1, y / x, h / tube]]
        case "ellipsoid":
            return ["type": "sphere", "size": s.xyz, "segments": 48, "smooth": true]
        case "drum":
            return ["type": "cylinder", "size": s.xyz, "bevel": bevel, "segments": 56]
        case "rock":
            return ["type": "stone", "form": "boulder", "size": s.xyz, "seed": seed]
        default:
            return ["type": "box", "size": s.xyz, "bevel": bevel]
        }
    }
}
#endif
