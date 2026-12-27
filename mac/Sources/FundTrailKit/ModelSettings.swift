import Foundation
import Security

public protocol SecretStore: Sendable {
    func read() -> String
    func write(_ secret: String) throws
}

/// The model key, in the user's login keychain.
public struct Keychain: SecretStore {
    private var item: [String: Any] {
        [kSecClass as String: kSecClassGenericPassword,
         kSecAttrService as String: "local.fundtrail", kSecAttrAccount as String: "model-key"]
    }

    public init() {}

    public func read() -> String {
        var query = item
        query[kSecReturnData as String] = true
        var found: CFTypeRef?
        guard SecItemCopyMatching(query as CFDictionary, &found) == errSecSuccess,
              let data = found as? Data else { return "" }
        return String(decoding: data, as: UTF8.self)
    }

    public func write(_ secret: String) throws {
        SecItemDelete(item as CFDictionary)
        guard !secret.isEmpty else { return }
        var add = item
        add[kSecValueData as String] = Data(secret.utf8)
        let status = SecItemAdd(add as CFDictionary, nil)
        guard status == errSecSuccess else {
            throw ApiError.message("The key could not be saved in the Keychain (\(status)).")
        }
    }
}

/// Which model Ask uses. All blank means Ask is off.
public struct ModelSettings: Equatable, Sendable {
    public var url: String
    public var model: String
    public var key: String

    public init(url: String = "", model: String = "", key: String = "") {
        self.url = url
        self.model = model
        self.key = key
    }

    var environment: [String: String] {
        let values = ["FUNDTRAIL_BASE_URL": url, "FUNDTRAIL_MODEL": model, "FUNDTRAIL_API_KEY": key]
        return values.mapValues { $0.trimmingCharacters(in: .whitespacesAndNewlines) }.filter { !$0.value.isEmpty }
    }

    public static func load(from defaults: UserDefaults = .standard, secrets: SecretStore = Keychain()) -> ModelSettings {
        ModelSettings(url: defaults.string(forKey: "modelAddress") ?? "",
                      model: defaults.string(forKey: "modelName") ?? "", key: secrets.read())
    }

    public func save(to defaults: UserDefaults = .standard, secrets: SecretStore = Keychain()) throws {
        try secrets.write(key)
        defaults.set(url, forKey: "modelAddress")
        defaults.set(model, forKey: "modelName")
    }
}
