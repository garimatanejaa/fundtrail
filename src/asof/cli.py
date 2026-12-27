import argparse
import os
from datetime import date
from pathlib import Path

from asof.rules.application.evaluate import evaluate, load_dataset_golden, load_golden
from asof.rules.application.ingest import add_pdf, ingest_circular, read_manifest
from asof.rules.application.search import search
from asof.rules.domain.clause import Circular
from asof.rules.infrastructure.dataset import download, load_corpus
from asof.rules.infrastructure.embeddings import NomicEmbedder
from asof.rules.infrastructure.pdf import extract_text
from asof.rules.infrastructure.postgres import ClauseStore
from asof.rules.infrastructure.sebi import fetch

DATABASE_URL = "postgresql://postgres:postgres@localhost:5433/asof"
MANIFEST = Path("data/manifest.csv")
PDF_DIR = Path("data/pdfs")
DATASET_DIR = Path("data/dataset")
URLS = Path("data/urls.txt")
GOLDEN = Path("evals/golden.yaml")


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
    commands.add_parser("fetch", help="download the circulars listed in data/urls.txt")
    find = commands.add_parser("search", help="search clauses")
    find.add_argument("question")
    find.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    find.add_argument("-k", type=int, default=5)
    score = commands.add_parser("evaluate", help="measure retrieval on a golden set")
    score.add_argument("--set", choices=["own", "dataset"], default="own")
    args = parser.parse_args()

    if args.command == "fetch":
        lines = (line.strip() for line in URLS.read_text().splitlines())
        urls = [line for line in lines if line and not line.startswith("#")]
        print(f"downloaded {fetch(urls, MANIFEST, PDF_DIR)} new circulars")
        return

    store = ClauseStore(os.environ.get("DATABASE_URL", DATABASE_URL))
    store.create_schema()
    embedder = NomicEmbedder()

    if args.command == "add":
        circular = Circular(args.number, args.title, args.issued_on, args.url)
        count = add_pdf(args.file, circular, MANIFEST, PDF_DIR, store, embedder, replace=args.replace)
        print(f"{circular.number}: {count} clauses")
    elif args.command == "ingest":
        ingest(store, embedder)
    elif args.command == "search":
        for hit in search(args.question, args.as_of, args.k, store, embedder):
            print(f"{hit.score:.3f}  {hit.circular_number}  clause {hit.clause_no}")
            print(f"       {' '.join(hit.text.split())[:200]}")
    elif args.command == "evaluate":
        if args.set == "own":
            items = load_golden(GOLDEN)
        else:
            items = load_dataset_golden(DATASET_DIR / "golden_v7.parquet", store.exists)
        report = evaluate(items, lambda q, d, k: search(q, d, k, store, embedder), store.exists)
        print(f"questions {len(items)}  hit@10 {report.hit_rate:.2f}  MRR {report.mrr:.2f}"
              f"  superseded-top1 {report.superseded_top1:.2f}")


def ingest(store: ClauseStore, embedder: NomicEmbedder) -> None:
    download(DATASET_DIR)
    # Manifest entries come last, so they win over the dataset.
    circulars = load_corpus(DATASET_DIR / "corpus.parquet")
    held = {c.number for c, _ in circulars}
    for circular, name in read_manifest(MANIFEST):
        if not (PDF_DIR / name).exists():
            raise SystemExit(f"{circular.number}: missing {PDF_DIR / name}; run fetch or add it again")
        if circular.number in held:
            print(f"note: {circular.number} from {MANIFEST} replaces the dataset text")
        circulars.append((circular, extract_text(PDF_DIR / name)))
    for position, (circular, text) in enumerate(circulars, start=1):
        count = ingest_circular(circular, text, store, embedder)
        print(f"[{position}/{len(circulars)}] {circular.number}: {count} clauses", flush=True)
