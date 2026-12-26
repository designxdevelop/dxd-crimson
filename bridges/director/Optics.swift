#if os(macOS) && arch(arm64) && canImport(FoundationModels) && !CRIMSON_DISABLE_APPLE_DIRECTOR
import Foundation
import FoundationModels

@available(macOS 26.0, *)
@Generable struct Manufacture {
    @Guide(description: "Name the central object alone, in 1–3 words.")
    var subject: String
    @Guide(description: "Describe its actual three-dimensional silhouette and assembled parts in one sentence. Is it smoothly symmetric around a vertical axis?")
    var geometry: String
    @Guide(description: "What technique would a craftsperson use to make the entire object? One or two words.")
    var process: String

    var isSingleProfile: Bool {
        let method = words(process)
        let description = words(geometry)
        let incompatible = ["asymmetric", "irregular", "assembly", "independently", "handles", "handle", "stopper", "removable"]
        let turned = !method.isDisjoint(with: ["turning", "woodturning", "lathe", "throwing", "wheel", "glassblowing",
                                               "blowing", "blown", "handblown", "spinning", "wheelthrowing", "turnery"])
        let molded = !method.isDisjoint(with: ["molding", "moulding", "molded", "moulded"])
            && !description.isDisjoint(with: ["cylindrical", "circular", "round", "conical", "hollow"])
            && !description.isDisjoint(with: ["vertical", "symmetric", "symmetrical"])
        return (turned || molded) && method.union(description).isDisjoint(with: incompatible)
    }
}

// A single turned part can be manufactured once and photographed by either
// engine. A pedestal is always real geometry, so this branch must keep Baku
// available even on a machine with the fast product studio.
@available(macOS 26.0, *)
@Generable struct Optics {
    @Guide(description: "Describe only the product in the user's words. Include surface features.")
    var subject: String
    @Guide(description: "Is the body hollow with an open mouth?")
    var open: Bool
    @Guide(description: "Copy the exact name of any separate physical stand, riser or plinth. Empty if absent.")
    var support: String
    @Guide(description: "Cross section of that stand. None for a floor or seamless backdrop.", .anyOf(["none", "rectangular", "round", "complex"]))
    var base: String
    @Guide(description: "Strength of requested vertical grooves or ribs, 0 if absent, 1–3 if present.", .range(0...3))
    var relief: Int
    @Guide(description: "Rib spiral angle over full height. Zero if not twisted.", .range(-180...180))
    var twist: Int
}

struct ProductMotion {
    let spin, sweep: Bool
    let still, locked: Bool
    let specifiedAngle: Bool
    let degrees: Double
    let sweepAngle: Double

    init(_ description: String, seconds: Double) {
        let line = description.lowercased()
        func contains(_ terms: [String]) -> Bool { terms.contains(where: line.contains) }
        func matches(_ expression: String) -> Bool {
            line.range(of: expression, options: .regularExpression) != nil
        }
        let fixed = contains(["motionless", "no rotation", "does not rotate", "no spin", "stationary", "without turning",
                              "stays still", "stands still", "perfectly still", "remain still", "and still"])
        let rotation = matches(#"\b(?:turns?|turning|spin(?:s|ning)?|rotat(?:es?|ing|ion)|revolv(?:es?|ing)|turntable)\b"#)
        let movingLight = matches(#"\b(?:light|highlight|lightbox|softbox|lamp|lightstrip|reflection|beam)s?\b.{0,24}\b(?:sweep|slide|cross|pass|travel|glide|move|trace|shift|pan|roll|play|scan)\w*\b"#)
            || matches(#"\b(?:moving|traveling|travelling|sweeping|shifting|raking|sweep(?:s|ing)? a)\s+(?:\w+\s+){0,2}(?:lights?|highlights?|softbox|beam|reflections?)\b"#)
        locked = contains(["camera locked", "locked camera", "locked off", "locked-off", "fixed camera", "camera fixed",
                           "no camera movement", "no camera motion", "static camera", "hold the camera", "steady shot", "steady close", "steady camera", "locked frame"])
        specifiedAngle = contains(["overhead", "top-down", "top down", "straight on", "frontal", "head-on", "elevation",
                                  "degrees", "°", "low angle", "high angle", "low-angle", "high-angle", "eye level",
                                  "eye-level", "from above", "from below", "bird's eye", "flat lay"])
        still = fixed
        spin = rotation && !fixed
        sweep = movingLight && !contains(["static light", "fixed light", "lighting stays still"])
        let rate = contains(["slow", "gradual", "subtle turn"]) ? 7.5 : contains(["rapid", "quick", "fast"]) ? 30.0 : 12.0
        degrees = min(165, seconds * rate) * (contains(["counterclockwise", "anticlockwise"]) ? -1 : 1)
        sweepAngle = min(85, seconds * 14)
    }
}

@available(macOS 26.0, *)
struct ProductPlan {
    let piece: Product
    let motion: ProductMotion
    let relief: Double
    let twist: Int
    let sweepColor: [Int]?
    let support: Part?
    let studio: Bool
    let outlook: Story

    var hero: Int { support == nil ? 1 : 2 }

    // Product coverage is a sequence of camera and lighting decisions. The
    // object remains the same through every cut, including its last pose.
    var coverage: String {
        let motionText = motion.spin ? "The complete product turns steadily." :
            (motion.still ? "The object remains stationary." : "Choose only still or turn for object motion.")
        return """
        Photograph \(piece.subject) exactly as commissioned. \(motionText)
        \(motion.sweep ? "The soft light travels across the surface throughout the sequence." : "")
        \(motion.locked ? "Use the hold camera." : "Make camera movements small and intentional.")
        Let the first view establish the silhouette and later views reveal distinct contours.
        No alteration of the subject, breakage, dissolves, extra objects or effects.
        """
    }

    func direct(_ cut: inout Cut, previous: Cut?) {
        cut.set = 1
        cut.actor = studio ? 0 : hero
        cut.focus = cut.actor
        if motion.locked { cut.camera = "hold" }
        if motion.spin { cut.move = "turn" }
        else if motion.still || motion.sweep { cut.move = motion.sweep ? "lightSweep" : "still" }
        else if !["turn", "still", "lightSweep"].contains(cut.move) { cut.move = "still" }
        if previous == nil && cut.frame == "detail" { cut.frame = "medium" }
        if !motion.locked && !motion.specifiedAngle {
            // Separate an open-mouth view from a low silhouette or edge
            // detail while respecting explicitly directed viewpoints.
            if let prior = previous {
                if abs(prior.elevation - cut.elevation) < 14 || (prior.elevation > 12 && cut.elevation > 12) {
                    cut.elevation = prior.elevation > 12 ? max(4, prior.elevation - 15) : min(36, prior.elevation + 19)
                }
                if abs(prior.angle - cut.angle) < 32 {
                    cut.angle = prior.angle < 0 ? 39 : -39
                }
            } else if piece.hollow {
                cut.elevation = min(21, max(14, cut.elevation))
            }
        }
    }

    func stage(_ design: Design) -> Stage {
        let diameter = Double(piece.radius) / 5
        let finish = ["metal": "satinMetal", "pigment": "matte", "satin": "fiber", "paper": "fiber"][piece.surface] ?? piece.surface
        let body = Part(name: piece.subject, shape: "lathe", width: diameter, depth: diameter,
                        height: Double(piece.height), anchor: hero - 1, mount: "onTop",
                        profile: [piece.foot, piece.belly, piece.shoulder, piece.lip], copies: 1,
                        finish: finish, color: rgb(piece.body) ?? [215, 214, 196], detail: "plain",
                        role: "body", tilt: 0, edge: nil)
        return Stage(design: design, parts: [support, body].compactMap { $0 }, support: design.floor, product: self)
    }
}

@available(macOS 26.0, *)
extension Writer {
    func studyProduct(_ description: String) async throws -> ProductPlan? {
        let request = words(description)
        if !request.isDisjoint(with: ["people", "characters", "landscape", "dialogue", "vehicles", "machinery"]) { return nil }
        // The device model frequently selects the first enum value even for
        // unrelated scenes. Require positive evidence of a turning process
        // and check the described construction before specializing the scene.
        let inspect = "Inspect the physical requirements of the brief. No invention."
        let method = try await Manufacture(ask(description, schema: Manufacture.generationSchema,
                                                budget: 220, physical: true, instructions: inspect))
        guard method.isSingleProfile else { return nil }
        let reading = try await Optics(ask(description, schema: Optics.generationSchema, budget: 310,
                                          physical: true, instructions: inspect))
        guard reading.base != "complex" else { return nil }
        let item = words(reading.subject)
        guard !item.isEmpty, !item.isDisjoint(with: request),
              item.isDisjoint(with: ["pair", "handle", "stopper", "pump", "label", "logo", "letters"]) else { return nil }
        progress("Designing the product profile and its lighting…")
        let prompt = """
        Design only this object as a piece turned on a lathe: \(reading.subject).
        Record its silhouette, choosing distinct widths for a refined and expressive profile.
        Use realistic dimensions, an open lip for hollow vessels, exact pigment and finish.
        Do not include any supports. If ribbed, use the requested number of flutes or choose an appropriate count.
        User: \(description)
        """
        var piece = try await Product(ask(prompt, schema: Product.generationSchema, budget: 425, physical: true))
        guard piece.shape != "perfume", piece.shape != "monolith" else { return nil }
        piece.shape = "vessel"
        piece.subject = reading.subject
        let glaze = try await Glaze(ask("""
        Match the requested pigment of the main object \(reading.subject), excluding background and support.
        \(description)
        """, schema: Glaze.generationSchema, budget: 120, physical: true))
        if rgb(glaze.hex) != nil { piece.body = glaze.hex }
        if item.contains("glass") { piece.surface = "glass" }
        if item.contains("steel") || item.contains("brass") || item.contains("bronze") || item.contains("copper") {
            piece.surface = "metal"
        }
        if !item.isDisjoint(with: ["ceramic", "porcelain", "celadon", "enamel"]) { piece.surface = "enamel" }
        if !item.isDisjoint(with: ["vase", "cup", "urn", "bowl", "vessel"]) || reading.open { piece.hollow = true }
        if !request.isDisjoint(with: ["solid", "closed", "sealed"]) { piece.hollow = false }
        if piece.hollow && request.isDisjoint(with: ["narrow", "tapered", "pointed", "slender", "tiny", "stem", "stemmed"]) {
            // Maintain enough footprint for the bulk of an unweighted open
            // object unless a deliberate slender base has been requested.
            let widest = max(piece.foot, piece.belly, piece.shoulder, piece.neck, piece.lip)
            piece.foot = max(piece.foot, Int(Double(widest) * 0.56))
            if piece.shoulder > piece.neck && piece.neck > piece.lip {
                piece.neck = Int(Double(piece.lip) * 0.92)
            }
        }
        let relieved = !request.isDisjoint(with: ["ribs", "ribbed", "fluting", "flutes", "fluted", "reeded", "reeding", "grooves", "ridged", "ridges"])
        if !relieved { piece.flutes = 0 }
        else if piece.flutes < 2 { piece.flutes = min(72, max(8, Int((Double(piece.radius) * 0.36).rounded()))) }
        let relief = Double(max(1, reading.relief)) * 0.022
        let twist = request.isDisjoint(with: ["spiral", "twisted", "twist", "helical", "spiralling"]) ? 0 : reading.twist
        let hasStand = !request.isDisjoint(with: ["stand", "plinth", "pedestal", "riser", "podium", "dais"])
        let stand = reading.support.trimmingCharacters(in: .whitespacesAndNewlines)
        var support: Part?
        if hasStand {
            guard !stand.isEmpty else { return nil }
            let material = try await Form(ask("""
            Build only this physical support: \(stand). Describe its color and material.
            The product standing on it measures \(piece.radius * 2) mm across and \(piece.height) cm tall.
            A compact stand should be only slightly larger than the product. Use centimetres.
            """, schema: Form.generationSchema, budget: 270, physical: true))
            let footprint = Double(piece.radius) / 5
            let width = min(footprint * 2.3, max(footprint * 1.28, Double(material.width)))
            let height = min(Double(piece.height) * (request.contains("tall") ? 1.35 : 0.22), max(width * 0.085, Double(material.height)))
            let round = reading.base == "round" || !words(stand).isDisjoint(with: ["round", "disc", "disk", "circular", "cylinder", "cylindrical"])
            let finish = surface(stand, finish: material.finish, pigment: rgb(material.color) ?? [80, 82, 84])
            support = Part(name: stand, shape: round ? "drum" : "box", width: width, depth: width, height: height,
                           anchor: 0, mount: "onTop", profile: [100, 100, 100, 100], copies: 1, finish: finish.0,
                           color: finish.1, detail: "plain", role: "base", tilt: 0, edge: nil)
        }
        let studio = input.allow_studio == true && !SurfaceDetail.wantsScene(input) && !hasStand && request.isDisjoint(with: ["baku", "table", "marble", "shelf"])
        let motion = ProductMotion(description, seconds: input.seconds / Double(input.shots))
        let explicit = !request.isDisjoint(with: ["backdrop", "background", "floor", "wall", "cyclorama", "seamless"])
        let sweepColor = explicit ? nil : rgb(input.brand.background) ?? support?.color
        let plan = """
        Product photography only. Plan exactly one setup showing \(piece.subject) \(hasStand ? "on \(stand)" : "").
        Every cut uses this object with its original silhouette, material and finish.
        Describe only the commissioned movement, light, reflections and camera in the brief.
        No transformations, shattering, fantasy, other objects or changes to the product.
        Brief: \(description)
        """
        let outlook = try await Story(ask(plan, schema: Story.generationSchema, budget: 430))
        return ProductPlan(piece: piece, motion: motion, relief: relief, twist: twist, sweepColor: sweepColor,
                           support: support, studio: studio, outlook: outlook)
    }
}
#endif
