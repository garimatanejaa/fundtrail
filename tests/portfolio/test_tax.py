from datetime import date

import pytest

from fundtrail.portfolio.application.tax import estimate_tax
from fundtrail.portfolio.domain.holding import Holding, Txn
from fundtrail.portfolio.domain.tax import Gains, lots, tax_class, total_tax

TODAY = date(2026, 12, 27)


def held(*txns, units=None, value=0.0, amfi="1", isin="I1"):
    close = sum(t.units or 0 for t in txns) if units is None else units
    return Holding("Fund " + amfi, isin, amfi, 0, close, value, TODAY, list(txns))


def buy(day, amount, units, kind="PURCHASE"):
    return Txn(day, kind, amount, units)


def test_oldest_units_are_sold_first():
    left = lots(held(buy(date(2023, 1, 1), 100, 10), buy(date(2024, 1, 1), 200, 10),
                     Txn(date(2025, 1, 1), "REDEMPTION", -300.0, -15.0)))
    assert [(l.day, l.units, l.cost) for l in left] == [(date(2024, 1, 1), 5, 100)]


def test_stamp_duty_is_part_of_the_cost():
    day = date(2025, 1, 1)
    assert lots(held(buy(day, 999.5, 10), Txn(day, "STAMP_DUTY_TAX", 0.5, None)))[0].cost == 1000


def test_a_reversed_purchase_disappears():
    assert lots(held(buy(date(2025, 1, 1), 100, 10), Txn(date(2025, 1, 3), "REVERSAL", -100.0, -10.0))) == []


@pytest.mark.parametrize("holding, why", [
    (held(buy(date(2025, 1, 1), 1, 1, "SWITCH_IN_MERGER")), "SWITCH_IN_MERGER"),
    (held(buy(date(2025, 1, 1), 1, 1), units=5), "do not add up"),
])
def test_histories_that_cannot_give_a_cost_say_why(holding, why):
    assert why in lots(holding)


@pytest.mark.parametrize("category, name, expected", [
    ("Equity Scheme - Flexi Cap Fund", "A Flexi Cap", "equity"),
    ("Equity Schemes - ELSS- Tax Saver Fund", "A Tax Saver", "equity"),
    ("Hybrid Scheme - Arbitrage Fund", "A Arbitrage", "equity"),
    ("Income/Debt Oriented Schemes - Liquid Fund", "A Liquid", "debt"),
    ("Debt Scheme - Gilt Fund", "A Gilt", "debt"),
    ("Equity Scheme - Sectoral/ Thematic", "A US Equity Fund", None),
    ("Other Scheme - Index Funds", "A Nifty 50 Index Fund", None),
    ("Hybrid Scheme - Multi Asset Allocation", "A Multi Asset", None),
])
def test_tax_class_only_when_the_category_settles_it(category, name, expected):
    assert tax_class(category, name) == expected


def test_rates_exemption_and_cess():
    tax, _ = total_tax(Gains(equity_short=1000, equity_long=225_000, other_long=2000), None)
    assert tax == pytest.approx((1000 * 0.20 + 100_000 * 0.125 + 2000 * 0.125) * 1.04)


def test_slab_gains_need_a_rate():
    assert total_tax(Gains(slab=1000), None)[0] == 0
    assert total_tax(Gains(slab=1000), 30)[0] == pytest.approx(1000 * 0.30 * 1.04)


def test_short_term_loss_reduces_long_term_gain_but_not_the_reverse():
    assert total_tax(Gains(equity_short=-50_000, equity_long=225_000), None)[0] == pytest.approx(
        50_000 * 0.125 * 1.04)
    assert total_tax(Gains(equity_short=1000, equity_long=-5000), None)[0] == pytest.approx(200 * 1.04)


def info(category, navs=None):
    return lambda code: (category, navs or {})


def test_long_and_short_lots_of_an_equity_fund():
    holding = held(buy(date(2024, 1, 1), 1000, 100), buy(date(2026, 6, 1), 1000, 100), value=3000.0)
    estimate = estimate_tax([holding], info("Equity Scheme - Large Cap Fund"), TODAY)
    assert (estimate.gains.equity_long, estimate.gains.equity_short) == (500, 500)


def test_exactly_one_year_is_still_short_term():
    holding = held(buy(date(2025, 12, 27), 1000, 100), value=1500.0)
    assert estimate_tax([holding], info("Equity Scheme - X"), TODAY).gains.equity_short == 500


def test_debt_bought_after_april_2023_is_taxed_at_slab_and_older_after_two_years():
    holding = held(buy(date(2022, 1, 1), 1000, 100), buy(date(2023, 4, 1), 1000, 100), value=3000.0)
    estimate = estimate_tax([holding], info("Debt Scheme - Gilt Fund"), TODAY)
    assert (estimate.gains.other_long, estimate.gains.slab) == (500, 500)


def test_old_equity_units_use_the_january_2018_price():
    holding = held(buy(date(2017, 1, 1), 1000, 100), value=3000.0)
    navs = {date(2018, 1, 31): 25.0}
    assert estimate_tax([holding], info("Equity Scheme - X", navs), TODAY).gains.equity_long == 500


def test_locked_elss_units_are_left_out():
    holding = held(buy(date(2022, 1, 1), 1000, 100), buy(date(2025, 1, 1), 1000, 100), value=3000.0)
    estimate = estimate_tax([holding], info("Equity Scheme - ELSS"), TODAY)
    assert estimate.gains.equity_long == 500
    assert "locked" in estimate.notes[0]


def test_unknown_class_is_skipped_until_the_user_says():
    holding = held(buy(date(2024, 1, 1), 1000, 100), value=1500.0)
    skipped = estimate_tax([holding], info("Other Scheme - Index Funds"), TODAY)
    assert skipped.gains.equity_long == 0 and "--equity I1" in skipped.notes[0]
    told = estimate_tax([holding], info("Other Scheme - Index Funds"), TODAY, equity={"I1"})
    assert told.gains.equity_long == 500


def test_units_older_than_the_statement_are_named_as_the_reason():
    holding = Holding("F", "I", "1", 5, 15, 0, TODAY, [buy(date(2025, 1, 1), 100, 10)])
    assert "before the statement" in lots(holding)
