import AppKit
import FundTrailKit
import SwiftUI

@MainActor final class AppDelegate: NSObject, NSApplicationDelegate {
    let backend = Backend(install: .bundled)

    func applicationDidFinishLaunching(_ notification: Notification) {
        // Needed when run with `swift run`, which has no app bundle.
        NSApp.setActivationPolicy(.regular)
        NSApp.activate(ignoringOtherApps: true)
        backend.restart(with: .load())
    }

    func applicationWillTerminate(_ notification: Notification) { backend.stop() }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
}

@main struct FundTrailApp: App {
    @NSApplicationDelegateAdaptor private var delegate: AppDelegate

    var body: some Scene {
        Window("FundTrail", id: "main") { BackendView(backend: delegate.backend) }
        Settings { SettingsView(backend: delegate.backend) }
    }
}
