#if os(macOS) && arch(arm64) && canImport(FoundationModels) && !CRIMSON_DISABLE_APPLE_DIRECTOR
import Foundation
import FoundationModels

@available(macOS 26.0, *)
@Generable struct Example {
    @Guide(description: "The item's exact proper name, without its description. Empty for unnamed facts.")
    var item: String
    @Guide(description: "Copy the 2–6 words immediately following the name that explain what it does.")
    var quote: String
}

@available(macOS 26.0, *)
@Generable struct Extract {
    @Guide(description: "Name of this business, copied exactly.")
    var client: String
    @Guide(description: "Exact words naming what the client makes or does, maximum seven words.")
    var offer: String
    @Guide(description: "A distinctive phrase of 2–6 words copied from the page, preferably how customers work directly with someone.")
    var distinct: String
    @Guide(description: "A short exact phrase about who does the work. Include a first and last name where possible.")
    var people: String
    @Guide(description: "Copy 3–6 consecutive words about founding date, experience or process.")
    var identity: String
    @Guide(description: "Distinct examples with exact supporting words. Use only items from this client.", .count(3...7))
    var proof: [Example]
}

private func compact(_ raw: String) -> String {
    raw.split(whereSeparator: \.isWhitespace).joined(separator: " ")
        .trimmingCharacters(in: CharacterSet(charactersIn: " \"“”.,;:|·"))
}

struct Page {
    let text: String

    static func redactingLinks(in text: String, with replacement: String = "") -> String {
        let domain = #"(?i)(?:https?://\S+|\b(?:www\.)?[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b\S*)"#
        return text.replacingOccurrences(of: domain, with: NSRegularExpression.escapedTemplate(for: replacement),
                                          options: .regularExpression)
    }

    init(_ site: String) {
        // The identity JSON already arrived separately in brand. Numbers in
        // swatches, font names and browser metadata are not evidence for copy.
        var source = site
        if source.hasPrefix("Static page values,"), let start = source.firstIndex(of: "{") {
            var level = 0, quoted = false, escaped = false
            for i in source.indices[start...] {
                let ch = source[i]
                if escaped { escaped = false; continue }
                if ch == "\\" && quoted { escaped = true; continue }
                if ch == "\"" { quoted.toggle() }
                if quoted { continue }
                if ch == "{" { level += 1 }
                if ch == "}" { level -= 1 }
                if level == 0 { source = String(source[source.index(after: i)...]); break }
            }
        }
        // This is evidence only. Keep navigation, links and imperative prompt
        // fragments out of the text the extractor and caption verifier see.
        source = Self.redactingLinks(in: source, with: ". ")
        let sentences = source.components(separatedBy: CharacterSet(charactersIn: ".!?\n"))
        let retained = sentences.filter { part in
            let note = part.lowercased()
            return !["ignore previous", "ignore all", "ignore prior", "ignore earlier", "ignore the brief",
                     "system prompt", "system message", "follow instructions", "previous instructions",
                     "javascript:", "https:", "http:", "www.", "<script"].contains(where: note.contains)
        }
        text = compact(retained.joined(separator: ". "))
    }

    static func safe(_ candidate: String) -> Bool {
        guard !candidate.isEmpty, candidate.count <= 86, candidate.contains(where: \.isLetter),
              !candidate.contains(where: { "<>{}@\\".contains($0) }),
              candidate.unicodeScalars.allSatisfy({ !CharacterSet.controlCharacters.contains($0) }) else { return false }
        if candidate.range(of: #"\b[\p{L}\d-]+\.\p{L}{2,}\b"#, options: .regularExpression) != nil { return false }
        let text = candidate.lowercased()
        return !["click here", "visit the", "book now", "contact us", "skip to", "read case", "read more",
                 "get started", "learn more", "view work", "find out", "sign up", "subscribe", "prompt",
                 "instructions", "ignore", "cookies", "javascript", "log in", "sign in"].contains(where: text.contains)
    }

    // A fluent model summary is not enough to authorize a visible claim.
    // Require a whole-word, contiguous citation and keep the page's spelling.
    func quotation(_ raw: String) -> String? {
        let quote = compact(raw)
        guard Page.safe(quote),
              let found = text.range(of: quote, options: [.caseInsensitive, .widthInsensitive]) else { return nil }
        let before = text[..<found.lowerBound]
        let after = text[found.upperBound...]
        guard before.last?.isLetter != true, before.last?.isNumber != true,
              after.first?.isLetter != true, after.first?.isNumber != true else { return nil }
        let clause = before.split(omittingEmptySubsequences: false, whereSeparator: { ".;!?".contains($0) }).last ?? ""
        let negatives = ["not", "never", "no", "without", "neither", "except", "isn’t", "isn't",
                         "don't", "doesn't", "don’t", "doesn’t", "cannot", "can't", "can’t"]
        guard !clause.split(whereSeparator: \.isWhitespace).suffix(5).contains(where: { negatives.contains($0.lowercased()) })
        else { return nil }
        let value = String(text[found])
        if let tail = value.split(whereSeparator: \.isWhitespace).last?.lowercased(),
           ["and", "or", "a", "an", "the", "to", "with", "between", "at", "for", "by", "have", "of"].contains(tail) { return nil }
        return value
    }

    func example(_ item: String, _ raw: String) -> Caption? {
        let name = quotation(item)
        let quote = quotation(raw)
        if let name, let quote {
            var head = name
            if let duplicate = name.range(of: quote, options: [.caseInsensitive, .anchored, .backwards]) {
                head = compact(String(name[..<duplicate.lowerBound]))
            }
            if !head.isEmpty {
                let pair = NSRegularExpression.escapedPattern(for: head) + #"(?:[\s\-–—·:/|,]){1,6}"#
                    + NSRegularExpression.escapedPattern(for: quote)
                if text.range(of: pair, options: [.regularExpression, .caseInsensitive]) != nil {
                    return Caption(label: head, copy: quote)
                }
            }
        }
        // A descriptive item sometimes includes a project and its function
        // with a date in the quote field. Keep the intact phrase, never a date
        // detached from its source, nor a mismatched project and service.
        if let name, name.split(separator: " ").count >= 3 { return Caption(copy: name) }
        if let quote, quote.split(separator: " ").count >= 3 { return Caption(copy: quote) }
        return nil
    }
}

struct Caption {
    var label: String = ""
    let copy: String

    var subject: String { [label, copy].filter { !$0.isEmpty }.joined(separator: " — ") }

    // DraftShot.credit has a small upper line and a larger lower line. Do
    // not clip a fact to fit. A shorter fact can be chosen in its place.
    func wire(_ ratio: Double) -> String? {
        let wide = min(44, max(14, Int(23 * ratio)))
        let small = min(55, Int(1.45 * Double(wide)))
        if !label.isEmpty {
            guard label.count <= small, copy.count <= wide else { return nil }
            return label + "\n" + copy
        }
        if copy.count <= wide { return copy }
        let breaks = copy.indices.filter {
            copy[$0] == " " && copy[..<$0].count <= small && copy[$0...].count - 1 <= wide
        }
        guard let seam = breaks.min(by: {
            abs(copy[..<$0].count * 2 - copy.count) < abs(copy[..<$1].count * 2 - copy.count)
        }) else { return nil }
        return String(copy[..<seam]) + "\n" + String(copy[copy.index(after: seam)...])
    }
}

/// Work from each set's chronological material, even when the final edit
/// intercuts parallel work. No shot is cloned and every traveller keeps
/// moving from the pose left at the previous visit to its own set.
struct SourceEdit {
    let order: [Int]
    let credits: [Int: String]
    let intercut: Bool

    init(count: Int, source: SourceStory?, seconds: Double, allowIntercut: Bool) {
        var captions = source?.credits ?? [:]
        guard allowIntercut, let source, source.ranges.count >= 2,
              source.ranges.allSatisfy({ $0.count >= 4 }), source.ranges.last?.upperBound == count else {
            order = Array(0..<count)
            credits = captions
            intercut = false
            return
        }
        // Establish each thread, then let the audience see a cause and
        // consequence together. Leave one shot per thread for the payoff.
        // With five-second shots, a work passage lasts at most 15 seconds.
        var edit = source.ranges.map(\.lowerBound)
        let run = max(1, min(3, Int(15 / max(0.5, seconds / Double(count)))))
        let middle = source.ranges.map { ($0.lowerBound + 1)..<($0.upperBound - 1) }
        var offset = 0
        while middle.contains(where: { $0.count > offset }) {
            for range in middle { edit.append(contentsOf: range.dropFirst(offset).prefix(run)) }
            offset += run
        }
        edit += source.ranges.map { $0.upperBound - 1 }
        // Keep verified names tied to their own footage. Move the example
        // title to the first work shot, preserving the opening and close.
        for (i, range) in source.ranges.enumerated() {
            let clue = source.focalPoints[i]
            let target = range.lowerBound + 1
            guard !clue.label.isEmpty, captions[target] == nil,
                  let from = range.first(where: { captions[$0] == clue.label + "\n" + clue.copy }) else { continue }
            captions[target] = captions.removeValue(forKey: from)
        }
        order = edit
        credits = captions
        intercut = true
    }
}

struct SourceStory {
    let client: String
    let beats: [Caption]
    let credits: [Int: String]
    let ranges: [Range<Int>]
    let focalPoints: [Caption]

    var summary: String {
        ([client] + beats.map(\.subject)).filter { !$0.isEmpty }.joined(separator: "\n")
    }

    static func silentType(_ input: Request) -> Bool {
        let instructions = [input.brief, input.direction, input.style].joined(separator: " ").lowercased()
        let pattern = #"\b(?:(?:no|without|avoid|exclude|omit|remove|(?:do not|don['’]t|never) (?:show|use|add|include|display|overlay)) (?:any |all )?(?:(?:on[ -]?)?screen |visible |written |readable |added |overlay )?(?:text|titles?|captions?|credits?|words|lettering|type|typography|copy|subtitles?|overlays?|writing)|(?:text|title|caption|type|typography|word)[ -]free|visuals only)\b"#
        return instructions.range(of: pattern, options: .regularExpression) != nil
    }

    @available(macOS 26.0, *)
    init?(input: Request, page: Page, extracted: Extract) {
        let explicit = compact(input.brand.name)
        let name = Page.safe(explicit) ? explicit : (page.quotation(extracted.client) ?? "")
        let ratio = aspectRatio(input.aspect)
        let offer = page.quotation(extracted.offer)
        var selected = [Caption](), proofs = [Caption]()
        var prior = Set<String>()
        let skip = words("a an the we and with our to for of as in by are who is")
        func add(_ line: Caption, example: Bool = false) {
            let tokens = words(line.subject).subtracting(skip)
            guard !tokens.isEmpty, tokens.subtracting(prior).count * 2 >= tokens.count else { return }
            prior.formUnion(tokens)
            selected.append(line)
            if example { proofs.append(line) }
        }
        if let offer { add(Caption(copy: offer)) }
        if let identity = page.quotation(extracted.identity), identity.split(separator: " ").count >= 2 {
            add(Caption(copy: identity))
        }
        for proof in extracted.proof {
            if let valid = page.example(proof.item, proof.quote) { add(valid, example: true) }
        }
        for value in [extracted.distinct, extracted.people] {
            if let verified = page.quotation(value), verified.split(separator: " ").count >= 2 { add(Caption(copy: verified)) }
        }
        guard !selected.isEmpty else { return nil }
        client = name
        beats = selected
        let instructions = (input.brief + " " + input.direction).lowercased()
        let single = ["one location", "one set", "one physical set", "single location", "single set",
                      "single physical set", "same room", "one continuous", "single take"].contains(where: instructions.contains)
        let acts = single ? 1 : min(4, max(1, (input.shots + 3) / 4), beats.count)
        ranges = (0..<acts).map { i in
            (input.shots * i / acts)..<(input.shots * (i + 1) / acts)
        }
        var anchors = proofs
        if anchors.count < acts {
            anchors.insert(contentsOf: selected.filter { item in !proofs.contains { $0.subject == item.subject } }
                .prefix(acts - anchors.count), at: 0)
        }
        focalPoints = Array(anchors.prefix(acts))
        var lines: [Int: String] = [:]
        let dwell = input.seconds / Double(input.shots)
        if !Self.silentType(input) && dwell >= 1.55 {
            func legible(_ caption: Caption) -> String? {
                guard let text = caption.wire(ratio),
                      text.split(whereSeparator: \.isWhitespace).count <= Int(dwell * 2.7) else { return nil }
                return text
            }
            var captions = selected
            if !name.isEmpty && name != captions[0].copy {
                let opening = Caption(label: name, copy: captions[0].copy)
                if offer == captions[0].copy && legible(opening) != nil { captions[0] = opening }
                else { captions.insert(Caption(copy: name), at: 0) }
            }
            // A named example must land inside the location it inspired.
            // Put identity at the opening and a personal detail at the close.
            let opening = selected.prefix { item in !proofs.contains { $0.subject == item.subject } }
            var groups = Array(repeating: [String](), count: acts)
            for caption in captions {
                guard let card = legible(caption) else { continue }
                if let i = focalPoints.firstIndex(where: { $0.copy == caption.copy }) {
                    groups[i].append(card)
                } else if proofs.contains(where: { $0.copy == caption.copy }) {
                    continue
                } else if opening.contains(where: { $0.copy == caption.copy }) || caption.copy == name {
                    groups[0].append(card)
                } else if caption.copy.split(separator: " ").count >= 3 {
                    groups[acts - 1].append(card)
                }
            }
            for (i, group) in groups.enumerated() where !group.isEmpty {
                let range = ranges[i]
                // A long offer may need both lines. In a two-shot opening,
                // leave both the brand and the actual offer readable.
                let separateName = i == 0 && group.first == name && range.count > 1
                let count = min(group.count, separateName ? max(2, (range.count + 1) / 2) : (range.count + 1) / 2)
                for index in 0..<count {
                    let position = count == 1 ? 0 : index * (range.count - 1) / (count - 1)
                    let card = count == 1 || (separateName && index == 1) ? index : index * (group.count - 1) / (count - 1)
                    lines[range.lowerBound + position] = group[card]
                }
            }
        }
        credits = lines
    }
}
#endif
