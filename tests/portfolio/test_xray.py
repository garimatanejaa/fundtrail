from datetime import date

import pytest
from casparser.types import CASData

from fundtrail.portfolio.application.xray import xray
from fundtrail.portfolio.infrastructure.cas import holdings_from


def scheme(name, amfi, txns, value, opening="0"):
    return {"scheme": name, "rta_code": "X", "rta": "CAMS", "isin": "I" + amfi, "amfi": amfi,
            "open": opening, "close": "100", "close_calculated": "100",
            "valuation": {"date": "2025-01-01", "nav": "1", "value": value},
            "transactions": [{"date": d, "description": "d", "amount": a, "units": u, "type": t}
                             for d, t, a, u in txns]}


def statement(*schemes, cas_type="DETAILED"):
    return CASData.model_validate({
        "statement_period": {"from": "01-Jan-2010", "to": "01-Jan-2025"},
        "folios": [{"folio": "SECRET-FOLIO", "amc": "A", "PAN": "ABCDE1234F", "schemes": list(schemes)}],
        "investor_info": {"name": "Secret Person", "email": "s@x.test", "address": "Secret Street",
                          "mobile": "9999999999"},
        "cas_type": cas_type, "file_type": "CAMS"})


BOUGHT = [("2024-01-02", "PURCHASE", "1000", "100")]
NAMES = {"1": "Alpha Fund - Regular Plan - Growth", "2": "Alpha Fund - Direct Plan - Growth"}
NAVS = {date(2024, 1, 2): 10.0, date(2025, 1, 1): 12.0}


def test_personal_details_are_dropped_at_parse_time():
    holdings = holdings_from(statement(scheme("Alpha (Advisor: ARN-1234)", "1", BOUGHT, "1100")))
    text = repr(holdings)
    for secret in ("SECRET-FOLIO", "ABCDE1234F", "Secret", "9999999999", "s@x.test", "ARN-1234"):
        assert secret not in text


def test_a_summary_statement_is_refused():
    with pytest.raises(ValueError, match="detailed"):
        holdings_from(statement(cas_type="SUMMARY"))


def test_report_has_return_and_fee_drag():
    report = xray(holdings_from(statement(scheme(NAMES["1"], "1", BOUGHT, "1100"))),
                  NAMES, lambda code: NAVS)
    fund = report.funds[0]
    assert report.value == 1100 and report.xirr == pytest.approx(0.10, abs=0.002)
    assert fund.fee_drag == pytest.approx(1000 / 10 * 12 - 1100)
    assert report.fee_drag == pytest.approx(100)


def test_a_partial_history_is_left_out_of_the_return_and_explained():
    report = xray(holdings_from(statement(
        scheme(NAMES["1"], "1", BOUGHT, "1100"),
        scheme("Old Fund", "9", BOUGHT, "500", opening="50"))), NAMES, lambda code: NAVS)
    assert report.value == 1600
    assert report.xirr == pytest.approx(0.10, abs=0.002)
    assert "before the statement" in report.funds[1].note


def test_without_navs_there_is_still_a_return():
    report = xray(holdings_from(statement(scheme(NAMES["1"], "1", BOUGHT, "1100"))), None, None)
    assert report.fee_drag is None and report.xirr is not None


def test_a_direct_holding_has_no_drag_to_report():
    report = xray(holdings_from(statement(scheme(NAMES["2"], "2", BOUGHT, "1100"))),
                  NAMES, lambda code: NAVS)
    assert report.funds[0].fee_drag is None and "already Direct" in report.funds[0].note
