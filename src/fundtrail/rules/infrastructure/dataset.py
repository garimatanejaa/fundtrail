import shutil
import urllib.request
from datetime import date
from pathlib import Path

import pandas as pd

from fundtrail.rules.domain.clause import Circular

REVISION = "421b59bf7460c548983f33df5e42ceefebb023df"
BASE = f"https://huggingface.co/datasets/opnsrcntrbtrian/sebi-circulars/resolve/{REVISION}"
FILES = ("corpus/corpus.parquet", "lineage/lineage.parquet", "golden_v7/golden_v7.parquet")
MAX_TITLE = 300


def download(dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    for file in FILES:
        target = dest / Path(file).name
        if target.exists():
            continue
        partial = target.with_suffix(".part")
        with urllib.request.urlopen(f"{BASE}/{file}", timeout=60) as reply, partial.open("wb") as out:
            shutil.copyfileobj(reply, out)
        partial.replace(target)


def _text(value) -> str:
    return value if isinstance(value, str) else ""  # missing values arrive as None or NaN


def load_corpus(path: Path) -> list[tuple[Circular, str]]:
    frame = pd.read_parquet(path)
    subject = frame["subject"].fillna("").str.lower()
    keep = (frame["issuing_department"] == "IMD") | (
        subject.str.contains("mutual fund") & ~subject.str.contains("portfolio manager")
    )
    return [
        (
            Circular(row.circular_number, _text(row.subject)[:MAX_TITLE],
                     date.fromisoformat(str(row.issue_date)[:10]), _text(row.source_url)),
            row.text,
        )
        for row in frame[keep].itertuples()
    ]


def load_lineage(path: Path) -> list[tuple[str, str, str]]:
    frame = pd.read_parquet(path)
    return list(zip(frame["source_circular"], frame["relation"], frame["target_circular"]))
