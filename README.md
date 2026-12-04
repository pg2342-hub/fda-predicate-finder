# 510(k) predicate finder

Give it a new medical device's indications and description. It searches up to 700 earlier FDA clearances under the same regulation, ranks the five most likely predicates, and drafts the substantial-equivalence comparison table, quoting a public 510(k) summary for every cell it fills.

**Demo:** https://pranavgudise.dev/fda-predicate-finder/

## Result on real 2026 clearances

Tested on 20 software and device-software clearances from 2026 (radiology, dental imaging, ECG and cardiac mapping), each checked against the primary predicate its own 510(k) summary names.

| Stage | Accepted predicate found |
|---|---|
| In the candidate pool (same regulation, up to 700 most recent) | 18 of 20 |
| Search step keeps 12 (code only, BM25) | 13 of 20 |
| Claude ranks 5 | 13 of 20 |
| Claude's top pick | 9 of 20 |

Every time the search step kept the accepted predicate, Claude put it in its top five (13 of 13), so every top-five miss happened in the search step. Code found 94 of 100 ranking quotes and 212 of 214 table quotes word for word in the source. The recorded run cost $1.63 (claude-opus-5-5, Message Batches, cached system prompt).

The model's input never contains the predicate's K-number, name or maker, except where the new device belongs to the same sponsor's product family. It is the new device's indications from FDA Form 3881 and the first device description section of its summary, each cut at the first line that compares it with another device, with every K-number and the predicates' distinctive name and maker words removed. `tests/test_no_leak.py` checks this on all 20 real inputs. Two earlier runs that let comparison text through scored higher; both were discarded.

## How it works

1. `scripts/fetch.py` pulls device records from the openFDA 510(k) API and the summary PDFs from accessdata.fda.gov into `data/`.
2. The ground truth is the first predicate each test device's own summary names, parsed by code (`pf/parse.py`). The model's input is built in `pf/inputs.py` as described above.
3. Search step (`pf/retrieve.py`): BM25 over the indications and description sections of up to 700 earlier clearances under the same regulation, with a small boost for the sponsor's own earlier devices. Keeps 12.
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
