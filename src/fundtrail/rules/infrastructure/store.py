"""Circulars, clauses and their embeddings."""
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np

from fundtrail.rules.domain.clause import Circular, Clause
from fundtrail.sqlite import connect

SCHEMA = """
create table if not exists circulars (
    number text primary key,
    title text not null,
    issued_on text not null,
    url text not null,
    fingerprint text not null default ''
);
create table if not exists clauses (
    circular_number text not null references circulars,
    clause_no text not null,
    heading_trail text not null,
    text text not null,
    effective_from text not null,
    effective_to text,
    history_checked integer not null default 0,
    embedding blob not null,
    primary key (circular_number, clause_no)
);
"""


@dataclass(frozen=True)
class SearchHit:
    circular_number: str
    clause_no: str
    text: str
    score: float
    checked: bool = False


def _blob(embedding: list[float]) -> bytes:
    return np.asarray(embedding, dtype=np.float32).tobytes()


class ClauseStore:
    def __init__(self, path: Path):
        self._path = path

    def create_schema(self) -> None:
        with connect(self._path) as conn:
            conn.execute("pragma journal_mode = wal")  # readers carry on while one writes
            conn.executescript(SCHEMA)
            columns = {row[1] for row in conn.execute("pragma table_info(circulars)")}
            if "fingerprint" not in columns:
                conn.execute("alter table circulars add column fingerprint text not null default ''")
            conn.execute("pragma user_version = 1")  # for later changes of layout

    def save(self, circular: Circular, clauses: list[Clause], embeddings: list[list[float]],
             fingerprint: str = "") -> None:
        with connect(self._path) as conn:
            issued_on = circular.issued_on.isoformat()
            conn.execute(
                "insert into circulars values (?, ?, ?, ?, ?) on conflict (number) do update"
                " set title = excluded.title, issued_on = excluded.issued_on, url = excluded.url,"
                " fingerprint = excluded.fingerprint",
                (circular.number, circular.title, issued_on, circular.url, fingerprint),
            )
            conn.execute("delete from clauses where circular_number = ?", (circular.number,))
            conn.executemany(
                "insert into clauses (circular_number, clause_no, heading_trail, text, effective_from,"
                " effective_to, embedding) values (?, ?, ?, ?, ?, null, ?)",
                [
                    (circular.number, c.clause_no, json.dumps(list(c.heading_trail)), c.text,
                     issued_on, _blob(e))
                    for c, e in zip(clauses, embeddings, strict=True)
                ],
            )

    def search(self, embedding: list[float], k: int, as_of: date | None = None) -> list[SearchHit]:
        where, params = "", ()
        if as_of is not None:
            where = " where effective_from <= ? and (effective_to is null or ? < effective_to)"
            params = (as_of.isoformat(), as_of.isoformat())
        with connect(self._path) as conn:
            rows = conn.execute(
                "select circular_number, clause_no, text, history_checked, embedding"
                f" from clauses{where}", params
            ).fetchall()
        if not rows:
            return []
        matrix = np.frombuffer(b"".join(r[4] for r in rows), dtype=np.float32).reshape(len(rows), -1)
        query = np.asarray(embedding, dtype=np.float32)
        norms = np.linalg.norm(matrix, axis=1) * np.linalg.norm(query)
        scores = np.divide(matrix @ query, norms, out=np.zeros(len(rows), np.float32), where=norms > 0)
        # Rounded, so equal texts tie and are then ordered by their key.
        best = sorted(range(len(rows)), key=lambda i: (-round(float(scores[i]), 6), rows[i][0], rows[i][1]))
        return [
            SearchHit(rows[i][0], rows[i][1], rows[i][2], float(scores[i]), bool(rows[i][3]))
            for i in best[:k]
        ]

    def fingerprint(self, circular_number: str) -> str | None:
        """What the stored clauses were built from, or None when the circular is not stored."""
        with connect(self._path) as conn:
            row = conn.execute(
                "select fingerprint from circulars where number = ?", (circular_number,)).fetchone()
        return row[0] if row else None

    def circulars(self, numbers: list[str]) -> dict[str, tuple[str, date, str]]:
        with connect(self._path) as conn:
            rows = conn.execute(
                "select number, title, issued_on, url from circulars"
                " where number in (select value from json_each(?))", (json.dumps(numbers),)
            ).fetchall()
        return {number: (title, date.fromisoformat(on), url) for number, title, on, url in rows}

    def clause_keys(self) -> list[tuple[str, str, date]]:
        """Every clause with its circular's issue date."""
        with connect(self._path) as conn:
            rows = conn.execute(
                "select c.circular_number, c.clause_no, r.issued_on from clauses c"
                " join circulars r on r.number = c.circular_number order by 1, 2"
            ).fetchall()
        return [(number, clause, date.fromisoformat(on)) for number, clause, on in rows]

    def set_validity(self, rows: list[tuple[str, str, date, date | None, bool]]) -> None:
        with connect(self._path) as conn:
            conn.executemany(
                "update clauses set effective_from = ?, effective_to = ?, history_checked = ?"
                " where circular_number = ? and clause_no = ?",
                [(start.isoformat(), end.isoformat() if end else None, checked, number, clause)
                 for number, clause, start, end, checked in rows],
            )

    def exists(self, circular_number: str, clause_no: str | None = None) -> bool:
        query, params = "select 1 from clauses where circular_number = ?", [circular_number]
        if clause_no is not None:
            query, params = query + " and clause_no = ?", [*params, clause_no]
        with connect(self._path) as conn:
            return conn.execute(query + " limit 1", params).fetchone() is not None
