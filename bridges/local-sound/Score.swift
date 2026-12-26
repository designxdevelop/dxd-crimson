import Foundation

struct Cut: Decodable {
    let at: Int
    let action: String
    let motion: String
    let material: String?
    let mark: Double
}

struct Cue {
    let time: Double
    let text: String
    let words, omitted: Set<String>

    init(time: Double, lines: [Substring]) {
        self.time = time
        text = lines.joined(separator: "\n")
        words = terms(text)
        // Keep negation next to its object. "Music without drums" still
        // has music. "No kick or bass" leaves the hats and claps intact.
        var off = Set<String>()
        for line in lines {
            var omit = false, more = false
            for word in line.lowercased().split(whereSeparator: { !$0.isLetter }) {
                switch word {
                case "no", "without", "stop", "pause", "mute", "omit", "skip":
                    omit = true
                case "and", "or":
                    omit = more
                case "the", "any", "a", "all", "background", "heavy", "sound":
                    continue
                default:
                    if omit { off.insert(String(word)) }
                    more = omit
                    omit = false
                }
            }
        }
        omitted = off
    }
}

func terms(_ text: String) -> Set<String> {
    Set(text.lowercased().split { !$0.isNumber && !$0.isLetter }.map(String.init))
}

extension Set where Element == String {
    func has(_ choices: String...) -> Bool { !isDisjoint(with: choices) }
}

enum ScoreError: Error { case input }

struct Brief: Decodable {
    let ms: Int
    let music, effect: Bool
    let prompt, intent: String
    let bpm: Double
    let cuts: [Cut]

    var seconds: Double { Double(ms) / 1000 }

    /// Match m:ss.sss cues without swallowing a "16:9" aspect ratio or a
    /// "2:00 film" duration at the start of the user's brief.
    private func cueLine(_ line: Substring) -> (Double, Substring)? {
        let parts = line.split(maxSplits: 1, whereSeparator: \.isWhitespace)
        guard parts.count == 2 else { return nil }
        let time = parts[0].split(separator: ":", omittingEmptySubsequences: false)
        guard time.count == 2, let m = UInt(time[0]), let s = Double(time[1]),
              s >= 0, s < 60, m == 0 || time[1].prefix(while: \.isNumber).count == 2 else { return nil }
        let stamp = Double(m) * 60 + s
        if stamp >= seconds && terms(String(parts[1].prefix(48))).has(
            "film", "movie", "video", "commercial", "ad", "advert", "advertisement", "promo", "reel",
            "trailer", "spot", "teaser", "clip", "documentary", "explainer", "animation", "short", "storyboard", "demo"
        ) { return nil }
        return (stamp, parts[1])
    }

    // A quiet middle eight should never turn the whole track into a drone.
    var untimedLines: [Substring] {
        prompt.split(whereSeparator: \.isNewline).filter { cueLine($0) == nil }
    }

    var direction: String { untimedLines.joined(separator: " ") + " " + intent }

    static func read() throws -> Brief {
        var data = Data()
        while let chunk = try FileHandle.standardInput.read(upToCount: 65536), !chunk.isEmpty {
            data.append(chunk)
            guard data.count <= 1_048_576 else { throw ScoreError.input }
        }
        guard let brief = try? JSONDecoder().decode(Brief.self, from: data),
              (1...600_000).contains(brief.ms), (1...600).contains(brief.cuts.count),
              brief.cuts.first?.at == 0,
              brief.bpm == 0 || (40...240).contains(brief.bpm) else { throw ScoreError.input }
        var previous = -1
        for cut in brief.cuts {
            guard cut.at > previous, cut.at < brief.ms, (0...1).contains(cut.mark) else { throw ScoreError.input }
            previous = cut.at
        }
        return brief
    }

    func cues() throws -> [Cue] {
        var byTime = [Double: [Substring]]()
        for line in prompt.split(whereSeparator: \.isNewline) {
            guard let (stamp, body) = cueLine(line), stamp < seconds else { continue }
            byTime[stamp, default: []].append(body)
            guard byTime.count <= 128 else { throw ScoreError.input }
        }
        return byTime.keys.sorted().map { Cue(time: $0, lines: byTime[$0]!) }
    }

    func render(_ base: String) throws {
        let cues = try cues()
        let quiet = cues.indices.map { i -> Quiet in
            let words = cues[i].words
            let off = cues[i].omitted
            let stop = words.has("silence", "silent") || (words.has("mute") && off.isEmpty)
            let end = i + 1 < cues.count ? cues[i + 1].time : seconds
            return Quiet(from: cues[i].time, to: end,
                         music: stop || off.has("music", "score", "soundtrack"),
                         effect: stop || off.has("effects", "sfx", "foley"))
        }
        let seed = Noise(direction)
        let score = Stem(music: true, seed: seed)
        let sounds = Stem(music: false, seed: seed)
        if music { arrange(score, cues: cues, seed: seed) }
        if effect { perform(sounds, cues: cues, seed: seed) }
        let wroteMusic = try score.write(path: base + "-music.wav", ms: ms, quiet: quiet)
        do {
            let wroteEffects = try sounds.write(path: base + "-effect.wav", ms: ms, quiet: quiet)
            print(#"{"music":\#(wroteMusic),"effect":\#(wroteEffects)}"#)
        } catch {
            if wroteMusic { try? FileManager.default.removeItem(atPath: base + "-music.wav") }
            throw error
        }
    }
}

@main
struct LocalSound {
    static func main() {
        do {
            let args = CommandLine.arguments
            guard args.count == 3, args[1] == "--render", !args[2].isEmpty else { throw ScoreError.input }
            try Brief.read().render(args[2])
        } catch {
            let message = error is ScoreError ? "Check the local sound cues and duration." :
                "Could not save the local draft sound. Check disk space and project permissions."
            FileHandle.standardError.write(Data((message + "\n").utf8))
            exit(1)
        }
    }
}
