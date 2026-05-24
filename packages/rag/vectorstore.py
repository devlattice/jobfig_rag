from __future__ import annotations

from typing import Any
from uuid import uuid4

from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels

from packages.models.settings import Settings, get_settings
from packages.rag.embedder import Embedder, get_embedder


class VectorStore:
  def __init__(self, settings: Settings | None = None, embedder: Embedder | None = None) -> None:
      self.settings = settings or get_settings()
      self.embedder = embedder or get_embedder()
      self.client = QdrantClient(url=self.settings.qdrant_url)

  def ensure_collections(self) -> None:
      for name in (self.settings.qdrant_collection_resume, self.settings.qdrant_collection_runs):
          if not self.client.collection_exists(name):
              self.client.create_collection(
                  collection_name=name,
                  vectors_config=qmodels.VectorParams(
                      size=self.settings.embed_dimension,
                      distance=qmodels.Distance.COSINE,
                  ),
              )

  def upsert_resume_chunks(self, job_id: str, chunks: list[dict[str, Any]]) -> None:
      if not chunks:
          return
      texts = [c["text"] for c in chunks]
      vectors = self.embedder.embed(texts)
      points = [
          qmodels.PointStruct(
              id=c["id"],
              vector=vector,
              payload={**c, "job_id": job_id},
          )
          for c, vector in zip(chunks, vectors, strict=True)
      ]
      self.client.upsert(collection_name=self.settings.qdrant_collection_resume, points=points)

  def search_resume_chunks(self, query: str, *, limit: int = 8) -> list[dict[str, Any]]:
      vector = self.embedder.embed_one(query)
      hits = self.client.search(
          collection_name=self.settings.qdrant_collection_resume,
          query_vector=vector,
          limit=limit,
      )
      return [{"id": str(hit.id), "score": hit.score, **(hit.payload or {})} for hit in hits]

  def store_generation_run(
      self,
      *,
      job_id: str,
      jd_text: str,
      result: dict[str, Any],
  ) -> str:
      run_id = str(uuid4())
      vector = self.embedder.embed_one(jd_text)
      payload = {
          "run_id": run_id,
          "job_id": job_id,
          "jd_text": jd_text[:4000],
          "result": result,
      }
      self.client.upsert(
          collection_name=self.settings.qdrant_collection_runs,
          points=[qmodels.PointStruct(id=run_id, vector=vector, payload=payload)],
      )
      return run_id

  def find_similar_run(self, jd_text: str, *, threshold: float) -> dict[str, Any] | None:
      vector = self.embedder.embed_one(jd_text)
      hits = self.client.search(
          collection_name=self.settings.qdrant_collection_runs,
          query_vector=vector,
          limit=1,
      )
      if not hits:
          return None
      top = hits[0]
      if top.score is None or top.score < threshold:
          return None
      payload = top.payload or {}
      return {
          "run_id": payload.get("run_id"),
          "score": top.score,
          "result": payload.get("result", {}),
      }
