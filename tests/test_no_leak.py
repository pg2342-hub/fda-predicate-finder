"""On every real test device, the model's input must not identify the predicate FDA accepted."""
import json
import re

import pytest

from pf import inputs
from pf.fda import DATA

SUBJECTS = json.loads((DATA / "subjects.json").read_text()) if (DATA / "subjects.json").exists() else []


@pytest.mark.parametrize("s", SUBJECTS, ids=[s["k_number"] for s in SUBJECTS])
def test_input_hides_predicate(s):
    text, strip = inputs.subject_view(s)
    body = text.split("\n\n", 1)[1]  # after the sponsor and device-name header
    for k in s["truth"]["predicates"] + s["truth"]["references"]:
        assert k not in text
    for t in strip:
        assert not re.search(r"(?<![A-Za-z0-9])" + re.escape(t) + r"(?![A-Za-z0-9])", body, re.I), t
    assert not re.search(r"\b(predicate|substantial(ly)? equivalen\w*|reference device)\b", body, re.I)
    own = {w.lower() for w in re.findall(r"[A-Za-z]{3,}", s["device_name"] + " " + s["applicant"])}
    for r in s["truth_records"]:
        maker = [w for w in re.findall(r"[A-Za-z]{4,}", r.get("applicant", ""))
                 if w.lower() not in own and w.lower() not in inputs.generic_words()
                 and w.lower() not in {"inc", "ltd", "llc", "gmbh", "limited", "medical", "systems", "technologies", "healthcare"}]
        for w in maker:
            assert not re.search(r"\b" + re.escape(w) + r"\b", body, re.I), w
