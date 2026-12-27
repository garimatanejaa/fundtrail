import psycopg
import pytest

from fundtrail.research.infrastructure.cache import Cache

pytestmark = pytest.mark.integration

SERVER = "postgresql://postgres:postgres@localhost:5433"


@pytest.fixture
def cache():
    with psycopg.connect(f"{SERVER}/postgres", autocommit=True) as admin:
        admin.execute("drop database if exists fundtrail_cache_test with (force)")
        admin.execute("create database fundtrail_cache_test")
    yield Cache(f"{SERVER}/fundtrail_cache_test")
    with psycopg.connect(f"{SERVER}/postgres", autocommit=True) as admin:
        admin.execute("drop database fundtrail_cache_test with (force)")


def test_fetches_once_while_fresh_then_again_when_old(cache):
    calls = []

    def fetch():
        calls.append(1)
        return {"n": len(calls)}

    assert cache.get("k", 12, fetch) == {"n": 1}
    assert cache.get("k", 12, fetch) == {"n": 1}
    assert cache.get("k", 0, fetch) == {"n": 2}


def test_an_old_copy_serves_when_the_source_is_down(cache):
    cache.get("k", 12, lambda: [1])

    def down():
        raise OSError("offline")

    assert cache.get("k", 0, down) == [1]
    with pytest.raises(OSError):
        cache.get("other", 0, down)


def test_works_without_a_database():
    assert Cache("postgresql://x:x@localhost:1/none").get("k", 12, lambda: 5) == 5
