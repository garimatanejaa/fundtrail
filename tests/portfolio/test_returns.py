from datetime import date

import pytest

from fundtrail.portfolio.domain.holding import Holding, Txn, cash_flows, unusable_reason
from fundtrail.portfolio.domain.returns import xirr


def holding(*txns, open_units=0.0, value=0.0):
    return Holding("Fund", "ISIN", "1", open_units, 0.0, value, date(2025, 1, 1), list(txns))


def txn(kind, amount, units=None, day=date(2024, 1, 1)):
    return Txn(day, kind, amount, units)


def test_xirr_of_ten_percent_over_one_year():
    flows = [(date(2023, 1, 1), -100.0), (date(2024, 1, 1), 110.0)]
    assert xirr(flows) == pytest.approx(0.10, abs=1e-6)


def test_xirr_of_a_loss_with_two_purchases():
    flows = [(date(2023, 1, 1), -100.0), (date(2023, 7, 1), -100.0), (date(2024, 1, 1), 180.0)]
    rate = xirr(flows)
    assert -0.20 < rate < -0.10
    assert sum(a / (1 + rate) ** ((d - flows[0][0]).days / 365) for d, a in flows) == pytest.approx(0, abs=1e-6)


@pytest.mark.parametrize("flows", [[], [(date(2023, 1, 1), -100.0)],
                                   [(date(2023, 1, 1), -100.0), (date(2023, 1, 1), 110.0)]])
def test_xirr_is_unknown_without_both_directions_over_time(flows):
    assert xirr(flows) is None


def test_cash_flows_from_the_investors_side():
    flows = cash_flows(holding(
        txn("PURCHASE_SIP", 999.5, 10), txn("STAMP_DUTY_TAX", 0.5), txn("REDEMPTION", -400.0, -4),
        txn("DIVIDEND_PAYOUT", 20.0), txn("DIVIDEND_REINVEST", 30.0, 0.3), txn("STT_TAX", 0.01),
        value=700.0))
    assert [a for _, a in flows] == [-999.5, -0.5, 400.0, 20.0, 700.0]
    assert flows[-1][0] == date(2025, 1, 1)


def test_history_that_starts_midway_cannot_be_used():
    assert "before the statement" in unusable_reason(holding(open_units=5.0))


def test_unrecognised_transaction_with_units_cannot_be_used():
    assert "MISC" in unusable_reason(holding(txn("MISC", None, 3.0)))
    assert unusable_reason(holding(txn("MISC", None, None), txn("PURCHASE", 1.0, 1))) is None
