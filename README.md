<img src="docs/logo.png" width="96" alt="FundTrail logo">

# FundTrail

A Mac app for Indian mutual funds and stocks.

Ask what a SEBI mutual fund rule said on a given date, check your own statement for returns,
fees and tax, see how much two funds overlap, and compare funds and stocks. Numbers are computed
in code, rule results link to the circular and clause, and the work runs on your Mac.

Research only, not financial advice.

## Install

For a Mac with Apple Silicon and macOS 14 or newer. Nothing else is needed first.

```bash
curl -fsSL https://raw.githubusercontent.com/garimatanejaa/fundtrail/main/install.sh | bash
```

This puts FundTrail in `/Applications` (or `~/Applications` when that is not writable). Open it
from Spotlight. To remove it:

```bash
curl -fsSL https://raw.githubusercontent.com/garimatanejaa/fundtrail/main/install.sh | bash -s -- --uninstall
```

You can also download `FundTrail.zip` from the
[latest release](https://github.com/garimatanejaa/fundtrail/releases/latest). The app is not
notarized by Apple, so macOS blocks a copy downloaded with a browser: open it once, then allow it
under System Settings → Privacy & Security.

### First launch

The app sets itself up once and shows each step. It needs an internet connection and about 3 GB
of disk space. On an Apple Silicon Mac it took about 10 minutes: 2 for Python and libraries, 1 for
the search model and circulars, and 7 to read every clause. Later launches take a few seconds. If a
step fails, press **Retry**; finished steps are kept.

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

**Ask** sends your question and the matching clauses to a language model. Everything else works
without one. Open **Settings** (⌘,), enter the details and press **Save**.

| Provider | API key | Provider address | Model |
| --- | --- | --- | --- |
| OpenRouter (default: Claude Opus 5.6) | your key | blank | blank, or another model name |
| Any OpenAI-compatible provider | your key | its `/v1` address | a model that supports tools |
| A local server such as Ollama | blank | `http://localhost:11434/v1` | a model that supports tools |

The key is kept in your macOS Keychain. The app is not signed with an Apple Developer ID, so after
an update macOS may ask you to allow it to read the key again. Paid models cost money per question. The answer cites
circular and clause. Code then checks that every citation and percentage is in the retrieved text,
and shows a warning if one is not.

On the command line, put `OPENROUTER_API_KEY`, or `FUNDTRAIL_BASE_URL`, `FUNDTRAIL_MODEL` and
`FUNDTRAIL_API_KEY`, in a `.env` file.

## Command line and web page

From a clone of this repository, with [uv](https://docs.astral.sh/uv/), everything the app does
also works from the terminal. It shares the app's data.

```bash
uv sync
uv run fundtrail ingest                                    # once, unless the app has done it
uv run fundtrail search "maximum NFO period" --as-of 2021-06-01
uv run fundtrail ask "How long can an NFO stay open?"
uv run fundtrail xray path/to/statement.pdf --slab 30      # --offline, --equity ISIN, --debt ISIN
uv run fundtrail overlap fund-a.xlsx fund-b.xlsx           # file:sheet for one sheet of a workbook
uv run fundtrail research fund "parag parikh flexi direct growth"
uv run fundtrail research stock RELIANCE --years 5
uv run fundtrail research rank --category "flexi cap" --by risk
```

There is also a web page for rule search:

```bash
uv run fundtrail serve                                     # in its own Terminal
uv run streamlit run src/fundtrail/web/app.py --server.address localhost
```

Open http://localhost:8501. It has no login or rate limit, so do not expose it to the internet.

## Adding circulars

```bash
uv run fundtrail add circular.pdf --number N --title T --issued-on YYYY-MM-DD
```

Or list SEBI circular page URLs in `urls.txt` in the data folder, then run `uv run fundtrail fetch`
and `uv run fundtrail ingest`.

Which rule replaces which is recorded in `src/fundtrail/relations.yaml`. After editing it, run
`uv run fundtrail relations apply`. Only entries marked `checked: true` count.

## Your data

Everything FundTrail writes is in `~/Library/Application Support/FundTrail`: the database, the
downloaded circulars, the search model, its Python environment and the log. The model key is in
your Keychain. Your statement is read when you analyse it and never stored. Uninstalling leaves the
data folder; delete it to remove everything. Set `FUNDTRAIL_HOME` to use another folder.

Name, PAN, email, address and folio numbers are dropped as the statement is read. For fees and
tax, FundTrail asks mfapi.in for prices by scheme code, so that site can see which funds were
looked up. `ask` sends your question and the retrieved clauses to your model provider.

## Limits

- Replacement history is only as complete as `src/fundtrail/relations.yaml`.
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

Building the app needs the Swift toolchain (Command Line Tools is enough).

```bash
uv run pytest
uv run pytest -m "not integration and not model"           # no network, no model
./mac/test.sh                                              # Mac app tests
uv run fundtrail evaluate --set own                        # or --set dataset
./mac/build-app.sh                                         # builds mac/FundTrail.app
scripts/build-release.sh                                   # builds dist/FundTrail.zip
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
