import Foundation
import Testing

@testable import FundTrailKit

/// A resources folder with a stand-in `uv` that builds a stand-in backend.
private func fixture(backend: String = "", failingStep: String = "none") throws -> Install {
    let root = FileManager.default.temporaryDirectory.appending(path: "fund trail \(UUID().uuidString)")
    let resources = root.appending(path: "Resources")
    let home = root.appending(path: "Application Support")
    try FileManager.default.createDirectory(at: resources, withIntermediateDirectories: true)
    let uv = """
    #!/bin/sh
    if [ "$1" = "\(failingStep)" ]; then echo "downloading"; echo "error: no network" >&2; exit 2; fi
    if [ "$1" = venv ]; then
      for last; do :; done
      mkdir -p "$last/bin"
      cp "\(resources.path)/fundtrail" "$last/bin/fundtrail"
    fi
    """
    try uv.write(to: resources.appending(path: "uv"), atomically: true, encoding: .utf8)
    try "#!/bin/sh\n\(backend)".write(to: resources.appending(path: "fundtrail"), atomically: true, encoding: .utf8)
    for name in ["uv", "fundtrail"] {
        try FileManager.default.setAttributes(
            [.posixPermissions: 0o755], ofItemAtPath: resources.appending(path: name).path)
    }
    try "v1\n".write(to: resources.appending(path: "version"), atomically: true, encoding: .utf8)
    try "".write(to: resources.appending(path: "requirements.txt"), atomically: true, encoding: .utf8)
    try "".write(to: resources.appending(path: "fundtrail-0.1.0-py3-none-any.whl"), atomically: true, encoding: .utf8)
    return Install(resources: resources, home: home)
}

private let serving = """
echo '{"event":"step","name":"index","done":1,"total":2}'
echo 'noise'
echo '{"event":"ready","port":4321}'
cat > /dev/null
"""

@MainActor private func wait(for backend: Backend, until done: (Backend.State) -> Bool) async throws {
    for _ in 0..<500 {
        if done(backend.state) { return }
        try await Task.sleep(for: .milliseconds(20))
    }
    Issue.record("still \(backend.state)")
}

private func isReady(_ state: Backend.State) -> Bool { if case .ready = state { true } else { false } }
private func failure(_ state: Backend.State) -> String? { if case .failed(let why) = state { why } else { nil } }

@Test func readsEachEventAndIgnoresOtherText() {
    #expect(SetupEvent.parse(#"{"event":"step","name":"index","done":2,"total":9}"#) == .step(name: "index", done: 2, total: 9))
    #expect(SetupEvent.parse(#"{"event":"ready","port":5123}"#) == .ready(port: 5123))
    #expect(SetupEvent.parse(#"{"event":"error","message":"no"}"#) == .error("no"))
    #expect(SetupEvent.parse("Loading weights: 100%") == nil)
}

@Test func environmentIsBuiltOnceAndAgainForANewerApp() throws {
    let install = try fixture()
    #expect(install.needsEnvironment)
    try FileManager.default.createDirectory(at: install.home, withIntermediateDirectories: true)
    let program = install.home.appending(path: "venv/bin/fundtrail")
    try FileManager.default.createDirectory(at: program.deletingLastPathComponent(), withIntermediateDirectories: true)
    try "#!/bin/sh\n".write(to: program, atomically: true, encoding: .utf8)
    try FileManager.default.setAttributes([.posixPermissions: 0o755], ofItemAtPath: program.path)
    try install.markBuilt()
    #expect(!install.needsEnvironment)
    try "v2\n".write(to: install.resources.appending(path: "version"), atomically: true, encoding: .utf8)
    #expect(install.needsEnvironment)
}

@Test func commandsUseTheBundledToolAndKeepEverythingInTheHomeFolder() throws {
    let install = try fixture()
    let commands = install.commands
    #expect(commands.count == 3)
    for command in commands {
        #expect(command.executable == install.resources.appending(path: "uv"))
        #expect(command.environment["UV_CACHE_DIR"]?.hasPrefix(install.home.path) == true)
        #expect(command.environment["UV_PYTHON_INSTALL_DIR"]?.hasPrefix(install.home.path) == true)
        #expect(command.environment["UV_PYTHON_PREFERENCE"] == "only-managed")
    }
    #expect(commands[1].arguments.contains("--require-hashes"))
    #expect(commands[2].arguments.contains("--no-deps"))
    #expect(install.backend.environment["FUNDTRAIL_HOME"] == install.home.path)
}

@MainActor @Test func setsUpThenBecomesReadyInAFolderWithSpaces() async throws {
    let install = try fixture(backend: serving)
    let backend = Backend(install: install)
    backend.start()
    try await wait(for: backend, until: isReady)
    #expect(!install.needsEnvironment)
    backend.stop()
}

@MainActor @Test func aFailedStepShowsItsLastLineAndCanBeRetried() async throws {
    let install = try fixture(backend: serving, failingStep: "pip")
    let backend = Backend(install: install)
    backend.start()
    try await wait(for: backend) { failure($0) != nil }
    #expect(failure(backend.state)?.contains("error: no network") == true)
    #expect(install.needsEnvironment)
    let fixed = try String(contentsOf: install.resources.appending(path: "uv"), encoding: .utf8)
        .replacingOccurrences(of: "= \"pip\" ]", with: "= \"none\" ]")
    try fixed.write(to: install.resources.appending(path: "uv"), atomically: false, encoding: .utf8)
    backend.start()
    try await wait(for: backend, until: isReady)
    backend.stop()
}

@MainActor @Test func aBackendThatStopsIsReported() async throws {
    let backend = Backend(install: try fixture(backend: "echo '{\"event\":\"ready\",\"port\":1}'"))
    backend.start()
    try await wait(for: backend) { failure($0) != nil }
    #expect(failure(backend.state)?.contains("stopped") == true)
}

@MainActor @Test func stoppingEndsARunningSetupCommand() async throws {
    let install = try fixture()
    let marker = install.home.appending(path: "still-running")
    try "#!/bin/sh\nsleep 2\ntouch \"\(marker.path)\"\n".write(
        to: install.resources.appending(path: "uv"), atomically: false, encoding: .utf8)
    let backend = Backend(install: install)
    backend.start()
    try await Task.sleep(for: .milliseconds(500))
    backend.stop()
    try await Task.sleep(for: .seconds(3))
    #expect(!FileManager.default.fileExists(atPath: marker.path))
}

@Test func sendsTheTokenToTheReportedPort() async throws {
    let seen = Seen()
    let client = Client(port: 4321, token: "abc") { request in
        await seen.set(request)
        return (Data(#"{"ask":false}"#.utf8), 200)
    }
    _ = try await client.health()
    let request = await seen.request
    #expect(request?.url?.absoluteString == "http://127.0.0.1:4321/health")
    #expect(request?.value(forHTTPHeaderField: "x-fundtrail-token") == "abc")
}

private actor Seen {
    var request: URLRequest?
    func set(_ request: URLRequest) { self.request = request }
}

@MainActor @Test func aFailedUpgradeCanStillBeRepairedByGoingBack() async throws {
    let install = try fixture(backend: serving)
    let first = Backend(install: install)
    first.start()
    try await wait(for: first, until: isReady)
    first.stop()

    let version = install.resources.appending(path: "version")
    let uv = install.resources.appending(path: "uv")
    let working = try String(contentsOf: uv, encoding: .utf8)
    try "v2\n".write(to: version, atomically: false, encoding: .utf8)
    try working.replacingOccurrences(of: "= \"none\" ]", with: "= \"pip\" ]")
        .write(to: uv, atomically: false, encoding: .utf8)
    // The same object stands in for the newer app: it already holds the home folder.
    first.start()
    try await wait(for: first) { failure($0) != nil }
    first.stop()

    try "v1\n".write(to: version, atomically: false, encoding: .utf8)
    #expect(install.needsEnvironment)
}

@Test func aMissingProgramMeansTheEnvironmentIsBuiltAgain() throws {
    let install = try fixture()
    try FileManager.default.createDirectory(at: install.home, withIntermediateDirectories: true)
    try install.markBuilt()
    #expect(install.needsEnvironment)
}

@MainActor @Test func aSecondCopyIsTurnedAwayAndTheFirstKeepsWorking() async throws {
    let install = try fixture(backend: serving)
    let first = Backend(install: install)
    first.start()
    try await wait(for: first, until: isReady)
    let second = Backend(install: install)
    second.start()
    try await wait(for: second) { failure($0) != nil }
    #expect(failure(second.state)?.contains("already open") == true)
    #expect(isReady(first.state))
    first.start()  // restarting itself is not a second copy
    try await wait(for: first, until: isReady)
    first.stop()
}

@MainActor @Test func aSetupFailureShowsTheErrorAndNotOnlyItsCause() async throws {
    let install = try fixture()
    try "#!/bin/sh\necho 'error: Failed to fetch'; echo '  Caused by: Connection refused'\nexit 2\n".write(
        to: install.resources.appending(path: "uv"), atomically: false, encoding: .utf8)
    let backend = Backend(install: install)
    backend.start()
    try await wait(for: backend) { failure($0) != nil }
    #expect(failure(backend.state)?.contains("error: Failed to fetch") == true)
    #expect(failure(backend.state)?.contains("internet") == true)
}
