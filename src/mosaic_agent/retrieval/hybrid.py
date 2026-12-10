"""Hybrid retrieval: dense + BM25 fused with reciprocal rank fusion, then re-ranked.

This mirrors what Mosaic AI Vector Search does with ``query_type="HYBRID"``
(it also fuses ANN and keyword results with RRF), followed by a re-ranking pass.
The local re-ranker scores query-term coverage within each chunk and section
title; in Databricks mode the built-in Vector Search reranker or a cross-encoder
on Model Serving takes its place behind the same interface.
"""

from __future__ import annotations

from dataclasses import dataclass

from .bm25 import BM25
from .chunking import Chunk
from .embeddings import HashingEmbedder, cosine
from .text import tokenize


@dataclass(frozen=True)
class RetrievedChunk:
    chunk: Chunk
    score: float

    def as_context(self, n: int) -> str:
        return f"[{n}] ({self.chunk.citation}) {self.chunk.text}"


def rrf(rankings: list[list[int]], k: int = 60) -> dict[int, float]:
    fused: dict[int, float] = {}
    for ranking in rankings:
        for rank, idx in enumerate(ranking):
            fused[idx] = fused.get(idx, 0.0) + 1.0 / (k + rank + 1)
    return fused


def rerank_score(query: str, chunk: Chunk) -> float:
    q = set(tokenize(query))
    if not q:
        return 0.0
    body = set(tokenize(chunk.text))
    head = set(tokenize(f"{chunk.title} {chunk.section}"))
    return len(q & body) / len(q) + 0.5 * len(q & head) / len(q)


class HybridRetriever:
    def __init__(self, chunks: list[Chunk], embedder: HashingEmbedder | None = None) -> None:
        self.chunks = chunks
        self.embedder = embedder or HashingEmbedder()
        self.vectors = [self.embedder.embed(c.embed_text) for c in chunks]
        self.bm25 = BM25([c.embed_text for c in chunks])

    def search(self, query: str, top_k: int = 4, rerank_k: int = 3, candidates: int = 12) -> list[RetrievedChunk]:
        qv = self.embedder.embed(query)
        dense = sorted(range(len(self.chunks)), key=lambda i: -cosine(qv, self.vectors[i]))[:candidates]
        kw_scores = self.bm25.scores(query)
        keyword = [i for i in sorted(range(len(self.chunks)), key=lambda i: -kw_scores[i]) if kw_scores[i] > 0]
        fused = rrf([dense, keyword[:candidates]])
        pool = sorted(fused, key=lambda i: -fused[i])[: top_k * 2]
        reranked = sorted(pool, key=lambda i: -(rerank_score(query, self.chunks[i]) + fused[i]))
        return [RetrievedChunk(self.chunks[i], round(rerank_score(query, self.chunks[i]), 4)) for i in reranked[:rerank_k]]
