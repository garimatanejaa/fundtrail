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


def _fund_prices(cache, code: str) -> dict[date, float]:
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


def show_one(kind: str, query: str, years: int, cache) -> None:
    def work():
        if kind == "fund":
            scheme = find_fund(amfi_schemes(cache), query)
            title = f"{scheme.name} - {scheme.plan} - {scheme.option}  ({scheme.category})"
            return title, _fund_prices(cache, scheme.code), "mfapi.in (AMFI NAVs)"
        symbol = ticker_symbol(query)
        stock = _stock(cache, symbol)
        return f"{stock['name']}  ({symbol})", _dated(stock["prices"]), "Yahoo Finance, adjusted"

    title, prices, source = _plainly(work)
    print(title)
    figures = assess(prices, years, date.today())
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
    def work():
        if category:
            funds = category_funds(amfi_schemes(cache), category, date.today())
            return ([(s.name, s.code) for s in funds], lambda code: _fund_prices(cache, code),
                    "mfapi.in (AMFI NAVs), Direct Growth funds")
        symbols = tickers or cache.get(f"index:{index.lower()}", LIST_HOURS,
                                       lambda: fetch_index(index))
        pairs = [(s.upper(), ticker_symbol(s)) for s in symbols]
        return (pairs, lambda symbol: _dated(_stock(cache, symbol)["prices"]),
                "Yahoo Finance, adjusted")

    candidates, load, source = _plainly(work)
    ranked, skipped = rank(candidates, load, metric, years, date.today())
    print(f"Ranked by {metric} over {years} years ({len(ranked)} of {len(candidates)})")
    for position, (name, figures) in enumerate(ranked[:top], start=1):
        print(f"{position:2}. {name[:48]:48}  {_row(figures)}")
    for name, reason in skipped:
        print(f"skipped {name}: {reason}")
    print(f"Source: {source}. Past figures, not advice.")
