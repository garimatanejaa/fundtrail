import SwiftUI

public struct SettingsView: View {
    private let backend: Backend
    @State private var settings = ModelSettings.load()
    @State private var message = ""

    public init(backend: Backend) { self.backend = backend }

    public var body: some View {
        Form {
            SecureField("API key", text: $settings.key)
            TextField("Provider address", text: $settings.url, prompt: Text("Blank for OpenRouter"))
            TextField("Model", text: $settings.model, prompt: Text("Blank for the default"))
            Text("Only the Ask button uses this. It sends your question and the matching clauses to the "
                 + "provider, which may charge for it. Another provider needs both an address and a model.")
                .font(.caption).foregroundStyle(.secondary)
            if settings.keyUnreadable {
                Text("A saved key could not be read. Leave the field blank to keep it, or type it again.")
                    .font(.caption).foregroundStyle(.orange)
            }
            HStack {
                Text(message).font(.caption)
                Spacer()
                Button("Save", action: save).keyboardShortcut(.defaultAction)
            }
        }
        .padding(20)
        .frame(width: 440)
    }

    private func save() {
        do {
            try settings.save()
            backend.restart(with: settings)
            message = "Saved. FundTrail is restarting its backend."
        } catch {
            message = error.localizedDescription
        }
    }
}
