# FundTrail

A research assistant for Indian mutual funds and stocks. The first part, here, searches
SEBI mutual fund circulars clause by clause. Answering "as of a date" comes next: today the search
ignores the date and can return superseded rules.

Research only, not financial advice.

## Run

Needs uv and Docker.

```bash
docker compose up -d db
uv sync
uv run fundtrail ingest        # downloads the dataset and the embedding model on first run
uv run fundtrail search "maximum NFO period for an open ended scheme"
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
