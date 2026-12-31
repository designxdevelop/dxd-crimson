#if os(macOS) && arch(arm64) && canImport(FoundationModels) && !CRIMSON_DISABLE_APPLE_DIRECTOR
import Foundation
import FoundationModels

@available(macOS 26.0, *)
@Generable struct Glaze {
    @Guide(description: "The main body color in the user's exact words.")
    var name: String
    @Guide(description: "The sRGB HTML hex value of that color, starting with #.")
    var hex: String
}

// The product stage has exactly one subject. A location, separate prop,
// dialogue, assembly or independent subject motion requires a different set.
@available(macOS 26.0, *)
@Generable struct Product {
    @Guide(description: "Use set by default. Only choose vessel for one explicitly requested lathe-turned object, perfume ONLY when the brief literally asks for a bottle with a stopper, or monolith ONLY for a plain block.", .anyOf(["set", "vessel", "perfume", "monolith"]))
    var shape: String
    @Guide(description: "Single object and defining features, one clause.")
    var subject: String
    @Guide(description: "Body pigment as HTML hex starting with #.")
    var body: String
    @Guide(description: "Metal trim HTML hex starting with #.")
    var trim: String
    @Guide(description: "Studio sweep HTML hex starting with #.")
    var backdrop: String
    @Guide(description: "Surface construction.", .anyOf(["glass", "enamel", "satin", "paper", "tarnish", "metal", "pigment", "agate"]))
    var surface: String
    @Guide(description: "Height in cm.", .range(4...35))
    var height: Int
    @Guide(description: "Radius at widest point in mm.", .range(12...150))
    var radius: Int
    @Guide(description: "Foot width as percent of the widest cross section.", .range(12...100))
    var foot: Int
    @Guide(description: "Lower body width percent.", .range(12...100))
    var belly: Int
    @Guide(description: "Shoulder width percent.", .range(12...100))
    var shoulder: Int
    @Guide(description: "Neck width percent.", .range(12...100))
    var neck: Int
    @Guide(description: "Mouth width percent.", .range(12...100))
    var lip: Int
    @Guide(description: "Open cup, urn or vase? True for hollow objects.")
    var hollow: Bool
    @Guide(description: "Number of vertical flutes. 0 for a smooth body.", .range(0...72))
    var flutes: Int
    @Guide(description: "Key light temperature in Kelvin.", .range(1800...12000))
    var kelvin: Int
    @Guide(description: "Key angle from lens axis in degrees.", .range(-165...165))
    var key: Int

    static func candidate(_ input: Request) -> Bool {
        guard input.allow_studio == true, !SurfaceDetail.wantsScene(input) else { return false }
        let request = words(input.brief + " " + input.direction)
        return !request.isDisjoint(with: ["vase", "vessel", "perfume", "flacon", "monolith", "urn", "bottle"])
            && request.isDisjoint(with: ["landscape", "outdoors", "beach", "room", "hands", "hand", "people", "multiple",
                                         "group", "other", "table", "assembly", "baku", "artwork", "letters", "label", "logo"])
    }

    // Relative to the narrowest section, capped at 4.5 mm. The Baku
    // interior shader measures its reference path from this same wall.
    var wallMetres: Double {
        let widths = [foot, belly, shoulder, neck, lip]
        return min(0.0045, 0.14 * Double(widths.min() ?? 12) * Double(radius) / 1000 / Double(widths.max() ?? 100))
    }

    // Positive radii and monotone height keep the outside contour simple.
    // Each cut serializes the same authored profile, independent of edit order.
    var profile: [[Double]] {
        let widths = [foot, belly, shoulder, neck, lip].map(Double.init)
        let scale = Double(radius) / 100 / (widths.max() ?? 100)
        let h = Double(height) / 10
        let levels = [0.0, 0.39, 0.65, 0.86, 1.0]
        // A single shape-preserving cubic through all landmarks. Forcing a
        // horizontal tangent at every landmark created false ridges along
        // sloping walls and a visible kink below the lip.
        let slopes = widths.indices.dropLast().map { i -> Double in
            let rise = widths[i + 1] - widths[i]
            let interval = levels[i + 1] - levels[i]
            return rise / interval
        }
        let tangent = widths.indices.map { i -> Double in
            guard i > 0, i < slopes.count else { return 0 }
            let a = slopes[i-1], b = slopes[i]
            return a * b > 0 ? 2 * a * b / (a + b) : 0
        }
        var outside = [[Double]]()
        for i in 0..<(widths.count - 1) {
            let interval = levels[i + 1] - levels[i]
            let delta = widths[i + 1] - widths[i]
            for j in 0..<6 {
                let t = Double(j) / 6
                let u = 1.0 - t
                let bend = u * tangent[i] - t * tangent[i + 1]
                let bridge = t * u * interval * bend
                let smooth = t * t * (3.0 - 2.0 * t)
                let r = widths[i] + delta * smooth + bridge
                let z = levels[i] + t * interval
                outside.append([r * scale, z * h])
            }
        }
        outside.append([Double(lip) * scale, h])
        let thickness = wallMetres * 10
        let corner = min(thickness * 0.46, h * 0.016)
        let footRadius = outside[0][0]
        outside[0] = [footRadius, corner]
        var contour = [[0.0, 0.0], [footRadius - corner, 0.0], [footRadius - corner * 0.28, corner * 0.28]]
        if hollow {
            outside[outside.count - 1][1] = h - corner
        }
        contour += outside
        if hollow {
            // Round the lip into a continuous inner wall. The bottom closes
            // below the opening, leaving room for a real pool of transmitted light.
            let r = outside[outside.count - 1][0]
            for step in 1...5 {
                let angle = Double(step) * .pi / 6
                contour.append([r - 0.5 * thickness * (1 - cos(angle)), h - corner * (1 - sin(angle))])
            }
            for v in outside.dropFirst().reversed() { contour.append([v[0] - thickness, v[1]]) }
        }
        contour.append([0, contour.last?[1] ?? h])
        return contour
    }
}

@available(macOS 26.0, *)
struct Studio {
    let product: Product
    var yaw = 0
    var keyAngle: Int
    private var first = true
    let study: ProductPlan?

    let instructions: String
    let aspect: Double
    let single: Bool
    init(_ product: Product, instructions: String, study: ProductPlan? = nil, aspect: Double = 16.0/9, single: Bool = false) {
        self.aspect = aspect
        self.single = single
        self.product = product
        self.study = study
        self.keyAngle = product.key
        self.instructions = instructions
    }

    mutating func take(_ cut: Cut, brand: Brand) throws -> String {
        let glass = product.surface == "glass", metal = product.surface == "metal"
        let elevation = min(cut.elevation, 60)
        var design: Record = [
            "body": pigment(product.body, or: rgb(brand.color) ?? [217, 210, 208]),
            "trim": pigment(product.trim, or: rgb(brand.ink) ?? [196, 166, 97]),
            "backdrop": pigment(product.backdrop, or: rgb(brand.background) ?? [30, 32, 36]),
            "key_angle": keyAngle, "temperature": product.kelvin, "yaw": yaw,
            "texture": glass || metal ? "standard" : product.surface,
            "elevation": elevation, "aim": 0.5, "aperture": cut.frame == "detail" ? 5.6 : 8.0,
            "shutter": 144
        ]
        let look = instructions.lowercased()
        let explicitBackdrop = !words(look).isDisjoint(with: ["background", "backdrop", "sweep", "cyclorama", "seamless"])
        if !explicitBackdrop, let background = rgb(brand.background) { design["backdrop"] = hex(background) }
        else if ["dark studio", "dark sweep", "black background", "dark backdrop"].contains(where: look.contains),
                let background = rgb(product.backdrop), background.reduce(0, +) > 360 {
            design["backdrop"] = "#161923"
        }
        if glass {
            design["transmission"] = 0.975
            design["ior"] = 1.49
            design["body"] = hex(glassTint(rgb(product.body) ?? [248, 250, 252]))
            design["softness"] = 3.7
            design["rim_power"] = 1.45
            design["wall"] = 1.55
            design["fill"] = 1.12
            design["floor"] = 0.29
            if !look.contains("black background") && !look.contains("dark backdrop") { design["glow"] = "#F5F3EC" }
        }
        var roughness = glass ? 8 : (metal || product.surface == "enamel" ? 22 : 41)
        SurfaceDetail(instructions).studio(&design, metal: metal, glass: glass, roughness: &roughness)
        // Once the rig is placed, a subsequent cut must start at the end
        // of the previous key sweep, even as it crosses the camera axis.
        if first, let angle = design["key_angle"] as? Int { keyAngle = angle }
        first = false
        design["key_angle"] = keyAngle
        if product.surface == "enamel" { design["coat"] = 0.54 }
        if product.shape == "vessel" { design["profile"] = product.profile }
        if product.flutes > 0 && product.shape != "monolith" {
            design["flutes"] = product.flutes
            design["depth"] = study?.relief ?? 0.027
            if let twist = study?.twist, twist != 0 { design["twist"] = twist }
        }
        switch cut.camera {
        case "push": design["dolly"] = 0.19
        case "pull": design["dolly"] = -0.26
        case "arcLeft": design["arc"] = -22
        case "arcRight", "track": design["arc"] = 22
        case "rise": design["crane"] = min(15, 60 - elevation)
        case "descend": design["crane"] = -min(15, elevation)
        default: break
        }
        compose(cut, &design)
        let orbit = cut.move == "turn" ? Int((study?.motion.degrees ?? 37).rounded()) : 0
        if cut.move == "lightSweep" || study?.motion.sweep == true {
            let shift = Int((study?.motion.sweepAngle ?? 67).rounded())
            let sweep = keyAngle < 90 ? shift : -shift
            design["sweep"] = sweep
            keyAngle += sweep
        }
        yaw += orbit
        if yaw > 180 { yaw -= 360 }
        if yaw < -180 { yaw += 360 }
        return try json(["shape": product.shape, "orbit": orbit, "light": 100,
                         "roughness": roughness, "design": design] as Record)
    }
}
#endif
