import Foundation
import Observation

/// One line of what `fundtrail backend` prints.
public enum SetupEvent: Equatable, Sendable {
    case step(name: String, done: Int, total: Int)
    case ready(port: Int)
    case error(String)

    public static func parse(_ line: String) -> SetupEvent? {
        struct Line: Decodable {
            let event: String
            let name: String?
            let done: Int?
            let total: Int?
            let port: Int?
            let message: String?
        }
        guard let line = try? JSONDecoder().decode(Line.self, from: Data(line.utf8)) else { return nil }
        switch line.event {
        case "step": return .step(name: line.name ?? "", done: line.done ?? 0, total: line.total ?? 0)
        case "ready": return line.port.map { .ready(port: $0) }
        case "error": return .error(line.message ?? "Setup failed.")
        default: return nil
        }
    }
}

public struct Command: Equatable, Sendable {
    public var executable: URL
    public var arguments: [String]
    public var environment: [String: String]
}

/// Where the app's own tools are and where it installs what it needs.
public struct Install: Sendable {
    public let resources: URL
    public let home: URL

    public init(resources: URL, home: URL) {
        self.resources = resources
        self.home = home
    }

    public static var bundled: Install {
        let chosen = ProcessInfo.processInfo.environment["FUNDTRAIL_HOME"]
        let home = chosen.map { URL(filePath: $0) }
            ?? URL.applicationSupportDirectory.appending(path: "FundTrail")
        return Install(resources: Bundle.main.resourceURL ?? URL(filePath: "."), home: home)
    }

    static let titles = [
        "Downloading Python", "Downloading libraries (over 1 GB the first time)", "Installing FundTrail",
    ]

    var uv: URL { resources.appending(path: "uv") }
    private var venv: URL { home.appending(path: "venv") }
    private var marker: URL { home.appending(path: "environment-version") }
    var log: URL { home.appending(path: "logs/backend.log") }

    private var version: String {
        (try? String(contentsOf: resources.appending(path: "version"), encoding: .utf8)) ?? ""
    }

    /// True on first launch, after the app has been replaced by a different one, and after a
    /// build that did not finish.
    var needsEnvironment: Bool {
        (try? String(contentsOf: marker, encoding: .utf8)) != version
            || !FileManager.default.isExecutableFile(atPath: backend.executable.path)
    }

    /// Called before rebuilding, so a half-built environment is never taken for a finished one.
    func markUnbuilt() {
        try? FileManager.default.removeItem(at: marker)
    }

    func markBuilt() throws {
        try version.write(to: marker, atomically: true, encoding: .utf8)
    }

    /// Nothing is inherited from the user's shell, so their own Python setup cannot interfere.
    private var environment: [String: String] {
        let shell = ProcessInfo.processInfo.environment
        return [
            "HOME": NSHomeDirectory(), "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
            "TMPDIR": shell["TMPDIR"] ?? NSTemporaryDirectory(), "LANG": "en_US.UTF-8",
            "FUNDTRAIL_HOME": home.path,
            "UV_CACHE_DIR": home.appending(path: "uv-cache").path,
            "UV_PYTHON_INSTALL_DIR": home.appending(path: "python").path,
            "UV_PYTHON_PREFERENCE": "only-managed", "UV_NO_CONFIG": "1",
        ]
    }

    var commands: [Command] {
        let python = venv.appending(path: "bin/python").path
        let wheel = (try? FileManager.default.contentsOfDirectory(atPath: resources.path))?
            .first { $0.hasSuffix(".whl") } ?? "fundtrail.whl"
        return [
            ["venv", "--clear", "--python", "3.13", venv.path],
            ["pip", "install", "--python", python, "--require-hashes",
             "-r", resources.appending(path: "requirements.txt").path],
            ["pip", "install", "--python", python, "--no-deps", resources.appending(path: wheel).path],
        ].map { Command(executable: uv, arguments: $0, environment: environment) }
    }

    var backend: Command {
        Command(executable: venv.appending(path: "bin/fundtrail"), arguments: ["backend"],
                environment: environment)
    }
}

/// Builds the environment if needed, then runs the backend for as long as the app is open.
@MainActor @Observable public final class Backend {
    public enum State {
        case working(String, Double?)
        case ready(Client)
        case failed(String)
    }

    public private(set) var state = State.working("Starting", nil)
    /// Added to the backend's environment, for the model settings.
    public var extraEnvironment: [String: String] = [:]

    private let install: Install
    private var process: Process?
    private var input: Pipe?
    private var run = 0
    private var lock: Int32 = -1

    public init(install: Install) {
        self.install = install
    }

    public func start() {
        stop()
        state = .working("Starting", nil)
        let this = run
        Task { await setUpAndServe(this) }
    }

    public func restart(with settings: ModelSettings) {
        extraEnvironment = settings.environment
        start()
    }

    /// Closing the pipe is the signal to stop; the same happens by itself if the app dies.
    public func stop() {
        run += 1
        try? input?.fileHandleForWriting.close()
        input = nil
        process = nil
    }

    private func setUpAndServe(_ this: Int) async {
        do {
            guard FileManager.default.fileExists(atPath: install.uv.path) else {
                state = .failed("This copy of FundTrail is incomplete. Build it with mac/build-app.sh.")
                return
            }
            guard try holdHomeFolder() else {
                state = .failed("FundTrail is already open. Use that window, or quit it and press Retry.")
                return
            }
            let log = try openLog()
            defer { try? log.close() }
            if install.needsEnvironment {
                install.markUnbuilt()
                for (command, title) in zip(install.commands, Install.titles) {
                    state = .working(title, nil)
                    let status = try await finish(command, log: log)
                    guard this == run else { return }
                    guard status == 0 else {
                        state = .failed("\(title) failed: \(errorLine())\nCheck the internet connection and try again.")
                        return
                    }
                }
                try install.markBuilt()
            }
            try await serve(this, log: log)
        } catch {
            if this == run { state = .failed(error.localizedDescription) }
        }
    }

    private func serve(_ this: Int, log: FileHandle) async throws {
        state = .working("Starting", nil)
        let token = UUID().uuidString
        var command = install.backend
        command.environment.merge(extraEnvironment) { _, new in new }
        command.environment["FUNDTRAIL_TOKEN"] = token
        let output = Pipe()
        _ = try launch(command, output: output, error: log)
        var ready = false
        for await line in Self.lines(output.fileHandleForReading) {
            guard this == run else { return }
            switch SetupEvent.parse(line) {
            case .step(let name, let done, let total):
                state = Self.progress(name, done, total)
            case .ready(let port):
                ready = true
                state = .ready(Client(port: port, token: token))
            case .error(let message):
                state = .failed(message)
                return
            case nil:
                break
            }
        }
        guard this == run else { return }
        state = .failed(ready ? "FundTrail's backend stopped." : "The backend stopped during setup: \(lastLogLine())")
    }

    private static func progress(_ name: String, _ done: Int, _ total: Int) -> State {
        switch name {
        case "model": .working("Getting the search model (about 500 MB the first time)", nil)
        case "circulars": .working("Downloading circulars", nil)
        default: .working("Reading circulars, \(done) of \(total)", Double(done) / Double(max(total, 1)))
        }
    }

    /// Runs a setup command to its end. The shell kills it if our end of the pipe closes.
    private func finish(_ command: Command, log: FileHandle) async throws -> Int32 {
        let script = """
        exec 3<&0
        "$@" </dev/null 3<&- &
        child=$!
        ( cat <&3; kill "$child" ) >/dev/null 2>&1 &
        watcher=$!
        wait "$child"
        status=$?
        kill "$watcher" 2>/dev/null
        exit $status
        """
        let wrapped = Command(
            executable: URL(filePath: "/bin/sh"),
            arguments: ["-c", script, "sh", command.executable.path] + command.arguments,
            environment: command.environment)
        let (ended, signal) = AsyncStream<Int32>.makeStream()
        _ = try launch(wrapped, output: log, error: log) {
            signal.yield($0)
            signal.finish()
        }
        for await status in ended { return status }
        return -1
    }

    private func launch(_ command: Command, output: Any, error: FileHandle,
                        ended: (@Sendable (Int32) -> Void)? = nil) throws -> Process {
        let process = Process()
        let input = Pipe()
        process.executableURL = command.executable
        process.arguments = command.arguments
        process.environment = command.environment
        process.currentDirectoryURL = install.home
        process.standardInput = input
        process.standardOutput = output
        process.standardError = error
        if let ended { process.terminationHandler = { ended($0.terminationStatus) } }
        try process.run()
        self.process = process
        self.input = input
        return process
    }

    private static func lines(_ handle: FileHandle) -> AsyncStream<String> {
        AsyncStream { continuation in
            Thread.detachNewThread {
                var buffer = Data()
                while true {
                    let data = handle.availableData
                    if data.isEmpty { break }
                    buffer.append(data)
                    while let end = buffer.firstIndex(of: 10) {
                        continuation.yield(String(decoding: buffer[buffer.startIndex..<end], as: UTF8.self))
                        buffer.removeSubrange(buffer.startIndex...end)
                    }
                }
                continuation.finish()
            }
        }
    }

    /// Two copies would rebuild the same environment under each other. The lock is kept until
    /// the app exits, and the system releases it even after a crash.
    private func holdHomeFolder() throws -> Bool {
        if lock >= 0 { return true }
        try FileManager.default.createDirectory(at: install.home, withIntermediateDirectories: true)
        let file = open(install.home.appending(path: "lock").path, O_CREAT | O_RDWR | O_CLOEXEC, 0o600)
        guard file >= 0 else { throw ApiError.message("Cannot write to \(install.home.path).") }
        guard flock(file, LOCK_EX | LOCK_NB) == 0 else {
            close(file)
            return false
        }
        lock = file
        return true
    }

    private func errorLine() -> String {
        let text = (try? String(contentsOf: install.log, encoding: .utf8)) ?? ""
        return text.split(whereSeparator: \.isNewline).last { $0.hasPrefix("error:") }.map(String.init)
            ?? lastLogLine()
    }

    private func openLog() throws -> FileHandle {
        try FileManager.default.createDirectory(
            at: install.log.deletingLastPathComponent(), withIntermediateDirectories: true)
        try Data().write(to: install.log)  // one launch's worth, never growing
        return try FileHandle(forWritingTo: install.log)
    }

    private func lastLogLine() -> String {
        let text = (try? String(contentsOf: install.log, encoding: .utf8)) ?? ""
        return text.split(whereSeparator: \.isNewline).last.map(String.init) ?? "no details in the log"
    }
}
