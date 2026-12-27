from datetime import date

import pytest

from fundtrail.rules.application.relations import apply_relations, load_relations
from fundtrail.rules.domain.validity import Relation


class FakeStore:
    def __init__(self):
        self.rows = []

    def clause_keys(self):
        return [("C-1", "1", date(2024, 1, 1)), ("C-2", "1", date(2025, 1, 1))]

    def set_validity(self, rows):
        self.rows = rows

    def to(self, number):
        return next(r[3] for r in self.rows if r[0] == number)


@pytest.fixture
def fake_store():
    return FakeStore()


def test_relation_matching_nothing_is_an_error(fake_store):
    for bad in [Relation("NOPE", "replaces", "C-1", checked=True),
                Relation("C-2", "replaces", "C-1", ("99",), checked=True)]:
        with pytest.raises(ValueError, match="NOPE|99"):
            apply_relations(fake_store, [bad], set())


def test_unknown_reviewed_circular_is_an_error(fake_store):
    with pytest.raises(ValueError, match="C-9"):
        apply_relations(fake_store, [], {"C-9"})


def test_applying_without_a_relation_restores_dates(fake_store):
    assert apply_relations(fake_store, [Relation("C-2", "replaces", "C-1", checked=True)], set()) == 1
    assert fake_store.to("C-1") == date(2025, 1, 1)
    apply_relations(fake_store, [], set())
    assert fake_store.to("C-1") is None


def test_reviewed_circulars_are_marked(fake_store):
    apply_relations(fake_store, [], {"C-2"})
    assert [r[4] for r in fake_store.rows] == [False, True]


def test_load_relations(tmp_path):
    path = tmp_path / "r.yaml"
    path.write_text("reviewed: [C-2]\nrelations:\n"
                    "  - {source: C-2, kind: replaces, target: C-1, clauses: ['1.10'], checked: true}\n"
                    "  - {source: C-2, kind: starts, target: C-2, date: 2025-04-01}\n")
    relations, reviewed = load_relations(path)
    assert reviewed == {"C-2"}
    assert relations == [
        Relation("C-2", "replaces", "C-1", ("1.10",), None, "", True),
        Relation("C-2", "starts", "C-2", (), date(2025, 4, 1), "", False),
    ]


@pytest.mark.parametrize("entry", [
    "{source: C-2, kind: replace, target: C-1}",
    "{source: C-2, kind: starts, target: C-2}",
    "{source: C-2, kind: replaces, target: C-1, clauses: [1.10]}",
    "{source: C-2, kind: replaces, target: C-1, checked: 'no'}",
])
def test_bad_relation_is_rejected(tmp_path, entry):
    path = tmp_path / "r.yaml"
    path.write_text(f"relations:\n  - {entry}\n")
    with pytest.raises(ValueError, match="C-2"):
        load_relations(path)


def test_empty_file_has_no_relations(tmp_path):
    path = tmp_path / "r.yaml"
    path.write_text("reviewed: []\nrelations: []\n")
    assert load_relations(path) == ([], set())
