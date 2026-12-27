"""`fundtrail xray` and `fundtrail overlap`: print a report, store nothing."""
from datetime import date
from functools import cache
from itertools import combinations
from pathlib import Path

import httpx
from casparser.exceptions import IncorrectPasswordError

from fundtrail.portfolio.application.tax import Estimate, estimate_tax
from fundtrail.portfolio.application.xray import Report, xray
from fundtrail.portfolio.domain import tax
from fundtrail.portfolio.domain.overlap import overlap
from fundtrail.portfolio.infrastructure.cas import read_statement
from fundtrail.portfolio.infrastructure.disclosure import read_portfolio
from fundtrail.portfolio.infrastructure.navs import scheme_info, scheme_names


def _percent(rate: float | None) -> str:
    return "n/a" if rate is None else f"{rate:.1%}"


def show(report: Report) -> None:
    for fund in report.funds:
        print(f"{fund.scheme}\n  value {fund.value:,.0f}   return a year {_percent(fund.xirr)}")
        if fund.fee_drag is not None:
            print(f"  Direct plan would be worth {fund.fee_drag:+,.0f}")
        if fund.note:
            print(f"  {fund.note}")
    print(f"\ntotal value {report.value:,.0f}   return a year (XIRR) {_percent(report.xirr)}")
    if report.fee_drag is not None:
        print(f"Direct plans would be worth {report.fee_drag:+,.0f} across the compared funds")
    print("Funds with incomplete history count in the value but not in the return."
          " Returns over less than a year can mislead. Facts only, not advice.")


def show_tax(estimate: Estimate, slab: float | None, today: date) -> None:
    gains = estimate.gains
    total, loss = tax.total_tax(gains, slab)
    print("\nIf everything that can be sold were sold today (estimate):")
    for label, amount in (("equity, held over a year", gains.equity_long),
                          ("equity, a year or less", gains.equity_short),
                          ("other, long term", gains.other_long),
                          ("taxed at your slab rate", gains.slab)):
        if round(amount):
            print(f"  gain, {label}: {amount:,.0f}")
    print(f"  tax about {total:,.0f}" + (f"   loss left over {loss:,.0f}" if round(loss) else ""))
    if gains.slab > 0 and slab is None:
        print("  the slab-rate gain is NOT in that tax figure; add --slab 30 (your rate)")
    for note in estimate.notes:
        print(f"  {note}")
    print("  Assumes a resident individual with no other capital gains this year. Leaves out"
          " surcharge and exit load. Includes 4% cess.")
    if today > tax.RULES_VALID_UNTIL:
        print(f"  WARNING: rates were checked only up to {tax.RULES_VALID_UNTIL}.")


def run_overlap(files: list[str]) -> None:
    if len(files) < 2:
        raise SystemExit("give at least two portfolio files")
    names: dict[str, str] = {}
    funds = []
    for given in files:
        path, sheet = Path(given), None
        if not path.is_file() and ":" in given:
            head, sheet = given.rsplit(":", 1)
            path = Path(head)
        if not path.is_file():
            raise SystemExit(f"no file at {path}")
        try:
            funds.append((sheet or path.stem, read_portfolio(path, sheet, names)))
        except ValueError as error:
            raise SystemExit(str(error)) from None
    for (first, a), (second, b) in combinations(funds, 2):
        total, common = overlap(a, b)
        print(f"\n{first}\n{second}\n  overlap {total:.1f}% ({len(common)} holdings in common)")
        for isin, weight in common[:10]:
            print(f"    {weight:5.1f}%  {names.get(isin, isin)}")
    print("\nOverlap is the weight two funds share, holding by holding, on the files' own dates.")


def load(source, password: str, read=None) -> tuple[list, int]:
    """Holdings and doubtful row count; a ValueError message is safe to show."""
    try:
        holdings, doubtful = (read or read_statement)(source, password)
    except IncorrectPasswordError:
        raise ValueError("wrong password for this statement") from None
    except ValueError as error:
        raise ValueError(str(error)) from None
    except Exception as error:  # parser errors can quote statement text, so only name the type
        raise ValueError("could not read this as a CAMS or KFintech statement"
                         f" ({type(error).__name__})") from None
    if not holdings:
        raise ValueError("no mutual fund schemes found in this statement")
    return holdings, doubtful


def analyse(holdings, offline: bool, equity: set[str] = frozenset(), debt: set[str] = frozenset(),
            names=None, info=None) -> tuple[Report, Estimate | None, list[str]]:
    """The report, the tax estimate when prices allow one, and what was skipped."""
    if offline:
        return (xray(holdings, None, None), None,
                ["offline: fee comparison and tax estimate need prices from mfapi.in"])
    info_for = cache(info or scheme_info)
    messages, estimate = [], None
    try:
        report = xray(holdings, (names or scheme_names)(), lambda code: info_for(code)[1])
    except (httpx.HTTPError, KeyError, ValueError):
        messages.append("fees not compared: could not get fund prices from mfapi.in")
        report = xray(holdings, None, None)
    try:
        estimate = estimate_tax(holdings, info_for, date.today(), equity, debt)
    except (httpx.HTTPError, KeyError, ValueError):
        messages.append("tax not estimated: could not get fund details from mfapi.in")
    return report, estimate, messages


def run(path: Path, password: str, offline: bool, slab: float | None = None,
        equity: set[str] = frozenset(), debt: set[str] = frozenset()) -> None:
    if not path.is_file():
        raise SystemExit(f"no file at {path}")
    try:
        holdings, doubtful = load(path, password)
    except ValueError as error:
        raise SystemExit(str(error)) from None
    if doubtful:
        print(f"WARNING: {doubtful} rows may be misread; check the figures against the statement.")
    report, estimate, messages = analyse(holdings, offline, equity, debt)
    show(report)
    for message in messages:
        print(f"\n{message}")
    if estimate:
        show_tax(estimate, slab, date.today())
