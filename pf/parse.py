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


COMPARE = re.compile(r"\b(same|similar|identical|substantial(ly)?|equivalen\w*|comparison|comparable|"
                     r"subject device|proposed device|cleared device|previous(ly)? cleared|prior version|"
                     r"predicate|reference device|legally marketed)\b", re.I)
NAME_FIELD = re.compile(r"(trade\s*/?\s*device name|trade name|device name|proprietary name|applicant|manufacturer|"
                        r"510\(k\) (holder|owner)|company|sponsor)\s*[:\-]?\s*(.{2,90})", re.I)
GENERIC = set("""inc ltd llc corp co gmbh limited company corporation technologies technology medical systems system
software device devices the and for with of ai solutions health healthcare imaging image platform version""".split())


def _tokens(s: str) -> set[str]:
    return {t for t in re.findall(r"[A-Za-z][A-Za-z0-9\-\.]*[A-Za-z0-9]", s) if len(t) >= 3}


def identity_strings(pages: list[str], own: str, predicates: list[str], records: list[dict]) -> list[str]:
    """Names, makers and trade names the summary gives for its predicates, from the text around each
    predicate K-number and from the openFDA records."""
    text = "\n".join(pages)
    found = []
    for k in predicates:
        for m in re.finditer(re.escape(k), text):
            win = text[max(0, m.start() - 160):m.end() + 260]
            found += [g.group(3).split("\n")[0] for g in NAME_FIELD.finditer(win)]
            pre = text[max(0, m.start() - 80):m.start()].split("\n")[-1]
            found.append(re.sub(r"[(\[:]\s*$", "", pre))
    for r in records:
        found += [r.get("device_name", ""), r.get("applicant", "")]
    return [f.strip() for f in found if f and f.strip()]


def strip_tokens(names: list[str], subject_name: str, subject_applicant: str, generic: set[str]) -> set[str]:
    """Distinctive words in the predicates' names and makers. Words that are generic across the corpus,
    or that belong to the new device's own name or sponsor, stay."""
    own_text = subject_name + " " + subject_applicant
    own = {t.lower() for t in _tokens(own_text)} | {t.lower() for t in re.findall(r"[A-Za-z0-9]{3,}", own_text)}
    out = set()
    for n in names:
        for t in _tokens(n):
            tl = t.lower()
            parts = [x for x in re.split(r"[^a-z0-9]+", tl) if x]
            if tl in GENERIC or tl in generic or tl in own or tl.isdigit() or (parts and all(x in own for x in parts)):
                continue
            out.add(t)
    return out


FORM_IFU = re.compile(r"(Indications for Use \(Describe\)|Please provide your Indications for Use below\.?\s*\??)", re.I)
FORM_END = re.compile(r"(Type of Use|CONTINUE ON A SEPARATE PAGE|Prescription Use \(Part)", re.I)
TABLE_ROW = re.compile(r"\b(\w+(?: \w+){0,3}) \1\b|\b(yes|no|same|n/a) (yes|no|same|n/a)\b", re.I)


def form_ifu(pages: list[str]) -> str:
    """The indications on FDA Form 3881, which states only the new device's own indications."""
    text = "\n".join(pages)
    m = FORM_IFU.search(text)
    if not m:
        return ""
    e = FORM_END.search(text, m.end())
    return text[m.end():e.start() if e else m.end() + 2500].strip()


def _cut(b: str, strip: set[str] | None) -> str:
    keep = []
    for ln in b.split("\n"):
        # A comparison usually starts partway through a section (often as a side-by-side table), so
        # the section ends at the first line that compares, names another device, or reads as a table row.
        if COMPARE.search(ln) or KNUM_LOOSE.search(ln) or _names(ln, strip) or TABLE_ROW.search(ln):
            break
        if not BOILER.search(ln):
            keep.append(ln)
    return "\n".join(keep).strip()


def subject_input(pages: list[str], strip: set[str] | None = None, limit: int = 6000) -> str:
    """What a sponsor has before picking a predicate: the indications from FDA Form 3881 and the first
    device description section of the 510(k) summary. Each part ends at the first line that compares
    the device with another one or names another device, and extraction stops for good at the first
    comparison or predicate section."""
    text = "\n".join(pages)
    parts = []
    ifu = _cut(form_ifu(pages), strip)
    if ifu:
        parts.append("Indications for Use\n" + ifu)
    m = START.search(text, 1500) or START.search(text)
    body = text[m.start():] if m else "\n".join(pages[2:] or pages)
    got = {"ind": bool(ifu), "desc": False}
    for h, b in sections(body):
        if DROP.search(h) or COMPARE.search(h):
            if got["desc"] or (got["ind"] and len(parts) > 1):
                break
            continue
        kind = "desc" if re.search(r"description", h, re.I) else "ind" if KEEP_FIRST.search(h) else None
        if not kind or got[kind]:
            continue
        cut = _cut(b, strip)
        if cut:
            parts.append(f"{h}\n{cut}")
            got[kind] = True
    out = re.sub(r"\n{3,}", "\n\n", "\n\n".join(parts)).strip()
    return out[:limit]


def _names(line: str, strip: set[str] | None) -> bool:
    return any(re.search(r"(?<![A-Za-z0-9])" + re.escape(t) + r"(?![A-Za-z0-9])", line, re.I) for t in strip or ())


def candidate_text(pages: list[str], limit: int = 9000) -> str:
    """A candidate's indications and description (its own comparison sections dropped)."""
    text = "\n".join(pages)
    m = START.search(text, 1500) or START.search(text)
    body = text[m.start():] if m else "\n".join(pages[2:] or pages)
    secs = [(h, b) for h, b in sections(body) if h != "preamble" and not DROP.search(h)]
    first = [f"{h}\n{b.strip()}" for h, b in secs if KEEP_FIRST.search(h)]
    rest = [f"{h}\n{b.strip()}" for h, b in secs if not KEEP_FIRST.search(h)]
    out = _clean("\n\n".join(first), [])
    if len(out) < limit:
        out += "\n\n" + _clean("\n\n".join(rest), [])[:limit - len(out)]
    return out[:limit]
