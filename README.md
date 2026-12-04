# 510(k) predicate finder

Give it a new medical device's indications and description. It searches every earlier FDA clearance under the same regulation, ranks the five most likely predicates, and drafts the substantial-equivalence comparison table, with every cell backed by a quote from a public 510(k) summary.

**Demo:** https://pranavgudise.dev/fda-predicate-finder/

## Result on real 2026 clearances

Tested on 20 AI and software devices cleared in 2026 (radiology, dental imaging, ECG and cardiac mapping), each checked against the predicate its own 510(k) summary names.

| Stage | Accepted predicate found |
|---|---|
| In the candidate pool (same regulation) | 18 of 20 |
| Search step keeps 12 (code only, BM25) | 16 of 20 |
| Claude ranks 5 | 16 of 20 |
| Claude's top pick | 15 of 20 |

When the search step kept the accepted predicate, Claude put it first in 15 of 16 cases, so the misses are a search problem. Code found 99 of 100 ranking quotes and 245 of 246 table quotes word for word in the source. The recorded run cost $1.96 (claude-opus-5-5, Message Batches, cached system prompt).

## How it works

1. `scripts/fetch.py` pulls device records from the openFDA 510(k) API and the summary PDFs from accessdata.fda.gov into `data/`.
2. The ground truth is parsed by code from each test device's own summary (`pf/parse.py`). The model never sees it: its input is the summary with the predicate and comparison sections, every K-number, and the predicate's name removed.
3. Search step (`pf/retrieve.py`): BM25 over the indications and description sections of every earlier clearance under the same regulation, with a small boost for the sponsor's own earlier devices. Keeps 12.
4. Claude (`pf/agent.py`) ranks five with a reason and a quote each, then drafts the comparison table against its top pick. Cells it cannot support say "Not stated".
5. `pf/cite.py` finds every quote on a page of the source PDF and marks any it cannot find.

## Run it

```
pip install -r requirements.txt
python scripts/run.py --replay     # rebuilds runs/results.json from the recorded calls, no key needed
python scripts/build_demo.py       # rebuilds docs/index.html
pytest -q
```

A live run (`python scripts/run.py`) needs `ANTHROPIC_API_KEY`; the `live` workflow runs it in GitHub Actions. Fetching needs network access to api.fda.gov and accessdata.fda.gov (the `fetch` workflow).

## Data

All public: openFDA 510(k) records and FDA 510(k) summary PDFs. Nothing is synthetic. Not regulatory advice; a regulatory lead reviews every draft.
