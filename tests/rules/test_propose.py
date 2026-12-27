from datetime import date

import pytest

from fundtrail.rules.application.propose import effective_date, propose, unreplaced, write_proposals
from fundtrail.rules.application.relations import load_relations
from fundtrail.rules.domain.clause import Circular


def mc(number, year):
    return Circular(number, "Master Circular for Mutual Funds", date(year, 1, 1), "")


@pytest.mark.parametrize("sentence, day", [
    ("This circular shall come into effect from September 01, 2026.", date(2026, 9, 1)),
    ("the provisions shall be applicable with effect from May 01, 2023", date(2023, 5, 1)),
    ("shall now come into effect from July 15, 2026.", date(2026, 7, 15)),
    ("The circular shall come into force with effect from 1st April, 2025.", date(2025, 4, 1)),
])
def test_reads_effective_dates(sentence, day):
    assert effective_date(sentence)[0] == day


def test_each_master_circular_replaces_the_one_before():
    found = propose([(mc("M2", 2024), ""), (mc("M1", 2023), "")], [])
    assert [(r.source, r.kind, r.target, r.checked) for r in found] == [("M2", "replaces", "M1", False)]


def test_lineage_pointing_backwards_in_time_is_dropped():
    pair = [(mc("M1", 2023), ""), (Circular("X", "Other", date(2020, 1, 1), ""), "")]
    assert propose(pair, [("X", "supersedes", "M1")]) == []


def test_later_start_date_is_proposed_for_ordinary_circulars_only():
    text = "3. This circular shall come into\neffect from April 1, 2025."
    ordinary = Circular("X", "Other", date(2025, 1, 1), "")
    found = propose([(ordinary, text), (mc("M1", 2024), text)], [])
    assert [(r.kind, r.target, r.on) for r in found] == [("starts", "X", date(2025, 4, 1))]


def test_proposals_can_be_read_back(tmp_path):
    found = propose([(mc("M2", 2024), ""), (mc("M1", 2023), "")], [])
    write_proposals(found, tmp_path / "p.yaml")
    assert load_relations(tmp_path / "p.yaml") == (found, set())


def test_master_circular_states_its_own_start_date():
    text = ("Rule X shall be effective from June 1, 2024. "
            "This Master Circular shall come into force with effect from April 01, 2026.")
    master = Circular("M", "Master Circular for Mutual Funds", date(2026, 3, 20), "")
    found = propose([(master, text)], [])
    assert [(r.kind, r.target, r.on, r.clauses) for r in found] == [
        ("starts", "M", date(2026, 4, 1), ())]


@pytest.mark.parametrize("sentence", [
    "The guidelines shall now come into effect from July 15, 2025.",
    "All provisions of this circular except paragraph 3 shall be applicable from July 1, 2025.",
    "Paragraph 4 of this circular shall be effective from July 1, 2025.",
    "The timeline in this circular is extended and applicable from July 1, 2025.",
])
def test_unclear_start_date_cannot_be_applied_as_written(sentence):
    found = propose([(Circular("X", "Other", date(2025, 1, 1), ""), sentence)], [])
    assert [(r.clauses, r.evidence.startswith("CHECK")) for r in found] == [(("FILL IN",), True)]


def test_amendment_cannot_be_applied_without_clauses():
    pair = [(Circular("A", "a", date(2025, 1, 1), ""), ""), (Circular("B", "b", date(2024, 1, 1), ""), "")]
    assert propose(pair, [("A", "amends", "B")])[0].clauses == ("FILL IN",)


def test_lists_older_circulars_nothing_replaces():
    circulars = [(mc("M", 2025), ""), (Circular("OLD", "a", date(2024, 1, 1), ""), ""),
                 (Circular("GONE", "b", date(2024, 1, 1), ""), ""),
                 (Circular("NEW", "c", date(2026, 1, 1), ""), "")]
    found = propose(circulars, [("M", "supersedes", "GONE")])
    assert [c.number for c in unreplaced([c for c, _ in circulars], found)] == ["OLD"]
