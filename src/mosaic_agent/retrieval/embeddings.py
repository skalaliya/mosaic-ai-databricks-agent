"""Offline embedder.

In Databricks mode embeddings come from a Foundation Model API endpoint such as
``databricks-gte-large-en`` and are computed by Vector Search (Delta Sync with
managed embeddings). Locally we use a feature-hashing embedder over unigrams and
character trigrams: no downloads, deterministic, and good enough to exercise the
hybrid fusion and re-ranking code paths in tests.
"""

from __future__ import annotations

import hashlib
import math

from .text import tokenize


class HashingEmbedder:
    def __init__(self, dim: int = 512) -> None:
        self.dim = dim

    def _features(self, text: str) -> list[str]:
        toks = tokenize(text)
        feats = list(toks)
        for t in toks:
            padded = f"#{t}#"
            feats.extend(padded[i : i + 3] for i in range(len(padded) - 2))
        return feats

    def embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for f in self._features(text):
            h = int.from_bytes(hashlib.blake2b(f.encode(), digest_size=8).digest(), "big")
            vec[h % self.dim] += 1.0 if (h >> 63) & 1 else -1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))
