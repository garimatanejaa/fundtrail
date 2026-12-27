from dataclasses import dataclass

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
"""


@dataclass(frozen=True)
class SearchHit:
    circular_number: str
    clause_no: str
    text: str
    score: float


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
                "insert into clauses values (%s, %s, %s, %s, %s, null, %s)",
                [
                    (circular.number, c.clause_no, list(c.heading_trail), c.text,
                     circular.issued_on, Vector(e))
                    for c, e in zip(clauses, embeddings, strict=True)
                ],
            )

    def search(self, embedding: list[float], k: int) -> list[SearchHit]:
        with self._connect() as conn:
            rows = conn.execute(
                "select circular_number, clause_no, text, 1 - (embedding <=> %(q)s) from clauses"
                " order by embedding <=> %(q)s limit %(k)s",
                {"q": Vector(embedding), "k": k},
            ).fetchall()
        return [SearchHit(*row) for row in rows]

    def exists(self, circular_number: str, clause_no: str | None = None) -> bool:
        query, params = "select 1 from clauses where circular_number = %s", [circular_number]
        if clause_no is not None:
            query, params = query + " and clause_no = %s", [*params, clause_no]
        with self._connect() as conn:
            return conn.execute(query + " limit 1", params).fetchone() is not None
