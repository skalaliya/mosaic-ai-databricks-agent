from __future__ import annotations

import re

_TOKEN = re.compile(r"[a-z0-9$.]+")
STOPWORDS = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "can",
        "do",
        "does",
        "for",
        "from",
        "how",
        "i",
        "if",
        "in",
        "is",
        "it",
        "its",
        "my",
        "of",
        "on",
        "or",
        "the",
        "to",
        "what",
        "when",
        "where",
        "which",
        "who",
        "will",
        "with",
        "you",
        "your",
        "me",
        "we",
        "our",
        "there",
        "this",
        "that",
    ]
)


def tokenize(text: str) -> list[str]:
    toks = [t.strip(".") for t in _TOKEN.findall(text.lower())]
    return [_stem(t) for t in toks if t and t not in STOPWORDS]


def _stem(tok: str) -> str:
    """Very light plural stripping so 'fines' matches 'fine'."""
    if len(tok) > 3 and tok.endswith("s") and not tok.endswith("ss"):
        return tok[:-1]
    return tok
