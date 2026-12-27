"""The web page. A client of the API; it holds no key and touches no database."""
import os
from datetime import date

import httpx
import streamlit as st

from fundtrail.config import API_URL


def call(path: str, body: dict) -> dict | None:
    try:
        response = httpx.post(os.environ.get("FUNDTRAIL_API_URL", API_URL) + path, json=body,
                              timeout=180)
    except httpx.HTTPError:
        st.error("Cannot reach the API. Start it with: uv run fundtrail serve")
        return None
    if response.status_code == 200:
        return response.json()
    detail = response.json().get("detail")
    st.error(detail if isinstance(detail, str) else "The question must be 1 to 500 characters.")
    return None


def show(hit: dict) -> None:
    st.markdown(f"**{hit['circular_number']}, clause {hit['clause_no']}**")
    st.caption(f"{hit['title']} · issued {hit['issued_on']}")
    if hit["url"].startswith("https://"):
        st.markdown(f"[Read on sebi.gov.in]({hit['url']})")
    if hit["replaced"]:
        st.caption("This circular replaced: " + ", ".join(hit["replaced"]))
    if not hit["history_checked"]:
        st.caption("History not checked: this may have been changed since.")
    st.code(hit["text"], language=None, wrap_lines=True)


st.set_page_config(page_title="FundTrail")
st.title("FundTrail")
st.caption("SEBI mutual fund rules as of a date. Research only, not financial advice.")

question = st.text_input("Question", placeholder="How long can an NFO stay open?", max_chars=500)
day = st.date_input("Rules in force on", value=date.today(), min_value=date(1996, 1, 1))
left, right = st.columns(2)
wants_search = left.button("Search rules", type="primary")
wants_answer = right.button("Ask", help="Writes an answer with a language model")

if (wants_search or wants_answer) and not question.strip():
    st.warning("Type a question first.")
elif wants_search:
    result = call("/search", {"question": question, "as_of": str(day)})
    if result is not None:
        if not result["hits"]:
            st.info(f"No rule in force on {result['as_of']}.")
        for hit in result["hits"]:
            show(hit)
elif wants_answer:
    # Today is the default, and then a date named in the question may take over.
    body = {"question": question} | ({} if day == date.today() else {"as_of": str(day)})
    with st.spinner("Searching and writing"):
        result = call("/ask", body)
    if result is not None:
        st.markdown(result["answer"])
        for warning in result["warnings"]:
            st.warning(f"This answer {warning}.")
