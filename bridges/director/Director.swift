import Foundation

#if os(macOS) && arch(arm64) && canImport(FoundationModels) && !CRIMSON_DISABLE_APPLE_DIRECTOR
import FoundationModels
#endif

typealias Record = [String: Any]

struct Problem: Error {
    let message: String
    init(_ message: String) { self.message = message }
}

func json(_ value: Any) throws -> String {
    let data = try JSONSerialization.data(withJSONObject: value, options: [.sortedKeys, .withoutEscapingSlashes])
    return String(decoding: data, as: UTF8.self)
}

func progress(_ text: String) {
    FileHandle.standardError.write(Data((text + "\n").utf8))
}

struct Brand: Codable {
    let name, color, background, ink, font: String
}

struct Request: Codable {
    let brief, direction, style, site: String
    let brand: Brand
    let shots: Int
    let seconds: Double
    let aspect: String
    let allow_studio: Bool?

    static func read() throws -> Self {
        // Consume one bounded request even when the caller writes it in several chunks.
        var body = Data()
        while let chunk = try FileHandle.standardInput.read(upToCount: 65536), !chunk.isEmpty {
            body.append(chunk)
            guard body.count <= 524288 else { throw Problem("Reduce the director input to 512 KiB or less.") }
        }
        guard let input = try? JSONDecoder().decode(Self.self, from: body) else {
            throw Problem("Invalid local director request. Supply a JSON brief with brand, style, direction, site, aspect, seconds and shot count.")
        }
        guard !input.brief.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
            throw Problem("Describe the film in the brief before writing.")
        }
        guard (1...24).contains(input.shots) else { throw Problem("Write 1 to 24 shots in each local pass.") }
        guard input.seconds.isFinite, input.seconds > 0, input.seconds <= 3600 else {
            throw Problem("Set the section duration in seconds, up to one hour.")
        }
        return input
    }
}

struct Availability {
    let available: Bool
    let context: Int
    let message: String

    static func unavailable(_ message: String) -> Self {
        Self(available: false, context: 0, message: message)
    }

    static func current() -> Self {
        #if os(macOS) && arch(arm64) && canImport(FoundationModels) && !CRIMSON_DISABLE_APPLE_DIRECTOR
        if #available(macOS 26.0, *) {
            let model = SystemLanguageModel.default
            switch model.availability {
            case .available:
                #if compiler(>=6.4)
                let capacity = model.contextSize
                #else
                let capacity = 4096
                #endif
                return Self(available: true, context: capacity, message: "On-device writing is ready on this Mac.")
            case .unavailable(.deviceNotEligible):
                return .unavailable("This Mac doesn't support on-device writing. Use a Mac with Apple Intelligence.")
            case .unavailable(.appleIntelligenceNotEnabled):
                return .unavailable("Enable Apple Intelligence in System Settings to write on this Mac.")
            case .unavailable(.modelNotReady):
                return .unavailable("Apple Intelligence is still preparing its model. Try again after setup completes.")
            default:
                return .unavailable("The on-device model is unavailable. Check Apple Intelligence in System Settings.")
            }
        }
        return .unavailable("On-device writing requires macOS 26 or later.")
        #else
        return .unavailable("On-device writing requires an Apple silicon build with Foundation Models support.")
        #endif
    }
}

#if !CRIMSON_DIRECTOR_TEST
@main
struct Director {
    static func main() async {
        do {
            switch Array(CommandLine.arguments.dropFirst()) {
            case ["--status"]:
                let status = Availability.current()
                print(try json(["available": status.available, "context": status.context, "message": status.message]))
            case ["--plan"]:
                let input = try Request.read()
                let status = Availability.current()
                guard status.available else { throw Problem(status.message) }
                #if os(macOS) && arch(arm64) && canImport(FoundationModels) && !CRIMSON_DISABLE_APPLE_DIRECTOR
                if #available(macOS 26.0, *) {
                    let movie = try await Writer(input: input, capacity: status.context).write()
                    print(try json(movie))
                    return
                }
                #endif
                throw Problem(status.message)
            default:
                throw Problem("Usage: director --status | --plan < request.json")
            }
        } catch let problem as Problem {
            progress(problem.message)
            exit(1)
        } catch {
            // Generation context can contain the original brief. Keep it out of process logs.
            progress("Could not complete the local plan. Try a shorter section or check Apple Intelligence in System Settings.")
            exit(1)
        }
    }
}
#endif
