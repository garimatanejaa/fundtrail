import openpyxl
import pytest

from fundtrail.portfolio.domain.overlap import overlap
from fundtrail.portfolio.infrastructure.disclosure import read_portfolio


def test_overlap_is_the_weight_held_in_common():
    total, common = overlap({"A": 10.0, "B": 5.0, "C": 85.0}, {"A": 4.0, "B": 9.0, "D": 87.0})
    assert total == 9.0 and common == [("B", 5.0), ("A", 4.0)]


def book(path, sheets):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        for row in rows:
            ws.append(row)
    wb.save(path)
    return path


HEADER = [None, "Name of the Instrument", "ISIN", "Industry", "Quantity", "Value", "% to Net\n Assets"]
ROWS = [["title"], HEADER, [None, "Equity"],
        ["c", "HDFC Bank", "INE040A01034", "Banks", 1, 1, 0.6],
        ["c", "Alphabet", "US02079K3059", "IT", 1, 1, 0.3],
        ["c", "HDFC Bank again", "INE040A01034", "Banks", 1, 1, 0.1],
        [None, "Sub Total", None, None, None, 1, 1.0],
        [None, "TREPS", None, None, None, 1, "NIL"]]


def test_reads_fraction_weights_as_percent_and_adds_repeats(tmp_path):
    held = read_portfolio(book(tmp_path / "a.xlsx", {"F": ROWS}))
    assert held == pytest.approx({"INE040A01034": 70.0, "US02079K3059": 30.0})


def test_reads_percent_weights_from_csv(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text("Name,ISIN,% to NAV\nX,INE040A01034,8.5\nY,INE090A01021,6%\n")
    assert read_portfolio(path) == {"INE040A01034": 8.5, "INE090A01021": 6.0}


def test_a_workbook_with_several_funds_needs_a_sheet_name(tmp_path):
    path = book(tmp_path / "a.xlsx", {"One": ROWS, "Two": ROWS, "Notes": [["x"]]})
    with pytest.raises(ValueError, match="One, Two"):
        read_portfolio(path)
    assert read_portfolio(path, "Two")
    with pytest.raises(ValueError, match="no sheet"):
        read_portfolio(path, "Three")


def test_a_file_without_holdings_is_refused(tmp_path):
    with pytest.raises(ValueError, match="ISIN"):
        read_portfolio(book(tmp_path / "a.xlsx", {"F": [["hello"]]}))
