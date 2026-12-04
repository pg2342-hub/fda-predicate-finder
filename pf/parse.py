"""Read a 510(k) summary: which predicates it names (ground truth), and the parts a sponsor would
have before choosing a predicate (indications and device description), with predicate traces removed."""
from __future__ import annotations

import re

KNUM = re.compile(r"\b(K\d{6}|DEN\d{6})\b")


def predicates(pages: list[str], own: str) -> dict:
    """K-numbers the summary names as predicates, and the ones it names as reference devices."""
    text = "\n".join(pages)
    pred, ref = [], []
    for m in KNUM.finditer(text):
        k = m.group(1)
        if k == own:
            continue
        before = text[max(0, m.start() - 220):m.start()].lower()
        ip, ir = before.rfind("predicate"), before.rfind("reference")
        if ir > ip:
            (ref if k not in ref else []).append(k)
        elif ip >= 0:
            (pred if k not in pred else []).append(k)
    ref = [k for k in ref if k not in pred]
    return {"predicates": pred, "references": ref}


SECTION = re.compile(
    r"(indications? for use|intended use|device description|description of (the )?device)", re.I)
STOP = re.compile(
    r"(substantial equivalence|comparison (of|to|with)|technological characteristics|predicate|performance (data|testing)|non-?clinical)", re.I)


def subject_input(pages: list[str], device_names: list[str]) -> str:
    """Indications and device description only, with K-numbers and predicate device names redacted."""
    text = "\n".join(pages)
    chunks, pos = [], 0
    for m in SECTION.finditer(text):
        if m.start() < pos:
            continue
        end_m = STOP.search(text, m.end() + 40)
        end = end_m.start() if end_m else min(len(text), m.end() + 2500)
        end = min(end, m.end() + 2500)
        chunks.append(text[m.start():end].strip())
        pos = end
    out = "\n\n".join(chunks) if chunks else text[:4000]
    out = KNUM.sub("[K-number removed]", out)
    for n in device_names:
        n = n.strip()
        if len(n) >= 4:
            out = re.sub(re.escape(n), "[predicate name removed]", out, flags=re.I)
    keep = [ln for ln in out.split("\n") if "predicate" not in ln.lower()]
    return "\n".join(keep)[:6000]
