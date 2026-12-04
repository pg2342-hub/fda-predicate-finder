"""Code check on every citation: the quote must appear on the page it cites."""
from __future__ import annotations

import re


def norm(s: str) -> str:
    s = s.lower().replace("’", "'").replace("“", '"').replace("”", '"')
    s = re.sub(r"-\s*\n\s*", "", s)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def found(quote: str, pages: list[str], page: int) -> bool:
    q = norm(quote)
    if not q or page < 1 or page > len(pages):
        return False
    return q in norm(pages[page - 1])


def locate(quote: str, pages: list[str]) -> int:
    """Page number (1-based) where the quote appears, or 0 if it appears nowhere."""
    for i in range(len(pages)):
        if found(quote, pages, i + 1):
            return i + 1
    return 0
