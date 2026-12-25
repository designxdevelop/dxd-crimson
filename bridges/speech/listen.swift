// What is said in a sound or video file, word by word, with the times. On this Mac, nothing is sent anywhere.
//
//   listen FILE [LANGUAGE]   {"language":"en_US","words":[[from_ms,to_ms,"Hello,"],...]}
//
// The words are Apple's (SpeechAnalyzer, macOS 26 and later). The first time a language is used macOS downloads it.
import AVFoundation
import Speech

struct Problem: Error { let words: String }
// Exit 2 means the language model is unavailable. Let Crimson try the local
// Whisper listener in that case, while reporting audio and file errors as-is.
struct Unavailable: Error { let words: String }

@available(macOS 26, *)
func listen(_ file: String, _ language: String?) async throws -> (String, [[Any]]) {
    let wanted = language.map(Locale.init(identifier:)) ?? Locale.current
    let asset = AVURLAsset(url: URL(fileURLWithPath: file))
    guard let track = try? await asset.loadTracks(withMediaType: .audio).first else { return (wanted.identifier, []) }
    guard let locale = await SpeechTranscriber.supportedLocale(equivalentTo: wanted) else {
        throw Unavailable(words: "This Mac cannot write down \(Locale.current.localizedString(forIdentifier: wanted.identifier) ?? wanted.identifier).")
    }
    let transcriber = SpeechTranscriber(locale: locale, transcriptionOptions: [], reportingOptions: [], attributeOptions: [.audioTimeRange])
    do {
        if let request = try await AssetInventory.assetInstallationRequest(supporting: [transcriber]) { try await request.downloadAndInstall() }
    } catch { throw Unavailable(words: error.localizedDescription) }
    guard let format = await SpeechAnalyzer.bestAvailableAudioFormat(compatibleWith: [transcriber]) else { throw Unavailable(words: "Speech recognition is not ready on this Mac. Try again in a minute.") }

    // The analyzer reads sound files, not films: hand it the sound alone, in the form it likes.
    let scratch = FileManager.default.temporaryDirectory.appendingPathComponent("crimson-listen-\(UUID().uuidString).caf")
    defer { try? FileManager.default.removeItem(at: scratch) }
    let reader = try AVAssetReader(asset: asset)
    let output = AVAssetReaderTrackOutput(track: track, outputSettings: [AVFormatIDKey: kAudioFormatLinearPCM, AVSampleRateKey: format.sampleRate, AVNumberOfChannelsKey: 1,
        AVLinearPCMBitDepthKey: 16, AVLinearPCMIsFloatKey: false, AVLinearPCMIsBigEndianKey: false, AVLinearPCMIsNonInterleaved: false])
    reader.add(output)
    guard reader.startReading() else { throw reader.error ?? Problem(words: "The sound cannot be read.") }
    var levels: [Float] = [] // the loudest sample of every 10 ms
    let first: Double = try {
        let pcm = AVAudioFormat(commonFormat: .pcmFormatInt16, sampleRate: format.sampleRate, channels: 1, interleaved: true)!
        let out = try AVAudioFile(forWriting: scratch, settings: pcm.settings, commonFormat: .pcmFormatInt16, interleaved: true)
        var first: Double?, samples: [Int16] = []
        let step = Int(format.sampleRate / 100)
        while let sample = output.copyNextSampleBuffer() {
            if first == nil { first = max(0, CMSampleBufferGetPresentationTimeStamp(sample).seconds) }
            let count = AVAudioFrameCount(CMSampleBufferGetNumSamples(sample))
            guard count > 0, let buffer = AVAudioPCMBuffer(pcmFormat: pcm, frameCapacity: count) else { continue }
            buffer.frameLength = count
            CMSampleBufferCopyPCMDataIntoAudioBufferList(sample, at: 0, frameCount: Int32(count), into: buffer.mutableAudioBufferList)
            try out.write(from: buffer)
            samples.append(contentsOf: UnsafeBufferPointer(start: buffer.int16ChannelData![0], count: Int(count)))
            while samples.count >= step {
                levels.append(samples.prefix(step).reduce(0) { max($0, abs(Float($1))) })
                samples.removeFirst(step)
            }
        }
        return first ?? 0
    }()
    if reader.status == .failed { throw reader.error ?? Problem(words: "The sound cannot be read.") }

    let analyzer = SpeechAnalyzer(modules: [transcriber])
    let heard = Task {
        var words: [[Any]] = []
        for try await result in transcriber.results {
            for run in result.text.runs {
                guard let range = run.audioTimeRange else { continue }
                let from = range.start.seconds + first, to = range.end.seconds + first
                // Mostly one word is one run. Where it is not, the words share the time by their length.
                let parts = String(result.text[run.range].characters).split(whereSeparator: \.isWhitespace).map(String.init)
                let letters = Double(max(1, parts.reduce(0) { $0 + $1.count }))
                var at = from
                for part in parts {
                    let end = at + (to - from) * Double(part.count) / letters
                    words.append([Int((at * 1000).rounded()), Int((end * 1000).rounded()), part])
                    at = end
                }
            }
        }
        return words
    }
    // A word is given the silence after it. Without that, a pause is as long as it sounds.
    let sorted = levels.sorted()
    let quiet = sorted.isEmpty ? 0 : max(sorted[sorted.count / 10] * 2.5, sorted[sorted.count * 95 / 100] * 0.03)
    func tight(_ word: [Any]) -> [Any] {
        let start = Int(first * 100)
        var from = word[0] as! Int / 10 - start, to = word[1] as! Int / 10 - start
        while to - from > 8, levels.indices.contains(to - 1), levels[to - 1] <= quiet { to -= 1 }
        while to - from > 8, levels.indices.contains(from), levels[from] <= quiet { from += 1 }
        return [(from + start) * 10, (to + start) * 10, word[2]]
    }
    if let end = try await analyzer.analyzeSequence(from: AVAudioFile(forReading: scratch)) { try await analyzer.finalizeAndFinish(through: end) }
    else { await analyzer.cancelAndFinishNow() }
    return (locale.identifier, try await heard.value.map(tight))
}

@main struct Listen {
    static func main() async {
        let args = CommandLine.arguments
        func fail(_ words: String, _ status: Int32 = 1) -> Never { FileHandle.standardError.write(Data((words + "\n").utf8)); exit(status) }
        if args.count < 2 { fail("usage: listen FILE [LANGUAGE]") }
        guard #available(macOS 26, *) else { fail("Apple Speech needs macOS 26 or later.", 2) }
        do {
            let (language, words) = try await listen(args[1], args.count > 2 && !args[2].isEmpty ? args[2] : nil)
            print(String(decoding: try JSONSerialization.data(withJSONObject: ["language": language, "words": words]), as: UTF8.self))
        } catch let unavailable as Unavailable { fail(unavailable.words, 2) }
        catch let problem as Problem { fail(problem.words) }
        catch { fail(error.localizedDescription) }
    }
}
