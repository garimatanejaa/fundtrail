from datetime import date

from langchain_core.messages import AIMessage, ToolMessage

from fundtrail.agent.rules_agent import ask
from fundtrail.rules.domain.validity import Relation
from fundtrail.rules.infrastructure.postgres import SearchHit


class ScriptedModel:
    """Stands in for the paid model: returns the given messages in order."""

    def __init__(self, *replies):
        self.replies, self.seen = list(replies), []

    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        self.seen.append(list(messages))
        return self.replies.pop(0)


def call(**args):
    return AIMessage(content="", tool_calls=[{"name": "search_rules", "args": args, "id": "1"}])


def recorder(hits):
    calls = []

    def search_fn(question, as_of):
        calls.append((question, as_of))
        return hits
    return search_fn, calls


HIT = SearchHit("NEW", "1.7", "not more than 15 days", 0.9, True)
REPLACES = [Relation("NEW", "replaces", "OLD", checked=True),
            Relation("NEW", "replaces", "MAYBE", checked=False)]


def test_searches_then_answers_with_what_was_retrieved():
    search_fn, calls = recorder([HIT])
    model = ScriptedModel(call(query="nfo period"), AIMessage(content="15 days [NEW | clause 1.7]."))
    answer = ask(model, search_fn, REPLACES, "How long can an NFO run?", date(2026, 12, 27))
    assert calls == [("nfo period", date(2026, 12, 27))]
    assert (answer.text, answer.warnings) == ("15 days [NEW | clause 1.7].", [])
    tool_result = next(m for m in model.seen[1] if isinstance(m, ToolMessage)).content
    assert "NEW | clause 1.7" in tool_result and "replaced: OLD" in tool_result
    assert "MAYBE" not in tool_result


def test_model_may_search_an_earlier_date_named_in_the_question():
    search_fn, calls = recorder([HIT])
    model = ScriptedModel(call(query="q", as_of="2021-06-01"), AIMessage(content="ok [NEW | clause 1.7]"))
    ask(model, search_fn, [], "In June 2021?", date(2026, 12, 27))
    assert calls[0][1] == date(2021, 6, 1)


def test_a_date_fixed_by_the_user_cannot_be_overridden():
    search_fn, calls = recorder([HIT])
    model = ScriptedModel(call(query="q", as_of="2021-06-01"), AIMessage(content="ok [NEW | clause 1.7]"))
    ask(model, search_fn, [], "q", date(2024, 1, 1), fixed_date=True)
    assert calls[0][1] == date(2024, 1, 1)


def test_tool_reports_an_unreadable_date_and_an_empty_result():
    search_fn, calls = recorder([])
    model = ScriptedModel(call(query="q", as_of="June"), call(query="q"), AIMessage(content="Nothing found."))
    answer = ask(model, search_fn, [], "q", date(1980, 1, 1))
    first, second = [m.content for m in model.seen[2] if isinstance(m, ToolMessage)]
    assert "YYYY-MM-DD" in first and "no rule in force on 1980-01-01" in second
    assert answer.warnings == []


def test_unchecked_history_is_marked_for_the_model():
    search_fn, _ = recorder([SearchHit("C", "2", "text", 0.5, False)])
    model = ScriptedModel(call(query="q"), AIMessage(content="x [C | clause 2]"))
    ask(model, search_fn, [], "q", date(2026, 1, 1))
    assert "history not checked" in model.seen[1][-1].content
