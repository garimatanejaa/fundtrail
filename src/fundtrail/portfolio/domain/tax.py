"""Capital gains if sold today, for a resident individual.

Rates checked on 2026-12-27 against the HSBC Mutual Fund "Tax Reckoner 2026-27" (Income Tax Act,
2025 as amended by Finance Act 2026). They need rechecking for later tax years.
"""
import re
from dataclasses import dataclass
from datetime import date

from fundtrail.portfolio.domain.holding import TRADES, Holding

RULES_VALID_UNTIL = date(2027, 3, 31)
EQUITY_SHORT, LONG, CESS = 0.20, 0.125, 1.04
EQUITY_EXEMPTION = 125_000
SPECIFIED_FROM = date(2023, 4, 1)  # debt units bought from here on are taxed at slab rates
GRANDFATHER_BEFORE, GRANDFATHER_NAV_DAY = date(2018, 2, 1), date(2018, 1, 31)
UNIT_TOLERANCE = 0.01
NEW_UNITS = TRADES | {"DIVIDEND_REINVEST", "BONUS"}
NOT_TRACEABLE = {"SWITCH_IN_MERGER", "SWITCH_OUT_MERGER"}
FOREIGN = re.compile(r"\b(global|international|overseas|us|u\.s\.|nasdaq|world|asia|china|japan|"
                     r"europe|emerging)\b", re.I)


@dataclass(frozen=True)
class Lot:
    day: date
    units: float
    cost: float


@dataclass
class Gains:
    equity_short: float = 0.0
    equity_long: float = 0.0
    other_long: float = 0.0
    slab: float = 0.0  # short-term, taxed at the person's own rate


def lots(holding: Holding) -> list[Lot] | str:
    """Units still held, oldest sold first; or why the cost cannot be worked out."""
    if abs(holding.open_units) > UNIT_TOLERANCE:
        return "units were held before the statement starts, so their cost is unknown"
    held: list[Lot] = []
    duty: dict[date, float] = {}
    for t in holding.txns:
        if t.kind == "STAMP_DUTY_TAX" and t.amount:
            duty[t.day] = duty.get(t.day, 0.0) + abs(t.amount)
    for t in holding.txns:
        if not t.units:
            continue
        if t.kind in NOT_TRACEABLE or t.kind not in NEW_UNITS:
            return f"has a {t.kind} transaction, so the original cost is not in the statement"
        if t.units > 0:
            cost = 0.0 if t.kind == "BONUS" else abs(t.amount or 0.0) + duty.pop(t.day, 0.0)
            held.append(Lot(t.day, t.units, cost))
            continue
        selling = -t.units
        newest_first = t.kind == "REVERSAL"
        while selling > UNIT_TOLERANCE and held:
            position = len(held) - 1 if newest_first else 0
            lot = held[position]
            sold = min(lot.units, selling)
            selling -= sold
            if lot.units - sold <= UNIT_TOLERANCE:
                del held[position]
            else:
                kept = lot.units - sold
                held[position] = Lot(lot.day, kept, lot.cost * kept / lot.units)
    if abs(sum(l.units for l in held) - holding.close_units) > UNIT_TOLERANCE:
        return "transactions do not add up to the units held"
    return held


def tax_class(category: str, name: str) -> str | None:
    """"equity", "debt", or None when the category does not settle it."""
    words = category.lower()
    if re.match(r"(income/)?debt|index funds - debt", words):
        return "debt"
    equity = re.match(r"equity scheme|index funds - equity", words) or (
        words.startswith("hybrid scheme")
        and re.search(r"aggressive|arbitrage|equity savings", words)
    )
    # A fund holding mostly foreign shares is not equity oriented for tax.
    return "equity" if equity and not FOREIGN.search(name) else None


def more_than_months(bought: date, sold: date, months: int) -> bool:
    years, month = divmod(bought.month - 1 + months, 12)
    try:
        boundary = bought.replace(year=bought.year + years, month=month + 1)
    except ValueError:  # 29 February and the like
        boundary = date(bought.year + years, month + 1, 28)
    return sold > boundary


def total_tax(gains: Gains, slab_rate: float | None) -> tuple[float, float]:
    """Tax including cess, and the loss left over. Slab gains are left out without a rate."""
    short = {"slab": gains.slab, "equity_short": gains.equity_short}
    long = {"other_long": gains.other_long, "equity_long": gains.equity_long}

    def set_off(losses: dict, against: dict) -> None:
        for key, value in losses.items():
            for other in against:
                if value < 0 < against[other] and other != key:
                    used = min(-value, against[other])
                    against[other] -= used
                    value += used
            losses[key] = value

    set_off(short, short)
    set_off(short, long)  # a short-term loss may reduce long-term gains, never the reverse
    set_off(long, long)
    tax = (max(short["equity_short"], 0) * EQUITY_SHORT
           + max(long["other_long"], 0) * LONG
           + max(long["equity_long"] - EQUITY_EXEMPTION, 0) * LONG
           + max(short["slab"], 0) * (slab_rate or 0) / 100)
    left_over = -sum(min(v, 0) for v in [*short.values(), *long.values()])
    return tax * CESS, left_over
