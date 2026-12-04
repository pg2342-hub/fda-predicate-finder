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


BOILER = re.compile(r"(paperwork reduction|PRA staff|OMB No|burden time|form approved|expiration date|"
                    r"continue on a separate page|an agency may not conduct|department of health and human services|"
                    r"food and drug administration|type of use \(select|prescription use \(part|over-the-counter use)", re.I)
START = re.compile(r"510\s*\(\s*k\s*\)\s*summary", re.I)
CUT = re.compile(r"(substantial(ly)? equivalen|predicate device|comparison (of|to|with) (the )?(technolog|predicate)|"
                 r"technological characteristics)", re.I)
PERF = re.compile(r"\n\s*(\d+\.?\s*)?(performance (data|testing|evaluation)|non-?clinical (performance|testing|data)|"
                  r"clinical (performance|testing|data)|summary of (non-?clinical|clinical|performance))", re.I)


def _clean(text: str, device_names: list[str]) -> str:
    text = KNUM_LOOSE.sub("[K-number removed]", text)
    for n in device_names:
        n = n.strip()
        if len(n) >= 4:
            text = re.sub(re.escape(n), "[predicate name removed]", text, flags=re.I)
    lines = [ln for ln in text.split("\n") if not BOILER.search(ln) and "predicate" not in ln.lower()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


KNUM_LOOSE = re.compile(r"(?<![A-Z0-9])(K\d{6}|DEN\d{6})(?!\d)")


HEAD = re.compile(r"^\s*(?:[0-9]{1,2}[.)]?|[IVX]{1,5}[.)])?\s*(?:[^\w\s]\s*)?"
                  r"(submitter|contact|applicant|date prepared|device|trade|classification|predicate|reference device|"
                  r"description|indications?|intended use|comparison|technolog|substantial|summary of|performance|"
                  r"non-?clinical|clinical|software|bench|biocompat|electrical|sterility|animal|conclusion|"
                  r"identification|legally marketed)", re.I)
DROP = re.compile(r"predicate|reference device|legally marketed|comparison|technolog|substantial|conclusion|"
                  r"submitter|contact|date prepared|applicant", re.I)
KEEP_FIRST = re.compile(r"description|indications?|intended use", re.I)


def sections(text: str) -> list[tuple[str, str]]:
    out, cur, buf = [], "preamble", []
    for ln in text.split("\n"):
        if len(ln.strip()) <= 90 and HEAD.match(ln) and not ln.strip().endswith(","):
            out.append((cur, "\n".join(buf)))
            cur, buf = ln.strip(), []
        else:
            buf.append(ln)
    out.append((cur, "\n".join(buf)))
    return out


def subject_input(pages: list[str], device_names: list[str], limit: int = 7000) -> str:
    """What a sponsor has before picking a predicate: the 510(k) summary's device, indications,
    description and testing sections. Predicate, comparison and conclusion sections are dropped, and
    any K-number, predicate device name or line that mentions a predicate is removed."""
    text = "\n".join(pages)
    m = START.search(text, 1500) or START.search(text)
    body = text[m.start():] if m else "\n".join(pages[2:] or pages)
    secs = [(h, b) for h, b in sections(body) if h != "preamble" and not DROP.search(h)]
    first = [f"{h}\n{b.strip()}" for h, b in secs if KEEP_FIRST.search(h)]
    rest = [f"{h}\n{b.strip()}" for h, b in secs if not KEEP_FIRST.search(h)]
    out = _clean("\n\n".join(first), device_names)
    tail = _clean("\n\n".join(rest), device_names)
    if len(out) < limit:
        out += "\n\n" + tail[:limit - len(out)]
    return out[:limit]
