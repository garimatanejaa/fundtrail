"""`fundtrail xray`: reads a statement, prints the report, stores nothing."""
from pathlib import Path

import httpx
from casparser.exceptions import IncorrectPasswordError

from fundtrail.portfolio.application.xray import Report, xray
from fundtrail.portfolio.infrastructure.cas import read_statement
from fundtrail.portfolio.infrastructure.navs import nav_history, scheme_names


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


def run(path: Path, password: str, fees: bool) -> None:
    if not path.is_file():
        raise SystemExit(f"no file at {path}")
    try:
        holdings, doubtful = read_statement(path, password)
    except IncorrectPasswordError:
        raise SystemExit("wrong password for this statement") from None
    except ValueError as error:
        raise SystemExit(str(error)) from None
    except Exception as error:  # parser errors can quote statement text, so only name the type
        raise SystemExit(f"could not read this as a CAMS or KFintech statement"
                         f" ({type(error).__name__})") from None
    if not holdings:
        raise SystemExit("no mutual fund schemes found in this statement")
    if doubtful:
        print(f"WARNING: {doubtful} rows may be misread; check the figures against the statement.")

    report = None
    if fees:
        try:
            report = xray(holdings, scheme_names(), nav_history)
        except (httpx.HTTPError, KeyError, ValueError):
            print("fees not compared: could not get fund prices from mfapi.in")
    show(report or xray(holdings, None, None))
