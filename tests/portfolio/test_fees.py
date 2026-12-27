from datetime import date

import pytest

from fundtrail.portfolio.domain.fees import direct_plan, direct_value, is_direct, nav_on
from fundtrail.portfolio.domain.holding import Holding, Txn

NAMES = {"1": "HDFC Flexi Cap Fund - Regular Plan - Growth Option",
         "2": "HDFC Flexi Cap Fund - Direct Plan - Growth Option",
         "3": "HDFC Flexi Cap Fund - Direct Plan - IDCW Option",
         "4": "SBI SMALL CAP FUND - Regular Plan - Growth",
         "5": "Parag Parikh Flexi Cap Fund - Direct Plan - Growth"}


def test_finds_the_direct_plan_with_the_same_option():
    assert direct_plan("1", NAMES) == "2"


def test_no_match_is_reported_as_none():
    assert direct_plan("4", NAMES) is None
    assert direct_plan("99", NAMES) is None


def test_knows_a_direct_plan():
    assert is_direct(NAMES["2"]) and not is_direct(NAMES["1"])


def test_nav_of_a_holiday_is_the_last_one_before_it():
    navs = {date(2024, 1, 5): 10.0}
    assert nav_on(navs, date(2024, 1, 7)) == 10.0
    assert nav_on(navs, date(2024, 1, 4)) is None
    assert nav_on(navs, date(2024, 2, 1)) is None


def held(*txns):
    return Holding("F", "I", "1", 0, 0, 1500.0, date(2025, 1, 1), list(txns))


NAVS = {date(2024, 1, 1): 10.0, date(2024, 6, 1): 16.0, date(2025, 1, 1): 20.0}


def test_same_money_in_the_direct_plan():
    value = direct_value(held(Txn(date(2024, 1, 1), "PURCHASE", 1000.0, 90.0),
                              Txn(date(2024, 6, 1), "REDEMPTION", -320.0, -20.0)), NAVS)
    assert value == pytest.approx((1000 / 10 - 320 / 16) * 20)


def test_purchase_older_than_the_direct_plan_cannot_be_compared():
    assert direct_value(held(Txn(date(2012, 1, 1), "PURCHASE", 1000.0, 90.0)), NAVS) is None
