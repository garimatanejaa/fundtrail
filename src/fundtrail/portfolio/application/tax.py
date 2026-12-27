from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from fundtrail.portfolio.domain import tax
from fundtrail.portfolio.domain.fees import nav_on
from fundtrail.portfolio.domain.holding import Holding

ELSS_LOCK_MONTHS = 36


@dataclass
class Estimate:
    gains: tax.Gains = field(default_factory=tax.Gains)
    notes: list[str] = field(default_factory=list)


def estimate_tax(holdings: list[Holding], info_for: Callable[[str], tuple[str, dict]], today: date,
                 equity: set[str] = frozenset(), debt: set[str] = frozenset()) -> Estimate:
    """Gains if every unit that may be sold were sold at its statement value."""
    result = Estimate()
    for holding in holdings:
        if holding.close_units <= tax.UNIT_TOLERANCE:
            continue
        held = tax.lots(holding)
        if isinstance(held, str):
            result.notes.append(f"{holding.scheme}: left out, {held}")
            continue
        category, navs = info_for(holding.amfi)
        kind = ("equity" if holding.isin in equity else "debt" if holding.isin in debt
                else tax.tax_class(category, holding.scheme))
        if kind is None:
            result.notes.append(
                f"{holding.scheme}: left out, its tax class depends on what it holds. If you know,"
                f" add --equity {holding.isin} or --debt {holding.isin}")
            continue
        price = holding.value / holding.close_units
        locked = 0
        for lot in held:
            if "elss" in category.lower() and not tax.more_than_months(lot.day, today, ELSS_LOCK_MONTHS):
                locked += 1
                continue
            _add(result, holding, kind, lot, lot.units * price, navs, today)
        if locked:
            result.notes.append(f"{holding.scheme}: {locked} purchases still locked for 3 years,"
                                " left out")
    return result


def _add(result: Estimate, holding: Holding, kind: str, lot: tax.Lot, proceeds: float,
         navs: dict, today: date) -> None:
    gains, cost = result.gains, lot.cost
    if kind == "equity":
        if not tax.more_than_months(lot.day, today, 12):
            gains.equity_short += proceeds - cost
            return
        if lot.day < tax.GRANDFATHER_BEFORE:
            then = nav_on(navs, tax.GRANDFATHER_NAV_DAY)
            if then:
                cost = max(cost, min(then * lot.units, proceeds))
            else:
                note = f"{holding.scheme}: no January 2018 price, actual cost used"
                if note not in result.notes:
                    result.notes.append(note)
        gains.equity_long += proceeds - cost
    elif lot.day >= tax.SPECIFIED_FROM or not tax.more_than_months(lot.day, today, 24):
        gains.slab += proceeds - cost
    else:
        gains.other_long += proceeds - cost
