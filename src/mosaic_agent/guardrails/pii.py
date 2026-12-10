"""PII redaction applied to prompts, tool outputs and responses.

On Databricks, AI Gateway's PII guardrail (``pii: {behavior: MASK}``) enforces
the same rule at the endpoint, so a bypass of the application code is still
covered. This module keeps the behaviour testable offline and catches
Australian identifiers the gateway does not know about (concession card CRNs).
"""

from __future__ import annotations

import re

PATTERNS: dict[str, re.Pattern[str]] = {
    "EMAIL": re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"),
    "CARD": re.compile(r"\b(?:\d[ -]?){13,16}\b"),
    "CRN": re.compile(r"\b\d{3}[ -]?\d{3}[ -]?\d{3}[A-Za-z]\b"),
    "PHONE": re.compile(r"(?<!\w)(?:\+?61[ -]?|0)[2-478](?:[ -]?\d){8}\b"),
    "BSB_ACCOUNT": re.compile(r"\b\d{3}-\d{3}\s+\d{6,10}\b"),
}


def redact_pii(text: str) -> tuple[str, list[str]]:
    found: list[str] = []
    for label, pattern in PATTERNS.items():
        if pattern.search(text):
            found.append(label)
            text = pattern.sub(f"<{label}>", text)
    return text, found


_REDACTED_CLAUSE = re.compile(r"[^,.;?!]*<(?:" + "|".join(PATTERNS) + r")>[^,.;?!]*[,.;]?\s*")


def strip_redacted_clauses(text: str) -> str:
    """Drop clauses that only carried masked PII before using text as a search query.

    "My email is <EMAIL>, how do I report discoloured water?" becomes
    "how do I report discoloured water?". Without this, words like "email" and
    "phone" left around the mask pull the privacy policy above the right answer.
    """
    stripped = _REDACTED_CLAUSE.sub("", text).strip()
    return stripped or text
