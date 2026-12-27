# FundTrail

A research assistant for Indian mutual funds and stocks. The first part, here, searches
SEBI mutual fund circulars clause by clause and returns rules in force on a given date.
Replacement history is only as complete as `data/relations.yaml`; other results say
"history not checked".

Research only, not financial advice.

## Run

Needs uv and Docker.

```bash
docker compose up -d db
uv sync
uv run fundtrail ingest        # downloads the dataset and the embedding model on first run
uv run fundtrail search "maximum NFO period for an open ended scheme" --as-of 2021-06-01
uv run fundtrail relations apply    # after editing data/relations.yaml
uv run fundtrail ask "How long can an NFO stay open?"    # needs a model, see below
uv run fundtrail evaluate --set dataset   # or --set own (evals/golden.yaml)
```

Add a newer circular from a PDF:

```bash
uv run fundtrail add circular.pdf --number N --title T --issued-on YYYY-MM-DD
```

Or list SEBI circular page URLs in `data/urls.txt`, then `uv run fundtrail fetch` and `uv run fundtrail ingest`.

Tests: `uv run pytest` (needs the database). `uv run pytest -m "not integration and not model"` needs neither.

## Data

[SEBI Circulars Dataset](https://huggingface.co/datasets/opnsrcntrbtrian/sebi-circulars), listed as CC BY 4.0,
pinned to one revision. Its accuracy is unverified. Circular text originates from sebi.gov.in.

## Baseline: plain vector search

Measured 2026-12-27 on 99 circulars (18,612 clauses).

| Question set | Questions | hit@10 | MRR | Superseded clause ranked first |
|---|---|---|---|---|
| Dataset, circular level, mixed label quality | 51 | 0.80 | 0.49 | 0.00 |
| Own, clause level | 30 | 0.67 | 0.37 | 0.17 |

The last column counts only circulars a question explicitly marks as not to be cited, which few
dataset questions do. It does not show how often search returns an old rule.

## Web page

In two terminals:

```bash
uv run fundtrail serve
uv run streamlit run src/fundtrail/web/app.py --server.address localhost
```

Open http://localhost:8501. Search needs no model key; the Ask button does. It runs on your
machine only: there is no login or rate limit, so do not expose it to the internet.

## Statement X-ray

```bash
uv run fundtrail xray path/to/statement.pdf --slab 30   # --offline skips fees and tax
uv run fundtrail overlap fund-a.xlsx fund-b.xlsx
```

Needs a detailed CAMS or KFintech consolidated account statement, from your first investment.
It prints each fund's value and yearly return, and what the Direct plan would be worth for the
same money. The statement is read on your machine and nothing is stored; name, PAN, email, address
and folio numbers are dropped. For fees and tax it asks mfapi.in for prices and categories by
scheme code, so that site can see which funds were looked up. Keep statements out of this repository.

**Tax** is an estimate of selling everything today: oldest units first, rates checked on
2026-12-27 for tax year 2026-27, for a resident individual. It leaves out surcharge, exit load and
any other capital gains you have. Funds whose tax class depends on their holdings are left out
unless you pass `--equity ISIN` or `--debt ISIN`.

**Overlap** takes the monthly portfolio files fund houses publish (`.xlsx` with "ISIN" and
"% to net assets" columns, or `.csv`). For a workbook with many funds, add `:sheet name`.

## Fund and stock research

```bash
uv run fundtrail research fund "parag parikh flexi direct growth"
uv run fundtrail research stock RELIANCE --years 5
uv run fundtrail research rank --category "flexi cap" --by risk
uv run fundtrail research rank --index "nifty 50" --by drawdown
```

Return, yearly return, volatility, worst fall and one-year rolling returns, computed in code from
AMFI and mfapi.in (funds) and Yahoo Finance adjusted prices (stocks). Downloads are kept in
Postgres for 12 to 24 hours. Past figures only, no advice. The usage terms of these sources have
not been checked; keep it to personal use until they are.

## Mac app

```bash
uv run fundtrail serve      # keep running
./mac/build-app.sh          # once, then open mac/FundTrail.app
```

Rules search and ask, statement X-ray, fund overlap and research in one window. It talks only to
the API on your Mac and holds no key. Needs macOS 14 and the Swift toolchain (Command Line Tools
is enough). Tests: `./mac/test.sh`. The app is signed for local use only, not for sharing.

## Asking questions

`ask` sends your question and the retrieved clauses to a model. Set one up in a `.env` file.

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

## Date-aware search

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
