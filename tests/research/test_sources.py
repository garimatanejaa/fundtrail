import pytest

from fundtrail.research.infrastructure.sources import (
    Scheme, index_url, parse_amfi, parse_index, parse_yahoo, ticker_symbol,
)

AMFI = """Scheme Code;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;Scheme Name;Plan;Option;Net Asset Value;Date

Open Ended Schemes(Equity Scheme - Flexi Cap Fund)

Some Mutual Fund

1;INF1;-;Alpha Flexi Cap Fund;Direct Plan;Growth Option;10.5;24-Dec-2026
2;INF2;-;Alpha Flexi Cap Fund;Regular Plan;Growth;9.5;24-Dec-2026

Open Ended Schemes(Equity Schemes - Flexi Cap Fund)

3;INF3;-;Beta Flexi Cap Fund;Direct Plan;GROWTH;N.A.;24-Dec-2026
"""


def test_reads_amfi_schemes_with_one_name_per_category():
    schemes = parse_amfi(AMFI)
    assert [(s.code, s.category, s.plan, s.option) for s in schemes] == [
        ("1", "Flexi Cap", "Direct Plan", "Growth Option"),
        ("2", "Flexi Cap", "Regular Plan", "Growth"),
        ("3", "Flexi Cap", "Direct Plan", "GROWTH")]
    assert schemes[0] == Scheme("1", "Alpha Flexi Cap Fund", "Direct Plan", "Growth Option",
                                "Flexi Cap", "24-Dec-2026")


def test_reads_adjusted_closes_and_skips_gaps():
    body = {"chart": {"result": [{"meta": {"longName": "Acme"}, "timestamp": [1735689600, 1735776000],
                                  "indicators": {"adjclose": [{"adjclose": [10.0, None]}]}}]}}
    name, prices = parse_yahoo(body)
    assert name == "Acme" and list(prices.values()) == [10.0]


def test_unknown_ticker_is_an_error():
    with pytest.raises(ValueError, match="no data"):
        parse_yahoo({"chart": {"result": None}})


def test_tickers_default_to_nse_and_reject_junk():
    assert ticker_symbol("reliance") == "RELIANCE.NS"
    assert ticker_symbol("M&M") == "M&M.NS"
    assert ticker_symbol("500325.BO") == "500325.BO"
    with pytest.raises(ValueError):
        ticker_symbol("../x?y")


def test_index_name_becomes_a_safe_file_name():
    assert index_url("Nifty 50").endswith("/ind_nifty50list.csv")
    assert index_url("../../etc").endswith("/ind_etclist.csv")


def test_reads_index_members_and_refuses_a_web_page():
    assert parse_index("Company Name,Industry,Symbol\nA,B,ABC\n") == ["ABC"]
    with pytest.raises(ValueError):
        parse_index("<html></html>")
