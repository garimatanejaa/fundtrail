import pytest

from fundtrail.research.infrastructure.cache import Cache


@pytest.fixture
def cache(tmp_path):
    return Cache(tmp_path / "c.db")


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


def test_works_without_a_database(tmp_path):
    (tmp_path / "file").write_text("not a folder")
    assert Cache(tmp_path / "file" / "c.db").get("k", 12, lambda: 5) == 5
