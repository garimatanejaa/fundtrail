from datetime import date

LOW, HIGH = -0.9999, 100.0


def xirr(flows: list[tuple[date, float]]) -> float | None:
    """The yearly rate at which the dated cash flows net to zero."""
    if not flows:
        return None
    start = min(day for day, _ in flows)
    timed = [((day - start).days / 365, amount) for day, amount in flows]
    if not any(years for years, _ in timed) or not (
        any(a < 0 for _, a in timed) and any(a > 0 for _, a in timed)
    ):
        return None

    def worth(rate: float) -> float:
        return sum(amount / (1 + rate) ** years for years, amount in timed)

    low, high = LOW, HIGH
    if (worth(low) > 0) == (worth(high) > 0):
        return None
    for _ in range(200):  # bisection: slow, but it cannot wander off
        middle = (low + high) / 2
        if (worth(middle) > 0) == (worth(low) > 0):
            low = middle
        else:
            high = middle
    return (low + high) / 2
