#if os(macOS) && arch(arm64) && canImport(FoundationModels) && !CRIMSON_DISABLE_APPLE_DIRECTOR
import Foundation

/// Local, dimensional finishing for the on-device component inventory.
/// Each layer describes an independent physical effect. The renderer also
/// accepts arbitrary combinations of these channels in authored scenes.
struct SurfaceDetail {
    private let terms: Set<String>
    private let raw: String
    init(_ description: String) {
        raw = description.lowercased()
        terms = words(raw)
    }

    private func has(_ names: String...) -> Bool { !terms.isDisjoint(with: names) }

    // Reserve the full scene engine for techniques outside the installed
    // studio contract. A colour name alone is not a rendering technique.
    static func wantsScene(_ input: Request) -> Bool {
        SurfaceDetail([input.brief, input.style, input.direction].joined(separator: " ")).needsScene
    }

    var needsScene: Bool {
        (interference && thickness > 1400) || has("subsurface", "porcelain", "wax", "caustics", "felt", "velvet", "fuzzy",
                            "celadon", "leather", "engraved", "verdigris", "volumetric", "unlit", "posterized") ||
            raw.contains("flat shading") || raw.contains("charcoal drawing") || raw.contains("charcoal sketch")
    }
    private var interference: Bool {
        has("iridescent", "iridescence", "dichroic", "pearlescent", "interference", "opalescent") ||
            raw.contains("thin film") || raw.contains("thin-film")
    }

    private var thickness: Double {
        // Preserve a specified thickness without treating an unrelated size
        // or colour value as a wavelength.
        let parts = raw.split(whereSeparator: { !$0.isNumber && !$0.isLetter && $0 != "." })
        for (i, part) in parts.enumerated() where part.hasSuffix("nm") || part.hasPrefix("nanomet") {
            let n: Substring = part == "nm" || part.hasPrefix("nanomet") ? (i > 0 ? parts[i - 1] : "") : part.dropLast(2)
            if let value = Double(n), (1...2000).contains(value) { return value }
        }
        return 420
    }

    // Translate only the requested properties. The studio has its own
    // parameter units, material restrictions, and a metal cutting-tool map.
    func studio(_ design: inout Record, metal: Bool, glass: Bool, roughness: inout Int) {
        let smooth = raw.contains("no texture") || raw.contains("perfectly smooth") || raw.contains("mirror finish")
        if interference && !raw.contains("no iridescen") && thickness <= 1400 { design["film_nm"] = thickness }
        if glass {
            if has("etched", "frosted", "frosting", "sandblasted") { roughness = 29 }
            if has("dispersion", "dispersive", "prismatic") { design["dispersion"] = 0.014 }
        }
        if metal {
            design["metallic"] = 0.96
            design["anisotropy"] = 0.42
            if !smooth && has("brushed", "milled", "machined", "lathe", "lathed", "spun", "satin") {
                design["relief"] = 0.65
                design["texture_scale"] = 1.65
                design["anisotropy"] = 0.67
                roughness = 27
            }
            if has("copper") && !has("painted", "coated", "oxidized", "tarnished", "lacquered") && !raw.contains("#"),
               let body = design["body"] as? String, let c = rgb(body), c[0] >= c[1], c[1] >= c[2] {
                // Start at the artist's tint, with bare copper's much warmer
                // mirror reflectance. Paint and named hex colors stay exact.
                design["body"] = hex(zip(c, [255, 155, 113]).map { Int(0.38 * Double($0) + 0.62 * Double($1)) })
            }
        }
        if has("matte", "rough", "chalky") && !glass { roughness = 54 }
        if has("polished", "buffed") || raw.contains("mirror finish") { roughness = glass ? 6 : 11 }
        if !smooth && !glass && has("weathered", "aged", "tarnished", "worn", "distressed") {
            design["wear"] = 0.44
            design["weathering"] = 0.32
        }
        if !glass && has("wet", "damp", "rain") { design["wetness"] = 0.65 }
        if has("softbox", "stripbox", "diffuser") && !has("hard") {
            design["softness"] = 3.9
            if has("edge", "rim", "raking", "rakes") {
                design["rim_power"] = 1.35
                if let key = design["key_angle"] as? Int, abs(key) < 53,
                   !has("degrees", "frontal") && !raw.contains("°") {
                    design["key_angle"] = key < 0 ? -62 : 62
                }
            }
            if metal && !has("silhouette", "unlit", "underexpose") {
                design["fill"] = 1.28
                design["exposure"] = 0.45
            }
        }
    }

    func apply(_ shader: inout Record, closed: Bool = true, turned: Bool = false) {
        guard shader["type"] == nil || shader["type"] as? String == "surface",
              !has("unlit", "posterized"), !raw.contains("flat shading") else { return }
        let glass = ((shader["transmission"] as? NSNumber)?.doubleValue ?? 0) > 0.5
        let metal = ((shader["metallic"] as? NSNumber)?.doubleValue ?? 0) > 0.5
        func grain(_ size: Double, _ relief: Double, _ spread: Double, _ variation: Double,
                   _ ratio: Double = 1, rings: Bool = false) -> Record {
            ["size": size, "height": relief, "roughness": spread, "contrast": variation,
             "aspect": ratio, "axis": (rings || has("vertical", "longitudinal")) ? [0, 0, 1] : [1, 0, 0],
             "rings": rings]
        }
        var masks = shader["layers"] as? [Record] ?? []
        let dry = !glass && !metal
        if dry && has("paper", "pages", "cardstock", "parchment", "vellum", "cotton", "cardboard") {
            // Textile scans on a sheet of paper read as a woven sack.
            shader.removeValue(forKey: "texture")
            shader["roughness"] = has("glossy", "coated") ? 0.38 : 0.79
            shader["sheen"] = 0.13
            shader["sheenRoughness"] = 0.69
            shader["grain"] = grain(0.00029, 0.000012, 0.092, 0.07, 3.1)
            masks = [["type": "noise", "space": "object", "scale": 197, "detail": 4,
                      "opacity": 0.14, "roughness": 0.94, "bump": 0.000021] as Record]
        }
        if dry && has("rubber", "rubberized", "elastomer", "silicone", "vulcanized") {
            shader["ior"] = 1.47
            shader["roughness"] = 0.64
            shader["coat"] = 0.028
            shader["grain"] = grain(0.00047, 0.000019, 0.15, 0.08)
        }
        if dry && has("felt", "velvet", "velour", "wool", "suede") {
            shader.removeValue(forKey: "texture")
            shader["sheen"] = has("velvet", "velour") ? 0.73 : 0.42
            shader["sheenRoughness"] = 0.55
            shader["roughness"] = 0.85
            shader["grain"] = grain(0.00034, 0.000074, 0.11, 0.23, 2.6)
        }
        if dry && has("leather", "hide", "leatherbound") {
            shader["roughness"] = 0.47
            shader["coat"] = 0.09
            shader["coatRoughness"] = 0.32
            shader["grain"] = grain(0.00029, 0.000014, 0.19, 0.12)
            masks = [["type": "edge", "space": "object", "scale": 820,
                      "range": [0.015, 0.18], "bump": 0.000075, "roughness": 0.31, "opacity": 0.66]]
        }
        if dry && has("plastic", "resin", "painted", "lacquer", "anodized") {
            shader["ior"] = 1.48
            shader["roughness"] = has("matte", "satin") ? 0.52 : 0.33
            shader["coat"] = has("lacquer", "gloss", "glossy") ? 0.62 : 0.16
            shader["coatRoughness"] = 0.21
            shader["grain"] = grain(0.00049, 0.000008, 0.078, 0.035)
        }
        if closed && dry && has("porcelain", "wax", "alabaster", "celadon", "subsurface") {
            let wax = has("wax", "alabaster")
            shader["subsurface"] = wax ? 0.49 : 0.22
            shader["subsurfaceScale"] = wax ? 0.004 : 0.0012
            shader["subsurfaceRadius"] = [1.0, 0.76, 0.52]
            shader["grain"] = grain(0.00069, 0.000009, 0.065, 0.043)
            if !wax {
                shader["coat"] = 0.61
                shader["coatRoughness"] = 0.12
                shader["coatIor"] = 1.52
            }
        }
        if metal && has("milled", "brushed", "machined", "anodized", "lathed", "spun", "satin") {
            shader.removeValue(forKey: "texture")
            let radial = (turned && has("spun", "lathed", "machined")) || has("radial", "concentric", "circular")
            shader["grain"] = grain(0.00038, 0.000008, 0.14, 0.069, 51, rings: radial)
            shader["anisotropy"] = 0.63
            shader["roughness"] = 0.245
        }
        if glass && has("etched", "frosted", "frosting", "sandblasted", "matte") {
            shader["roughness"] = 0.31
            shader["grain"] = grain(0.00023, 0.000012, 0.1, 0.012)
        }
        if has("polished", "buffed") && !has("unpolished", "matte") {
            shader["roughness"] = metal ? 0.088 : 0.18
            shader["coatRoughness"] = 0.082
        }
        if interference && !raw.contains("no iridescen") {
            shader["thinFilm"] = ["nm": thickness, "ior": has("opal", "pearl", "pearlescent") ? 1.76 : 1.94]
        }
        if !glass && has("weathered", "aged", "patina", "tarnished", "oxidized", "verdigris") && masks.count < 6 {
            var wear: Record = ["type": "noise", "space": "object", "scale": 21.0, "detail": 5.3,
                                "range": [0.51, 0.67], "roughness": 0.8, "bump": 0.000058]
            if metal {
                let green = has("verdigris") || has("copper", "bronze", "brass") && has("patina", "oxidized")
                wear["color"] = green ? "#35746A" : "#543D33"
                wear["metallic"] = 0.04
                wear["opacity"] = green ? 0.9 : 0.63
            }
            masks.append(wear)
        }
        if raw.contains("no texture") || raw.contains("perfectly smooth") {
            masks = []
            shader.removeValue(forKey: "grain")
            shader.removeValue(forKey: "texture")
        }
        if !masks.isEmpty { shader["layers"] = masks }
        else { shader.removeValue(forKey: "layers") }
    }
}
#endif
