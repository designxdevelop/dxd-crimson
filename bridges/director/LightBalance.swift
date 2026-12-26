#if os(macOS) && arch(arm64) && canImport(FoundationModels) && !CRIMSON_DISABLE_APPLE_DIRECTOR
import Foundation

/// Interpret the *new* on-device set in scene units before it is serialized.
/// Never run this pass on a loaded project, imported scene or an artist's edits.
/// Values below adjust the response of real light and material nodes. No LUT
/// or per-frame exposure adaptation is applied to the finished film.
struct LightBalance {
    private let direction: String
    private let tokens: Set<String>
    private let ink, background, accent: [Int]?
    private let sourced: Bool

    init(_ input: Request) {
        direction = [input.brief, input.direction, input.style].joined(separator: " ").lowercased()
        tokens = words(direction)
        ink = rgb(input.brand.ink)
        background = rgb(input.brand.background)
        accent = rgb(input.brand.color)
        sourced = !input.site.isEmpty
    }

    private func any(_ fragments: [String]) -> Bool { fragments.contains(where: direction.contains) }
    private func exact(_ color: [Int]) -> Bool { direction.contains(hex(color).lowercased()) }

    // sRGB values are display references. Radiance, tint blending and
    // relative brightness need linear-light arithmetic.
    private func linear(_ c: Int) -> Double {
        let x = Double(c) / 255
        return x <= 0.04045 ? x / 12.92 : pow((x + 0.055) / 1.055, 2.4)
    }

    private func lightness(_ rgb: [Int]) -> Double {
        0.2126 * linear(rgb[0]) + 0.7152 * linear(rgb[1]) + 0.0722 * linear(rgb[2])
    }

    private func blend(_ a: [Int], _ b: [Int], _ amount: Double) -> [Int] {
        zip(a, b).map { x, y in
            let v = linear(x) * (1 - amount) + linear(y) * amount
            let c = v <= 0.0031308 ? v * 12.92 : 1.055 * pow(v, 1 / 2.4) - 0.055
            return Int(min(255, max(0, (c * 255).rounded())))
        }
    }

    private func balance(_ color: [Int]) -> [Int] {
        let hi = color.max() ?? 255, lo = color.min() ?? 0
        if (hi - lo <= 72 && hi >= 183) || exact(color) { return color }
        // An accent specified as the plastic pigment often reappears on
        // the key. Preserve its warmth without filtering every other surface.
        return blend(color, [255, 249, 241], hi - lo > 100 ? 0.74 : 0.44)
    }

    private func color(_ m: Record) -> [Int] { rgb(m["color"] as? String ?? "") ?? [173, 173, 173] }
    private func value(_ d: Record, _ key: String) -> Double { (d[key] as? NSNumber)?.doubleValue ?? 0 }

    func prepare(materials: inout [Record], lights: inout [Record], environment: inout Record,
                 finish: inout Record, target: Point, span: Double, angle: Double,
                 product: Bool, glass: Bool, graphic: Bool) {
        let body = materials.filter {
            $0["id"] as? String != "support" && $0["type"] as? String != "unlit" && value($0, "strength") < 1
        }
        guard !body.isEmpty, !lights.isEmpty, !graphic,
              tokens.isDisjoint(with: ["unlit", "silhouette", "silhouettes", "chiaroscuro", "posterized"]),
              !any(["no lighting", "no lights", "flat color", "flat colour", "flat shading", "one light",
                    "single light", "monochrom", "infrared", "false color", "pitch black", "pitch-black",
                    "ink black", "blackout", "keep dark", "crushed black", "underexpos", "overexpos"]) else { return }
        let directed = !tokens.isDisjoint(with: ["light", "lit", "lights", "lighting", "exposure", "key", "gel",
                                                 "sunset", "dawn", "dusk", "candlelight", "torchlight", "moonlight", "neon"])
        let lowKey = any(["low key", "low-key", "night", "noir", "dim ", "darkness", "in shadow"])
        let locked = any(["exact color", "exact colour", "pure black", "true black", "solid black", "no reflection"])
        let veryDark = body.filter { lightness(color($0)) < 0.055 }.count * 2 >= body.count
        let specular = body.contains { value($0, "metallic") > 0.45 || value($0, "coat") > 0.23 || value($0, "transmission") > 0.3 }
        if !directed && !lowKey {
            lights[0]["color"] = hex(balance(color(lights[0])))
        }
        // Product setups already have dedicated translucent and silhouette
        // lighting. Keep the same geometry, material colors and sweep.
        if glass { return }

        for i in materials.indices {
            let m = materials[i]
            let c = color(m)
            guard m["type"] as? String != "unlit", value(m, "strength") == 0, value(m, "transmission") == 0,
                  !locked, !exact(c) else { continue }
            if m["id"] as? String == "support" {
                // Keep a brand spot color on the subject. If the model also
                // painted the whole support in it, use the page's canvas.
                if sourced, !product, !any(["floor", "ground", "table", "support", "backdrop", "desk"]),
                   let accent, let background, let ink, c == accent, c != background {
                    materials[i]["color"] = hex(blend(background, ink, 0.074))
                }
                continue
            }
            if lightness(c) < 0.013 && !lowKey {
                // A zero-reflectance conductor loses every marking. Restore
                // a small reflectance floor and the dielectric skin of a
                // darkened metal. Exact user colors stay untouched.
                let metal = value(m, "metallic") >= 0.5
                materials[i]["color"] = hex(blend(c, [196, 202, 215], metal ? 0.093 : 0.031))
                if metal && m["coat"] == nil {
                    materials[i]["coat"] = 0.21
                    materials[i]["coatRoughness"] = 0.23
                }
            }
        }
        guard !directed, !lowKey else { return }
        // Only use real fill and contour sources where a surface needs them.
        // Ratio and direction stay in set space as the camera cuts.
        let side = angle < 0 ? 1.0 : -1.0
        if (specular || veryDark) && !product {
            let distance = 2.15 * span
            let strength = veryDark ? 7.8 : 3.6
            lights.append(["id": "bounce", "type": "area", "color": "#E8F0FF",
                           "position": (target + viewpoint(52 * side, 27, distance)).xyz,
                           "target": target.xyz, "round": true,
                           "size": span * 2.15, "height": span * 1.27,
                           "power": strength * distance * distance])
            if let j = lights.firstIndex(where: { $0["id"] as? String == "edge" }) {
                lights[j]["size"] = span * 0.31
                lights[j]["height"] = span * 1.62
                lights[j]["power"] = pow(2.6 * span, 2) * (veryDark ? 17.0 : 9.5)
            }
        }
        if veryDark && !product {
            lights[0]["power"] = value(lights[0], "power") * 1.42
            if var map = environment["panorama"] as? Record {
                map["strength"] = max(0.19, value(map, "strength"))
                environment["panorama"] = map
            }
        }
        // Catch an unreadable subject or a blown-out exposure. The meter
        // measures a real frame and may keep one closer trial at most.
        if !product && finish["meter"] == nil && finish["exposure"] == nil && finish["passes"] == nil {
            finish["meter"] = ["at": 0.48, "range": [veryDark ? 0.21 : 0.245, 0.71], "limit": 0.82] as Record
        }
    }
}
#endif
