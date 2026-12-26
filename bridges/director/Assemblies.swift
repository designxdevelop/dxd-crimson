#if os(macOS) && arch(arm64) && canImport(FoundationModels) && !CRIMSON_DISABLE_APPLE_DIRECTOR
import Foundation

// Mechanisms work in millimetres. Each focus group encloses a functional
// assembly and its travel. Baku receives editable, ordinary scene nodes.
// No code, paths or node identifiers are accepted from the writer.
@available(macOS 26.0, *)
struct Assembly {
    private struct Section {
        let part: Part
        let pose: Pose
        let members: [Record]
        let finishes: [Record]
        let bearing: ClosedRange<Int>
        let elevation: ClosedRange<Int>
    }

    // Each joint targets a specific node, never the entire set. The motion
    // is sampled in set time, so a cut neither restarts the mechanism nor
    // counts time spent in an unrelated location.
    private struct Joint {
        let id: String
        let ease: String
        let keys: (Double, Double, Double) -> [Record]
    }

    private var sections = [Section]()
    private var joints = [Joint]()
    private let palette: Palette
    private let intent: ProductMotion
    private let typeAllowed: Bool
    private let kind: Subject
    private var activity = ""
    private var subject = ""
    private var hero = 1
    private var scale = 1.0
    var parts: [Part] { sections.map(\.part) }
    var instruction: String {
        "\(subject). \(intent.still ? "Keep this mechanism still." : activity) Only film these parts. Show physical cause and effect. Do not move its base."
    }

    // Assemble only a whole, explicitly named instrument. Preserve the
    // generic scene builder for a new shape or a larger environment, even
    // when one of its details happens to have a familiar name.
    enum Subject {
        case keys(carriage: Bool, clip: Bool)
        case transport(lens: Bool)
        case pages(bound: Bool, stylus: Bool)
        case instrument(geared: Bool)

        init?(inventory: Inventory, motion: String) {
            let name = inventory.subject.lowercased()
            var nouns = words(name)
            let details = words(motion + " " + inventory.components.joined(separator: " "))
            // A writer can put the name into the first component and
            // describe only finishes in the subject field. Require a
            // second independent structural cue to recover that owner.
            if let first = inventory.components.first {
                let owner = words(first)
                if !owner.isDisjoint(with: ["body","housing","case","frame","base"]) &&
                    !details.isDisjoint(with: ["key","keys","carriage","typebars","ribbon","platen","drums","keypad"]) {
                    nouns.formUnion(owner.intersection(["calculator","typewriter"]))
                }
            }
            let parts = nouns.union(details)
            guard nouns.isDisjoint(with: ["building", "field", "train", "city", "room", "mountain", "landscape", "garden", "skyline", "island"]) else { return nil }
            if nouns.contains("typewriter") || name.contains("type writer") {
                self = .keys(carriage: true, clip: false)
            } else if nouns.contains("calculator") || name.contains("adding machine") {
                self = .keys(carriage: false, clip: nouns.contains("holder") && !nouns.isDisjoint(with: ["pen", "pencil"]))
            } else if !nouns.isDisjoint(with: ["camera", "projector", "splicer", "transport", "recorder"]) &&
                        !parts.isDisjoint(with: ["film", "reels", "reel", "spools", "spool", "tape"]) {
                self = .transport(lens: nouns.contains("camera") || nouns.contains("projector"))
            } else if !nouns.isDisjoint(with: ["book", "notebook", "binder", "ledger", "journal", "sketchbook", "planner", "pen", "pencil"]) &&
                        !parts.isDisjoint(with: ["pages", "paper", "book", "notebook", "binder", "ledger", "journal", "sketchbook", "planner", "writing", "scribbling"]) {
                let bound = !nouns.isDisjoint(with: ["book", "binder", "notebook", "journal", "ledger", "planner", "sketchbook"])
                self = .pages(bound: bound, stylus: !parts.isDisjoint(with: ["pen", "pencil", "writing", "scribbling", "nib"]))
            } else if !nouns.isDisjoint(with: ["gears", "cogs", "clockwork", "dial", "gauge"]) {
                self = .instrument(geared: !nouns.isDisjoint(with: ["gears", "cogs", "clockwork"]))
            } else { return nil }
        }

        var surfaces: (body: String, trim: String, controls: String, stock: String) {
            let shell: String, work: String, secondary: String, field: String
            switch self {
            case .keys(let typewriter, _):
                shell = "body and housing"
                work = "exposed metal rings and roller shafts"
                secondary = "keys, controls and interior"
                field = typewriter ? "sheet of paper" : "number keys"
            case .transport:
                shell = "camera or recorder body, excluding the lens"
                work = "reel spokes and trim"
                secondary = "film stock and grips"
                field = "small engraved markings"
            case .pages:
                shell = "cover or backing board"
                work = "clip, binding and tip"
                secondary = "pen barrel"
                field = "paper"
            case .instrument:
                shell = "base plate"
                work = "moving wheels and trim"
                secondary = "inset face"
                field = "dial face"
            }
            return (shell, work, secondary, field)
        }
    }

    init(_ kind: Subject, subject: String, sheet: FinishSheet, request: Request) {
        let instructions = [request.brief, request.direction, request.style].joined(separator: " ")
        let duration = request.seconds / Double(max(1, request.shots))
        self.kind = kind
        palette = Palette(sheet: sheet, input: request)
        intent = ProductMotion(instructions, seconds: duration)
        typeAllowed = !SourceStory.silentType(request)
        self.subject = subject.trimmingCharacters(in: .whitespacesAndNewlines.union(.punctuationCharacters))
        switch kind {
        case .keys(let carriage, let clip):
            keyboard(carriage: carriage)
            if clip { instrumentClip() }
        case .transport(let lens):
            transport(lens: lens)
        case .pages(let bound, let stylus):
            ledger(binding: bound, writing: stylus)
        case .instrument(let geared):
            instrument(geared: geared)
        }
        if !words(instructions).isDisjoint(with: ["miniature", "dollhouse"]) { scale = 0.35 }
    }

    func install(_ index: Int, layout: inout Layout, objects: inout [Record], materials: inout [Record]) {
        let group = sections[index - 1]
        let pose = Pose(parent: 0, size: group.pose.size * scale, position: group.pose.position * scale)
        layout.poses.append(pose)
        objects.append(["id": "assembly-\(index)", "type": "group", "parent": "assembly-0",
                        "position": pose.position.xyz, "scale": [scale, scale, scale]])
        objects += group.members
        materials += group.finishes
    }

    func direct(_ cut: inout Cut, step: Int, count: Int, previous: Cut?, portfolio: Bool = false) {
        if intent.locked || (cut.camera == "track" && intent.still) { cut.camera = "hold" }
        if step == 0 && count >= 3 && !intent.specifiedAngle {
            cut.focus = 0
            cut.frame = "wide"
        } else if cut.frame != "wide" {
            if cut.focus < 1 || cut.focus > sections.count { cut.focus = hero }
            if cut.focus == previous?.focus && sections.count > 1 {
                cut.focus = cut.focus % sections.count + 1
            }
        } else { cut.focus = 0 }
        if portfolio && step == 0 && count >= 4 && cut.set > 1 {
            cut.frame = cut.set.isMultiple(of: 2) ? "medium" : "detail"
            cut.focus = cut.set.isMultiple(of: 2) ? 0 : hero
        }
        if portfolio && step > 0 {
            // Keep a causal path through the actual controls. The first
            // sweep goes across the moving pieces, the last returns to
            // the complete mechanism. Begin from the powered component.
            let moving = Array(hero...sections.count) + Array(1..<hero)
            cut.focus = step == count - 1 ? 0 : moving[(step - 1) % moving.count]
            if cut.focus == 0 { cut.frame = "medium" }
            else if cut.frame == "wide" { cut.frame = step == 1 ? "detail" : "medium" }
        }
        let section = sections[(cut.focus == 0 ? hero : cut.focus) - 1]
        if !intent.specifiedAngle {
            func within(_ value: Int, _ limits: ClosedRange<Int>) -> Int {
                min(limits.upperBound, max(limits.lowerBound, value))
            }
            cut.angle = within(cut.angle, section.bearing)
            cut.elevation = within(cut.elevation, section.elevation)
            if let prior = previous, abs(cut.angle - prior.angle) < 12, abs(cut.elevation - prior.elevation) < 12 {
                let up = (section.elevation.upperBound + section.elevation.lowerBound) / 2
                cut.elevation = prior.elevation < up ? section.elevation.upperBound : section.elevation.lowerBound
            }
        }
        cut.actor = intent.still ? 0 : hero
        cut.move = intent.still ? "still" : "articulate"
        let focus = cut.focus > 0 ? section.part.name : subject
        let cue = operation(part: cut.focus, step: step, count: count)
        if portfolio { cut.name = cue.name }
        let motion = intent.still ? "The mechanism remains still." : cue.event
        cut.action = "\(focus). \(motion)"
    }

    // Name what can actually be photographed at each moving joint. Keep
    // the writer's narrative and lens notes in the separate treatment.
    private func operation(part: Int, step: Int, count: Int) -> (name: String, event: String) {
        let end = step == count - 1
        let name = part > 0 ? sections[part - 1].part.name : subject
        if intent.still { return (name, "The mechanism remains still.") }
        switch kind {
        case .transport:
            if end { return ("Stop the reels", "Both reels ease to a stop in the same housing.") }
            switch part {
            case 2: return ("Unwind the stock", "The feed disc turns about its fixed spindle.")
            case 3: return ("Take up the film", "The smaller core gathers the stock at a faster angular speed.")
            case 4: return ("Focus the lens", "The ribbed focus ring slides past the index on the barrel.")
            case 1: return ("Film gate", "Light catches the gate fittings beneath the two turning reels.")
            default: return ("Start the camera", activity)
            }
        case .keys(let carriage, _):
            if end {
                return carriage ? ("The finished page", "The carriage reaches the last position with the page still in the roller.") :
                                  ("Read the result", "The last key rises and the drums settle on the new total.")
            }
            switch part {
            case 2: return (carriage ? "Set the type" : "Enter a figure", "Successive keys press into their collars and spring back.")
            case 3: return carriage ? ("Strike the ribbon", "The typebar swings up to the roller and drops back into its slot.") :
                                      ("Carry the digits", "The register advances only after each key stroke.")
            case 4: return carriage ? ("Advance the paper", "The sheet shifts by one step each time the typebar falls.") :
                                      ("Pencil tray", "The pencil stays seated beside the moving keys.")
            case 1: return ("Control deck", "The housing anchors the moving key bed.")
            default: return (carriage ? "Begin the draft" : "Set the register", activity)
            }
        case .pages(_, let writing):
            if end { return (writing ? "Complete the trace" : "Turn the page", activity) }
            if writing && part == 3 { return ("Follow the nib", "The nib stays on the paper as its direction changes.") }
            if part == 1 { return ("Read both pages", "The bound pages stay fixed against the work surface.") }
            if part == 2 && writing { return ("Trace the curve", "The ink line extends across the scale, following the pen.") }
            return (writing ? "Open the ledger" : "Lift a leaf", activity)
        case .instrument:
            return (name, activity)
        }
    }

    func animate(step: Int, count: Int, seconds: Double) -> [Record] {
        guard !intent.still else { return [] }
        let a = Double(step) / Double(count), b = Double(step + 1) / Double(count)
        return joints.compactMap { joint in
            let keys = joint.keys(a, b, seconds)
            guard !keys.isEmpty else { return nil }
            return ["id": joint.id, "keys": keys, "ease": joint.ease]
        }
    }

    // Trim and body finish come from the writer's own part descriptions.
    // Keep an explicit palette even if the generated base and control
    // colours happen to be nearly identical.
    private struct Palette {
        let shell, metal, detail, paper, accent, ink: Record

        init(sheet: FinishSheet, input: Request) {
            let theme = words([input.brief, input.style, input.direction].joined(separator: " "))
            let flat = theme.contains("unlit")
            func coat(_ sample: Swatch, _ id: String, _ defaultColor: [Int], _ grain: Double = 0) -> Record {
                let finish = sample.finish
                let pigment = rgb(sample.color) ?? defaultColor
                var result = material(id, flat ? "unlit" : finish, pigment)
                if grain > 0 && !flat && result["texture"] == nil && result["grain"] == nil &&
                        !["glass","glow","unlit","chrome"].contains(finish) {
                    result.removeValue(forKey: "layers")
                    result["grain"] = ["size": grain, "height": grain * 0.07,
                                       "roughness": 0.12, "contrast": 0.10] as Record
                }
                return result
            }
            let dark = [33, 36, 41], pale = [235, 230, 216]
            var body = coat(sheet.body, "casing", dark, 0.00068)
            if sheet.body.finish == "matte" && !flat {
                body["roughness"] = 0.53
                body["coat"] = 0.14
                body["coatRoughness"] = 0.36
            }
            shell = body
            let ordinary = !input.site.isEmpty && !SourceSequence.hasTreatment(input, user: Page.redactingLinks(in: input.brief, with: input.brand.name))
            var trim = sheet.trim, signal = sheet.accent, stock = sheet.stock, text = sheet.ink
            if ordinary {
                if !["satinMetal", "chrome", "steel"].contains(trim.finish) { trim.finish = "satinMetal" }
                if rgb(input.brand.color) != nil { signal = Swatch(finish: "enamel", color: input.brand.color) }
                if stock.finish == "glass" { stock.finish = "matte" }
                let a = rgb(stock.color) ?? pale, b = rgb(text.color) ?? dark
                if abs(a.reduce(0,+) - b.reduce(0,+)) < 228 {
                    text = Swatch(finish: "matte", color: a.reduce(0,+) > 375 ? hex(dark) : hex(pale))
                }
            }
            metal = coat(trim, "machined", [193, 186, 170])
            detail = coat(sheet.controls, "graphite", dark, 0.00033)
            paper = coat(stock, "stock", pale, 0.00018)
            accent = coat(signal, "signal", [186, 94, 43], 0.0002)
            ink = coat(text, "ink", [45, 49, 55])
        }

        var all: [Record] { [shell, metal, detail, paper, accent, ink] }

        func legend(on surface: String) -> String {
            func brightness(_ m: Record) -> Double {
                let c = rgb(m["color"] as? String ?? "") ?? [0,0,0]
                return 0.2126 * Double(c[0]) + 0.7152 * Double(c[1]) + 0.0722 * Double(c[2])
            }
            let base = brightness(all.first { $0["id"] as? String == surface } ?? shell)
            return abs(brightness(paper) - base) > abs(brightness(ink) - base) ? "stock" : "ink"
        }
    }

    /// One component with meaningful subpart names, relative to a focus box.
    /// Repeating geometry uses linked duplicates. Nest the duplicates under
    /// a transform to animate e.g. a whole wheel, including its spokes.
    private struct Kit {
        let index: Int
        var members = [Record]()
        var finishes = [Record]()
        var root: String { "assembly-\(index)" }

        mutating func node(_ id: String, _ type: String, _ at: Point, _ finish: String?, within: String? = nil,
                           angle: Point = .zero, array: Record? = nil, _ spec: Record = [:]) {
            var node = spec
            node["id"] = id
            node["type"] = type
            node["position"] = (at / 1000).xyz
            node["parent"] = within ?? root
            if let finish { node["material"] = finish }
            if let array { node["repeat"] = array }
            if angle != .zero { node["rotation"] = angle.xyz }
            members.append(node)
        }

        mutating func box(_ id: String, _ finish: String, _ at: Point, _ size: Point, _ bevel: Double = 0.3,
                          within: String? = nil, angle: Point = .zero, array: Record? = nil) {
            node(id, "box", at, finish, within: within, angle: angle, array: array,
                 ["size": (size / 1000).xyz, "bevel": min(bevel, size.min() * 0.46) / 1000])
        }

        mutating func disk(_ id: String, _ finish: String, _ at: Point, _ radius: Double, _ length: Double,
                           within: String? = nil, angle: Point = .zero, array: Record? = nil, edges: Int = 56) {
            node(id, "cylinder", at, finish, within: within, angle: angle, array: array,
                 ["size": [radius / 500, radius / 500, length / 1000], "segments": edges,
                  "bevel": min(0.62, radius * 0.12, length * 0.26) / 1000])
        }

        mutating func ring(_ id: String, _ finish: String, _ at: Point, _ radius: Double, _ tube: Double,
                           within: String? = nil, angle: Point = .zero, array: Record? = nil) {
            node(id, "torus", at, finish, within: within, angle: angle, array: array,
                 ["radius": radius / 1000, "tube": tube / 1000, "smooth": true, "segments": 64])
        }

        mutating func turned(_ id: String, _ finish: String, _ at: Point, _ profile: [[Double]],
                             within: String? = nil, angle: Point = .zero) {
            node(id, "lathe", at, finish, within: within, angle: angle, [
                "profile": profile.map { p in p.map { $0 / 1000 } }, "segments": 72, "smooth": true
            ])
        }

        mutating func path(_ id: String, _ finish: String, _ points: [Point], _ radius: Double,
                           within: String? = nil, array: Record? = nil, draw: Bool = false) {
            var spec: Record = ["points": points.map { ($0 / 1000).xyz }, "radius": radius / 1000, "smooth": true]
            if draw { spec["draw"] = 0 }
            node(id, "curve", .zero, finish, within: within, array: array, spec)
        }

        func row(_ count: Int, _ offset: Point) -> Record {
            ["count": count, "offset": (offset / 1000).xyz]
        }

        func radial(_ count: Int, arc: Double = 360, center: Point = .zero) -> Record {
            ["count": count, "rotation": [0, 0, arc / Double(count)], "pivot": (center / 1000).xyz]
        }

        // Deep rim, face and strap shoulders, not coincident cylinders.
        mutating func hub(_ id: String, _ radius: Double, _ depth: Double, within: String, base: Double = 0) {
            let w = radius, d = depth
            turned(id, "machined", Point(0, 0, base), [
                [0,0], [0.94*w,0], [w,0.06*d], [w,0.68*d], [0.96*w,0.78*d],
                [0.72*w,0.78*d], [0.72*w,0.92*d], [0.67*w,d], [0,d]
            ], within: within)
            disk(id + "-cap", "graphite", Point(0, 0, base + d), w * 0.46, 0.8, within: within)
            box(id + "-slot", "machined", Point(0, 0, base + d + 0.48), Point(w * 0.58, 0.95, 0.24), within: within)
        }

        mutating func screws(_ id: String, _ at: Point, _ offset: Point, normal: Point = .zero, within: String? = nil) {
            disk(id, "machined", at, 2.65, 1.2, within: within, angle: normal, array: row(2, offset), edges: 28)
            let outward = normal == .zero ? Point(0,0,0.62) : Point(0,-0.62,0)
            box(id + "-cut", "graphite", at + outward, Point(3.18,0.65,0.22), 0.04,
                within: within, angle: normal, array: row(2, offset))
        }
    }

    private func kit() -> Kit { Kit(index: sections.count + 1) }

    private mutating func add(_ kit: Kit, _ name: String, _ center: Point, _ extent: Point,
                              bearing: ClosedRange<Int> = -45...45, elevation: ClosedRange<Int> = 19...64) {
        let part = Part(name: name, shape: "assembly", width: extent.x / 10, depth: extent.y / 10, height: extent.z / 10,
                        anchor: 0, mount: "world", profile: [100,100,100,100], copies: 1, finish: "satinMetal",
                        color: rgb(palette.shell["color"] as? String ?? "") ?? [40,40,40],
                        detail: "plain", role: "assembly", tilt: 0, edge: nil)
        let pose = Pose(parent: 0, size: extent / 1000, position: center / 1000)
        let finishes = sections.isEmpty ? palette.all + kit.finishes : kit.finishes
        sections.append(Section(part: part, pose: pose, members: kit.members, finishes: finishes,
                                bearing: bearing, elevation: elevation))
    }

    // Film, bearings and geared wheels share the same timebase. Limit the
    // angular step per second to avoid reversing the spokes at normal fps.
    private mutating func drive(_ id: String, _ axis: Point, rate: Double, home: Point = .zero) {
        joints.append(Joint(id: id, ease: "linear") { a, b, seconds in
            let degrees = min(29950, abs(rate) * seconds / (b - a)) * (rate < 0 ? -1.0 : 1.0)
            // Smoothly run up and coast to rest at the first and last
            // seconds of a set. A symmetric velocity ramp keeps drive
            // ratios exact even when other sets interrupt this one.
            let ramp = min(0.22, (b - a) * 0.45)
            func position(_ t: Double) -> Double {
                if t <= ramp { return t * t / (2 * ramp * (1 - ramp)) }
                if t >= 1 - ramp { return 1 - (1 - t) * (1 - t) / (2 * ramp * (1 - ramp)) }
                return (t - ramp / 2) / (1 - ramp)
            }
            let samples = a < ramp || b > 1 - ramp ? 12 : 1
            return (1...samples).map { i in
                let t = Double(i) / Double(samples)
                return ["t": t, "rotation": (home + axis * (degrees * position(a + (b - a) * t))).xyz]
            }
        })
    }

    // A set of related travellers can read the same function (e.g. pen tip
    // and the visible length of a stroke). All times are relative to the cut.
    private mutating func travel(_ id: String, _ channel: String, samples: Int = 1, ease: String = "linear",
                                 _ sample: @escaping (Double) -> Any) {
        joints.append(Joint(id: id, ease: ease) { a, b, _ in
            (1...samples).map { i in
                let t = Double(i) / Double(samples)
                return ["t": t, channel: sample(a + t * (b - a))]
            }
        })
    }

    /// Shared film transport. Two flange wheels face the operator, connected
    /// by a backplane and two axles. Both rotate about the shaft in local Z.
    private mutating func transport(lens: Bool) {
        let forward = Point(90, 0, 0)
        let side = Point(0, 90, 0)
        var body = kit()
        body.box("shoe", "graphite", Point(0,0,-52), Point(132,72,10), 3)
        body.box("carrier", "machined", Point(0,0,-45), Point(156,74,5), 2)
        body.box("magazine", "casing", Point(0,0,4), Point(188,84,96), 10)
        body.box("seam", "machined", Point(-7,-42,4), Point(151,3,81), 1.4)
        body.box("access", "graphite", Point(-7,-44,4), Point(148,2.6,78), 1.2)
        body.box("ribs", "casing", Point(-61,-46,3), Point(2.3,2.2,52), 1.1,
                 array: body.row(12, Point(5,0,0)))
        for z in [-29.0, 37.0] {
            body.screws(z > 0 ? "upper" : "lower", Point(-74,-45.5,z), Point(134,0,0), normal: forward)
        }
        body.box("transport-trim", "signal", Point(24,-46,18), Point(52,2,4.8), 1.0)
        body.disk("governor", "machined", Point(26,-48,-7), 15, 7, angle: forward)
        body.disk("governor-wheel", "casing", Point(26,-52,-7), 12, 3, angle: forward)
        body.disk("detent", "signal", Point(30,-54,-11), 2.2, 1, angle: forward, edges: 24)
        body.box("intake", "graphite", Point(-64,0,52), Point(24,44,8), 2, array: body.row(2, Point(128,0,0)))
        add(body, "Magazine and film gate", Point(0,0,57), Point(188,108,114), bearing: -38...38, elevation: 6...21)

        for i in 0...1 {
            let id = i == 0 ? "supply" : "take-up"
            var wheel = kit()
            let radius = 57.0
            wheel.box(id + "-stay", "casing", Point(0,14,-24), Point(29,18,83), 4)
            wheel.disk(id + "-axle", "machined", Point(0,9,0), 9, 29, angle: forward)
            wheel.node(id + "-plane", "group", Point(0,4,0), nil, angle: forward)
            wheel.node(id, "group", .zero, nil, within: id + "-plane")
            let r = i == 0 ? 44.0 : 34.0
            wheel.disk(id + "-stock", "graphite", Point(0,0,4), r, 16, within: id)
            wheel.ring(id + "-lip", "signal", Point(0,0,11.7), r - 0.2, 0.68, within: id)
            for z in [-6.0, 14.0] {
                let flange = id + (z < 0 ? "-rear" : "-face")
                wheel.turned(flange, "machined", Point(0,0,z), [
                    [49,-1.2], [56.4,-1.2], [radius,-0.6], [radius,0.6], [56.4,1.3],
                    [49,1.3], [48,0.7], [48,-0.7], [49,-1.2]
                ], within: id)
                wheel.box(flange + "-rib", "machined", Point(31,0,z), Point(38,11,2.5), 1.1,
                          within: id, array: wheel.radial(6))
                wheel.disk(flange + "-center", "machined", Point(0,0,z), 18, 2.8, within: id)
            }
            wheel.box(id + "-tab", "signal", Point(32,0,15.35), Point(29.5,7,0.44), within: id)
            wheel.ring(id + "-bead", "machined", Point(0,0,15.3), 54, 0.5, within: id)
            wheel.hub(id + "-hub", 13, 4.8, within: id, base: 15.3)
            wheel.disk(id + "-rivet", "graphite", Point(51.6,0,15.4), 1.6, 0.55, within: id,
                       array: wheel.radial(6), edges: 24)
            add(wheel, i == 0 ? "Supply reel" : "Take-up reel", Point(i == 0 ? -59 : 59,-3,173),
                Point(114,50,118), bearing: -40...40, elevation: 7...28)
            drive(id, Point(0,0,1), rate: 2950 / r)
        }
        hero = 2
        activity = "The supply reel feeds the take-up reel, which turns faster around its smaller core."
        if lens {
            var barrel = kit()
            barrel.node("optical-axis", "group", Point(-46,0,0), nil, angle: side)
            let axis = "optical-axis"
            barrel.turned("objective", "graphite", .zero, [
                [0,0], [33,0], [35,3], [35,16], [30,19], [29,43], [34,51],
                [39,67], [40,83], [39,85], [36,85], [33,82], [29,68], [0,68]
            ], within: axis)
            barrel.disk("bayonet", "machined", Point(0,0,6), 36, 8, within: axis)
            barrel.disk("iris-ring", "signal", Point(0,0,15), 35.6, 2.25, within: axis)
            barrel.node("focus-ring", "group", Point(0,0,31), nil, within: axis)
            barrel.disk("barrel", "casing", .zero, 33, 23, within: "focus-ring")
            barrel.box("grip", "graphite", Point(33,0,0), Point(2.5,2,19.5), 0.7,
                       within: "focus-ring", array: barrel.radial(70))
            barrel.box("index", "stock", Point(34.4,0,0), Point(0.5,2,18), within: "focus-ring")
            barrel.ring("front-bead", "machined", Point(0,0,83.6), 39.5, 0.88, within: axis)
            barrel.finishes.append(["id": "optical", "color": "#121b24", "roughness": 0.046, "ior": 1.72,
                                    "thinFilm": ["nm": 432, "ior": 1.37] as Record])
            barrel.node("lens", "sphere", Point(0,0,69), "optical", within: axis,
                        ["size": [0.061,0.061,0.014], "smooth": true, "segments": 64])
            add(barrel, "Knurled focusing ring and lens", Point(139,0,64), Point(94,82,82),
                bearing: 43...65, elevation: 9...22)
            travel("focus-ring", "rotation", samples: 5) { [0,0,35 * sin($0 * 2 * .pi)] }
        }
    }

    /// Index the stock after the strike. Different keys play the same
    /// staggered score as their typebar and the escapement. End each tap
    /// fully released, even if its cut is the final cut of this set.
    private static func taps(_ seconds: Double) -> Int { min(6, max(1, Int((seconds * 1.2).rounded()))) }

    private mutating func tap(_ id: String, _ home: Point, _ offset: Point,
                              rotation: Bool = false, phase: Int? = nil, rows: Int = 3) {
        let channel = rotation ? "rotation" : "position"
        joints.append(Joint(id: id, ease: "smooth") { a, b, seconds in
            let n = Self.taps(seconds)
            let base = Int((a / (b - a)).rounded()) * n
            var timeline = [Record]()
            for k in 0..<n where phase == nil || (base + k) % rows == phase {
                let lag = rotation ? 0.08 : 0
                for (t, weight) in [(0.10,0.0), (0.32,1.0), (0.42,0.94), (0.66,0.0)] {
                    let at = home + offset * weight
                    timeline.append(["t": (Double(k) + t + lag) / Double(n),
                                     channel: rotation ? at.xyz : (at / 1000).xyz])
                }
            }
            return timeline
        })
    }

    private mutating func index(_ id: String, _ home: Point, _ extent: Point, rotation: Bool = false) {
        let channel = rotation ? "rotation" : "position"
        joints.append(Joint(id: id, ease: "smooth") { a, b, seconds in
            let n = Self.taps(seconds)
            var timeline = [Record]()
            for k in 0..<n {
                for (t, advanced) in [(0.5,0.0), (0.83,1.0)] {
                    let value = a + (b - a) * (Double(k) + advanced) / Double(n)
                    let at = home + extent * value
                    timeline.append(["t": (Double(k) + t) / Double(n),
                                     channel: rotation ? at.xyz : (at / 1000).xyz])
                }
            }
            return timeline
        })
    }

    /// Mechanical keyboards and adding machines share the same key bed,
    /// plungers and timing. Their downstream motion is different.
    private mutating func keyboard(carriage: Bool) {
        let width = carriage ? 266.0 : 119
        let depth = carriage ? 216.0 : 175
        let front = -depth / 2
        var casing = kit()
        casing.box("feet", "graphite", Point(0,0,-18), Point(width - 17,depth - 21,6), 2.6)
        casing.box("base", "casing", Point(0,0,-4), Point(width,depth,25), 6)
        casing.box("seam", "machined", Point(0,0,8), Point(width - 3,depth - 3,3), 1.2)
        casing.box("bed", "graphite", Point(0,0,10), Point(width - 4,depth - 4,4), 1.8)
        casing.box("sides", "casing", Point(-width/2 + 6,1,14), Point(12,depth - 2,16), 4.9,
                   array: casing.row(2, Point(width - 12,0,0)))
        casing.box("bezel", "casing", Point(0,front + 6,14), Point(width - 5,12,16), 4.5)
        casing.box("badge", "signal", Point(-width * 0.23,front - 0.2,-1), Point(width * 0.23,1.2,6.5))
        if carriage {
            casing.box("basket", "casing", Point(0,49,30), Point(width,116,52), 8)
            casing.box("guide", "machined", Point(0,-9.6,29), Point(221,2.6,20), 1.2)
            casing.box("shield", "graphite", Point(0,40,56), Point(223,91,4), 1.4)
            casing.box("space", "signal", Point(0,front + 21.5,19), Point(128,14,11), 4)
        }
        if carriage {
            for i in casing.members.indices {
                if let p = casing.members[i]["position"] as? [Double] {
                    casing.members[i]["position"] = [p[0], p[1], p[2] - 0.019]
                }
            }
        }
        add(casing, "Housing", Point(0,0,carriage ? 40 : 21),
            Point(width,depth,carriage ? 80 : 44), bearing: -45...45, elevation: 26...55)

        var keys = kit()
        let names = carriage ? ["ZXCVBNM", "ASDFGHJKL", "QWERTYUIOP"] : ["0.=+", "123-", "456*", "789/"]
        let pitch = carriage ? 22.0 : 21.5
        let first = carriage ? 45.0 : 28.0
        let mid = Double(names.count - 1) * pitch / 2
        let rise = carriage ? 6.0 : 1.5
        for (row, labels) in names.enumerated() {
            let y = Double(row) * pitch - mid
            let z = Double(row) * rise
            let x = -Double(labels.count - 1) * pitch / 2
            let active = carriage ? [2, 4, 6][row] : [0, 2, 0, 1][row]
            let press = "plunger-\(row)"
            keys.node(press, "group", .zero, nil)
            tap(press, .zero, Point(0,0,-5.2), phase: row, rows: names.count)
            keys.disk("stems-\(row)", "machined", Point(x,y,z / 2 - 8), 3.35, 12 + z,
                      array: keys.row(labels.count, Point(pitch,0,0)), edges: 20)
            for (col, label) in labels.enumerated() {
                let parent = col == active ? press : nil
                let id = "key-\(row)-\(col)"
                let at = Point(x + Double(col) * pitch, y, z)
                let light = !carriage && col < 3
                let color = carriage ? "graphite" : (light ? "stock" : "signal")
                if carriage {
                    keys.disk(id + "-rim", "machined", at, 9.15, 6.4, within: parent, edges: 32)
                    keys.disk(id, color, at + Point(0,0,3.3), 7.65, 1, within: parent, edges: 32)
                } else {
                    keys.box(id, color, at, Point(18.5,18.5,10.5), 3.5, within: parent)
                }
                if typeAllowed {
                    keys.node(id + "-mark", "letters", at + Point(0,-2.55,carriage ? 3.88 : 5.36),
                              palette.legend(on: color), within: parent, angle: Point(-90,0,0),
                              ["text": String(label), "height": 0.0055, "depth": 0.00015, "bevel": 0.000018])
                }
            }
        }
        add(keys, "Stepped keys", Point(0,front + first + mid,47), Point(carriage ? 219 : 86, 2 * mid + 20,35),
            bearing: -46...46, elevation: 28...69)
        hero = 2
        if carriage {
            typebars()
            activity = "A key dips. The typebar strikes, then the carriage advances by one notch."
        } else {
            counter()
            activity = "A key drops, indexing the numbered drums just behind it."
        }
    }

    private mutating func typebars() {
        var bars = kit()
        bars.box("teeth", "machined", Point(-62,0,0), Point(3.5,48,4.8), 1.1,
                 array: bars.row(25, Point(5,0,0)))
        bars.disk("spools", "graphite", Point(-90,0,2), 23, 11, array: bars.row(2, Point(180,0,0)))
        bars.disk("spool-caps", "machined", Point(-90,0,8), 21.8, 2, array: bars.row(2, Point(180,0,0)))
        bars.disk("spool-spindles", "graphite", Point(-90,0,10), 7, 3, array: bars.row(2, Point(180,0,0)))
        bars.node("striker", "group", Point(0,16,4), nil)
        bars.box("type-arm", "machined", Point(0,-18,0), Point(4,36,3.2), within: "striker")
        bars.box("slug", "signal", Point(0,-36,1), Point(8,5,6), within: "striker")
        tap("striker", .zero, Point(-112,0,0), rotation: true)
        add(bars, "Typebar and ribbon spools", Point(0,25,82), Point(227,54,51),
            bearing: -24...24, elevation: 35...66)

        var paper = kit()
        let axis = Point(0,90,0)
        paper.node("carriage", "group", Point(27,0,0), nil)
        let parent = "carriage"
        paper.disk("roller", "graphite", Point(0,0,0), 19, 244, within: parent, angle: axis)
        paper.disk("knobs", "machined", Point(-129,0,0), 15, 14, within: parent,
                   angle: axis, array: paper.row(2, Point(258,0,0)))
        paper.box("sheet", "stock", Point(0,18.8,41), Point(192,0.4,114), 0.1, within: parent)
        paper.disk("rail", "machined", Point(0,-13,15), 2.75, 241, within: parent, angle: axis)
        paper.disk("pinch", "graphite", Point(-79,-13,15), 5, 12, within: parent, angle: axis,
                   array: paper.row(2, Point(158,0,0)))
        paper.box("brackets", "casing", Point(-115,0,-16), Point(10,41,45), 4,
                  within: parent, array: paper.row(2, Point(230,0,0)))
        for j in 0..<4 {
            let length = [77.0,142,114,129][j]
            paper.box("line-\(j)", j == 0 ? "signal" : "ink", Point(length/2 - 77,18.51,79 - Double(j)*12),
                      Point(length,0.23,j == 0 ? 4 : 1.45), 0.09, within: parent)
        }
        index(parent, Point(27,0,0), Point(-54,0,0))
        add(paper, "Paper carriage", Point(0,74,111), Point(326,44,196), bearing: -38...38, elevation: 9...34)
    }

    private mutating func instrumentClip() {
        var rack = kit()
        rack.box("clip-arm", "casing", Point(0,0,-6), Point(18,116,10), 4.5)
        rack.disk("pencil", "graphite", .zero, 4.6, 131, angle: Point(90,0,0), edges: 8)
        rack.disk("sleeve", "machined", Point(0,65,0), 4.65, 7, angle: Point(90,0,0))
        rack.disk("eraser", "signal", Point(0,72,0), 4.65, 8, angle: Point(90,0,0))
        rack.turned("sharpened", "stock", Point(0,-65,0), [[0,0],[4.5,0],[1.1,12],[0,12]], angle: Point(90,0,0))
        rack.turned("graphite-tip", "graphite", Point(0,-77,0), [[0,0],[1.1,0],[0,3.7]], angle: Point(90,0,0))
        rack.ring("band", "machined", Point(0,-40,0), 5.2, 1.1, angle: Point(90,0,0),
                  array: rack.row(2, Point(0,80,0)))
        add(rack, "Pencil clip", Point(67,-1,28), Point(18,162,22), elevation: 26...56)
    }

    private mutating func counter() {
        var register = kit()
        register.box("bridge", "casing", Point(0,0,-2), Point(118,54,25), 5)
        register.box("recess", "graphite", Point(0,-2,10), Point(92,43,4), 2)
        for i in 0..<4 {
            let id = "drum-\(i)"
            let center = Point(31.5 - 21 * Double(i),-2,15)
            register.node(id, "group", center, nil)
            register.disk(id + "-wheel", "graphite", .zero, 15, 19.6, within: id, angle: Point(0,90,0))
            register.disk(id + "-trim", "machined", Point(9.7,0,0), 15.55, 0.95, within: id, angle: Point(0,90,0))
            for digit in 0..<10 {
                let a = Double(digit) * 36 + 28
                let at = Point(0,-15.22 * sin(radians(a)),15.22 * cos(radians(a)))
                if typeAllowed {
                    register.node(id + "-\(digit)", "letters",
                                  at - Point(0, 2.8 * cos(radians(a)), 2.8 * sin(radians(a))),
                                  palette.legend(on: "graphite"), within: id, angle: Point(a - 90,0,0),
                                  ["text": String(digit), "height": 0.006, "depth": 0.00015, "bevel": 0.000018])
                } else {
                    register.box(id + "-\(digit)", digit == 0 ? "signal" : "stock", at, Point(7,1.5,0.45),
                                 within: id, angle: Point(a,0,0))
                }
            }
            let number = [1,10,100,1000][i]
            joints.append(Joint(id: id, ease: "smooth") { a,b,seconds in
                let n = Self.taps(seconds)
                let offset = n * Int((a / (b - a)).rounded())
                var keys = [Record]()
                for k in 0..<n where (offset + k + 1) % number == 0 {
                    let value = Double((offset + k + 1) / number)
                    keys.append(["t": (Double(k) + 0.42) / Double(n), "rotation": [-(value-1)*36,0,0]])
                    keys.append(["t": (Double(k) + 0.92) / Double(n), "rotation": [-value*36,0,0]])
                }
                return keys
            })
        }
        register.disk("guide", "signal", Point(0,-14,27), 1.1, 91.5, angle: Point(0,90,0), edges: 28)
        register.box("pins", "machined", Point(-45,-14,18), Point(3,4,22), 1.25,
                     array: register.row(2, Point(90,0,0)))
        add(register, "Counting drums", Point(0,59,41), Point(119,55,64), bearing: -32...32, elevation: 46...73)
    }

    private func stroke() -> [Point] {
        // Interpolate by distance instead of the curve parameter. The path
        // renderer uses length for its draw channel.
        var lengths = [0.0], samples = [Point]()
        for i in 0...144 {
            let t = Double(i) / 144
            let y = 6 * sin(3.8 * .pi * t) - 4 * sin(6 * .pi * t) + 14 * t
            let p = Point(102 * t - 51, y, 0)
            if let prev = samples.last {
                let d = p - prev
                lengths.append(lengths[i-1] + hypot(d.x, d.y))
            }
            samples.append(p)
        }
        var k = 1
        return (0...48).map { i in
            let s = lengths[144] * Double(i) / 48
            while k < 144 && lengths[k] < s { k += 1 }
            let t = (s - lengths[k-1]) / (lengths[k] - lengths[k-1])
            return samples[k-1] + (samples[k] - samples[k-1]) * t
        }
    }

    private mutating func ledger(binding: Bool, writing: Bool) {
        var bound = kit()
        let size = binding ? 310.0 : 164
        let pageX = binding ? 75.0 : 0
        bound.box("backing", "casing", Point(0,0,-7), Point(size,214,6), 2.9)
        bound.box("liner", "signal", Point(0,0,-4.1), Point(size-4,210,1.6), 0.7)
        let paged = binding ? bound.row(2, Point(150,0,0)) : nil
        bound.box("sheets", "stock", Point(-pageX,0,2.2), Point(142,199,11.4), 1.1, array: paged)
        bound.box("top-sheet", "stock", Point(-pageX,0,8.62), Point(142.8,199.5,1.28), 0.5, array: paged)
        for side in (binding ? [-1.0,1.0] : [1.0]) {
            let x = side * pageX
            let id = side > 0 ? "front" : "previous"
            bound.box(id + "-edges", "stock", Point(x,-0.1,-2), Point(142.6,199.95,0.52), 0.22,
                      array: bound.row(6, Point(0,0,1.76)))
            bound.box(id + "-rule", "signal", Point(x-29,78,9.33), Point(49,4,0.14), 0.03)
            bound.box(id + "-lines", "ink", Point(x-7,68,9.33), Point(93,0.7,0.14), 0.03,
                      array: bound.row(3, Point(0,-4.2,0)))
            if side < 0 {
                for i in 0..<5 {
                    let y = 30 - Double(i) * 19
                    bound.box("field-\(i)", "ink", Point(x,y,9.33), Point(102,0.52,0.14), 0.03)
                    bound.box("item-\(i)", i == 2 ? "signal" : "graphite", Point(x-49,y+6,9.33), Point(5,5,0.14))
                    let width = [65.0,42,74,38,55][i]
                    bound.box("row-\(i)", "ink", Point(x-39+width/2,y+6,9.33), Point(width,1.55,0.14))
                }
            }
        }
        if binding {
            bound.box("spine", "machined", Point(0,0,2), Point(8,194,11), 3)
            if writing {
                bound.ring("rings", "machined", Point(0,-80,10.5), 10.5, 1.35,
                           angle: Point(90,0,0), array: bound.row(7, Point(0,80/3,0)))
            }
        }
        add(bound, binding ? "Bound ledger" : "Writing paper", Point(0,0,10), Point(size,214,20),
            bearing: -37...37, elevation: 38...79)
        if !writing {
            var paper = kit()
            paper.node("hinge", "group", Point(0,0,-72), nil)
            paper.box("leaf", "stock", Point(75,0,0), Point(142.4,199.2,0.38), 0.12, within: "hinge")
            paper.box("leaf-mark", "signal", Point(118,-75,0), Point(44,1.2,0.58), within: "hinge")
            travel("hinge", "rotation", samples: 10) { t in [0,-180 * t*t*(3 - 2*t),0] }
            add(paper, "Turning leaf", Point(0,0,91.7), Point(293,200,147), bearing: -48...45, elevation: 25...65)
            activity = "A single leaf pivots around the binding and settles on the opposite side."
            hero = 2
            return
        }
        var paper = kit()
        // Equal arc-length segments keep the draw fraction and the physical
        // tip together. The visible mark and carriage use the very same path.
        let vertices = stroke()
        let points = vertices.map { $0 + Point(0,-4,-3.4) }
        paper.path("trace", "signal", points, 0.93, draw: true)
        paper.box("baseline", "ink", Point(0,-12,-3.58), Point(110,0.45,0.21))
        paper.box("ticks", "ink", Point(-51,-14,-3.58), Point(0.42,3,0.21),
                  array: paper.row(13, Point(8.5,0,0)))
        for i in 0..<3 {
            let h = [4.5,9.0,11.5][i]
            paper.box("strip-\(i)", i == 2 ? "signal" : "ink",
                      Point(-47 + Double(i)*12,-40 + h/2,-3.58), Point(6,h,0.19))
        }
        add(paper, "Ink trace", Point(pageX,-2,23), Point(115,85,7.3),
            bearing: -32...31, elevation: 29...64)
        var pen = kit()
        pen.node("stylus", "group", Point(-51,-4,-63), nil)
        pen.node("grip-axis", "group", .zero, nil, within: "stylus", angle: Point(-14,20,0))
        let stem = "grip-axis"
        pen.turned("point", "machined", .zero, [
            [0,0], [0.56,0.45], [0.75,2], [2.6,7], [4.8,14], [5.2,16], [0,16]
        ], within: stem)
        pen.turned("barrel", "graphite", .zero, [
            [0,16],[5.1,16],[6.2,17.6],[6.3,32],[7.25,43],
            [7.05,103],[6.75,121],[5.5,126],[0,126]
        ], within: stem)
        pen.disk("ferrule", "machined", Point(0,0,39), 7.32, 6, within: stem)
        pen.disk("stripe", "signal", Point(0,0,43), 7.45, 2.0, within: stem)
        pen.ring("knurl", "machined", Point(0,0,19), 6.24, 0.38, within: stem, array: pen.row(10, Point(0,0,1.25)))
        pen.disk("crown", "machined", Point(0,0,120), 7.35, 3, within: stem)
        pen.box("clip", "machined", Point(0,-8,100), Point(3.6,2.2,42), 1.0, within: stem)
        pen.disk("mark", "signal", Point(0,0,126), 5.25, 1.8, within: stem)
        add(pen, "Pen tip", Point(pageX,-2,82.6), Point(119,45,126), bearing: -52...39, elevation: 25...51)
        travel("trace", "draw") { $0 }
        travel("stylus", "position", samples: 24) { progress in
            let u = progress * Double(vertices.count - 1)
            let k = min(Int(u), vertices.count - 2)
            let point = vertices[k] + (vertices[k+1] - vertices[k]) * (u - Double(k))
            return ((point + Point(0,-4,-63)) / 1000).xyz
        }
        hero = 2
        activity = "The pen tip follows the scale, leaving a continuous line along the page."
    }

    private mutating func instrument(geared: Bool) {
        var body = kit()
        let width = geared ? 220.0 : 145.0
        body.box("instrument", "casing", Point(0,0,0), Point(width,142,22), 9.5)
        body.box("rim", "machined", Point(0,0,10.8), Point(width-10,132,3.3), 1.6)
        body.box("panel", "graphite", Point(0,0,12.8), Point(width-14,128,2.2), 1)
        for y in [-55.0,55.0] { body.screws(y > 0 ? "back" : "front", Point(15-width/2,y,14), Point(width-30,0,0)) }
        add(body, "Instrument housing", Point(0,0,11), Point(width,142,28), elevation: 33...80)
        for i in 0..<(geared ? 2 : 1) {
            let r = geared ? (i == 0 ? 48.0 : 32.0) : 59.0
            let id = "wheel-\(i)"
            var wheel = kit()
            wheel.node(id, "group", .zero, nil)
            wheel.disk(id + "-face", geared ? "machined" : "stock", Point(0,0,-2), geared ? r-2.3 : r, 8)
            wheel.ring(id + "-rim", "machined", Point(0,0,2.4), r * 0.94, 1.35)
            wheel.hub(id + "-pivot", r / 4, 6, within: id, base: 2)
            if geared {
                let n = Int(r/2)
                wheel.box(id + "-teeth", "machined", Point(r-0.85,0,-2), Point(5.4,5.7,7.8), 0.75,
                          within: id, array: wheel.radial(n))
                wheel.disk(id + "-cut", "graphite", Point(r*0.6,0,2), r*0.17, 0.66,
                           within: id, array: wheel.radial(6))
                wheel.box(id + "-mark", "signal", Point(-r*0.65,0,2.6), Point(r*0.45,2,0.74), within: id)
            } else {
                wheel.box("dial", "ink", Point(0,r*0.8,2.3), Point(1,7,0.7), array: wheel.radial(60))
                wheel.box("dial-bands", "ink", Point(0,r*0.72,2.4), Point(2,7,0.75), array: wheel.radial(12))
                wheel.box("needle", "signal", Point(0,r*0.32,4.6), Point(2.55,r*1.03,1.5), within: id)
            }
            let angle = i == 0 ? 0.0 : 11.25
            if angle > 0 { wheel.members[0]["rotation"] = [0,0,angle] }
            drive(id, Point(0,0,1), rate: (i == 0 ? 1 : -1) * (geared ? 1960 : 980) / r,
                  home: Point(0,0,angle))
            add(wheel, geared ? (i == 0 ? "Driving gear" : "Follower gear") : "Moving needle",
                Point(geared ? (i == 0 ? -34 : 46) : 0,0,31), Point(r*2+5,r*2+5,16), elevation: 36...77)
        }
        hero = 2
        activity = geared ? "The drive wheel advances its smaller neighbour through the meshing teeth." :
                            "The needle travels across the engraved scale."
    }
}
#endif
