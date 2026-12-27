from dataclasses import dataclass, field
from datetime import date

NO_UNITS_SPECIALLY = {"DIVIDEND_REINVEST", "SEGREGATION", "BONUS"}
TRADES = {"PURCHASE", "PURCHASE_SIP", "REDEMPTION", "SWITCH_IN", "SWITCH_IN_MERGER",
          "SWITCH_OUT", "SWITCH_OUT_MERGER", "REVERSAL"}
# Redemption amounts already come net of these.
ALREADY_NETTED = {"STT_TAX", "TDS_TAX"}


@dataclass(frozen=True)
class Txn:
    day: date
    kind: str
    amount: float | None  # as printed: positive in, negative out
    units: float | None


@dataclass(frozen=True)
class Holding:
    """One scheme in one folio, with nothing that identifies the investor."""

    scheme: str
    isin: str
    amfi: str
    open_units: float
    close_units: float
    value: float
    value_date: date
    txns: list[Txn] = field(default_factory=list)


def unusable_reason(holding: Holding) -> str | None:
    """Why this history cannot give a true return, or None."""
    if abs(holding.open_units) > 0.001:
        return "units were held before the statement starts; request it from your first investment"
    for t in holding.txns:
        if t.kind not in TRADES | NO_UNITS_SPECIALLY | ALREADY_NETTED | {"DIVIDEND_PAYOUT",
                                                                          "STAMP_DUTY_TAX"} and t.units:
            return f"has a {t.kind} transaction whose cost is not in the statement"
    return None


def cash_flows(holding: Holding) -> list[tuple[date, float]]:
    """Money from the investor's side: paid is negative, received and current value positive."""
    flows = []
    for t in holding.txns:
        if not t.amount:
            continue
        if t.kind in TRADES:
            flows.append((t.day, -t.amount))
        elif t.kind == "STAMP_DUTY_TAX":
            flows.append((t.day, -abs(t.amount)))
        elif t.kind == "DIVIDEND_PAYOUT":
            flows.append((t.day, abs(t.amount)))
    if holding.value:
        flows.append((holding.value_date, holding.value))
    return flows
