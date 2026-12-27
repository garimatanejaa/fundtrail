import hashlib
import io
import sys
from datetime import date

import pytest

from fundtrail import backend, cli
from fundtrail.rules.domain.clause import Circular
from fundtrail.rules.infrastructure import dataset
from fundtrail.rules.infrastructure.store import ClauseStore


def test_fetch_command_reads_the_list_in_the_home_folder(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("FUNDTRAIL_HOME", str(tmp_path))
    (tmp_path / "urls.txt").write_text("# note\nhttps://example.test/a\n")
    seen = []
    monkeypatch.setattr(cli, "fetch", lambda urls, manifest, pdfs: seen.extend(urls) or 1)
    monkeypatch.setattr(sys, "argv", ["fundtrail", "fetch"])
    cli.main()
    assert seen == ["https://example.test/a"]


def serve_files(monkeypatch, content: bytes):
    calls = []

    def urlopen(url, timeout=None):
        calls.append(url)
        return io.BytesIO(content)

    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    monkeypatch.setattr(dataset, "CHECKSUMS",
                        {name: hashlib.sha256(b"whole").hexdigest() for name in dataset.CHECKSUMS})
    return calls


def test_a_cut_off_download_is_not_kept(monkeypatch, tmp_path):
    serve_files(monkeypatch, b"who")
    with pytest.raises(OSError):
        dataset.download(tmp_path)
    assert not (tmp_path / "corpus.parquet").exists()


def test_a_damaged_file_is_fetched_again_and_a_good_one_is_not(monkeypatch, tmp_path):
    calls = serve_files(monkeypatch, b"whole")
    (tmp_path / "corpus.parquet").write_bytes(b"who")
    dataset.download(tmp_path)
    assert (tmp_path / "corpus.parquet").read_bytes() == b"whole"
    dataset.download(tmp_path)
    assert len(calls) == 3


class Embedder:
    def __init__(self):
        self.done = 0

    def embed_documents(self, texts):
        self.done += 1
        return [[1.0] + [0.0] * 767 for _ in texts]

    def embed_query(self, text):
        return [1.0] + [0.0] * 767


def test_a_circular_whose_text_changed_is_read_again(tmp_path):
    relations = tmp_path / "r.yaml"
    relations.write_text("relations: []\n")
    store, embedder = ClauseStore(tmp_path / "f.db"), Embedder()
    circular = Circular("C-1", "T", date(2024, 1, 1), "u")
    for text in ("1. Old rule.", "1. Old rule.", "1. New rule."):
        backend.setup(store, embedder, lambda: [(circular, text)], relations, lambda e: None)
    assert embedder.done == 2
    assert store.search([1.0] + [0.0] * 767, 1)[0].text.endswith("New rule.")


def test_a_database_from_before_fingerprints_is_upgraded(tmp_path):
    import sqlite3

    with sqlite3.connect(tmp_path / "f.db") as conn:
        conn.execute("create table circulars (number text primary key, title text not null,"
                     " issued_on text not null, url text not null)")
    store = ClauseStore(tmp_path / "f.db")
    store.create_schema()
    assert store.fingerprint("C-1") is None
