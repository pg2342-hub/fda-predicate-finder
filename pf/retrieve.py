"""Stage 1, code only: rank every earlier clearance under the same regulation by text similarity
to the new device (BM25 over indications and description text). No model calls."""
from __future__ import annotations

import re

from rank_bm25 import BM25Okapi

BOOST = 0.15
STOPWORDS = set("""a an the of and or to in for on with by is are be as at from that this which it its
device devices software system k510 510k summary fda food drug administration indications use intended
patient patients may not any all can used using such than other""".split())


def tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z][a-z0-9\-]{2,}", text.lower()) if t not in STOPWORDS]


def shortlist(query: str, docs: dict[str, str], applicant: str, applicants: dict[str, str], n: int = 12):
    keys = [k for k in docs if docs[k]]
    if not keys:
        return []
    bm = BM25Okapi([tokens(docs[k]) for k in keys])
    scores = bm.get_scores(tokens(query))
    top = max(scores) or 1.0
    out = []
    for k, s in zip(keys, scores):
        same = _norm(applicants.get(k, "")) == _norm(applicant) and applicant
        out.append((k, round(float(s) / top, 4), bool(same)))
    # a sponsor's own earlier clearance is the most common predicate, so it gets a small boost
    out.sort(key=lambda x: x[1] + (BOOST if x[2] else 0), reverse=True)
    return out[:n]


def _norm(a: str) -> str:
    return re.sub(r"\b(inc|llc|ltd|co|corp|corporation|gmbh|limited|company)\b|[^a-z0-9]", "", a.lower())
