import Foundation

public struct Question: Encodable, Sendable {
    public var question: String
    public var asOf: String?
    public init(question: String, asOf: String? = nil) {
        self.question = question
        self.asOf = asOf
    }
}

public struct Health: Decodable, Sendable { public let ask: Bool }

public struct SearchResult: Decodable, Sendable {
    public let asOf: String
    public let hits: [Hit]
}

public struct Hit: Decodable, Sendable {
    public let circularNumber, clauseNo, text, title, issuedOn, url: String
    public let historyChecked: Bool
    public let replaced: [String]
}

public struct Answer: Decodable, Sendable {
    public let answer: String
    public let warnings: [String]
}

public struct StatementRequest: Encodable, Sendable {
    public var statement: Data  // sent as base64
    public var password: String
    public var offline: Bool
    public var slab: Double?
    public init(statement: Data, password: String, offline: Bool, slab: Double? = nil) {
        self.statement = statement
        self.password = password
        self.offline = offline
        self.slab = slab
    }
}

public struct XrayReport: Decodable, Sendable {
    public let funds: [Fund]
    public let value: Double
    public let xirr, feeDrag: Double?
    public let warnings: [String]
    public let tax: Tax?

    public struct Fund: Decodable, Sendable {
        public let scheme, note: String
        public let value: Double
        public let xirr, feeDrag: Double?
    }

    public struct Tax: Decodable, Sendable {
        public let gains: Gains
        public let total, lossLeftOver: Double
        public let notes: [String]
        public let slabMissing, ratesOutdated: Bool
    }

    public struct Gains: Decodable, Sendable {
        public let equityShort, equityLong, otherLong, slab: Double
    }
}

public struct UploadedFile: Encodable, Sendable {
    public var name: String
    public var data: Data
    public var sheet: String?
    public init(name: String, data: Data, sheet: String? = nil) {
        self.name = name
        self.data = data
        self.sheet = sheet
    }
}

public struct OverlapRequest: Encodable, Sendable {
    public var files: [UploadedFile]
    public init(files: [UploadedFile]) { self.files = files }
}

public struct OverlapResult: Decodable, Sendable {
    public let pairs: [Pair]
    public struct Pair: Decodable, Sendable {
        public let first, second: String
        public let total: Double
        public let common: [Holding]
    }
    public struct Holding: Decodable, Sendable {
        public let name: String
        public let weight: Double
    }
}

public struct OneRequest: Encodable, Sendable {
    public var kind, query: String
    public var years: Int
}

public struct Figures: Decodable, Sendable {
    public let start, end: String
    public let totalReturn, cagr, volatility, maxDrawdown: Double
    public let rollingMedian, rollingWorst, rollingPositive: Double?
}

public struct OneResult: Decodable, Sendable {
    public let title, source: String
    public let figures: Figures?
    public let reason: String?
}

public struct RankRequest: Encodable, Sendable {
    public var by: String
    public var years: Int
    public var category, index: String?
    public var tickers: [String]?
}

public struct RankResult: Decodable, Sendable {
    public let rows: [Row]
    public let skipped: [Skipped]
    public let total: Int
    public let source: String

    public struct Row: Decodable, Sendable {
        public let name: String
        public let cagr, volatility, maxDrawdown: Double
        public let rollingMedian: Double?
    }
    public struct Skipped: Decodable, Sendable { public let name, reason: String }
}

public func percent(_ value: Double?) -> String {
    guard let value else { return "n/a" }
    return String(format: "%.1f%%", value * 100)
}

public func rupees(_ value: Double) -> String {
    value.formatted(.currency(code: "INR").precision(.fractionLength(0)))
}

/// The size of a difference; the words around it say which way it goes.
public func signedRupees(_ value: Double) -> String { rupees(abs(value)) }
