import Foundation

/// Opt in only for a musical use of "house". A shot of a house or a camera
/// moving on the beat should still use the cinematic arrangement.
struct Groove {
    private let edm, chopped, light, drums, kick, bass: Bool

    init?(_ prompt: String, opening: String) {
        // Keep sentence boundaries so "a house. Music: strings" stays strings.
        func normalize(_ text: String) -> String {
            text.lowercased().split { $0.isNewline || ".;!?".contains($0) }
                .map { $0.split { !$0.isLetter && !$0.isNumber }.joined(separator: " ") }
                .joined(separator: " | ")
        }
        let global = normalize(prompt)
        var text = global + " | " + normalize(opening)
        func mentions(_ pattern: String) -> Bool {
            text.range(of: #"\b(?:"# + pattern + #")\b"#, options: .regularExpression) != nil
        }
        func excludes(_ pattern: String) -> Bool {
            let prefix = "(?:no|without|avoid|skip|not|omit) (?:a |any |the )?"
            return mentions(prefix + "(?:(?:drums?|percussion|bass|kick|beats?) (?:or|and) )?(?:" + pattern + ")")
        }
        let electronic = "edm|electronic dance music"
        let style = "(?:stutter|deep|progressive|tech|tropical|melodic|upbeat)"
        let qualifiers = "(?:(?:warm|light|soft|" + style + ") ){0,3}"
        let house = "house (?:music|beats?|groove|soundtrack|track|score|rhythm|bpm)|" + style +
                    " house|(?:music|soundtrack|score) " + qualifiers + "house|stutterhouse"
        let dance = mentions(electronic) && !excludes(qualifiers + "(?:" + electronic + ")")
        let club = mentions(house) && !excludes(qualifiers + "(?:house|stutterhouse)")
        guard (dance || club) && !mentions("solo piano|piano only|only piano") else { return nil }
        edm = dance && !club
        chopped = club && mentions("stutter house|stutterhouse|stutter|chopped") && !excludes("stutter|chops")
        light = mentions("restrained|understated|mellow|(?:no|without|avoid) (?:annoying )?(?:repetitive )?(?:pounding|thumping)|(?:subtle|gentle|soft|light|quiet) " +
                         qualifiers + "(?:house|edm|beats?|music|groove)")
        // A cue at zero can establish the genre, but "no drums" there
        // should last just until the next cue.
        text = global
        drums = !excludes("drums?|percussion|beats?") && !mentions("drumless|beatless|percussion free|drum free")
        kick = !excludes("(?:(?:heavy|hard|pounding|thumping) )?(?:kicks?|kickdrum)")
        bass = !excludes("bass|bassline")
    }

    // Give the next scene a downbeat. Choose a nearby edit at the end of
    // each musical section and move the arrangement there. Never stretch
    // the audio, move a picture cut, or shift the beat grid.
    private func returns(_ cuts: [Cut], beat: Double, count: Int) -> [Int] {
        guard count >= 40 else { return [] }
        guard count >= 64 else { return [36] }
        let bars = cuts.dropFirst().map { Double($0.at) / (4_000 * beat) }
        let sections = max(2, Int((Double(count) / 80).rounded()))
        return (1..<sections).map { i in
            let target = Double(count * i) / Double(4 * sections)
            let cut = bars.min { abs($0 - target) < abs($1 - target) } ?? target
            return 4 * Int((abs(cut - target) <= 2 ? cut : target).rounded())
        }
    }

    func arrange(_ stem: Stem, brief: Brief, cues: [Cue], seed: Noise) {
        var rng = seed
        let tempo = brief.bpm > 0 ? brief.bpm : (edm ? 126.0 : (chopped ? 122.0 : 120.0))
        let beat = 60 / tempo
        let tonic = 39 + Int((rng.sample() + 1) * 3)
        // Inversions keep the upper voices close as the bass moves. Occasionally
        // change the route back to the tonic over a longer scene.
        let bassNotes = [0, -3, -7, -5]
        let chords = [[16, 19, 23, 26], [16, 19, 23, 24], [16, 19, 21, 24], [14, 19, 21, 23]]
        let changes = [0, 1, 2, 3, 1, 3, 2, 0, 2, 1, 0, 3, 0, 3, 2, 0]
        let answer = Int((rng.sample() + 1) * 2)
        let beatCount = max(1, Int((brief.seconds / beat).rounded()))
        let cadence = beatCount >= 8 ? 2 : 1
        let entries = returns(brief.cuts, beat: beat, count: beatCount)
        var section = 0
        stem.reflections = 0.14
        for n in 0..<beatCount {
            let at = Double(n) * beat
            let left = beatCount - n
            let bar = n / 4, step = n % 4
            let active = cues.last { $0.time <= at }
            let cue = active?.words ?? []
            let lift = cue.has("lift", "build", "drop", "swell")
            if section < entries.count && entries[section] == n { section += 1 }
            let startBar = section == 0 ? 0 : entries[section - 1] / 4
            let phrase = (bar - startBar) / 4
            // A short breath at the end of a section, unless the director
            // asked for a build or a sustained drop.
            let interlude = section < entries.count && entries[section] - n <= 6
            let rest = cue.has("hush", "break", "quiet", "pause") || (!lift && interlude)
            let off = active?.omitted ?? []
            let playBass = bass && !off.has("bass", "bassline")
            let level = (rest ? 0.56 : (lift ? 1.12 : 1.0)) * (0.92 + 0.08 * sin(.pi * at / brief.seconds))
            if n > 0 && left <= cadence {
                if left == cadence {
                    stem.keys(at, beat * 2.2, tonic, chords[0], level * 0.83, bright: edm)
                    if playBass && !rest { stem.bass(at + 0.012, beat * 1.64, tonic, level * 0.69) }
                }
                break
            }
            let chord = left + step <= 4 ? 0 : changes[(bar + 2 * section) % changes.count]
            var notes = chords[chord]
            // Move a common tone up or down an octave while the bass stays
            // in place. Trade short lead answers for a sustained layer.
            let sustain = section > 0 && (phrase + section) % 3 != 0
            if sustain {
                if section % 2 == 1 { notes[0] += 12 } else { notes[3] -= 12 }
                if step == 0 && !rest {
                    stem.bloom(at, beat, tonic, notes, level)
                }
            }
            let upbeat = at + beat * 0.5 + 0.007 + rng.sample() * 0.004
            let skip = step == 3 && bar % 4 == 3
            if drums && !rest && !off.has("beat", "beats", "drums", "percussion") && !cue.has("drumless", "beatless") {
                let hit = level * (light ? 0.78 : 0.90) * (edm ? 1.16 : 1.0)
                if kick && !skip && !off.has("kick", "kicks", "kickdrum") {
                    stem.kick(at, hit * ([1.0, 0.72, 0.87, 0.67][step] + rng.sample() * 0.045))
                }
                if step % 2 == 1 {
                    stem.clap(at + 0.009 + rng.sample() * 0.003, hit * (step == 1 ? 1.0 : 0.83))
                }
                stem.hat(upbeat, hit * (0.93 + rng.sample() * 0.16), open: step % 2 == 0)
                if (bar + step) % 3 == 2 || (edm && step % 2 == 1) {
                    stem.hat(at + beat * 0.77, hit * 0.39, open: false)
                }
            }
            // Leave room for the kick, then answer with a short, rounded note.
            if playBass && !rest {
                let base = tonic + bassNotes[chord]
                if !skip {
                    let early = !edm && step == 2 && bar % 2 == 0
                    let jump = step == 3 && bar % 2 == 1
                    stem.bass(early ? at + beat * 0.29 : upbeat, beat * (early ? 0.69 : 0.46),
                              base + (jump ? 7 : 0), level * (step == 0 ? 1.0 : 0.82))
                }
                if step == 1 && bar % 2 == 1 {
                    stem.bass(at + beat * 0.24, beat * 0.22, base + 12, level * 0.47)
                }
            }
            if step == 0 || step == 2 || (edm && step == 1) {
                let start = step == 0 ? at + 0.024 : upbeat
                let length = beat * (edm ? 0.76 : (step == 0 ? 1.62 : 1.12))
                let accent = level * (step == 0 ? 1.0 : 0.78)
                let pulse = sustain ? step == 2 && bar % 2 == 0 : step == 0 || bar % 4 < 2
                if chopped && !rest && pulse {
                    // Retrigger only the chord. Rhythm and room decay continue
                    // underneath the sixteenth-note gaps.
                    let count = step == 0 && bar % 2 == 0 ? 3 : 2
                    for i in 0..<count {
                        let last = i == count - 1
                        stem.keys(start + Double(i) * beat * 0.25, last ? length * 0.54 : beat * 0.18,
                                  tonic, notes, accent * (i == 1 ? 0.72 : 1), bright: true)
                    }
                } else {
                    stem.keys(start, length, tonic, notes, accent, bright: edm)
                }
            }
            let reply = sustain ? step == 3 && bar % 2 == 1 :
                step == 1 || (step == 3 && bar % 2 == 0) || (edm && step == 0)
            if !rest && reply {
                let top = (bar + bar / 4 + answer + step + section) % notes.count
                let t = step == 3 ? at + beat * 0.27 : upbeat
                let pan = rng.sample() * 0.45
                stem.pluck(t, beat, tonic + notes[top] + (sustain ? 0 : 12), level, pan)
                if (bar + step) % 3 == 1 || (edm && step == 1) {
                    stem.pluck(t + beat * 0.5, beat, tonic + notes[(top + 1) % 4] + 12, level * 0.78, -pan)
                }
            }
        }
    }
}

private extension Stem {
    func bloom(_ at: Double, _ beat: Double, _ root: Int, _ notes: [Int], _ level: Double) {
        for (i, note) in notes.enumerated() {
            let f = pitch(root + note)
            let pan = i % 2 == 0 ? -0.70 : 0.70
            tone(at, 4.36 * beat, f * 0.998, 0.012 * level, pan: pan, rise: 1.7 * beat)
            tone(at, 4.16 * beat, f * 1.002, 0.009 * level, pan: -pan, rise: 1.4 * beat)
            tone(at, 3.75 * beat, f * 2.001, 0.005 * level, pan: pan, rise: 2.0 * beat)
        }
    }

    func kick(_ at: Double, _ level: Double) {
        tone(at, 0.31, 55, 0.16 * level, rise: 0.002, decay: 0.086, bend: 114)
        tone(at, 0.18, 110, 0.048 * level, rise: 0.002, decay: 0.047, bend: 228)
        air(at, 0.037, 0.11 * level, 380...2800, rise: 0.0015, decay: 0.007)
    }

    func hat(_ at: Double, _ level: Double, open: Bool) {
        air(at, open ? 0.18 : 0.082, 0.078 * level, 4700...13700,
            pan: open ? -0.32 : 0.36, rise: 0.002, decay: open ? 0.047 : 0.018)
    }

    func clap(_ at: Double, _ level: Double) {
        for i in 0..<3 {
            air(at + Double(i) * 0.009, 0.052, 0.134 * level, 780...4950,
                pan: Double(i - 1) * 0.32, rise: 0.001, decay: 0.009)
        }
        air(at + 0.018, 0.19, 0.089 * level, 640...3200, rise: 0.004, decay: 0.045)
        tone(at, 0.11, 215, 0.025 * level, rise: 0.002, decay: 0.026)
    }

    func bass(_ at: Double, _ length: Double, _ key: Int, _ level: Double) {
        let f = pitch(key)
        tone(at, length, f, 0.096 * level, rise: 0.013, decay: length * 1.3)
        tone(at, length, f * 2, 0.046 * level, rise: 0.006, decay: length * 0.62)
        tone(at, length, f * 3, 0.023 * level, rise: 0.004, decay: length * 0.35)
        tone(at, length, f * 4, 0.012 * level, rise: 0.004, decay: length * 0.25)
    }

    func keys(_ at: Double, _ length: Double, _ root: Int, _ notes: [Int], _ level: Double, bright: Bool) {
        for (i, note) in notes.enumerated() {
            let f = pitch(root + note)
            let pan = [-0.49, 0.53, -0.72, 0.28][i]
            let t = at + Double(i) * 0.002
            let colour = level * (bright ? 1.0 : 0.52)
            tone(t, length, f, level * 0.026, pan: pan, rise: 0.017, decay: 0.64)
            tone(t, length, f * 1.004, level * 0.017, pan: -pan, rise: 0.021, decay: 0.56)
            tone(t, length, f * 1.996, colour * 0.017, pan: pan, rise: 0.006, decay: 0.31)
            tone(t, length, f * 3.005, colour * 0.011, pan: -pan, rise: 0.005, decay: 0.21)
            tone(t, length, f * 3.994, colour * 0.008, pan: pan, rise: 0.004, decay: 0.147)
            tone(t, length, f * 5.01, colour * 0.006, pan: -pan, rise: 0.004, decay: 0.081)
        }
    }

    func pluck(_ at: Double, _ beat: Double, _ key: Int, _ level: Double, _ pan: Double) {
        let f = pitch(key)
        tone(at, beat, f, level * 0.034, pan: pan, rise: 0.004, decay: 0.115)
        tone(at, beat, f * 0.5, level * 0.027, pan: -pan, rise: 0.006, decay: 0.14)
        tone(at, beat, f * 1.501, level * 0.022, pan: pan, rise: 0.004, decay: 0.071)
        tone(at, beat, f * 2.003, level * 0.012, pan: -pan, rise: 0.003, decay: 0.051)
        air(at, 0.04, 0.046 * level, 480...5300, pan: pan, rise: 0.0015, decay: 0.009)
        tone(at + beat * 0.75, beat, f, level * 0.010, pan: -pan, rise: 0.015, decay: 0.15)
    }
}
