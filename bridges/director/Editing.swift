#if os(macOS) && arch(arm64) && canImport(FoundationModels) && !CRIMSON_DISABLE_APPLE_DIRECTOR
import Foundation

func aspectRatio(_ value: String) -> Double {
    let pair = value.split(separator: ":").compactMap { Double($0) }
    if pair.count == 2, pair[1] > 0, (0.2...5).contains(pair[0] / pair[1]) { return pair[0] / pair[1] }
    return 16.0 / 9
}

@available(macOS 26.0, *)
extension World {
    // The local writer occasionally numbers a part as zero even while naming
    // it in the action. Match the named object when unambiguous, so one small
    // switch moving does not lift an entire set.
    private func namedPart(_ action: String) -> Int? {
        let ignore = words("and the from this that into with onto over under between material")
        let names = action.lowercased().split(whereSeparator: { !$0.isLetter && !$0.isNumber })
            .map(String.init).filter { $0.count >= 3 && !ignore.contains($0) }
        var index: Int?, best = 0
        for (i, part) in stage.parts.enumerated() {
            let identifiers = words(part.name)
            let score = names.enumerated().reduce(0) { total, pair in
                total + (identifiers.contains(pair.element) ? 128 / (pair.offset + 1) : 0)
            }
            if score > best { index = i + 1; best = score }
            else if score == best { index = nil }
        }
        return index
    }

    private mutating func animate(_ cut: Cut, _ actor: Int, _ patch: inout Record) {
        let span = layout.bounds(actor).size.span
        var pose = layout.poses[actor]
        let group = "assembly-\(actor)"
        let start = pose.position
        let angle = pose.turn
        var keys = [Record]()
        let action = words(cut.action)
        var movement = cut.move
        if stage.product == nil && actor > 0 && !action.isDisjoint(with: ["glows", "illuminates", "brightens", "flashes", "pulses"]) {
            movement = "pulse"
        }
        if stage.product == nil && actor > 0 && !action.isDisjoint(with: ["turns", "spins", "rotates", "tilts"]) { movement = "turn" }
        if actor > 0 && stage.parts[actor - 1].role == "button" && movement != "pulse" { movement = "press" }
        if actor == 0 && movement == "lift" && action.isDisjoint(with: ["floating", "levitates", "ascends"]) {
            movement = "lightSweep"
        }
        switch movement {
        case "turn":
            pose.turn += stage.product?.motion.degrees ?? 46
            keys.append(["t": 1, "rotation": [0, 0, pose.turn]])
        case "slide", "lift":
            let travel = movement == "lift" ? Point(0, 0, 0.27) : Point(0.36, 0, 0)
            pose.position = start + travel * span
            keys.append(["t": 1, "position": pose.position.xyz])
        case "press":
            keys = [["t": 0.36, "position": start.xyz],
                    ["t": 0.5, "position": (start + Point(0, pose.size.y * 0.46, 0)).xyz],
                    ["t": 0.64, "position": start.xyz]]
        case "settle":
            keys = [["t": 0.23, "position": (start + Point(0, 0, span * 0.13)).xyz],
                    ["t": 0.64, "position": start.xyz], ["t": 0.76, "position": (start + Point(0, 0, span * 0.012)).xyz],
                    ["t": 1, "position": start.xyz]]
        case "sway":
            keys = [["t": 0.32, "rotation": [0, 0, angle + 12]], ["t": 0.73, "rotation": [0, 0, angle - 5]],
                    ["t": 1, "rotation": [0, 0, angle]]]
        case "trace" where actor > 0 && stage.parts[actor - 1].shape == "tube" && stage.parts[actor - 1].copies == 1:
            patch["objects"] = [["id": "part-\(actor)", "draw": 0, "keys": [["t": 1, "draw": 1]]] as Record]
        case "pulse":
            let part = max(1, actor)
            let base = stage.parts[part - 1]
            let strength = base.finish == "glow" ? 1.8 : 0.0
            var change: Record = ["id": "finish-\(part)", "keys": [
                ["t": 0.55, "strength": 3.5], ["t": 1.0, "strength": base.finish == "unlit" ? 1.0 : strength]
            ]]
            if base.finish != "unlit" {
                change["emission"] = hex(base.color)
                change["strength"] = strength
            }
            patch["materials"] = [change]
        case "lightSweep" where stage.product == nil:
            keyAngle += 52
            let target = keyTarget + viewpoint(keyAngle, 41, keyDistance)
            patch["lights"] = [["id": "key", "keys": [["t": 1, "position": target.xyz] as Record]] as Record]
        default: break
        }
        if let study = stage.product, study.motion.sweep || movement == "lightSweep" {
            let delta = study.motion.sweepAngle * (stage.design.bearing > 0 ? -1.0 : 1.0)
            let arc = (1...4).map { i -> Record in
                let t = Double(i) / 4
                let target = keyTarget + viewpoint(keyAngle + delta * t, 41, keyDistance)
                return ["t": t, "position": target.xyz]
            }
            patch["lights"] = [["id": "key", "keys": arc, "ease": "linear"] as Record]
            keyAngle += delta
        }
        if !keys.isEmpty {
            var update: Record = ["id": group, "keys": keys]
            if stage.product?.motion.spin == true { update["ease"] = "linear" }
            patch["objects"] = [update]
            layout.poses[actor] = pose
        }
    }

    mutating func take(_ cut: Cut, ratio: Double, step: Int = 0, count: Int = 1, seconds: Double = 5) throws -> String {
        let named = stage.assembly == nil ? (stage.product?.hero ?? namedPart(cut.action)) : nil
        let actor = named ?? (layout.poses.indices.contains(cut.actor) ? cut.actor : 0)
        var frame = cut.frame
        var focus = layout.poses.indices.contains(cut.focus) ? cut.focus : 0
        if let named, frame != "wide" && (frame == "detail" || lastFocus != nil || focus != 0) { focus = named }
        if frame == "wide" { focus = 0 }
        if let prior = lastFocus, focus != 0 && prior == focus && lastFrame == frame && frame == "medium" { frame = "detail" }
        if frame == "detail" && focus == 0 && actor != 0 { focus = actor }
        lastFrame = frame
        lastFocus = focus
        var patch: Record = ["intent": String(cut.action.prefix(500))]
        let before = layout
        if let assembly = stage.assembly {
            let animation = assembly.animate(step: step, count: count, seconds: seconds)
            if !animation.isEmpty { patch["objects"] = animation }
        } else { animate(cut, actor, &patch) }
        let view = Framing(cut, frame: frame, ratio: ratio, subject: focus, stage: stage,
                           start: before, end: layout)
        patch["camera"] = view.camera
        framingNote = view.note
        return try json(patch)
    }
}

@available(macOS 26.0, *)
func compile(_ input: Request, _ story: Story, _ stages: [Stage], _ cuts: [Cut], product: Product? = nil,
             source: SourceStory? = nil, study: ProductPlan? = nil) throws -> Record {
    guard cuts.count == input.shots, (product != nil || !stages.isEmpty), stages.count <= story.sets.count else {
        throw Problem("The local writer returned an incomplete plan. Retry with a shorter section.")
    }
    var sets = try stages.enumerated().map { i, stage in try World(stage, index: i + 1, name: story.sets[i], request: input) }
    var studio = product.map {
        Studio($0, instructions: input.brief + " " + input.direction, study: study,
               aspect: aspectRatio(input.aspect), single: cuts.count == 1)
    }
    let ratio = aspectRatio(input.aspect)
    var used = Set<Int>()
    var shots = [Record](), plans = [Record]()
    let seconds = input.seconds / Double(cuts.count)
    var progress = [Int: Int](), prior = [Int: Cut]()
    let counts = Dictionary(grouping: cuts, by: { min(max(0, $0.set - 1), sets.count - 1) }).mapValues(\.count)
    let commissioned = SourceSequence.hasTreatment(input, user: Page.redactingLinks(in: input.brief, with: input.brand.name))
    let portfolio = source != nil && !commissioned && !stages.isEmpty && stages.allSatisfy { $0.assembly != nil }
    let edit = SourceEdit(count: cuts.count, source: source, seconds: input.seconds, allowIntercut: portfolio)
    var names = Set<String>()
    for (index, original) in edit.order.enumerated() {
        var cut = cuts[original]
        var world = "", patch = "", studioSettings = "", treatment = cut.treatment
        if studio != nil {
            studioSettings = try studio?.take(cut, brand: input.brand) ?? ""
        } else {
            let stage = min(max(0, cut.set - 1), sets.count - 1)
            used.insert(stage)
            world = sets[stage].id
            let step = progress[stage, default: 0], count = counts[stage, default: 1]
            if let assembly = stages[stage].assembly {
                assembly.direct(&cut, step: step, count: count, previous: prior[stage], portfolio: portfolio)
                if portfolio, let source, source.focalPoints.indices.contains(stage) {
                    let item = source.focalPoints[stage]
                    let title = item.label.isEmpty ? cut.name : item.label + " · " + cut.name
                    cut.name = names.insert(title).inserted ? title : title + " · \(cut.lens) mm"
                    treatment = item.subject + ". " + cut.treatment
                }
                prior[stage] = cut
                progress[stage] = step + 1
            }
            patch = try sets[stage].take(cut, ratio: ratio, step: step, count: count, seconds: seconds)
            if !sets[stage].framingNote.isEmpty { treatment += " " + sets[stage].framingNote }
        }
        let id = String(format: "shot-%02d", index + 1)
        guard [cut.action, cut.name, cut.treatment].allSatisfy({ !$0.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }) else {
            throw Problem("The local writer left \(id) incomplete. Retry this section.")
        }
        let beats = Int((Double(index + 1) * 2 * seconds).rounded() - (Double(index) * 2 * seconds).rounded())
        shots.append([
            "name": cut.name, "kind": "baku_3d", "look": "world", "beats": max(1, beats),
            "prompt": cut.action, "enter": "cut", "fade_ms": 0,
            "url": "", "pages": [], "ground": "", "motion": "", "headline": "", "subheadline": "",
            "credit": edit.credits[original] ?? "", "cast": [], "dialogue": "", "say": "", "sound": ""
        ])
        plans.append([
            "id": id, "treatment": treatment, "renderer": studio == nil ? "baku_3d" : "bloodshot_3d",
            "template": studio == nil ? "directed" : "product_turntable",
            "world": world, "reset_world": false, "scene_json": patch, "bloodshot_json": studioSettings, "limitation": ""
        ])
    }
    let worlds = try used.sorted().map { i in
        ["id": sets[i].id, "renderer": "baku_3d", "scene_json": try json(sets[i].scene)]
    }
    let montage = edit.intercut ? "Introduce the work in parallel. Return to each subject for a connected action, then close on the results." : ""
    let bible = [input.direction, source?.summary ?? story.premise, story.arc, montage, story.art, story.photography]
        .filter { !$0.isEmpty }.joined(separator: "\n")
    let design = stages.first?.design
    let brand = [
        "name": source?.client ?? input.brand.name, "tagline": "",
        "color": pigment(input.brand.color, or: stages.first?.parts.first?.color ?? rgb(product?.body ?? "") ?? [170, 170, 170]),
        "background": pigment(input.brand.background, or: design?.backdrop ?? rgb(product?.backdrop ?? "") ?? [28, 28, 28]),
        "ink": pigment(input.brand.ink, or: design?.light ?? rgb(product?.trim ?? "") ?? [245, 245, 245])
    ]
    return [
        "base": story.premise, "bpm": 120, "seconds": input.seconds, "brand": brand, "shots": shots,
        "cast": [], "voice": "", "delivery": "", "music": "",
        "production": ["bible": bible, "worlds": worlds, "shots": plans] as Record
    ]
}
#endif
