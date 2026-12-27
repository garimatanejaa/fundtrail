import pytest

from fundtrail.rules.infrastructure.embeddings import NomicEmbedder

pytestmark = pytest.mark.model


def test_related_text_scores_higher_than_unrelated():
    embedder = NomicEmbedder()
    query = embedder.embed_query("maximum total expense ratio of a mutual fund scheme")
    related, unrelated = embedder.embed_documents(
        ["The total expense ratio charged to a scheme shall not exceed the limit.",
         "Stock brokers shall report cyber security incidents within six hours."]
    )
    score = lambda other: sum(a * b for a, b in zip(query, other))
    assert len(query) == 768
    assert score(related) > score(unrelated) + 0.1
