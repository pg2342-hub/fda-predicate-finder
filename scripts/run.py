"""Run the predicate finder on every test device and score it against the predicate FDA accepted.

  python scripts/run.py            live Claude run (needs ANTHROPIC_API_KEY), records runs/claude/calls.json
  python scripts/run.py --replay   rebuild results from the recording, no key, no spend
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pf import agent, cite, inputs, parse, retrieve  # noqa: E402
from pf.fda import DATA  # noqa: E402
from pf.llm import ClaudeLLM, ReplayLLM  # noqa: E402

SHORTLIST = 12
LEAK_TALK = re.compile(r"comparison table|predicate|\[name removed\]|new device's (own )?summary (names|cites|lists)", re.I)
PAGE_TALK = re.compile(r"\s*\((?:[^()]*\bpages?\b[^()]*)\)|\s*[^.]*\b(?:page not shown|not shown in the excerpt)[^.]*\.", re.I)


def drop_page_talk(s: str) -> str:
    """The model sees excerpts without page numbers and sometimes guesses one in its prose. Code locates
    every quote's real page, so those guesses are dropped from the display."""
    s = PAGE_TALK.sub("", s)
    keep = [x for x in re.split(r"(?<=[.!?])\s+", s) if not re.search(r"\bpages?\b|\bexcerpt\b", x, re.I)]
    return " ".join(keep).strip()


def tidy(s: str) -> str:
    return re.sub(r" +", " ", re.sub(r"[\x00-\x1f\x7f-\x9f\ufffd]+", " ", s or "")).strip()


def pages_of(k: str):
    f = DATA / "summaries" / f"{k}.json"
    return json.loads(f.read_text()) if f.exists() else None


def prepare():
    subjects = json.loads((DATA / "subjects.json").read_text())
    records = json.loads((DATA / "records.json").read_text())
    cases = []
    for s in subjects:
        text, _ = inputs.subject_view(s)
        docs, apps = {}, {}
        for k in s["pool"]:
            p = pages_of(k)
            if p:
                docs[k] = records.get(k, {}).get("device_name", "") + "\n" + parse.candidate_text(p, 4000)
                apps[k] = records.get(k, {}).get("applicant", "")
        short = retrieve.shortlist(text, docs, s["applicant"], apps, SHORTLIST)
        primary = s["truth"]["predicates"][0]
        cases.append({"subject": s, "text": text, "shortlist": short, "truth": [primary],
                      "all_listed": s["truth"]["predicates"],
                      "truth_in_pool": primary in docs,
                      "truth_in_shortlist": primary in [x[0] for x in short],
                      "pool_size": len(docs)})
    return cases, records


def cand(k, records):
    r = records.get(k, {"k_number": k})
    return {"k_number": k, "device_name": r.get("device_name", ""), "applicant": r.get("applicant", ""),
            "decision_date": r.get("decision_date", ""), "product_code": r.get("product_code", ""),
            "text": parse.candidate_text(pages_of(k) or [], 9000)}


def main(replay: bool):
    llm = ReplayLLM() if replay else ClaudeLLM()
    cases, records = prepare()
    rank_in = {c["subject"]["k_number"]: agent.rank_prompt(c["text"], [cand(k, records) for k, _, _ in c["shortlist"]])
               for c in cases}
    ranks = llm.batch("rank", agent.RANK_SCHEMA, rank_in)
    table_in = {}
    for c in cases:
        k = c["subject"]["k_number"]
        top = (ranks[k].get("ranked") or [{}])[0].get("k_number")
        c["top"] = top
        if top:
            table_in[k] = agent.table_prompt(c["text"], cand(top, records))
    tables = llm.batch("table", agent.TABLE_SCHEMA, table_in)
    if not replay:
        llm.save()
    out = []
    for c in cases:
        k = c["subject"]["k_number"]
        ranked = ranks[k].get("ranked", [])[:5]
        for r in ranked:
            r["why"] = drop_page_talk(r["why"])
            r["page"] = cite.locate(r["quote"], pages_of(r["k_number"]) or [])
            r["quote_ok"] = r["page"] > 0
            meta = records.get(r["k_number"], {})
            r["device_name"], r["applicant"], r["decision_date"] = tidy(meta.get("device_name", "")), meta.get("applicant", ""), meta.get("decision_date", "")
            r["is_accepted"] = r["k_number"] in c["truth"]
        tbl = tables.get(k, {})
        checks = []
        for row in tbl.get("rows", []):
            for side, pg in (("new_device", [c["text"]]), ("predicate", pages_of(c["top"]) or [])):
                cell = row[side]
                if cell["quote"]:
                    cell["page"] = cite.locate(cell["quote"], pg)
                    cell["quote_ok"] = cell["page"] > 0
                    checks.append(cell["quote_ok"])
                else:
                    cell["quote_ok"] = None
        ks = [r["k_number"] for r in ranked]
        s = c["subject"]
        out.append({
            "k_number": s["k_number"], "device_name": tidy(s["device_name"]), "applicant": s["applicant"],
            "decision_date": s["decision_date"], "product_code": s["product_code"],
            "accepted": c["truth"], "all_listed": c["all_listed"],
            "accepted_records": [r for r in s["truth_records"] if r.get("k_number") == c["truth"][0]],
            "pool_size": c["pool_size"], "truth_in_pool": c["truth_in_pool"],
            "truth_in_shortlist": c["truth_in_shortlist"],
            "shortlist": [{"k_number": k2, "score": sc, "same_sponsor": ss} for k2, sc, ss in c["shortlist"]],
            "hit1": bool(ks[:1]) and ks[0] in c["truth"], "hit5": any(x in c["truth"] for x in ks),
            "ranked": ranked, "table": tbl, "table_quotes_ok": sum(checks), "table_quotes": len(checks),
            "input": c["text"]})
    n = len(out)
    summary = {"devices": n, "hit1": sum(o["hit1"] for o in out), "hit5": sum(o["hit5"] for o in out),
               "in_pool": sum(o["truth_in_pool"] for o in out),
               "in_shortlist": sum(o["truth_in_shortlist"] for o in out),
               "table_quotes_ok": sum(o["table_quotes_ok"] for o in out),
               "table_quotes": sum(o["table_quotes"] for o in out),
               "rank_quotes_ok": sum(r["quote_ok"] for o in out for r in o["ranked"]),
               "rank_quotes": sum(len(o["ranked"]) for o in out),
               # reasons that lean on the new device's own comparison or predicate text would mean a leak
               "reasons_citing_comparison": sum(bool(LEAK_TALK.search(r["why"])) for o in out for r in o["ranked"])}
    if True:  # cost and model come from the recorded calls, live or replayed
        calls = llm.calls
        summary["cost_usd"] = round(sum(v.get("cost_usd", 0) for v in calls.values()), 2)
        summary["model"] = next((v.get("model") for v in calls.values() if v.get("model")), "")
    (ROOT / "runs").mkdir(exist_ok=True)
    (ROOT / "runs" / "results.json").write_text(json.dumps({"summary": summary, "devices": out}, indent=1, ensure_ascii=False))
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main("--replay" in sys.argv)
