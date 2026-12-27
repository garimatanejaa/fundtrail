"""Statement, overlap and research endpoints. Uploaded files are used and then forgotten."""
import base64
import binascii
import io
import tempfile
from dataclasses import asdict
from datetime import date
from itertools import combinations
from pathlib import Path
from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, model_validator

from fundtrail.portfolio.command import analyse, load
from fundtrail.portfolio.domain import tax
from fundtrail.portfolio.domain.overlap import overlap
from fundtrail.portfolio.infrastructure.cas import read_statement
from fundtrail.portfolio.infrastructure.disclosure import read_portfolio
from fundtrail.portfolio.infrastructure.navs import scheme_info, scheme_names
from fundtrail.research.application.research import METRICS
from fundtrail.research.command import amfi_schemes, fund_prices, one, ranking

router = APIRouter()
MAX_BASE64 = 14_000_000  # about 10 MB of file


class Statement(BaseModel):
    statement: str = Field(max_length=MAX_BASE64)
    password: str = Field(max_length=100)
    offline: bool = False
    slab: float | None = Field(None, ge=0, le=45)
    equity: list[str] = []
    debt: list[str] = []


class Upload(BaseModel):
    name: str = Field(max_length=200)
    data: str = Field(max_length=MAX_BASE64)
    sheet: str | None = None


class Portfolios(BaseModel):
    files: list[Upload] = Field(min_length=2, max_length=6)


class One(BaseModel):
    kind: Literal["fund", "stock"]
    query: str = Field(min_length=1, max_length=200)
    years: int = Field(3, ge=1, le=10)


class Ranking(BaseModel):
    by: Literal[tuple(METRICS)] = "cagr"
    years: int = Field(3, ge=1, le=10)
    top: int = Field(10, ge=1, le=50)
    category: str | None = Field(None, max_length=100)
    index: str | None = Field(None, max_length=60)
    tickers: list[str] | None = Field(None, max_length=50)

    @model_validator(mode="after")
    def one_source(self):
        if sum(map(bool, (self.category, self.index, self.tickers))) != 1:
            raise ValueError("give exactly one of category, index or tickers")
        return self


def _decoded(data: str) -> bytes:
    try:
        return base64.b64decode(data, validate=True)
    except binascii.Error:
        raise HTTPException(400, "the file did not arrive intact") from None


def _plainly(action):
    try:
        return action()
    except ValueError as error:
        raise HTTPException(400, str(error)) from None
    except (httpx.HTTPError, OSError, KeyError):
        raise HTTPException(502, "could not fetch the data; try again") from None


@router.post("/xray")
def xray_statement(body: Statement):
    data = io.BytesIO(_decoded(body.statement))
    holdings, doubtful = _plainly(lambda: load(data, body.password, read=read_statement))
    report, estimate, messages = analyse(holdings, body.offline, set(body.equity), set(body.debt),
                                         names=scheme_names, info=scheme_info)
    warnings = [f"{doubtful} rows may be misread; check against the statement"] if doubtful else []
    result = None
    if estimate:
        total, loss = tax.total_tax(estimate.gains, body.slab)
        result = {"gains": asdict(estimate.gains), "total": total, "loss_left_over": loss,
                  "notes": estimate.notes, "slab_missing": estimate.gains.slab > 0 and body.slab is None,
                  "rates_outdated": date.today() > tax.RULES_VALID_UNTIL}
    return {**asdict(report), "warnings": warnings + messages, "tax": result}


@router.post("/overlap")
def overlap_files(body: Portfolios):
    names: dict[str, str] = {}
    funds = []
    with tempfile.TemporaryDirectory() as folder:
        for position, upload in enumerate(body.files):
            # Only the last part of the name is used, so it cannot point elsewhere.
            given = Path(upload.name).name
            path = Path(folder) / f"{position}{Path(given).suffix.lower()}"
            path.write_bytes(_decoded(upload.data))
            try:
                held = read_portfolio(path, upload.sheet, names)
            except ValueError as error:
                raise HTTPException(400, str(error).replace(path.name, given)) from None
            except Exception:
                raise HTTPException(400, f"could not read {given}") from None
            funds.append((upload.sheet or Path(given).stem, held))
    pairs = []
    for (first, a), (second, b) in combinations(funds, 2):
        total, common = overlap(a, b)
        pairs.append({"first": first, "second": second, "total": total,
                      "common": [{"name": names.get(isin, isin), "weight": weight}
                                 for isin, weight in common[:25]]})
    return {"pairs": pairs}


@router.post("/research/one")
def research_one(body: One, request: Request):
    title, figures, source = _plainly(lambda: one(
        body.kind, body.query, body.years, request.app.state.cache,
        schemes=amfi_schemes, prices=fund_prices))
    if isinstance(figures, str):
        return {"title": title, "source": source, "figures": None, "reason": figures}
    return {"title": title, "source": source, "figures": asdict(figures), "reason": None}


@router.post("/research/rank")
def research_rank(body: Ranking, request: Request):
    ranked, skipped, total, source = _plainly(lambda: ranking(
        request.app.state.cache, body.by, body.years, body.category, body.index, body.tickers,
        schemes=amfi_schemes, prices=fund_prices))
    return {"rows": [{"name": name, **asdict(figures)} for name, figures in ranked[:body.top]],
            "skipped": [{"name": name, "reason": reason} for name, reason in skipped],
            "total": total, "source": source}
