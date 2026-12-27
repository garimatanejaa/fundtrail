# FundTrail: design

Date: 2026-12-27. Status: approved; scope updates included.

## Intent

A job portfolio project: a research assistant for Indian mutual funds and stocks that

1. answers SEBI mutual fund rule questions **as of a given date**, citing circular and clause, and
2. analyses the user's own holdings from a consolidated account statement (CAS), and
3. researches mutual funds and stocks: price history, returns, risk and rankings.

Assumption: the target roles are AI or backend engineering.

## Goals

- Date-aware rule answers that are measurably better than plain search, with a published evaluation.
- Fund and stock research: CAGR, volatility, max drawdown, rolling returns, and rankings within a fund category, an NSE index or a list of tickers. Facts only.
- A statement X-ray: XIRR, Regular-plan fee drag, fund overlap, estimated tax if sold today.
- Every number comes from code, never from the LLM.
- A web demo that a recruiter can try with sample data and no install. It also serves as the laptop version.
- A Mac app, built after the web demo.

## Non-goals

- A model picker in the product.
- Long-term memory, user accounts.
- Demat holdings (stocks, ETFs) in the statement X-ray.
- Circulars outside mutual funds.

## Anti-goals

The project fails, even if it runs, if:

- it gives buy or sell advice,
- it states a superseded rule as current,
- real personal financial data reaches the repository, logs, traces or an LLM,
- the author cannot explain any part of it in an interview.

## Approaches

| Approach | Trade-off |
|---|---|
| **A. Own build of all features (chosen)** | More work, fully explainable |
| B. Date-aware rules only | Smaller, weaker demo |

A was chosen by the author. Rules are built first, so B is what remains if time runs out.

## Design

### Parts

- **Agent:** LangGraph. A router sends a question to the rules agent, the portfolio agent, the research agent, more than one of them, or an out-of-scope reply.
- **Store:** SQLite, one file; search compares the question with every clause. See `release-design.md`.
- **LLM:** any OpenAI-compatible endpoint. Claude Opus 5.6 through OpenRouter by default. Routing arrives with the second agent.
- **Embeddings:** `nomic-embed-text`, run locally and in the hosted demo.
- **API:** FastAPI. All logic sits behind it, so every front end shows the same answers.
- **Web UI:** Streamlit, a client of the API. Used in the browser on a laptop.
- **Mac app:** SwiftUI, a client of the same API running on the same Mac: chat, citations, X-ray charts, statement picker. It holds no LLM key.

### Structure

Light domain-driven design, in Python.

| Context | Holds |
|---|---|
| Rules | circulars, clauses, relations, as-of dates |
| Portfolio | statements, holdings, transactions, XIRR, fee drag, tax |
| Market data | schemes, NAVs, stock prices and fundamentals (mostly fetching, kept flat) |
| Research | returns, risk, ranking metrics |

Rules, Portfolio and Research have `domain`, `application` and `infrastructure` layers. The domain layer has no database or LLM code. The agent and API only call use cases. No event sourcing or CQRS.

### Date-aware rules

- Each clause is stored with its source circular, clause number, `effective_from` and `effective_to`.
- Relations between circulars: replaces, amends, rescinds, at clause level where the text allows.
- Relations start from the dataset's circular-level supersession links. Many point to circulars it does not contain.
- An LLM proposes clause-level relations. A person checks them before they count.
- A question carries an as-of date (default today). Search only returns clauses in force on that date.
- An answer shows the rule, the citation, and what it replaced.
- If the history of a clause is unverified, the answer says so.
- Start with a few topics (for example expense ratios and scheme categories), verified fully, then widen.

### Circular sources

- Base: Hugging Face dataset `opnsrcntrbtrian/sebi-circulars` (listed as CC BY 4.0), pinned to one revision, filtered to mutual funds.
- It has no effective dates for these circulars, so the issue date is used.
- Issue date is not the date a rule takes effect: some circulars start months later or are deferred by an addendum. Date-aware search must read effective dates from the circular text.
- Newer circulars: fetched from sebi.gov.in page links, or uploaded as PDFs.
- PDF upload of circulars: command line first, then a button in the web UI. Local only; the hosted demo accepts no uploads.

### Statement X-ray

- Input: a detailed CAS PDF from CAMS or KFintech, with transaction history.
- Parsed in code. Name, PAN, email, address and folio numbers are dropped at parse time.
- Metrics, in order: XIRR, fee drag against the Direct plan, overlap between funds, tax estimate.
- Overlap needs monthly portfolio disclosures from fund houses. Start with the funds in the sample statement.
- The LLM sees only computed results and fund names.
- The hosted demo offers synthetic sample statements only, with no upload. Real statements run locally.
- The Mac app sends a real statement only to the backend on the same Mac, never to the hosted one.

### Fund and stock research

- Sources: AMFI and mfapi.in for funds, Yahoo Finance for stocks, niftyindices.com for index members.
- Prices are cached in SQLite.
- The return and risk functions are shared with the X-ray.
- Rankings list skipped candidates with the reason.

### Evaluation

- A hand-verified golden set of dated questions, each with the correct clause.
- Baseline: plain vector search. Compare with date-aware search on hit rate, MRR and the share of answers that cite a superseded clause.
- X-ray maths: unit tests against hand-calculated cases.
- Answer checks: every percentage traces to a tool result, every citation was actually retrieved.

## Build order

1. Ingestion, clause storage, plain search, golden set, baseline numbers.
2. Rule relations and date-aware search, compared against the baseline.
3. Web UI and hosted demo for rules.
4. CAS parsing, XIRR, fee drag.
5. Overlap and tax estimate.
6. Fund and stock research: single fund or stock first, then rankings.
7. Mac app.

Optional, only if time is left and Go roles are a target: move NAV ingestion to a Go worker that writes the market data tables, which Python only reads. No Go API.

Each step leaves something that can be shown.

## To verify before building

- The dataset's accuracy is unverified; spot-check it. Circular text originates from sebi.gov.in, whose copyright policy allows reproduction free of charge after permission by email, with the source acknowledged. Ask before the hosted demo shows circular text.
- Which master circulars and regulations are in force today, including what replaced the 1996 mutual fund regulations.
- Current capital gains rules. Keep rates in dated configuration, not in code.
- Whether an existing CAS parser fits, and its license.
- Terms of use for NAV, stock price, index and portfolio disclosure data.
- How to give the Mac app to other people. Signing and notarising need a paid Apple Developer Program membership.

## Left to the builder

Database schema, chunking, prompts, module layout, hosting provider, charts.

## Open

- No deadline given. Build in order and stop at any step.
