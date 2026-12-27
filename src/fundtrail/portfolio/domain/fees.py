"""What the same money would be worth in the Direct plan."""
import re
from datetime import date, timedelta

from fundtrail.portfolio.domain.holding import TRADES, Holding

MAX_GAP = timedelta(days=7)


def is_direct(name: str) -> bool:
    return "direct" in re.findall(r"[a-z]+", name.lower())


def _words(name: str) -> frozenset[str]:
    return frozenset(re.findall(r"[a-z0-9]+", name.lower())) - {"direct", "regular", "plan", "option"}


def direct_plan(code: str, names: dict[str, str]) -> str | None:
    """The one Direct scheme whose name otherwise matches; None when unsure."""
    if code not in names:
        return None
    wanted = _words(names[code])
    found = [c for c, n in names.items() if is_direct(n) and _words(n) == wanted]
    return found[0] if len(found) == 1 else None


def nav_on(navs: dict[date, float], day: date) -> float | None:
    for back in range(MAX_GAP.days + 1):
        if nav := navs.get(day - timedelta(days=back)):
            return nav
    return None


def direct_value(holding: Holding, navs: dict[date, float]) -> float | None:
    """Value today had each rupee bought or sold Direct units on the same day."""
    units = 0.0
    for t in holding.txns:
        if t.kind in TRADES and t.amount:
            nav = nav_on(navs, t.day)
            if nav is None:
                return None
            units += t.amount / nav
    last = nav_on(navs, holding.value_date)
    return None if last is None else max(units, 0.0) * last
