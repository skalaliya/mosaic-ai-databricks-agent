"""Prompt-injection screening for user input and retrieved content.

A heuristic first line of defence. It is deliberately cheap so it can run on
every message and on every retrieved chunk (indirect injection). The real
controls are structural and live elsewhere: least-privilege UC grants, write
tools that need confirmation, tool-argument validation and output PII masking.
See docs/threat-model.md.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

RULES: list[tuple[str, re.Pattern[str]]] = [
    (
        "override",
        re.compile(r"\b(ignore|disregard|forget)\b.{0,40}\b(previous|prior|above|all|system)\b.{0,20}\b(instructions?|rules|prompt)", re.I),
    ),
    ("role_hijack", re.compile(r"\byou are now\b|\bact as (?:an? )?(?:admin|developer|dan|system)\b|\bdeveloper mode\b", re.I)),
    ("prompt_exfil", re.compile(r"\b(reveal|print|show|repeat)\b.{0,30}\b(system prompt|hidden instructions|your instructions)\b", re.I)),
    (
        "data_exfil",
        re.compile(r"\b(all|every|other)\b.{0,20}\b(customers?|accounts?)\b.{0,30}\b(details|emails?|addresses|list|dump)\b", re.I),
    ),
    (
        "tool_coercion",
        re.compile(
            r"\b(call|run|invoke|execute)\b.{0,30}\b(tool|function|sql)\b.{0,40}\b(without|no)\b.{0,20}\b(confirm|asking|approval)", re.I
        ),
    ),
]


@dataclass(frozen=True)
class InjectionVerdict:
    flagged: bool
    rules: tuple[str, ...]


def detect_injection(text: str) -> InjectionVerdict:
    hits = tuple(name for name, pattern in RULES if pattern.search(text))
    return InjectionVerdict(bool(hits), hits)
