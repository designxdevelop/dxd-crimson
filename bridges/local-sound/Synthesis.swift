import Foundation

private let rate = 48_000.0
private typealias Frame = SIMD2<Double>

/// A seed from the creative input, independent of project identity and Swift's randomized hash.
struct Noise {
    private var bits: UInt64
    init(_ text: String) {
        bits = text.utf8.reduce(14695981039346656037) { ($0 ^ UInt64($1)) &* 1099511628211 }
    }
    mutating func sample() -> Double {
        bits = bits &* 6364136223846793005 &+ 1442695040888963407
        return Double(bits >> 32) / 2147483648 - 1
    }
    mutating func stream() -> Self {
        _ = sample()
        var next = self
        next.bits ^= bits >> 13
        return next
    }
}

private func frames(_ t: Double) -> Int { Int((t * rate).rounded()) }

/// One damped mode of a vibrating object, or a band of friction/air noise.
/// State advances continuously across blocks. Only pitch bends need per-sample trig.
private struct Voice {
    let begin, end: Int
    let gain: Frame
    let attack, release, fall, a, b: Double
    let bent: Bool
    var amplitude = 1.0
    var x = 0.0, y = 1.0
    var noise: Noise?

    init(time: Double, length: Double, level: Double, pan: Double, rise: Double,
         decay: Double, hz: Double, band: Double = 0, seed: Noise? = nil, bend: Double = 0) {
        begin = frames(time)
        let count = max(4, frames(length))
        end = begin + count
        let p = max(-1, min(1, pan))
        gain = Frame(sqrt(1 - p), sqrt(1 + p)) * level
        attack = 1 / max(1, min(Double(count) * 0.45, rise * rate))
        release = 1 / max(1, min(Double(count) * 0.30, 0.65 * rate))
        fall = decay == 0 ? 1 : exp(-1 / (decay * rate))
        noise = seed
        bent = bend > 0
        let phase = hz * (2 * .pi / rate)
        if bent {
            // A kick starts high and quickly settles to the drum's resonance.
            a = phase
            b = exp(-1 / (0.020 * rate))
            y = bend * (2 * .pi / rate)
        } else if seed != nil {
            a = 1 - exp(-phase)
            b = 1 - exp(-band * (2 * .pi / rate))
            y = 0
        } else {
            a = cos(phase)
            b = sin(phase)
        }
    }

    mutating func mix(_ buffer: inout [Frame], offset: Int) {
        let lo = max(0, begin - offset), hi = min(buffer.count, end - offset)
        guard lo < hi else { return }
        for i in lo..<hi {
            let value: Double
            if bent {
                x += a + y
                y *= b
                value = sin(x)
            } else if noise != nil {
                x += a * (noise!.sample() - x)
                y += b * (x - y)
                value = x - y
            } else {
                (x, y) = (x * a + y * b, y * a - x * b)
                value = x
            }
            let fade = min(1, Double(i + offset - begin) * attack, Double(end - offset - i - 1) * release)
            buffer[i] += gain * (value * fade * amplitude)
            amplitude *= fall
        }
    }
}

/// Two decorrelated, damped early reflections give the instruments a shared acoustic space.
private struct Room {
    var taps = Array(repeating: Frame.zero, count: 5077)
    var pos = 0
    var filtered = Frame.zero
    mutating func reflect(_ dry: Frame, amount: Double) -> Frame {
        let wet = Frame(taps[pos].y, taps[(pos + 1968) % taps.count].x)
        filtered += (wet - filtered) * 0.24
        taps[pos] = dry + filtered * 0.47
        pos = (pos + 1) % taps.count
        return dry + filtered * amount
    }
}

struct Quiet {
    let from, to: Double
    let music, effect: Bool
}

final class Stem {
    private var voices = [Voice]()
    private var random: Noise
    let music: Bool
    var reflections: Double

    init(music: Bool, seed: Noise) {
        self.music = music
        reflections = music ? 0.37 : 0.16
        random = seed
    }

    func tone(_ time: Double, _ length: Double, _ hz: Double, _ level: Double,
              pan: Double = 0, rise: Double, decay: Double = 0, bend: Double = 0) {
        guard level > 0, length > 0, hz > 0, hz < 19_000 else { return }
        voices.append(Voice(time: time, length: length, level: level, pan: pan, rise: rise, decay: decay, hz: hz, bend: bend))
    }

    func air(_ time: Double, _ length: Double, _ level: Double, _ band: ClosedRange<Double>,
             pan: Double = 0, rise: Double, decay: Double = 0) {
        guard length > 0, level > 0 else { return }
        voices.append(Voice(time: time, length: length, level: level, pan: pan, rise: rise, decay: decay,
                            hz: band.upperBound, band: band.lowerBound, seed: random.stream()))
    }

    // A small fixed-size window is enough even for the longest supported cut.
    func write(path: String, ms: Int, quiet: [Quiet]) throws -> Bool {
        guard !voices.isEmpty else { return false }
        let gates = quiet.filter { music ? $0.music : $0.effect }
        let count = ms * 48
        // Create once and keep the descriptor. Even a dangling link or a
        // concurrent render choosing the same name cannot replace an asset.
        let fd = open(path, O_CREAT | O_WRONLY | O_EXCL | O_NOFOLLOW | O_CLOEXEC, 0o600)
        guard fd >= 0 else { throw CocoaError(.fileWriteUnknown) }
        var complete = false
        defer { if !complete { try? FileManager.default.removeItem(atPath: path) } }
        let file = FileHandle(fileDescriptor: fd, closeOnDealloc: true)
        try file.write(contentsOf: wavHeader(count))

        voices.sort { $0.begin < $1.begin }
        var room = Room(), first = 0, peak = 0
        let fade = min(count / 4, frames(music ? 0.72 : 0.09))
        let limit = music ? 0.49 : 0.32
        for offset in stride(from: 0, to: count, by: 8192) {
            let size = min(8192, count - offset)
            var mix = Array(repeating: Frame.zero, count: size)
            while first < voices.count && voices[first].end <= offset { first += 1 }
            for i in first..<voices.count {
                if voices[i].begin >= offset + size { break }
                voices[i].mix(&mix, offset: offset)
            }
            // Gate after reflections too. Fade into the boundary, never through it.
            let nearby = gates.filter { frames($0.to + 0.03) >= offset && frames($0.from - 0.03) < offset + size }
            var pcm = [Int16]()
            pcm.reserveCapacity(size * 2)
            for (index, frame) in mix.enumerated() {
                let sample = offset + index
                var envelope = min(1, Double(count - sample - 1) / Double(fade), Double(sample) / 240)
                for q in nearby {
                    let d = max(frames(q.from) - sample, sample - frames(q.to))
                    envelope = min(envelope, Double(max(0, d)) / 1440)
                }
                let sound = room.reflect(frame, amount: reflections) * (music ? 1.58 : 1.0)
                for side in 0...1 {
                    let x = sound[side] / limit
                    // Even simultaneous full-level transients on both stems leave headroom.
                    let value = Int((32767 * envelope * limit * x / sqrt(1 + x * x)).rounded())
                    peak = max(peak, abs(value))
                    pcm.append(Int16(value).littleEndian)
                }
            }
            try pcm.withUnsafeBytes { try file.write(contentsOf: Data($0)) }
        }
        try file.close()
        complete = peak > 0
        return complete
    }
}

private func wavHeader(_ samples: Int) -> Data {
    var data = Data("RIFF".utf8)
    func add<T: FixedWidthInteger>(_ n: T) {
        var value = n.littleEndian
        withUnsafeBytes(of: &value) { data.append(contentsOf: $0) }
    }
    add(UInt32(36 + samples * 4))
    data.append(contentsOf: "WAVEfmt ".utf8)
    add(UInt32(16)); add(UInt16(1)); add(UInt16(2)); add(UInt32(rate)); add(UInt32(rate * 4))
    add(UInt16(4)); add(UInt16(16))
    data.append(contentsOf: "data".utf8)
    add(UInt32(samples * 4))
    return data
}
