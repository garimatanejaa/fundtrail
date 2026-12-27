import hashlib
import io
from datetime import date

import pandas as pd

from fundtrail.rules.infrastructure import dataset
from fundtrail.rules.infrastructure.dataset import download, load_corpus, load_lineage


def test_keeps_only_mutual_fund_circulars(tmp_path):
    rows = [("A", "IMD", "Fees"), ("B", "CFD", "Mutual Fund units"),
            ("C", "CFD", "Takeovers"), ("D", "CFD", "Mutual fund and portfolio manager")]
    frame = pd.DataFrame(rows, columns=["circular_number", "issuing_department", "subject"])
    frame["issue_date"], frame["source_url"], frame["text"] = "2024-01-31", "u", "1. X"
    frame.to_parquet(tmp_path / "c.parquet")
    loaded = load_corpus(tmp_path / "c.parquet")
    assert [c.number for c, _ in loaded] == ["A", "B"]
    assert loaded[0][0].issued_on == date(2024, 1, 31)


def test_missing_link_and_subject_become_empty_text(tmp_path):
    frame = pd.DataFrame({"circular_number": ["A"], "issuing_department": ["IMD"],
                          "subject": [None], "issue_date": ["2024-01-31"],
                          "source_url": [float("nan")], "text": ["1. X"]})
    frame.to_parquet(tmp_path / "c.parquet")
    circular, _ = load_corpus(tmp_path / "c.parquet")[0]
    assert (circular.url, circular.title) == ("", "")


def test_reads_lineage_rows(tmp_path):
    pd.DataFrame({"source_circular": ["B"], "relation": ["supersedes"],
                  "target_circular": ["A"]}).to_parquet(tmp_path / "l.parquet")
    assert load_lineage(tmp_path / "l.parquet") == [("B", "supersedes", "A")]


def test_a_stalled_download_times_out(monkeypatch, tmp_path):
    seen = []

    def urlopen(url, timeout=None):
        seen.append(timeout)
        return io.BytesIO(b"data")

    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    monkeypatch.setattr(dataset, "CHECKSUMS",
                        {n: hashlib.sha256(b"data").hexdigest() for n in dataset.CHECKSUMS})
    download(tmp_path)
    assert seen == [60, 60, 60]
    assert (tmp_path / "corpus.parquet").read_bytes() == b"data"
