"""Public FDA data: openFDA 510(k) records and the 510(k) summary PDFs on accessdata.fda.gov.

Everything fetched is cached under data/ so later steps (and the demo) run offline.
"""
from __future__ import annotations

import io
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
OPENFDA = "https://api.fda.gov/device/510k.json"
UA = {"User-Agent": "fda-predicate-finder/0.1 (research demo)"}
FIELDS = ["k_number", "applicant", "decision_date", "device_name", "product_code",
          "statement_or_summary", "advisory_committee_description", "decision_description"]


def _get(url: str, tries: int = 4) -> bytes:
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise
            time.sleep(2 * (i + 1))
        except Exception:
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"failed: {url}")


def slim(r: dict) -> dict:
    out = {f: r.get(f, "") for f in FIELDS}
    out["regulation_number"] = (r.get("openfda") or {}).get("regulation_number", "")
    return out


def query(search: str, limit: int = 1000, max_rows: int = 5000, sort: str = "decision_date:desc") -> list[dict]:
    rows, skip = [], 0
    while skip < max_rows:
        q = urllib.parse.urlencode({"search": search, "limit": min(limit, 1000), "skip": skip, "sort": sort})
        try:
            data = json.loads(_get(f"{OPENFDA}?{q}"))
        except urllib.error.HTTPError as e:
            if e.code == 404:  # openFDA returns 404 for "no matches"
                break
            raise
        res = data.get("results", [])
        rows += [slim(r) for r in res]
        total = data["meta"]["results"]["total"]
        skip += len(res)
        if not res or skip >= total:
            break
        time.sleep(0.3)
    return rows


def pdf_url(k: str) -> str:
    yy = k[1:3]
    return f"https://www.accessdata.fda.gov/cdrh_docs/pdf{yy}/{k}.pdf"


def pdf_pages(k: str) -> list[str] | None:
    """Text of each page of the public 510(k) summary, cached as JSON. None if FDA has no PDF."""
    cache = DATA / "summaries" / f"{k}.json"
    if cache.exists() and cache.stat().st_size:
        try:
            return json.loads(cache.read_text())
        except json.JSONDecodeError:
            pass
    try:
        raw = _get(pdf_url(k))
    except urllib.error.HTTPError:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text("null")
        return None
    from pypdf import PdfReader

    try:
        pages = [(p.extract_text() or "") for p in PdfReader(io.BytesIO(raw)).pages]
    except Exception:
        pages = []
    pages = [re.sub(r"[ \t]+", " ", p).encode("utf-8", "ignore").decode("utf-8") for p in pages]
    cache.parent.mkdir(parents=True, exist_ok=True)
    tmp = cache.with_suffix(".tmp")
    tmp.write_text(json.dumps(pages, ensure_ascii=False))
    tmp.replace(cache)
    time.sleep(0.25)
    return pages
