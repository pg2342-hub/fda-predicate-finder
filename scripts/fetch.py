"""Pull the test set and candidate pools from openFDA and the FDA summary PDFs. Writes data/.

Subjects: AI and software devices (radiology and ECG product codes) cleared in 2026 with a public
summary that names its predicate. Candidates: every earlier 510(k) under the same regulation number.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pf import fda, parse  # noqa: E402

CODES = ["QAS", "QIH", "QFM", "QDQ", "MYN", "QBS", "POK", "QJU", "LLZ", "DQK", "DPS", "QYE"]
N_SUBJECTS, PER_CODE, POOL_MAX, PAGES_KEEP = 20, 4, 700, 8
D = fda.DATA


def main():
    D.mkdir(exist_ok=True)
    found = fda.query(f"decision_date:[20260101 TO 20261130] AND product_code:({' OR '.join(CODES)})",
                      max_rows=3000)
    print("raw 2026 rows:", len(found), Counter(r["statement_or_summary"] for r in found))
    found = [r for r in found if r["statement_or_summary"].lower().startswith("summ") and r["k_number"].startswith("K")]
    print("2026 software 510(k)s with summaries:", len(found), Counter(r["product_code"] for r in found))
    found.sort(key=lambda r: r["decision_date"])
    subjects, per = [], Counter()
    for r in found:
        if len(subjects) >= N_SUBJECTS:
            break
        if per[r["product_code"]] >= PER_CODE:
            continue
        pages = fda.pdf_pages(r["k_number"])
        if not pages:
            continue
        gt = parse.predicates(pages, r["k_number"])
        if not gt["predicates"]:
            continue
        r["truth"] = gt
        subjects.append(r)
        per[r["product_code"]] += 1
        print("subject", r["k_number"], r["product_code"], r["device_name"], gt)
    regs = {}
    for s in subjects:
        reg = s["regulation_number"] or ""
        key = reg or s["product_code"]
        if key not in regs:
            search = f'openfda.regulation_number:"{reg}"' if reg else f"product_code:{s['product_code']}"
            regs[key] = fda.query(f"{search} AND decision_date:[20100101 TO 20261130]", max_rows=4000)
            print("pool", key, len(regs[key]))
        s["pool_key"] = key
    # truth records (to report whether the accepted predicate is even in the pool)
    for s in subjects:
        tr = []
        for k in s["truth"]["predicates"]:
            rec = fda.query(f"k_number:{k}", max_rows=1)
            tr.append(rec[0] if rec else {"k_number": k})
        s["truth_records"] = tr
    # candidate summaries: for each subject, the POOL_MAX most recent earlier clearances
    need = set()
    for s in subjects:
        pool = [r for r in regs[s["pool_key"]] if r["decision_date"] < s["decision_date"]
                and r["k_number"] != s["k_number"] and r["k_number"].startswith("K")]
        pool.sort(key=lambda r: r["decision_date"], reverse=True)
        s["pool"] = [r["k_number"] for r in pool[:POOL_MAX]]
        need.update(s["pool"])
        need.update(s["truth"]["predicates"])
    print("candidate PDFs to fetch:", len(need))
    for i, k in enumerate(sorted(need)):
        pages = fda.pdf_pages(k)
        if pages and len(pages) > PAGES_KEEP:
            (D / "summaries" / f"{k}.json").write_text(json.dumps(pages[:PAGES_KEEP], ensure_ascii=False))
        if i % 100 == 0:
            print(i, "fetched", flush=True)
    meta = {r["k_number"]: r for rows in regs.values() for r in rows}
    for s in subjects:
        for r in s["truth_records"]:
            if "device_name" in r:
                meta[r["k_number"]] = r
    (D / "subjects.json").write_text(json.dumps(subjects, indent=1))
    (D / "records.json").write_text(json.dumps(meta, indent=0))
    print("done", len(subjects), "subjects", len(meta), "records")


if __name__ == "__main__":
    main()
