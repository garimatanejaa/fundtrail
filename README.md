# FundTrail

A Mac app for Indian mutual funds and stocks.

Ask what a SEBI mutual fund rule said on a given date, check your own statement for returns,
fees and tax, see how much two funds overlap, and compare funds and stocks. Numbers are computed
in code, rule results link to the circular and clause, and the work runs on your Mac.

Research only, not financial advice.

## Install

FundTrail is built from source. You need macOS 14 or newer, [uv](https://docs.astral.sh/uv/),
[Docker](https://www.docker.com/products/docker-desktop/) and the Swift toolchain (Command Line
Tools is enough: `xcode-select --install`).

```bash
git clone https://github.com/garimatanejaa/fundtrail.git
cd fundtrail
docker compose up -d db          # the database
uv sync
uv run fundtrail ingest          # loads the circulars; downloads data and a model the first time
./mac/build-app.sh               # builds mac/FundTrail.app
```

The app is signed for your own Mac only, not for sharing.

## Open the app

With Docker running, start the backend and leave that Terminal open:

```bash
docker compose up -d db
uv run fundtrail serve
```

Then, from a second Terminal in the same folder:

```bash
open mac/FundTrail.app
```

The app talks only to the backend on your Mac. If it is not running, the app says so.
When you are done, close the app, press Ctrl+C in the backend Terminal and run
`docker compose stop`.

## Using the app

Pick a section in the sidebar.

### Rules

1. Type a question, for example `How long can an NFO stay open?`
2. Set **In force on** to the date you care about. It starts at today.
3. Press **Search rules** (or Return) to see the matching clauses, each with its circular number,
   issue date and a link to sebi.gov.in.

**Ask** writes an answer from those clauses with a language model. It needs the setup in
[Asking questions](#asking-questions). Left on today's date, a date named in your question is used.

A result marked "History not checked" may have been changed since it was issued.

### Statement X-ray

1. Get a **detailed** consolidated account statement from CAMS or KFintech, starting from your
   first investment.
2. Press **Choose statement…**, pick the PDF and type its password.
3. Optionally add your tax slab (for example `30`), then press **Analyse**.

You get each fund's value and yearly return, what the Direct plan would be worth for the same
money, and an estimate of the tax if you sold everything today. Tick **Offline** to use no
network; fees and tax are then left out.

### Fund overlap

1. Download the monthly portfolio files (`.xlsx` or `.csv`) from the fund houses' websites.
2. Press **Choose files…**, pick two to six of them, then **Compare**.

You get the overlap of each pair and the holdings they share.

### Research

Choose what to look at, type it, set the number of years and press **Look up**.

| Look at | Type | You get |
| --- | --- | --- |
| One fund | `parag parikh flexi direct growth` | returns, volatility, worst fall, one-year periods |
| One stock | `RELIANCE` | the same, for the stock |
| Fund category | `flexi cap` | a ranking of the category |
| NSE index | `nifty 50` | a ranking of today's members |
| Tickers | `RELIANCE TCS INFY` | a ranking of your list |

Rankings can be ordered by yearly return, total return, volatility, worst fall, return per unit
of risk or consistency.

## Asking questions

`ask` sends your question and the retrieved clauses to a model. Set one up in a `.env` file in the project folder, then restart
`fundtrail serve`.

OpenRouter (default, Claude Opus 5.6 unless `FUNDTRAIL_MODEL` says otherwise):

```
OPENROUTER_API_KEY=your-key
```

Any other OpenAI-compatible provider, including a local server:

```
FUNDTRAIL_BASE_URL=http://localhost:11434/v1
FUNDTRAIL_MODEL=name-of-a-model-that-supports-tools
FUNDTRAIL_API_KEY=your-key   # leave out for a local server
```

Paid models cost money per question. The answer cites circular and clause. Code then checks that every citation and
percentage is in the retrieved text, and prints a warning if one is not.


## Command line and web page

Everything the app does also works from the terminal:

```bash
uv run fundtrail search "maximum NFO period" --as-of 2021-06-01
uv run fundtrail ask "How long can an NFO stay open?"
uv run fundtrail xray path/to/statement.pdf --slab 30      # --offline, --equity ISIN, --debt ISIN
uv run fundtrail overlap fund-a.xlsx fund-b.xlsx           # file:sheet for one sheet of a workbook
uv run fundtrail research fund "parag parikh flexi direct growth"
uv run fundtrail research stock RELIANCE --years 5
uv run fundtrail research rank --category "flexi cap" --by risk
```

There is also a web page for rule search. With `fundtrail serve` running:

```bash
uv run streamlit run src/fundtrail/web/app.py --server.address localhost
```

Open http://localhost:8501. It has no login or rate limit, so do not expose it to the internet.

## Adding circulars

```bash
uv run fundtrail add circular.pdf --number N --title T --issued-on YYYY-MM-DD
```

Or list SEBI circular page URLs in `data/urls.txt`, then run `uv run fundtrail fetch` and
`uv run fundtrail ingest`.

Which rule replaces which is recorded in `data/relations.yaml`. After editing it, run
`uv run fundtrail relations apply`. Only entries marked `checked: true` count.

## Your data

| What | Where |
| --- | --- |
| Circulars, clauses and cached prices | the Postgres volume in Docker |
| Downloaded dataset and circular PDFs | `data/dataset/`, `data/pdfs/` (not in Git) |
| Model key | `.env` (not in Git) |
| Your statement | read when you analyse it, never stored |

Name, PAN, email, address and folio numbers are dropped as the statement is read. For fees and
tax, FundTrail asks mfapi.in for prices by scheme code, so that site can see which funds were
looked up. `ask` sends your question and the retrieved clauses to your model provider.

## Limits

- Replacement history is only as complete as `data/relations.yaml`.
- Tax is an estimate for a resident individual with tax year 2026-27 rates, checked on
  2026-12-27. It leaves out surcharge, exit load and your other capital gains.
- Research uses past prices only, from AMFI, mfapi.in and Yahoo Finance. Index rankings use
  today's members, which flatters the results. The usage terms of these sources have not been
  checked, so keep it to personal use.

## Search quality

Measured 2026-12-27 with 10 reviewed relations (master circular replacements and one start date).

| Question set | Search | hit@10 | MRR | Superseded clause in top 10 |
|---|---|---|---|---|
| Own, clause level (30) | plain | 0.67 | 0.37 | 0.87 |
| Own, clause level (30) | date-aware | 0.87 | 0.66 | 0.22 |
| Dataset, circular level (51) | plain | 0.80 | 0.51 | 0.60 |
| Dataset, circular level (51) | date-aware | 0.71 | 0.57 | 0.20 |
| Dataset, expected circular still in force (40) | plain | 0.82 | 0.59 | |
| Dataset, expected circular still in force (40) | date-aware | 0.88 | 0.70 | |

The relations were chosen after the own questions were written, so read the own-set gain with care.
A held-out set is still to be written.

Why dataset hit@10 falls on all 51: eight questions are dated today but expect only a circular that
has since been replaced, so date-aware search does not return it. Three other questions improve.
The 40-question rows leave out the eleven whose expected circulars are all replaced.

## Data

[SEBI Circulars Dataset](https://huggingface.co/datasets/opnsrcntrbtrian/sebi-circulars), listed as CC BY 4.0,
pinned to one revision. Its accuracy is unverified. Circular text originates from sebi.gov.in.


## Develop

```bash
uv run pytest                                              # needs the database
uv run pytest -m "not integration and not model"           # needs neither
./mac/test.sh                                              # Mac app tests
uv run fundtrail evaluate --set own                        # or --set dataset
```

| Folder | What |
| --- | --- |
| `src/fundtrail/rules` | circulars, clause search, date logic |
| `src/fundtrail/agent` | answers with checked citations |
| `src/fundtrail/portfolio` | statement X-ray, tax, overlap |
| `src/fundtrail/research` | fund and stock figures |
| `src/fundtrail/web` | local API and web page |
| `mac` | the SwiftUI app |
| `evals` | search test questions |
| `docs/design.md` | design |
