import SwiftUI

/// Shows setup progress until the backend answers, then the app itself.
public struct BackendView: View {
    private let backend: Backend

    public init(backend: Backend) { self.backend = backend }

    public var body: some View {
        switch backend.state {
        case .ready(let client):
            RootView(client: client)
        case .working(let step, let fraction):
            panel {
                if let fraction {
                    ProgressView(value: fraction).frame(width: 320)
                } else {
                    ProgressView()
                }
                Text(step)
                Text("The first launch takes several minutes. Keep the window open.")
                    .font(.caption).foregroundStyle(.secondary)
            }
        case .failed(let why):
            panel {
                Label(why, systemImage: "exclamationmark.triangle").foregroundStyle(.red)
                    .textSelection(.enabled)
                Button("Retry") { backend.start() }.keyboardShortcut(.defaultAction)
            }
        }
    }

    private func panel(@ViewBuilder _ content: () -> some View) -> some View {
        VStack(spacing: 14) {
            Text("FundTrail").font(.title.bold())
            content()
        }
        .padding(30)
        .frame(minWidth: 780, minHeight: 520)
    }
}
