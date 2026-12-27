from datetime import date

from fundtrail.rules.infrastructure.postgres import SearchHit


def search(question: str, as_of: date, k: int, store, embedder, dated: bool = True) -> list[SearchHit]:
    """Clauses closest to the question; when dated, only those in force on as_of."""
    return store.search(embedder.embed_query(question), k, as_of=as_of if dated else None)
