import Foundation
import Security

public protocol SecretStore: Sendable {
    /// Empty when nothing is saved; throws when something may be saved but cannot be read.
    func read() throws -> String
    func write(_ secret: String) throws
}

/// The model key, in the user's login keychain.
public struct Keychain: SecretStore {
    private var item: [String: Any] {
        [kSecClass as String: kSecClassGenericPassword,
         kSecAttrService as String: "local.fundtrail", kSecAttrAccount as String: "model-key"]
    }

    public init() {}

    public func read() throws -> String {
        var query = item
        query[kSecReturnData as String] = true
        var found: CFTypeRef?
        let status = SecItemCopyMatching(query as CFDictionary, &found)
        if status == errSecItemNotFound { return "" }
        guard status == errSecSuccess, let data = found as? Data else {
            throw ApiError.message("The saved key could not be read from the Keychain (\(status)).")
        }
        return String(decoding: data, as: UTF8.self)
    }

    /// Changes the item in place, so a failure leaves the old key as it was.
    public func write(_ secret: String) throws {
        var status: OSStatus
        if secret.isEmpty {
            status = SecItemDelete(item as CFDictionary)
            if status == errSecItemNotFound { status = errSecSuccess }
        } else {
            let value = [kSecValueData as String: Data(secret.utf8)]
            status = SecItemUpdate(item as CFDictionary, value as CFDictionary)
            if status == errSecItemNotFound {
                status = SecItemAdd(item.merging(value) { _, new in new } as CFDictionary, nil)
            }
        }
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
    /// A key may be saved that we were not allowed to read, so a blank field must not erase it.
    public var keyUnreadable = false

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
        var settings = ModelSettings(url: defaults.string(forKey: "modelAddress") ?? "",
                                     model: defaults.string(forKey: "modelName") ?? "")
        do { settings.key = try secrets.read() } catch { settings.keyUnreadable = true }
        return settings
    }

    public func save(to defaults: UserDefaults = .standard, secrets: SecretStore = Keychain()) throws {
        if !(keyUnreadable && key.isEmpty) { try secrets.write(key) }
        defaults.set(url, forKey: "modelAddress")
        defaults.set(model, forKey: "modelName")
    }
}
