from datetime import date, timedelta

import pytest

from fundtrail.research.domain.metrics import measure

END = date(2026, 1, 1)


def series(*points):
    return dict(points)


def test_cagr_and_total_return_over_the_period():
    m = measure(series((date(2024, 1, 1), 100.0), (date(2025, 1, 1), 90.0), (END, 121.0)), 2)
    assert m.total_return == pytest.approx(0.21)
    assert m.cagr == pytest.approx(0.10, abs=0.001)


def test_max_drawdown_is_the_worst_fall_from_a_peak():
    days = [END - timedelta(days=400 - i * 100) for i in range(5)]
    m = measure(dict(zip(days, [100.0, 150.0, 75.0, 120.0, 130.0])), 1)
    assert m.max_drawdown == pytest.approx(-0.5)


def test_steady_growth_has_no_volatility_and_every_year_positive():
    prices = {END - timedelta(days=d): 100 * 1.0003 ** (1100 - d) for d in range(1100, -1, -1)}
    m = measure(prices, 3)
    assert m.volatility == pytest.approx(0, abs=1e-6)
    assert m.rolling_positive == 1.0 and m.rolling_median == pytest.approx(1.0003 ** 365 - 1, abs=0.001)
    assert m.max_drawdown == 0


def test_only_the_asked_period_counts():
    m = measure(series((date(2020, 1, 1), 10.0), (date(2025, 1, 1), 100.0), (END, 110.0)), 1)
    assert m.total_return == pytest.approx(0.10)


@pytest.mark.parametrize("prices, years", [
    ({}, 1), ({END: 100.0}, 1), ({date(2025, 6, 1): 100.0, END: 110.0}, 3),
])
def test_a_history_shorter_than_the_period_gives_nothing(prices, years):
    assert measure(prices, years) is None


def test_non_positive_prices_are_ignored():
    m = measure(series((date(2025, 1, 1), 100.0), (date(2025, 6, 1), 0.0), (END, 110.0)), 1)
    assert m.max_drawdown == 0
