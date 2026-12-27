"""Return and risk of a price history. Every figure comes from here, not from a model."""
import math
from bisect import bisect_right
from dataclasses import dataclass
from datetime import date, timedelta
from statistics import median, pstdev

TRADING_DAYS = 252
YEAR = timedelta(days=365)


@dataclass(frozen=True)
class Metrics:
    start: date
    end: date
    total_return: float
    cagr: float
    volatility: float
    max_drawdown: float
    rolling_median: float | None  # one-year returns starting on each day of the period
    rolling_worst: float | None
    rolling_positive: float | None

    @property
    def return_per_risk(self) -> float | None:
        return self.cagr / self.volatility if self.volatility > 1e-9 else None


def years_before(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year - years)
    except ValueError:  # 29 February
        return day.replace(year=day.year - years, day=28)


def measure(prices: dict[date, float], years: int) -> Metrics | None:
    """None when the history does not reach back over the whole period."""
    days = sorted(d for d, p in prices.items() if p > 0)
    if len(days) < 2:
        return None
    end = days[-1]
    first = bisect_right(days, years_before(end, years)) - 1
    if first < 0:
        return None
    days = days[first:]
    values = [prices[d] for d in days]
    total = values[-1] / values[0] - 1
    steps = [math.log(b / a) for a, b in zip(values, values[1:])]
    peak, fall = values[0], 0.0
    for value in values:
        peak = max(peak, value)
        fall = min(fall, value / peak - 1)
    rolling = []
    for day, value in zip(days, values):
        then = bisect_right(days, day - YEAR) - 1
        if then >= 0:
            rolling.append(value / values[then] - 1)
    return Metrics(
        start=days[0], end=end, total_return=total,
        cagr=(1 + total) ** (365 / (end - days[0]).days) - 1,
        volatility=pstdev(steps) * math.sqrt(TRADING_DAYS), max_drawdown=fall,
        rolling_median=median(rolling) if rolling else None,
        rolling_worst=min(rolling) if rolling else None,
        rolling_positive=sum(r > 0 for r in rolling) / len(rolling) if rolling else None,
    )
