from functools import cached_property

MODEL = "nomic-ai/nomic-embed-text-v1.5"


class NomicEmbedder:
    @cached_property
    def _model(self):
        from sentence_transformers import SentenceTransformer  # slow import

        return SentenceTransformer(MODEL, trust_remote_code=True)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._encode([f"search_document: {t}" for t in texts])

    def embed_query(self, text: str) -> list[float]:
        return self._encode([f"search_query: {text}"])[0]

    def _encode(self, texts: list[str]) -> list[list[float]]:
        return self._model.encode(texts, normalize_embeddings=True, batch_size=16).tolist()
