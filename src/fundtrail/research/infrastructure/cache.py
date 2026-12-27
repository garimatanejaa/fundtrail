"""Keeps downloaded data so it is not fetched again while fresh."""
import json
import sqlite3
import time
from collections.abc import Callable
from pathlib import Path

from fundtrail.sqlite import connect

SCHEMA = """create table if not exists price_cache (
    key text primary key, fetched_at real not null, data text not null)"""


class Cache:
    def __init__(self, path: Path):
        self._path = path
        self.available = True
        try:
            with connect(path) as conn:
                conn.execute(SCHEMA)
        except (OSError, sqlite3.Error):
            self.available = False  # research still works, just slower

    def get(self, key: str, max_age_hours: float, fetch: Callable):
        """The cached value while fresh; else a new one, else the old one if the source fails."""
        if not self.available:
            return fetch()
        with connect(self._path) as conn:
            row = conn.execute(
                "select data, fetched_at from price_cache where key = ?", (key,)).fetchone()
        if row and time.time() - row[1] < max_age_hours * 3600:
            return json.loads(row[0])
        try:
            data = fetch()
        except Exception:
            if row:
                print(f"note: using an older copy of {key}; the source did not answer")
                return json.loads(row[0])
            raise
        with connect(self._path) as conn:
            conn.execute(
                "insert into price_cache values (?, ?, ?) on conflict (key) do update"
                " set fetched_at = excluded.fetched_at, data = excluded.data",
                (key, time.time(), json.dumps(data)))
        return data
