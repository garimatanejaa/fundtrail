"""Keeps downloaded data in Postgres so it is not fetched again while fresh."""
from collections.abc import Callable

import psycopg
from psycopg.types.json import Jsonb

SCHEMA = """create table if not exists price_cache (
    key text primary key, fetched_at timestamptz not null, data jsonb not null)"""


class Cache:
    def __init__(self, conninfo: str):
        self._conninfo = conninfo
        self.available = True
        try:
            with self._connect() as conn:
                conn.execute(SCHEMA)
        except psycopg.OperationalError:
            self.available = False  # research still works, just slower

    def _connect(self) -> psycopg.Connection:
        return psycopg.connect(self._conninfo, connect_timeout=3)

    def get(self, key: str, max_age_hours: float, fetch: Callable):
        """The cached value while fresh; else a new one, else the old one if the source fails."""
        if not self.available:
            return fetch()
        with self._connect() as conn:
            row = conn.execute(
                "select data, fetched_at > now() - make_interval(secs => %s) from price_cache"
                " where key = %s", (max_age_hours * 3600, key)).fetchone()
        if row and row[1]:
            return row[0]
        try:
            data = fetch()
        except Exception:
            if row:
                print(f"note: using an older copy of {key}; the source did not answer")
                return row[0]
            raise
        with self._connect() as conn:
            conn.execute(
                "insert into price_cache values (%s, now(), %s) on conflict (key) do update"
                " set fetched_at = now(), data = excluded.data", (key, Jsonb(data)))
        return data
