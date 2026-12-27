def overlap(a: dict[str, float], b: dict[str, float]) -> tuple[float, list[tuple[str, float]]]:
    """Percent of one portfolio that is also in the other, and the shared ISINs by weight."""
    common = sorted(((isin, min(a[isin], b[isin])) for isin in a.keys() & b.keys()),
                    key=lambda item: (-item[1], item[0]))
    return sum(weight for _, weight in common), common
