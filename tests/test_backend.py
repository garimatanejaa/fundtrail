import io
import json
import subprocess
import sys
import textwrap
import time
import urllib.error
from datetime import date

import pytest
from fastapi.testclient import TestClient

from fundtrail import backend
from fundtrail.rules.domain.clause import Circular
from fundtrail.rules.infrastructure.store import ClauseStore
from fundtrail.web.api import create_app

CORPUS = [(Circular(f"C-{i}", "T", date(2024, 1, 1), "u"), f"1. Rule number {i} applies.")
          for i in (1, 2, 3)]
NO_RELATIONS = "relations: []\n"


class Embedder:
    def __init__(self, fail_after: int | None = None):
        self.done, self.fail_after = [], fail_after

    def embed_documents(self, texts):
        if len(self.done) == self.fail_after:
            raise RuntimeError("stopped")
        self.done.append(texts)
        return [[1.0] + [0.0] * 767 for _ in texts]

    def embed_query(self, text):
        return [1.0] + [0.0] * 767


@pytest.fixture
def parts(tmp_path):
    relations = tmp_path / "relations.yaml"
    relations.write_text(NO_RELATIONS)
    return ClauseStore(tmp_path / "a b" / "f.db"), relations


def test_setup_indexes_each_circular_once(parts):
    store, relations = parts
    embedder, events = Embedder(), []
    backend.setup(store, embedder, lambda: CORPUS, relations, events.append)
    backend.setup(store, embedder, lambda: CORPUS, relations, events.append)
    assert len(embedder.done) == 3
    assert {"event": "step", "name": "index", "done": 3, "total": 3} in events
    assert [e["name"] for e in events][:2] == ["model", "circulars"]


def test_interrupted_setup_keeps_what_was_finished(parts):
    store, relations = parts
    with pytest.raises(RuntimeError):
        backend.setup(store, Embedder(fail_after=2), lambda: CORPUS, relations, lambda e: None)
    assert store.exists("C-1") and store.exists("C-2") and not store.exists("C-3")
    rest = Embedder()
    backend.setup(store, rest, lambda: CORPUS, relations, lambda e: None)
    assert len(rest.done) == 1


def test_setup_applies_the_reviewed_dates(parts):
    store, relations = parts
    relations.write_text("relations:\n- kind: starts\n  source: C-1\n  target: C-1\n"
                         "  date: 2025-04-01\n  checked: true\n")
    backend.setup(store, Embedder(), lambda: CORPUS, relations, lambda e: None)
    assert "C-1" not in [h.circular_number for h in store.search([1.0] + [0.0] * 767, 10, date(2024, 6, 1))]


def test_a_failed_download_ends_in_one_readable_error(parts):
    store, relations = parts

    def offline():
        raise urllib.error.URLError("no network")

    out = io.StringIO()
    code = backend.run(store, Embedder(), offline, relations, {}, stdin=None, out=out)
    events = [json.loads(line) for line in out.getvalue().splitlines()]
    assert code == 1
    assert [e["event"] for e in events].count("error") == 1
    assert "internet" in events[-1]["message"]


def test_requests_need_the_token_when_one_is_set():
    client = TestClient(create_app(None, None, [], token="s3cret"), base_url="http://127.0.0.1")
    assert client.get("/health").status_code == 401
    assert client.get("/health", headers={"x-fundtrail-token": "wrong"}).status_code == 401
    assert client.get("/health", headers={"x-fundtrail-token": "s3cret"}).status_code == 200
    open_client = TestClient(create_app(None, None, []), base_url="http://127.0.0.1")
    assert open_client.get("/health").status_code == 200


CHILD = textwrap.dedent("""
    import sys, time
    from datetime import date
    from pathlib import Path
    from fundtrail import backend
    from fundtrail.rules.domain.clause import Circular
    from fundtrail.rules.infrastructure.store import ClauseStore

    class Embedder:
        def embed_documents(self, texts):
            return [[1.0] + [0.0] * 767 for _ in texts]
        def embed_query(self, text):
            return [1.0] + [0.0] * 767

    def corpus():
        time.sleep(float(sys.argv[2]))
        return [(Circular("C-1", "T", date(2024, 1, 1), "u"), "1. A rule.")]

    relations = Path(sys.argv[1]) / "r.yaml"
    relations.write_text("relations: []\\n")
    sys.exit(backend.run(ClauseStore(Path(sys.argv[1]) / "f.db"), Embedder(), corpus, relations, {}))
""")


def start(tmp_path, delay):
    return subprocess.Popen([sys.executable, "-c", CHILD, str(tmp_path), str(delay)],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)


def test_reports_its_port_and_ends_when_the_app_goes_away(tmp_path):
    process = start(tmp_path, 0)
    try:
        for line in process.stdout:
            event = json.loads(line)  # nothing but events may reach stdout
            if event["event"] == "ready":
                break
        import httpx
        assert httpx.get(f"http://127.0.0.1:{event['port']}/health").status_code == 200
        process.stdin.close()
        assert process.wait(timeout=5) == 0
    finally:
        process.kill()


def test_ends_during_setup_when_the_app_goes_away(tmp_path):
    process = start(tmp_path, 60)
    try:
        process.stdout.readline()
        time.sleep(0.5)
        process.stdin.close()
        assert process.wait(timeout=5) == 0
    finally:
        process.kill()
