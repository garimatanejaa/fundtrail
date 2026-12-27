from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from fundtrail.portfolio.domain.fees import direct_plan, direct_value, is_direct
from fundtrail.portfolio.domain.holding import Holding, cash_flows, unusable_reason
from fundtrail.portfolio.domain.returns import xirr


@dataclass(frozen=True)
class Fund:
    scheme: str
    value: float
    xirr: float | None = None
    fee_drag: float | None = None
    note: str = ""


@dataclass(frozen=True)
class Report:
    funds: list[Fund]
    value: float
    xirr: float | None  # over funds with a complete history
    fee_drag: float | None  # over funds that could be compared


def _fee_drag(holding: Holding, names, navs_for) -> tuple[float | None, str]:
    name = names.get(holding.amfi, holding.scheme)
    if is_direct(name):
        return None, "already Direct"
    if any(t.kind.startswith("DIVIDEND") for t in holding.txns):
        return None, "fees not compared: dividend plan"
    code = direct_plan(holding.amfi, names)
    if code is None:
        return None, "fees not compared: no single matching Direct plan"
    worth = direct_value(holding, navs_for(code))
    if worth is None:
        return None, "fees not compared: no Direct plan price for some dates"
    return worth - holding.value, ""


def xray(holdings: list[Holding], names: dict[str, str] | None,
         navs_for: Callable[[str], dict[date, float]] | None) -> Report:
    """Without names and prices, returns are still computed and fees are skipped."""
    funds, flows = [], []
    for holding in holdings:
        reason = unusable_reason(holding)
        if reason:
            funds.append(Fund(holding.scheme, holding.value, note=reason))
            continue
        own = cash_flows(holding)
        flows += own
        drag, note = _fee_drag(holding, names, navs_for) if names else (None, "")
        funds.append(Fund(holding.scheme, holding.value, xirr(own), drag, note))
    drags = [f.fee_drag for f in funds if f.fee_drag is not None]
    return Report(funds, sum(h.value for h in holdings), xirr(flows), sum(drags) if drags else None)
