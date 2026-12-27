from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd
import yaml


@dataclass(frozen=True)
class ClauseRef:
    circular_number: str
    clause_no: str | None  # None matches any clause of the circular

    def matches(self, hit) -> bool:
        return (hit.circular_number == self.circular_number
                and self.clause_no in (None, hit.clause_no))


@dataclass(frozen=True)
class GoldenItem:
    question: str
    as_of: date
    correct: tuple[ClauseRef, ...]
    superseded: tuple[ClauseRef, ...]


@dataclass(frozen=True)
class Report:
    hit_rate: float
    mrr: float
    superseded_top1: float


def evaluate(items: list[GoldenItem], search_fn, exists, k: int = 10) -> Report:
    if not items:
        raise ValueError("the golden set is empty")
    for item in items:
        for ref in (*item.correct, *item.superseded):
            if not exists(ref.circular_number, ref.clause_no):
                raise ValueError(f"not in the database: {ref.circular_number} {ref.clause_no}")

    hits = reciprocal = superseded = 0.0
    for item in items:
        results = search_fn(item.question, item.as_of, k)
        rank = next((i for i, h in enumerate(results, start=1)
                     if any(r.matches(h) for r in item.correct)), None)
        if rank:
            hits += 1
            reciprocal += 1 / rank
        if results and any(r.matches(results[0]) for r in item.superseded):
            superseded += 1
    total = len(items)
    return Report(hits / total, reciprocal / total, superseded / total)


def load_golden(path: Path) -> list[GoldenItem]:
    def refs(entries):
        return tuple(
            ClauseRef(e["circular"], None if e.get("clause") is None else str(e["clause"]))
            for e in entries or []
        )

    return [
        GoldenItem(row["question"], date.fromisoformat(str(row["as_of"])),
                   refs(row["correct"]), refs(row.get("superseded")))
        for row in yaml.safe_load(path.read_text(encoding="utf-8")) or []
    ]


def load_dataset_golden(path: Path, known: Callable[[str], bool]) -> list[GoldenItem]:
    """Circular-level questions from the dataset, limited to circulars we hold."""
    def refs(numbers):
        numbers = [] if numbers is None else numbers
        return tuple(ClauseRef(str(n), None) for n in numbers if known(str(n)))

    items = []
    for row in pd.read_parquet(path).itertuples():
        correct = refs(row.relevant_circulars)
        if not correct:
            continue
        as_of = date.fromisoformat(row.as_of[:10]) if isinstance(row.as_of, str) else date.today()
        items.append(GoldenItem(row.query, as_of, correct, refs(row.must_not_cite)))
    return items
