from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta

from fundtrail.research.domain.metrics import Metrics, measure
from fundtrail.research.infrastructure.sources import Scheme

STALE_AFTER = timedelta(days=10)
# metric name: (value to sort on, whether bigger is better)
METRICS = {
    "cagr": (lambda m: m.cagr, True),
    "return": (lambda m: m.total_return, True),
    "volatility": (lambda m: m.volatility, False),
    "drawdown": (lambda m: m.max_drawdown, True),  # -10% beats -30%
    "risk": (lambda m: m.return_per_risk, True),
    "consistency": (lambda m: m.rolling_median, True),
}


def _label(scheme: Scheme) -> str:
    return f"{scheme.name} - {scheme.plan} - {scheme.option}"


def _live(scheme: Scheme, today: date) -> bool:
    try:
        return today - datetime.strptime(scheme.nav_date, "%d-%b-%Y").date() <= STALE_AFTER
    except ValueError:
        return False


def category_funds(schemes: list[Scheme], wanted: str, today: date) -> list[Scheme]:
    """Direct Growth funds of one category that still publish a price."""
    name = wanted.strip().lower().removesuffix(" fund")
    matching = [s for s in schemes if s.category.lower() == name]
    if not matching:
        known = ", ".join(sorted({s.category for s in schemes if s.category}))
        raise ValueError(f"no category called {wanted!r}. Categories: {known}")
    return [s for s in matching
            if s.plan.lower().startswith("direct") and s.option.lower().startswith("growth")
            and _live(s, today)]


def find_fund(schemes: list[Scheme], query: str) -> Scheme:
    if query.strip().isdigit():
        found = [s for s in schemes if s.code == query.strip()]
    else:
        words = query.lower().split()
        found = [s for s in schemes if all(w in _label(s).lower() for w in words)]
    if not found:
        raise ValueError(f"no fund matches {query!r}")
    if len(found) > 1:
        options = "\n".join(f"  {s.code}  {_label(s)}" for s in found[:15])
        raise ValueError(f"{len(found)} funds match; give a code:\n{options}")
    return found[0]


def assess(prices: dict[date, float], years: int, today: date) -> Metrics | str:
    """The figures, or why there are none."""
    if prices and today - max(prices) > STALE_AFTER:
        return f"prices stopped on {max(prices)}"
    return measure(prices, years) or "not enough history"


def rank(candidates: list[tuple[str, str]], load: Callable[[str], dict[date, float]], metric: str,
         years: int, today: date) -> tuple[list[tuple[str, Metrics]], list[tuple[str, str]]]:
    value, bigger_first = METRICS[metric]

    def one(candidate):
        name, key = candidate
        try:
            return name, assess(load(key), years, today)
        except Exception as error:
            return name, str(error) if isinstance(error, ValueError) else "could not be fetched"

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(one, candidates))
    ranked = [(n, r) for n, r in results if isinstance(r, Metrics) and value(r) is not None]
    ranked.sort(key=lambda item: value(item[1]), reverse=bigger_first)
    done = {n for n, _ in ranked}
    skipped = [(n, r if isinstance(r, str) else f"no {metric} figure")
               for n, r in results if n not in done]
    return ranked, skipped
