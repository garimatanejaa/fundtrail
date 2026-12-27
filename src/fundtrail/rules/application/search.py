from datetime import date

from fundtrail.rules.infrastructure.postgres import SearchHit


def search(question: str, as_of: date, k: int, store, embedder) -> list[SearchHit]:
    """Baseline plain vector search: as_of is accepted but not yet applied."""
    return store.search(embedder.embed_query(question), k)
