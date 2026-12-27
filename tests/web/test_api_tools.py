import base64
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from fundtrail.portfolio.domain.holding import Holding, Txn
from fundtrail.research.infrastructure.sources import Scheme
from fundtrail.web import tools
from fundtrail.web.api import create_app


class NoCache:
    def get(self, key, max_age_hours, fetch):
        return fetch()


def api():
    return TestClient(create_app(None, None, [], None, NoCache()), base_url="http://127.0.0.1")


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


HELD = [Holding("Alpha Fund - Regular Plan - Growth", "I", "1", 0, 100, 1100.0, date(2025, 1, 1),
                [Txn(date(2024, 1, 2), "PURCHASE", 1000.0, 100.0)])]


def test_health_says_whether_ask_is_available():
    assert api().get("/health").json() == {"ask": False}


def test_requests_for_another_host_name_are_refused():
    assert TestClient(create_app(None, None, []), base_url="http://evil.test").get("/health").status_code == 400


def test_xray_reads_the_uploaded_bytes(monkeypatch):
    seen = {}

    def read(source, password):
        seen.update(data=source.read(), password=password)
        return HELD, 2
    monkeypatch.setattr(tools, "read_statement", read)
    body = api().post("/xray", json={"statement": b64(b"%PDF"), "password": "pw", "offline": True}).json()
    assert seen == {"data": b"%PDF", "password": "pw"}
    assert body["value"] == 1100 and body["funds"][0]["xirr"] == pytest.approx(0.10, abs=0.002)
    assert body["tax"] is None and "2 rows" in body["warnings"][0]


def test_xray_adds_fees_and_tax_when_prices_are_available(monkeypatch):
    monkeypatch.setattr(tools, "read_statement", lambda s, p: (HELD, 0))
    monkeypatch.setattr(tools, "scheme_names", lambda: {})
    monkeypatch.setattr(tools, "scheme_info", lambda code: ("Debt Scheme - Gilt Fund", {}))
    body = api().post("/xray", json={"statement": b64(b"%PDF"), "password": "pw", "slab": 30}).json()
    assert body["tax"]["total"] == pytest.approx(100 * 0.30 * 1.04)
    assert body["tax"]["gains"]["slab"] == pytest.approx(100)


def test_a_bad_statement_is_a_plain_message_without_the_password():
    response = api().post("/xray", json={"statement": b64(b"junk"), "password": "hunter2"})
    assert response.status_code == 400 and "could not read" in response.json()["detail"]
    assert "hunter2" not in response.text


def test_invalid_requests_do_not_echo_what_was_sent():
    response = api().post("/xray", json={"password": "hunter2", "slab": "x"})
    assert response.status_code == 422 and "hunter2" not in response.text


def test_overlap_of_two_uploaded_files():
    def file(name, weight):
        return {"name": name, "data": b64(f"Name,ISIN,% to NAV\nHDFC,INE040A01034,{weight}\n".encode())}
    body = api().post("/overlap", json={"files": [file("a.csv", 60), file("b.csv", 25)]}).json()
    assert body["pairs"] == [{"first": "a", "second": "b", "total": 25.0,
                              "common": [{"name": "HDFC", "weight": 25.0}]}]
    bad = api().post("/overlap", json={"files": [file("../x.pdf", 1), file("b.csv", 1)]})
    assert bad.status_code == 400 and "xlsx" in bad.json()["detail"]


def test_research_for_one_and_for_many(monkeypatch):
    today = date.today()
    prices = {(today - timedelta(days=800)).isoformat(): 100.0, today.isoformat(): 150.0}
    monkeypatch.setattr(tools, "amfi_schemes", lambda cache: [Scheme(
        "1", "Alpha", "Direct Plan", "Growth", "Flexi Cap", today.strftime("%d-%b-%Y"))])
    monkeypatch.setattr(tools, "fund_prices", lambda cache, code:
                        {date.fromisoformat(d): p for d, p in prices.items()})
    one = api().post("/research/one", json={"kind": "fund", "query": "1", "years": 2}).json()
    assert one["figures"]["total_return"] == pytest.approx(0.5) and "Alpha" in one["title"]
    many = api().post("/research/rank", json={"category": "flexi cap", "years": 2}).json()
    assert [r["name"] for r in many["rows"]] == ["Alpha"] and many["total"] == 1
    assert api().post("/research/rank", json={"years": 2}).status_code == 422
    assert api().post("/research/one", json={"kind": "stock", "query": "../x"}).status_code == 400
