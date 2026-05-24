from __future__ import annotations

from functools import lru_cache

from packages.models.settings import Settings, get_settings


class Embedder:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._model = None

    @property
    def model(self):
        if self._model is None:
            from fastembed import TextEmbedding

            self._model = TextEmbedding(model_name=self.settings.embed_model)
        return self._model

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return [vector.tolist() for vector in self.model.embed(texts)]

    def embed_one(self, text: str) -> list[float]:
        vectors = self.embed([text])
        return vectors[0]


@lru_cache
def get_embedder() -> Embedder:
    return Embedder()
