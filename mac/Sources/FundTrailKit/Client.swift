import Foundation

public enum ApiError: LocalizedError, Equatable {
    case notRunning
    case message(String)

    public var errorDescription: String? {
        switch self {
        case .notRunning: "FundTrail's backend stopped. Quit and open FundTrail again."
        case .message(let text): text
        }
    }
}

private struct Failure: Decodable { let detail: String }

/// Talks to the API on this Mac, and nowhere else: statements and passwords go through here.
public struct Client: Sendable {
    public typealias Transport = @Sendable (URLRequest) async throws -> (Data, Int)
    private let base: URL
    private let token: String?
    private let transport: Transport

    public init(port: Int = 8000, token: String? = nil, transport: @escaping Transport = Client.network) {
        base = URL(string: "http://127.0.0.1:\(port)")!
        self.token = token
        self.transport = transport
    }

    public static let network: Transport = { request in
        // Ephemeral: nothing about a statement is cached on disk.
        let session = URLSession(configuration: .ephemeral)
        let (data, response) = try await session.data(for: request)
        return (data, (response as? HTTPURLResponse)?.statusCode ?? 0)
    }

    static func encode(_ body: some Encodable) throws -> Data {
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        encoder.outputFormatting = .sortedKeys
        return try encoder.encode(body)
    }

    public func health() async throws -> Health { try await send("health", body: nil) }
    public func search(_ q: Question) async throws -> SearchResult { try await post("search", q) }
    public func ask(_ q: Question) async throws -> Answer { try await post("ask", q) }
    public func xray(_ r: StatementRequest) async throws -> XrayReport { try await post("xray", r) }
    public func overlap(_ r: OverlapRequest) async throws -> OverlapResult { try await post("overlap", r) }
    public func one(_ r: OneRequest) async throws -> OneResult { try await post("research/one", r) }
    public func rank(_ r: RankRequest) async throws -> RankResult { try await post("research/rank", r) }

    private func post<T: Decodable>(_ path: String, _ body: some Encodable) async throws -> T {
        try await send(path, body: try Self.encode(body))
    }

    private func send<T: Decodable>(_ path: String, body: Data?) async throws -> T {
        var request = URLRequest(url: base.appending(path: path), timeoutInterval: 300)
        if let token { request.setValue(token, forHTTPHeaderField: "x-fundtrail-token") }
        if let body {
            request.httpMethod = "POST"
            request.httpBody = body
            request.setValue("application/json", forHTTPHeaderField: "content-type")
        }
        let (data, status): (Data, Int)
        do {
            (data, status) = try await transport(request)
        } catch let error as URLError where error.code == .cannotConnectToHost {
            throw ApiError.notRunning
        }
        guard status == 200 else {
            let detail = try? JSONDecoder().decode(Failure.self, from: data).detail
            throw ApiError.message(detail ?? "The request was not accepted. Check what you entered.")
        }
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        return try decoder.decode(T.self, from: data)
    }
}
