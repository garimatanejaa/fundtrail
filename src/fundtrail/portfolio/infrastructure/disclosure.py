"""Reads a fund house's monthly portfolio file: any sheet with ISIN and "% to NAV" columns."""
import csv
import re
from pathlib import Path

ISIN = re.compile(r"[A-Z]{2}[A-Z0-9]{9}\d")
WEIGHT_HEADER = re.compile(r"%\s*(to|of)\s*(net\s*assets|nav|aum)", re.I)


def _weight(cell) -> float | None:
    if isinstance(cell, (int, float)):
        return float(cell)
    try:
        return float(str(cell).strip().rstrip("%"))
    except ValueError:
        return None


def _holdings(rows, names: dict) -> dict[str, float] | None:
    """None when the rows have no header naming both columns."""
    columns, name_column, found = None, None, {}
    for row in rows:
        cells = ["" if c is None else c for c in row]
        if columns is None:
            isin = [i for i, c in enumerate(cells) if str(c).strip().upper() == "ISIN"]
            weight = [i for i, c in enumerate(cells) if WEIGHT_HEADER.search(" ".join(str(c).split()))]
            if isin and weight:
                columns = isin[0], weight[0]
                name_column = next((i for i, c in enumerate(cells) if "name" in str(c).lower()), None)
            continue
        if max(columns) >= len(cells):
            continue
        code, weight = str(cells[columns[0]]).strip(), _weight(cells[columns[1]])
        if ISIN.fullmatch(code) and weight is not None:
            found[code] = found.get(code, 0.0) + weight
            if name_column is not None and name_column < len(cells):
                names.setdefault(code, str(cells[name_column]).strip())
    if not found:
        return None
    # Some files store 8.5% as 0.085.
    scale = 100 if sum(found.values()) <= 1.5 else 1
    return {code: weight * scale for code, weight in found.items()}


def read_portfolio(path: Path, sheet: str | None = None,
                   names: dict | None = None) -> dict[str, float]:
    """ISIN to percent of the fund's assets. Fills names with ISIN to company, if given."""
    names = {} if names is None else names
    if path.suffix.lower() == ".csv":
        with path.open(newline="", encoding="utf-8-sig") as file:
            sheets = {path.stem: _holdings(csv.reader(file), names)}
    elif path.suffix.lower() == ".xlsx":
        import openpyxl

        book = openpyxl.load_workbook(path, read_only=True, data_only=True)
        if sheet and sheet not in book.sheetnames:
            raise ValueError(f"{path.name}: no sheet called {sheet}")
        sheets = {name: _holdings(book[name].iter_rows(values_only=True), names)
                  for name in ([sheet] if sheet else book.sheetnames)}
    else:
        raise ValueError(f"{path.name}: save it as .xlsx or .csv first")
    usable = {name: held for name, held in sheets.items() if held}
    if not usable:
        raise ValueError(f'{path.name}: found no table with "ISIN" and "% to net assets" columns')
    if len(usable) > 1:
        raise ValueError(f"{path.name} holds several funds; add :sheet to the path, one of"
                         f" {', '.join(usable)}")
    return next(iter(usable.values()))
