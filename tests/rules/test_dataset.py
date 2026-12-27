from datetime import date

import pandas as pd

from asof.rules.infrastructure.dataset import load_corpus


def test_keeps_only_mutual_fund_circulars(tmp_path):
    rows = [("A", "IMD", "Fees"), ("B", "CFD", "Mutual Fund units"),
            ("C", "CFD", "Takeovers"), ("D", "CFD", "Mutual fund and portfolio manager")]
    frame = pd.DataFrame(rows, columns=["circular_number", "issuing_department", "subject"])
    frame["issue_date"], frame["source_url"], frame["text"] = "2024-01-31", "u", "1. X"
    frame.to_parquet(tmp_path / "c.parquet")
    loaded = load_corpus(tmp_path / "c.parquet")
    assert [c.number for c, _ in loaded] == ["A", "B"]
    assert loaded[0][0].issued_on == date(2024, 1, 31)
