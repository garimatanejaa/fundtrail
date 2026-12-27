from dataclasses import dataclass
from datetime import date

import psycopg
from pgvector import Vector
from pgvector.psycopg import register_vector

from fundtrail.rules.domain.clause import Circular, Clause

SCHEMA = """
create table if not exists circulars (
    number text primary key,
    title text not null,
    issued_on date not null,
    url text not null
);
create table if not exists clauses (
    circular_number text not null references circulars,
    clause_no text not null,
    heading_trail text[] not null,
    text text not null,
    effective_from date not null,
    effective_to date,
    embedding vector(768) not null,
    primary key (circular_number, clause_no)
);
alter table clauses add column if not exists history_checked boolean not null default false;
"""


@dataclass(frozen=True)
class SearchHit:
    circular_number: str
    clause_no: str
    text: str
    score: float
    checked: bool = False


class ClauseStore:
    def __init__(self, conninfo: str):
        self._conninfo = conninfo

    def _connect(self) -> psycopg.Connection:
        conn = psycopg.connect(self._conninfo)
        register_vector(conn)
        return conn

    def create_schema(self) -> None:
        # The extension must exist before register_vector can look up its type.
        with psycopg.connect(self._conninfo) as conn:
            conn.execute("create extension if not exists vector")
            conn.execute(SCHEMA)

    def save(self, circular: Circular, clauses: list[Clause], embeddings: list[list[float]]) -> None:
        with self._connect() as conn:  # one transaction
            conn.execute(
                "insert into circulars values (%s, %s, %s, %s) on conflict (number) do update"
                " set title = excluded.title, issued_on = excluded.issued_on, url = excluded.url",
                (circular.number, circular.title, circular.issued_on, circular.url),
            )
            conn.execute("delete from clauses where circular_number = %s", (circular.number,))
            conn.cursor().executemany(
                "insert into clauses (circular_number, clause_no, heading_trail, text, effective_from,"
                " effective_to, embedding) values (%s, %s, %s, %s, %s, null, %s)",
                [
                    (circular.number, c.clause_no, list(c.heading_trail), c.text,
                     circular.issued_on, Vector(e))
                    for c, e in zip(clauses, embeddings, strict=True)
                ],
            )

    def search(self, embedding: list[float], k: int, as_of: date | None = None) -> list[SearchHit]:
        in_force = "" if as_of is None else (
            " where effective_from <= %(d)s and (effective_to is null or %(d)s < effective_to)"
        )
        with self._connect() as conn:
            rows = conn.execute(
                "select circular_number, clause_no, text, 1 - (embedding <=> %(q)s), history_checked"
                f" from clauses{in_force} order by embedding <=> %(q)s, circular_number, clause_no limit %(k)s",
                {"q": Vector(embedding), "k": k, "d": as_of},
            ).fetchall()
        return [SearchHit(*row) for row in rows]

    def circulars(self, numbers: list[str]) -> dict[str, tuple[str, date, str]]:
        with self._connect() as conn:
            rows = conn.execute(
                "select number, title, issued_on, url from circulars where number = any(%s)", (numbers,)
            ).fetchall()
        return {number: (title, issued_on, url) for number, title, issued_on, url in rows}

    def clause_keys(self) -> list[tuple[str, str, date]]:
        """Every clause with its circular's issue date."""
        with self._connect() as conn:
            return conn.execute(
                "select c.circular_number, c.clause_no, r.issued_on from clauses c"
                " join circulars r on r.number = c.circular_number order by 1, 2"
            ).fetchall()

    def set_validity(self, rows: list[tuple[str, str, date, date | None, bool]]) -> None:
        with self._connect() as conn:  # one transaction
            conn.cursor().executemany(
                "update clauses set effective_from = %s, effective_to = %s, history_checked = %s"
                " where circular_number = %s and clause_no = %s",
                [(start, end, checked, number, clause)
                 for number, clause, start, end, checked in rows],
            )

    def exists(self, circular_number: str, clause_no: str | None = None) -> bool:
        query, params = "select 1 from clauses where circular_number = %s", [circular_number]
        if clause_no is not None:
            query, params = query + " and clause_no = %s", [*params, clause_no]
        with self._connect() as conn:
            return conn.execute(query + " limit 1", params).fetchone() is not None
