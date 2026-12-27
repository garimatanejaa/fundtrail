import argparse
import os
from datetime import date
from pathlib import Path

from asof.rules.application.ingest import add_pdf, ingest_circular, read_manifest
from asof.rules.domain.clause import Circular
from asof.rules.infrastructure.dataset import download, load_corpus
from asof.rules.infrastructure.embeddings import NomicEmbedder
from asof.rules.infrastructure.pdf import extract_text
from asof.rules.infrastructure.postgres import ClauseStore

DATABASE_URL = "postgresql://postgres:postgres@localhost:5433/asof"
MANIFEST = Path("data/manifest.csv")
PDF_DIR = Path("data/pdfs")
DATASET_DIR = Path("data/dataset")


def main() -> None:
    parser = argparse.ArgumentParser(prog="asof")
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add", help="add a circular from a PDF")
    add.add_argument("file", type=Path)
    add.add_argument("--number", required=True)
    add.add_argument("--title", required=True)
    add.add_argument("--issued-on", required=True, type=date.fromisoformat)
    add.add_argument("--url", default="")
    add.add_argument("--replace", action="store_true")
    commands.add_parser("ingest", help="load the dataset and the manifest PDFs")
    args = parser.parse_args()

    store = ClauseStore(os.environ.get("DATABASE_URL", DATABASE_URL))
    store.create_schema()
    embedder = NomicEmbedder()

    if args.command == "add":
        circular = Circular(args.number, args.title, args.issued_on, args.url)
        count = add_pdf(args.file, circular, MANIFEST, PDF_DIR, store, embedder, replace=args.replace)
        print(f"{circular.number}: {count} clauses")
    elif args.command == "ingest":
        ingest(store, embedder)


def ingest(store: ClauseStore, embedder: NomicEmbedder) -> None:
    download(DATASET_DIR)
    # Manifest entries come last, so they win over the dataset.
    circulars = load_corpus(DATASET_DIR / "corpus.parquet")
    circulars += [(c, extract_text(PDF_DIR / name)) for c, name in read_manifest(MANIFEST)]
    for position, (circular, text) in enumerate(circulars, start=1):
        count = ingest_circular(circular, text, store, embedder)
        print(f"[{position}/{len(circulars)}] {circular.number}: {count} clauses", flush=True)
