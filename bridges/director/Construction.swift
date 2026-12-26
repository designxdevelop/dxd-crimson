#if os(macOS) && arch(arm64) && canImport(FoundationModels) && !CRIMSON_DISABLE_APPLE_DIRECTOR
import Foundation

func rgb(_ value: String) -> [Int]? {
    let token = value.trimmingCharacters(in: .whitespacesAndNewlines)
    let raw = token.hasPrefix("#") ? String(token.dropFirst()) : token
    guard [3, 6].contains(raw.count), raw.allSatisfy({ $0.isASCII && $0.isHexDigit }) else { return nil }
    let digits = raw.count == 3 ? raw.map({ "\($0)\($0)" }).joined() : raw
    guard let n = Int(digits, radix: 16) else { return nil }
    return [n >> 16, n >> 8 & 255, n & 255]
}

struct Part {
    let name, shape: String
    let width, depth, height: Double
    let anchor: Int
    let mount: String
    let profile: [Int]
    let copies: Int
    let finish: String
    let color: [Int]
    let detail: String
    let role: String
    let tilt: Double
    let edge: [Int]?
    var isTiled: Bool { ["tiles", "honeycomb", "hexGrid"].contains(shape) }
}

func words(_ text: String) -> Set<String> {
    Set(text.lowercased().split(whereSeparator: { !$0.isLetter && !$0.isNumber }).map(String.init))
}

// A material specified in the inventory takes precedence over an inconsistent
// classification in the small per-part pass. Keep authored hex pigments exact.
func surface(_ description: String, finish: String, pigment: [Int]) -> (String, [Int]) {
    let tokens = words(description)
    let explicit = description.split(whereSeparator: { !$0.isHexDigit && $0 != "#" })
        .first(where: { $0.first == "#" && $0.count == 7 }).flatMap { rgb(String($0)) }
    var chosen = finish, color = explicit ?? pigment
    if tokens.contains("unlit") { return ("unlit", color) }
    if !tokens.isDisjoint(with: ["glowing", "emissive", "luminous", "luminescent", "illuminated"]) { return ("glow", color) }
    if finish == "glass" || finish == "unlit" || finish == "glow" { return (finish, color) }
    // Approximate conductor reflectance in sRGB for bare metal. A named
    // coating or an explicit paint colour always wins.
    let conductors = [("brass", [221, 177, 104]), ("copper", [233, 151, 109]),
                      ("bronze", [190, 133, 81]), ("gold", [246, 202, 105]), ("silver", [238, 239, 236])]
    if let (_, tint) = conductors.first(where: { tokens.contains($0.0) }) {
        chosen = "satinMetal"
        if explicit == nil && tokens.isDisjoint(with: ["painted", "coated", "dyed", "anodized", "enamel"]) {
            color = tint.map { Int(Double($0) * (tokens.contains("dark") ? 0.72 : 1)) }
        }
    } else if !tokens.isDisjoint(with: ["aluminium", "aluminum", "stainless", "titanium", "nickel", "steel"]) &&
                tokens.isDisjoint(with: ["painted", "coated", "enameled", "enamel"]) {
        chosen = tokens.isDisjoint(with: ["polished", "spun", "machined", "brushed", "lathed", "satin"]) &&
            tokens.contains("steel") ? "steel" : "satinMetal"
    } else if !tokens.isDisjoint(with: ["plaster", "concrete", "stucco"]) {
        chosen = "plaster"
    } else if !tokens.isDisjoint(with: ["stone", "slate", "basalt", "granite"]) {
        chosen = "stone"
    } else if !tokens.isDisjoint(with: ["oak", "wood", "wooden", "walnut", "teak"]) {
        chosen = "walnut"
    } else if !tokens.isDisjoint(with: ["porcelain", "enamel", "lacquer", "glazed"]) {
        chosen = "enamel"
    }
    return (chosen, color)
}

// The model supplies a component order and functional relationships. Resolve
// them to attachment points using the last structural component, independently
// of what decoration was installed most recently.
@available(macOS 26.0, *)
func construction(_ forms: [Form], notes: [String], intent: String = "") throws -> [Part] {
    guard !forms.isEmpty, forms.count == notes.count else { throw Problem("No component inventory. Describe the main subject.") }
    var parts: [Part] = []
    var support = 0, foot = 0, opening = 0, grid = 0
    let breadth = Double(forms.map(\.width).sorted()[forms.count / 2])
    let context = words(intent)
    let upright = !context.isDisjoint(with: ["upright", "vertical", "tilted", "raised", "within", "suspended"])
    let ordered = forms.indices.filter { forms[$0].role == "base" } + forms.indices.filter { forms[$0].role != "base" }
    for (index, source) in ordered.enumerated() {
        let form = forms[source]
        var role = form.role
        let note = notes[source]
        let tokens = words(note)
        let (finish, swatch) = surface(note, finish: form.finish, pigment: rgb(form.color) ?? [156, 156, 156])
        var coating = finish
        let details = note.split(whereSeparator: { !$0.isHexDigit && $0 != "#" })
            .filter { $0.first == "#" && $0.count == 7 }.compactMap { rgb(String($0)) }
        let edge = details.count > 1 ? details[1] : nil
        if form.shape == "dome" || form.shape == "cone" { role = "cap" }
        if form.shape == "wire" { role = "wire" }
        var width = Double(form.width), depth = Double(form.depth), height = Double(form.height)
        // A single missed millimetre-to-centimetre conversion can dwarf the
        // whole prop. Normalize only an order-of-magnitude outlier.
        if note.contains("mm") && width >= breadth * 3 { width /= 10; depth /= 10; height /= 10 }
        var anchor = support
        var mount = "onTop"
        var profile = form.widths
        var shape = form.shape
        var tilt = 0.0
        var detail = form.detail
        if tokens.contains("hexagonal") { shape = "hexagon" }
        let framework = ["lattice", "grid", "grille", "grating"]
        if !tokens.isDisjoint(with: framework) ||
           (!context.isDisjoint(with: framework) && !tokens.isDisjoint(with: ["nodes", "cells", "framework", "interlocked", "hexagons", "field"])) {
            shape = context.union(tokens).isDisjoint(with: ["hexagons", "hexagonal", "honeycomb"]) ? "grid" : "hexGrid"
        }
        if !tokens.isDisjoint(with: ["filaments", "threads", "seams", "strands", "wires", "fibers", "fibres"]) { shape = "filaments" }
        if !tokens.isDisjoint(with: ["tiles", "tiling", "mosaic", "cells", "tessellation", "honeycomb", "panels"]) {
            shape = context.union(tokens).isDisjoint(with: ["hexagons", "hexagonal", "honeycomb"]) ? "tiles" : "honeycomb"
        }
        if !tokens.isDisjoint(with: ["coil", "spring", "helix"]) { shape = "coil" }
        if tokens.contains("ribbed") || tokens.contains("ribs") { detail = "ribbed" }
        switch shape {
        case "grid", "tiles", "honeycomb", "hexGrid":
            if grid != 0 {
                anchor = grid
                mount = "inFront"
            } else { grid = index + 1 }
            role = "frame"
            depth = min(depth, width * 0.07)
            height = max(height, 0.72 * width)
            if edge != nil && coating == "glow" { coating = tokens.contains("glass") ? "glass" : form.finish }
        case "filaments", "coil":
            role = "strand"
            if grid > 0 {
                anchor = grid
                mount = "inside"
                width = min(parts[grid-1].width * 0.98, max(width, parts[grid-1].width * 0.77))
                height = parts[grid-1].height * 0.98
                depth = min(depth, width * 0.43)
            }
        case "disk":
            shape = "drum"
            height = min(height, width * 0.24)
        case "cylinder", "column": shape = "drum"
        case "wire": shape = "tube"
        case "ring":
            shape = "hoop"
            if upright {
                role = "frame"
                tilt = context.contains("tilted") ? 68 : 90
                height = width
                depth = width * 0.12
                if opening != 0 {
                    anchor = opening
                    mount = "inside"
                    width = parts[anchor - 1].width * 0.80
                    height = width
                    tilt = 108
                }
                opening = index + 1
            }
        case "orb":
            shape = "ellipsoid"
            role = "body"
            if opening != 0 {
                anchor = opening
                mount = "inside"
                width = min(width, parts[opening - 1].width * 0.62)
            }
            height = width
            depth = width
        case "panel":
            shape = "box"
            depth = min(depth, width * 0.12)
        case "dome", "cone", "vessel", "bowl", "turned":
            shape = "lathe"
            switch form.shape {
            case "dome":
                profile = [100, 97, 76, 11]
                height = min(height, width * 0.64)
            case "cone":
                profile = [100, 76, 48, 23]
            case "bowl":
                profile = [28, 71, 93, 100]
            default: break
            }
        case "rock", "extrusion", "hexagon": break
        default: shape = "box"
        }
        switch role {
        case "base":
            height = min(height, width * 0.17)
            if shape == "drum" { depth = width }
            if foot == 0 { foot = index + 1 }
            else { anchor = foot }
        case "verticalSupport":
            height = max(height, breadth * 0.48)
            width = min(width, height * 0.105)
            depth = min(depth, width)
            if shape == "extrusion" && Set(profile).count == 1 && finish == "satinMetal" { shape = "drum" }
        case "crossbar":
            height = min(height, width * 0.18)
            depth = min(depth, height * 1.4)
            if shape == "drum" { shape = "box" }
        case "cap":
            if form.shape == "dome" {
                width = max(width, breadth * 1.24)
                depth = width
            }
        case "button", "frontDetail":
            anchor = role == "button" ? max(foot, 1) : support
            if index > 0 {
                mount = "inFront"
                let target = parts[min(anchor, index) - 1]
                width = min(width, target.width * 0.45)
                height = min(width, target.height * 0.78)
                depth = min(depth, height * 0.56)
                if role == "button" { shape = "box" }
            }
        case "adjacent": anchor = 0
        case "layer", "rim":
            if shape != "hoop" { height = min(height, width * 0.22) }
        case "wire":
            anchor = foot
            mount = "behind"
        default: break
        }
        if shape == "hoop" && tilt == 0 { height = min(height, width * 0.10) }
        if shape == "extrusion" && Set(profile).count == 1 {
            if role == "body" && finish == "satinMetal" {
                shape = "lathe"
                profile = [32, 57, 92, 100]
                height = min(height, width * 0.38)
            } else { shape = "box" }
        }
        if index == 0 { anchor = 0 }
        if index == 0 || !["button", "frontDetail", "wire"].contains(role) {
            support = index + 1
        }
        parts.append(Part(name: note.isEmpty ? form.name : note, shape: shape,
            width: max(0.1, width), depth: max(0.1, depth), height: max(0.1, height),
            anchor: anchor, mount: mount, profile: profile, copies: form.copies,
            finish: coating, color: swatch, detail: detail, role: role, tilt: tilt, edge: edge))
    }
    return parts
}
#endif
