import Foundation

/// Changing how long each mode rings is more useful than pitching one impact up and down.
private struct Surface {
    let hz, ring, edge: Double
    init(_ material: Set<String>) {
        if material.has("glass", "crystal", "porcelain", "ceramic", "vase", "perfume", "bottle") {
            (hz, ring, edge) = (914, 0.38, 1.6)
        } else if material.has("metal", "steel", "silver", "brass", "iron", "gear", "gold", "copper") {
            (hz, ring, edge) = (473, 0.23, 1.4)
        } else if material.has("paper", "cloth", "fabric", "felt", "silk", "cotton", "wool", "velvet") {
            (hz, ring, edge) = (158, 0.012, 0.33)
        } else if material.has("stone", "rock", "concrete", "slab", "granite", "marble") {
            (hz, ring, edge) = (128, 0.053, 0.81)
        } else {
            (hz, ring, edge) = (238, 0.072, 1.0)
        }
    }
}

extension Stem {
    fileprivate func contact(_ at: Double, on surface: Surface, force: Double, pan: Double, click: Bool) {
        let start = force * (click ? 0.72 : 1.0)
        let f = surface.hz * (click ? 1.53 : 1)
        let ring = surface.ring * (click ? 0.43 : 1)
        tone(at, 0.32, click ? 257 : 92, 0.11 * start, pan: pan, rise: 0.001, decay: click ? 0.016 : 0.058)
        for (ratio, gain) in [(1.0, 0.082), (1.57, 0.048), (2.68, 0.031), (4.17, 0.017)] {
            tone(at, 5 * ring, f * ratio, gain * start, pan: pan, rise: 0.0007, decay: ring / ratio)
        }
        air(at, 0.13, start * 0.34, 230...(3900 * surface.edge), pan: pan, rise: 0.0008, decay: 0.013)
    }
}

extension Brief {
    func perform(_ stem: Stem, cues: [Cue], seed: Noise) {
        var rng = seed
        let setting = terms(direction)
        let outside = setting.has("outdoors", "exterior", "coast", "ocean", "forest", "wind", "windy", "storm", "rain")
        let inside = setting.has("studio", "room", "interior", "workshop", "factory", "hall", "kitchen", "shop", "warehouse")
        let ambience = setting.has("ambience", "atmosphere", "ambient", "roomtone", "foley", "effects", "sfx")
        if outside || inside || ambience {
            // Continuous air lives across cuts. A stationary interior is almost inaudible.
            for pan in [-0.85, 0.85] {
                stem.air(0, seconds, outside ? 0.082 : 0.047, 48...(outside ? 510 : 247), pan: pan, rise: 0.38)
            }
            if setting.has("rain", "storm") {
                stem.air(0, seconds, 0.029, 690...5800, pan: 0.36, rise: 0.5)
            }
        }
        var last = -1.0
        func play(_ words: Set<String>, _ time: Double, _ span: Double, _ mark: Double, _ material: String = "") {
            let switchOn = words.has("click", "clicks", "snap", "snaps", "press", "presses", "latches", "locks", "clack", "taps")
            let landing = words.has("hits", "impact", "lands", "drops", "collides", "settle", "settles", "falls", "thud", "tap", "closes", "bounces")
            let slide = words.has("glide", "glides", "slide", "slides", "scrape", "scrapes", "unfolds", "folds", "flips", "spins", "opens", "turn", "turns", "rolls", "sways", "trace", "draws", "lifts", "rustles", "sweep", "whoosh", "swoosh")
            let room = words.has("wind", "breeze", "gust", "surf", "waves", "rain")
            guard switchOn || landing || slide || room else { return }
            let when = time + span * (mark > 0 ? mark : (landing ? 0.66 : 0.50))
            guard when - last >= 0.16 else { return }
            let pan = rng.sample() * 0.46
            let force = 0.87 + rng.sample() * 0.12
            let physical = words.has("glass", "metal", "wood", "stone", "paper", "cloth") ? words : words.union(setting)
            let surface = Surface(material.isEmpty ? physical : [material])
            if slide || room || landing {
                let length = span == 0 ? 0.78 : min(span * 0.78, landing ? 0.43 : (room ? 4.5 : 1.44))
                let start = max(time, when - (landing || mark == 1 ? length : length * 0.52))
                let level = slide ? 0.104 : 0.068
                stem.air(start, length, force * level, 84...(room ? 580 : 990 * surface.edge),
                         pan: -pan, rise: length * 0.46)
                if slide {
                    let sharp = words.has("paper", "silk", "cloth", "rustles", "folds") ? 0.058 : 0.014
                    stem.air(start + 0.06 * length, length * 0.90, sharp * force, 880...4300,
                             pan: pan, rise: length * 0.30)
                    for i in 1...4 {
                        let t = start + (Double(i) + rng.sample() * 0.37) * length / 6
                        stem.air(t, length * 0.15, sharp * (1.1 + rng.sample() * 0.7), 65...2350,
                                 pan: pan, rise: 0.009, decay: length * 0.05)
                    }
                }
            }
            if landing || switchOn {
                stem.contact(when, on: surface, force: force, pan: pan, click: switchOn)
                if words.has("bounces", "presses", "press") {
                    // The keyed switch moves down at .50 and springs back at .64.
                    let release = mark == 0.5 && switchOn ? 0.14 * span : min(0.14 * span, 0.23)
                    if release > 0 { stem.contact(when + release, on: surface, force: force * 0.40, pan: pan, click: true) }
                }
            }
            last = when
        }
        for (i, cut) in cuts.enumerated() {
            let duration = Double((i + 1 < cuts.count ? cuts[i + 1].at : ms) - cut.at) / 1000
            let action = terms(cut.action + " " + cut.motion)
            play(action, Double(cut.at) / 1000, duration, cut.mark, cut.material ?? "")
        }
        // A timestamped SFX direction fixes the onset even between shots.
        last = -1
        for cue in cues where !cue.words.has("no", "without", "stop", "silence", "silent", "mute") {
            play(cue.words, cue.time, 0, 0)
        }
    }
}
