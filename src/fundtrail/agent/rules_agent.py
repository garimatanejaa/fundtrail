"""A LangGraph loop: the model searches the rules, then answers with citations."""
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import tool
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from fundtrail.agent.checks import unsupported
from fundtrail.rules.domain.validity import Relation
from fundtrail.rules.infrastructure.postgres import SearchHit

SYSTEM = """You answer questions about SEBI rules for Indian mutual funds.

- Always call search_rules before stating a rule. Use only what it returns.
- The question is asked as of {as_of}. If it names another date or period, pass that date as as_of.
- Cite every rule exactly as the results label it: [circular number | clause N].
- When a result lists circulars it replaced, say so in one line.
- When a result you rely on is marked "history not checked", say it may have been changed since.
- If the results do not answer the question, say you could not find it. Do not fill the gap from memory.
- Give facts only. Never advise buying, selling or holding anything.
- If the question is not about mutual fund rules, say this tool only covers those, without searching.
- Answer in plain English, in a few sentences."""


@dataclass
class Answer:
    text: str
    hits: list[SearchHit]
    warnings: list[str]


def _describe(hit: SearchHit, relations: list[Relation]) -> str:
    replaced = [r.target for r in relations
                if r.checked and r.kind == "replaces" and r.source == hit.circular_number]
    lines = [f"[{hit.circular_number} | clause {hit.clause_no}]"
             + ("" if hit.checked else " (history not checked)")]
    if replaced:
        lines.append(f"This circular replaced: {', '.join(replaced)}")
    return "\n".join([*lines, hit.text])


def ask(model, search_fn: Callable[[str, date], list[SearchHit]], relations: list[Relation],
        question: str, as_of: date, fixed_date: bool = False) -> Answer:
    found: list[SearchHit] = []

    @tool
    def search_rules(query: str, as_of: str = "") -> str:
        """Search SEBI mutual fund clauses in force on a date (YYYY-MM-DD, empty for the asked date)."""
        day = default
        if as_of and not fixed_date:
            try:
                day = date.fromisoformat(as_of)
            except ValueError:
                return f"as_of must be YYYY-MM-DD, not {as_of!r}"
        hits = search_fn(query, day)
        if not hits:
            return f"no rule in force on {day}"
        found.extend(hits)
        return "\n\n".join(_describe(hit, relations) for hit in hits)

    default = as_of
    bound = model.bind_tools([search_rules])
    graph = StateGraph(MessagesState)
    graph.add_node("model", lambda state: {"messages": [bound.invoke(state["messages"])]})
    graph.add_node("tools", ToolNode([search_rules]))
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", tools_condition)
    graph.add_edge("tools", "model")

    messages = [SystemMessage(SYSTEM.format(as_of=as_of)), HumanMessage(question)]
    state = graph.compile().invoke({"messages": messages}, {"recursion_limit": 12})
    text = state["messages"][-1].text
    return Answer(str(text), found, unsupported(str(text), found))
