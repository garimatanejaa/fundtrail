from datetime import date

import pytest

from fundtrail.research.application.research import category_funds, find_fund, rank
from fundtrail.research.infrastructure.sources import Scheme

TODAY = date(2026, 12, 27)


def scheme(code, name, plan="Direct Plan", option="Growth", category="Flexi Cap", day="24-Dec-2026"):
    return Scheme(code, name, plan, option, category, day)


SCHEMES = [scheme("1", "Alpha Flexi Cap Fund"), scheme("2", "Alpha Flexi Cap Fund", plan="Regular Plan"),
           scheme("3", "Beta Flexi Cap Fund", option="IDCW Option"),
           scheme("4", "Gone Flexi Cap Fund", day="01-Jan-2020"),
           scheme("5", "Alpha Large Cap Fund", category="Large Cap")]


def test_a_category_means_its_live_direct_growth_funds():
    assert [s.code for s in category_funds(SCHEMES, "flexi cap fund", TODAY)] == ["1"]


def test_unknown_category_lists_the_real_ones():
    with pytest.raises(ValueError, match="Flexi Cap, Large Cap"):
        category_funds(SCHEMES, "cap", TODAY)


def test_a_fund_is_found_by_code_or_by_all_its_words():
    assert find_fund(SCHEMES, "5").code == "5"
    assert find_fund(SCHEMES, "alpha flexi regular").code == "2"
    with pytest.raises(ValueError, match=r"(?s)1 .*2 "):
        find_fund(SCHEMES, "alpha flexi")
    with pytest.raises(ValueError, match="no fund"):
        find_fund(SCHEMES, "zeta")


def growth(end):
    return {date(2025, 12, 1): 100.0, date(2026, 12, 24): end}


def load(key):
    if key == "broken":
        raise ValueError("no data")
    return {"low": growth(105.0), "high": growth(130.0), "new": {date(2026, 12, 24): 1.0},
            "stale": {date(2020, 1, 1): 1.0, date(2021, 6, 1): 2.0}}[key]


def test_ranks_best_first_and_says_what_was_skipped():
    candidates = [(k.title(), k) for k in ("low", "high", "new", "stale", "broken")]
    ranked, skipped = rank(candidates, load, "cagr", 1, TODAY)
    assert [name for name, _ in ranked] == ["High", "Low"]
    assert dict(skipped) == {"New": "not enough history", "Stale": "prices stopped on 2021-06-01",
                             "Broken": "no data"}


def test_lower_volatility_ranks_first():
    prices = {"calm": {date(2025, 12, 1): 100.0, date(2026, 6, 1): 101.0, date(2026, 12, 24): 102.0},
              "wild": {date(2025, 12, 1): 100.0, date(2026, 6, 1): 160.0, date(2026, 12, 24): 102.0}}
    ranked, _ = rank([("Wild", "wild"), ("Calm", "calm")], prices.get, "volatility", 1, TODAY)
    assert [name for name, _ in ranked] == ["Calm", "Wild"]
