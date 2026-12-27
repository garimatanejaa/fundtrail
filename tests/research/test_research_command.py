from datetime import date, timedelta

import pytest

from fundtrail.research import command
from fundtrail.research.infrastructure.sources import Scheme


class NoCache:
    def get(self, key, max_age_hours, fetch):
        return fetch()


def history(end_value):
    today = date.today()
    return {(today - timedelta(days=800)).isoformat(): 100.0, today.isoformat(): end_value}


@pytest.fixture(autouse=True)
def sources(monkeypatch):
    nav_day = date.today().strftime("%d-%b-%Y")
    schemes = [Scheme("1", "Alpha Flexi Cap Fund", "Direct Plan", "Growth", "Flexi Cap", nav_day)]
    monkeypatch.setattr(command, "amfi_schemes", lambda cache: schemes)
    monkeypatch.setattr(command, "fetch_navs", lambda code: history(121.0))
    monkeypatch.setattr(command, "fetch_stock",
                        lambda symbol: {"name": symbol + " Ltd", "prices": history(150.0)})
    monkeypatch.setattr(command, "fetch_index", lambda name: ["ABC"])


def test_one_fund(capsys):
    command.show_one("fund", "1", 1, NoCache())
    out = capsys.readouterr().out
    assert "Alpha Flexi Cap Fund" in out and "mfapi.in" in out and "not advice" in out


def test_one_stock(capsys):
    command.show_one("stock", "abc", 2, NoCache())
    out = capsys.readouterr().out
    assert "ABC.NS" in out and "50.0%" in out


@pytest.mark.parametrize("source", [{"category": "flexi cap"}, {"index": "nifty 50"},
                                    {"tickers": ["abc", "xyz"]}])
def test_rankings_from_each_source(source, capsys):
    command.show_ranking(NoCache(), "cagr", 1, 10, **source)
    out = capsys.readouterr().out
    assert " 1. " in out


def test_problems_are_plain_messages(monkeypatch):
    with pytest.raises(SystemExit, match="ticker"):
        command.show_one("stock", "../x", 1, NoCache())

    def offline(name):
        raise OSError("no network")
    monkeypatch.setattr(command, "fetch_index", offline)
    with pytest.raises(SystemExit, match="could not fetch"):
        command.show_ranking(NoCache(), "cagr", 1, 10, index="nifty 50")
