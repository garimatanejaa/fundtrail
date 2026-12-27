from datetime import date

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from fundtrail.rules.domain.validity import Relation
from fundtrail.rules.infrastructure.postgres import SearchHit
from fundtrail.web.api import create_app

HIT = SearchHit("NEW", "1.7", "not more than 15 days", 0.9, True)
RELATIONS = [Relation("NEW", "replaces", "OLD", checked=True)]


class Store:
    def __init__(self, hits):
        self.hits, self.dates = hits, []

    def search(self, embedding, k, as_of=None):
        self.dates.append(as_of)
        return self.hits[:k]

    def circulars(self, numbers):
        return {"NEW": ("Master Circular", date(2026, 3, 20), "https://www.sebi.gov.in/x.html")}


class Embedder:
    def embed_query(self, text):
        return [0.0]


class Model:
    def __init__(self, reply):
        self.reply = reply

    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


def client(hits=(HIT,), model=None, store=None):
    return TestClient(create_app(store or Store(list(hits)), Embedder(), RELATIONS, model),
                      base_url="http://127.0.0.1")


def test_search_returns_clauses_with_source_and_replaced_circulars():
    store = Store([HIT])
    body = client(store=store).post("/search", json={"question": "nfo", "as_of": "2026-05-01"}).json()
    assert store.dates == [date(2026, 5, 1)]
    assert body == {"as_of": "2026-05-01", "hits": [{
        "circular_number": "NEW", "clause_no": "1.7", "text": "not more than 15 days",
        "history_checked": True, "replaced": ["OLD"], "title": "Master Circular",
        "issued_on": "2026-03-20", "url": "https://www.sebi.gov.in/x.html"}]}


def test_search_without_a_date_uses_today():
    store = Store([])
    assert client(store=store).post("/search", json={"question": "nfo"}).json()["hits"] == []
    assert store.dates == [date.today()]


def test_oversized_or_empty_requests_are_refused():
    api = client()
    for body in ({"question": "  "}, {"question": "x" * 501}, {"question": "q", "k": 100}):
        assert api.post("/search", json=body).status_code == 422


def test_ask_without_a_model_says_how_to_set_one():
    response = client().post("/ask", json={"question": "nfo"})
    assert response.status_code == 503 and ".env" in response.json()["detail"]


def test_ask_returns_the_answer_and_its_warnings():
    model = Model(AIMessage(content="15 days [NEW | clause 1.7]"))
    body = client(model=model).post("/ask", json={"question": "nfo"}).json()
    assert body == {"answer": "15 days [NEW | clause 1.7]", "warnings": []}


def test_a_failing_model_does_not_leak_its_error():
    response = client(model=Model(RuntimeError("401 key sk-secret"))).post("/ask", json={"question": "q"})
    assert response.status_code == 502 and "sk-secret" not in response.text
