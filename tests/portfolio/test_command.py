from datetime import date

import httpx
import pytest
from casparser.exceptions import IncorrectPasswordError

from fundtrail.portfolio import command
from fundtrail.portfolio.domain.holding import Holding, Txn

HELD = [Holding("Alpha Fund - Regular Plan - Growth", "I", "1", 0, 100, 1100.0, date(2025, 1, 1),
                [Txn(date(2024, 1, 2), "PURCHASE", 1000.0, 100.0)])]


@pytest.fixture
def statement(tmp_path, monkeypatch):
    path = tmp_path / "s.pdf"
    path.write_bytes(b"%PDF")
    monkeypatch.setattr(command, "read_statement", lambda p, pw: (HELD, 0))
    return path


def test_prints_values_return_and_fees(statement, monkeypatch, capsys):
    monkeypatch.setattr(command, "scheme_names",
                        lambda: {"1": HELD[0].scheme, "2": "Alpha Fund - Direct Plan - Growth"})
    monkeypatch.setattr(command, "scheme_info",
                        lambda code: ("Equity Scheme - Large Cap Fund",
                                      {date(2024, 1, 2): 10.0, date(2025, 1, 1): 12.0}))
    command.run(statement, "pw", offline=False)
    out = capsys.readouterr().out
    assert "1,100" in out and "10.0%" in out and "100" in out and "Direct" in out


def test_fees_are_skipped_when_prices_cannot_be_fetched(statement, monkeypatch, capsys):
    def down():
        raise httpx.ConnectError("offline")
    monkeypatch.setattr(command, "scheme_names", down)
    command.run(statement, "pw", offline=False)
    out = capsys.readouterr().out
    assert "fees not compared" in out and "1,100" in out


def test_offline_means_no_network(statement, monkeypatch):
    monkeypatch.setattr(command, "scheme_names", lambda: pytest.fail("network used"))
    command.run(statement, "pw", offline=True)


def test_wrong_password_and_missing_file_are_plain_messages(tmp_path, statement, monkeypatch):
    with pytest.raises(SystemExit, match="no file"):
        command.run(tmp_path / "absent.pdf", "pw", offline=True)

    def refuse(path, password):
        raise IncorrectPasswordError("x")
    monkeypatch.setattr(command, "read_statement", refuse)
    with pytest.raises(SystemExit, match="password"):
        command.run(statement, "pw", offline=True)


def test_a_file_that_is_not_a_statement_is_a_plain_message(tmp_path):
    path = tmp_path / "junk.pdf"
    path.write_bytes(b"not a pdf")
    with pytest.raises(SystemExit, match="could not read"):
        command.run(path, "pw", offline=True)


def test_prints_the_tax_estimate_with_its_assumptions(statement, monkeypatch, capsys):
    monkeypatch.setattr(command, "scheme_names", lambda: {})
    monkeypatch.setattr(command, "scheme_info", lambda code: ("Debt Scheme - Gilt Fund", {}))
    command.run(statement, "pw", offline=False, slab=30)
    out = capsys.readouterr().out
    assert "sold today" in out and "31" in out and "exit load" in out


def test_overlap_prints_shared_holdings(tmp_path, capsys):
    a, b = tmp_path / "a.csv", tmp_path / "b.csv"
    a.write_text("Name of the Instrument,ISIN,% to NAV\nHDFC Bank,INE040A01034,60\nX,INE090A01021,40\n")
    b.write_text("Name of the Instrument,ISIN,% to NAV\nHDFC Bank,INE040A01034,25\nY,INE154A01025,75\n")
    command.run_overlap([str(a), str(b)])
    out = capsys.readouterr().out
    assert "25.0%" in out and "HDFC Bank" in out


def test_overlap_needs_two_files_that_exist(tmp_path):
    with pytest.raises(SystemExit, match="two"):
        command.run_overlap(["one.csv"])
    with pytest.raises(SystemExit, match="no file"):
        command.run_overlap([str(tmp_path / "a.csv"), str(tmp_path / "b.csv")])
