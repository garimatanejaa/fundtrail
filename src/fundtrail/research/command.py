"""`fundtrail research`: figures for one fund or stock, or a ranking of many."""
from datetime import date

import httpx

from fundtrail.research.application.research import (
    assess, category_funds, find_fund, rank,
)
from fundtrail.research.domain.metrics import Metrics
from fundtrail.research.infrastructure.sources import (
    Scheme, fetch_amfi, fetch_index, fetch_navs, fetch_stock, parse_amfi, ticker_symbol,
)

PRICE_HOURS, LIST_HOURS = 12, 24


def amfi_schemes(cache) -> list[Scheme]:
    return parse_amfi(cache.get("amfi", LIST_HOURS, fetch_amfi))


def _dated(raw: dict[str, float]) -> dict[date, float]:
    return {date.fromisoformat(d): p for d, p in raw.items()}


def fund_prices(cache, code: str) -> dict[date, float]:
    return _dated(cache.get(f"nav:{code}", PRICE_HOURS, lambda: fetch_navs(code)))


def _stock(cache, symbol: str) -> dict:
    return cache.get(f"stock:{symbol}", PRICE_HOURS, lambda: fetch_stock(symbol))


def _percent(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1%}"


def _plainly(action):
    try:
        return action()
    except ValueError as error:
        raise SystemExit(str(error)) from None
    except (httpx.HTTPError, OSError, KeyError) as error:
        raise SystemExit(f"could not fetch the data ({type(error).__name__}); try again") from None


def one(kind: str, query: str, years: int, cache, schemes=None, prices=None):
    """Title, figures (or why there are none) and the source for a fund or stock."""
    if kind == "fund":
        scheme = find_fund((schemes or amfi_schemes)(cache), query)
        title = f"{scheme.name} - {scheme.plan} - {scheme.option}  ({scheme.category})"
        history = (prices or fund_prices)(cache, scheme.code)
        source = "mfapi.in (AMFI NAVs)"
    else:
        symbol = ticker_symbol(query)
        stock = _stock(cache, symbol)
        title, history = f"{stock['name']}  ({symbol})", _dated(stock["prices"])
        source = "Yahoo Finance, adjusted"
    return title, assess(history, years, date.today()), source


def ranking(cache, metric: str, years: int, category: str | None = None, index: str | None = None,
            tickers: list[str] | None = None, schemes=None, prices=None):
    """Ranked (name, figures), skipped (name, reason), how many were tried, and the source."""
    if category:
        funds = category_funds((schemes or amfi_schemes)(cache), category, date.today())
        candidates = [(s.name, s.code) for s in funds]
        load = lambda code: (prices or fund_prices)(cache, code)  # noqa: E731
        source = "mfapi.in (AMFI NAVs), Direct Growth funds"
    else:
        symbols = tickers or cache.get(f"index:{index.lower()}", LIST_HOURS,
                                       lambda: fetch_index(index))
        candidates = [(s.upper(), ticker_symbol(s)) for s in symbols]
        load = lambda symbol: _dated(_stock(cache, symbol)["prices"])  # noqa: E731
        source = "Yahoo Finance, adjusted"
    ranked, skipped = rank(candidates, load, metric, years, date.today())
    return ranked, skipped, len(candidates), source


def show_one(kind: str, query: str, years: int, cache) -> None:
    title, figures, source = _plainly(lambda: one(kind, query, years, cache))
    print(title)
    if isinstance(figures, str):
        print(f"  {figures}")
    else:
        print(f"  {figures.start} to {figures.end}")
        print(f"  return {_percent(figures.total_return)}   a year (CAGR) {_percent(figures.cagr)}")
        print(f"  volatility {_percent(figures.volatility)}   worst fall {_percent(figures.max_drawdown)}")
        print(f"  one-year periods: middle {_percent(figures.rolling_median)}, worst"
              f" {_percent(figures.rolling_worst)}, {_percent(figures.rolling_positive)} positive")
    print(f"Source: {source}. Past figures, not advice.")


def _row(figures: Metrics) -> str:
    return (f"CAGR {_percent(figures.cagr):>7}  volatility {_percent(figures.volatility):>6}"
            f"  worst fall {_percent(figures.max_drawdown):>7}"
            f"  middle 1y {_percent(figures.rolling_median):>7}")


def show_ranking(cache, metric: str, years: int, top: int, category: str | None = None,
                 index: str | None = None, tickers: list[str] | None = None) -> None:
    ranked, skipped, total, source = _plainly(
        lambda: ranking(cache, metric, years, category, index, tickers))
    print(f"Ranked by {metric} over {years} years ({len(ranked)} of {total})")
    for position, (name, figures) in enumerate(ranked[:top], start=1):
        print(f"{position:2}. {name[:48]:48}  {_row(figures)}")
    for name, reason in skipped:
        print(f"skipped {name}: {reason}")
    print(f"Source: {source}. Past figures, not advice.")
