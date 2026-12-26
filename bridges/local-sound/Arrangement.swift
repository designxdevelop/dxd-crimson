import Foundation

func pitch(_ key: Int) -> Double { 440 * exp2(Double(key - 69) / 12) }

extension Stem {
    /// Pitch-dependent damping and slightly stretched upper partials give a soft struck note.
    fileprivate func felt(_ at: Double, _ key: Int, _ gain: Double, _ pan: Double) {
        let f = pitch(key)
        let decay = min(1.65, 0.88 * sqrt(330 / f))
        tone(at, 4 * decay, f, gain, pan: pan, rise: 0.009, decay: decay)
        tone(at, 3 * decay, f * 1.0021, gain * 0.34, pan: -pan, rise: 0.014, decay: decay)
        tone(at, 2 * decay, f * 2.0012, gain * 0.38, pan: pan, rise: 0.004, decay: decay * 0.44)
        tone(at, 0.9, f * 3.007, gain * 0.16, pan: pan, rise: 0.003, decay: 0.17)
        tone(at, 0.4, f * 5.039, gain * 0.08, pan: pan, rise: 0.002, decay: 0.075)
        air(at, 0.095, gain * 0.52, 180...1600, pan: pan, rise: 0.003, decay: 0.014)
    }

    fileprivate func bow(_ at: Double, _ length: Double, _ key: Int, _ gain: Double, _ pan: Double) {
        let f = pitch(key)
        let rise = min(0.88, length * 0.33)
        tone(at, length, f * 0.9988, gain * 0.63, pan: pan, rise: rise)
        tone(at, length, f * 1.0011, gain * 0.46, pan: -pan, rise: rise * 1.4)
        tone(at, length, f * 2, gain * 0.23, pan: 0.8 * pan, rise: rise * 0.66)
        tone(at, length, f * 3.001, gain * 0.10, pan: -pan, rise: rise)
    }
}

extension Brief {
    private var median: Double {
        let lengths = cuts.indices.map {
            Double(($0 + 1 < cuts.count ? cuts[$0 + 1].at : ms) - cuts[$0].at) / 1000
        }
        return lengths.sorted()[lengths.count / 2]
    }

    func arrange(_ stem: Stem, cues: [Cue], seed: Noise) {
        // Explicit music direction wins over words describing a slow camera,
        // quiet room or dark surface in the generated shot descriptions.
        let opening = cues.first.flatMap { $0.time == 0 ? $0.text : nil } ?? ""
        if let style = Groove(untimedLines.joined(separator: "\n"), opening: opening) {
            style.arrange(stem, brief: self, cues: cues, seed: seed)
            return
        }
        var rng = seed
        let mood = terms(direction)
        let still = mood.has("calm", "stillness", "minimal", "slow", "serene", "gentle", "quiet", "delicate", "meditative")
        let drive = !still && mood.has("energetic", "hype", "pulse", "driving", "upbeat", "fast", "urgent", "sport", "race")
        let dark = mood.has("moody", "dark", "tense", "suspense", "eerie", "ominous", "noir", "storm", "night", "minor")
        let keysOnly = mood.has("piano") && mood.has("solo", "only")
        let ambient = mood.has("ambient", "drone") && !mood.has("piano")
        let pace = median
        let target = still ? 66.0 : (drive ? 116.0 : min(102, max(74, 106 - pace * 4.1)))
        let fit = max(1, (pace * target / 60).rounded()) * 60 / pace
        let beat = 60 / (bpm > 0 ? bpm : (abs(fit - target) < 11 ? fit : target))
        let span = beat * (still || ambient ? 8 : 4)
        let root = 36 + Int((rng.sample() + 1) * 3.5)
        let third = dark ? 3 : 4
        // Bass can move under a common upper note. Resolve to the opening sonority at the tail.
        let voicings = [[0, 12 + third, 19, 26], [-5, 14, 19, 24], [5, 12, 21, 24], [third, 12, 19, 26]]
        let contour = [0, 2, 1, 3, 1, 0, 3, 2]
        let offset = Int((rng.sample() + 1) * 4)
        var at = 0.0, phrase = 0, cut = 0
        while at < seconds {
            while cut + 1 < cuts.count && Double(cuts[cut + 1].at) / 1000 <= at + 0.02 { cut += 1 }
            let action = terms(cuts[cut].action)
            let cue = cues.last { $0.time <= at }?.words ?? []
            let close = at + span >= seconds
            let energy = 0.72 + 0.28 * sin(.pi * at / seconds)
            let change = cue.has("hush", "break", "quiet", "pause") ? 0.40 :
                (cue.has("lift", "build", "drop", "swell") || action.has("reveals", "opens", "arrives") ? 1.18 : 1)
            let level = energy * change * (still ? 0.90 : (drive ? 0.75 : 1))
            let chord = voicings[close || phrase == 0 ? 0 : contour[(offset + phrase) % contour.count]]
            let hold = min(span + 0.60, seconds - at + 0.30)
            if keysOnly {
                stem.felt(at, root + chord[0], 0.062 * level, -0.15)
            } else {
                stem.tone(at, hold, pitch(root + chord[0]), 0.047 * level, rise: drive ? 0.03 : 0.23, decay: span * 0.95)
                for i in 1...3 {
                    let pan = i == 2 ? -0.78 : (i == 3 ? 0.52 : 0.18)
                    let length = hold * (i == 3 && !ambient ? 0.72 : 1.0)
                    stem.bow(at + 0.07 * Double(i), length, root + chord[i], (ambient ? 0.041 : 0.026) * level, pan)
                }
            }
            if !ambient {
                // A short, seeded call followed by space. Vary register and answer instead of looping a sample.
                let notes = close ? 1 : (drive || keysOnly ? (phrase % 4 == 3 ? 1 : 3) : 2)
                for j in 0..<notes {
                    let n = 1 + (offset + phrase + j * 2) % 3
                    let interval = close && j == 0 ? 24 : chord[n] + (j == 1 ? 12 : 0)
                    let answer = still ? 3.5 : (phrase % 3 == 1 ? 2.0 : 1.5)
                    let wait = [0.0, answer, still ? 6.0 : 3.0][j] * beat
                    let play = at + wait + 0.02 + rng.sample() * 0.012
                    if play < seconds - 0.20 || phrase == 0 && j == 0 {
                        let velocity = (0.11 + rng.sample() * 0.018) * (j == 1 ? 0.69 : 1)
                        stem.felt(play, root + interval, velocity * level, rng.sample() * 0.55)
                    }
                }
            }
            if drive && !keysOnly && !cue.has("break", "pause") && !close {
                for j in [0, 2, 3] {
                    if j == 3 && phrase % 2 == 0 { continue }
                    let hit = at + Double(j) * beat
                    let accent = (j == 0 ? 0.075 : 0.043) * level
                    stem.tone(hit, 0.47, pitch(root + chord[0]), accent, rise: 0.004, decay: 0.145)
                    stem.tone(hit, 0.17, pitch(root + chord[0] + 12), accent * 0.63, rise: 0.003, decay: 0.036)
                    stem.air(hit + beat * 0.5, 0.15, accent * 0.26, 2100...6700, pan: -0.19, rise: 0.003, decay: 0.038)
                }
            }
            phrase += 1
            at += span
        }
        for cue in cues where cue.words.has("drop", "resolve", "final", "accent", "swell") {
            stem.felt(cue.time, root + 12, 0.074, -0.13)
            if !keysOnly { stem.bow(cue.time, 2.8, root + 19, 0.034, 0.60) }
        }
    }
}
