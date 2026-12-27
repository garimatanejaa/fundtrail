"""Reads a CAMS or KFintech statement. Personal details stop here."""
import re
from datetime import date
from pathlib import Path
from typing import IO

import casparser

from fundtrail.portfolio.domain.holding import Holding, Txn

ADVISOR = re.compile(r"\s*\((?:Advisor|Non-?Demat)[^)]*\)", re.I)


def _day(value) -> date:
    return value if isinstance(value, date) else date.fromisoformat(value)


def _number(value) -> float | None:
    return None if value is None else float(value)


def holdings_from(data) -> list[Holding]:
    if data.cas_type != "DETAILED":
        raise ValueError("this is a summary statement; request the detailed one with transactions")
    return [
        Holding(
            scheme=ADVISOR.sub("", s.scheme).strip(), isin=s.isin or "", amfi=s.amfi or "",
            open_units=float(s.open), close_units=float(s.close),
            value=float(s.valuation.value), value_date=_day(s.valuation.date),
            txns=[Txn(_day(t.date), str(getattr(t.type, "value", t.type)), _number(t.amount),
                      _number(t.units)) for t in s.transactions],
        )
        for folio in data.folios for s in folio.schemes
    ]


def read_statement(source: Path | IO[bytes], password: str) -> tuple[list[Holding], int]:
    """Holdings and the number of rows the parser warned about."""
    if isinstance(source, Path):
        source = str(source)
    data = casparser.read_cas_pdf(source, password)
    return holdings_from(data), len(data.parse_warnings)
