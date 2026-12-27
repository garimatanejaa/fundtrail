import Foundation
import Testing

@testable import FundTrailKit

private func client(_ status: Int, _ body: String, seen: Box? = nil) -> Client {
    Client { request in
        seen?.request = request
        return (Data(body.utf8), status)
    }
}

final class Box: @unchecked Sendable {
    var request: URLRequest?
}

@Test func sendsOnlyToThisMacInTheApiShape() async throws {
    let box = Box()
    _ = try await client(200, #"{"as_of":"2026-05-01","hits":[]}"#, seen: box)
        .search(Question(question: "nfo", asOf: "2026-05-01"))
    let request = try #require(box.request)
    #expect(request.url?.absoluteString == "http://127.0.0.1:8000/search")
    let body = String(decoding: request.httpBody ?? Data(), as: UTF8.self)
    #expect(body.contains(#""as_of":"2026-05-01""#))
}

@Test func leavesTheDateOutWhenNoneIsChosen() throws {
    let body = String(decoding: try Client.encode(Question(question: "q", asOf: nil)), as: UTF8.self)
    #expect(body == #"{"question":"q"}"#)
}

@Test func readsAClauseResult() async throws {
    let body = #"{"as_of":"2026-12-27","hits":[{"circular_number":"N","clause_no":"1.7","text":"t","history_checked":false,"replaced":["OLD"],"title":"M","issued_on":"2026-03-20","url":""}]}"#
    let hit = try #require(try await client(200, body).search(Question(question: "q")).hits.first)
    #expect(hit.circularNumber == "N" && !hit.historyChecked && hit.replaced == ["OLD"])
}

@Test func readsAStatementReportWithAndWithoutTax() async throws {
    let fund = #"{"scheme":"A","value":1100.0,"xirr":0.1,"fee_drag":null,"note":""}"#
    let tax = #"{"gains":{"equity_short":0,"equity_long":5,"other_long":0,"slab":0},"total":0,"loss_left_over":0,"notes":[],"slab_missing":false,"rates_outdated":false}"#
    let without = #"{"funds":[\#(fund)],"value":1100,"xirr":0.1,"fee_drag":null,"warnings":[],"tax":null}"#
    let with = #"{"funds":[],"value":0,"xirr":null,"fee_drag":2,"warnings":["w"],"tax":\#(tax)}"#
    let upload = StatementRequest(statement: Data("x".utf8), password: "p", offline: true)
    let first = try await client(200, without).xray(upload)
    #expect(first.tax == nil && first.funds.first?.feeDrag == nil)
    let second = try await client(200, with).xray(upload)
    #expect(second.tax?.gains.equityLong == 5 && second.feeDrag == 2)
}

@Test func filesTravelAsBase64() throws {
    let body = try Client.encode(StatementRequest(statement: Data("abc".utf8), password: "p", offline: false))
    #expect(String(decoding: body, as: UTF8.self).contains(#""statement":"YWJj""#))
}

@Test func showsTheServersMessage() async {
    await #expect(throws: ApiError.message("wrong password for this statement")) {
        _ = try await client(400, #"{"detail":"wrong password for this statement"}"#)
            .search(Question(question: "q"))
    }
}

@Test func aRefusedConnectionSaysToReopenTheApp() async {
    let offline = Client { _ in throw URLError(.cannotConnectToHost) }
    await #expect(throws: ApiError.notRunning) { _ = try await offline.health() }
    #expect(ApiError.notRunning.errorDescription?.contains("Quit and open FundTrail again") == true)
}

@Test func percentagesReadWell() {
    #expect(percent(0.1234) == "12.3%" && percent(nil) == "n/a")
}
