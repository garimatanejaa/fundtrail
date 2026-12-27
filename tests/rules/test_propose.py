from datetime import date

import pytest

from fundtrail.rules.application.propose import effective_date, propose, write_proposals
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
