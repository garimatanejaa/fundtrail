import Charts
import SwiftUI
import UniformTypeIdentifiers

public enum Section: String, CaseIterable, Identifiable {
    case rules = "Rules"
    case xray = "Statement X-ray"
    case overlap = "Fund overlap"
    case research = "Research"
    public var id: Self { self }
    var icon: String {
        switch self {
        case .rules: "book"
        case .xray: "doc.text.magnifyingglass"
        case .overlap: "circle.grid.2x1"
        case .research: "chart.line.uptrend.xyaxis"
        }
    }
}

public struct RootView: View {
    @State private var section: Section? = .rules
    private let client: Client

    public init(client: Client = Client(), start: Section = .rules) {
        self.client = client
        _section = State(initialValue: start)
    }

    public var body: some View {
        NavigationSplitView {
            List(Section.allCases, selection: $section) { Label($0.rawValue, systemImage: $0.icon) }
                .navigationSplitViewColumnWidth(190)
        } detail: {
            // All four stay alive so switching sections keeps what was typed and found.
            ZStack {
                ForEach(Section.allCases) { item in
                    page(item).opacity(item == (section ?? .rules) ? 1 : 0)
                        .allowsHitTesting(item == (section ?? .rules))
                        .disabled(item != (section ?? .rules))
                }
            }
        }
        .frame(minWidth: 780, minHeight: 520)
    }

    @ViewBuilder private func page(_ item: Section) -> some View {
        switch item {
        case .rules: RulesView(client: client)
        case .xray: XrayView(client: client)
        case .overlap: OverlapView(client: client)
        case .research: ResearchView(client: client)
        }
    }
}

/// Runs one request at a time and holds its result or its error.
@MainActor @Observable final class Task_<Value: Sendable> {
    var value: Value?
    var error: String?
    var busy = false

    func run(_ work: @escaping @Sendable () async throws -> Value) {
        guard !busy else { return }
        busy = true
        error = nil
        value = nil
        Task {
            do { value = try await work() } catch { self.error = error.localizedDescription }
            busy = false
        }
    }
}

struct Page<Form: View, Results: View>: View {
    let title: String
    let note: String
    var busy = false
    var error: String?
    @ViewBuilder let form: Form
    @ViewBuilder let results: Results

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                Text(title).font(.title2.bold())
                Text(note).foregroundStyle(.secondary)
                form
                if busy { ProgressView().controlSize(.small) }
                if let error { Label(error, systemImage: "exclamationmark.triangle").foregroundStyle(.red) }
                results
            }
            .padding(20)
            .frame(maxWidth: .infinity, alignment: .leading)
            .textSelection(.enabled)
        }
    }
}

struct Card<Content: View>: View {
    @ViewBuilder let content: Content
    var body: some View {
        VStack(alignment: .leading, spacing: 6) { content }
            .padding(12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(.quaternary.opacity(0.4), in: RoundedRectangle(cornerRadius: 8))
    }
}

private func day(_ date: Date) -> String {
    date.formatted(.iso8601.year().month().day().dateSeparator(.dash))
}

struct RulesView: View {
    let client: Client
    @State private var question = ""
    @State private var date = Date.now
    @State private var search = Task_<SearchResult>()
    @State private var answer = Task_<Answer>()

    private var empty: Bool { question.trimmingCharacters(in: .whitespaces).isEmpty }
    // Today is the default, and then a date named in the question may take over.
    private var chosen: String? { Calendar.current.isDateInToday(date) ? nil : day(date) }

    var body: some View {
        Page(title: "SEBI mutual fund rules", note: "Rules in force on the date you pick. Not financial advice.",
             busy: search.busy || answer.busy, error: search.error ?? answer.error) {
            TextField("How long can an NFO stay open?", text: $question)
                .textFieldStyle(.roundedBorder).onSubmit(find)
            HStack {
                DatePicker("In force on", selection: $date, displayedComponents: .date).fixedSize()
                Spacer()
                Button("Search rules", action: find).keyboardShortcut(.defaultAction)
                Button("Ask", action: writeAnswer).help("Writes an answer with a language model")
            }
            .disabled(empty)
        } results: {
            if let answer = answer.value {
                Card {
                    Text(answer.answer)
                    ForEach(answer.warnings, id: \.self) { Text("This answer \($0).").foregroundStyle(.orange) }
                }
            }
            if let result = search.value {
                if result.hits.isEmpty { Text("No rule in force on \(result.asOf).") }
                ForEach(Array(result.hits.enumerated()), id: \.offset) { _, hit in
                    Card {
                        Text("\(hit.circularNumber), clause \(hit.clauseNo)").bold()
                        Text("\(hit.title) · issued \(hit.issuedOn)").font(.caption).foregroundStyle(.secondary)
                        if let url = URL(string: hit.url), url.scheme == "https" {
                            Link("Read on sebi.gov.in", destination: url).font(.caption)
                        }
                        if !hit.replaced.isEmpty {
                            Text("This circular replaced: \(hit.replaced.joined(separator: ", "))").font(.caption)
                        }
                        if !hit.historyChecked {
                            Text("History not checked: this may have been changed since.")
                                .font(.caption).foregroundStyle(.orange)
                        }
                        Text(hit.text)
                    }
                }
            }
        }
    }

    private func find() {
        guard !empty else { return }
        answer.value = nil
        answer.error = nil
        let q = Question(question: question, asOf: day(date))
        search.run { [client] in try await client.search(q) }
    }

    private func writeAnswer() {
        search.value = nil
        search.error = nil
        let q = Question(question: question, asOf: chosen)
        answer.run { [client] in try await client.ask(q) }
    }
}

struct XrayView: View {
    let client: Client
    @State private var file: URL?
    @State private var choosing = false
    @State private var password = ""
    @State private var slab = ""
    @State private var offline = false
    @State private var report = Task_<XrayReport>()

    var body: some View {
        Page(title: "Statement X-ray",
             note: "A detailed CAMS or KFintech statement. It is read on this Mac and not stored. "
                 + "Fees and tax look up fund prices by scheme code on mfapi.in.",
             busy: report.busy, error: report.error) {
            HStack {
                Button("Choose statement…") { choosing = true }
                Text(file?.lastPathComponent ?? "No file chosen").foregroundStyle(.secondary)
            }
            .fileImporter(isPresented: $choosing, allowedContentTypes: [.pdf]) { file = try? $0.get() }
            HStack {
                SecureField("Statement password", text: $password).frame(width: 220)
                TextField("Tax slab %", text: $slab).frame(width: 90)
                Toggle("Offline (no fees or tax)", isOn: $offline)
                Spacer()
                Button("Analyse", action: analyse).disabled(file == nil || password.isEmpty)
            }
            .textFieldStyle(.roundedBorder)
        } results: {
            if let report = report.value { XrayResults(report: report) }
        }
    }

    private func analyse() {
        guard let file else { return }
        let rate = Double(slab)
        if !slab.isEmpty && rate == nil {
            report.error = "Tax slab must be a number, for example 30."
            return
        }
        let secret = password
        let offline = offline
        password = ""  // not kept after sending
        report.run { [client] in
            let access = file.startAccessingSecurityScopedResource()
            defer { if access { file.stopAccessingSecurityScopedResource() } }
            return try await client.xray(StatementRequest(
                statement: try Data(contentsOf: file), password: secret, offline: offline, slab: rate))
        }
    }
}

struct XrayResults: View {
    let report: XrayReport

    var body: some View {
        ForEach(report.warnings, id: \.self) { Text($0).foregroundStyle(.orange) }
        Card {
            Text("Total value \(rupees(report.value))").font(.title3.bold())
            Text("Return a year (XIRR) \(percent(report.xirr))")
            if let drag = report.feeDrag {
                Text("In Direct plans the compared funds would be worth \(signedRupees(drag)) " + (drag >= 0 ? "more" : "less"))
            }
        }
        Chart(Array(report.funds.enumerated()), id: \.offset) { _, fund in
            BarMark(x: .value("Value", fund.value), y: .value("Fund", fund.scheme))
        }
        .frame(height: CGFloat(report.funds.count) * 34 + 30)
        ForEach(Array(report.funds.enumerated()), id: \.offset) { _, fund in
            Card {
                Text(fund.scheme).bold()
                Text("Value \(rupees(fund.value)) · return a year \(percent(fund.xirr))")
                if let drag = fund.feeDrag {
                    Text("In the Direct plan it would be worth \(signedRupees(drag)) " + (drag >= 0 ? "more" : "less"))
                }
                if !fund.note.isEmpty { Text(fund.note).font(.caption).foregroundStyle(.secondary) }
            }
        }
        if let tax = report.tax {
            Card {
                Text("If sold today: tax about \(rupees(tax.total))").bold()
                line("Gain, equity held over a year", tax.gains.equityLong)
                line("Gain, equity a year or less", tax.gains.equityShort)
                line("Gain, other long term", tax.gains.otherLong)
                line("Gain taxed at your slab rate", tax.gains.slab)
                line("Loss left over", tax.lossLeftOver)
                if tax.slabMissing { Text("Slab-rate gain is not in the tax figure. Enter your slab.").foregroundStyle(.orange) }
                if tax.ratesOutdated { Text("Tax rates may be out of date.").foregroundStyle(.orange) }
                ForEach(tax.notes, id: \.self) { Text($0).font(.caption) }
                Text("Estimate for a resident individual with no other capital gains. Leaves out surcharge and exit load.")
                    .font(.caption).foregroundStyle(.secondary)
            }
        }
    }

    @ViewBuilder private func line(_ label: String, _ amount: Double) -> some View {
        if amount.rounded() != 0 { Text("\(label): \(rupees(amount))") }
    }
}

struct OverlapView: View {
    let client: Client
    @State private var files: [URL] = []
    @State private var choosing = false
    @State private var result = Task_<OverlapResult>()

    private let types: [UTType] = [UTType(filenameExtension: "xlsx") ?? .data, .commaSeparatedText]

    var body: some View {
        Page(title: "Fund overlap", note: "Pick two to six monthly portfolio files (.xlsx or .csv) from fund houses.",
             busy: result.busy, error: result.error) {
            HStack {
                Button("Choose files…") { choosing = true }
                Text(files.map(\.lastPathComponent).joined(separator: ", ")).foregroundStyle(.secondary)
                Spacer()
                Button("Compare", action: compare).disabled(!(2...6).contains(files.count))
            }
            .fileImporter(isPresented: $choosing, allowedContentTypes: types, allowsMultipleSelection: true) {
                files = (try? $0.get()) ?? []
            }
        } results: {
            ForEach(Array((result.value?.pairs ?? []).enumerated()), id: \.offset) { _, pair in
                Card {
                    Text("\(pair.first)  and  \(pair.second)").bold()
                    Text(String(format: "Overlap %.1f%%", pair.total)).font(.title3)
                    ForEach(Array(pair.common.enumerated()), id: \.offset) { _, held in
                        Text(String(format: "%.1f%%  ", held.weight) + held.name)
                    }
                }
            }
        }
    }

    private func compare() {
        let files = files
        result.run { [client] in
            let uploads = try files.map { url in
                let access = url.startAccessingSecurityScopedResource()
                defer { if access { url.stopAccessingSecurityScopedResource() } }
                return UploadedFile(name: url.lastPathComponent, data: try Data(contentsOf: url))
            }
            return try await client.overlap(OverlapRequest(files: uploads))
        }
    }
}

struct ResearchView: View {
    enum Mode: String, CaseIterable {
        case fund = "One fund", stock = "One stock", category = "Fund category", index = "NSE index", tickers = "Tickers"

        var hint: String {
            switch self {
            case .fund: "parag parikh flexi direct growth"
            case .stock: "RELIANCE"
            case .category: "flexi cap"
            case .index: "nifty 50"
            case .tickers: "RELIANCE TCS INFY"
            }
        }
        var ranks: Bool { self == .category || self == .index || self == .tickers }
    }

    let client: Client
    @State private var mode = Mode.fund
    @State private var query = ""
    @State private var years = 3
    @State private var metric = "cagr"
    @State private var one = Task_<OneResult>()
    @State private var ranking = Task_<RankResult>()

    var body: some View {
        Page(title: "Fund and stock research", note: "Past figures from public prices. Not advice.",
             busy: one.busy || ranking.busy, error: one.error ?? ranking.error) {
            Picker("Look at", selection: $mode) { ForEach(Mode.allCases, id: \.self) { Text($0.rawValue) } }
                .pickerStyle(.segmented).labelsHidden()
            TextField(mode.hint, text: $query).textFieldStyle(.roundedBorder).onSubmit(look)
            HStack {
                Stepper("Over \(years) years", value: $years, in: 1...10).fixedSize()
                if mode.ranks {
                    Picker("Rank by", selection: $metric) {
                        ForEach(["cagr", "return", "volatility", "drawdown", "risk", "consistency"], id: \.self) { Text($0) }
                    }
                    .fixedSize()
                }
                Spacer()
                Button("Look up", action: look).keyboardShortcut(.defaultAction)
                    .disabled(query.trimmingCharacters(in: .whitespaces).isEmpty)
            }
        } results: {
            if let result = one.value { oneCard(result) }
            if let result = ranking.value { rankCard(result) }
        }
    }

    private func oneCard(_ result: OneResult) -> some View {
        Card {
            Text(result.title).bold()
            if let f = result.figures {
                Text("\(f.start) to \(f.end)").font(.caption)
                Text("Return \(percent(f.totalReturn)) · a year \(percent(f.cagr))")
                Text("Volatility \(percent(f.volatility)) · worst fall \(percent(f.maxDrawdown))")
                Text("One-year periods: middle \(percent(f.rollingMedian)), worst \(percent(f.rollingWorst)), \(percent(f.rollingPositive)) positive")
            } else {
                Text(result.reason ?? "")
            }
            Text("Source: \(result.source)").font(.caption).foregroundStyle(.secondary)
        }
    }

    private func rankCard(_ result: RankResult) -> some View {
        Card {
            Text("\(result.rows.count) shown of \(result.total)").bold()
            Grid(alignment: .leading, horizontalSpacing: 14) {
                GridRow { Text("Name"); Text("CAGR"); Text("Volatility"); Text("Worst fall") }.font(.caption.bold())
                ForEach(Array(result.rows.enumerated()), id: \.offset) { position, row in
                    GridRow {
                        Text("\(position + 1). \(row.name)")
                        Text(percent(row.cagr))
                        Text(percent(row.volatility))
                        Text(percent(row.maxDrawdown))
                    }
                }
            }
            ForEach(Array(result.skipped.enumerated()), id: \.offset) { _, item in
                Text("Skipped \(item.name): \(item.reason)").font(.caption)
            }
            Text("Source: \(result.source)").font(.caption).foregroundStyle(.secondary)
        }
    }

    private func look() {
        let text = query.trimmingCharacters(in: .whitespaces)
        guard !text.isEmpty else { return }
        one.value = nil
        one.error = nil
        ranking.value = nil
        ranking.error = nil
        let mode = mode
        if mode.ranks {
            let request = RankRequest(
                by: metric, years: years, category: mode == .category ? text : nil,
                index: mode == .index ? text : nil,
                tickers: mode == .tickers ? text.split(whereSeparator: { " ,".contains($0) }).map(String.init) : nil)
            ranking.run { [client] in try await client.rank(request) }
        } else {
            let request = OneRequest(kind: mode == .fund ? "fund" : "stock", query: text, years: years)
            one.run { [client] in try await client.one(request) }
        }
    }
}
