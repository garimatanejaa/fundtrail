import threading
from datetime import date

import pytest

from fundtrail.rules.domain.clause import Circular, Clause
from fundtrail.rules.infrastructure.store import ClauseStore


@pytest.fixture
def store(tmp_path):
    store = ClauseStore(tmp_path / "t.db")
    store.create_schema()
    return store


def test_save_twice_then_search(store):
    circular = Circular("C-1", "T", date(2024, 1, 1), "https://example.test")
    clauses = [Clause("1", (), "expense"), Clause("2", (), "exit load")]
    vectors = [[1.0] + [0.0] * 767, [0.0, 1.0] + [0.0] * 766]
    store.save(circular, clauses, vectors)
    store.save(circular, clauses, vectors)
    hits = store.search(vectors[1], k=10)
    assert [h.clause_no for h in hits] == ["2", "1"]
    assert store.exists("C-1", "2")
    assert not store.exists("C-1", "9")
    assert store.exists("C-1")
    assert not store.exists("C-9")


def test_search_only_returns_clauses_in_force(store):
    circular = Circular("C-1", "T", date(2024, 1, 1), "u")
    vectors = [[1.0] + [0.0] * 767, [0.0, 1.0] + [0.0] * 766]
    store.save(circular, [Clause("1", (), "a"), Clause("2", (), "b")], vectors)
    store.set_validity([("C-1", "1", date(2024, 1, 1), date(2025, 1, 1), True),
                        ("C-1", "2", date(2025, 1, 1), None, False)])
    on = lambda d: [h.clause_no for h in store.search(vectors[0], 10, as_of=d)]
    assert on(date(2024, 12, 31)) == ["1"]
    assert on(date(2025, 1, 1)) == ["2"]
    assert on(date(2023, 1, 1)) == []
    assert len(store.search(vectors[0], 10)) == 2
    assert [h.checked for h in store.search(vectors[0], 10)] == [True, False]
    assert store.clause_keys() == [("C-1", "1", date(2024, 1, 1)), ("C-1", "2", date(2024, 1, 1))]


def test_equally_close_clauses_come_in_a_fixed_order(store):
    vector = [1.0] + [0.0] * 767
    for number in ("C-2", "C-1"):
        store.save(Circular(number, "T", date(2024, 1, 1), "u"), [Clause("1", (), "a")], [vector])
    assert [h.circular_number for h in store.search(vector, 10)] == ["C-1", "C-2"]


def test_reads_circular_details(store):
    store.save(Circular("C-1", "T", date(2024, 1, 1), "u"), [Clause("1", (), "a")], [[0.0] * 768])
    assert store.circulars(["C-1", "none"]) == {"C-1": ("T", date(2024, 1, 1), "u")}


def test_second_writer_waits_instead_of_failing(tmp_path):
    first, second = ClauseStore(tmp_path / "t.db"), ClauseStore(tmp_path / "t.db")
    first.create_schema()
    second.create_schema()
    threads = [
        threading.Thread(target=store.save, args=(
            Circular(number, "T", date(2024, 1, 1), "u"), [Clause("1", (), "a")], [[1.0] + [0.0] * 767]))
        for store, number in ((first, "C-1"), (second, "C-2"))
    ]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert first.exists("C-1") and first.exists("C-2")
