import argparse
import getpass
import os
from datetime import date
from pathlib import Path

from fundtrail.agent.llm import chat_model, load_env
from fundtrail.agent.rules_agent import ask
from fundtrail.config import DATABASE_URL, RELATIONS
from fundtrail.rules.application.evaluate import evaluate, load_dataset_golden, load_golden
from fundtrail.rules.application.ingest import add_pdf, ingest_circular, read_manifest
from fundtrail.rules.application.propose import propose, unreplaced, write_proposals
from fundtrail.rules.application.relations import apply_relations, load_relations
from fundtrail.rules.application.search import search
from fundtrail.rules.domain.clause import Circular
from fundtrail.rules.infrastructure.dataset import download, load_corpus, load_lineage
from fundtrail.rules.infrastructure.embeddings import NomicEmbedder
from fundtrail.rules.infrastructure.pdf import extract_text
from fundtrail.rules.infrastructure.postgres import ClauseStore
from fundtrail.rules.infrastructure.sebi import fetch

MANIFEST = Path("data/manifest.csv")
PDF_DIR = Path("data/pdfs")
DATASET_DIR = Path("data/dataset")
URLS = Path("data/urls.txt")
GOLDEN = Path("evals/golden.yaml")
PROPOSED = Path("data/relations.proposed.yaml")


def main() -> None:
    parser = argparse.ArgumentParser(prog="fundtrail")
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
    chat = commands.add_parser("ask", help="ask a rule question; uses a paid model")
    chat.add_argument("question")
    chat.add_argument("--as-of", type=date.fromisoformat, help="default: today, or a date in the question")
    score = commands.add_parser("evaluate", help="measure retrieval on a golden set")
    score.add_argument("--set", choices=["own", "dataset"], default="own")
    commands.add_parser("serve", help="run the web API on this machine")
    relations = commands.add_parser("relations", help="rule replacement history")
    relations.add_argument("action", choices=["apply", "propose"])
    statement = commands.add_parser("xray", help="analyse your statement, on this machine only")
    statement.add_argument("file", type=Path)
    statement.add_argument("--offline", action="store_true", help="use no network; skips fees and tax")
    statement.add_argument("--slab", type=float, help="your income tax slab, in percent")
    for kind in ("equity", "debt"):
        statement.add_argument(f"--{kind}", action="append", default=[], metavar="ISIN",
                               help=f"treat this fund as {kind} for tax")
    shared = commands.add_parser("overlap", help="compare fund portfolio files")
    shared.add_argument("files", nargs="+", help="monthly portfolio .xlsx or .csv, optionally file:sheet")
    study = commands.add_parser("research", help="returns and risk of funds and stocks")
    what = study.add_subparsers(dest="what", required=True)
    one_fund = what.add_parser("fund", help="one mutual fund, by scheme code or name words")
    one_fund.add_argument("query")
    one_stock = what.add_parser("stock", help="one stock, by ticker (NSE unless .BO)")
    one_stock.add_argument("query")
    ranking = what.add_parser("rank", help="rank a fund category, an NSE index or tickers")
    group = ranking.add_mutually_exclusive_group(required=True)
    group.add_argument("--category", help='for example "flexi cap"')
    group.add_argument("--index", help='for example "nifty 50"')
    group.add_argument("--tickers", nargs="+")
    ranking.add_argument("--by", default="cagr",
                         choices=["cagr", "return", "volatility", "drawdown", "risk", "consistency"])
    ranking.add_argument("--top", type=int, default=10)
    for sub in (one_fund, one_stock, ranking):
        sub.add_argument("--years", type=int, default=3, choices=range(1, 11), metavar="1-10")
    args = parser.parse_args()

    if args.command == "research":
        from fundtrail.research import command
        from fundtrail.research.infrastructure.cache import Cache

        cache = Cache(os.environ.get("DATABASE_URL", DATABASE_URL))
        if args.what == "rank":
            command.show_ranking(cache, args.by, args.years, args.top, args.category, args.index,
                                 args.tickers)
        else:
            command.show_one(args.what, args.query, args.years, cache)
        return
    if args.command == "overlap":
        from fundtrail.portfolio import command

        command.run_overlap(args.files)
        return
    if args.command == "xray":
        from fundtrail.portfolio import command

        command.run(args.file, getpass.getpass("Statement password: "), args.offline, args.slab,
                    set(args.equity), set(args.debt))
        return

    if args.command == "fetch":
        lines = (line.strip() for line in URLS.read_text().splitlines())
        urls = [line for line in lines if line and not line.startswith("#")]
        print(f"downloaded {fetch(urls, MANIFEST, PDF_DIR)} new circulars")
        return

    model = chat_model(load_env()) if args.command == "ask" else None

    store = ClauseStore(os.environ.get("DATABASE_URL", DATABASE_URL))
    store.create_schema()
    embedder = NomicEmbedder()

    if args.command == "add":
        circular = Circular(args.number, args.title, args.issued_on, args.url)
        count = add_pdf(args.file, circular, MANIFEST, PDF_DIR, store, embedder, replace=args.replace)
        print(f"{circular.number}: {count} clauses")
        apply_dates(store)
    elif args.command == "ingest":
        try:
            ingest(store, embedder)
        finally:
            apply_dates(store)  # saving a circular resets its dates
    elif args.command == "relations":
        if args.action == "apply":
            apply_dates(store)
        else:
            write_relation_proposals()
    elif args.command == "search":
        hits = search(args.question, args.as_of, args.k, store, embedder)
        if not hits:
            print(f"no rule in force on {args.as_of}")
        for hit in hits:
            note = "" if hit.checked else "  (history not checked)"
            print(f"{hit.score:.3f}  {hit.circular_number}  clause {hit.clause_no}{note}")
            print(f"       {' '.join(hit.text.split())[:200]}")
    elif args.command == "serve":
        serve(store, embedder)
    elif args.command == "ask":
        answer_question(model, args.question, args.as_of, store, embedder)
    elif args.command == "evaluate":
        if args.set == "own":
            items = load_golden(GOLDEN)
        else:
            items = load_dataset_golden(DATASET_DIR / "golden_v7.parquet", store.exists)
        for mode, dated in (("plain", False), ("dated", True)):
            report = evaluate(
                items, lambda q, d, k: search(q, d, k, store, embedder, dated=dated), store.exists
            )
            print(f"{mode}  questions {len(items)}  hit@10 {report.hit_rate:.2f}  MRR {report.mrr:.2f}"
                  f"  superseded-top1 {report.superseded_top1:.2f}"
                  f"  superseded-in-top10 {report.superseded_any:.2f}")


def serve(store: ClauseStore, embedder: NomicEmbedder) -> None:
    import uvicorn

    from fundtrail.research.infrastructure.cache import Cache
    from fundtrail.web.api import create_app

    try:
        model = chat_model(load_env())
    except SystemExit as reason:
        model = None
        print(f"Ask is off, search works: {reason}")
    relations, _ = load_relations(RELATIONS)
    embedder.embed_query("warm up")  # load once, before requests arrive together
    # Local only: there is no login and no rate limit.
    research_cache = Cache(os.environ.get("DATABASE_URL", DATABASE_URL))
    uvicorn.run(create_app(store, embedder, relations, model, research_cache),
                host="127.0.0.1", port=8000)


def answer_question(model, question, as_of, store, embedder) -> None:
    relations, _ = load_relations(RELATIONS)
    answer = ask(model, lambda q, d: search(q, d, 8, store, embedder), relations, question,
                 as_of or date.today(), fixed_date=as_of is not None)
    print(answer.text)
    for warning in answer.warnings:
        print(f"WARNING: answer {warning}")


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


def apply_dates(store: ClauseStore) -> None:
    changed = apply_relations(store, *load_relations(RELATIONS))
    print(f"dates applied: {changed} clauses differ from their issue date")


def write_relation_proposals() -> None:
    download(DATASET_DIR)
    circulars = load_corpus(DATASET_DIR / "corpus.parquet")
    circulars += [(c, extract_text(PDF_DIR / name)) for c, name in read_manifest(MANIFEST)]
    found = propose(circulars, load_lineage(DATASET_DIR / "lineage.parquet"))
    write_proposals(found, PROPOSED)
    print(f"{len(found)} candidates written to {PROPOSED}")
    gaps = unreplaced([c for c, _ in circulars], found)
    print(f"{len(gaps)} older circulars have nothing replacing them; check the latest master"
          " circular's list of rescinded circulars:")
    for c in gaps:
        print(f"  {c.issued_on}  {c.number}  {' '.join(c.title.split())[:70]}")
