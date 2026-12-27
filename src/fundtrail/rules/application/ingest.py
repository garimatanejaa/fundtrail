import csv
import hashlib
import json
import re
import shutil
from datetime import date
from pathlib import Path

from fundtrail.rules.domain.clause import Circular, Clause, split_clauses
from fundtrail.rules.infrastructure.embeddings import MODEL
from fundtrail.rules.infrastructure.pdf import extract_text

HEADER = ["circular_number", "title", "issued_on", "url", "file"]


def ingest_circular(circular: Circular, text: str, store, embedder) -> int:
    clauses = split_clauses(text)
    if not clauses:
        raise ValueError(f"{circular.number}: no numbered clauses found")
    embeddings = embedder.embed_documents([_embedded_text(c) for c in clauses])
    store.save(circular, clauses, embeddings, fingerprint(text))
    return len(clauses)


def fingerprint(text: str) -> str:
    """Changes when the text, the way it is split or the search model changes."""
    clauses = [[c.clause_no, _embedded_text(c)] for c in split_clauses(text)]
    return hashlib.sha256(json.dumps([MODEL, clauses]).encode()).hexdigest()


def _embedded_text(clause: Clause) -> str:
    return "\n".join([" > ".join(clause.heading_trail), clause.text]).strip()


def add_pdf(path: Path, circular: Circular, manifest: Path, pdf_dir: Path, store, embedder,
            replace: bool = False, extract=extract_text) -> int:
    if not replace and store.exists(circular.number):
        raise ValueError(f"{circular.number} already exists; use replace to overwrite it")
    count = ingest_circular(circular, extract(path), store, embedder)

    name = re.sub(r"[^A-Za-z0-9]", "_", circular.number) + ".pdf"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    target = pdf_dir / name
    if path.resolve() != target.resolve():
        shutil.copyfile(path, target)
    entries = [e for e in read_manifest(manifest) if e[0].number != circular.number]
    write_manifest(manifest, [*entries, (circular, name)])
    return count


def read_manifest(manifest: Path) -> list[tuple[Circular, str]]:
    if not manifest.exists():
        return []
    with manifest.open(newline="", encoding="utf-8") as f:
        return [
            (Circular(r["circular_number"], r["title"], date.fromisoformat(r["issued_on"]), r["url"]),
             r["file"])
            for r in csv.DictReader(f)
        ]


def write_manifest(manifest: Path, entries: list[tuple[Circular, str]]) -> None:
    with manifest.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(HEADER)
        writer.writerows(
            (c.number, c.title, c.issued_on.isoformat(), c.url, name) for c, name in entries
        )
