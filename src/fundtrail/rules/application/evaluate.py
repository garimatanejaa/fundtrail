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
    superseded_any: float  # of questions that list one, share with any in the top k


def evaluate(items: list[GoldenItem], search_fn, exists, k: int = 10) -> Report:
    if not items:
        raise ValueError("the golden set is empty")
    for item in items:
        for ref in (*item.correct, *item.superseded):
            if not exists(ref.circular_number, ref.clause_no):
                raise ValueError(f"not in the database: {ref.circular_number} {ref.clause_no}")

    hits = reciprocal = superseded = listed = found = 0.0
    for item in items:
        results = search_fn(item.question, item.as_of, k)
        rank = next((i for i, h in enumerate(results, start=1)
                     if any(r.matches(h) for r in item.correct)), None)
        if rank:
            hits += 1
            reciprocal += 1 / rank
        if results and any(r.matches(results[0]) for r in item.superseded):
            superseded += 1
        if item.superseded:
            listed += 1
            found += any(r.matches(h) for h in results for r in item.superseded)
    total = len(items)
    return Report(hits / total, reciprocal / total, superseded / total,
                  found / listed if listed else 0.0)


def load_golden(path: Path) -> list[GoldenItem]:
    def refs(entries, question):
        for entry in entries or []:
            if not isinstance(entry.get("clause"), str):
                raise ValueError(f"{question!r}: every clause must be a quoted string, such as \"1.10\"")
        return tuple(ClauseRef(e["circular"], e["clause"]) for e in entries or [])

    items = []
    for row in yaml.safe_load(path.read_text(encoding="utf-8")) or []:
        question = row["question"]
        correct = refs(row.get("correct"), question)
        if not correct:
            raise ValueError(f"{question!r}: no correct clause given")
        items.append(GoldenItem(question, date.fromisoformat(str(row["as_of"])), correct,
                                refs(row.get("superseded"), question)))
    return items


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
