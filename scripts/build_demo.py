"""Build docs/index.html from runs/results.json, then add the shared chrome."""
from __future__ import annotations

import json
import statistics
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def strip(name, label, flags, out):
    cells = "".join(
        f'<a class="cell {f}" href="#devices" data-i="{i}" aria-label="{out[i]["device_name"]}: '
        f'{ {"pass": "found", "fail": "missed", "crit": "out of reach"}[f]}"></a>' for i, f in enumerate(flags))
    n = sum(f == "pass" for f in flags)
    return (f'<div class="vrow"><div class="vwho"><b>{name}</b><span>{label}</span></div>'
            f'<div class="strip" role="group" aria-label="{name}">{cells}</div>'
            f'<div class="vscore"><b>{n}</b><span>of {len(flags)} devices</span></div></div>')


def funnel(s, n):
    stages = [("Earlier clearances under the same regulation", "in the pool", s["in_pool"]),
              ("Search step keeps 12 (code only)", "in the 12", s["in_shortlist"]),
              ("Claude ranks 5", "in the top 5", s["hit5"]),
              ("Claude's top pick", "top pick", s["hit1"])]
    w, row = 640, 58
    out = [f'<svg class="funnel" viewBox="0 0 {w} {row * 4 + 10}" role="img" aria-label="Funnel of accepted predicates found at each stage">']
    for i, (lab, short, v) in enumerate(stages):
        y = i * row + 4
        bw = (w - 220) * v / n
        out.append(f'<rect x="0" y="{y}" width="{w - 220}" height="34" rx="6" fill="#f7f7f5" stroke="var(--rule)"/>')
        out.append(f'<rect x="0" y="{y}" width="{bw:.1f}" height="34" rx="6" fill="var(--green)"/>')
        out.append(f'<text class="big" x="{w - 205}" y="{y + 26}">{v}<tspan font-size="14" font-family="var(--sans)" font-weight="400" fill="var(--ink-2)"> of {n}</tspan></text>')
        out.append(f'<text x="0" y="{y + 50}">{lab}</text>')
    out.append("</svg>")
    return "".join(out)


def main():
    res = json.loads((ROOT / "runs" / "results.json").read_text())
    s, out = res["summary"], res["devices"]
    n = len(out)
    reach = lambda d: "crit" if not d["truth_in_pool"] else None  # noqa: E731
    rows = (strip("Search step", "Code only: BM25 over summary text, top 12",
                  [reach(d) or ("pass" if d["truth_in_shortlist"] else "fail") for d in out], out)
            + strip("Claude, top 5", "Reads the 12 and ranks five",
                    [reach(d) or ("pass" if d["hit5"] else "fail") for d in out], out)
            + strip("Claude, top pick", "The one it drafts the table against",
                    [reach(d) or ("pass" if d["hit1"] else "fail") for d in out], out))
    pools = [d["pool_size"] for d in out]
    note = (f"Pools ranged from {min(pools)} to {max(pools)} earlier clearances (median {statistics.median(pools):g}). "
            f"For {n - s['in_pool']} of {n} devices the accepted predicate sits under a different regulation or "
            "is older than the pool reaches, so no ranking could find it. Every time the search step kept the "
            f"accepted predicate, Claude placed it in its top five ({s['hit5']} of {s['in_shortlist']}), so the "
            "search step is where every top-five miss happened.")
    quotes = (f"{s['rank_quotes_ok']} of {s['rank_quotes']} ranking quotes and {s['table_quotes_ok']} of "
              f"{s['table_quotes']} table quotes were found word for word in the source.")
    if s.get("cost_usd") is not None:
        quotes += f" The recorded run cost ${s['cost_usd']:.2f} in API calls ({s.get('model', '')}, Batches API)."
    desc = (f"Finds the predicate for a new 510(k): the FDA-accepted predicate was its top pick for {s['hit1']} "
            f"of {n} devices cleared in 2026 and in its top 5 for {s['hit5']}.")
    slim = [{k: d[k] for k in ("k_number", "device_name", "applicant", "decision_date", "product_code", "pool_size",
                                "truth_in_pool", "truth_in_shortlist", "hit1", "hit5", "ranked", "table",
                                "accepted_records")} for d in out]
    for d in slim:
        d["accepted_records"] = [{k: r.get(k, "") for k in ("k_number", "device_name", "applicant")}
                                 for r in d["accepted_records"]]
    html = (ROOT / "scripts" / "_page_template.html").read_text()
    html = (html.replace("__ROWS__", rows).replace("__FUNNEL__", funnel(s, n)).replace("__FUNNELNOTE__", note)
            .replace("__QUOTES__", quotes).replace("__DESC__", desc)
            .replace("__DATA__", json.dumps(slim, ensure_ascii=False).replace("</", "<\\/")))
    page = ROOT / "docs" / "index.html"
    page.write_text(html)
    subprocess.run([sys.executable, str(ROOT / "scripts" / "demo_chrome.py"), str(page), "--repo", "fda-predicate-finder"], check=True)
    print("wrote", page)


if __name__ == "__main__":
    main()
