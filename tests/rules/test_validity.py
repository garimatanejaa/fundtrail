from datetime import date

from fundtrail.rules.domain.validity import Relation, Validity, validity

ISSUED = {"OLD": date(2024, 1, 1), "NEW": date(2025, 1, 1), "ADD": date(2025, 2, 1)}


def rel(kind, target, source="NEW", clauses=(), on=None, checked=True):
    return Relation(source, kind, target, clauses, on, "", checked)


def test_unrelated_clause_runs_from_issue_date():
    assert validity("OLD", "1", ISSUED, []) == Validity(date(2024, 1, 1), None)


def test_replaced_from_when_the_source_starts():
    relations = [rel("replaces", "OLD"), rel("starts", "NEW", on=date(2025, 4, 1))]
    assert validity("OLD", "1", ISSUED, relations).effective_to == date(2025, 4, 1)


def test_clause_level_relation_covers_sub_clauses_only():
    relations = [rel("replaces", "OLD", clauses=("10.5",))]
    ended = {c for c in ["10.5", "10.5.1", "10.5~2", "10.50", "10.5#2"]
             if validity("OLD", c, ISSUED, relations).effective_to}
    assert ended == {"10.5", "10.5.1", "10.5~2"}


def test_deferral_moves_only_the_named_clauses():
    relations = [rel("starts", "NEW", "ADD", ("5.9",), date(2025, 7, 15))]
    assert validity("NEW", "5.9.1", ISSUED, relations).effective_from == date(2025, 7, 15)
    assert validity("NEW", "6", ISSUED, relations).effective_from == date(2025, 1, 1)


def test_replaced_before_it_started_is_never_in_force():
    relations = [rel("starts", "OLD", on=date(2025, 6, 1)),
                 rel("replaces", "OLD", on=date(2025, 3, 1))]
    v = validity("OLD", "1", ISSUED, relations)
    assert v.effective_to <= v.effective_from


def test_unchecked_relations_are_ignored():
    relations = [rel("replaces", "OLD", checked=False)]
    assert validity("OLD", "1", ISSUED, relations).effective_to is None
