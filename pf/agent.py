"""Stages 2 and 3, Claude: rank the shortlist and draft the cited comparison table.

The model never sees the new device's own predicate section: its input is the indications and
device description with K-numbers and predicate names removed (pf.parse.subject_input).
"""
from __future__ import annotations

import json

SYSTEM = (
    "You support a regulatory affairs team preparing a 510(k) for a new medical device. "
    "You compare the new device with earlier FDA-cleared devices using only the text you are given "
    "(public 510(k) summaries). Every claim you make about a device must be backed by a short quote "
    "copied exactly, character for character, from the text of that device, with the page it is on. "
    "If the text does not support a cell or a claim, say so and leave it empty. Never fill a gap from "
    "memory or general knowledge. A regulatory lead reviews everything you produce before it is used."
)

RANK_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["ranked"],
    "properties": {"ranked": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "required": ["k_number", "why", "same_intended_use", "same_technology", "quote", "page"],
        "properties": {
            "k_number": {"type": "string"},
            "why": {"type": "string"},
            "same_intended_use": {"type": "string", "enum": ["yes", "partly", "no"]},
            "same_technology": {"type": "string", "enum": ["yes", "partly", "no"]},
            "quote": {"type": "string"},
            "page": {"type": "integer"}}}}},
}

ROWS = ["Intended use and indications", "Target condition or finding", "Input data",
        "How it works (algorithm and technology)", "Output and how the user sees it",
        "Intended user and setting", "Performance testing"]

CELL = {"type": "object", "additionalProperties": False, "required": ["text", "quote", "page"],
        "properties": {"text": {"type": "string"}, "quote": {"type": "string"}, "page": {"type": "integer"}}}
TABLE_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["rows", "differences"],
    "properties": {
        "rows": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["row", "new_device", "predicate", "match"],
            "properties": {"row": {"type": "string"}, "new_device": CELL, "predicate": CELL,
                           "match": {"type": "string", "enum": ["same", "similar", "different", "not stated"]}}}},
        "differences": {"type": "array", "items": {"type": "string"}}},
}


def paged(pages: list[str], limit: int = 1800) -> str:
    out = []
    for i, p in enumerate(pages):
        if not p.strip():
            continue
        out.append(f"[page {i + 1}]\n{p.strip()[:limit]}")
    return "\n".join(out)


def rank_prompt(subject_text: str, cands: list[dict]) -> str:
    blocks = []
    for c in cands:
        blocks.append(
            f"=== {c['k_number']} | {c['device_name']} | {c['applicant']} | cleared {c['decision_date']} | "
            f"product code {c['product_code']}\n{paged(c['pages'][:4], 1400)}")
    return (
        "NEW DEVICE (indications and description, predicate details removed)\n"
        f"[page 1]\n{subject_text}\n\n"
        "CANDIDATE PREDICATES (earlier clearances under the same regulation, pre-ranked by text similarity)\n"
        + "\n\n".join(blocks) +
        "\n\nRank the 5 candidates most likely to serve as the predicate for the new device, best first. "
        "Judge on intended use first, then technology. For each, give one or two plain sentences on why, "
        "and one exact quote from that candidate's text (with its page number) that shows the closest match."
    )


def table_prompt(subject_text: str, pred: dict) -> str:
    rows = "\n".join(f"- {r}" for r in ROWS)
    return (
        "NEW DEVICE (indications and description)\n"
        f"[page 1]\n{subject_text}\n\n"
        f"PREDICATE {pred['k_number']} | {pred['device_name']} | {pred['applicant']}\n"
        f"{paged(pred['pages'], 2600)}\n\n"
        "Draft the substantial-equivalence comparison table with exactly these rows:\n" + rows +
        "\n\nFor each row give the new device's cell and the predicate's cell. Each cell has a short plain "
        "summary (text), one exact quote from that device's text that supports it (quote), and its page "
        "(the new device text is all page 1). If the text does not state it, set text to \"Not stated\", "
        "quote to \"\" and page to 0. Mark match as same, similar, different or not stated. Then list the "
        "differences a reviewer would need to address (as plain sentences)."
    )


def as_json(x) -> str:
    return json.dumps(x, ensure_ascii=False)
