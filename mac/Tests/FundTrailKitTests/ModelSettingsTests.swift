import Foundation
import Testing

@testable import FundTrailKit

private final class Memory: SecretStore, @unchecked Sendable {
    var value = ""
    func read() -> String { value }
    func write(_ secret: String) throws { value = secret }
}

@Test func nothingSetGivesNoVariables() {
    #expect(ModelSettings().environment.isEmpty)
}

@Test func aKeyAloneMeansOpenRouter() {
    #expect(ModelSettings(key: " k ").environment == ["FUNDTRAIL_API_KEY": "k"])
}

@Test func anotherProviderGetsAddressModelAndKey() {
    let settings = ModelSettings(url: "http://localhost:11434/v1", model: "m", key: "k")
    #expect(settings.environment == [
        "FUNDTRAIL_BASE_URL": "http://localhost:11434/v1", "FUNDTRAIL_MODEL": "m", "FUNDTRAIL_API_KEY": "k",
    ])
}

@Test func theKeyIsKeptInTheSecretStoreAndNotInPreferences() throws {
    let suite = "fundtrail-test-\(UUID().uuidString)"
    let defaults = try #require(UserDefaults(suiteName: suite))
    defer { defaults.removePersistentDomain(forName: suite) }
    let secrets = Memory()
    try ModelSettings(url: "u", model: "m", key: "s3cret").save(to: defaults, secrets: secrets)
    #expect(secrets.value == "s3cret")
    #expect(!(defaults.persistentDomain(forName: suite) ?? [:]).values.contains { "\($0)" == "s3cret" })
    #expect(ModelSettings.load(from: defaults, secrets: secrets) == ModelSettings(url: "u", model: "m", key: "s3cret"))
}
