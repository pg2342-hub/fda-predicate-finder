"""Build the model's view of each test device, with everything that names its predicate removed."""
from __future__ import annotations

import json
import re
from collections import defaultdict
from functools import lru_cache

from . import parse
from .fda import DATA


def pages_of(k: str):
    f = DATA / "summaries" / f"{k}.json"
    return json.loads(f.read_text()) if f.exists() else None


@lru_cache(maxsize=1)
def generic_words(min_sponsors: int = 8) -> frozenset:
    """Words written in lower case by at least 8 different sponsors across all cached summaries are
    ordinary vocabulary (nodule, triage, viewer), and so are short acronyms like ECG or CAD; neither is anyone's brand, so they are never stripped. Brand
    names keep their capitals, so they never qualify even when many summaries cite them."""
    records = json.loads((DATA / "records.json").read_text())
    seen = defaultdict(set)
    for f in (DATA / "summaries").glob("*.json"):
        pages = json.loads(f.read_text())
        if not pages:
            continue
        sponsor = records.get(f.stem, {}).get("applicant", f.stem)
        txt = "\n".join(pages)
        for t in set(re.findall(r"\b[a-z][a-z\-]*[a-z]\b", txt)) | set(re.findall(r"\b[A-Z]{2,4}\b", txt)):
            seen[t.lower()].add(sponsor)
    return frozenset(t for t, s in seen.items() if len(s) >= min_sponsors)


def subject_view(s: dict) -> tuple[str, set[str]]:
    pages = pages_of(s["k_number"])
    preds = s["truth"]["predicates"] + s["truth"]["references"]
    names = parse.identity_strings(pages, s["k_number"], preds, s["truth_records"])
    strip = parse.strip_tokens(names, s["device_name"], s["applicant"], generic_words())
    text = parse.subject_input(pages, strip)
    head = f"Sponsor: {s['applicant']}\nDevice name: {s['device_name']}\n\n"
    return head + text, strip
