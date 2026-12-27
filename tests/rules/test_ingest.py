from datetime import date

import pytest

from fundtrail.rules.application.ingest import add_pdf, read_manifest
from fundtrail.rules.domain.clause import Circular

CIRCULAR = Circular("C-1", "T", date(2024, 1, 1), "https://example.test")
TWO = lambda p: "1. First\n2. Second\n"


class FakeStore:
    def __init__(self):
        self.saved = []

    def save(self, circular, clauses, embeddings, fingerprint=""):
        self.saved.append((circular, clauses, embeddings))

    def exists(self, number, clause_no=None):
        return any(c.number == number for c, _, _ in self.saved)


class FakeEmbedder:
    def embed_documents(self, texts):
        return [[0.0] for _ in texts]


@pytest.fixture
def store():
    return FakeStore()


@pytest.fixture
def manifest(tmp_path):
    return tmp_path / "manifest.csv"


@pytest.fixture
def args(tmp_path, manifest, store):
    pdf = tmp_path / "in.pdf"
    pdf.write_bytes(b"%PDF")
    return (pdf, CIRCULAR, manifest, tmp_path / "pdfs", store, FakeEmbedder())


def test_add_pdf_saves_and_records_it(args, manifest, store):
    assert add_pdf(*args, extract=TWO) == 2
    assert read_manifest(manifest) == [(CIRCULAR, "C_1.pdf")]
    assert (args[3] / "C_1.pdf").read_bytes() == b"%PDF"


def test_existing_number_is_refused(args, manifest):
    add_pdf(*args, extract=TWO)
    with pytest.raises(ValueError, match="C-1"):
        add_pdf(*args, extract=TWO)
    add_pdf(*args, extract=TWO, replace=True)
    assert len(read_manifest(manifest)) == 1


def test_no_clauses_is_an_error(args, manifest, store):
    with pytest.raises(ValueError, match="C-1"):
        add_pdf(*args, extract=lambda p: "Dear Sir")
    assert store.saved == []
    assert read_manifest(manifest) == []
