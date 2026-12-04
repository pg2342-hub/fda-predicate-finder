from pf import cite, parse

PAGES = [
    "FDA letter. Indications for use stated in the enclosure.",
    "510(k) Summary\n3. Predicate Device\nPredicate device: AcmeView (K201234)\nReference device: K190001\n"
    "4. Device Description\nThe device analyzes chest CT images.\nIt is similar to the predicate AcmeView.\n"
    "5. Indications for Use\nFor triage of suspected pneumothorax.\n"
    "6. Comparison of Technological Characteristics\nSame algorithm as AcmeView.\n"
    "7. Performance Testing\nSensitivity 95% on 300 cases.",
]


def test_predicates_vs_references():
    gt = parse.predicates(PAGES, "K259999")
    assert gt == {"predicates": ["K201234"], "references": ["K190001"]}


def test_subject_input_hides_predicate():
    text = parse.subject_input(PAGES, {"AcmeView"})
    assert "K201234" not in text and "AcmeView" not in text and "predicate" not in text.lower()
    assert "chest CT" in text and "pneumothorax" in text and "Sensitivity 95%" not in text
    assert "Same algorithm" not in text


def test_kn_number_glued_to_text_is_removed():
    assert "K252970" not in parse._clean("This K252970Please type", [])


def test_citation_check():
    pages = ["The device flags suspected   pneumo-\nthorax on CT."]
    assert cite.found("flags suspected pneumothorax", pages, 1)
    assert not cite.found("flags suspected pneumothorax", pages, 2)
    assert not cite.found("detects fractures", pages, 1)
