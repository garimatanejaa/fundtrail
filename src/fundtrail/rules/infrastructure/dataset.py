import hashlib
import shutil
import urllib.request
from datetime import date
from pathlib import Path

import pandas as pd

from fundtrail.rules.domain.clause import Circular

REVISION = "421b59bf7460c548983f33df5e42ceefebb023df"
BASE = f"https://huggingface.co/datasets/opnsrcntrbtrian/sebi-circulars/resolve/{REVISION}"
FILES = ("corpus/corpus.parquet", "lineage/lineage.parquet", "golden_v7/golden_v7.parquet")
# SHA-256 of each file at that revision.
CHECKSUMS = {
    "corpus.parquet": "311b73ed0bf342940e02a0b7edf752024681d7a4902ab0deda1996b16ad03c04",
    "lineage.parquet": "255739610423ec450918b48251637e2fd084b7de3e937eafdb4a9c269b1c6950",
    "golden_v7.parquet": "c329471e629c90e3f7947051398fc3cb04eed83ed687c9e0cd8581068a9c045e",
}
MAX_TITLE = 300


def _intact(path: Path) -> bool:
    return path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == CHECKSUMS[path.name]


def download(dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    for file in FILES:
        target = dest / Path(file).name
        if _intact(target):
            continue
        partial = target.with_suffix(".part")
        with urllib.request.urlopen(f"{BASE}/{file}", timeout=60) as reply, partial.open("wb") as out:
            shutil.copyfileobj(reply, out)
        # A connection closed early ends the copy without an error, so check what arrived.
        if hashlib.sha256(partial.read_bytes()).hexdigest() != CHECKSUMS[target.name]:
            partial.unlink()
            raise OSError(f"{target.name} did not arrive whole")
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
