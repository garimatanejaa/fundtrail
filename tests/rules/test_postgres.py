from datetime import date

import psycopg
import pytest

from fundtrail.rules.domain.clause import Circular, Clause
from fundtrail.rules.infrastructure.postgres import ClauseStore

pytestmark = pytest.mark.integration

SERVER = "postgresql://postgres:postgres@localhost:5433"


@pytest.fixture
def store():
    with psycopg.connect(f"{SERVER}/postgres", autocommit=True) as admin:
        admin.execute("drop database if exists fundtrail_test with (force)")
        admin.execute("create database fundtrail_test")
    store = ClauseStore(f"{SERVER}/fundtrail_test")
    store.create_schema()
    yield store
    with psycopg.connect(f"{SERVER}/postgres", autocommit=True) as admin:
        admin.execute("drop database fundtrail_test with (force)")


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
