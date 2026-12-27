import httpx
from streamlit.testing.v1 import AppTest

APP = "src/fundtrail/web/app.py"
HITS = {"as_of": "2026-12-27", "hits": [{
    "circular_number": "NEW", "clause_no": "1.7", "text": "not more than 15 days",
    "history_checked": False, "replaced": ["OLD"], "title": "Master Circular",
    "issued_on": "2026-03-20", "url": "https://www.sebi.gov.in/x.html"}]}


def run(monkeypatch, reply, button="Search rules"):
    def post(url, **kwargs):
        if isinstance(reply, Exception):
            raise reply
        return httpx.Response(reply[0], json=reply[1], request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    app = AppTest.from_file(APP, default_timeout=30).run()
    app.text_input[0].set_value("nfo period")
    next(b for b in app.button if b.label == button).click()
    return app.run()


def test_shows_clauses_with_citation_and_history_warning(monkeypatch):
    app = run(monkeypatch, (200, HITS))
    page = " ".join(str(e.value) for e in [*app.markdown, *app.caption, *app.code])
    assert "NEW" in page and "clause 1.7" in page and "not more than 15 days" in page
    assert "OLD" in page and "not checked" in page


def test_shows_the_api_message_when_no_model_is_set(monkeypatch):
    app = run(monkeypatch, (503, {"detail": "set a model in .env"}), "Ask")
    assert app.error[0].value == "set a model in .env"


def test_says_how_to_start_the_api_when_it_is_down(monkeypatch):
    app = run(monkeypatch, httpx.ConnectError("refused"))
    assert "fundtrail serve" in app.error[0].value
