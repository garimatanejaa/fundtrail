from datetime import date

import pandas as pd
import pytest

from fundtrail.rules.application.evaluate import (ClauseRef, GoldenItem, Report, evaluate,
                                             load_dataset_golden, load_golden)
from fundtrail.rules.application.search import search
from fundtrail.rules.infrastructure.postgres import SearchHit

A, B, OLD = ClauseRef("C-2", "1"), ClauseRef("C-2", "2"), ClauseRef("C-1", "1")
DAY = date(2025, 1, 1)


def hit(ref):
    return SearchHit(ref.circular_number, ref.clause_no, "", 1.0)


def test_metrics():
    items = [GoldenItem("q1", DAY, (A,), (OLD,)), GoldenItem("q2", DAY, (B,), ())]
    results = {"q1": [hit(OLD), hit(A)], "q2": [hit(A)]}
    report = evaluate(items, lambda q, d, k: results[q], lambda c, n: True)
    assert report == Report(hit_rate=0.5, mrr=0.25, superseded_top1=0.5, superseded_any=1.0)


def test_unknown_golden_clause_stops_the_run():
    items = [GoldenItem("q", DAY, (A,), ())]
    with pytest.raises(ValueError, match="C-2"):
        evaluate(items, lambda q, d, k: [], lambda c, n: False)


def test_circular_level_answer_matches_any_clause():
    items = [GoldenItem("q", DAY, (ClauseRef("C-2", None),), ())]
    report = evaluate(items, lambda q, d, k: [hit(B)], lambda c, n: True)
    assert report.hit_rate == 1.0


def test_empty_set_is_an_error():
    with pytest.raises(ValueError):
        evaluate([], lambda q, d, k: [], lambda c, n: True)


def test_load_golden_yaml(tmp_path):
    path = tmp_path / "g.yaml"
    path.write_text("- question: q\n  as_of: 2025-01-01\n"
                    "  correct: [{circular: C-2, clause: '1'}]\n")
    assert load_golden(path) == [GoldenItem("q", DAY, (A,), ())]


def test_load_dataset_golden_skips_unknown_circulars(tmp_path):
    frame = pd.DataFrame({
        "query": ["kept", "skipped"],
        "relevant_circulars": [["C-2", "X"], ["X"]],
        "must_not_cite": [["C-1", "X"], []],
        "as_of": ["2025-01-01", None],
    })
    frame.to_parquet(tmp_path / "g.parquet")
    items = load_dataset_golden(tmp_path / "g.parquet", lambda number: number != "X")
    assert items == [GoldenItem("kept", DAY, (ClauseRef("C-2", None),), (ClauseRef("C-1", None),))]


def test_search_embeds_the_question_and_passes_the_date_only_when_dated():
    class Embedder:
        def embed_query(self, text):
            return [float(len(text))]

    class Store:
        def search(self, embedding, k, as_of=None):
            return [(embedding, k, as_of)]

    assert search("abc", DAY, 5, Store(), Embedder()) == [([3.0], 5, DAY)]
    assert search("abc", DAY, 5, Store(), Embedder(), dated=False) == [([3.0], 5, None)]


@pytest.mark.parametrize("correct", [
    "[]", "[{circular: C-2}]", "[{circular: C-2, clause: 1.10}]",
])
def test_bad_golden_entry_is_rejected(tmp_path, correct):
    path = tmp_path / "g.yaml"
    path.write_text(f"- question: which one\n  as_of: 2025-01-01\n  correct: {correct}\n")
    with pytest.raises(ValueError, match="which one"):
        load_golden(path)


def test_superseded_any_counts_only_questions_that_list_one():
    items = [GoldenItem("q1", DAY, (A,), (OLD,)), GoldenItem("q2", DAY, (B,), ())]
    report = evaluate(items, lambda q, d, k: [hit(A), hit(OLD)], lambda c, n: True)
    assert report.superseded_any == 1.0
