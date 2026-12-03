import pytest

from backend.engines.matcher import compare_pair


BASE = {"name": "Example Cardiology Group", "billing_street": "101 Simulation Way Suite 1",
        "billing_city": "Exampletown", "billing_state": "CA", "billing_zip": "01001",
        "website": "https://same.invalid", "phone": "202-555-0101", "primary_specialty": "Cardiology"}


@pytest.mark.parametrize("change,label", [
    ({"billing_state": "NY"}, "State"),
    ({"billing_city": "Other City"}, "City"),
    ({"billing_zip": "99999"}, "ZIP"),
    ({"website": "https://other.invalid"}, "Website"),
    ({"billing_street": "202 Simulation Way Suite 1"}, "number"),
    ({"billing_street": "101 Different Road Suite 1"}, "Physical street"),
])
def test_hard_conflicts_ignore_scoring_selection(change, label):
    result = compare_pair(BASE, {**BASE, **change}, ["name"], "detailed")
    assert result["confidence"] == "No Match"
    assert any(label in conflict for conflict in result["hard_conflicts"])


def test_missing_is_not_conflict_and_suite_difference_needs_review():
    missing = compare_pair(BASE, {**BASE, "billing_city": "", "website": ""})
    assert missing["confidence"] == "Medium / Review needed"
    assert not missing["hard_conflicts"]
    suite = compare_pair(BASE, {**BASE, "billing_street": "101 Simulation Way Suite 2"})
    assert suite["confidence"] == "Medium / Review needed"
    assert suite["suite_conflict"]
